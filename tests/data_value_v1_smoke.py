"""Offline checks of the data-value test. Run: python tests/data_value_v1_smoke.py"""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "qqq_core"))
import data_value_v1 as dv  # noqa: E402

M = [str(m) for m in pd.period_range("2006-01", "2026-06", freq="M")]


def rows(name, ls, good, months=M):
    return pd.DataFrame([(name, p, m, v) for m in months for p, v in (("LS", ls(m)), ("05", good(m)))], columns=["signalname", "port", "month", "ret"])


class Value(unittest.TestCase):
    def test_months_with_one_signal_are_left_out(self):
        p = pd.DataFrame({"a": [1.0, 2.0], "b": [3.0, np.nan]})
        self.assertEqual(dv.family(p).to_dict(), {0: 2.0})

    def test_window_units_market_and_missing_names(self):
        wave = lambda m: 1.0 if int(m[-2:]) % 2 else 0.5  # noqa: E731
        d = pd.concat([rows("a", wave, lambda m: 2.0 + wave(m)), rows("b", wave, lambda m: 2.0 + wave(m))])
        zero = pd.Series(0.02, M)
        r = dv.study(d, ["a", "b", "c"], zero, zero * 2, pd.Series({"a": 2015, "b": 2015}))
        self.assertEqual((r["months"], r["not_in_file"]), (["2007-01", "2025-12"], ["c"]))
        self.assertAlmostEqual(r["spread"]["annual_pct"], 9.0)
        self.assertAlmostEqual(r["good_side_minus_market"]["annual_pct"], 9.0)
        self.assertAlmostEqual(r["good_side_minus_qqq"]["annual_pct"], -15.0)
        self.assertEqual(r["after_the_papers"]["months"], 120)
        self.assertTrue(r["worth_getting"])

    def test_a_family_with_one_signal_is_not_judged(self):
        one = pd.Series(0.0, M)
        r = dv.study(rows("a", lambda m: 1.0, lambda m: 1.0), ["a", "b"], one, one, pd.Series({"a": 2015}))
        self.assertEqual((r["worth_getting"], r["in_file"]), (None, ["a"]))

    def test_every_gate_can_fail(self):
        up, noise = pd.Series(np.tile([.03, -.01], 60)), pd.Series(np.tile([.03, -.0299], 60))
        self.assertTrue(dv.judge(up, up)["worth_getting"])
        self.assertFalse(dv.judge(noise, up)["gates"]["spread_t"])
        self.assertFalse(dv.judge(up, noise)["gates"]["good_side_t"])
        self.assertFalse(dv.judge(pd.concat([up * 9, -up]), up)["gates"]["both_halves"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
