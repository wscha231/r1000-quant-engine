"""Offline checks for research/clean_v2/run_structure.py (synthetic data, no network).

1. TA and TB drop the stop and widen the keep buffer to 3 x n; B keeps the account rules.
2. Quarterly selection scores only at the first month-end and at quarter-end months.
3. The SPY blend pays the core purchase on day one and rebalances the session after a month-end,
   with cost on both legs' moves.
4. The decision table: all five checks for a candidate, checks 1-4 only for "better but below SPY".

Run: python tests/clean_v2_structure_smoke.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "clean_v2"))
import bt  # noqa: E402
import run_structure as rs  # noqa: E402

T = pd.Timestamp


def test_arm_kwargs() -> None:
    cfg = {"n": 8, "keep": 15, "stop": 0.15, "sector_cap": 0.40}
    assert rs.arm_kwargs(cfg, "B") == {"n": 8, "keep": 15, "stop": 0.15, "sector_cap": 0.40}
    for arm in ("TA", "TB"):
        assert rs.arm_kwargs(cfg, arm) == {"n": 8, "keep": 24, "stop": None, "sector_cap": 0.40}


def test_quarterly_selection() -> None:
    orig = bt.stock_scores
    bt.stock_scores = lambda A, C, V, members, t: pd.Series([1.0], index=["X"])
    try:
        with rs.quarterly(True):
            got = [len(bt.stock_scores(None, None, None, set(), T(d)))
                   for d in ("2016-02-29", "2016-03-31", "2016-04-29", "2016-05-31", "2016-06-30")]
        assert got == [1, 1, 0, 0, 1], got
        with rs.quarterly(False):
            assert len(bt.stock_scores(None, None, None, set(), T("2016-04-29"))) == 1
    finally:
        bt.stock_scores = orig
    assert bt.stock_scores is orig


def test_blend_cost_and_rebalance() -> None:
    idx = pd.to_datetime(["2016-01-28", "2016-01-29", "2016-02-01", "2016-02-02"])
    sleeve = pd.Series([1.0, 1.1, 1.1, 1.1], index=idx)
    core = pd.Series([1.0, 1.0, 1.0, 1.0], index=idx)
    c = 0.0025
    nav = rs.blend(sleeve, core, 0.5, c)
    assert abs(nav.iloc[0] - (1 - 0.5 * c)) < 1e-12
    assert abs(nav.iloc[1] - (1 - 0.5 * c) * 1.05) < 1e-12
    moved = 2 * (0.55 / 1.05 - 0.5)                 # both legs move back to 50:50 the next session
    assert abs(nav.iloc[2] - nav.iloc[1] * (1 - c * moved)) < 1e-12
    assert abs(nav.iloc[3] - nav.iloc[2]) < 1e-12   # month-end 02-02 trades after the data ends


def _arm(cont, p1, p2, mdd=-0.2, sharpe=1.0) -> dict:
    return {"continuous": {"cagr": cont, "mdd": mdd, "sharpe": sharpe},
            "P1": {"cagr": p1}, "P2": {"cagr": p2}}


def test_decision_table() -> None:
    res = {"acct": {"B": _arm(0.13, 0.09, 0.15),
                    "TA": _arm(0.16, 0.10, 0.20),                 # all five
                    "TB": _arm(0.145, 0.10, 0.17),                # +1.5pp but below SPY 0.149
                    "C50": _arm(0.17, 0.08, 0.22),                # worse period not better
                    "C50TA": _arm(0.18, 0.12, 0.21, mdd=-0.31)}}  # MDD
    d = rs.decide(res, 0.149)["acct"]
    labels = {a: r["label"] for a, r in d["arms"].items()}
    assert labels == {"TA": "ADOPT_CANDIDATE", "TB": "BETTER_BUT_BELOW_SPY", "C50": "REJECT",
                      "C50TA": "REJECT"}, labels
    assert d["verdict"] == "ADOPT_CANDIDATE_TA"


def test_funded_costs_survive_windowing():
    days = pd.bdate_range("2016-02-29", "2020-01-31")
    flat = pd.Series(1., index=days)
    for acc in rs.ACCOUNTS:
        done = {(acc, s, c): (flat.to_frame("nav"), 0.)
                for s in ("B", "TA") for c in (rs.COST_LOW, 0.)}
        n, low, gross = {"B": flat, "TA": flat}, {}, {}
        with np.errstate(invalid="ignore", divide="ignore"):
            rs.add_blends(n, low, gross, done, acc, flat)
            for arm in ("C50", "C50TA"):
                assert abs(rs.m(n[arm], {})["total"] + .00125) < 1e-12
                assert abs(rs.window(n[arm], "2016-02-29", "2019-12-31").iloc[-1] - .99875) < 1e-12
                assert rs.window(n[arm], "2019-12-31", "2020-01-31").iloc[-1] == 1.
                assert abs(low[arm] - (.9995 ** (365.25 / (days[-1] - days[0]).days) - 1)) < 1e-12
                assert gross[arm] == 0.


TESTS = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]


def main() -> int:
    failed = 0
    for t in TESTS:
        try:
            t()
            print(f"PASS {t.__name__}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"FAIL {t.__name__}: {type(exc).__name__}: {exc}")
    print(f"{len(TESTS) - failed}/{len(TESTS)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
