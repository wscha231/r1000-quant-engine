"""Checks for research/qqq_core/qld_stocks_v1.py on made-up returns. Run: python tests/qld_stocks_v1_smoke.py"""
from __future__ import annotations

import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "qqq_core"))
import qld_stocks_v1 as v1  # noqa: E402


def months(start: str, n: int, value=0.0) -> pd.Series:
    return pd.Series(value, pd.period_range(start, periods=n, freq="M"), dtype=float)


def test_account_by_hand():
    two, stock = months("2020-01", 4), months("2020-01", 4)
    two.iloc[0], stock.iloc[2], two.iloc[3] = 0.10, -0.05, 0.20
    r = v1.account(two, stock, share=0.4, side=0.01, inner=0.0)
    assert np.isclose(r.iloc[0], 0.04) and r.iloc[1] == 0                                 # January: 40% earns 10%; no reset in February
    a, b = 0.44, 0.6 * 0.95
    fee = 0.01 * (abs(a / (a + b) - 0.4) + abs(b / (a + b) - 0.6))
    assert np.isclose((1 + r.iloc[:3]).prod(), (a + b) * (1 - fee))                       # March: the weights are reset and paid for
    assert np.isclose(r.iloc[3], 0.4 * 0.20)                                              # April starts from 40/60 again


def test_every_holding_is_kept_until_the_quarter_ends():
    two, three = months("2020-01", 4), pd.DataFrame(0.0, pd.period_range("2020-01", periods=4, freq="M"), ["XLP", "XLV", "XLU"])
    three.loc["2020-01", "XLP"], three.loc["2020-02", "XLP"] = 1.0, -0.5
    r = v1.account(two, three, side=0.01, inner=0.0)
    assert np.allclose(r, [0.2, -1 / 6, 0, 0])                                            # up and back again: nothing gained, nothing to reset
    three.loc["2020-02", "XLP"] = 0.0
    r = v1.account(two, three, side=0.01, inner=0.0)
    assert np.isclose(r.iloc[2], -0.01 * ((0.4 - 0.4 / 1.2) + 2 * (0.2 - 0.2 / 1.2) + (0.4 / 1.2 - 0.2)))     # March: all four are reset and paid for
    three.loc["2020-03", "XLV"] = np.nan
    assert v1.account(two, three).isna().any()                                            # a missing month is not averaged away


def test_cost_inside_the_stocks_is_charged_every_month():
    r = v1.account(months("2020-01", 12), months("2020-01", 12), side=0.0, inner=0.012)
    assert np.allclose(r, -0.6 * 0.001, atol=2e-6)


def test_the_account_does_not_see_later_months():
    rng = np.random.default_rng(1)
    two, stock = (pd.Series(rng.normal(0, .05, 60), pd.period_range("2015-01", periods=60, freq="M")) for _ in range(2))
    full = v1.account(two, stock)
    assert np.allclose(full.iloc[:31], v1.account(two.iloc[:31], stock.iloc[:31]))


def test_compare_numbers_and_missing_months():
    q = months("2010-01", 24, 0.01)
    r = q + np.tile([0.002, 0.0], 12)
    d = v1.compare(r, q)
    assert np.isclose(d["index"], 1.01 ** 12 - 1) and d["excess"] > 0 and d["drop"] == [0, 0] and d["t"] > 2
    assert np.isclose(d["halves"][0], d["halves"][1]) and set(d["years"]) == {2010, 2011}
    for bad in (r.where(r.index != r.index[3]), r.iloc[1:]):
        try:
            v1.compare(bad, q)
        except SystemExit as e:
            assert "BLOCKED" in str(e)
        else:
            raise AssertionError("missing months were accepted")


def test_drop_counts_from_the_first_day():
    assert np.isclose(v1.drop(pd.Series([-0.5, 0.2, 1.0])), -0.5)


def test_verdict_borders():
    s = {"months": 100, "t": 1.65, "excess": .005, "halves": [-.01, .02], "drop": [-.53, -.50]}
    o, e = {"months": 300, "t": 1.65, "excess": .005}, {"excess": 0.0}
    assert v1.verdict(s, o, e)[0] == "pass" and np.isclose(v1.verdict(s, o, e)[1], 1.65 * (10 + 300 ** .5) / 20)
    for a, b, c in ((s | {"excess": .0049}, o, e), (s | {"halves": [-.011, .02]}, o, e), (s | {"drop": [-.531, -.50]}, o, e),
                    (s, o | {"excess": .0049}, e), (s, o, {"excess": -.0001}), (s | {"t": .5}, o | {"t": 1.2}, e)):
        assert v1.verdict(a, b, c)[0] == "watch"
    for a, b in ((s | {"excess": 0.0}, o), (s, o | {"excess": -.001}), (s | {"t": 0.5}, o | {"t": 0.7})):
        assert v1.verdict(a, b, e)[0] == "fail"


