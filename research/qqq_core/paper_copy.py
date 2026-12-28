"""Watched Paper account that copies Duquesne Family Office's 13F filings. It places no orders and never changes the target.

Rules are in PAPER_COPY_V1.md. The ledger works like paper_core.py's: one JSON line per NYSE session, written once.
Positions are dollar values moved by the change of Yahoo's adjusted close, as in the backtest, so dividends and splits
need no bookkeeping. Logs carry dates and counts only; names and values stay in the private ledger.

Run:  python research/qqq_core/paper_copy.py run --ledger <duquesne.jsonl> [--code-sha SHA]
      python research/qqq_core/paper_copy.py replay --start 2025-12-31    # check on past prices, writes nothing
"""
from __future__ import annotations

import argparse
import io
import json
import logging
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[2] / "data_system" / "collectors")]
import alpaca_closes  # noqa: E402
import paper_core as core  # noqa: E402
from paper_core import Blocked, completed_sessions  # noqa: E402

RULES = {"schema": "copy_paper_v1", "account": "duquesne", "cik": "0001536411", "cash": 100_000.0, "cost": 0.0025}
PRICE_TOL = 0.02          # reported value / shares must match the quarter-end close this closely
MIN_COVER = 0.8           # share of the reported stock value that must be identified
MAX_AGE = pd.Timedelta(days=150)      # a quarter older than this at a decision means the manager stopped filing
JUMP = math.log(1.5)      # a larger one-day move may be a split Yahoo has not finished; look again before using it
MAX_REVISION = 0.2        # later corrections worth more than this share of the account need a person
WINDOW, RECHECK = pd.Timedelta(days=200), pd.Timedelta(days=45)    # prices fetched; recorded sessions compared again


# ---------------------------------------------------------------- sources
def filings(cik: str = RULES["cik"]) -> pd.DataFrame:
    """First original 13F-HR of every quarter: accession, period, filed."""
    from common import get_with_retry, sec_session
    r = get_with_retry(sec_session(), f"https://data.sec.gov/submissions/CIK{cik}.json").json()["filings"]["recent"]
    d = pd.DataFrame({"form": r["form"], "accession": r["accessionNumber"], "period": r["reportDate"], "filed": r["filingDate"]})
    return originals(d)


def originals(d: pd.DataFrame) -> pd.DataFrame:
    d = d[d["form"] == "13F-HR"].drop(columns="form")
    d = d.assign(period=pd.to_datetime(d["period"]), filed=pd.to_datetime(d["filed"]))
    return d.sort_values(["filed", "accession"]).drop_duplicates("period").reset_index(drop=True)


def holdings(accession: str, cik: str = RULES["cik"]) -> pd.DataFrame:
    from common import get_with_retry, sec_session
    url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/{accession}.txt"
    return long_shares(get_with_retry(sec_session(), url).text)


def long_shares(text: str) -> pd.DataFrame:
    """CUSIP -> value and shares of the share positions; options and bonds are left out."""
    block = next((b for b in re.findall(r"<XML>\s*(.*?)\s*</XML>", text, re.S) if re.search(r"<(\w+:)?infoTable[ >]", b)), None)
    if block is None:
        raise Blocked("the filing has no information table")
    rows = []
    for e in ET.fromstring(block.encode()):
        x = {c.tag.split("}")[-1]: (c.text or "").strip() for c in e.iter()}
        if x["sshPrnamtType"] == "SH" and not x.get("putCall"):
            rows.append((x["cusip"].upper().zfill(9), float(x["value"]), float(x["sshPrnamt"])))
    d = pd.DataFrame(rows, columns=["cusip", "value", "shares"]).groupby("cusip").sum()
    return d[(d["value"] > 0) & (d["shares"] > 0)]


def symbols(files: int = 4) -> dict[str, str]:
    """CUSIP -> newest ticker in the last SEC fails-to-deliver files."""
    import sec_fails_prices as sec
    from common import get_with_retry, sec_session
    s, out = sec_session(), {}
    links = sec.published(get_with_retry(s, sec.PAGE).text)
    for name in sorted(links)[-files:]:
        with zipfile.ZipFile(io.BytesIO(get_with_retry(s, links[name]).content)) as z:
            for line in z.read(z.namelist()[0]).decode("latin1").splitlines()[1:]:
                p = line.split("|")
                if len(p) >= 6 and p[2]:
                    out[p[1].upper()] = p[2].replace(".", "-").replace("/", "-")
    return out


