"""Checks for research/qqq_core/leaders_v1.py and leaders_data.py on made-up data. Run: python tests/leaders_v1_smoke.py"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.dont_write_bytecode = True
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "research" / p) for p in ("qqq_core", "clean_v2")]
import leaders_data as ld  # noqa: E402
import leaders_v1 as l  # noqa: E402


def filings():
    ends = pd.to_datetime(["2018-12-31", "2019-03-31", "2019-12-31", "2020-03-31"])
    d = pd.DataFrame({"cik": "1", "end": ends, "rev": [100.0, 110, 150, 180], "op": [10.0, 11, 30, 45], "ni": [5.0, 5, 6, 7],
                      "cfo": [20.0, 21, 22, 23], "assets": [200.0, 200, 250, 250], "gp": np.nan, "cost": [40.0, 44, 60, 60]})
    for k in ("rev", "op", "ni", "cfo", "assets", "gp", "cost"):
        d["a_" + k] = ends + pd.Timedelta(days=40)
    d.loc[2, "a_assets"] = pd.Timestamp("2020-04-20")                                     # one input comes out later than the others
    return d


def test_measures_wait_for_their_last_input():
    x = ld.measures(filings())
    at = lambda n, e: x[n][x[n].end == e].iloc[0]  # noqa: E731
    assert np.isclose(at("growth", "2019-12-31").val, 0.5) and np.isclose(at("gm", "2019-12-31").val, 0.6)
    assert np.isclose(at("accel_q", "2020-03-31").val, (180 / 110 - 1) - 0.5)
    assert np.isclose(at("d_opm", "2019-12-31").val, 0.2 - 0.1) and np.isclose(at("opgrow", "2019-12-31").val, 0.2)
    assert at("cfoa", "2019-12-31").avail == pd.Timestamp("2020-04-20") and at("growth", "2019-12-31").avail == pd.Timestamp("2020-02-09")
    early, late = ld.asof(x, ["1", "2"], pd.Timestamp("2020-04-19")), ld.asof(x, ["1"], pd.Timestamp("2020-04-20"))
    assert np.isnan(early.cfoa[0]) and np.isclose(late.cfoa[0], 22 / 250) and early.loc[1].isna().all()
    assert np.isclose(early.growth[0], 0.5)
    assert ld.asof(x, ["1"], pd.Timestamp("2021-06-30")).isna().all().all()               # too old to use


def test_free_cash_flow_waits_for_capital_spending():
    d = filings()
    d["capex"], d["a_capex"] = [5.0, np.nan, 9.0, np.nan], [d.a_cfo[0], pd.NaT, pd.Timestamp("2020-04-20"), pd.NaT]
    x = ld.measures(d)
    for name, val in (("fcfm", 13 / 150), ("_fcf", 13.0)):
        r = x[name].set_index("end")
        assert np.isclose(r.val["2019-12-31"], val) and r.avail["2019-12-31"] == pd.Timestamp("2020-04-20")
        assert r.avail["2020-03-31"] == d.a_cfo[3]                                         # none reported: nothing to wait for
    assert ld.asof(x, ["1"], pd.Timestamp("2020-04-19"))._fcf[0] != 13.0


def test_price_measures_ignore_later_months():
    W = pd.DataFrame({"A": np.arange(1.0, 21), "B": 5.0}, index=pd.date_range("2019-01-31", periods=20, freq="ME"))
    a = ld.price_measures(W, 14, ["A", "B"])
    W.iloc[15:] = 999.0
    assert a.equals(ld.price_measures(W, 14, ["A", "B"])) and np.isclose(a.at["A", "lo52"], 15 / 3) and np.isclose(a.at["A", "r12_1"], 14 / 3)


def made_up(months=90, names=60, seed=0):
    rng, days = np.random.default_rng(seed), list(pd.date_range("2015-01-31", periods=months, freq="ME"))
    idx = [f"N{i:02d}" for i in range(names)]
    panel = {t: pd.DataFrame(rng.normal(size=(names, len(ld.FEATURES))), idx, ld.FEATURES) for t in days}
    out = {t: 0.3 * panel[t]["gm"] + pd.Series(rng.normal(size=names), idx) for t in days[:-12]}
    return panel, out, {t: t + pd.DateOffset(months=12) + pd.Timedelta(days=4) for t in out}


def test_scores_learn_only_from_finished_outcomes():
    panel, out, done = made_up()
    s, days = l.scores(panel, out, done), sorted(panel)
    first = min(s)
    assert len(l.teachers(days, done, first)) == 36 and all(done[d] < first for d in l.teachers(days, done, first))
    assert np.mean([s[t].corr(panel[t]["gm"].rank()) for t in s]) > 0.5                   # it finds the measure that matters
    t = [d for d in s if d.month == 12][1]                                                # a year with newly learnt weights
    other = {d: v if done[d] < t else -100 * v for d, v in out.items()}                   # everything not finished by t is changed
    later = {d: v if d <= t else v * -1 for d, v in panel.items()}
    z = l.scores(later, other, done)
    assert all(z[d].equals(s[d]) for d in s if d <= t)
    end = [d for d in s if d.month == 12][2]
    assert not l.scores(panel, {d: v if done[d] < t else -v for d, v in out.items()}, done)[end].equals(s[end])


def test_account_buys_next_day_keeps_winners_and_parks_the_rest():
    cal = pd.bdate_range("2021-01-01", periods=6)
    L = pd.DataFrame({"A": [1.0, 1, 4, 4, 4, 4], "B": [1.0, 1, 1, 1, 1, 2], "B2": 1.0, "C": [1.0, 1, 1, 1, 1, 3], "QQQ": [1.0, 1, 1, 1, 2, 2]}, cal)
    ranked = {cal[0]: ["A", "B", "B2", "C"], cal[2]: ["C", "B", "B2", "A"]}
    nav, log = l.account(L, ranked, {"B": "b", "B2": "b"}, cost=0.0, slots=2, keep=3)
    assert nav.index[0] == cal[1] and np.allclose(nav[:3], [1, 2.5, 2.5])                 # half in A at 1, not at the decision day's price
    w = log["log"][1][1]                                                                  # A left the best three: 2.0 to C (at most 1.5 slots), rest waits
    assert set(w) == {"B", "C", "QQQ"} and np.isclose(w["C"], 0.75) and np.isclose(w["QQQ"], 0.05) and log["sold"] == 1
    assert np.isclose(nav.iloc[-2], 2.5 + 0.125) and np.isclose(nav.iloc[-1], 1.0 + 1.875 * 3 + 0.25)
    paid, _ = l.account(L, {cal[0]: ["A", "B"]}, {}, cost=0.01, slots=2, keep=2)
    assert np.isclose(paid.iloc[0], 0.99)


def test_waiting_money_pays_for_the_next_purchase():
    cal = pd.bdate_range("2021-01-01", periods=6)
    L = pd.DataFrame({"A": [1.0, 1, 4, 4, 4, 4], "B": 1.0, "C": 1.0, "D": 1.0, "QQQ": 1.0}, cal)
    nav, log = l.account(L, {cal[0]: ["A", "B"], cal[2]: ["C", "B"], cal[3]: ["C", "D"]}, {}, cost=0.0, slots=2, keep=2)
    assert np.allclose(nav[1:], 2.5) and np.isclose(sum(log["log"][-1][1].values()), 1.0)
    assert np.isclose(log["log"][-1][1]["D"], 0.25) and "QQQ" not in {k for k, v in log["log"][-1][1].items() if v > 1e-9}


def test_measures_and_verdict():
    cal = pd.bdate_range("2021-01-01", "2023-12-29")
    q = pd.Series(1.1 ** (np.arange(len(cal)) / 252), cal)
    r = l.measure(q ** 2, q)
    assert np.isclose(r["cagr"], (1 + r["qqq"]) ** 2 - 1) and r["max_dd"] == 0 and len(r["years"]) == 3
    ok = {"excess": 0.03, "t": 2.1, "halves": [0.0, 0.05]}
    late = {"excess": 0.01}
    assert l.verdict(ok, late, 0.96) == "pass" and l.verdict({**ok, "t": 1.0}, late, 0.96) == "watch"
    assert l.verdict({**ok, "halves": [-0.02, 0.1]}, late, 0.99) == "fail" and l.verdict(ok, {"excess": -0.001}, 0.99) == "fail"
    assert l.verdict(ok, late, 0.85) == "fail" and l.verdict({**ok, "excess": 0.004}, late, 0.99) == "fail"
    x = l.half_half(pd.Series([1.0, 2.0, 2.0], pd.to_datetime(["2021-01-04", "2021-12-31", "2022-01-03"])), pd.Series(1.0, pd.to_datetime(["2021-01-04", "2021-12-31", "2022-01-03"])))
    assert np.isclose(x.iloc[1], 1.5) and np.isclose(x.iloc[2], 1.5 - 2 * l.COST * 0.25)


def test_random_accounts_stay_near_the_average_name():
    cal = pd.bdate_range("2021-01-01", periods=60)
    L = pd.DataFrame({f"N{i}": 1.001 ** np.arange(60) for i in range(50)}, cal)
    pool = list(L.columns)
    f = l.luck(L.assign(QQQ=1.0), {cal[0]: pool, cal[30]: pool}, 0.1, 20)
    assert np.all(f < 1.001 ** 58) and np.all(f > 0.99 * 1.001 ** 58)


def test_random_accounts_park_waiting_money_like_the_tested_one():
    cal = pd.bdate_range("2021-01-01", periods=12)
    L = pd.DataFrame({f"N{i:02d}": 1.0 for i in range(23)}, cal).assign(QQQ=2.0 ** np.arange(12))
    L.loc[cal[2]:, "N00"] = 9.0                                                              # sold far above one new name's limit
    pools = {cal[0]: list(L.columns[:20]), cal[3]: list(L.columns[1:21]), cal[6]: list(L.columns[2:22])}
    nav, log = l.account(L, pools, {}, keep=20)
    assert log["log"][1][1]["QQQ"] > 0.1 and log["sold"] == 2
    assert np.allclose(l.luck(L, pools, 0.0, 3), nav.iloc[-1])                                # no choice left: the same account


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    for n, f in tests:
        f()
        print("PASS", n)
    print(f"{len(tests)}/{len(tests)} passed")
