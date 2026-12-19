"""Offline checks for research/clean_v2/sec_earnings.py (synthetic SEC rows, no network).

1. Only the first-filed value of a period is used; a later restatement is ignored.
2. A quarter is usable the day after filing; Q4 is annual minus 9 months, usable after the later filing.
3. SUE uses the prior-year quarter and the last 8 differences (at least 6).
4. The lookup at t uses only rows usable by t and drops values older than 135 days.

Run: python tests/clean_v2_sue_smoke.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "clean_v2"))
import sec_earnings as se  # noqa: E402


def rows() -> pd.DataFrame:
    """Calendar-year company, 2021-2024: 10-Q quarters, 10-K annual, a later restatement."""
    def filed(end: str) -> str:            # 10-Q filed 40 days after quarter end
        return str((pd.Timestamp(end) + pd.Timedelta(days=40)).date())

    out = []
    vals = {}
    for y in range(2021, 2025):
        for k, (s, e) in enumerate([("01-01", "03-31"), ("04-01", "06-30"), ("07-01", "09-30")]):
            v = 100.0 + 10 * (y - 2021) + k + (5 if (y, k) == (2023, 1) else 0)
            vals[(y, k)] = v
            out.append((f"{y}-{s}", f"{y}-{e}", v, filed(f"{y}-{e}")))
        q4 = 103.0 + 10 * (y - 2021) + (2 if y == 2024 else 0)
        nine = vals[(y, 0)] + vals[(y, 1)] + vals[(y, 2)]
        out.append((f"{y}-01-01", f"{y}-09-30", nine, filed(f"{y}-09-30")))  # 9-month YTD
        out.append((f"{y}-01-01", f"{y}-12-31", nine + q4, f"{y + 1}-02-20"))  # annual
    out.append(("2022-04-01", "2022-06-30", 999.0, "2023-07-20"))         # restated later
    df = pd.DataFrame(out, columns=["start", "end", "val", "filed"])
    for c in ("start", "end", "filed"):
        df[c] = pd.to_datetime(df[c])
    df["accn"] = [f"a{i:03d}" for i in range(len(df))]
    df["dur"] = (df.end - df.start).dt.days
    return df.sort_values(["filed", "accn"]).drop_duplicates(["start", "end"], keep="first")


def test_first_filed_and_q4():
    q = se.quarters(rows())
    assert len(q) == 16, len(q)
    q2 = q.set_index("end")
    assert q2.loc["2022-06-30", "q"] == 111.0              # first-filed value, not the restatement
    assert q2.loc["2022-06-30", "avail"] == pd.Timestamp("2022-08-10")   # filed 08-09, usable next day
    assert abs(q2.loc["2024-12-31", "q"] - 135.0) < 1e-9   # annual minus nine months
    assert q2.loc["2024-12-31", "avail"] == pd.Timestamp("2025-02-21")


def test_sue_definition():
    q = se.quarters(rows())
    s = se.sue_rows(q).set_index("end")
    # differences start in 2022; the sixth difference is 2023-06-30
    assert s.index.min() == pd.Timestamp("2023-06-30"), s.index.min()
    d = (q.set_index("end").q - q.set_index("end").q.shift(4)).dropna()
    want = d.loc["2024-12-31"] / np.std(d.loc[:"2024-12-31"].iloc[-8:].to_numpy(), ddof=1)
    assert abs(s.loc["2024-12-31", "sue"] - want) < 1e-12


def test_lookup_is_point_in_time():
    q = se.quarters(rows())
    tab = se.sue_rows(q).assign(cik="0000000001")
    lk = se.SueLookup(tab, {"X": "0000000001"})
    by_end = tab.set_index("end")
    t = pd.Timestamp("2025-02-20")                          # annual filed today: not usable yet
    assert lk.at(t, ["X"])["X"] == by_end.loc["2024-09-30"].sue
    assert lk.at(t + pd.Timedelta(days=1), ["X"])["X"] == by_end.loc["2024-12-31"].sue
    assert np.isnan(lk.at(pd.Timestamp("2025-08-01"), ["X"])["X"])   # older than 135 days
    assert np.isnan(lk.at(t, ["Y"])["Y"])                   # no CIK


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
