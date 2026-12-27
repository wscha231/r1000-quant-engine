"""Watched Paper account: QQQ 100%, and part of it in short Treasury bills and gold while a market warning is on. No orders are placed.

Rules are in PAPER_GUARD_V1.md. The warning is the registered one of exposure_v2.py without its 2x step: QQQ below its
ten-month average while unemployment is higher than a year ago. The ledger works like paper_copy.py's: one JSON line per
NYSE session, written once, positions moved by the change of Yahoo's adjusted close. Every month-end line keeps the
numbers the state was decided on, and every trade line keeps shares and prices. Logs carry dates and counts only.

Run:  python research/qqq_core/paper_guard.py run --ledger <guard.jsonl> [--code-sha SHA]
      python research/qqq_core/paper_guard.py replay --start 2007-05-31    # check on past prices, writes nothing
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exposure_v2  # noqa: E402
import paper_copy as copy  # noqa: E402
import paper_core as core  # noqa: E402
from paper_core import Blocked, completed_sessions  # noqa: E402

WEIGHTS = {"normal": {"QQQ": 1.0}, "warning": {"QQQ": 0.5, "BIL": 0.25, "GLD": 0.25},
           "early": {"QQQ": 0.75, "BIL": 0.125, "GLD": 0.125}}
RULES = {"schema": "guard_paper_v1", "account": "guard", "weights": WEIGHTS, "cash": 100_000.0, "cost": copy.RULES["cost"]}
NEEDED = ("QQQ", "BIL", "GLD")
STATES = {exposure_v2.UP: "normal", exposure_v2.NORMAL: "normal", exposure_v2.WARNING: "warning", exposure_v2.EARLY: "early"}
JOBLESS, OLDEST = "UNRATENSA", 3         # the newest unemployment month may be this many months old
WINDOW = pd.Timedelta(days=420)          # prices for ten month-ends


@dataclass(frozen=True)
class Plan:
    """What an account holds in each state. `monthly` restores the weights after every month-end, not only when the state changes."""
    rules: dict
    states: dict
    monthly: bool = False
    needed: tuple = NEEDED

    def __post_init__(self):
        if {t for w in self.rules["weights"].values() for t in w} != set(self.needed) or not set(self.states.values()) <= set(self.rules["weights"]):
            raise ValueError("the plan's funds or states do not match its weights")


GUARD = Plan(RULES, STATES)


class Jobless:
    """Unemployment by month from FRED, fetched when the first month-end needs it."""

    def __init__(self):
        self.kept = None

    def __call__(self) -> pd.Series:
        if self.kept is None:
            from fred_macro import fetch
            x = fetch(JOBLESS)
            s = pd.Series(x["value"].to_numpy(float), pd.PeriodIndex(x["date"], freq="M"))
            self.kept = s.reindex(pd.period_range(s.index[0], s.index[-1], freq="M"))
        return self.kept


def check(day: pd.Timestamp, mk: copy.Market, jobless: pd.Series, plan: Plan = GUARD) -> dict:
    """The state after the close of `day`, a month's last session, with the numbers it rests on."""
    cal = pd.DatetimeIndex(core.CALENDAR(day - pd.Timedelta(days=340), day).index)
    ends = pd.Series(cal, cal.to_period("M")).groupby(level=0).last().iloc[-exposure_v2.LONG:]
    q, m = mk.table("QQQ")["Adj Close"], ends.index[-1]
    if ends.iloc[-1] != day or not set(ends) <= set(q.index):
        raise Blocked("the month-end QQQ closes are incomplete")
    price = pd.Series(q[ends].to_numpy(float), ends.index)
    known = jobless[jobless.index < m].dropna()          # the figure of a month comes out in the next one
    if known.empty or (m - known.index[-1]).n > OLDEST:
        raise Blocked("the unemployment figures are too old")
    e = exposure_v2.ladder(price, known.reindex(pd.period_range(known.index[0], m - 1, freq="M")), 1).iloc[-1]
    if pd.isna(e):
        raise Blocked("the state cannot be decided")
    ago = known.get(known.index[-1] - 12)
    return {"day": f"{day:%Y-%m-%d}", "state": plan.states[float(e)], "price": float(price.iloc[-1]),
            "average_10": float(price.mean()), "average_3": float(price.iloc[-exposure_v2.SHORT:].mean()),
            "jobless_month": str(known.index[-1]), "jobless": float(known.iloc[-1]), "jobless_year_ago": None if ago is None else float(ago)}


def orders(prev: dict, line: dict, day: pd.Timestamp, mk: copy.Market, plan: Plan = GUARD) -> list[dict]:
    """What this close's trade bought and sold, in shares of that day."""
    out = []
    for t in plan.needed:
        dollars = line["holdings"].get(t, 0.0) - prev["holdings"].get(t, 0.0) * line["ratio"].get(t, 1.0)
        if abs(dollars) > 0.005:
            price = mk.as_traded(t, day)
            out.append({"ticker": t, "side": "buy" if dollars > 0 else "sell", "shares": abs(dollars) / price, "price": price, "dollars": abs(dollars)})
    return sorted(out, key=lambda o: o["side"], reverse=True)      # sells first


