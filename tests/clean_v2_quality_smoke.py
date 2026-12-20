"""Offline checks for research/clean_v2/sec_quality.py and run_quality.py (synthetic rows, no network).

1. ROA sums 4 consecutive quarters over the first-filed Assets on the last quarter's end, and is
   usable from the latest input; a gap in the quarters or a missing Assets value gives no row.
2. Issuance compares two values inside one filing, so a split restated in that filing cancels;
   a filing without a quarter pair falls back to the annual pair.
3. The lookup takes the latest end usable by t (first usable on a tie) and drops stale values.
4. The arms drop only names with a value past the cut; a missing value keeps the name.

Run: python tests/clean_v2_quality_smoke.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "clean_v2"))
import sec_quality as sq  # noqa: E402

T = pd.Timestamp


def facts(rows) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=["start", "end", "val", "accn", "filed"])
    for c in ("start", "end", "filed"):
        df[c] = pd.to_datetime(df[c])
    df["dur"] = (df.end - df.start).dt.days
    return df.sort_values(["filed", "accn"]).reset_index(drop=True)


def test_roa():
    q = pd.DataFrame({"end": pd.to_datetime(["2022-03-31", "2022-06-30", "2022-09-30", "2022-12-31",
                                             "2023-03-31", "2023-09-30"]),
                      "q": [10.0, 20.0, 30.0, -40.0, 50.0, 60.0],
                      "avail": pd.to_datetime(["2022-05-10", "2022-08-10", "2022-11-10", "2023-02-21",
                                               "2023-05-10", "2023-11-10"])})
    assets = facts([(None, "2022-12-31", 400.0, "k1", "2023-02-25"),   # filed after the 10-K quarter
                    (None, "2022-12-31", 999.0, "q9", "2023-05-09"),   # later comparative: ignored
                    (None, "2023-03-31", 0.0, "q1", "2023-05-09")])    # zero assets: no row
    r = sq.roa_rows(q, assets).set_index("end")
    assert list(r.index) == [T("2022-12-31")], r                       # 2023-09-30: 4 quarters not consecutive
    assert abs(r.loc["2022-12-31", "value"] - 20.0 / 400.0) < 1e-12
    assert r.loc["2022-12-31", "avail"] == T("2023-02-26")             # Assets filed later than the quarters


def test_issuance_split_and_annual_fallback():
    df = facts([
        # 10-Q after a 4:1 split: both quarters restated in the same filing -> +1% growth
        ("2020-04-01", "2020-06-30", 404.0, "q2", "2020-08-01"),
        ("2019-04-01", "2019-06-30", 400.0, "q2", "2020-08-01"),
        ("2020-01-01", "2020-06-30", 405.0, "q2", "2020-08-01"),       # six months: not a quarter
        # the pre-split filing of the prior year, unadjusted, in its own filing
        ("2019-04-01", "2019-06-30", 100.0, "q0", "2019-08-01"),
        ("2018-04-01", "2018-06-30", 98.0, "q0", "2019-08-01"),
        # 10-K with annual values only
        ("2020-01-01", "2020-12-31", 420.0, "k1", "2021-02-20"),
        ("2019-01-01", "2019-12-31", 400.0, "k1", "2021-02-20"),
        # a filing without any prior-year value gives no row
        ("2021-01-01", "2021-03-31", 430.0, "q3", "2021-05-01"),
    ])
    r = sq.issuance_rows(df).set_index("end").sort_index()
    assert list(r.index) == [T("2019-06-30"), T("2020-06-30"), T("2020-12-31")], r
    assert abs(r.loc["2020-06-30", "value"] - np.log(404 / 400)) < 1e-12   # no 4x jump from the split
    assert abs(r.loc["2019-06-30", "value"] - np.log(100 / 98)) < 1e-12
    assert abs(r.loc["2020-12-31", "value"] - np.log(420 / 400)) < 1e-12
    assert r.loc["2020-12-31", "avail"] == T("2021-02-21")


def test_lookup():
    tab = pd.DataFrame({"cik": ["1"] * 4,
                        "end": pd.to_datetime(["2022-03-31", "2022-06-30", "2022-06-30", "2022-09-30"]),
                        "avail": pd.to_datetime(["2022-05-01", "2022-09-01", "2022-08-01", "2022-11-01"]),
                        "value": [0.1, 0.3, 0.2, 0.4]})
    lk = sq.PitLookup(tab, {"AAA": "1"})
    at = lambda d: lk.at(T(d), ["AAA", "ZZZ"])  # noqa: E731
    assert np.isnan(at("2022-04-30")["AAA"]) and np.isnan(at("2022-05-31")["ZZZ"])
    assert at("2022-05-31")["AAA"] == 0.1
    assert at("2022-08-31")["AAA"] == 0.2                 # same end in two filings: first usable
    assert at("2022-09-30")["AAA"] == 0.2
    assert at("2022-11-30")["AAA"] == 0.4
    assert at("2023-03-16")["AAA"] == 0.4                 # 135 days after 2022-11-01: still usable
    assert np.isnan(at("2023-03-17")["AAA"])              # 136 days: stale


def test_arm_exclusion_keeps_missing():
    import run_quality as rq
    idx = ["A", "B", "C", "D"]
    roa = pd.Series([0.05, -0.01, np.nan, 0.0], index=idx)
    iss = pd.Series([0.10, np.log(1.05), np.nan, -0.2], index=idx)
    assert list(rq.excluded("Q", roa, iss)) == [False, True, False, False]
    assert list(rq.excluded("I", roa, iss)) == [True, False, False, False]
    assert set(rq.ACCOUNTS) == {"main", "concentrated", "conc_x80"}
    assert rq.run_kwargs(rq.ACCOUNTS["conc_x80"]) == {"n": 8, "keep": 15, "stop": None, "sector_cap": 0.40}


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
