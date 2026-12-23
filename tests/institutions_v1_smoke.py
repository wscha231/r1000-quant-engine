"""Offline checks of the institutional-holdings signal on made-up filings. Run: python tests/institutions_v1_smoke.py"""
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "qqq_core"))
import institutions_v1 as f  # noqa: E402

Q3, Q4 = pd.Timestamp("2020-09-30"), pd.Timestamp("2020-12-31")


def filing(cik, period, filed, names):
    return [{"cik": cik, "period": period, "filed": pd.Timestamp(filed), "ticker": t, "rank": i + 1} for i, t in enumerate(names)]


class Signal(unittest.TestCase):
    def test_quarter_waits_for_the_deadline(self):
        for day, q in (("2021-01-29", Q3), ("2021-02-15", Q3), ("2021-02-16", Q4), ("2021-03-31", Q4), ("2021-04-30", Q4)):
            self.assertEqual(f.quarter_for(pd.Timestamp(day)), q, day)

    def test_flow_and_conviction(self):
        rows = []
        for i in range(6):                      # six managers hold X in both quarters; two sell Y, one buys Z
            old = ["X", "Y"] + [f"F{k}" for k in range(5)]
            new = ["F0", "F1", "F2", "F3", "F4", "X"] if i < 2 else ["X", "Y", "F0", "F1", "F2", "F3", "F4"]
            rows += filing(str(i), Q3, "2020-11-10", old) + filing(str(i), Q4, "2021-02-10", new + (["Z"] if i == 5 else []))
        rows += filing("late", Q3, "2020-11-10", ["X"]) + filing("late", Q4, "2021-03-20", ["Y"])      # filed too late
        rows += filing("new", Q4, "2021-02-01", ["X", "Y"])                                             # no earlier quarter
        x = f.parts(pd.DataFrame(rows), pd.Timestamp("2021-02-26"))
        self.assertAlmostEqual(x.at["X", "flow"], 0)
        self.assertAlmostEqual(x.at["X", "conviction"], 4 / 6)
        self.assertAlmostEqual(x.at["Y", "flow"], -2 / 5)
        self.assertNotIn("Z", x.index)           # one holder is too few


class Build(unittest.TestCase):
    def test_keeps_original_filings_of_concentrated_managers(self):
        d = Path(tempfile.mkdtemp())
        sub = ["ACCESSION_NUMBER\tFILING_DATE\tSUBMISSIONTYPE\tCIK\tPERIODOFREPORT"]
        info = ["ACCESSION_NUMBER\tINFOTABLE_SK\tNAMEOFISSUER\tTITLEOFCLASS\tCUSIP\tFIGI\tVALUE\tSSHPRNAMT\tSSHPRNAMTTYPE\tPUTCALL"]
        for acc, kind, n in (("a", "13F-HR", 12), ("b", "13F-HR/A", 12), ("c", "13F-HR", 9), ("d", "13F-HR", 101)):
            sub.append(f"{acc}\t10-FEB-2021\t{kind}\t{acc}\t31-DEC-2020")
            info += [f"{acc}\t{i}\tN\tCOM\t{i:09d}\t\t{100 + i}\t1\tSH\t" for i in range(n)]
        info += ["a\t99\tN\tCOM\t000000000\t\t50\t1\tSH\t", "a\t98\tN\tCOM\t000000001\t\t9999\t1\tSH\tPut",
                 "a\t97\tN\tNOTE\t000000002\t\t9999\t1\tPRN\t"]
        with zipfile.ZipFile(d / "q.zip", "w") as z:
            z.writestr("x/SUBMISSION.tsv", "\n".join(sub))
            z.writestr("x/INFOTABLE.tsv", "\n".join(info))
        self.assertEqual(f.reduce_zip(d / "q.zip", d), ("q.zip", 1, 12))
        out = pd.read_parquet(d / "q.parquet").set_index("cusip")
        total = sum(100 + i for i in range(12)) + 50
        self.assertAlmostEqual(out.at["000000000", "weight"], 150 / total)     # two lines of one stock are added
        self.assertEqual(out.at["000000000", "rank"], 1)
        self.assertEqual(out["period"].iloc[0], Q4)


if __name__ == "__main__":
    unittest.main()
