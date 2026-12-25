"""Watched Paper account that holds QLD 50%, GLD 25% and DBMF 25%. It places no orders and never changes the target.

Rules are in PAPER_MIX_V1.md. The ledger works like paper_copy.py's: one JSON line per NYSE session, written once,
positions moved by the change of Yahoo's adjusted close. The weights are set again at the first close of each quarter,
as in the registered test (prereg/STACK_V1.md). SPY is followed beside QQQ because the owner's goal is set against it.
Logs carry dates and counts only; values stay in the private ledger.

Run:  python research/qqq_core/paper_mix.py run --ledger <qld_gold_trend.jsonl> [--code-sha SHA]
      python research/qqq_core/paper_mix.py replay --start 2019-05-31    # check on past prices, writes nothing
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paper_copy as copy  # noqa: E402
import paper_core as core  # noqa: E402
from paper_core import Blocked, completed_sessions  # noqa: E402

RULES = {"schema": "mix_paper_v1", "account": "qld_gold_trend", "weights": {"QLD": 0.5, "GLD": 0.25, "DBMF": 0.25},
         "reset": "quarter", "cash": 100_000.0, "cost": copy.RULES["cost"]}
NEEDED = (*RULES["weights"], "QQQ", "SPY")
GOAL_TIMES, GOAL_NEAR = 1.5, 0.05        # the owner's goal: 1.5x SPY's yearly return, a drawdown at most 5 points deeper


def step(lines: list[dict], day: pd.Timestamp, mk: copy.Market, revised: dict) -> dict:
    """The copy account's step, with SPY's index beside QQQ's."""
    prev, money, index, late = lines[-1], 0.0, 1.0, 1.0
    if revised:
        money, index = copy.corrected(lines, revised)
        if abs(money) > copy.MAX_REVISION * prev["equity"]:
            raise Blocked("later price corrections are too large to accept unseen")
        known = copy.recorded(lines)
        late = math.prod(v["SPY"] / known[(d, "SPY")] for d, v in revised.items() if "SPY" in v)
    line, move = copy.step(prev, day, mk, money, index, revised), mk.ratio("SPY", day, pd.Timestamp(prev["session"]))
    line["ratio"]["SPY"] = move
    return line | {"spy_index": prev["spy_index"] * move * late}


def advance(lines: list[dict], mk: copy.Market, now: pd.Timestamp, start: pd.Timestamp | None = None):
    """Yield the line of every completed session after the last one, in order; stop where a price may still arrive."""
    today = now.tz_convert("America/New_York").tz_localize(None).normalize()
    first = pd.Timestamp(lines[-1]["session"]) if lines else (start or today - pd.Timedelta(days=10))
    closes = core.CALENDAR(first, today + pd.Timedelta(days=10))
    cal = pd.DatetimeIndex(closes.index)
    done, lines = completed_sessions(cal, now), list(lines)
    todo = [d for d in done if d > first] if lines else list(done if start is not None else done[-1:])
    revised = copy.revisions(lines, mk) if lines and todo else {}        # what this run records cannot differ within the run
    for d in todo:
        late, following = now - closes[d] > core.LATE, cal[cal > d][0]
        gone = [t for t in NEEDED if not mk.has(t, d)]
        if gone and late:
            raise Blocked(f"no price of {', '.join(gone)} for {d:%Y-%m-%d} long after its close")
        if gone or (lines and copy.unsettled(lines[-1], d, mk) and not late):
            return
        if lines:
            line, revised = step(lines, d, mk, revised), {}
        else:
            line = {"session": f"{d:%Y-%m-%d}", "rules": RULES, "holdings": {}, "cash": RULES["cash"], "equity": RULES["cash"],
                    "qqq_index": 1.0, "spy_index": 1.0}
        decide = not lines or following.to_period("Q") != d.to_period("Q")
        line |= {"month_end": bool(following.month != d.month),
                 "decision": {"signal": f"{d:%Y-%m-%d}", "weights": RULES["weights"]} if decide else None}
        lines.append(line)
        yield line


def standing(lines: list[dict]) -> dict:
    """Return, yearly return and deepest fall of the account, SPY and QQQ; after a year also against the goal."""
    f = pd.DataFrame({k: [x[c] for x in lines] for k, c in (("account", "equity"), ("spy", "spy_index"), ("qqq", "qqq_index"))})
    f /= f.iloc[0]
    years = (pd.Timestamp(lines[-1]["session"]) - pd.Timestamp(lines[0]["session"])).days / 365.25
    out: dict = {"start": lines[0]["session"], "last": lines[-1]["session"], "years": years, "resets": sum(x.get("traded", 0) > 0 for x in lines[2:])}
    for k in f:
        out[k] = {"return": float(f[k].iloc[-1] - 1), "mdd": float((f[k] / f[k].cummax() - 1).min()),
                  "cagr": float(f[k].iloc[-1] ** (1 / years) - 1) if years >= 1 else None}
    if years >= 1:
        a, s = out["account"], out["spy"]
        out |= {"times_spy": a["cagr"] / s["cagr"] if s["cagr"] > 0 else None, "deeper_than_spy": s["mdd"] - a["mdd"]}
        out["meets"] = {"return": a["cagr"] >= max(GOAL_TIMES * s["cagr"], 0.0), "drawdown": out["deeper_than_spy"] <= GOAL_NEAR}
    return out


def falls(lines: list[dict], least: float = 0.15) -> list[dict]:
    """Every fall of the account deeper than `least`: its high, its low, and SPY's worst fall on the same days."""
    days = [x["session"] for x in lines]
    a, s = (pd.Series([x[k] for x in lines], days) for k in ("equity", "spy_index"))
    out = []
    for _, g in a.groupby((a == a.cummax()).cumsum()):
        low, high = g.idxmin(), g.index[0]
        if g[low] / g[high] - 1 < -least:
            same = s.loc[high:low]
            out.append({"high": high, "low": low, "account": float(g[low] / g[high] - 1), "spy": float((same / same.cummax() - 1).min()),
                        "regained": bool(g.index[-1] != days[-1])})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--ledger", type=Path, required=True)
    r.add_argument("--code-sha", default=os.environ.get("GITHUB_SHA", "local"))
    p = sub.add_parser("replay")
    p.add_argument("--start", default="2019-05-31")
    a = ap.parse_args(argv)
    now = pd.Timestamp(datetime.now(timezone.utc))
    try:
        if a.cmd == "replay":
            start = pd.Timestamp(a.start)
            lines = list(advance([], copy.Market(start - copy.WINDOW), now, start))
            print(json.dumps(standing(lines) | {"falls": falls(lines)}, indent=1))
            return 0
        lines, new = core.load(a.ledger, RULES), 0
        mk = copy.Market((pd.Timestamp(lines[-1]["session"]) if lines else now.tz_localize(None).normalize()) - copy.WINDOW)
        for x in advance(lines, mk, now):      # saved one by one: a later stop keeps them
            core.append(a.ledger, [x | {"recorded_at_utc": now.isoformat(timespec="seconds"), "code_sha": a.code_sha}])
            new += 1
        lines = core.load(a.ledger, RULES)
        print(f"[mix_paper] new_sessions={new} last={lines[-1]['session'] if lines else 'none'} sessions={len(lines)} "
              f"closes_from_alpaca={mk.lent}")
    except Blocked as exc:
        print(f"::error::[mix_paper] BLOCKED {exc}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
