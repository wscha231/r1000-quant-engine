"""Checks for research/qqq_core/stack_v1.py on made-up prices. Run: python tests/stack_v1_smoke.py"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "qqq_core"))
import stack_v1 as v1  # noqa: E402

DAYS = pd.bdate_range("2001-01-01", "2003-12-31")


def noise(seed: int, cols: dict[str, str], drift: float = 0.0) -> tuple[pd.DataFrame, dict[str, str]]:
    x = np.random.default_rng(seed).normal(drift, 0.01, (len(DAYS), len(cols)))
    return pd.DataFrame(x, DAYS, list(cols)), cols


def test_account_by_hand():
    d = pd.bdate_range("2020-03-30", "2020-04-02")
    r = pd.DataFrame(0.0, d, ["two", "gold", "cash"])
    r.loc["2020-03-31", "two"], r.loc["2020-04-02", "gold"] = 0.10, 0.20
    v = v1.account(r, {"two": .5, "gold": .25, "cash": .25}, side=0.01)
    assert np.allclose(v.iloc[:3], [1, 1, 1.05])
    fee = 0.01 * ((0.55 / 1.05 - 0.5) + (0.25 - 0.25 / 1.05))                             # cash itself trades free
    assert np.isclose(v.loc["2020-04-01"], 1.05 * (1 - fee))                              # the first close of the quarter: reset and paid for
    assert np.isclose(v.loc["2020-04-02"], 1.05 * (1 - fee) * 1.05)
    r.iloc[1, 1] = np.nan
    try:
        v1.account(r, {"two": .5, "gold": .5})
    except SystemExit:
        return
    raise AssertionError("a missing return must stop the run")


def test_positions_never_see_later_days():
    x, kind = noise(1, {"a": "bond", "b": "fx", "c": "stock", "d": "stock"})
    full = v1.positions(x, kind)
    cut = x.copy()
    day = full.index[8]
    cut.loc[cut.index > day] = 0.5
    assert np.allclose(full.loc[:day], v1.positions(cut, kind).loc[:day])


def test_positions_follow_the_trend_at_the_target_risk():
    x, kind = noise(2, {"a": "bond", "b": "fx", "c": "stock"})
    x["a"], x["b"] = x["a"] * 0.2 + 0.004, x["b"] - 0.01
    w = v1.positions(x, kind)
    assert (w["a"] > 0).all() and (w["b"] < 0).all()
    last = w.index[-1]
    past = x.loc[:last].iloc[-v1.VOL_DAYS:]
    assert np.isclose((past @ w.loc[last]).std() * 252 ** .5, v1.TARGET)


def test_a_quiet_market_gets_no_giant_position():
    x, kind = noise(3, {"peg": "fx", "b": "fx", "c": "stock"})
    x["peg"] = x["peg"] * 1e-3
    w = v1.positions(x, kind).abs()
    assert (w["peg"] <= w["b"] * 0.17 / v1.FLOOR["fx"] * 3).all()                         # held as if it moved 5% a year, not 0.02%


def test_a_decision_is_traded_at_the_next_close():
    x, kind = noise(4, {"a": "stock"}, 0.002)
    w = v1.positions(x, kind)
    r = v1.stand_in(x, kind, pd.Series(0.0, DAYS))
    i = DAYS.get_loc(w.index[0])
    assert r.index[0] == DAYS[i + 2]                                                      # traded on i+1, earning from i+2
    assert np.isclose(r.iloc[0], w["a"].iloc[0] * x["a"].iloc[i + 2] - v1.FEE / 252)
    j = DAYS.get_loc(w.index[1])
    cost = v1.TRADE * abs(w["a"].iloc[1] - w["a"].iloc[0])
    assert np.isclose(r.loc[DAYS[j + 1]], w["a"].iloc[0] * x["a"].iloc[j + 1] - cost - v1.FEE / 252)


def test_fund_group_takes_only_funds_alive_for_the_whole_month():
    d = pd.bdate_range("2020-01-30", "2020-03-31")
    p = pd.DataFrame(np.nan, d, v1.FUNDS)
    p[v1.FUNDS[0]] = 100 * 1.001 ** np.arange(len(d))
    p.loc["2020-02-14":, v1.FUNDS[1]] = 100 * 1.01 ** np.arange((d >= "2020-02-14").sum())
    r = v1.fund_group(p, d)
    assert np.allclose(r.loc["2020-02"], 0.001)                                           # the second fund began in mid-February
    v = (1 + r.loc["2020-03"]).prod()
    n = (d >= "2020-03-01").sum()
    assert np.isclose(v, (1.001 ** n + 1.01 ** n) / 2)


def test_rate_uses_last_months_average_and_switches_series():
    with tempfile.TemporaryDirectory() as t:
        raw, v1.RAW = v1.RAW, Path(t)
        try:
            pd.DataFrame({"d": ["2001-01-01", "2001-02-01", "2001-03-01"], "x": [1.0, 2.0, 3.0]}).to_csv(Path(t) / "A.csv", index=False)
            pd.DataFrame({"d": ["2001-03-01", "2001-04-01"], "x": [7.0, 8.0]}).to_csv(Path(t) / "B.csv", index=False)
            r = v1.rate(["A", "B"], DAYS)
        finally:
            v1.RAW = raw
    assert np.isclose(r.loc["2001-02-15"], 0.01) and np.isclose(r.loc["2001-03-15"], 0.02) and np.isclose(r.loc["2001-04-16"], 0.07)


def test_goal_windows_and_verdict():
    d = pd.bdate_range("2000-01-03", "2008-12-31")
    s = pd.Series(1.05 ** (np.arange(len(d)) / 252), d)
    w = v1.goal_windows(pd.Series(1.08 ** (np.arange(len(d)) / 252), d), s, 5)
    assert w["windows"] > 40 and w["both"] == 1.0
    w = v1.goal_windows(pd.Series(1.07 ** (np.arange(len(d)) / 252), d), s, 5)
    assert w["return"] == 0.0 and w["drawdown"] == 1.0
    old = {"cagr": .12, "qqq": .11, "drop": [-.7, -.5, -.8]}
    third = {"cagr": .10, "qqq": .105}
    assert v1.verdict(True, old, [third] * 3)["verdict"] == "PASS"
    assert v1.verdict(False, old, [third] * 3)["verdict"] == "BLOCKED"
    assert v1.verdict(True, {**old, "cagr": .114}, [third] * 3)["verdict"] == "FAIL"
    assert v1.verdict(True, {**old, "drop": [-.81, -.5, -.8]}, [third] * 3)["verdict"] == "FAIL"
    assert v1.verdict(True, old, [third, third, {"cagr": .10, "qqq": .1101}])["verdict"] == "FAIL"


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
