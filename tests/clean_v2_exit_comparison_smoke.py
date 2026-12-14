import unittest
import pandas as pd
from research.clean_v2.exit_comparison import compare_exits


class ExitComparison(unittest.TestCase):
    def test_costs_and_incomplete_path(self):
        days = pd.bdate_range("2021-01-01", periods=22)
        d = days[0]
        e = pd.DataFrame([(d, "OUT", -1., .01, 0.), (d, "IN", .98, .01, 1.)],
                         columns=["date", "ticker", "move", "cost", "after"])
        x = pd.DataFrame([dict(exit_date=d, ticker="OUT", cause_class="STOP",
                               horizon_end=str(days[-1].date()), stock_total_return_21=0.)])
        prices = pd.DataFrame(100., index=days, columns=["OUT", "IN"])
        result, links = compare_exits(e, x, prices)
        self.assertAlmostEqual(result.difference.iloc[0], -.02)
        self.assertAlmostEqual(links.notional.sum(), .98)
        prices.iloc[4, 1] = float("nan")
        self.assertEqual(compare_exits(e, x, prices)[0].status.iloc[0], "MISSING_PATH")
        self.assertEqual(compare_exits(e, x, prices.iloc[:-1])[0].status.iloc[0], "IMMATURE")
        with self.assertRaises(ValueError):
            compare_exits(pd.concat([e, e]), x, prices)