def test_month_returns_use_the_last_close_of_each_month():
    p = pd.DataFrame({"x": [1.0, 2.0, 3.0, 6.0]}, pd.to_datetime(["2020-01-30", "2020-01-31", "2020-02-27", "2020-03-31"]))
    assert np.allclose(v1.monthly(p)["x"].dropna(), [0.5, 1.0])


def test_french_files_are_read_from_the_monthly_value_weighted_table():
    old, v1.RAW = v1.RAW, Path(tempfile.mkdtemp())
    try:
        text = ("intro\n\n  Average Value Weighted Returns -- Monthly\n,NoDur,Hlth\n192607,  1.00, -99.99\n192608,  2.00,  3.00\n\n"
                "  Average Equal Weighted Returns -- Monthly\n,NoDur,Hlth\n192607,  9.00,  9.00\n")
        factors = "intro\n\n,Mkt-RF,SMB,HML,RF\n192607,  2.96,  1.00, -2.00,  0.22\n\n Annual Factors: January-December \n,Mkt-RF,SMB,HML,RF\n1927, 29.47,1,1,3.12\n"
        for name, body in (("12_Industry_Portfolios", text), ("F-F_Research_Data_Factors", factors)):
            with zipfile.ZipFile(v1.RAW / f"{name}.zip", "w") as z:
                z.writestr(name + ".csv", body)
        d, f = v1.french("12_Industry_Portfolios"), v1.french("F-F_Research_Data_Factors")
        assert d.shape == (2, 2) and np.isnan(d.iloc[0, 1]) and np.allclose(d.iloc[1], [.02, .03])
        assert len(f) == 1 and np.allclose(f.iloc[0][["Mkt-RF", "RF"]].astype(float), [.0296, .0022])
    finally:
        v1.RAW = old


def test_same_risk_mix_hits_the_volatility():
    rng = np.random.default_rng(3)
    q = pd.Series(rng.normal(.01, .05, 240), pd.period_range("2000-01", periods=240, freq="M"))
    d = v1.same_risk(2 * q - .003, q, 1.2 * q.std() * 12 ** .5)
    assert abs(d["vol"] / (q.std() * 12 ** .5) - 1.2) < .02


def test_the_run_keeps_the_funds_and_industries_apart():
    rng, old = np.random.default_rng(5), (v1.RAW, v1.stocks)
    span = pd.period_range("1926-07", "2026-11", freq="M")
    s = pd.DataFrame(rng.normal(.008, .05, (len(span), 10)), span,
                     ["low_beta", "low_variance", "profitable", "cheap", *v1.SAFE, "market", "tech", "rf"]).assign(rf=.002)
    days = pd.period_range("2006-06", "2026-11", freq="M").to_timestamp("M")
    v1.RAW, v1.stocks = Path(tempfile.mkdtemp()), lambda: s
    pd.DataFrame(100 * np.exp(rng.normal(.008, .05, (len(days), len(v1.TICKERS))).cumsum(axis=0)), days, v1.TICKERS).to_csv(v1.RAW / "prices.csv")
    try:
        out, p = v1.run(), v1.monthly(pd.read_csv(v1.RAW / "prices.csv", index_col=0, parse_dates=True))
    finally:
        v1.RAW, v1.stocks = old
    o = s.loc[v1.OLD[0]:v1.OLD[1]]
    for got, two, three in ((out["etf"], p["QLD"].iloc[1:], p[v1.FUNDS].iloc[1:]),
                            (out["old"], 2 * o["tech"] - o["rf"] - v1.FUND / 12, o[v1.SAFE])):
        want, worth = np.array([.4, .2, .2, .2]), 1.0
        for _, x in pd.concat([two, three - v1.INNER / 12], axis=1).groupby(two.index.asfreq("Q")):      # quarter by quarter, by hand
            end = want * (1 + x).prod().to_numpy()
            worth *= end.sum() * (1 - (v1.SIDE * np.abs(end / end.sum() - want).sum() if x.index[-1].month % 3 == 0 else 0))
        assert np.isclose(got["cagr"], worth ** (12 / len(two)) - 1)


if __name__ == "__main__":
    tests = [f for n, f in sorted(globals().items()) if n.startswith("test_")]
    for f in tests:
        f()
        print("ok", f.__name__)
    print(f"{len(tests)}/{len(tests)} passed")
