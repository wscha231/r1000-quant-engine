"""Core Paper: a forward, append-only paper account that holds the approved target, QQQ 100%.

Rules are in PAPER_CORE_V1.md. The ledger is one JSON line per NYSE session. The last line is the whole
state, so replacing one file commits a run and there is nothing to repair after an interrupted one. Lines
already written are never changed. The ledger stays in the private store; logs carry dates and counts only.

Run:  python research/qqq_core/paper_core.py run --ledger <qqq100.jsonl> [--code-sha SHA]
      python research/qqq_core/paper_core.py replay --start 2015-12-31   # check on past prices, writes nothing
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("CLEAN_V2_OUT", str(Path(tempfile.gettempdir()) / "clean_v2_bt"))  # paper.py's import makes it
sys.path.insert(0, str(ROOT / "research" / "clean_v2"))
from paper import Blocked, completed_sessions, nyse_calendar  # noqa: E402

TARGET = {"QQQ": 1.0}              # changed only with the owner's approval; every decision records it
RULES = {"schema": "core_paper_v1", "account": "qqq100", "ticker": "QQQ", "cash": 100_000.0, "cost": 0.0025}
CALENDAR = nyse_calendar           # the tests substitute a weekday calendar
PRICE_TOL = 0.005                  # a recorded close and the same close today may differ by this much
ADJ_TOL = 0.0005                   # dividends and splits must explain the adjusted close this closely
LATE = pd.Timedelta("36h")         # a close still missing after this long is an error, not a delay


def fetch(start: pd.Timestamp) -> pd.DataFrame:
    import yfinance as yf          # imported lazily: optional dependency
    return yf.Ticker(RULES["ticker"]).history(start=start.strftime("%Y-%m-%d"), auto_adjust=False, actions=True)


def as_traded(raw: pd.DataFrame) -> pd.DataFrame:
    """Close, dividend and split ratio as they stood on the day (Yahoo restates them for later splits)."""
    raw = raw.copy()
    raw.index = pd.DatetimeIndex(pd.to_datetime(raw.index)).tz_localize(None).normalize()
    raw = raw[raw["Close"].notna() & raw["Adj Close"].notna()]      # without both, the session waits for its price
    if raw.empty or raw.index.has_duplicates or not raw.index.is_monotonic_increasing:
        raise Blocked("price table is empty or out of order")
    split = raw["Stock Splits"].where(raw["Stock Splits"] > 0, 1.0)
    later = split[::-1].cumprod()[::-1] / split
    px = pd.DataFrame({"price": raw["Close"] * later, "dividend": raw["Dividends"] * later, "split": split})
    total = (px["price"] + px["dividend"]) * px["split"] / px["price"].shift()
    gap = (total - raw["Adj Close"] / raw["Adj Close"].shift()).abs()
    bad = gap.index[1:][~(gap.iloc[1:] <= ADJ_TOL)]                 # a value that cannot be checked is also bad
    if len(bad):
        raise Blocked(f"dividend or split data disagree with the adjusted close on {bad[0]:%Y-%m-%d}")
    return px


def load(path: Path, rules: dict = RULES) -> list[dict]:
    if not path.exists():
        return []
    try:
        lines = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
        days = [x["session"] for x in lines]
    except (ValueError, KeyError) as exc:
        raise Blocked(f"ledger is not readable: {type(exc).__name__}") from exc
    if not lines or lines[0].get("rules") != rules or days != sorted(set(days)):
        raise Blocked("ledger is empty, out of order, or was written under other rules")
    return lines


def append(path: Path, new: list[dict]) -> None:
    """Old text plus the new lines, swapped in as one file."""
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(old + "".join(json.dumps(x, sort_keys=True) + "\n" for x in new), encoding="utf-8")
    tmp.replace(path)


def late_dividends(lines: list[dict], px: pd.DataFrame) -> dict[str, float]:
    """Dividends per share that Yahoo now shows for a recorded session but did not show when it was recorded."""
    paid: dict[str, float] = {}
    for x in lines:
        for d, v in [(x["session"], x.get("dividend", 0.0)), *x.get("late_dividends", {}).items()]:
            paid[d] = paid.get(d, 0.0) + v
    return {d: float(v) - paid[d] for d, v in zip(px.index.strftime("%Y-%m-%d"), px["dividend"])
            if d in paid and d != lines[0]["session"] and v - paid[d] > 5e-4}


def step(prev: dict, day: pd.Timestamp, row: pd.Series, month_end: bool, late: dict[str, float],
         held: dict[str, int], value: dict[str, float]) -> dict:
    """One session: split, dividends, then the order decided at an earlier close, filled at this close.

    `held` and `value` give, per recorded session, the shares owned going into it and its close plus dividend. A late
    dividend reaches the account as cash now; the benchmark gets what reinvesting it on its own day would have added.
    """
    price, split, div = float(row["price"]), float(row["split"]), float(row["dividend"])
    whole = prev["shares"] * split
    shares = math.floor(whole + 1e-9)
    cash = prev["cash"] + (whole - shares) * price + shares * div + sum(held[d] * v for d, v in late.items())
    out = {"session": f"{day:%Y-%m-%d}", "price": price, "split": split, "dividend": div, "bought": 0, "cost": 0.0}
    if prev["decision"]:
        n = math.floor(cash / (price * (1 + RULES["cost"])))
        out |= {"bought": n, "cost": n * price * RULES["cost"], "signal": prev["decision"]["signal"]}
        shares, cash = shares + n, cash - n * price * (1 + RULES["cost"])
    if late:
        out["late_dividends"] = late
    index = prev["qqq_index"] * (price + div) * split / prev["price"]
    index *= math.prod(1 + v / value[d] for d, v in late.items())
    return out | {"shares": shares, "cash": cash, "equity": cash + shares * price, "qqq_index": index,
                  "decision": {"signal": out["session"], "target": TARGET} if month_end else None}


def advance(lines: list[dict], px: pd.DataFrame, now: pd.Timestamp,
            start: pd.Timestamp | None = None) -> tuple[list[dict], list[pd.Timestamp]]:
    """New ledger lines for every completed session after the last one, in order, and the sessions still unpriced."""
    today = now.tz_convert("America/New_York").tz_localize(None).normalize()
    first = pd.Timestamp(lines[-1]["session"]) if lines else (start or today - pd.Timedelta(days=10))
    cal = pd.DatetimeIndex(CALENDAR(first, today + pd.Timedelta(days=10)).index)
    done = completed_sessions(cal, now)
    new: list[dict] = []
    if lines:
        last = lines[-1]
        if first not in px.index:
            raise Blocked(f"no price now for the recorded session {last['session']}")
        for x in lines:
            d = pd.Timestamp(x["session"])
            if d in px.index and abs(px.at[d, "price"] / x["price"] - 1) > PRICE_TOL:
                raise Blocked(f"the recorded close of {x['session']} does not match the prices now")
        late = late_dividends(lines, px)
        todo = [d for d in done if d > first]
    else:
        begin = done[0] if start is not None else done[-1]
        if begin not in px.index:
            return [], [begin]
        last = {"session": f"{begin:%Y-%m-%d}", "rules": RULES, "month_end": bool(cal[cal > begin][0].month != begin.month),
                "price": float(px.at[begin, "price"]), "shares": 0,
                "cash": RULES["cash"], "equity": RULES["cash"], "qqq_index": 1.0,
                "decision": {"signal": f"{begin:%Y-%m-%d}", "target": TARGET}}
        new, late, todo = [last], {}, [d for d in done if d > begin]
    held = {b["session"]: a["shares"] for a, b in zip(lines, lines[1:])}
    value = {x["session"]: x["price"] + x.get("dividend", 0.0) for x in lines}
    for i, d in enumerate(todo):
        if d not in px.index:       # never skip a session: stop here and continue on the next run
            return new, todo[i:]
        following = cal[cal > d][0]
        last = step(last, d, px.loc[d], following.month != d.month, late, held, value)
        new.append(last)
        late = {}
    return new, []


def stats(lines: list[dict]) -> dict:
    eq = pd.Series([x["equity"] for x in lines]) / RULES["cash"]
    q = pd.Series([x["qqq_index"] for x in lines])
    years = (pd.Timestamp(lines[-1]["session"]) - pd.Timestamp(lines[0]["session"])).days / 365.25
    out = {"start": lines[0]["session"], "last": lines[-1]["session"], "years": years,
           "month_ends": sum(bool(x["decision"]) for x in lines[1:])}
    for k, s in (("account", eq), ("qqq", q)):
        out[k] = {"return": s.iloc[-1] - 1, "mdd": (s / s.cummax() - 1).min(),
                  "cagr": s.iloc[-1] ** (1 / years) - 1 if years >= 1 else None}
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--ledger", type=Path, required=True)
    r.add_argument("--code-sha", default=os.environ.get("GITHUB_SHA", "local"))
    p = sub.add_parser("replay")
    p.add_argument("--start", default="2015-12-31")
    a = ap.parse_args(argv)
    now = pd.Timestamp(datetime.now(timezone.utc))
    try:
        if a.cmd == "replay":
            start = pd.Timestamp(a.start)
            new, waiting = advance([], as_traded(fetch(start)), now, start)
            print(json.dumps(stats(new), indent=1), "waiting:", len(waiting))
            return 0
        lines = load(a.ledger)
        back = pd.Timestamp(lines[-1]["session"]) if lines else now.tz_localize(None).normalize()
        new, waiting = advance(lines, as_traded(fetch(back - pd.Timedelta(days=45))), now)
        stamp = {"recorded_at_utc": now.isoformat(timespec="seconds"), "code_sha": a.code_sha}
        if new:
            append(a.ledger, [x | stamp for x in new])
        lines = load(a.ledger)
        print(f"[core_paper] new_sessions={len(new)} last={lines[-1]['session'] if lines else 'none'} "
              f"sessions={len(lines)} waiting_for_price={len(waiting)}")
        if waiting and now - CALENDAR(waiting[0], waiting[0]).iloc[0] > LATE:
            raise Blocked(f"no price for {waiting[0]:%Y-%m-%d} long after its close")
    except Blocked as exc:
        print(f"::error::[core_paper] BLOCKED {exc}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
