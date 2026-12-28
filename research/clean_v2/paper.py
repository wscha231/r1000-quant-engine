"""clean_v2 Paper: a forward, append-only paper account that follows the clean_v2 rules.

Three accounts, $100,000 each, whole shares, 25 bp per side on every trade:
- main:         main_stop        (20 names, sell when rank > 40, 20% trailing stop)
- concentrated: conc_sector_stop (8 names, sell when rank > 15, FF12 sector cap 40%,
                                  15% trailing stop)
- conc_x80:     conc_sector_x80  (concentrated's picks, no stop, 80% stocks and 20% BIL
                                  reset at each month-end trade; prereg/EXPOSURE_VS_STOP_V1.md)

The decision rules are bt.py's (same scores, keepers, stops, sector cap, BIL for the
unused weight). Only the bookkeeping differs: whole shares, cash, splits and dividends,
as in the integer-share replay of the backtest.

Timing
- A month's last session close -> new picks, traded at the next session close.
- A trailing stop hit at a close -> sold at the next session close; the name sits out
  until the next month-end selection.
- Genesis (first run): picks at the latest completed close, first trade at the next
  close, whose price does not exist yet when the account is created. Nothing before
  genesis is simulated (no backfill). An account added later starts its own genesis on
  the first run that has prices through the latest completed session; until then it
  waits and the other accounts advance as usual.
- Every run processes every completed session after the last recorded one, in order.
  A late or missed run is caught up by the next one; no session is skipped.
- Every decision reads only data up to the session it is made at (frames are cut there).

Storage
Prices are licensed (Yahoo), so the ledger lives in the private store (STATE_DIR), never
in this repository. A run writes the ledger CSVs first and state.json last: state.json is
the commit marker. Rows for sessions after state.last_session are uncommitted and are
dropped on the next load. Console output carries counts and dates only, never values.

Run:
    R1000_PRIVATE_DATA_DIR=<store with prices_yahoo/> \\
    python research/clean_v2/paper.py run --state-dir <dir> [--code-sha SHA]
    python research/clean_v2/paper.py probe            # latest completed session (SPY)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import warnings

import numpy as np
import pandas as pd

# pandas 2.x with NumPy >= 2.5 warns inside Timedelta construction; not this code's units.
warnings.filterwarnings("ignore", message="The 'generic' unit for NumPy timedelta",
                        category=DeprecationWarning)

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import bt  # noqa: E402
from paper_actions import Blocked, apply_actions, read_terms, yahoo_events  # noqa: E402

SCHEMA = "clean_v2_paper_state_v1"
INIT_CASH = 100_000.0
COST = 0.0025                      # per side, every trade (stocks and the BIL sleeve)
DEFENSIVE = "BIL"                  # bt.run with regime "none" parks unused weight here
STALE_EXIT_SESSIONS = 10           # after this many missing closes require evidence, never assume a fill
NY = "America/New_York"
CLOSE_READY = pd.Timedelta("16h30min")   # a session counts once 16:30 New York passed
GENESIS_FILE = "GENESIS.json"
LEDGER_FILES = ("nav", "orders", "events", "picks")

ACCOUNTS: dict[str, dict[str, Any]] = {
    "main": {"variant": "main_stop", "n": 20, "keep": 40, "stop": 0.20, "sector_cap": None},
    "concentrated": {"variant": "conc_sector_stop", "n": 8, "keep": 15, "stop": 0.15,
                     "sector_cap": 0.40},
    # Added 2026-12-20 (user approved). Stored rules are compared exactly, so the two
    # accounts above keep their dicts unchanged and "exposure" defaults to 1.0.
    "conc_x80": {"variant": "conc_sector_x80", "n": 8, "keep": 15, "stop": None,
                 "sector_cap": 0.40, "exposure": 0.80},
}

COLUMNS = {
    "nav": ["session", "equity", "cash", "invested", "positions", "unquoted_held",
            "spy_index", "pending"],
    "orders": ["session", "ticker", "side", "shares", "price", "notional", "cost", "reason"],
    "events": ["session", "type", "ticker", "detail"],
    "picks": ["session", "signal_session", "rank", "ticker", "score", "selected"],
}


# ---------------------------------------------------------------- exchange calendar
def nyse_calendar(start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
    """NYSE sessions in [start, end] (naive dates) -> each session's close in UTC.

    Early closes keep their real close time. Price data alone cannot show a missing
    session, so every advance is checked against this calendar."""
    import pandas_market_calendars as mcal
    sch = mcal.get_calendar("NYSE").schedule(start_date=pd.Timestamp(start).strftime("%Y-%m-%d"),
                                             end_date=pd.Timestamp(end).strftime("%Y-%m-%d"))
    closes = pd.to_datetime(sch["market_close"])
    closes = closes.dt.tz_localize("UTC") if closes.dt.tz is None else closes.dt.tz_convert("UTC")
    closes.index = pd.DatetimeIndex(sch.index).tz_localize(None).normalize()
    return closes


CALENDAR = nyse_calendar           # the synthetic tests substitute a weekday calendar


def latest_completed_session(now: pd.Timestamp) -> pd.Timestamp | None:
    """The last calendar session that `completed_sessions` would accept at `now`."""
    today = now.tz_convert(NY).tz_localize(None).normalize()
    cal = CALENDAR(today - pd.Timedelta(days=20), today)
    done = completed_sessions(pd.DatetimeIndex(cal.index), now)
    return done[-1] if len(done) else None


# ---------------------------------------------------------------- market data
@dataclass
class Market:
    A: pd.DataFrame          # Adj Close (total return)
    C: pd.DataFrame          # Close, split-adjusted
    V: pd.DataFrame          # Volume
    P: pd.DataFrame          # close as traded that day (later splits undone)
    h: pd.DataFrame          # IWB membership with `avail` and `ticker`
    sector_of: dict = field(default_factory=dict)

    terms: dict = field(default_factory=dict)
    price_dir: Path | None = None
    actions: dict = field(default_factory=dict)

    def action_row(self, t, day, missing_ok=False):
        if t not in self.actions and self.price_dir is not None:
            self.actions[t] = yahoo_events(self.price_dir / f"{t}.parquet")
        frame = self.actions.get(t)
        if frame is None or day not in frame.index:
            if self.price_dir is not None and not missing_ok:
                raise Blocked("missing daily action fields")
            return {"Dividends": 0., "Stock Splits": 0.}
        return frame.loc[day].to_dict()

    def __post_init__(self) -> None:
        idx = self.A.index
        for name in ("C", "V", "P"):
            setattr(self, name, getattr(self, name).reindex(index=idx))
        self.Af = self.A.ffill()
        self.Pf = self.P.ffill()
        self.S = (self.P / self.C).ffill()     # split factor; a split is a jump in S
        self.F = (self.A / self.C).ffill()     # dividend factor; an ex-day is a rise in F
        self.Cf = self.C.ffill()

    def pos(self, d: pd.Timestamp) -> int:
        return self.A.index.get_loc(d)

    def val(self, frame: pd.DataFrame, t: str, d: pd.Timestamp) -> float:
        if t not in frame.columns:
            return float("nan")
        return float(frame.at[d, t])


def completed_sessions(index: pd.DatetimeIndex, now: pd.Timestamp) -> pd.DatetimeIndex:
    """Sessions whose close (plus a margin) is before `now`; never an intraday bar."""
    ready = pd.DatetimeIndex(index).tz_localize(NY) + CLOSE_READY
    return index[ready < now.tz_convert(NY)]


def load_market(now: pd.Timestamp, extra: tuple[str, ...] = (),
                state_dir: Path | None = None) -> Market:
    """bt.load()'s frames, plus any held or picked name that left the verified universe
    (its quotes are still needed to value and sell it)."""
    h, A, C, V = bt.load()
    P = bt.AS_TRADED
    from verify_identifiers import raw_close   # bt.load() put the collectors on sys.path
    keep = completed_sessions(A.index, now)
    terms = read_terms(state_dir, h, CALENDAR, keep[-1]) if state_dir and len(keep) else {}
    children = {a.child for a in terms.values() if a.child}
    for t in sorted((set(extra) | children) - set(A.columns)):
        f = bt.PRIV / "prices_yahoo" / f"{t}.parquet"
        if not f.exists():
            continue
        df = pd.read_parquet(f)
        A[t] = df["Adj Close"].reindex(A.index)
        C[t] = df["Close"].reindex(A.index)
        V[t] = df["Volume"].reindex(A.index)
        P[t] = raw_close(df).reindex(A.index)
    A, C, V, P = (x.loc[keep] for x in (A, C, V, P))
    return Market(A=A, C=C, V=V, P=P, h=h, sector_of=bt.sectors(), terms=terms,
                  price_dir=bt.PRIV / "prices_yahoo")


# ---------------------------------------------------------------- decisions
def select(mk: Market, d: pd.Timestamp, picks_w: dict, stopped: set, fresh: set,
           acct: dict) -> tuple[list[str] | None, pd.Series]:
    """bt.run's month-end selection at the close of `d`, from data up to `d` only."""
    i = mk.pos(d)
    A, C, V, P = (x.iloc[: i + 1] for x in (mk.A, mk.C, mk.V, mk.P))
    members, _ = bt.membership_at(mk.h, d)
    saved = bt.AS_TRADED
    bt.AS_TRADED = P
    try:
        sc = bt.stock_scores(A, C, V, members, d)
    finally:
        bt.AS_TRADED = saved
    if not len(sc):
        return None, sc
    held = [t for t in picks_w if t in sc.index and t not in stopped]
    rank = {t: r for r, t in enumerate(sc.index)}
    keepers = sorted([t for t in held if rank[t] < acct["keep"]], key=rank.get)
    picks = bt.capped_picks([t for t in sc.index if t not in fresh], keepers, acct["n"],
                            mk.sector_of, acct["sector_cap"])
    return picks, sc


