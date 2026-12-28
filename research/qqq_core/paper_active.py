"""Watched Paper account that is managed actively: a core of three ETFs and eight chosen stocks. It places no orders.

Rules are in PAPER_ACTIVE_V1.md. The ledger works like paper_copy.py's: one JSON line per NYSE session, written once,
positions moved by the change of Yahoo's adjusted close. Which stocks to hold and when the market warning is on are
private: a stock list and one rule file come from the private store. The rule file is used only if its SHA-256 is the
one written below, so changing it takes a reviewed change of this file. Logs carry dates and counts only.

Run:  python research/qqq_core/paper_active.py run --ledger <active.jsonl> --inputs <folder> [--code-sha SHA]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paper_copy as copy  # noqa: E402
import paper_core as core  # noqa: E402
from paper_core import Blocked, completed_sessions  # noqa: E402

CORE = {"QQQ": 0.42, "QLD": 0.14, "GLD": 0.14}      # of the whole account; the stocks get the rest
RULES = {"schema": "active_paper_v1", "account": "active", "cash": 100_000.0, "cost": copy.RULES["cost"], "core": CORE, "stocks": 0.30,
         "warning_sha256": "47e66fb2c8fc7276ebfc18fa1ef91db7538a78c30837e83f924814760e625fa0"}
MOST = 0.25               # largest share of the stock part one name may start with
PRICED = 0.9              # share of the listed companies the market breadth needs
OLD = pd.Timedelta(days=110)      # stock lists are replaced every quarter


# ---------------------------------------------------------------- private inputs
def stock_lists(folder: Path) -> list[dict]:
    """The stock lists in the order they were stored; `stored` is the file time, which the workflow takes from Drive."""
    out = []
    for p in folder.glob("stocks_????-??-??.json"):
        try:
            raw = p.read_bytes()
            x = json.loads(raw)
            w, good = x["weights"], x["schema"] == "active_stocks_v1" and p.stem == f"stocks_{x['signal']}" and len(x["names"]) > 0
            good &= len(w) == 8 and abs(sum(w.values()) - 1) < 1e-6 and min(w.values()) > 0 and max(w.values()) < MOST + 1e-6
            good &= not set(w) & {*CORE, "QQQ"}
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise Blocked(f"a stock list cannot be read: {type(exc).__name__}") from exc
        if not good:
            raise Blocked("a stock list does not follow the rules")
        stored = pd.Timestamp(p.stat().st_mtime, unit="s", tz="UTC")
        if stored.tz_localize(None) < pd.Timestamp(x["signal"]):
            raise Blocked("a stock list was stored before its own date")
        out.append({"signal": x["signal"], "weights": w, "names": x["names"], "sha256": hashlib.sha256(raw).hexdigest(), "stored": stored})
    return sorted(out, key=lambda f: (f["signal"], f["stored"]))


def in_use(lines: list[dict], files: list[dict]) -> dict | None:
    """The list of the last stock change. Every list that was used must still be there, byte for byte."""
    have, last = {f["signal"]: f for f in files}, None
    for x in (x["list"] for x in lines if "list" in x):
        last = have.get(x["signal"])
        if last is None or last["sha256"] != x["sha256"]:
            raise Blocked(f"the stock list of {x['signal']} is gone or was changed after it was used")
    return last


class MarketWarning:
    """The private market warning: the share of the stock part to hold after the close of a session, or None without the data."""

    def __init__(self, path: Path, now: pd.Timestamp):
        code = path.read_bytes() if path.exists() else b""
        if hashlib.sha256(code).hexdigest() != RULES["warning_sha256"]:
            raise Blocked("the warning rule is missing or is not the registered one")
        self.rule: dict = {}
        exec(compile(code, "warning_rule", "exec"), self.rule)      # noqa: S102 - the bytes are pinned by the hash above
        self.today, self.kept = now.tz_convert("America/New_York").tz_localize(None).normalize(), {}

    def closes(self, tickers: list[str], days: int) -> pd.DataFrame:
        from yahoo_prices import download
        got = download(tickers, f"{self.today - pd.Timedelta(days=days):%Y-%m-%d}", f"{self.today + pd.Timedelta(days=1):%Y-%m-%d}")
        return pd.DataFrame({t: x["Adj Close"] for t, x in got.items() if "Adj Close" in x})

    def rates(self, ids: list[str]) -> pd.DataFrame:
        from fred_macro import fetch
        out = pd.DataFrame({k: fetch(k).set_index("date")["value"] for k in ids})
        return out.set_axis(pd.to_datetime(out.index)).sort_index()

    def series(self, names: list[str]) -> pd.Series:
        need = self.rule["INPUTS"]
        x = self.closes(list(need["yahoo"].values()), need["days"]).reindex(columns=list(need["yahoo"].values()))
        x.columns = list(need["yahoo"])
        px, n = self.closes(names, need["name_days"]), need["average"]
        average = px.rolling(n).mean()
        known = px.notna() & average.notna()
        breadth = (px > average).where(known).mean(axis=1).where(known.sum(axis=1) >= PRICED * len(names))
        ready = x.notna().all(axis=1) & breadth.reindex(x.index).notna()
        return self.rule["risk"](x, self.rates(need["fred"]), breadth.reindex(x.index)).where(ready)

    def __call__(self, day: pd.Timestamp, stocks: dict) -> float | None:
        if stocks["signal"] not in self.kept:
            self.kept[stocks["signal"]] = self.series(stocks["names"])
        v = self.kept[stocks["signal"]].get(day)
        return None if v is None or pd.isna(v) else float(v)


# ---------------------------------------------------------------- decision
def split(holdings: dict) -> tuple[dict, dict]:
    return {t: v for t, v in holdings.items() if t in CORE}, {t: v for t, v in holdings.items() if t not in CORE}


def settle(prev: dict, lines: list[dict], revised: dict) -> dict:
    """Put later price corrections into the positions they belong to; a name sold since then left its share in the cash."""
    held, cash = dict(prev["holdings"]), prev["cash"]
    for t in {t for v in revised.values() for t in v}:
        money, _ = copy.corrected(lines, {d: {t: v[t]} for d, v in revised.items() if t in v})
        if t in held:
            held[t] += money
        else:
            cash += money
    return prev | {"holdings": held, "cash": cash}


def moved(prev: dict, day: pd.Timestamp, mk: copy.Market) -> dict:
    """The account at the close of `day`, before any trade."""
    at = pd.Timestamp(prev["session"])
    held = {t: v * (mk.ratio(t, day, at) or 1.0) for t, v in prev["holdings"].items()}
    return prev | {"holdings": held, "equity": prev["cash"] + sum(held.values())}


def decide(prev: dict, new: dict | None, risk: float, year_end: bool) -> dict[str, float] | None:
    """Weights to trade to; None when nothing changed. Between events every position runs. `prev` holds the positions at the
    closes they trade at, so that an event of the stock part does not trade the ETFs.

    A new list changes only the names inside the stock part and a warning only moves money between the stocks and cash.
    The two parts are brought back to 70 : 30, and the core to its mix, when the account opens and at the end of a year.
    """
    if prev["holdings"] and not (new or year_end or risk != prev["risk"]):
        return None
    etfs, stocks = split(prev["holdings"])
    whole = year_end or not prev["holdings"]
    part = RULES["stocks"] if whole else (sum(stocks.values()) + prev["cash"]) / prev["equity"]
    base = CORE if whole else {t: v / prev["equity"] for t, v in etfs.items()}
    mix = new["weights"] if new else {t: v / sum(stocks.values()) for t, v in stocks.items()}
    return {**base, **{t: w * part * risk for t, w in mix.items()}}


def parts(prev: dict, fixed: dict, line: dict) -> dict:
    """Growth of 1 dollar in the core and in the stock part (with its cash), after the cost of their own trades.
    `fixed` is `prev` with the price corrections found today, which count as growth of today."""
    out, was = {}, prev.get("parts", {"core": 1.0, "stocks": 1.0})
    grown = {t: v * line["ratio"][t] for t, v in fixed["holdings"].items()}
    left = 1 - line["cost"] / (line["equity"] + line["cost"])
    for k, i, cash in (("core", 0, 0.0), ("stocks", 1, 1.0)):
        a, b, now = (split(x)[i] for x in (prev["holdings"], grown, line["holdings"]))
        start, end = sum(a.values()) + cash * prev["cash"], sum(b.values()) + cash * fixed["cash"]
        cost = RULES["cost"] * sum(abs(now.get(t, 0.0) / left - b.get(t, 0.0)) for t in {*now, *b}) if line["cost"] else 0.0
        size = (sum(now.values()) + cash * line["cash"]) / left
        out[k] = was[k] * (end / start if prev["holdings"] else 1.0) * (1 - (cost / size if size else 0.0))
    return out


def advance(lines: list[dict], mk: copy.Market, files: list[dict], warning, now: pd.Timestamp):
    """Yield the line of every completed session after the last one, in order; stop where a price may still arrive."""
    if not files:
        if lines:
            raise Blocked("the stock lists are gone")
        return
    today = now.tz_convert("America/New_York").tz_localize(None).normalize()
    opened = min(f["stored"] for f in files)
    first = pd.Timestamp(lines[-1]["session"]) if lines else opened.tz_localize(None).normalize() - pd.Timedelta(days=10)
    closes = core.CALENDAR(first, today + pd.Timedelta(days=10))
    cal = pd.DatetimeIndex(closes.index)
    done = completed_sessions(cal, now)
    late = lambda d: now - closes[d] > core.LATE  # noqa: E731
    lines, last = list(lines), in_use(lines, files)
    # The account opens at the last close before the first list was stored.
    todo = [d for d in done if d > first] if lines else [d for d in done if d >= max(c for c in done if closes[c] <= opened)]
    revised = copy.revisions(lines, mk) if lines and todo else {}
    for d in todo:
        if not mk.has("QQQ", d):
            if late(d):
                raise Blocked(f"no QQQ price for {d:%Y-%m-%d} long after its close")
            return
        if not lines:
            line = {"session": f"{d:%Y-%m-%d}", "rules": RULES, "holdings": {}, "cash": RULES["cash"], "equity": RULES["cash"],
                    "qqq_index": 1.0, "risk": 1.0, "parts": {"core": 1.0, "stocks": 1.0}}
        else:
            # A list counts from the first close after it was stored. The warning is the one of the close before the trade.
            prev, at = lines[-1], pd.Timestamp(lines[-1]["session"])
            new = next((f for f in reversed(files) if f["stored"] < closes[d] and (last is None or f["signal"] > last["signal"])), None)
            risk = warning(at, new or last)
            if risk is None:
                if late(d):
                    raise Blocked(f"the market data of {at:%Y-%m-%d} are incomplete")
                return
            money, index = copy.corrected(lines, revised)
            fixed = settle(prev, lines, revised)
            w = decide(moved(fixed, d, mk), new, risk, cal[cal > at][0].year != at.year)
            fixed["decision"] = w and {"signal": prev["session"], "weights": w}
            odd = copy.unsettled(fixed, d, mk)
            if odd and not late(d):
                return
            gone = [t for t in {*prev["holdings"], *(w or {})} if not mk.has(t, d)]      # lost today or earlier
            if len(gone) > 2 or set(gone) & set(CORE):
                raise Blocked(f"{len(gone)} names have no price for {d:%Y-%m-%d}")
            if abs(money) > copy.MAX_REVISION * prev["equity"]:
                raise Blocked("later price corrections are too large to accept unseen")
            line = copy.step(fixed, d, mk, 0.0, index, revised)
            line |= {"risk": risk if w else prev["risk"], "parts": parts(prev, fixed, line)} | ({"revision": money} if revised else {})
            revised = {}
            if new:
                line["list"] = {k: new[k] for k in ("signal", "sha256")} | {"stored_at_utc": new["stored"].isoformat(timespec="seconds")}
                last = new
        line |= {"decision": None, "month_end": bool(cal[cal > d][0].month != d.month)}
        lines.append(line)
        yield line


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["run"])
    ap.add_argument("--ledger", type=Path, required=True)
    ap.add_argument("--inputs", type=Path, required=True)
    ap.add_argument("--code-sha", default=os.environ.get("GITHUB_SHA", "local"))
    a = ap.parse_args(argv)
    now = pd.Timestamp(datetime.now(timezone.utc))
    try:
        lines, files, new = core.load(a.ledger, RULES), stock_lists(a.inputs), 0
        mk = copy.Market((pd.Timestamp(lines[-1]["session"]) if lines else now.tz_localize(None).normalize()) - copy.WINDOW)
        for x in advance(lines, mk, files, MarketWarning(a.inputs / "warning_v1.py", now), now):      # saved one by one: a later stop keeps them
            core.append(a.ledger, [x | {"recorded_at_utc": now.isoformat(timespec="seconds"), "code_sha": a.code_sha}])
            new += 1
        lines = core.load(a.ledger, RULES)
        print(f"[active_paper] new_sessions={new} last={lines[-1]['session'] if lines else 'none'} sessions={len(lines)} stock_lists={len(files)} "
              f"trades={sum('signal' in x for x in lines)} closes_from_alpaca={mk.lent}")
        if files and now.tz_localize(None) - pd.Timestamp(files[-1]["signal"]) > OLD:
            print("::warning::[active_paper] the stock list is more than a quarter old")
    except Blocked as exc:
        print(f"::error::[active_paper] BLOCKED {exc}")
        return 2
    except Exception as exc:      # noqa: BLE001 - a traceback could print names; the type and line are enough to look
        tb = exc.__traceback__
        while tb.tb_next and tb.tb_next.tb_frame.f_code.co_filename == __file__:
            tb = tb.tb_next
        print(f"::error::[active_paper] {type(exc).__name__} at line {tb.tb_lineno}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