class Market:
    """Yahoo tables (Close, Adj Close, Stock Splits), fetched once per ticker and run. No table means no price.

    A last close that Yahoo has not filled yet comes from Alpaca, if its key is set; `lent` counts those tables.
    """

    def __init__(self, start: pd.Timestamp):
        self.start, self.kept, self.lent, self.alpaca = start, {}, 0, True
        now = pd.Timestamp(datetime.now(timezone.utc))
        today = now.tz_localize(None).normalize()
        self.last = completed_sessions(pd.DatetimeIndex(core.CALENDAR(today - pd.Timedelta(days=10), today).index), now)[-1]
        logging.getLogger("yfinance").setLevel(logging.CRITICAL)        # it prints ticker names

    def fetch(self, ticker: str) -> pd.DataFrame:
        import yfinance as yf
        try:
            return yf.Ticker(ticker).history(start=self.start.strftime("%Y-%m-%d"), auto_adjust=False, actions=True)
        except Exception:      # noqa: BLE001 - whatever failed, the price is missing and the session waits for it
            return pd.DataFrame()

    def table(self, ticker: str) -> pd.DataFrame:
        if ticker not in self.kept:
            x = self.fetch(ticker)
            if len(x):
                one, got = {ticker: x.set_axis(pd.DatetimeIndex(x.index).tz_localize(None).normalize())}, None
                if self.alpaca:
                    got = alpaca_closes.fill(one, self.last)
                    self.alpaca = got is not None       # after a failure it is not asked again in this run
                x = one[ticker]
                x = x[x["Close"].notna() & x["Adj Close"].notna()].copy()
                self.lent += self.last in x.index and bool(got)
            self.kept[ticker] = x
        return self.kept[ticker]

    def has(self, ticker: str, day: pd.Timestamp) -> bool:
        return day in self.table(ticker).index

    def ratio(self, ticker: str, day: pd.Timestamp, before: pd.Timestamp) -> float | None:
        """Total return from the last price up to `before` to the close of `day`."""
        x = self.table(ticker)
        if day not in x.index or not len(x.loc[:before]):
            return None
        return float(x.at[day, "Adj Close"] / x.loc[:before, "Adj Close"].iloc[-1])

    def as_traded(self, ticker: str, day: pd.Timestamp) -> float | None:
        """The last close up to `day` in the shares of that day (Yahoo restates closes for later splits)."""
        x = self.table(ticker)
        if not len(x) or not len(x.loc[:day]):
            return None
        later = x.loc[x.index > day, "Stock Splits"]
        return float(x.loc[:day, "Close"].iloc[-1] * later[later > 0].prod())


class Source:
    """The three SEC lookups, each made once per run and only when a decision needs it."""

    def __init__(self):
        self.kept: dict = {}

    def get(self, key, load):
        if key not in self.kept:
            self.kept[key] = load()
        return self.kept[key]

    def filings(self) -> pd.DataFrame:
        return self.get("filings", filings)

    def holdings(self, accession: str) -> pd.DataFrame:
        return self.get(accession, lambda: holdings(accession))

    def symbols(self) -> dict[str, str]:
        return self.get("symbols", symbols)


# ---------------------------------------------------------------- decision
def decide(day: pd.Timestamp, src: Source, mk: Market, checked: str | None = None) -> tuple[dict, list[str]]:
    """Target after the close of `day`, and the names that have no price for that day. `checked`: the filing in use.

    Newest quarter filed before `day`; its shares are kept, so each weight moves with the price since the quarter ended.
    """
    f = src.filings()
    f = f[f["filed"] < day].sort_values("period")
    if f.empty or day - f["period"].iloc[-1] > MAX_AGE:
        raise Blocked("no recent 13F filing")
    q = f.iloc[-1]
    h, names = src.holdings(q["accession"]), src.symbols()
    h = h[h["value"] > 0].assign(ticker=[names.get(c) for c in h.index])
    seen = {c: mk.as_traded(t, q["period"]) if t else None for c, t in h["ticker"].items()}
    match = {}
    for scale in (1.0, 1000.0):        # some managers still report thousands of dollars
        match[scale] = [c for c, p in seen.items() if p and abs(h.at[c, "value"] * scale / h.at[c, "shares"] / p - 1) <= PRICE_TOL]
    good = h.loc[max(match.values(), key=lambda m: h.loc[m, "value"].sum())]
    cover = float(good["value"].sum() / h["value"].sum())
    if cover < MIN_COVER and q["accession"] != checked:      # a filing that passed once may lose names to mergers
        raise Blocked(f"only {cover:.0%} of the reported stock value could be identified")
    w = good.groupby("ticker")["value"].sum()
    move = {t: mk.ratio(t, day, q["period"]) for t in w.index}
    missing = [t for t, r in move.items() if r is None] + [t for t in h["ticker"] if t and not len(mk.table(t))]
    w = (w * pd.Series(move, dtype=float)).dropna()
    w = w / w.sum()
    return {"signal": f"{day:%Y-%m-%d}", "accession": q["accession"], "period": f"{q['period']:%Y-%m-%d}",
            "filed": f"{q['filed']:%Y-%m-%d}", "reported": len(h), "cover": cover,
            "weights": {t: float(v) for t, v in sorted(w.items())}}, missing


