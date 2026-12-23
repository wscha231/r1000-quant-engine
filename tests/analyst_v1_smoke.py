"""Offline checks of the analyst signal test on made-up data. Run: python tests/analyst_v1_smoke.py"""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "qqq_core"))
import analyst_v1 as a  # noqa: E402

DAYS = pd.bdate_range("2014-12-01", "2017-06-30")
NAMES = [f"S{i:03d}" for i in range(60)]


def row(t, *ev):
    keys = ("epochGradeDate", "firm", "action", "currentPriceTarget", "priorPriceTarget")
    return {"ticker": t, "data": {"events": [dict(zip(keys, (int(pd.Timestamp(e[0], tz="America/New_York").timestamp()), *e[1:])))
                                             for e in ev]}}


def market(seed, edge):
    """Prices and events: each quarter a random half of the names is upgraded, then drifts by `edge` a month."""
    g = np.random.default_rng(seed)
    r = pd.DataFrame(g.normal(0, 0.01, (len(DAYS), len(NAMES))), DAYS, NAMES)
    rows = {t: [("2015-12-01", f, "main", 0, 0) for f in "ABC"] for t in NAMES}
    for m in pd.date_range("2016-01-15", "2017-05-31", freq="MS"):
        up = set(g.choice(NAMES, 30, replace=False))
        for t in NAMES:
            rows[t] += [(m + pd.Timedelta(days=d), f, "up" if t in up else "down", 0, 0) for d, f in ((2, "A"), (3, "B"))]
            rows[t].append((m, "C", "main", 0, 0))
            hold = (DAYS > m + pd.offsets.MonthEnd(1)) & (DAYS <= m + pd.offsets.MonthEnd(2))
            r.loc[hold, t] += (edge if t in up else -edge) / 21
    return (1 + r).cumprod() * 100, a.events([row(t, *v) for t, v in rows.items()], {})


class Signal(unittest.TestCase):
    def setUp(self):
        self.last, a.LAST = a.LAST, "2017-04-30"

    def tearDown(self):
        a.LAST = self.last

    def scores(self, A, ev):
        return {t: a.signal(ev, A, NAMES, {}, t).assign(dollar=1.0) for t in a.month_ends(DAYS)}

    def test_finds_a_planted_edge_and_not_noise(self):
        t = []
        for edge in (0.03, 0.0):
            A, ev = market(1, edge)
            p = self.scores(A, ev)
            t.append(a.tstat(a.spread(p, a.holding_returns(A, list(p)))))
            if edge:
                r = a.reference(p, a.holding_returns(A, list(p)), *[a.spread(p, a.holding_returns(A, list(p)), k) for k in (None, 40)])
                self.assertGreater(r["rank_correlation_t"], 4)
                self.assertGreater(r["good_side_t"], 2)
        self.assertGreater(t[0], 4)
        self.assertLess(abs(t[1]), 2.24)

    def test_later_events_and_prices_change_nothing(self):
        A, ev = market(2, 0.0)
        t = a.month_ends(DAYS)[3]
        same_day = a.events([row(NAMES[0], (f"{t:%Y-%m-%d} 09:00", "Z", "up", 0, 0))], {})
        B = A.copy()
        B[B.index > t] *= 3
        x, y = a.signal(ev, A, NAMES, {}, t), a.signal(pd.concat([ev, same_day]), B, NAMES, {}, t)
        pd.testing.assert_frame_equal(x, y)

    def test_split_is_undone_only_for_a_target_set_before_it(self):
        s = {"X": pd.Series([2.0], [pd.Timestamp("2016-03-01")])}
        ev = a.events([row("X", ("2016-04-01", "new", "main", 60, 100), ("2016-03-10", "new", "main", 100, 95),    # newest first
                           ("2016-04-01", "old", "main", 60, 100), ("2016-01-05", "old", "main", 100, 90),
                           ("2016-04-01", "only", "main", 60, 100))], s)
        got = ev[ev["day"] == "2016-04-01"].set_index("firm")["target"]
        self.assertAlmostEqual(got["new"], np.log(0.6))      # both targets were set after the split: a real cut
        self.assertAlmostEqual(got["old"], np.log(1.2))      # 100 before the split is 50 after it
        self.assertAlmostEqual(got["only"], np.log(1.2))     # no earlier record: the size of the gap decides

    def test_needs_three_firms(self):
        A, ev = market(3, 0.0)
        ev = ev[~((ev["ticker"] == NAMES[0]) & (ev["firm"] != "A"))]
        self.assertNotIn(NAMES[0], a.signal(ev, A, NAMES, {}, a.month_ends(DAYS)[2]).index)

    def test_score_has_no_past_return_or_sector_left(self):
        A, ev = market(4, 0.0)
        sector = {t: "one" if i < 30 else "two" for i, t in enumerate(NAMES)}
        x = a.signal(ev, A, NAMES, sector, a.month_ends(DAYS)[5])
        for k in ("r1", "r3", "r12"):
            self.assertAlmostEqual(x["score"].corr(x[k].rank()), 0, places=8)
        self.assertAlmostEqual(x["score"][NAMES[:30]].mean(), 0, places=8)


class Events(unittest.TestCase):
    def test_target_change_ignores_splits_and_errors(self):
        split = {"X": pd.Series({pd.Timestamp("2016-06-01"): 4.0})}
        ev = a.events([row("X", ("2016-05-20", "A", "main", 110, 100), ("2016-06-10", "B", "main", 30, 100),
                           ("2016-06-11", "C", "main", 33, 30), ("2016-06-12", "D", "main", 900, 100),
                           ("2016-06-13", "E", "main", 50, 0))], split)
        self.assertTrue(np.allclose(np.exp(ev["target"]), [1.1, 1.2, 1.1, 1.0, 1.0]))

    def test_one_event_per_firm_and_day(self):
        ev = a.events([row("X", ("2016-05-20 08:00", "A", "down", 0, 0), ("2016-05-20 17:00", "A", "up", 0, 0),
                           ("2016-05-20 23:30", "B", "up", 0, 0))], {})
        self.assertEqual(list(zip(ev["firm"], ev["grade"], ev["day"].dt.day)), [("A", 1, 20), ("B", 1, 20)])


class Returns(unittest.TestCase):
    def test_trades_one_session_after_each_month_end(self):
        A = pd.DataFrame({"X": np.arange(len(DAYS), dtype=float) + 1}, DAYS)
        A.loc["2016-03-15":, "X"] = np.nan                    # quotes stop during the holding period
        r = a.holding_returns(A, [pd.Timestamp("2016-02-29")])[pd.Timestamp("2016-02-29")]["X"]
        self.assertAlmostEqual(r, A.at[pd.Timestamp("2016-03-14"), "X"] / A.at[pd.Timestamp("2016-03-01"), "X"] - 1)

    def test_verdict(self):
        good = pd.Series([0.01, 0.012, 0.009, 0.011] * 10)
        self.assertEqual(a.verdict(good, good)["verdict"], "PASS")
        self.assertEqual(a.verdict(good, -good)["verdict"], "WATCH")
        self.assertEqual(a.verdict(good - good.mean(), good)["verdict"], "FAIL")


if __name__ == "__main__":
    unittest.main()
