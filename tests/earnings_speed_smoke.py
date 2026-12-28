"""Offline checks of the earnings-speed test. Run: python tests/earnings_speed_smoke.py"""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "qqq_core"))
import earnings_speed as es  # noqa: E402
import earnings_speed_data as ed  # noqa: E402

DAYS = pd.bdate_range("2021-01-04", periods=260)


def levels(**names):
    return pd.DataFrame({"QQQ": 1.0, **names}, index=DAYS)


class Speed(unittest.TestCase):
    def test_growth_and_acceleration_of_a_quarter(self):
        ends = pd.to_datetime(["2019-12-31", "2020-03-31", "2020-06-30"])
        f = pd.DataFrame({"cik": "1", "end": ends, "rev": [400.0, 410.0, 430.5], "ni": [40.0, 40.0, 36.0], "op": np.nan})
        for k in ed.ITEMS:
            f["a_" + k] = ends
        o = ed.quarters(f)
        np.testing.assert_allclose(o.d_rev[1:], [0.1, 0.2])           # +10 on 100, then +20.5 on 102.5
        self.assertAlmostEqual(o.ac_rev[2], 0.1)
        self.assertAlmostEqual(o.d_ni[2], -16 / 410)
        self.assertTrue(np.isnan(o.ac_rev[1]))

    def test_a_release_after_the_close_counts_for_the_next_session(self):
        at = pd.Series(pd.to_datetime(["2021-01-05 08:00", "2021-01-05 16:01", "2021-01-09 10:00", None]))
        self.assertEqual(ed.reaction_day(at, DAYS).tolist(), [1, 2, 5, len(DAYS)])

    def test_place_ignores_later_releases(self):
        i, v = np.arange(200) // 4, np.random.default_rng(0).random(200)
        full, cut = es.place(v, i), es.place(v[:180], i[:180])
        np.testing.assert_array_equal(full[:180], cut)
        self.assertTrue(np.isnan(full[:140]).all())

    def test_orders_fill_two_closes_after_the_reaction_day_and_cost_four_times(self):
        a = np.r_[np.full(12, 1.0), np.full(248, 2.0)]                # doubles on session 12
        x = pd.DataFrame({"name": ["a", "a"], "i": [10, 100]})
        early = es.account(x.assign(i=[9, 100]), np.array([0.99, 0.1]), levels(a=a), "2021-01-04")[0]
        same = es.account(x, np.array([0.99, 0.1]), levels(a=a), "2021-01-04")[0]
        c = 1 - es.COST
        self.assertAlmostEqual(early.iloc[-1], c * (29 / 30 + 2 * c**4 / 30))
        self.assertAlmostEqual(same.iloc[-1], c * (29 / 30 + c**4 / 30))

    def test_a_strong_next_release_keeps_the_stock_and_silence_sells_it(self):
        x = pd.DataFrame({"name": ["a", "a"], "i": [10, 70]})
        nav, facts = es.account(x, np.array([0.99, 0.85]), levels(a=1.0), "2021-01-04")
        self.assertAlmostEqual(nav.iloc[172], es.account(x[:1], np.array([0.99]), levels(a=1.0), "2021-01-04")[0].iloc[50])
        self.assertLess(nav.iloc[173], nav.iloc[172])

    def test_verdict(self):
        good = {"cagr_pct": 18.0, "qqq_pct": 15.0, "halves_pct": [1.0, 5.0], "t": 2.1}
        late = {"cagr_pct": 16.0, "qqq_pct": 15.0}
        self.assertEqual(es.judge(good, late, 0.96), "pass")
        self.assertEqual(es.judge({**good, "t": 1.0}, late, 0.96), "watch")
        self.assertEqual(es.judge(good, {**late, "cagr_pct": 14.0}, 0.96), "fail")


if __name__ == "__main__":
    unittest.main()
