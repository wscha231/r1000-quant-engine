"""Offline checks of the learned stock picks. Run: python tests/elite_smoke.py"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "qqq_core"))
import elite as e  # noqa: E402

M = [str(m) for m in pd.period_range("2002-01", "2007-12", freq="M")]
N = 60


def world(seed=0, months=M):
    """60 companies, the smaller the number the larger; returns follow the market and, by number, the Nasdaq gap."""
    rng = np.random.default_rng(seed)
    T = len(months)
    nasdaq, market = rng.normal(0.01, 0.06, T), rng.normal(0.01, 0.04, T)
    slope = np.linspace(-1, 1, N)
    r = pd.DataFrame(market[:, None] + (nasdaq - market)[:, None] * slope + rng.normal(0, 0.01, (T, N)), months, range(N))
    x = pd.concat([pd.DataFrame({"month": m, "permno": range(N), "size": 1000.0 - 10 * np.arange(N), "place": np.arange(N) + 1}) for m in months], ignore_index=True)
    x = pd.concat([x, pd.DataFrame(rng.uniform(-1, 1, (len(x), 3)).astype("float32"), columns=e.SIGNALS[:3])], axis=1)
    return x, r, pd.Series(nasdaq, months), slope


def flat(months=M, count=100):
    """Zero returns, equal sizes: only the rules of the account show."""
    T = len(months)
    return {"months": list(months), "ids": np.arange(count), "m": np.repeat(np.arange(T), count), "p": np.tile(np.arange(count), T), "size": np.ones(T * count),
            "first": np.arange(T + 1) * count, "R": np.zeros((T, count)), "hard": np.zeros((T, count))}


class Table(unittest.TestCase):
    def test_signals_become_ranks_within_the_month(self):
        got = e.as_ranks(pd.DataFrame({"a": [1.0, 2, 3, np.nan, 5, 5]}), ["x", "x", "x", "x", "y", "y"]).a.tolist()
        np.testing.assert_allclose(got, [-2 / 3, 0, 2 / 3, 0, 0, 0], atol=1e-6)

    def test_likeness_finds_the_slope_and_ignores_the_future(self):
        x, r, q, slope = world()
        d = e.table(x, r, q)
        last = d["like"][d["m"] == len(M) - 1]
        self.assertGreater(np.corrcoef(last, slope)[0, 1], 0.99)
        self.assertTrue(np.isnan(d["like"][d["m"] == 22]).all())           # the first month has no market return: 24 known at month 24
        self.assertTrue(np.isfinite(d["like"][d["m"] == 24]).all())
        cut = 40
        short = e.table(x[x.month <= M[cut]], r.loc[:M[cut]], q.loc[:M[cut]])
        np.testing.assert_allclose(short["like"], d["like"][d["m"] <= cut])
        with mock.patch.object(e, "LIKE", 10):
            self.assertEqual(sorted(d["p"][e.near(d) & (d["m"] == 50)]), sorted(np.argsort(-d["like"][d["m"] == 50])[:10]))

    def test_a_missing_month_is_an_end_even_if_the_stock_comes_back(self):
        n = np.nan
        r = np.array([[0.0, 0.0, 0.0]] * 2 + [[0.0, -0.2, 0.0]] * 6 + [[n, n, n], [n, n, 0.3]])
        got = e.ends(r, 0.0, -0.5)
        self.assertEqual(got[8].tolist(), [0.0, -0.5, 0.0])
        self.assertTrue(np.isnan(got[9, :2]).all() and got[9, 2] == 0.3)
        np.testing.assert_array_equal(e.ends(r[:9], 0.0, -0.5), got[:9])                 # the same without the later month
        self.assertEqual(e.ends(r, -0.3, -1.0)[8].tolist(), [-0.3, -1.0, -0.3])

    def test_weights_of_the_group_return(self):
        d = flat(M[:3])
        d["size"], d["R"][1] = np.tile(np.r_[3.0, np.ones(99)], 3), np.r_[1.02, np.zeros(99)]
        self.assertAlmostEqual(e.by_size(d, np.ones(300, bool))[1], 0.03)
        self.assertAlmostEqual(e.by_size(d, np.ones(300, bool), 0.0)[1], 0.0102)


class Learning(unittest.TestCase):
    def test_outcome_is_the_gap_to_similar_stocks_and_waits_until_it_is_known(self):
        x, r, q, _ = world()
        d = e.table(x, r, q)
        y = e.target(d, 6)
        self.assertTrue(np.isnan(y[d["m"] > len(M) - 7]).all())
        self.assertTrue(np.isfinite(y[d["m"] == len(M) - 7]).all())
        self.assertLessEqual(np.nanmax(np.abs(y)), 3.0)
        self.assertAlmostEqual(float(np.nansum(y[d["m"] == 30])), 0.0, places=6)

    def test_a_stock_that_ends_earns_the_average_afterwards(self):
        d = flat(M[:4], 40)
        d.update(place=np.tile(np.arange(40) + 1, 4), like=np.full(160, np.nan))
        d["R"][1:] = 0.10
        d["R"][2:, 0] = np.nan                                                # ends after the first month
        d["R"][1, 1] = 0.50
        y = e.target(d, 3)[:40]
        self.assertAlmostEqual(y[0], y[2])
        self.assertGreater(y[1], 2.9)

    def test_only_finished_outcomes_teach(self):
        x, r, q, _ = world()
        d = e.table(x, r, q)
        seen = []

        def teach(Z, y):
            code = Z[:, 0].copy()
            seen.append(len(y))
            return lambda z: (z[:, 1], np.full(len(z), code.max()))

        d["Z"] = np.column_stack([d["m"], d["Z"][:, 1:]])                      # the first signal tells the month
        with mock.patch.object(e, "teach", teach):
            for h in e.HORIZONS:
                e.SHARED.clear()
                e.SHARED.update({h: e.target(d, h), "d": d})
                t = M.index("2005-12")
                self.assertEqual(e._year((t, h))[3].max(), t - h)
        self.assertTrue(all(seen))

    def test_scores_do_not_change_when_the_future_is_cut(self):
        x, r, q, _ = world()
        teach = lambda Z, y: (lambda z, w=np.linalg.lstsq(Z, y, rcond=None)[0]: (z @ w, z @ w[::-1]))  # noqa: E731
        with mock.patch.object(e, "teach", teach):
            a = e.scores(e.table(x, r, q), "2005-01")
            cut = x.month <= "2006-08"
            b = e.scores(e.table(x[cut], r.loc[:"2006-08"], q.loc[:"2006-08"]), "2005-01")
        np.testing.assert_allclose(a[cut.to_numpy()], b)
        self.assertTrue(np.isnan(a[x.month < "2004-12"]).all() and np.isfinite(a[x.month >= "2004-12"]).all())

    def test_line_learner_finds_the_useful_signal(self):
        rng = np.random.default_rng(3)
        Z = rng.uniform(-1, 1, (4000, 3))
        stub = mock.Mock()
        stub.train.return_value.predict = lambda z: z[:, 0]
        with mock.patch.dict(sys.modules, lightgbm=stub):
            score = e.teach(Z, Z[:, 0] + rng.normal(0, 1, 4000))
        line = score(Z)[0]
        self.assertGreater(np.corrcoef(line, Z[:, 0])[0, 1], 0.99)
        np.testing.assert_allclose(score(Z[:10])[0], line[:10])                # a score does not depend on the months scored with it
        self.assertEqual(stub.train.call_args.args[2], e.ROUNDS)


class Account(unittest.TestCase):
    def test_first_purchase_costs_once_and_earns_the_next_month(self):
        d = flat()
        d["R"][0], d["R"][1] = 9.0, 0.10
        a, turn = e.account(d, -d["p"].astype(float), np.ones(len(d["m"]), bool), "2002-02", (20, 40, 0.0, 0.075))
        self.assertAlmostEqual(a["2002-02"], 1.1 * 0.9975 - 1)
        self.assertEqual((a.index[0], a["2002-03"]), ("2002-02", 0.0))
        self.assertAlmostEqual(turn, 12 / len(a))

    def test_a_stock_leaves_only_below_the_line(self):
        d = flat()
        order = np.tile(np.r_[np.arange(100)], len(M)).astype(float)
        t = d["m"] >= M.index("2003-01")
        order[t & (d["p"] == 0)] = 38.5                                        # place 39 of the best 40: stays
        a, _ = e.account(d, -order, np.ones(len(d["m"]), bool), "2002-02", (20, 40, 0.0, 0.075))
        self.assertEqual(float(a.loc["2002-03":].abs().max()), 0.0)
        order[t & (d["p"] == 0)] = 60.5                                        # outside: one of 20 is sold and another bought
        a, _ = e.account(d, -order, np.ones(len(d["m"]), bool), "2002-02", (20, 40, 0.0, 0.075))
        self.assertAlmostEqual(a["2003-02"], -2 * 0.0025 / 20)

    def test_money_by_size_with_a_limit_and_winners_run(self):
        d = flat(M[:4])
        d["size"] = np.tile(np.r_[1000.0, 100.0, np.ones(98)], 4)
        s, every = -d["p"].astype(float), np.ones(len(d["m"]), bool)
        d["R"][1, 0] = 1.0
        a, _ = e.account(d, s, every, "2002-02", (60, 90, 1.0, 0.15))
        w = np.minimum(d["size"][:60] / d["size"][:60].sum(), 0.15)
        self.assertAlmostEqual(a["2002-02"], (1 + (w / w.sum())[0]) * 0.9975 - 1)
        self.assertEqual(a["2002-03"], 0.0)                                    # nothing is sold after the rise

    def test_one_month_late_uses_last_months_list(self):
        d = flat()
        s = -d["p"].astype(float)
        s[d["m"] == 5] = d["p"][d["m"] == 5]                                   # a new list at month 5
        d["R"][6, 99], d["R"][7, 99] = 0.0, 1.0
        now, late = (e.account(d, s, np.ones(len(d["m"]), bool), "2002-02", (20, 40, 0.0, 0.075), late=k)[0] for k in (0, 1))
        self.assertGreater(late[M[7]], 0.04)
        self.assertLess(now[M[7]], 0.01)


class Verdict(unittest.TestCase):
    def setUp(self):
        self.m = pd.Index([str(m) for m in pd.period_range(e.FIRST, e.LAST, freq="M")])
        self.noise = np.random.default_rng(0).normal(0, 0.02, len(self.m))

    def test_edge_needs_both_halves(self):
        base = pd.Series(0.01, self.m)
        good = base + self.noise - self.noise.mean() + 0.004
        self.assertEqual(e.edge(good, base), {"t": True, "both_halves": True})
        early = good - np.where(self.m >= e.MIDDLE, 0.01, -0.01)
        self.assertFalse(e.edge(early, base)["both_halves"])

    def test_every_qqq_gate_can_fail(self):
        q = pd.Series(0.01, self.m)
        r = q + 0.0015
        self.assertTrue(all(e.beats(r, r, r, q).values()))
        self.assertFalse(e.beats(q + 0.0005, r, r, q)["full"])
        self.assertFalse(e.beats(r, q - 0.001, r, q)["one_month_late"])
        self.assertFalse(e.beats(r, r, q - 0.001, q)["worse_endings"])
        self.assertFalse(e.beats(q + np.where(self.m < e.MIDDLE, 0.01, -0.001), r, r, q)["both_halves"])

    def test_the_test_runs_once(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(e, "RESULT", Path(t) / "x.json"):
            e.RESULT.write_text("{}")
            with self.assertRaises(SystemExit):
                e.run()

    def test_registered_numbers_are_in_the_rules(self):
        text = (ROOT / "research" / "qqq_core" / "prereg" / "ELITE_V1.md").read_text(encoding="utf-8")
        for word in ("500", "150", "상위 20종목", "40위", "상위 60종목", "90위", "15%", "2.5", "1.0%p", "1995-01", "2025-11", "2010-07", "63개", "1·3·6·12개월"):
            self.assertIn(word, text)
        self.assertEqual((e.SHAPE["elite"], e.SHAPE["wide"], e.SKILL_T, e.EXTRA, len(e.SIGNALS), e.HORIZONS), ((20, 40, 0.0, 0.075), (60, 90, 1.0, 0.15), 2.5, 0.01, 63, (1, 3, 6, 12)))


if __name__ == "__main__":
    unittest.main()
