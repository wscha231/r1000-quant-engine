"""Offline checks of research/qqq_core/signals_long.py on made-up tables. Run: python tests/signals_long_smoke.py"""
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp())
os.environ["R1000_PRIVATE_DATA_DIR"] = str(TMP)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "qqq_core"))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import signals_long as s  # noqa: E402

MONTHS = pd.period_range("1963-07", "2026-10", freq="M")


def write(folder, hole=None):
    folder.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(3)
    for name, (f, good, bad) in s.SIGNALS.items():
        cols = ["SMALL x", "BIG a", "BIG b", bad, good]
        v = rng.normal(1, 4, (len(MONTHS), 5)).round(4)
        if hole == name:
            v[400, 4] = -99.99
        body = "\n".join(f"{m.strftime('%Y%m')}," + ",".join(map(str, r)) for m, r in zip(MONTHS, v))
        flat = "\n".join(f"{m.strftime('%Y%m')},1,2,3,4,5" for m in MONTHS)
        head = "," + ",".join(cols)
        text = ("made up\n  Average Value Weighted Returns -- Monthly\n" + head + "\n" + body
                + "\n\n  Average Equal Weighted Returns -- Monthly\n" + head + "\n" + flat
                + "\n\n  Number of Firms in Portfolios\n" + head + "\n" + flat
                + "\n\n  Average Market Cap\n" + head + "\n" + flat + "\n")
        with zipfile.ZipFile(folder / f"{f}.zip", "w") as z:
            z.writestr(f"{f}.csv", text)
    return v, cols


class SignalsLong(unittest.TestCase):
    def test_reads_the_monthly_value_weighted_table(self):
        v, cols = write(TMP / "ok")
        spread, good = s.load(TMP / "ok")
        self.assertEqual((len(spread), str(spread.index[0]), str(spread.index[-1])), (760, "1963-07", "2026-10"))
        np.testing.assert_allclose(spread["value"], (v[:, 4] - v[:, 3]) / 100)
        np.testing.assert_allclose(good["value"], v[:, 4] / 100)
        w = np.array([1, 4, 9, 16, 25])
        np.testing.assert_allclose(s.big_market(TMP / "ok"), v @ w / w.sum() / 100)

    def test_missing_month_blocks(self):
        write(TMP / "hole", hole="trend")
        with self.assertRaises(SystemExit):
            s.load(TMP / "hole")

    def test_choice_uses_early_months_only(self):
        i = pd.period_range("1990-01", "2006-12", freq="M")
        e = np.tile([0.03, -0.01], len(i) // 2)
        d = pd.DataFrame({"a": e, "b": -e, "c": np.tile([0.03, -0.0299], len(i) // 2)}, index=i)
        self.assertEqual(s.choose(d), ["a"])
        with self.assertRaises(ValueError):
            s.choose(d.set_axis(i + 1))

    def test_t_value(self):
        x = pd.Series([0.01, 0.03, -0.02, 0.04])
        self.assertAlmostEqual(s.stats(x)["t"], x.mean() / (x.std() / 2))

    def test_verdict_edges(self):
        for kept, t, want in ((["a"], 2.0, ("PASS", .4)), (["a"], 1.999, ("WEAK", .2)), (["a"], 1.0, ("WEAK", .2)),
                              (["a"], 0.99, ("FAIL", 0.)), ([], None, ("FAIL", 0.))):
            self.assertEqual(s.verdict(kept, t), want)

    def test_registered_values(self):
        self.assertEqual((s.CHOOSE, s.TEST, s.KEEP_T), (("1963-07", "2006-12"), ("2007-01", "2026-10"), 2.0))
        self.assertEqual(s.SIGNALS["low_issuance"][1:], ("BIG NegNI", "BIG HiNI"))
        self.assertEqual(s.SIGNALS["value"][1:], ("BIG HiBM", "BIG LoBM"))


if __name__ == "__main__":
    unittest.main()
