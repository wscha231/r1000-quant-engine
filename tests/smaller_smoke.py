"""Offline checks of the learned picks among smaller companies. Run: python tests/smaller_smoke.py"""
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "qqq_core"))
import elite as e  # noqa: E402
import smaller as s  # noqa: E402

M = [str(m) for m in pd.period_range("2002-01", "2006-12", freq="M")]


def world(last=M[-1], count=80, seed=1):
    """The smaller the number the larger the company; the first signal is next month's return, seen a month early."""
    rng = np.random.default_rng(seed)
    r = pd.DataFrame(rng.normal(0.01, 0.05, (len(M), count)), M, range(count))
    x = pd.concat([pd.DataFrame({"month": m, "permno": range(count), "size": 1000.0 - np.arange(count), "place": np.arange(count) + 1}) for m in M], ignore_index=True)
    noise = np.random.default_rng(seed + 1).uniform(-1, 1, (len(M) * count, 3)).astype("float32")
    x = pd.concat([x, pd.DataFrame(noise, columns=e.SIGNALS[:3])], axis=1)
    known = r.shift(-1).rank(axis=1, pct=True).to_numpy().ravel()
    x[e.SIGNALS[0]] = np.nan_to_num(known * 2 - 1).astype("float32")
    return x[x.month <= last], r.loc[:last]


class Smaller(unittest.TestCase):
    def test_costs_are_higher_than_for_large_companies(self):
        self.assertEqual((s.fee("2001-03"), s.fee("2001-04")), (0.01, 0.003))
        for m in ("1995-01", "2020-01"):
            self.assertGreater(s.fee(m), e.cost(m))

    def test_the_target_compares_companies_of_one_size_group_and_waits_for_the_end(self):
        x, r = world()
        with mock.patch.object(s, "LARGE", 40):
            d = s.table(x, r)
            y = s.target(d, 3)
        at = d["m"] == 10
        for group in (d["place"] <= 40, d["place"] > 40):
            self.assertAlmostEqual(float(np.mean(y[at & group])), 0.0, places=1)
        grown = np.prod(1 + r.to_numpy()[11:14], axis=0) - 1
        self.assertGreater(np.corrcoef(y[at][:40], grown[:40])[0, 1], 0.98)
        self.assertTrue(np.isnan(y[d["m"] >= len(M) - 3]).all())

    def test_only_smaller_companies_get_a_score_and_later_data_changes_nothing(self):
        small_trees = dict(e.TREES, min_data_in_leaf=20)
        with mock.patch.object(s, "LARGE", 40), mock.patch.object(e, "TREES", small_trees):
            d = s.table(*world())
            a = s.scores(d, "2005-01")
            b = s.scores(s.table(*world("2005-12")), "2005-01")
        self.assertTrue(np.isnan(a[d["place"] <= 40]).all())
        now = (d["place"] > 40) & (d["m"] >= M.index("2004-12"))
        self.assertTrue(np.isfinite(a[now]).all())
        np.testing.assert_allclose(b, a[:len(b)])

    def test_a_real_signal_is_found(self):
        small_trees = dict(e.TREES, min_data_in_leaf=20)
        with mock.patch.object(s, "LARGE", 40), mock.patch.object(e, "TREES", small_trees):
            d = s.table(*world())
            v = s.scores(d, "2005-01")
        at = (d["m"] == M.index("2005-06")) & (d["place"] > 40)
        self.assertGreater(np.corrcoef(v[at], d["Z"][at, 0])[0, 1], 0.5)

    def test_the_skill_gate_needs_every_part(self):
        m = [str(k) for k in pd.period_range("1995-01", "2025-11", freq="M")]
        base = pd.Series(np.random.default_rng(0).normal(0.01, 0.05, len(m)), m)
        edge = pd.Series(np.random.default_rng(1).normal(0.006, 0.02, len(m)), m)
        good = base + edge
        self.assertEqual(s.skill(good, good, good, base), {"t": True, "both_halves": True, "one_month_late": True, "worse_endings": True})
        faded = good.where(good.index < s.MIDDLE, base - 0.001)
        self.assertFalse(s.skill(faded, good, good, base)["both_halves"])
        self.assertFalse(s.skill(good, base - 0.001, good, base)["one_month_late"])
        self.assertFalse(s.skill(good, good, base - 0.001, base)["worse_endings"])

    def test_the_fade_measures_each_month_after_the_signal(self):
        T, n = 30, 50
        r = np.zeros((T, n))
        r[2:, :5] = 0.02                # the five best earn 2% every month
        d = {"months": M[:T], "p": np.tile(np.arange(n), T), "m": np.repeat(np.arange(T), n), "first": np.arange(T + 1) * n, "R": r}
        got = s.fade(d, np.tile(-np.arange(n, dtype=float), T), M[2], M[T - 1], names=5)
        self.assertEqual(got, {k: 1.8 for k in ("1", "2", "3", "6", "12")})

    def test_the_account_charges_the_given_cost(self):
        T, n = 6, 30
        d = {"months": M[:T], "ids": np.arange(n), "m": np.repeat(np.arange(T), n), "p": np.tile(np.arange(n), T), "size": np.ones(T * n),
             "first": np.arange(T + 1) * n, "R": np.zeros((T, n))}
        v = np.tile(-np.arange(n, dtype=float), T)
        got, _ = e.account(d, v, np.ones(T * n, bool), M[1], (20, 40, 0.0, 0.075), fee=lambda m: 0.02)
        self.assertAlmostEqual(got.iloc[0], -0.02)
        self.assertAlmostEqual(got.iloc[1:].abs().sum(), 0.0)


if __name__ == "__main__":
    unittest.main()
