"""Checks for research/qqq_core/masters_v1.py against prereg/MASTERS_V1.md on made-up data. Run: python tests/masters_v1_smoke.py"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.dont_write_bytecode = True
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "research" / p) for p in ("qqq_core", "clean_v2")]
import masters_v1 as m  # noqa: E402

DAY = pd.Timedelta(days=1)


def flows(quarter, years=(2012, 2016), late=40):
    """SEC-style facts: year-to-date values of 10-Qs and the full year of the 10-K, `quarter(n)` for the n-th quarter."""
    out, n = [], 0
    for y in range(*years):
        total = 0.0
        for q in range(4):
            total += quarter(n)
            n += 1
            end = pd.Timestamp(y, 3 * q + 3, 1) + pd.offsets.MonthEnd(0)
            out.append({"start": f"{y}-01-01", "end": f"{end:%Y-%m-%d}", "val": total, "filed": f"{end + late * DAY:%Y-%m-%d}", "accn": f"{y}{q}"})
    return out


def usd(rows):
    return {"units": {"USD": rows}}


def test_twelve_months_from_first_filed_values():
    rows = flows(lambda n: n + 1.0)
    rows.append({**rows[-1], "val": 999.0, "filed": "2017-01-01", "accn": "z"})          # a later restatement is ignored
    t = m.ttm(m.first_filed(rows)).set_index("end")
    assert t.loc["2013-06-30", "val"] == 3 + 4 + 5 + 6 and t.loc["2015-12-31", "val"] == 13 + 14 + 15 + 16
    assert t.loc["2013-06-30", "avail"] == pd.Timestamp("2013-06-30") + 41 * DAY              # the day after filing
    assert pd.Timestamp("2012-06-30") not in t.index                                      # no earlier year yet


def test_company_measures_and_changed_tag():
    assets = [{"end": r["end"], "val": 100.0, "filed": r["filed"], "accn": r["accn"]} for r in flows(lambda n: 1.0)]
    sales = flows(lambda n: 10.0 * 1.1 ** (n // 4))
    old, new = sales[:12], sales[12:]
    f = {"Assets": usd(assets), m.CASH_FLOW[0]: usd(flows(lambda n: 1.0 + n // 4)), m.REVENUE[2]: usd(old), m.REVENUE[1]: usd(new)}
    x = m.company(f).set_index("end")
    last = x.loc["2015-12-31"]
    assert np.allclose([last.quality, last.better, last.faster], [0.16, 0.04, 0.0])
    assert last.avail == pd.Timestamp("2015-12-31") + 41 * DAY
    assert "2015-06-30" in x.index.strftime("%Y-%m-%d")                                 # the twelve months span both tags
    assert m.company({}).empty


def test_first_public_value_wins():
    a = m.table([(pd.Timestamp("2018-03-31"), 1.0, pd.Timestamp("2019-02-01"))])
    b = m.table([(pd.Timestamp("2018-03-31"), 2.0, pd.Timestamp("2018-05-01"))])
    assert m.first_public([a, b])["val"].tolist() == [2.0]
    assert m.first_public([a, b.assign(avail=a["avail"])])["val"].tolist() == [1.0]


def market(n=600, k=40, seed=3):
    days = pd.bdate_range("2014-01-01", periods=n)
    r = np.random.default_rng(seed).normal(0, 0.01, (n, k))
    return pd.DataFrame(np.exp(r.cumsum(0)) * 50, index=days, columns=[f"S{i:02d}" for i in range(k)])


def test_score_uses_only_public_fresh_rows():
    A = market()
    t, names = A.index[-1], list(A.columns)
    f = pd.DataFrame({"cik": names, "end": t - 60 * DAY, "avail": t - 20 * DAY, "quality": np.arange(40.0), "better": np.arange(40.0), "faster": np.arange(40.0)})
    f.loc[0, "avail"], f.loc[1, "avail"] = t + DAY, t - 136 * DAY                          # not public yet; too old
    x = m.compounders(f, {c: c for c in names}, A, names, {c: "A" if i % 2 else "B" for i, c in enumerate(names)}, t)
    assert list(x.index) == names[2:]
    assert abs(x["score"].mean()) < 1e-9 and all(abs(np.corrcoef(x["score"], x[k].rank())[0, 1]) < 1e-9 for k in ("r1", "r3", "r12"))
    newer = pd.concat([f, f.iloc[[5]].assign(end=t - 30 * DAY, quality=-1.0)])
    assert m.compounders(newer, {c: c for c in names}, A, names, {}, t).loc["S05", "quality"] == -1.0


def test_groups_are_kept_twelve_months():
    days = pd.date_range("2020-01-31", periods=14, freq="ME")
    ret = {t: pd.Series({"a": 0.12, "b": 0.0}) for t in days}
    picks = {t: ["a"] if i == 0 else ["b"] for i, t in enumerate(days)}
    h = m.held(picks, ret)
    assert np.allclose(h.iloc[[0, 1, 11, 12]], [0.12, 0.06, 0.01, 0.0])
    assert np.allclose(m.held(picks, ret, 1).iloc[:2], [0.12, 0.0])


def test_weights_inside_a_group_move_with_prices():
    days = list(pd.date_range("2020-01-31", periods=3, freq="ME"))
    ret = dict(zip(days, (pd.Series({"a": 1.0, "b": 0.0}), pd.Series({"a": 0.0, "b": 1.0}), pd.Series({"a": 0.0, "b": 0.0}))))
    h = m.held({days[0]: ["a", "b"], days[1]: [], days[2]: []}, ret)
    assert np.allclose(h, [0.5, 1 / 3, 0.0]), h.tolist()                                 # bought once, not reset to half and half


def test_sold_stocks_are_compared_only_with_known_candidates():
    A = market(700, 3)
    q = [A.index[k] for k in (10, 100, 200, 300)]
    h = pd.DataFrame([{"period": d, "filed": d + 5 * DAY, "ticker": c} for d, own in zip(q, ("S00 S01", "S00", "S00 S02", "S00")) for c in own.split()])
    first = A.index[250]
    x = m.after_exit(h, A, {first: ["S00", "S01", "S02"]})
    assert x["exits"] == 1                                                               # the sale before the first list is left out
    i = A.index.searchsorted(q[3] + 5 * DAY, side="right")
    r = A.iloc[i + 252] / A.iloc[i] - 1
    assert np.isclose(x["mean_vs_average_stock"], r["S02"] - r.mean())


def test_overheated_group():
    A = market()
    V = pd.DataFrame(1e6, index=A.index, columns=A.columns)
    up = np.linspace(0, 1, 253)
    A["S00"].iloc[-253:] *= np.exp(1.6 * up)                                              # late and with rising volume
    A["S01"].iloc[-505:] *= np.exp(1.6 * np.linspace(0, 1, 505))                          # even rise, normal volume
    V["S00"].iloc[-63:] = 5e6
    x = m.overheated(A, V, list(A.columns), A.index[-1])
    assert x.loc[["S00", "S01"], "up"].all() and x["up"].sum() == 2
    assert x["hot"].tolist() == [c == "S00" for c in x.index]
    assert "S02" not in m.overheated(A.assign(S02=A["S02"].where(A.index > A.index[200])), V, list(A.columns), A.index[-1]).index


def test_easing_steps():
    r = pd.Series([2.0] * 12 + [1.75, 1.8, 2.25, 2.0], index=pd.period_range("2020-01", periods=16, freq="M"))
    e = m.easing(r)
    assert e.iloc[:12].isna().all() and e.iloc[12:].tolist() == [1.25, 1.0, 0.75, 1.0]


def test_copy_uses_the_newest_filing_and_moves_weights_with_prices():
    A = pd.DataFrame({"a": [10.0, 20, 20], "b": [10.0, 10, 10]}, index=pd.to_datetime(["2020-03-31", "2020-05-20", "2020-05-29"]))
    h = pd.DataFrame({"period": pd.Timestamp("2020-03-31"), "filed": pd.Timestamp("2020-05-15"), "ticker": ["a", "b"], "weight": [0.5, 0.5]})
    late = h.assign(period=pd.Timestamp("2020-06-30"), filed=pd.Timestamp("2020-05-29"), weight=[0.0, 1.0])
    w = m.copy_weights(pd.concat([h, late]), A, pd.Timestamp("2020-05-29"))                # filed the same day: not used yet
    assert np.allclose([w["a"], w["b"]], [2 / 3, 1 / 3])
    r = m.follow({0: w, 1: pd.Series({"b": 1.0})}, {0: pd.Series({"a": 0.0, "b": 0.0}), 1: pd.Series({"b": 0.1})})
    assert np.allclose(r, [-0.0025, 1.1 * (1 - 0.0025 * 4 / 3) - 1])


def test_verdict_levels():
    flat = pd.Series(np.tile([0.01, -0.01], 60))
    assert m.judge(flat + 0.003)["verdict"] == "PASS" and m.judge(flat + 0.003, (-0.01,))["verdict"] == "WATCH"
    assert m.judge(flat + 0.0012)["verdict"] == "WATCH" and m.judge(flat)["verdict"] == "FAIL"


def main() -> int:
    tests = [f for k, f in globals().items() if k.startswith("test_")]
    for f in tests:
        f()
        print("PASS", f.__name__)
    print(f"{len(tests)}/{len(tests)} passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
