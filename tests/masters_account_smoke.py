"""Checks for research/qqq_core/masters_account.py on made-up data. Run: python tests/masters_account_smoke.py"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.dont_write_bytecode = True
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "research" / p) for p in ("qqq_core", "clean_v2")]
import masters_account as a  # noqa: E402


def test_engine_holds_trades_and_pays():
    R = np.array([[9.0, 9.0], [1.0, 0.0], [0.0, 1.0], [0.0, 0.5]])                        # the first day's return is not earned
    half = np.array([0.5, 0.5])
    assert np.allclose(a.simulate(R, 0, half, {}, 0.0), [1, 1.5, 2.0, 2.5])               # bought once: 2/1 -> 2/2 -> 2/3
    n = a.simulate(R, 0, half, {1: a.fixed(np.array([0.0, 1.0]))}, 0.01)
    assert np.allclose(n[1:], [0.99 * 1.5 * (1 - 0.01 * 4 / 3)] * 1 + [0.99 * 1.5 * (1 - 0.01 * 4 / 3) * 2, 0.99 * 1.5 * (1 - 0.01 * 4 / 3) * 3])


def scored(**s):
    return pd.DataFrame({"score": s, "dollar": {c: 100.0 - i for i, c in enumerate(s)}})


def test_choice_is_one_line_per_company_and_skips_held():
    x = scored(A=0.5, B=0.9, C=0.8, D=0.7, E=0.6)
    assert a.choose(x, set(), {"A": "1", "B": "1"}, 3) == ["C", "D", "E"]                 # A trades more than B, same company, lower score
    assert a.choose(x, {"C"}, {}, 2) == ["B", "D"]


def month_ends(n):
    return list(pd.date_range("2020-02-29", periods=n, freq="ME"))


def test_slots_are_renewed_yearly_and_overheated_names_leave():
    days = month_ends(13)
    names = {f"S{i:02d}": 1 - i / 100 for i in range(40)}
    scores = {t: scored(**names) if t.month in a.BUY_MONTHS else pd.DataFrame() for t in days}
    hot = {t: {"S06"} if t == days[4] else set() for t in days}
    plain = a.schedule(scores, hot, {}, False)
    assert [(t.month, k) for t, k, _, _ in plain] == [(2, 0), (5, 1), (8, 2), (11, 3), (2, 0)]
    assert plain[1][2] == [f"S{i:02d}" for i in range(5, 10)] and plain[4][2] == plain[0][2]
    moves = a.schedule(scores, hot, {}, True)
    assert [x[3] for x in moves if x[3]] == [["S06"]] and moves[2][:2] == (days[4], 1)
    assert moves[3][2][0] == "S06"                                                       # free again, so the next slot may buy it


def test_stock_part_waits_in_qqq_and_sells_into_qqq():
    R = np.zeros((6, 3))
    R[2, 2], R[4, 0], R[4, 2] = 0.10, 1.0, 0.2
    col, t = {"X": 0, "Y": 1, "QQQ": 2}, month_ends(3)
    after = {t[0]: 0, t[1]: 1, t[2]: 3}
    a_cost = a.COST
    n = a.stock_part(R, col, after, 0, [(t[0], 0, ["X", "Y"], None), (t[2], 0, None, ["X"])])
    q = (1 - a_cost) * np.array([1, 1, 1.1, 1.1, 1.32, 1.32])
    s = (1 - a_cost) * np.array([1, 1, 1, 1 - a_cost, (1 - a_cost) * 1.1, (1 - a_cost) * 1.1])
    assert np.allclose(n[1:], (3 * q + s)[1:] / 4)


def test_measures():
    d = pd.bdate_range("2016-03-01", "2026-12-18")
    q = pd.Series(np.exp(np.linspace(0, 1, len(d))), index=d)
    x = a.measure(q, q)
    assert np.isclose(x["full"]["cagr"], np.exp(365.25 / (d[-1] - d[0]).days) - 1) and x["full"]["mdd"] == 0 and x["full"]["vs_QQQ_t"] is None
    assert np.isclose(np.prod([1 + v for v in x["by_year"].values()]), np.e, rtol=1e-3) and len(x["by_year"]) == 11


def main() -> int:
    tests = [f for k, f in globals().items() if k.startswith("test_")]
    for f in tests:
        f()
        print("PASS", f.__name__)
    print(f"{len(tests)}/{len(tests)} passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