def advance(lines: list[dict], mk: copy.Market, jobless, now: pd.Timestamp, start: pd.Timestamp | None = None,
            plan: Plan = GUARD):
    """Yield the line of every completed session after the last one, in order; stop where data may still arrive."""
    today = now.tz_convert("America/New_York").tz_localize(None).normalize()
    first = pd.Timestamp(lines[-1]["session"]) if lines else (start or today - pd.Timedelta(days=10))
    closes = core.CALENDAR(first - pd.Timedelta(days=40), today + pd.Timedelta(days=10))
    cal = pd.DatetimeIndex(closes.index)
    done, lines = completed_sessions(cal, now), list(lines)
    todo = [d for d in done if d > first] if lines else [d for d in done if d >= first] if start is not None else list(done[-1:])
    revised = copy.revisions(lines, mk) if lines and todo else {}
    for d in todo:
        late, month_end = now - closes[d] > core.LATE, cal[cal > d][0].month != d.month
        gone = [t for t in plan.needed if not mk.has(t, d)]
        if gone and late:
            raise Blocked(f"no price of {', '.join(gone)} for {d:%Y-%m-%d} long after its close")
        if gone or (lines and copy.unsettled(lines[-1], d, mk) and not late):
            return
        seen = None
        if month_end or not lines:       # the account opens in the state of the last finished month
            at = d if month_end else max(c for c in cal if c.to_period("M") < d.to_period("M"))
            try:
                seen = check(at, mk, jobless(), plan)
            except Exception as exc:      # noqa: BLE001 - FRED may be down; the session waits for it
                if late or not lines:
                    raise exc if isinstance(exc, Blocked) else Blocked(f"the unemployment figures cannot be read: {type(exc).__name__}") from exc
                return
        if lines:
            prev, (money, index) = lines[-1], copy.corrected(lines, revised) if revised else (0.0, 1.0)
            if abs(money) > copy.MAX_REVISION * prev["equity"]:
                raise Blocked("later price corrections are too large to accept unseen")
            line, revised, state = copy.step(prev, d, mk, money, index, revised), {}, prev["state"]
            if prev["decision"]:
                line["orders"] = orders(prev, line, d, mk, plan)
        else:
            line, state = {"session": f"{d:%Y-%m-%d}", "rules": plan.rules, "holdings": {}, "cash": plan.rules["cash"], "equity": plan.rules["cash"], "qqq_index": 1.0}, None
        new = seen["state"] if seen else state       # `state` is what the next close holds
        line |= {"month_end": bool(month_end), "state": new,
                 "decision": {"signal": f"{d:%Y-%m-%d}", "from": state, "to": new, "weights": plan.rules["weights"][new]}
                 if new != state or (plan.monthly and month_end) else None}
        if seen:
            line["check"] = seen
        lines.append(line)
        yield line


def standing(lines: list[dict]) -> dict:
    """Return, yearly return and deepest fall of the account and QQQ, and what each stay outside QQQ 100% added."""
    f = pd.DataFrame({"account": [x["equity"] for x in lines], "qqq": [x["qqq_index"] for x in lines]}, [x["session"] for x in lines])
    f /= f.iloc[0]
    years = (pd.Timestamp(f.index[-1]) - pd.Timestamp(f.index[0])).days / 365.25
    out: dict = {"start": f.index[0], "last": f.index[-1], "years": years}
    for k in f:
        out[k] = {"return": float(f[k].iloc[-1] - 1), "mdd": float((f[k] / f[k].cummax() - 1).min()),
                  "cagr": float(f[k].iloc[-1] ** (1 / years) - 1) if years >= 1 else None}
    made = [(x["session"], y["decision"]["to"]) for x, y in zip(lines[1:], lines) if y["decision"]]
    out["trades"] = [{"session": a, "state": s, "until": b, "account": float(f["account"][b] / f["account"][a] - 1), "qqq": float(f["qqq"][b] / f["qqq"][a] - 1)}
                     for (a, s), (b, _) in zip(made, [*made[1:], (f.index[-1], None)])]
    return out


def main(argv: list[str] | None = None, plan: Plan = GUARD, doc: str = __doc__) -> int:
    ap = argparse.ArgumentParser(description=doc.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--ledger", type=Path, required=True)
    r.add_argument("--code-sha", default=os.environ.get("GITHUB_SHA", "local"))
    p = sub.add_parser("replay")
    p.add_argument("--start", default="2007-05-31")
    a, tag = ap.parse_args(argv), f"[{plan.rules['account']}_paper]"
    now = pd.Timestamp(datetime.now(timezone.utc))
    try:
        if a.cmd == "replay":
            start = pd.Timestamp(a.start)
            print(json.dumps(standing(list(advance([], copy.Market(start - WINDOW), Jobless(), now, start, plan))), indent=1))
            return 0
        lines, new = core.load(a.ledger, plan.rules), 0
        mk = copy.Market((pd.Timestamp(lines[-1]["session"]) if lines else now.tz_localize(None).normalize()) - WINDOW)
        for x in advance(lines, mk, Jobless(), now, plan=plan):      # saved one by one: a later stop keeps them
            core.append(a.ledger, [x | {"recorded_at_utc": now.isoformat(timespec="seconds"), "code_sha": a.code_sha}])
            new += 1
        lines = core.load(a.ledger, plan.rules)
        print(f"{tag} new_sessions={new} last={lines[-1]['session'] if lines else 'none'} sessions={len(lines)} "
              f"trades={sum('orders' in x for x in lines)} closes_from_alpaca={mk.lent}")
    except Blocked as exc:
        print(f"::error::{tag} BLOCKED {exc}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
