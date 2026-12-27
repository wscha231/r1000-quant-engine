"""Watched Paper account of the stocks chosen by reading results, filings and news, at most eight. It places no orders.

Rules are in PAPER_CHOSEN_V1.md. The ledger and the engine are those of paper_focus.py; only the lists and the trades differ. A private
file gives the target weights after each monthly reading. Stocks move only when a name comes or goes or has drifted too far from its
target; money without a stock earns what the bill fund BIL earns. Logs carry dates and counts only.

Run:  python research/qqq_core/paper_chosen.py run --ledger <chosen.jsonl> --inputs <folder> [--code-sha SHA]
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paper_copy as copy  # noqa: E402
import paper_core as core  # noqa: E402
import paper_focus as engine  # noqa: E402
from paper_core import Blocked  # noqa: E402

IDLE = engine.IDLE
LADDER = [0.175, 0.175, 0.125, 0.125, 0.125, 0.125, 0.075, 0.075]      # targets from the surest stock down; an empty place is bills
RULES = {"schema": "chosen_paper_v1", "account": "chosen", "cash": 100_000.0, "cost": copy.RULES["cost"], "ladder": LADDER, "band": 0.05,
         "idle": IDLE}
FALL = 0.75      # a stock worth less than this share of its purchase price must be read again


def lists(folder: Path) -> list[dict]:
    """The lists in order; `stored` is the file time, which the workflow takes from Drive."""
    out = []
    for p in folder.glob("chosen_????-??-??.json"):
        try:
            raw = p.read_bytes()
            x = json.loads(raw)
            day, w = pd.Timestamp(x["signal"]), x["weights"]
            good = x["schema"] == "chosen_list_v1" and p.stem == f"chosen_{day:%Y-%m-%d}" and all(isinstance(t, str) and t for t in w)
            good &= sorted(w.values(), reverse=True) == LADDER[:len(w)] and not {IDLE, "QQQ"} & set(w)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise Blocked(f"a list cannot be read: {type(exc).__name__}") from exc
        closes = core.CALENDAR(day, day + pd.Timedelta(days=10))
        if not good or closes.index[0] != day:
            raise Blocked("a list does not follow the rules")
        stored = pd.Timestamp(p.stat().st_mtime, unit="s", tz="UTC")
        if stored < closes.iloc[0]:
            raise Blocked("a list was stored before the close it is made from")
        out.append({"signal": f"{day:%Y-%m-%d}", "weights": w, "sha256": hashlib.sha256(raw).hexdigest(), "stored": stored})
    return sorted(out, key=lambda f: f["signal"])


def trade(held: dict[str, float], idle: float, want: dict[str, float]) -> tuple[dict[str, float], float, float]:
    """Positions, idle money and dollars traded. Names not wanted are sold; new ones and those more than the band off go to their
    target. The money this frees or needs comes from the others, those farthest off their target first in proportion."""
    total, fee = idle + sum(held.values()), RULES["cost"]
    now = {t: held.get(t, 0.0) for t in want}
    due = {t for t in want if t not in held or abs(now[t] / total - want[t]) > RULES["band"] + 1e-9}
    if not due and set(held) <= set(want):
        return dict(held), idle, 0.0
    now |= {t: want[t] * total for t in due}
    gap = sum(want.values()) * total - sum(now.values())
    off = {t: want[t] * total - now[t] for t in want if (want[t] * total - now[t]) * gap > 0}
    now |= {t: now[t] + gap * v / sum(off.values()) for t, v in off.items()}
    buys = {t: v - held.get(t, 0.0) for t, v in now.items() if v > held.get(t, 0.0)}
    sold = sum(max(v - now.get(t, 0.0), 0.0) for t, v in held.items())
    cash = idle + sold * (1 - fee)
    part = min(1.0, cash / (sum(buys.values()) * (1 + fee))) if buys else 1.0      # the fee is paid from the money itself, never on credit
    now |= {t: held.get(t, 0.0) + v * part for t, v in buys.items()}
    bought = sum(buys.values()) * part
    return now, max(cash - bought * (1 + fee), 0.0), sold + bought


def plan(held: dict[str, float], idle: float, new: dict, priced) -> tuple[dict[str, float], float, float, dict]:
    """A new name without a price today is not bought: its money stays in bills until the next list."""
    want = {t: w for t, w in new["weights"].items() if t in held or priced(t)}
    return *trade(held, idle, want), {"bought": wanted(list(held), {"weights": want}), "sold": sorted(set(held) - set(want))}


def wanted(held: list[str], new: dict) -> list[str]:
    return sorted(set(new["weights"]) - set(held))


def fallen(lines: list[dict]) -> int:
    """How many stocks are held far below the close they were bought at, with later price corrections."""
    move, grown = copy.recorded(lines), {}
    for x in lines:
        grown = {t: grown[t] * move[(x["session"], t)] if t in grown else 1.0 for t in x["holdings"] if t != IDLE}
    return sum(v <= FALL for v in grown.values())


def note(lines: list[dict]) -> str:
    n = fallen(lines)
    return f" read_again={n}" + ("\n::warning::[chosen_paper] a stock fell 25% from its purchase: read it again" if n else "")


def main(argv: list[str] | None = None) -> int:
    return engine.run(argv, __doc__, "chosen_paper", RULES, lists, plan, wanted, note)


if __name__ == "__main__":
    raise SystemExit(main())