# ---------------------------------------------------------------- account
def _d(x: pd.Timestamp) -> str:
    return pd.Timestamp(x).strftime("%Y-%m-%d")


def bindings_digest(bindings: dict) -> str:
    raw = json.dumps(bindings, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


class Account:
    def __init__(self, root: Path, name: str):
        self.root, self.name = Path(root), name
        self.dir = self.root / name
        self.acct = ACCOUNTS[name]
        self.state: dict[str, Any] | None = None
        self.rows: dict[str, list[dict]] = {k: [] for k in LEDGER_FILES}
        self.ledger: dict[str, pd.DataFrame] = {}
        self.dropped_uncommitted = 0

    # ---------------- persistence
    def load(self) -> None:
        sp = self.dir / "state.json"
        if not sp.exists():
            if self.name in recorded_genesis(self.root):
                raise Blocked(f"{self.name}: genesis is recorded but state.json is missing")
            self.reset()
            return
        st = json.loads(sp.read_text(encoding="utf-8"))
        if st.get("schema") != SCHEMA or st.get("account") != self.name:
            raise Blocked(f"{self.name}: unexpected state schema or account")
        if st.get("rules") != self.acct:
            raise Blocked(f"{self.name}: stored rules differ from the code's rules")
        self.state = st
        last = st["last_session"]
        for k in LEDGER_FILES:
            # Committed rows are kept byte for byte (never re-parsed and rewritten); rows of
            # sessions after the commit marker are cut off as text. `session` is column 1.
            p = self.dir / f"{k}.csv"
            header = ",".join(COLUMNS[k]) + "\n"
            lines = p.read_text(encoding="utf-8").splitlines(keepends=True) if p.exists() else [header]
            if not lines or lines[0] != header:
                raise Blocked(f"{self.name}: {k}.csv header differs from the schema")
            body = lines[1:]
            kept = [ln for ln in body if ln.split(",", 1)[0] <= last]
            self.dropped_uncommitted += len(body) - len(kept)
            if len(kept) != len(body) or not p.exists():
                tmp = self.dir / f".{k}.csv.tmp"
                tmp.write_text(header + "".join(kept), encoding="utf-8")
                tmp.replace(p)
            self.ledger[k] = self._read(k)
        for k in LEDGER_FILES:
            if len(self.ledger[k]) != st["rows"][k]:
                raise Blocked(f"{self.name}: {k} rows {len(self.ledger[k])} != committed {st['rows'][k]}")
        n = len(self.ledger["nav"])
        if n and str(self.ledger["nav"]["session"].iloc[-1]) != last:
            raise Blocked(f"{self.name}: last nav row is not the committed session")

        # Cross-check the state marker against the independent committed event
        # stream. Legacy accounts without a reviewed distribution have no pin.
        events = self.ledger["events"]
        pins = events.loc[events["type"] == "action_bindings", "detail"]
        bindings = st.get("action_bindings", {})
        if (not isinstance(bindings, dict) or not set(bindings).issubset(st["shares"])
                or (len(pins) and pins.iloc[-1] != bindings_digest(bindings))
                or (not len(pins) and (bindings or events["type"].isin(
                    ["stock_merger", "spin_off", "cash_merger"]).any()))):
            raise Blocked("committed action bindings do not match ledger")

    def reset(self) -> None:
        """No committed state: any ledger rows on disk were never committed."""
        self.state = None
        for k in LEDGER_FILES:
            p = self.dir / f"{k}.csv"
            if p.exists():
                self.dropped_uncommitted += max(len(p.read_text(encoding="utf-8").splitlines()) - 1, 0)
                p.unlink()
        self.ledger = {k: pd.DataFrame(columns=COLUMNS[k]) for k in LEDGER_FILES}

    def _read(self, k: str) -> pd.DataFrame:
        p = self.dir / f"{k}.csv"
        if not p.exists():
            return pd.DataFrame(columns=COLUMNS[k])
        return pd.read_csv(p, dtype={"session": str, "signal_session": str, "ticker": str},
                           keep_default_na=False, na_values=[""], float_precision="round_trip")

    def save(self) -> None:
        """Append this run's rows to the ledger files, then write state.json (the commit)."""
        self.dir.mkdir(parents=True, exist_ok=True)
        for k in LEDGER_FILES:
            p = self.dir / f"{k}.csv"
            if not p.exists():
                p.write_text(",".join(COLUMNS[k]) + "\n", encoding="utf-8")
            if self.rows[k]:
                new = pd.DataFrame(self.rows[k], columns=COLUMNS[k])
                with open(p, "a", encoding="utf-8", newline="") as fh:
                    new.to_csv(fh, index=False, header=False, lineterminator="\n")
            self.rows[k] = []
            self.ledger[k] = self._read(k)
        self.state["rows"] = {k: int(len(self.ledger[k])) for k in LEDGER_FILES}
        tmp = self.dir / ".state.json.tmp"
        tmp.write_text(json.dumps(self.state, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        tmp.replace(self.dir / "state.json")          # commit marker, written last

    # ---------------- helpers
    def event(self, d, kind: str, ticker: str = "", detail: str = "") -> None:
        self.rows["events"].append({"session": _d(d), "type": kind, "ticker": ticker,
                                    "detail": detail})

    def order(self, d, t: str, q: int, px: float, reason: str) -> None:
        notional = abs(q) * px
        self.rows["orders"].append({"session": _d(d), "ticker": t, "side": "BUY" if q > 0 else "SELL",
                                    "shares": int(abs(q)), "price": px, "notional": notional,
                                    "cost": notional * COST, "reason": reason})

    def record_picks(self, d, signal, picks: list[str], sc: pd.Series) -> None:
        chosen = set(picks)
        for r, (t, s) in enumerate(sc.items()):
            if r >= max(self.acct["keep"], self.acct["n"]) and t not in chosen:
                continue
            self.rows["picks"].append({"session": _d(d), "signal_session": _d(signal), "rank": r + 1,
                                       "ticker": t, "score": float(s), "selected": t in chosen})

    def equity(self, mk: Market, d) -> float:
        st = self.state
        return st["cash"] + sum(n * mk.val(mk.Pf, t, d) for t, n in st["shares"].items())

    # ---------------- genesis
    def genesis(self, mk: Market, now: pd.Timestamp, code_sha: str) -> None:
        if not len(mk.A.index):
            raise Blocked(f"{self.name}: no completed session in the price store")
        g = mk.A.index[-1]
        want = latest_completed_session(now)
        if want is None or g != want:
            # Stale prices would make the first fill a close that already existed.
            raise Blocked(f"{self.name}: genesis needs prices through the latest completed "
                          f"session {_d(want) if want is not None else '?'}; they end {_d(g)}")
        picks, sc = select(mk, g, {}, set(), set(), self.acct)
        if not picks:
            raise Blocked(f"{self.name}: no eligible universe at {_d(g)}")
        self.state = {
            "schema": SCHEMA, "account": self.name, "rules": dict(self.acct),
            "cost_per_side": COST, "initial_cash": INIT_CASH,
            "genesis": {"created_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "signal_session": _d(g), "code_sha": code_sha},
            "last_session": _d(g), "last_selection_session": _d(g),
            "cash": INIT_CASH, "shares": {}, "picks_w": {t: 1.0 / len(picks) for t in picks},
            "stopped": [], "fresh_stops": [], "trackers": {}, "no_quote": {},
            "pending": True, "pending_reason": "genesis", "spy_index": 1.0,
            "rows": {k: 0 for k in LEDGER_FILES},
        }
        self.record_picks(g, g, picks, sc)
        self.event(g, "genesis", "", f"signal_session={_d(g)} picks={len(picks)}")

    # ---------------- one session
    def step(self, mk: Market, d: pd.Timestamp, prev: pd.Timestamp) -> None:
        st, acct = self.state, self.acct
        stopped = set(st["stopped"])

        # 1. month-end selection at prev's close (prev was the month's last session)
        if d.month != prev.month and st["last_selection_session"] != _d(prev):
            fresh = set(st["fresh_stops"])
            picks, sc = select(mk, prev, st["picks_w"], stopped, fresh, acct)
            if picks:
                st["picks_w"] = {t: 1.0 / len(picks) for t in picks}
                stopped = fresh                    # earlier stops expire at month end
                st["pending"], st["pending_reason"] = True, "month_end"
                st["last_selection_session"] = _d(prev)
                self.record_picks(d, prev, picks, sc)
            else:
                self.event(d, "selection_empty", "", f"signal_session={_d(prev)}")

        # 2. Settle opening lots before trading and before the trailing-stop test.
        before_bindings = st.get("action_bindings", {})
        economic_returns = apply_actions(self, mk, prev, d)

        # 3. A stale mark is never evidence of a sale or merger proceeds.
        for t in sorted(st["shares"]):
            if np.isfinite(mk.val(mk.P, t, d)):
                st["no_quote"].pop(t, None)
                continue
            st["no_quote"][t] = st["no_quote"].get(t, 0) + 1
            if st["no_quote"][t] >= STALE_EXIT_SESSIONS:
                raise Blocked("missing closes require lifecycle review")

        # 4. execute a pending rebalance at d's close
        if st["pending"]:
            wait = self.execute(mk, d, stopped)
            if wait:
                self.event(d, "deferred", ",".join(sorted(wait)), "no quote on execution day")
            st["pending"] = bool(wait)
            if not wait:
                st["pending_reason"] = ""

        # 5. record the close
        sp0, sp1 = mk.val(mk.Af, "SPY", prev), mk.val(mk.Af, "SPY", d)
        st["spy_index"] *= sp1 / sp0
        eq = self.equity(mk, d)
        self.rows["nav"].append({
            "session": _d(d), "equity": eq, "cash": st["cash"], "invested": eq - st["cash"],
            "positions": len(st["shares"]),
            "unquoted_held": sum(1 for t in st["shares"] if not np.isfinite(mk.val(mk.P, t, d))),
            "spy_index": st["spy_index"], "pending": bool(st["pending"])})

        # 6. trailing stops at d's close (executed next session)
        fresh = []
        for t, tr in sorted(st["trackers"].items()):
            if tr["since"] == _d(d):
                continue                           # bought today: the stop starts here
            a, a0 = mk.val(mk.A, t, d), mk.val(mk.Af, t, prev)
            if not (np.isfinite(a) and np.isfinite(a0) and a0 > 0):
                continue
            tr["level"] *= economic_returns.get(t, a / a0)
            tr["peak"] = max(tr["peak"], tr["level"])
            if acct["stop"] and tr["level"] < tr["peak"] * (1 - acct["stop"]) and t not in stopped:
                stopped.add(t)
                fresh.append(t)
                self.event(d, "stop", t, f"from_peak={tr['level'] / tr['peak'] - 1:.4f}")
        if fresh:
            st["pending"], st["pending_reason"] = True, "stop"
        st["fresh_stops"] = sorted(fresh)
        st["stopped"] = sorted(stopped)
        st["no_quote"] = {t: k for t, k in st["no_quote"].items()
                          if t in st["shares"] or t in st["picks_w"]}
        if "action_bindings" in st:
            st["action_bindings"] = {t: v for t, v in st["action_bindings"].items() if t in st["shares"]}
        bindings = st.get("action_bindings", {})
        if bindings != before_bindings or any(
                event["session"] == _d(d) and event["type"] in ("cash_merger", "stock_merger", "spin_off")
                for event in reversed(self.rows["events"])):
            self.event(d, "action_bindings", detail=bindings_digest(bindings))
        st["last_session"] = _d(d)

    def execute(self, mk: Market, d: pd.Timestamp, stopped: set) -> list[str]:
        """Full rebalance to the live picks at d's close; unquoted names wait (bt rules)."""
        st = self.state
        exposure = self.acct.get("exposure", 1.0)          # stock share; the rest goes to BIL
        live = {t: w * exposure for t, w in st["picks_w"].items() if t not in stopped}
        tgt = dict(live)
        rest = 1.0 - sum(live.values())
        if rest > 1e-9:
            tgt[DEFENSIVE] = tgt.get(DEFENSIVE, 0.0) + rest
        names = sorted(set(tgt) | set(st["shares"]))
        price = {t: mk.val(mk.P, t, d) for t in names}
        quoted = {t for t in names if np.isfinite(price[t]) and price[t] > 0}
        wait = [t for t in names if t not in quoted]
        for t in wait:                     # a pick that never trades is dropped like a stop
            if t in st["shares"] or t == DEFENSIVE:
                continue
            st["no_quote"][t] = st["no_quote"].get(t, 0) + 1
            if st["no_quote"][t] >= STALE_EXIT_SESSIONS:
                stopped.add(t)
                self.event(d, "target_dropped", t, f"sessions_without_quote={st['no_quote'].pop(t)}")
        equity = self.equity(mk, d)
        frozen = sum(st["shares"].get(t, 0) * mk.val(mk.Pf, t, d) for t in wait)
        wq = {t: tgt.get(t, 0.0) for t in names if t in quoted}
        total = sum(wq.values())
        room = max(equity - frozen, 0.0)
        scale = room / (total * equity) if total > 0 and total * equity > room else 1.0
        target = {t: math.floor(w * scale * equity / price[t] + 1e-9) for t, w in wq.items()}
        reason = st.get("pending_reason") or "rebalance"
        for t, n in sorted(target.items()):                      # sells first
            q = st["shares"].get(t, 0) - n
            if q > 0:
                st["cash"] += q * price[t] * (1 - COST)
                self.order(d, t, -q, price[t], reason)
                st["shares"][t] = n
        buys = [(t, n - st["shares"].get(t, 0)) for t, n in target.items() if n > st["shares"].get(t, 0)]
        buys.sort(key=lambda x: (-x[1] * price[x[0]], x[0]))
        for t, need in buys:
            unit = price[t] * (1 + COST)
            q = min(need, math.floor(st["cash"] / unit + 1e-9))
            if q < need:
                self.event(d, "buy_cut_for_cash", t, f"wanted={need} bought={max(q, 0)}")
            if q <= 0:
                continue
            st["cash"] -= q * unit
            self.order(d, t, q, price[t], reason)
            st["shares"][t] = st["shares"].get(t, 0) + q
        for t, w in wq.items():
            if w > 0 and target[t] == 0 and t != DEFENSIVE:
                self.event(d, "zero_share_target", t, "allocation below one share")
        st["shares"] = {t: n for t, n in sorted(st["shares"].items()) if n > 0}
        held_stocks = {t for t in st["shares"] if t not in bt.ETFS}
        for t in sorted(held_stocks):                            # stops track real holdings
            st["trackers"].setdefault(t, {"level": 1.0, "peak": 1.0, "since": _d(d)})
        for t in list(st["trackers"]):
            if t not in held_stocks:
                del st["trackers"][t]
        return wait

    # ---------------- run
    def advance(self, mk: Market, now: pd.Timestamp, code_sha: str) -> dict[str, Any]:
        if self.state is None:
            self.genesis(mk, now, code_sha)
            return {"account": self.name, "genesis": True, "processed": 0,
                    "last_session": self.state["last_session"]}
        last = pd.Timestamp(self.state["last_session"])
        if last not in mk.A.index:
            raise Blocked(f"{self.name}: last session {_d(last)} is not in the price data")
        missing = sorted(t for t in self.state["shares"] if t not in mk.A.columns)
        if missing:
            raise Blocked(f"{self.name}: held names without a price file: {','.join(missing)}")
        new = mk.A.index[mk.A.index > last]
        if len(new):
            cal = CALENDAR(last + pd.Timedelta(days=1), new[-1])
            want = pd.DatetimeIndex(cal.index)
            gap, extra = want.difference(new), new.difference(want)
            if len(gap) or len(extra):
                # Never commit past a session the data skipped: it could not be replayed later.
                raise Blocked(f"{self.name}: price sessions after {_d(last)} do not match the NYSE "
                              f"calendar (missing {len(gap)}"
                              f"{' from ' + _d(gap[0]) if len(gap) else ''}, unexpected {len(extra)})")
            g = self.state["genesis"]
            if (self.state["pending_reason"] == "genesis" and g.get("created_utc")
                    and self.state["last_session"] == g["signal_session"]
                    and cal.iloc[0] <= pd.Timestamp(g["created_utc"])):
                raise Blocked(f"{self.name}: the first fill session {_d(new[0])} closed before "
                              f"the account was created")
        prev = last
        for d in new:
            self.step(mk, d, prev)
            prev = d
        return {"account": self.name, "genesis": False, "processed": int(len(new)),
                "last_session": self.state["last_session"]}


# ---------------------------------------------------------------- reports (private)
def account_summary(acc: Account) -> dict[str, Any]:
    st = acc.state
    nav = acc.ledger["nav"]
    out: dict[str, Any] = {
        "account": acc.name, "variant": st["rules"]["variant"],
        "genesis_signal_session": st["genesis"]["signal_session"],
        "last_session": st["last_session"], "sessions": int(len(nav)),
        "positions": len(st["shares"]), "pending": st["pending"],
        "pending_reason": st["pending_reason"],
    }
    if len(nav):
        eq = nav["equity"].astype(float)
        spy = nav["spy_index"].astype(float)
        out.update({
            "equity": float(eq.iloc[-1]), "cash_pct": float(nav["cash"].iloc[-1] / eq.iloc[-1]),
            "return_since_start": float(eq.iloc[-1] / INIT_CASH - 1),
            "spy_return_since_start": float(spy.iloc[-1] - 1),
            "max_drawdown": float((eq / np.maximum.accumulate(np.r_[INIT_CASH, eq.values])[1:] - 1).min()),
        })
        if len(nav) >= 126:
            yrs = (pd.Timestamp(nav["session"].iloc[-1]) - pd.Timestamp(st["genesis"]["signal_session"])).days / 365.25
            out["cagr"] = float((eq.iloc[-1] / INIT_CASH) ** (1 / yrs) - 1) if yrs > 0 else None
    ev = acc.ledger["events"]
    out["stops"] = int((ev["type"] == "stop").sum()) if len(ev) else 0
    return out


def write_reports(root: Path, accounts: list[Account], mk: Market) -> None:
    summ = [account_summary(a) for a in accounts]
    for a in accounts:
        d = pd.Timestamp(a.state["last_session"])
        rows = []
        for t, n in sorted(a.state["shares"].items()):
            px = mk.val(mk.Pf, t, d) if d in mk.A.index else float("nan")
            rows.append({"ticker": t, "shares": n, "price": px, "value": n * px})
        df = pd.DataFrame(rows, columns=["ticker", "shares", "price", "value"])
        eq = a.state["cash"] + df["value"].sum()
        df["weight"] = df["value"] / eq if eq else np.nan
        df.to_csv(a.dir / "holdings_latest.csv", index=False)
        picks = sorted(a.state["picks_w"])
        (a.dir / "picks_latest.txt").write_text("\n".join(picks) + "\n", encoding="utf-8")
    (root / "summary.json").write_text(json.dumps(summ, indent=1) + "\n", encoding="utf-8")
    lines = ["# clean_v2 Paper", "",
             "Forward paper accounts on the clean_v2 rules. $100,000 each, whole shares, "
             "25 bp per side. Research record, not a broker account.", "",
             "| account | rules | start signal | last session | sessions | equity | return | SPY | MDD | positions | pending |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in summ:
        f = (lambda k, fmt: format(s[k], fmt) if s.get(k) is not None else "-")
        lines.append(f"| {s['account']} | {s['variant']} | {s['genesis_signal_session']} | {s['last_session']} | "
                     f"{s['sessions']} | {f('equity', ',.0f')} | {f('return_since_start', '.2%')} | "
                     f"{f('spy_return_since_start', '.2%')} | {f('max_drawdown', '.2%')} | {s['positions']} | "
                     f"{s['pending_reason'] or '-'} |")
    lines += ["", "Files per account: nav.csv, orders.csv, events.csv, picks.csv, holdings_latest.csv, "
              "picks_latest.txt, state.json (written last; the commit marker)."]
    (root / "SUMMARY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- CLI
def recorded_genesis(root: Path) -> dict[str, Any]:
    """Accounts whose genesis is recorded in GENESIS.json (empty before the first commit)."""
    gp = Path(root) / GENESIS_FILE
    return json.loads(gp.read_text(encoding="utf-8"))["accounts"] if gp.exists() else {}


def run(state_dir: Path, mk: Market, now: pd.Timestamp, code_sha: str,
        names: list[str] | None = None) -> list[dict[str, Any]]:
    """Advance every account; all accounts load before any writes, so a block writes nothing.

    Before GENESIS.json exists the accounts start together. After it exists, an account
    with no state that GENESIS.json does not name is new: it starts its own genesis, and if
    that cannot happen yet (prices not through the latest completed session) it waits
    without stopping the others. A named account without state still blocks (in load).
    """
    state_dir.mkdir(parents=True, exist_ok=True)
    gp = state_dir / GENESIS_FILE
    recorded = recorded_genesis(state_dir)
    accounts = [Account(state_dir, n) for n in (names or list(ACCOUNTS))]
    for a in accounts:
        a.load()
    newcomers: set[str] = set()
    if not gp.exists():
        if any(a.state is None for a in accounts) and any(a.state is not None for a in accounts):
            # Only a genesis that never processed a session may be restarted (an interrupted
            # first upload); anything else needs a person.
            if all(a.state is None or a.state["rows"]["nav"] == 0 for a in accounts):
                for a in accounts:
                    a.reset()
                    (a.dir / "state.json").unlink(missing_ok=True)
            else:
                raise Blocked("only some accounts have state")
    else:
        newcomers = {a.name for a in accounts if a.state is None and a.name not in recorded}
    results, live = [], []
    for a in accounts:
        try:
            res = a.advance(mk, now, code_sha)
        except Blocked as exc:
            if a.name not in newcomers:
                raise
            a.state = None
            results.append({"account": a.name, "genesis": False, "processed": 0,
                            "last_session": "", "waiting": str(exc)})
            continue
        results.append(res)
        live.append(a)
    for a in live:
        a.save()
    born = {a.name: a.state["genesis"] for a in live if not gp.exists() or a.name in newcomers}
    if born:                               # written after each account's first commit
        rec = json.loads(gp.read_text(encoding="utf-8")) if gp.exists() else {
            "created_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "code_sha": code_sha, "accounts": {}}
        rec["accounts"] = {**rec["accounts"], **born}
        tmp = state_dir / f".{GENESIS_FILE}.tmp"
        tmp.write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8")
        tmp.replace(gp)
    write_reports(state_dir, live, mk)
    by_name = {a.name: a for a in live}
    for r in results:
        a = by_name.get(r["account"])
        if a is not None:
            r.update(positions=len(a.state["shares"]), pending=a.state["pending"],
                     dropped_uncommitted=a.dropped_uncommitted)
    return results


def held_or_picked(state_dir: Path) -> tuple[str, ...]:
    names: set[str] = set()
    for a in ACCOUNTS:
        sp = state_dir / a / "state.json"
        if sp.exists():
            st = json.loads(sp.read_text(encoding="utf-8"))
            names |= set(st.get("shares", {})) | set(st.get("picks_w", {}))
    return tuple(sorted(names))


def reviewed_child_quotes(state_dir: Path, now: pd.Timestamp) -> set[str]:
    """Prices only: a reviewed entitlement does not make its child selectable."""
    from paper_actions import PINS
    if not PINS:
        return set()
    through = latest_completed_session(now)
    if through is None:
        raise Blocked("missing completed session for action quotes")
    states = []
    for account in ACCOUNTS:
        path = state_dir / account / "state.json"
        if path.exists():
            states.append(json.loads(path.read_text(encoding="utf-8")))
    if not states:
        return set()
    history, *_ = bt.load()
    terms = read_terms(state_dir, history, CALENDAR, through)
    # Keep a held child current after settlement. During catch-up the parent
    # could be acquired before ex-date, even if it isn't held at restore time.
    return {action.child for (day, _), action in terms.items()
            if action.child and any(pd.Timestamp(st["last_session"]) < day
                                    or action.child in st["shares"] for st in states)}


def probe(now: pd.Timestamp) -> str:
    """Latest completed session according to SPY's daily bars (one small request)."""
    import yfinance as yf
    df = yf.download("SPY", period="15d", auto_adjust=False, progress=False)
    idx = pd.DatetimeIndex(pd.to_datetime(df.index).tz_localize(None).normalize())
    done = completed_sessions(idx, now)
    return _d(done[-1]) if len(done) else ""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--state-dir", required=True)
    r.add_argument("--code-sha", default=os.environ.get("GITHUB_SHA", "local"))
    r.add_argument("--now", default=None, help="UTC time to treat as now (tests)")
    p = sub.add_parser("probe")
    p.add_argument("--now", default=None)
    sub.add_parser("accounts", help="print the account names, one per line")
    args = ap.parse_args(argv)
    if args.cmd == "accounts":
        print("\n".join(ACCOUNTS))
        return 0
    now = pd.Timestamp(args.now) if args.now else pd.Timestamp(datetime.now(timezone.utc))
    if now.tzinfo is None:
        now = now.tz_localize("UTC")
    if args.cmd == "probe":
        print(probe(now))
        return 0
    try:
        mk = load_market(now, held_or_picked(Path(args.state_dir)), Path(args.state_dir))
        results = run(Path(args.state_dir), mk, now, args.code_sha)
    except Blocked as exc:
        print(f"[paper] BLOCKED {exc}")
        return 2
    for res in results:   # counts and dates only: no prices or account values in logs
        print("[paper] " + " ".join(f"{k}={v}" for k, v in res.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
