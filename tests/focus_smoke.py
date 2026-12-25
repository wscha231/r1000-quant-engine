"""Offline checks of the few-stocks-and-cash account. Run: python tests/focus_smoke.py"""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "qqq_core"))
import focus as f  # noqa: E402

M = [str(m) for m in pd.period_range("2010-01", "2010-08", freq="M")]
FREE = pd.Series(0.0, M)


def world(count=12):
    return {"months": M, "ids": np.arange(count), "R": np.zeros((len(M), count)), "hard": np.full((len(M), count), -0.1)}


def run(d, v, **k):
    return f.account(d, v, M[1], k.pop("spare", FREE), **k)


class Account(unittest.TestCase):
    def test_never_more_than_eight_and_an_empty_place_is_cash(self):
        d, v = world(), np.full((len(M), 12), 0.9)
        self.assertEqual((run(d, v)[1]["names"], run(d, v)[1]["most_names"]), (8.0, 8.0))
        v[:, 3:] = 0.79                                                          # three pass the hurdle
        r, facts = run(d, v, spare=pd.Series(0.08, M))
        self.assertEqual(facts["names"], 3.0)
        self.assertAlmostEqual(r.iloc[0], (1 - 3 / 8 * 1.0025) * 1.08 + 3 / 8 - 1)

    def test_entry_is_stricter_than_exit(self):
        d, v = world(), np.zeros((len(M), 12))
        v[0, 0], v[1:4, 0], v[4:, 0] = 0.8, 0.5, 0.49
        d["R"][:, 0] = 0.1
        r, facts = run(d, v)
        self.assertEqual((np.round(r, 3) > 0.01).tolist(), [True] * 4 + [False] * 3)
        v[0, 0] = 0.79
        self.assertEqual(run(d, v)[1]["names"], 0.0)

    def test_best_first_and_winners_are_left_alone(self):
        d, v = world(), np.tile(np.linspace(0.99, 0.81, 12), (len(M), 1))
        d["R"][1:, 0] = 1.0                                                      # the first stock doubles every month
        d["R"][1:, 11] = 5.0                                                     # the last one is never bought
        r, _ = run(d, v)
        self.assertAlmostEqual(r.iloc[0], 1 / 8, places=2)
        self.assertGreater(r.iloc[-1], 0.85)                                     # its share was never cut back

    def test_costs_and_a_month_of_delay(self):
        d, v = world(), np.full((len(M), 12), 0.9)
        r, facts = run(d, v)
        self.assertAlmostEqual(r.iloc[0], -1 + 1 / 1.0025)                        # one purchase, paid from the money itself, never on credit
        self.assertTrue((r.iloc[1:].abs() < 1e-12).all())
        w = np.full((len(M), 16), 0.9)
        w[3:, :8] = 0.0                                                          # all eight are replaced: a sale and a purchase
        self.assertAlmostEqual(run(world(16), w)[0].iloc[3], 0.9975 / 1.0025 - 1)
        self.assertEqual(run(d, v, late=1)[0].index[0], M[2])
        self.assertLess(run(d, v, returns="hard")[0].iloc[0], -0.09)

    def test_a_crisis_empties_the_account(self):
        d, v, ok = world(), np.full((len(M), 12), 0.9), np.ones(len(M), bool)
        d["R"][:] = -0.2
        ok[1:] = False
        r, _ = run(d, v, ok=ok)
        self.assertLess(r.iloc[0], -0.19)
        self.assertGreater(r.iloc[1], -0.01)
        self.assertTrue((r.iloc[2:] == 0).all())


class Signals(unittest.TestCase):
    def test_the_weakest_opinion_decides_and_only_among_allowed_stocks(self):
        d = {"months": M[:1], "ids": np.arange(3), "m": np.zeros(3, int), "p": np.arange(3)}
        P = np.array([[0.9, 0.8], [1.0, 0.1], [0.9, 0.9]])
        self.assertEqual(f.weakest(d, P, np.array([True, True, False])).tolist(), [[0.8, 0.1, 0.0]])

    def test_crisis_needs_a_deep_fall_and_a_broken_trend(self):
        r = pd.Series([0.01] * 14 + [-0.15, -0.1] + [0.12] * 6)
        self.assertEqual(np.flatnonzero(~f.calm(r)).tolist(), [15])
        cut = f.calm(r.iloc[:16])
        self.assertEqual(cut.tolist(), f.calm(r)[:16].tolist())


class Verdict(unittest.TestCase):
    def test_every_hurdle_is_needed(self):
        months = [str(m) for m in pd.period_range("1995-01", "2025-11", freq="M")]
        q, good = pd.Series(0.01, months), pd.Series(0.012, months)
        base = dict(main=good, late=good, harsh=good, random=np.full(100, 0.1), qqq=q)
        self.assertTrue(f.judge(**base)["passed"])
        half = good.where(good.index < "2010-07", 0.0099) + 0.001 * (good.index < "2010-07")
        for change in ({"late": q - 0.001}, {"harsh": q - 0.001}, {"random": np.full(100, 0.5)}, {"main": q + 0.0002}, {"main": half}):
            self.assertFalse(f.judge(**{**base, **change})["passed"], change.keys())


if __name__ == "__main__":
    unittest.main()
