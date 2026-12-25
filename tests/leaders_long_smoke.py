"""Offline checks of the long leaders test. Run: python tests/leaders_long_smoke.py"""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "qqq_core"))
import leaders_long as ll  # noqa: E402

M = [str(m) for m in pd.period_range("2002-01", "2004-12", freq="M")]


def panel(best):
    """100 stocks a month; `best(month)` gives the score of each."""
    return pd.concat([pd.DataFrame({"month": m, "permno": range(100), "s": best(m)}) for m in M])


class Leaders(unittest.TestCase):
    def test_returns_are_rebuilt_from_both_signals(self):
        rng = np.random.default_rng(1)
        r = rng.normal(0.01, 0.05, (40, 3))
        season, five = np.full(r.shape, np.nan), np.full(r.shape, np.nan)
        season[11:] = r[:-11]
        for t in range(5, 40):
            five[t] = np.prod(1 + r[t - 5:t], axis=0) - 1
        got = ll.monthly_returns(season, five, np.ones(r.shape, bool))
        np.testing.assert_allclose(got[:39], r[:39])
        self.assertTrue(np.isnan(got[39]).all())

    def test_size_from_dollar_volume(self):
        got = ll.company_size(np.full((20, 1), 50.0), np.full((20, 1), 0.1))
        self.assertAlmostEqual(got[15, 0], 500.0)

    def test_a_vanished_stock_gets_one_last_month(self):
        r = pd.DataFrame({"calm": [0.0] * 8 + [np.nan] * 3, "crash": [0.0] * 2 + [-0.2] * 6 + [np.nan] * 3, "alive": [0.0] * 11}, index=range(11))
        got = ll.last_months(r)
        self.assertEqual((got.calm[8], got.crash[8]), (0.0, -0.5))
        self.assertTrue(got.loc[9:, ["calm", "crash"]].isna().all().all())

    def test_only_the_expensive_half_is_kept(self):
        x = pd.DataFrame({"month": "a", "permno": range(5), **{c: [1.0, 2, 3, 4, np.nan] for c in ll.VALUE}})
        self.assertEqual(ll.growth_half(x).permno.tolist(), [0, 1])

    def test_buying_once_costs_once_and_uses_the_next_month(self):
        r = pd.DataFrame(0.0, M, range(100))
        r.loc["2002-02"], r.loc["2002-01"] = 0.10, 9.0
        g = panel(lambda m: -np.arange(100.0))
        a, turn, n = ll.account(g, g.s, r, "2002-01")
        self.assertAlmostEqual(a["2002-02"], 1.1 * 0.9975 - 1)
        self.assertEqual((a.index[0], a["2002-03"], set(n)), ("2002-02", 0.0, {25}))

    def test_a_held_stock_is_sold_only_outside_the_best_75(self):
        g = panel(lambda m: -np.arange(100.0) if m < "2003-01" else -np.r_[np.arange(50.0, 60), 99, np.arange(0.0, 50), np.arange(60.0, 99)])
        r = pd.DataFrame(0.0, M, range(100))
        a, _, n = ll.account(g, g.s, r, "2002-01")
        self.assertAlmostEqual(a["2003-02"], -2 * 0.0025 / 25)       # one of 25 replaced: sold and bought
        self.assertEqual(set(n), {25})

    def test_a_late_order_uses_the_list_of_the_month_before(self):
        g = panel(lambda m: np.eye(100)[int(m[-2:]) - 1] * 5 - np.arange(100) / 1000)
        r = pd.DataFrame(0.0, M, range(100))
        self.assertEqual(ll.account(g, g.s, r, "2002-01", late=1)[0].index[0], "2002-03")

    def test_verdict_needs_every_gate(self):
        i = [str(m) for m in pd.period_range(ll.FIRST, ll.LAST, freq="M")]
        q = pd.Series(np.where(np.arange(len(i)) % 2, 0.02, -0.005), i)
        good = q + 0.002 + np.where(np.arange(len(i)) % 3, 0.0005, -0.001)
        self.assertTrue(ll.judge(good, good, good, q, q)["beats_qqq"])
        self.assertFalse(ll.judge(good, q - 0.001, good, q, q)["beats_qqq"])
        fades = good.where(good.index < ll.MIDDLE, q - 0.0001)
        v = ll.judge(fades, good, good, q, q)
        self.assertEqual((v["picks_better_growth_stocks"], v["gates"]["qqq"]["both_halves"]), (False, False))


if __name__ == "__main__":
    unittest.main()
