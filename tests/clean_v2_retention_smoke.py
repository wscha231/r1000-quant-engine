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

    def test_monthly_funds_and_no_reentry(self):
        w = pd.Series({"WIN": .09, "OUT": .07, "BIL": .84})
        post, ratio, moves, wait = bt.retain_monthly(w, {"WIN", "NEW"}, {"WIN", "OUT", "BIL", "NEW"}, .0025, .0003)
        self.assertEqual(wait, [])
        self.assertAlmostEqual(post["WIN"] * ratio, .09)
        self.assertNotIn("OUT", post)
        self.assertAlmostEqual(post["NEW"], .20)
        self.assertAlmostEqual(moves.sum(), ratio - 1)

    def test_joint_signal(self):
        from unittest.mock import patch
        days = pd.to_datetime(["2020-01-31", "2020-02-03", "2020-02-28", "2020-03-02"])
        a = pd.DataFrame(100., index=days, columns=["A", "B", "C", *bt.ETFS])
        a.loc[days[2]:, "A"] = 70.
        with patch.object(bt, "membership_at", return_value=([], None)), patch.object(
                bt, "stock_scores", return_value=pd.Series({"A": 3., "B": 2., "C": 1.})):
            for policy in ("RET_STOP", "RET_MONTHLY", "ACCOUNTED"):
                _, _, log, _ = bt.run(pd.DataFrame({"ticker": ["A", "B", "C"]}), a, a, a,
                                      None, n=2, stop=.2, research_policy=policy)
                self.assertEqual(log.iloc[-1].picks, "B,C")
                self.assertNotIn("A", log.attrs["final_w"])
                exit_row = next(e for e in log.attrs["events"] if e["action"] == "stop_exit")
                expected = ["MONTHLY", "STOP"]
                if policy == "RET_MONTHLY":
                    expected.insert(0, "CAP")
                self.assertEqual(exit_row["triggers"], expected)
