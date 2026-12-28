"""Offline checks of the 153-signal test. Run: python tests/library_v1_smoke.py"""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "qqq_core"))
import library_v1 as lib  # noqa: E402

M = pd.period_range("1963-07", "2024-12", freq="M").astype(str)


class Library(unittest.TestCase):
    def test_choice_sees_only_the_early_period(self):
        r = np.random.default_rng(0)
        us = pd.DataFrame({"good": r.normal(.01, .03, len(M)), "late": np.where(M > "2006-12", .05, 0) + r.normal(0, .03, len(M)), "short": np.nan}, M)
        us.loc["1990-01":"2006-12", "short"] = .01 + r.normal(0, .001, 204)
        self.assertEqual(lib.choose(us), ["good"])

    def test_themes_count_once_however_many_signals_they_hold(self):
        p = pd.DataFrame({"a": [1.0], "b": [3.0], "c": [10.0]})
        self.assertEqual(lib.combine(p, ["a", "b", "c"], pd.Series({"a": "x", "b": "x", "c": "y"}))[0], 6.0)

    def test_countries_need_enough_stocks_and_a_signal_enough_countries(self):
        row = lambda c, n, v, s="s": {"location": c, "name": s, "n_stocks_min": n, "month": "2010-01", "ret": v}  # noqa: E731
        d = pd.DataFrame([row(c, 20, .01) for c in "abcde"] + [row("f", 9, 9.0), row("usa", 99, 9.0), row("poor", 99, 9.0)] + [row(c, 20, 1.0, "few") for c in "abcd"])
        got = lib.abroad(d, {*"abcdef", "usa"})
        self.assertAlmostEqual(got.loc["2010-01", "s"], .01)
        self.assertFalse("few" in got and got["few"].notna().any())

    def test_verdict(self):
        up, flat = pd.Series(np.tile([.03, -.01], 60)), pd.Series(np.tile([.03, -.0295], 60))
        self.assertEqual([lib.verdict(up, up), lib.verdict(up, flat), lib.verdict(pd.concat([up * 3, -up]), up)], ["PASS", "FAIL", "WEAK"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
