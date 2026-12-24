"""Checks for research/qqq_core/concentration_v1.py and concentration_data.py on made-up data. Run: python tests/concentration_v1_smoke.py"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.dont_write_bytecode = True
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "research" / p) for p in ("qqq_core", "clean_v2")]
import concentration_data as cd  # noqa: E402
import concentration_v1 as c1  # noqa: E402

T = pd.Timestamp
MONTHS = pd.date_range("2013-12-31", "2019-12-31", freq="ME")
NAMES = [f"C{i:02d}" for i in range(40)]


def world(managers=24, seed=0):
    """Managers with 6 fixed names each; the first three hold names that rise faster. Values follow the price."""
    rng = np.random.default_rng(seed)
    r = 0.01 + rng.normal(0, 0.05, (len(MONTHS), len(NAMES)))
    r[:, :6] += 0.03
    r[0] = 0
    P = pd.DataFrame(100 * np.cumprod(1 + r, axis=0), MONTHS, NAMES)
    rows = []
    for k in range(managers):
        names = NAMES[k:k + 6] if k < 3 else list(rng.choice(NAMES[6:], 6, replace=False))
        shares = np.arange(6, 0, -1) * 1e6
        for q in pd.date_range("2013-12-31", "2019-09-30", freq="QE"):
            rows += [(f"{k}-{q:%y%m}", c, s * P.at[q, c], s, 6, str(k), q, q + pd.Timedelta(days=44)) for c, s in zip(names, shares)]
    h = pd.DataFrame(rows, columns=["accession", "cusip", "value", "shares", "n", "cik", "period", "filed"])
    F = P / P.shift(1)
    return h, F, P, pd.Series(0.01, MONTHS[1:])


def copies(h, F, P, more=()):
    """`more`: filings that count for nothing themselves, as (cik, period, filed)."""
    s = h[["cik", "period", "filed"]].drop_duplicates()
    return c1.copies(h, pd.concat([s, pd.DataFrame(list(more), columns=s.columns)]) if more else s, F, P)


def test_a_portfolio_earns_only_after_the_month_end_that_follows_its_filing():
    h, F, P, _ = world(1)
    h = h[h.period == T("2014-03-31")]                                                     # filed 2014-05-14
    c = copies(h, F, P)["0"].dropna()
    assert list(c.index) == list(pd.date_range("2014-06-30", "2014-09-30", freq="ME"))
    s, p = h.set_index("cusip").shares, P[h.cusip]
    v = (p * s).sum(axis=1)
    assert np.isclose(c.iloc[0], v["2014-06-30"] / v["2014-05-31"] - 1) and np.isclose(c.iloc[3], v["2014-09-30"] / v["2014-08-31"] - 1)
    late = copies(h.assign(filed=T("2014-05-31")), F, P)["0"].dropna()                  # filed on the month-end day itself
    assert late.index[0] == T("2014-07-31")


def test_the_newer_portfolio_takes_over():
    h, F, P, _ = world(1)
    new = h.period == T("2014-06-30")
    h = h[(h.period == T("2014-03-31")) | (new & (h.cusip == "C00"))]                       # one name left in the new filing
    c = copies(h.assign(n=6), F, P)["0"].dropna()
    assert np.isclose(c["2014-09-30"], F.at[T("2014-09-30"), "C00"] - 1) and not np.isclose(c["2014-08-31"], F.at[T("2014-08-31"), "C00"] - 1)


def test_a_newer_filing_that_does_not_count_still_ends_the_old_one():
    h, F, P, _ = world(1)
    old, new = h[h.period == T("2014-03-31")], h[h.period == T("2014-06-30")]
    until = lambda c: list(c["0"].dropna().index)  # noqa: E731
    assert until(copies(pd.concat([old, new.assign(n=4)]), F, P)) == list(pd.date_range("2014-06-30", "2014-08-31", freq="ME"))
    assert until(copies(old, F, P, [("0", T("2014-06-30"), T("2014-08-13"))])) == list(pd.date_range("2014-06-30", "2014-08-31", freq="ME"))
    assert until(copies(old, F, P, [("0", T("2014-06-30"), T("2014-07-10"))])) == list(pd.date_range("2014-06-30", "2014-07-31", freq="ME"))


def test_the_priced_share_is_measured_on_the_reported_values():
    h, F, P, _ = world(1)
    h = h[(h.period == T("2014-03-31")) & h.cusip.isin(["C00", "C01"])].assign(value=[6e8, 4e8], shares=[6e8 / P.at[T("2014-03-31"), "C00"], 1e6])
    F = F.drop(columns=["C01"])
    F.loc["2014-04-30":"2014-05-31", "C00"] = 2.0                                          # 60% has a price, however much it grows
    assert copies(h.assign(n=6), F, P)["0"].isna().all()
    assert copies(h.assign(n=6, value=[8e8, 2e8]), F, P)["0"].notna().sum() == 4


def test_unpriced_or_small_portfolios_have_no_record():
    h, F, P, _ = world(1)
    h = h[h.period == T("2014-03-31")]
    assert copies(h, F.drop(columns=["C00"]), P)["0"].isna().all()                     # 29% of the value has no price
    assert copies(h, F.drop(columns=["C05"]), P)["0"].notna().sum() == 4
    assert copies(h.assign(value=h.value / 1000), F, P)["0"].notna().sum() == 4        # the same filing in thousands
    assert copies(h.assign(value=h.value / 100, shares=h.shares / 100), F, P)["0"].isna().all()


def test_choice_uses_the_record_before_the_day_and_filings_made_before_it():
    h, F, P, q = world()
    t = T("2018-05-31")
    copy = copies(h, F, P)
    s, g = c1.able(copy, q, h, t)
    x = copy.loc["2015-05-31":"2018-04-30"]
    x = x.sub(q.reindex(x.index), axis=0)
    assert len(x) == 36 and np.isclose(s["5"], x["5"].mean() / x["5"].std()) and set(g.period) == {T("2018-03-31")}
    assert set(s.sort_values(ascending=False).index[:3]) == {"0", "1", "2"}
    h2 = h.copy()
    h2.loc[(h2.cik == "0") & (h2.period == T("2018-03-31")), "filed"] = t                  # filed on the day: too late
    assert "0" not in c1.able(copy, q, h2, t)[0].index
    copy.loc["2017-01-31", "1"] = np.nan                                                    # a hole in the record
    assert "1" not in c1.able(copy, q, h, t)[0].index
    h2.loc[(h2.cik == "2") & (h2.period == T("2018-03-31")), "n"] = 31                      # more than 30 positions
    assert "2" not in c1.able(copy, q, h2, t)[0].index


def test_nothing_after_the_decision_changes_it():
    h, F, P, q = world()
    t = T("2018-05-31")
    pick = lambda h, F, P, q: c1.book(*(lambda s, g: (g, list(s.sort_values(ascending=False).index[:10])))(*c1.able(copies(h, F, P), q, h, t)), F.columns)  # noqa: E731
    whole = pick(h, F, P, q)
    cut = pick(h[h.filed <= t], F[:t], P[:t], q[:t])
    F2 = F.copy()
    F2.loc[t:] = 3.0                                                                        # not even the decision month itself
    assert whole.equals(cut) and whole.equals(pick(h, F2, P, q)) and np.isclose(whole.sum(), 1)


def test_book_is_the_largest_position_with_a_price():
    g = pd.DataFrame({"cik": list("aabbcc"), "cusip": ["X", "Y", "X", "Z", "W", "Y"], "value": [5.0, 4, 9, 1, 7, 6]})
    b = c1.book(g, ["a", "b", "c"], pd.Index(["X", "Y", "Z"]))
    assert b.to_dict() == {"X": 2 / 3, "Y": 1 / 3}
    assert c1.book(g, ["b"], pd.Index(["Z"])).to_dict() == {"Z": 1.0}


def test_account_pays_for_trades_and_waits_out_missing_prices():
    F = pd.DataFrame({"X": [1, 1.1, 1.2, np.nan], "Y": [1, 1.0, 0.5, 2.0]}, pd.date_range("2020-01-31", periods=4, freq="ME"))
    r = c1.account({F.index[0]: pd.Series({"X": 0.5, "Y": 0.5}), F.index[2]: pd.Series({"Y": 1.0})}, F, 0.01)
    assert np.isclose(r.iloc[0], 1.05 * 0.99 - 1)
    held = pd.Series({"X": 0.55, "Y": 0.5}) / 1.05
    assert np.isclose(r.iloc[1], held.X * 1.2 + held.Y * 0.5 - 1)
    held = pd.Series({"X": held.X * 1.2, "Y": held.Y * 0.5}) / (1 + r.iloc[1])
    assert np.isclose(r.iloc[2], 2.0 * (1 - 0.01 * 2 * held.X) - 1)
    flat = c1.account({F.index[0]: pd.Series({"X": 1.0})}, F, 0.0)
    assert np.isclose(flat.iloc[2], 0.0)


def test_random_managers_run_through_the_same_account():
    h, F, P, q = world()
    copy, days = copies(h, F, P), [T("2018-05-31"), T("2018-08-31"), T("2018-11-30")]
    ready = {t: c1.able(copy, q, h, t) for t in days}
    F = F[:"2019-02-28"].copy()
    F.loc["2018-07-31", "C10"] = np.nan
    F.loc["2018-08-31", [c for c in NAMES if c in set(h[h.cik == "7"].cusip)]] = np.nan      # nothing to buy for this manager
    got = c1.luck(ready, F, 5)
    rng = np.random.default_rng(20261224)
    picks = {t: [list(rng.choice(np.arange(len(s)), 10, replace=False)) for _ in range(5)] for t, (s, _) in ready.items()}
    for k in range(5):
        books = {t: c1.book(g, [sorted(s.index)[i] for i in picks[t][k]], F.columns[F.loc[t].notna()]) for t, (s, g) in ready.items()}
        assert np.allclose(got[k], c1.account(books, F))
    assert any("7" == sorted(ready[days[1]][0].index)[i] for k in range(5) for i in picks[days[1]][k])
    cut = c1.since(got[0], T("2018-07-31"))
    assert np.isclose(cut.iloc[0], (1 + got[0]["2018-08-31"]) * 0.9975 - 1) and np.isclose(cut.iloc[1], got[0]["2018-09-30"]) and len(cut) == 7


def test_ten_managers_are_enough_when_one_of_them_has_no_price():
    h, F, P, q = world(10)
    t = T("2018-05-31")
    ready = {t: c1.able(copies(h, F, P), q, h, t)}
    F = F[:"2018-08-31"].copy()
    F.loc[t, [c for c in NAMES if c in set(h[h.cik == "0"].cusip)]] = np.nan
    s, g = ready[t]
    assert len(s) == 10 and np.allclose(c1.luck(ready, F, 2)[0], c1.account({t: c1.book(g, list(s.index), F.columns[F.loc[t].notna()])}, F))


def test_splits_are_repaired_only_when_the_holders_shares_moved():
    P = pd.DataFrame({"S": [100, 50, 25.5, 26], "D": [100, 50, 25.5, 26]}, pd.date_range("2020-03-31", periods=4, freq="ME"), dtype=float)
    q = [T("2020-03-31"), T("2020-06-30")]
    holders = pd.DataFrame([(k, c, pm, s) for k in "abc" for c, m in (("S", 2), ("D", 1)) for pm, s in zip(q, (10, 10 * m))],
                           columns=["cik", "cusip", "pm", "shares"])
    none = pd.DataFrame(index=P.index)
    assert np.isclose(cd.factors(P, holders, none).loc["2020-05-31", "S"], 0.51)            # two months fit a split: not repaired
    P.loc["2020-05-31":, "S"] = [51, 52]
    f = cd.factors(P, holders, none)
    assert np.isclose(f.at[T("2020-04-30"), "S"], 1.0) and np.isclose(f.at[T("2020-05-31"), "S"], 1.02) and np.isclose(f.at[T("2020-04-30"), "D"], 0.5)
    f = cd.factors(P, holders, pd.DataFrame({"D": [np.nan, 1.3, np.nan, np.nan]}, P.index))
    assert np.isclose(f.at[T("2020-04-30"), "D"], 1.3) and np.isclose(f.at[T("2020-05-31"), "D"], 0.51)


def test_first_original_filing_counts():
    s = pd.DataFrame({"accession": ["b", "a", "c", "d"], "cik": ["1", "1", "2", "3"], "period": T("2020-03-31"),
                      "filed": pd.to_datetime(["2020-06-01", "2020-05-10", "2020-09-01", "2020-03-31"])})
    assert list(cd.originals(s).accession) == ["a"]                                          # too late and too early are dropped


def test_verdict_borders():
    r = {"excess": 0.02, "t": 2.0, "halves": [-0.01, 0.03]}
    assert c1.verdict(r, 0.95) == "pass" and c1.verdict(r, 0.94) == "watch" and c1.verdict(r | {"t": 1.9}, 0.99) == "watch"
    assert c1.verdict(r | {"halves": [-0.011, 0.2]}, 0.99) == "fail" and c1.verdict(r | {"excess": 0.004}, 0.99) == "fail"
    assert c1.verdict(r, 0.89) == "fail"


def test_study_runs_and_finds_the_planted_managers():
    h, F, P, q = world()
    out = c1.study(h, h[["cik", "period", "filed"]].drop_duplicates(), F, P, q, T("2017-08-31"), draws=200)
    a = out["account"]
    assert a["months"] == len(pd.date_range("2017-09-30", "2019-12-31", freq="ME")) and a["luck"]["beaten"] > 0.5
    late = c1.study(h, h[["cik", "period", "filed"]].drop_duplicates(), F, P, q, T("2017-08-31"), T("2017-09-30"), draws=20)
    assert late["account"]["months"] == a["months"] - 1 and np.allclose(late["returns"].iloc[1:], out["returns"].iloc[2:])
    assert out["described"]["record_rank_ic"][0] > 0 and out["described"]["managers"][0] >= 10


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
        print("ok", t.__name__)
    print(f"{len(tests)}/{len(tests)} passed")
