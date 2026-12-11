"""Offline regression cases for the opt-in clean_v2 comparison."""
import unittest

import pandas as pd

from research.clean_v2 import bt


class Settlement(unittest.TestCase):
    def test_first_buy(self):
        args = (pd.Series(dtype=float), pd.Series({"A": 1.0}), {"A"}, .0025, .0003)
        _, legacy, _ = bt.settle_rebalance(*args)
        _, exact, moves = bt.settle_rebalance(*args, exact=True)
        self.assertEqual(legacy, .9975)
        self.assertAlmostEqual(exact, 1 / 1.0025)
        self.assertAlmostEqual(moves["A"] * 1.0025, 1.)

    def test_unquoted(self):
        w = pd.Series({"A": .7, "B": .3})
        t = pd.Series({"A": .7, "BIL": .3})
        post, ratio, moves = bt.settle_rebalance(w, t, {"B", "BIL"}, .0025, .0003, exact=True)
        self.assertAlmostEqual(post["A"] * ratio, .7)
        self.assertNotIn("A", moves)
        self.assertAlmostEqual(moves["BIL"] * 1.0003, .3 * .9975)

    def test_stop(self):
        w = pd.Series({"WIN": .8, "OUT": .15, "BIL": .05})
        post, ratio, moves, wait = bt.stop_only(w, {"OUT"}, set(w.index), .0025, .0003)
        self.assertEqual(wait, [])
        self.assertNotIn("WIN", moves)
        self.assertAlmostEqual(post["WIN"] * ratio, .8)
        self.assertAlmostEqual(moves["BIL"] * 1.0003, .15 * .9975)

    def test_no_quote_and_retry(self):
        w = pd.Series({"A": .7, "B": .3})
        post, ratio, moves, wait = bt.stop_only(w, {"B"}, {"A"}, .0025, .0003)
        self.assertEqual(wait, ["B"])
        self.assertTrue(moves.empty)
        post, ratio, moves, wait = bt.stop_only(post, {"B"}, {"B"}, .0025, .0003)
        self.assertEqual(wait, ["BIL"])
        self.assertNotIn("BIL", moves)
        end, r, moves, wait = bt.stop_only(post, {"B"}, {"BIL"}, .0025, .0003)
        self.assertEqual(wait, [])
        self.assertAlmostEqual(end["A"] * ratio * r, .7)
        self.assertAlmostEqual(end.sum(), 1.)
