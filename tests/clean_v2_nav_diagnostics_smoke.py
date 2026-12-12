"""Negative controls for the paired private NAV diagnostic."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research import clean_v2_nav_diagnostics as audit


class DiagnosticTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = ("date,off_0_0,SPY\n2019-12-31,100000,100000\n"
                     "2020-01-02,99000,99000\n2020-01-03,99999,98000\n")

    def freeze(self, main, conc=None):
        manifest = {}
        for book, table in (("main", main), ("conc", conc or main)):
            name = book + "/nav.csv"
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(table.encode())
            manifest[name] = audit.sha(path.read_bytes())
        data = json.dumps(manifest).encode()
        (self.root / "manifest.json").write_bytes(data)
        return audit.sha(data)

    def test_hash(self):
        digest = self.freeze(self.data)
        self.assertEqual(len(audit.read_books(self.root, digest)["main"]), 3)
        with self.assertRaisesRegex(ValueError, "manifest"):
            audit.read_books(self.root, "wrong")
        (self.root / "main/nav.csv").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "unverified"):
            audit.read_books(self.root, digest)

    def test_bad_nav(self):
        for bad, message in [
            (self.data.replace("100000", "100001"), "initial"),
            (self.data.replace("01-03", "01-06"), "NYSE"),
            (self.data.replace("01-03", "01-02"), "dates"),
            (self.data.replace("99999", "NaN"), "invalid NAV"),
            (self.data.replace("SPY", "off_0_0"), "duplicate"),
            (self.data.replace("98000", "98001"), "benchmark"),
        ]:
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                audit.read_books(self.root, self.freeze(bad, self.data))

    def test_family_checks(self):
        rng = np.random.default_rng(287)
        frame = pd.DataFrame(rng.normal(size=(510, 6)), columns=list("abcdef"),
                             index=pd.date_range("2020-01-01", periods=510))
        diffs = frame.iloc[:, 1:].sub(frame.a, axis=0)
        for returns, differences, reason in [
            (frame.iloc[:503], diffs.iloc[:503], "short"),
            (frame, diffs.iloc[::-1], "misaligned"),
            (frame, diffs.iloc[:, :4], "too few"),
            (frame, diffs.assign(e=0), "constant"),
            (frame, diffs.assign(e=diffs.f), "duplicate"),
            (frame.assign(b=np.nan), diffs, "nonfinite"),
        ]:
            with self.subTest(reason), self.assertRaisesRegex(ValueError, reason):
                audit.evaluate_family(returns, differences)
        result = audit.evaluate_family(frame, diffs)
        self.assertEqual(len(result["pbo_excluded_dates"]), 6)
        self.assertEqual(result["comparisons"], 5)
        self.assertEqual([x["random_seed"] for x in result["white_rc"]["results"]],
                         [28720260732, 28720260748, 28720260790])


if __name__ == "__main__":
    unittest.main()
