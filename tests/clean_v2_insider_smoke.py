"""Offline checks for research/clean_v2/sec_insider.py (a synthetic form345 zip, no network).

1. Only original Form 4 filings with a director or officer count; amendments, 10% owners alone,
   grants and purchases without a price are left out; a value is counted once per transaction.
2. B90 needs $10,000 of purchases filed in (t-90d, t], usable the day after filing.
3. NPR180 counts distinct insiders who bought and sold; no trades gives a missing value.

Run: python tests/clean_v2_insider_smoke.py
"""
from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "clean_v2"))
import sec_insider as si  # noqa: E402

T = pd.Timestamp


def _tsv(header: list[str], rows: list[list[str]]) -> str:
    return "\t".join(header) + "\n" + "".join("\t".join(r) + "\n" for r in rows)


def synthetic_zip() -> zipfile.ZipFile:
    sub = _tsv(["ACCESSION_NUMBER", "FILING_DATE", "PERIOD_OF_REPORT", "DOCUMENT_TYPE", "ISSUERCIK", "REMARKS"], [
        ["a1", "02-MAR-2024", "01-MAR-2024", "4", "0000000001", ""],   # CEO + her trust buy $12,000
        ["a2", "10-MAR-2024", "08-MAR-2024", "4/A", "0000000001", ""],  # amendment: ignored
        ["a3", "15-MAR-2024", "14-MAR-2024", "4", "0000000001", ""],   # 10% owner only: ignored
        ["a4", "20-MAR-2024", "19-MAR-2024", "4", "0000000001", ""],   # director sells
        ["a5", "25-MAR-2024", "22-MAR-2024", "4", "0000000001", ""],   # officer: grant (A) only
        ["a6", "05-APR-2024", "04-APR-2024", "4", "0000000002", ""],   # purchase with no price
        ["a7", "06-APR-2024", "05-APR-2024", "3", "0000000002", ""],   # Form 3: ignored
    ])
    own = _tsv(["ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNERNAME", "RPTOWNER_RELATIONSHIP", "RPTOWNER_TITLE"], [
        ["a1", "0000000101", "CEO", "Director,Officer", "CEO"],
        ["a1", "0000000102", "Trust", "Other", ""],
        ["a2", "0000000101", "CEO", "Officer", "CEO"],
        ["a3", "0000000103", "Fund", "TenPercentOwner", ""],
        ["a4", "0000000104", "Dir", "Director", ""],
        ["a5", "0000000105", "CFO", "Officer", "CFO"],
        ["a6", "0000000106", "Dir2", "Director", ""],
        ["a7", "0000000107", "Dir3", "Director", ""],
    ])
    tr = _tsv(["ACCESSION_NUMBER", "NONDERIV_TRANS_SK", "TRANS_CODE", "TRANS_SHARES", "TRANS_PRICEPERSHARE",
               "TRANS_ACQUIRED_DISP_CD"], [
        ["a1", "1", "P", "100", "70", "A"],
        ["a1", "2", "P", "50", "100", "A"],
        ["a2", "3", "P", "1000", "100", "A"],
        ["a3", "4", "P", "1000", "100", "A"],
        ["a4", "5", "S", "200", "80", "D"],
        ["a5", "6", "A", "500", "0", "A"],
        ["a6", "7", "P", "300", "", "A"],
        ["a7", "8", "P", "300", "10", "A"],
    ])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("SUBMISSION.tsv", sub)
        z.writestr("REPORTINGOWNER.tsv", own)
        z.writestr("NONDERIV_TRANS.tsv", tr)
    buf.seek(0)
    return zipfile.ZipFile(buf)


def test_rows():
    q = si.quarter_rows(synthetic_zip())
    assert sorted(q.accn.unique()) == ["a1", "a4"], q
    a1 = q[q.accn == "a1"]
    assert list(a1.owner) == ["0000000101"]                # the trust is not a director or officer
    assert a1.buy_value.iloc[0] == 100 * 70 + 50 * 100     # 12,000, both transactions once
    assert a1.avail.iloc[0] == T("2024-03-03")
    assert bool(q[q.accn == "a4"].sell.iloc[0]) and not bool(q[q.accn == "a4"].buy.iloc[0])


def test_b90_and_npr180():
    q = si.quarter_rows(synthetic_zip())
    lk = si.InsiderLookup(q, {"AAA": "0000000001", "BBB": "0000000002"})
    assert lk.b90(T("2024-03-02"), ["AAA"])["AAA"] == 0.0   # filed 03-02, usable 03-03
    assert lk.b90(T("2024-03-03"), ["AAA"])["AAA"] == 1.0
    assert lk.b90(T("2024-05-31"), ["AAA"])["AAA"] == 1.0   # 89 days after 03-03
    assert lk.b90(T("2024-06-01"), ["AAA"])["AAA"] == 0.0   # 90 days: outside (t-90d, t]
    assert lk.b90(T("2024-04-30"), ["BBB", "ZZZ"]).tolist() == [0.0, 0.0]
    n = lk.npr180(T("2024-03-31"), ["AAA", "BBB", "ZZZ"])
    assert n["AAA"] == 0.0                                  # one buyer, one seller
    assert np.isnan(n["BBB"]) and np.isnan(n["ZZZ"])
    assert lk.npr180(T("2024-03-10"), ["AAA"])["AAA"] == 1.0   # the sale is not usable yet


def test_arms():
    import run_insider as ri
    sc = pd.Series([0.90, 0.85, 0.81], index=["A", "B", "C"])
    b90 = pd.Series([0.0, 0.0, 1.0], index=["A", "B", "C"])
    n1 = ri.adjust("N1", sc, b90, pd.Series(dtype=float))
    assert list(n1.index) == ["C", "A", "B"] and abs(n1["C"] - 0.91) < 1e-12
    npr = pd.Series([np.nan, 1.0, -1.0], index=["A", "B", "C"])
    n2 = ri.adjust("N2", sc, b90, npr)
    assert abs(n2["A"] - (0.8 * 0.90 + 0.2 * 0.5)) < 1e-12      # missing NPR: percentile 0.5
    assert abs(n2["B"] - (0.8 * 0.85 + 0.2 * 1.0)) < 1e-12
    assert abs(n2["C"] - (0.8 * 0.81 + 0.2 * 0.5)) < 1e-12      # lowest of two values: 0.5
    assert list(n2.index) == ["B", "A", "C"]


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