# ---------------------------------------------------------------- one session
def recorded(lines: list[dict]) -> dict[tuple[str, str], float]:
    """(session, ticker) -> the move in the ledger, with later corrections applied."""
    known: dict[tuple[str, str], float] = {}
    for x in lines:
        known |= {(x["session"], t): r for t, r in x.get("ratio", {}).items()}
        known |= {(d, t): r for d, v in x.get("revised", {}).items() for t, r in v.items()}
    return known


def revisions(lines: list[dict], mk: Market) -> dict[str, dict[str, float]]:
    """Recorded moves that Yahoo now shows differently (a late dividend, split or close): session -> ticker -> move now."""
    before, since = {b["session"]: a["session"] for a, b in zip(lines, lines[1:])}, pd.Timestamp(lines[-1]["session"]) - RECHECK
    out: dict[str, dict[str, float]] = {}
    for (d, t), r in recorded(lines).items():
        now = mk.ratio(t, pd.Timestamp(d), pd.Timestamp(before[d])) if pd.Timestamp(d) >= since else None
        if now is not None and abs(now - r) > core.ADJ_TOL:
            out.setdefault(d, {})[t] = now
    return out


def corrected(lines: list[dict], revised: dict) -> tuple[float, float]:
    """Dollars the corrections are worth to the account, and the factor for the QQQ index.

    Between two trades a position grows by the product of its moves. A close that arrives late changes the move of its own
    session and the opposite way that of the next one, so whole stretches are compared, not single sessions.
    """
    old = recorded(lines)
    new = old | {(d, t): r for d, v in revised.items() for t, r in v.items()}
    money, index, start, grown = 0.0, 1.0, {}, {}
    settle = lambda: sum(start[t] * (b - a) for t, (a, b) in grown.items())  # noqa: E731
    for x in lines[1:]:
        d = x["session"]
        grown = {t: (a * old[(d, t)], b * new[(d, t)]) for t, (a, b) in grown.items()}
        index *= new[(d, "QQQ")] / old[(d, "QQQ")]
        if "signal" in x:      # traded at this close, after the day's move
            money += settle()
            start, grown = x["holdings"], {t: (1.0, 1.0) for t in x["holdings"]}
    return money + settle(), index


def step(prev: dict, day: pd.Timestamp, mk: Market, money: float, index: float, revised: dict) -> dict:
    """Move every position by its total return, then trade the decision of the previous close at this close."""
    at = pd.Timestamp(prev["session"])
    move = {t: mk.ratio(t, day, at) for t in [*prev["holdings"], "QQQ"]}
    stale = sorted(t for t, r in move.items() if r is None)
    ratio = {t: 1.0 if r is None else r for t, r in move.items()}
    held = {t: v * ratio[t] for t, v in prev["holdings"].items()}
    cash = prev["cash"] + money
    out = {"session": f"{day:%Y-%m-%d}", "ratio": ratio, "qqq_index": prev["qqq_index"] * ratio["QQQ"] * index,
           "stale": stale, "traded": 0.0, "cost": 0.0}
    if prev["decision"]:
        equity = cash + sum(held.values())
        w = {t: v for t, v in prev["decision"]["weights"].items() if mk.has(t, day)}      # no price: not bought, stays cash
        traded = sum(abs(w.get(t, 0.0) * equity - held.get(t, 0.0)) for t in {*w, *held})
        cost = traded * RULES["cost"]
        out |= {"traded": traded, "cost": cost, "signal": prev["decision"]["signal"]}
        held = {t: v * (equity - cost) for t, v in w.items()}
        cash = (equity - cost) * (1 - sum(w.values()))
        out["stale"] = []
    if revised:
        out |= {"revised": revised, "revision": money}
    return out | {"holdings": held, "cash": cash, "equity": cash + sum(held.values())}


def unsettled(prev: dict, day: pd.Timestamp, mk: Market) -> list[str]:
    """Names whose close of `day` is missing for the first time, or moved so much that it may be an unfinished split."""
    at, need = pd.Timestamp(prev["session"]), {*prev["holdings"], *(prev["decision"] or {}).get("weights", {})}
    gone = [t for t in sorted(need) if not mk.has(t, day) and t not in prev.get("stale", [])]
    move = {t: mk.ratio(t, day, at) for t in prev["holdings"]}
    return gone + [t for t, r in move.items() if r is not None and abs(math.log(r)) > JUMP]


