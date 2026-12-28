"""Watched Paper account: QQQ with more (QLD) or less (Treasury bills) of the market by its state. No orders are placed.

Rules are in PAPER_LADDER_V1.md: the four steps registered in prereg/EXPOSURE_V2.md, 125/100/50/75% of the market,
restored after every month-end. The engine, the ledger and the way missing data are handled are paper_guard.py's.

Run:  python research/qqq_core/paper_ladder.py run --ledger <ladder.jsonl> [--code-sha SHA]
      python research/qqq_core/paper_ladder.py replay --start 2007-05-31    # check on past prices, writes nothing
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exposure_v2 as ex  # noqa: E402
import paper_guard as guard  # noqa: E402

WEIGHTS = {"up": {"QQQ": 0.75, "QLD": 0.25}, "normal": {"QQQ": 1.0}, "warning": {"QQQ": 0.5, "BIL": 0.5}, "early": {"QQQ": 0.75, "BIL": 0.25}}
NEEDED = ("QQQ", "QLD", "BIL")
PLAN = guard.Plan({"schema": "ladder_paper_v1", "account": "ladder", "weights": WEIGHTS, "cash": 100_000.0, "cost": guard.RULES["cost"]},
                  {ex.UP: "up", ex.NORMAL: "normal", ex.WARNING: "warning", ex.EARLY: "early"}, monthly=True, needed=NEEDED)


def main(argv: list[str] | None = None) -> int:
    return guard.main(argv, PLAN, __doc__)


if __name__ == "__main__":
    raise SystemExit(main())
