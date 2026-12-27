"""Checks of research/qqq_core/combined.py on made-up numbers. Needs pandas; reads no private data."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "research" / "qqq_core"), str(ROOT / "research" / "clean_v2")]
import combined as c  # noqa: E402
import leaders_v1 as lead  # noqa: E402


def world(n: int = 400, k: int = 6):
    rng = np.random.default_rng(3)
    return 50 * np.exp(np.cumsum(rng.normal(0, 0.02, (n, k)), axis=0)), rng.uniform(1e5, 1e6, (n, k))


class Measures(unittest.TestCase):
    def test_prices_ignore_later_rows(self):
        L, V = world()
        a = c.prices(L, V, 5, 300, np.arange(5))
        L2, V2 = L.copy(), V.copy()
        L2[301:], V2[301:] = 1.0, 1.0
        pd.testing.assert_frame_equal(a, c.prices(L2, V2, 5, 300, np.arange(5)))

    def test_strength_is_against_qqq(self):
        L, V = world()
        L[:, 0] = L[:, 5]
        a = c.prices(L, V, 5, 300, np.arange(5))
        self.assertEqual(a.loc[0, ["x3", "x6", "x12", "beat"]].tolist(), [0, 0, 0, 0])
        self.assertAlmostEqual(a.x3[1], L[300, 1] / L[237, 1] - L[300, 5] / L[237, 5])

    def test_insiders_use_filed_trades_only(self):
        t = pd.Timestamp("2020-06-30")
        T = pd.DataFrame([("1", "2020-06-30", "a", "P", 3e4), ("1", "2020-07-01", "b", "P", 9e4), ("1", "2019-12-01", "c", "P", 9e4),
                          ("1", "2020-05-01", "d", "P", 1e4), ("2", "2020-05-01", "a", "S", 5e4)],
                         columns=["cik", "filed", "RPTOWNERCIK", "TRANS_CODE", "usd"]).assign(filed=lambda d: pd.to_datetime(d.filed))
        x = c.insiders(T, ["1", "2", "3"], np.array([1e4, 1e4, 1e4]), t)
        self.assertEqual(x.buyers.tolist(), [1, 0, 0])
        self.assertEqual(x.net.tolist(), [4, -5, 0])

    def test_figures_wait_until_they_are_public(self):
        """Released in session 50, filed on 20 February: at the end of January the quarter before still counts."""
        day = pd.to_datetime
        R = pd.DataFrame({"cik": ["1", "1"], "i": [5, 50], "known_rev": day(["2020-11-05", "2021-02-20"]), "known_ni": day(["2020-11-05", "2021-01-25"]),
                          "g_rev": [0.1, 0.9], "g_ni": [0.2, 0.8], "y_rev": 0.0, "y_ni": 0.0, "ac_rev": 0.0, "ac_ni": 0.0})
        jan, feb = (c.earnings(R, ["1", "2"], i, day(t)) for i, t in ((58, "2021-01-29"), (77, "2021-02-26")))
        self.assertEqual(jan.loc[0, ["i", "g_rev", "g_ni"]].tolist(), [50, 0.1, 0.8])
        self.assertEqual(feb.loc[0, ["i", "g_rev", "g_ni"]].tolist(), [50, 0.9, 0.8])
        self.assertTrue(jan.loc[1].isna().all())

    def test_net_income_waits_for_the_revenue_it_is_divided_by(self):
        """September's revenue came out on 20 February, after December's net income on 25 January."""
        import earnings_speed_data as es
        end = pd.to_datetime(["2019-12-31", "2020-03-31", "2020-06-30", "2020-09-30", "2020-12-31"])
        day = end + pd.Timedelta(days=25)
        f = pd.DataFrame({"cik": "1", "end": end, "rev": 100.0, "ni": np.arange(5.0), "op": 1.0, "a_ni": day, "a_op": day,
                          "a_rev": [*day[:3], pd.Timestamp("2021-02-20"), day[4]]})
        o = c.quarterly(es.quarters(f)).iloc[-1]
        self.assertEqual(o.d_ni, 0.04)
        self.assertEqual([str(o.known_ni.date()), str(o.known_rev.date())], ["2021-02-20", "2021-02-20"])


class Score(unittest.TestCase):
    def panel(self, n=20):
        cols = sum(c.GROUPS.values(), [])
        return pd.DataFrame(np.random.default_rng(0).normal(size=(n, len(cols))), columns=cols, index=[f"s{i:02d}" for i in range(n)])

    def test_every_group_counts_the_same(self):
        g = c.grades(self.panel())
        self.assertEqual(list(g), list(c.GROUPS))
        self.assertTrue(((g.mean() - g.mean().mean()).abs() < 1e-9).all())
        np.testing.assert_allclose(c.mean_score(g), g.sum(axis=1) / len(c.GROUPS))

    def test_missing_counts_as_middle(self):
        x = self.panel()
        x.loc["s00", c.GROUPS["earnings"]] = np.nan
        self.assertTrue(0.3 < c.grades(x).loc["s00", "earnings"] < 0.7)

    def test_equal_groups_get_equal_places(self):
        """Means of places that are equal on paper can differ in the last digit; the places must still be the same."""
        x = self.panel(700)
        g, r = c.grades(x), x.rank(pct=True)
        for k, m in c.GROUPS.items():
            whole = (r[m] * 700).round().sum(axis=1)                      # whole numbers: exact ties
            np.testing.assert_allclose(g[k], whole.rank(pct=True), atol=1e-9)

    def test_strong_counts_groups_first(self):
        g = pd.DataFrame({"a": [0.7, 0.99, 0.69], "b": [0.7, 0.1, 0.69], "c": [0.1, 0.99, 0.69]}, index=list("xyz"))
        self.assertEqual(lead.order(c.strong_score(g)), ["y", "x", "z"])

    def test_forward_starts_one_session_late(self):
        cal = pd.bdate_range("2020-01-01", periods=60)
        L = pd.DataFrame({"p": np.arange(1.0, 61), "q": 1.0}, index=cal)
        panel = {cal[i]: pd.DataFrame(index=["p", "q"]) for i in (10, 30)}
        r = c.forward(L, panel, 1)[cal[10]]
        self.assertAlmostEqual(r["p"] - r["q"], L.p.iloc[31] / L.p.iloc[11] - 1)


if __name__ == "__main__":
    unittest.main()
