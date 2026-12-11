"""Regression tests for the untrained, diagnostic-only issuer comparison."""
import unittest

import pandas as pd

from research.clean_v2.annual_cash_review import AnnualCashReview, realized_switch_edge


class AnnualReviewTests(unittest.TestCase):
    def setUp(self):
        self.profiles = pd.DataFrame({"ticker": ["A", "B", "C"], "cik": [1, 2, 3]})
        self.d = pd.Timestamp("2023-03-31")
        self.f = pd.DataFrame({
            "cik": [1, 2, 3, 1],
            "period": pd.to_datetime(["2022-12-31"] * 4),
            "accepted": pd.to_datetime(["2023-03-01"] * 3 + ["2023-03-30"]),
            "filed": pd.to_datetime(["2023-03-01"] * 3 + ["2023-03-31"]),
            "ocf": [1., -1., 3., -99.], "assets": [10.] * 4,
        })

    def picks(self, review, stopped=(), eligible=("A",), positions=None):
        return review.select(self.d, ["C", "B"], eligible, {"C": 0, "B": 1, "A": 2},
                             {"A": .5} if positions is None else positions, stopped)

    def test_future_mutation_and_same_day_are_invisible(self):
        r = AnnualCashReview(self.profiles, self.f)
        self.assertEqual(self.picks(r), ["C", "A"])
        self.assertEqual(self.picks(AnnualCashReview(self.profiles, self.f.iloc[:-1])), ["C", "A"])
        self.assertEqual(r.quality("A", self.d + pd.Timedelta(days=1)), -9.9)
        self.assertIsNone(r.quality("B", pd.Timestamp("2024-07-01")))

    def test_same_day_filing_excluded_even_at_close_or_next_utc_day(self):
        self.f.loc[0, "accepted"] = self.d + pd.Timedelta(hours=9)
        self.f.loc[0, "filed"] = self.d
        r = AnnualCashReview(self.profiles, self.f.iloc[:3])
        for stamp in ("2023-03-31 16:00", "2023-03-31 20:00Z", "2023-04-01 03:59Z"):
            self.d = pd.Timestamp(stamp)
            self.assertEqual(self.picks(r), ["C", "B"])
            self.assertIsNone(r.quality("A", self.d))
            self.assertEqual(r.events[-1]["decision"], pd.Timestamp("2023-03-31"))
        self.d = pd.Timestamp("2023-04-01 04:00Z")
        self.assertEqual(self.picks(r), ["C", "A"])

    def test_filing_day_uses_ny_and_missing_clock_fails_closed(self):
        self.f["accepted"] = self.f.accepted.dt.tz_localize("America/New_York").dt.tz_convert("UTC")
        self.f.loc[0, "accepted"] = pd.Timestamp("2023-03-31 02:00Z")
        self.assertEqual(self.picks(AnnualCashReview(self.profiles, self.f)), ["C", "A"])
        self.f.loc[0, "filed"] = pd.NaT
        with self.assertRaises(ValueError):
            AnnualCashReview(self.profiles, self.f)

    def test_stops_mandatory_exits_and_unfilled_targets_cannot_be_vetoed(self):
        r = AnnualCashReview(self.profiles, self.f)
        self.assertEqual(self.picks(r, stopped=["A"]), ["C", "B"])
        self.assertEqual(self.picks(r, eligible=()), ["C", "B"])
        self.assertEqual(self.picks(r, positions={}), ["C", "B"])
        with self.assertRaises(ValueError):
            self.picks(r, stopped=["B"])

    def test_no_inference_from_ambiguous_or_incomplete_values(self):
        links = pd.concat([self.profiles, pd.DataFrame({"ticker": ["D"], "cik": [1]})])
        self.assertEqual(self.picks(AnnualCashReview(links, self.f)), ["C", "B"])
        self.f.loc[1, "assets"] = 0
        self.assertEqual(self.picks(AnnualCashReview(self.profiles, self.f)), ["C", "B"])

    def test_outcome_is_separate_and_fees_are_applied_once(self):
        index = pd.bdate_range(self.d, periods=65)
        px = pd.DataFrame({"A": 10., "B": 20.}, index=index)
        px.iloc[0, 1] = 4
        x = realized_switch_edge(px, self.d, "A", "B", 63)
        self.assertEqual(x["execution"], index[1])
        self.assertAlmostEqual(x["edge"], .9975 / 1.0025 - 1)
        self.assertEqual(realized_switch_edge(px, self.d, "A", "B", 126)["status"], "UNMATURED")
        px.iloc[-1, 0] = float("nan")
        self.assertEqual(realized_switch_edge(px, self.d, "A", "B", 63)["status"], "MISSING_QUOTE")


if __name__ == "__main__":
    unittest.main()