def advance(lines: list[dict], mk: Market, src: Source, now: pd.Timestamp, start: pd.Timestamp | None = None):
    """Yield the line of every completed session after the last one, in order; stop where a price may still arrive."""
    today = now.tz_convert("America/New_York").tz_localize(None).normalize()
    first = pd.Timestamp(lines[-1]["session"]) if lines else (start or today - pd.Timedelta(days=10))
    closes = core.CALENDAR(first, today + pd.Timedelta(days=10))
    cal = pd.DatetimeIndex(closes.index)
    done = completed_sessions(cal, now)
    late = lambda d: now - closes[d] > core.LATE  # noqa: E731
    lines = list(lines)
    todo = [d for d in done if d > first] if lines else list(done if start is not None else done[-1:])
    revised = revisions(lines, mk) if lines and todo else {}        # what this run records cannot differ within the run
    for d in todo:
        month_end = cal[cal > d][0].month != d.month
        if not mk.has("QQQ", d):
            if late(d):
                raise Blocked(f"no QQQ price for {d:%Y-%m-%d} long after its close")
            return
        if lines:
            prev = lines[-1]
            odd = unsettled(prev, d, mk)
            if odd and not late(d):
                return
            gone = sum(not mk.has(t, d) for t in odd)
            if gone > max(3, len(prev["holdings"]) / 4):
                raise Blocked(f"{gone} names have no price for {d:%Y-%m-%d}")
            money, index = corrected(lines, revised)
            if abs(money) > MAX_REVISION * prev["equity"]:
                raise Blocked("later price corrections are too large to accept unseen")
            line, revised = step(prev, d, mk, money, index, revised), {}
        else:
            line = {"session": f"{d:%Y-%m-%d}", "rules": RULES, "month_end": bool(month_end), "holdings": {},
                    "cash": RULES["cash"], "equity": RULES["cash"], "qqq_index": 1.0}
        line["decision"] = None
        if month_end or not lines:
            used = [x["decision"]["accession"] for x in lines if x["decision"]]
            line["decision"], missing = decide(d, src, mk, used[-1] if used else None)
            if missing and not late(d):
                return
            if len(missing) > max(3, line["decision"]["reported"] / 4):
                raise Blocked(f"{len(missing)} reported names have no price for {d:%Y-%m-%d}")
        lines.append(line)
        yield line


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--ledger", type=Path, required=True)
    r.add_argument("--code-sha", default=os.environ.get("GITHUB_SHA", "local"))
    p = sub.add_parser("replay")
    p.add_argument("--start", default="2025-12-31")
    a = ap.parse_args(argv)
    now = pd.Timestamp(datetime.now(timezone.utc))
    try:
        if a.cmd == "replay":
            start = pd.Timestamp(a.start)
            lines = list(advance([], Market(start - WINDOW), Source(), now, start))
            made = [x["decision"] for x in lines if x["decision"]]
            print(json.dumps(core.stats(lines), indent=1), "lowest identified share:", round(min(d["cover"] for d in made), 3),
                  "names:", [len(d["weights"]) for d in made])
            return 0
        lines, new = core.load(a.ledger, RULES), 0
        mk = Market((pd.Timestamp(lines[-1]["session"]) if lines else now.tz_localize(None).normalize()) - WINDOW)
        for x in advance(lines, mk, Source(), now):      # saved one by one: a later stop keeps them
            core.append(a.ledger, [x | {"recorded_at_utc": now.isoformat(timespec="seconds"), "code_sha": a.code_sha}])
            new += 1
        lines = core.load(a.ledger, RULES)
        print(f"[copy_paper] new_sessions={new} last={lines[-1]['session'] if lines else 'none'} sessions={len(lines)} "
              f"names={len(lines[-1]['holdings']) if lines else 0} unpriced={len(lines[-1].get('stale', [])) if lines else 0} "
              f"closes_from_alpaca={mk.lent}")
    except Blocked as exc:
        print(f"::error::[copy_paper] BLOCKED {exc}")
        return 2
    except Exception as exc:      # noqa: BLE001 - a traceback could print names; the type and line are enough to look
        tb = exc.__traceback__
        while tb.tb_next and tb.tb_next.tb_frame.f_code.co_filename == __file__:
            tb = tb.tb_next
        print(f"::error::[copy_paper] {type(exc).__name__} at line {tb.tb_lineno}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
