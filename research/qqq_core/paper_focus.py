"""Watched Paper account of at most eight stocks and Treasury bills, by the rule of FOCUS_V1. It places no orders.

Rules are in PAPER_FOCUS_V1.md. The ledger works like paper_copy.py's: one JSON line per NYSE session, written once,
positions moved by the change of Yahoo's adjusted close. Once a month a private file gives the weakest of the eight
opinions for each of the 150 candidates; this code alone decides what to buy and sell. The idle money earns what the
one-to-three-month bill fund BIL earns, without a trading cost, as in the registered test. Logs carry dates and counts only.

Run:  python research/qqq_core/paper_focus.py run --ledger <focus.jsonl> --inputs <folder> [--code-sha SHA]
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
from focus import ENTER, LEAVE, NAMES  # noqa: E402
from paper_active import in_use, settle  # noqa: E402
from paper_core import Blocked, completed_sessions  # noqa: E402

IDLE = "BIL"
RULES = {"schema": "focus_paper_v1", "account": "focus", "cash": 100_000.0, "cost": copy.RULES["cost"], "names": NAMES, "enter": ENTER, "leave": LEAVE,
         "idle": IDLE}
CANDIDATES = 150
OLD = pd.Timedelta(days=40)      # a list is due every month


# ---------------------------------------------------------------- private input
def lists(folder: Path) -> list[dict]:
    """The monthly files in order; `stored` is the file time, which the workflow takes from Drive."""
    out = []
    for p in folder.glob("focus_????-??-??.json"):
        try:
            raw = p.read_bytes()
            x = json.loads(raw)
            day, low = pd.Timestamp(x["signal"]), x["lowest"]
            good = x["schema"] == "focus_list_v1" and p.stem == f"focus_{day:%Y-%m-%d}" and len(low) == CANDIDATES
            good &= all(isinstance(t, str) and t and 0 <= v <= 1 for t, v in low.items()) and not {IDLE, "QQQ"} & set(low)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise Blocked(f"a list cannot be read: {type(exc).__name__}") from exc
        closes = core.CALENDAR(day, day + pd.Timedelta(days=10))
        if not good or closes.index[0] != day or closes.index[1].month == day.month:      # one list a month, of its last session
            raise Blocked("a list does not follow the rules")
        stored = pd.Timestamp(p.stat().st_mtime, unit="s", tz="UTC")
        if stored < closes.iloc[0]:
            raise Blocked("a list was stored before the close it is made from")
        out.append({"signal": f"{day:%Y-%m-%d}", "lowest": low, "sha256": hashlib.sha256(raw).hexdigest(), "stored": stored})
    return sorted(out, key=lambda f: f["signal"])


# ---------------------------------------------------------------- decision and one session
def choose(held: list[str], low: dict[str, float], priced=lambda t: True) -> tuple[list[str], list[str]]:
    """Names to keep and names to buy. A held name stays until its weakest opinion is under LEAVE or it is no candidate any more."""
    keep = [t for t in held if low.get(t, 0.0) >= LEAVE]
    new = [t for t in sorted(low, key=lambda t: (-low[t], t)) if low[t] >= ENTER and t not in keep and priced(t)]
    return keep, new[:NAMES - len(keep)]


def trade(held: dict[str, float], idle: float, keep: list[str], new: list[str]) -> tuple[dict[str, float], float, float]:
    """Positions, idle money and dollars traded. A purchase is an eighth of the account; what is kept is not touched."""
    total, fee = idle + sum(held.values()), RULES["cost"]
    sold = sum(v for t, v in held.items() if t not in keep)
    now, idle, traded = {t: held[t] for t in keep}, idle + sold * (1 - fee), sold
    for i, t in enumerate(new):
        now[t] = min(total / NAMES, idle / (len(new) - i) / (1 + fee))
        idle -= now[t] * (1 + fee)
        traded += now[t]
    return now, max(idle, 0.0), traded


def plan(held: dict[str, float], idle: float, new: dict, priced) -> tuple[dict[str, float], float, float, dict]:
    """The trade of a new list: positions, idle money, dollars traded and what the ledger keeps about it."""
    keep, buy = choose(list(held), new["lowest"], priced)
    facts = {"bought": buy, "sold": sorted(set(held) - set(keep)), "passed": sum(v >= ENTER for v in new["lowest"].values())}
    return *trade(held, idle, keep, buy), facts


def wanted(held: list[str], new: dict) -> list[str]:
    return choose(held, new["lowest"])[1]


def step(prev: dict, day: pd.Timestamp, mk: copy.Market, new: dict | None, index: float, plan=plan) -> dict:
    """Move every position by its total return, then trade a new list at this close."""
    at = pd.Timestamp(prev["session"])
    move = {t: mk.ratio(t, day, at) for t in [*prev["holdings"], "QQQ"]}
    ratio = {t: 1.0 if r is None else r for t, r in move.items()}
    held = {t: v * ratio[t] for t, v in prev["holdings"].items()}
    idle, traded, more = held.pop(IDLE, 0.0) + prev["cash"], 0.0, {}
    if new:
        held, idle, traded, more = plan(held, idle, new, lambda t: mk.has(t, day))
        more |= {"signal": new["signal"], "list": {k: new[k] for k in ("signal", "sha256")} | {"stored_at_utc": new["stored"].isoformat(timespec="seconds")}}
    held |= {IDLE: idle}
    return {"session": f"{day:%Y-%m-%d}", "ratio": ratio, "qqq_index": prev["qqq_index"] * ratio["QQQ"] * index, "traded": traded,
            "cost": traded * RULES["cost"], "stale": sorted(t for t in held if not mk.has(t, day)), "holdings": held, "cash": 0.0,
            "equity": sum(held.values())} | more


def advance(lines: list[dict], mk: copy.Market, files: list[dict], now: pd.Timestamp, rules=RULES, plan=plan, wanted=wanted):
    """Yield the line of every completed session after the last one, in order; stop where a price may still arrive.

    `plan` trades a new list and `wanted` names what it buys; paper_chosen.py brings its own.
    """
    if not files:
        if lines:
            raise Blocked("the lists are gone")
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
    revised = copy.revisions(lines, mk) if lines and todo else {}        # what this run records cannot differ within the run
    for d in todo:
        for t in ("QQQ", IDLE):
            if not mk.has(t, d):
                if late(d):
                    raise Blocked(f"no {t} price for {d:%Y-%m-%d} long after its close")
                return
        if not lines:
            line = {"session": f"{d:%Y-%m-%d}", "rules": rules, "holdings": {}, "cash": rules["cash"], "equity": rules["cash"], "qqq_index": 1.0}
        else:
            prev = lines[-1]
            new = next((f for f in reversed(files) if f["stored"] < closes[d] and (last is None or f["signal"] > last["signal"])), None)
            held = [t for t in prev["holdings"] if t != IDLE]
            buy = wanted(held, new) if new else []
            if copy.unsettled(prev | {"decision": {"weights": dict.fromkeys(buy)}}, d, mk) and not late(d):
                return
            gone = [t for t in {*held, *buy} if not mk.has(t, d)]        # lost today or earlier
            if len(gone) > 2:
                raise Blocked(f"{len(gone)} names have no price for {d:%Y-%m-%d}")
            money, index = copy.corrected(lines, revised)
            if abs(money) > copy.MAX_REVISION * prev["equity"]:
                raise Blocked("later price corrections are too large to accept unseen")
            line = step(settle(prev, lines, revised), d, mk, new, index, plan) | ({"revised": revised, "revision": money} if revised else {})
            revised, last = {}, new or last
        line |= {"decision": None, "month_end": bool(cal[cal > d][0].month != d.month)}
        lines.append(line)
        yield line


def main(argv: list[str] | None = None) -> int:
    return run(argv, __doc__, "focus_paper", RULES, lists, plan, wanted)


def run(argv, doc: str, tag: str, rules: dict, lists, plan, wanted, note=lambda lines: "") -> int:
    ap = argparse.ArgumentParser(description=doc.splitlines()[0])
    ap.add_argument("cmd", choices=["run"])
    ap.add_argument("--ledger", type=Path, required=True)
    ap.add_argument("--inputs", type=Path, required=True)
    ap.add_argument("--code-sha", default=os.environ.get("GITHUB_SHA", "local"))
    a = ap.parse_args(argv)
    now = pd.Timestamp(datetime.now(timezone.utc))
    try:
        lines, files, new = core.load(a.ledger, rules), lists(a.inputs), 0
        mk = copy.Market((pd.Timestamp(lines[-1]["session"]) if lines else now.tz_localize(None).normalize()) - copy.WINDOW)
        for x in advance(lines, mk, files, now, rules, plan, wanted):      # saved one by one: a later stop keeps them
            core.append(a.ledger, [x | {"recorded_at_utc": now.isoformat(timespec="seconds"), "code_sha": a.code_sha}])
            new += 1
        lines = core.load(a.ledger, rules)
        print(f"[{tag}] new_sessions={new} last={lines[-1]['session'] if lines else 'none'} sessions={len(lines)} lists={len(files)} "
              f"used={sum('list' in x for x in lines)} closes_from_alpaca={mk.lent}{note(lines)}")
        if files and now.tz_localize(None) - pd.Timestamp(files[-1]["signal"]) > OLD:
            print(f"::warning::[{tag}] this month's list is missing")
    except Blocked as exc:
        print(f"::error::[{tag}] BLOCKED {exc}")
        return 2
    except Exception as exc:      # noqa: BLE001 - a traceback could print names; the type and line are enough to look
        tb = exc.__traceback__
        while tb.tb_next and tb.tb_next.tb_frame.f_code.co_filename == __file__:
            tb = tb.tb_next
        print(f"::error::[{tag}] {type(exc).__name__} at line {tb.tb_lineno}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
