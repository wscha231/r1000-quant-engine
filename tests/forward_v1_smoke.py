"""Offline checks of the forward estimate-revision score. Run: python tests/forward_v1_smoke.py"""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "qqq_core"))
import forward_v1 as f  # noqa: E402


def row(t, now, old, up, down, n, nested=True):
    w = (lambda v: {"raw": v, "fmt": str(v)}) if nested else (lambda v: v)
    q = {"epsTrend": {"current": w(now), "90daysAgo": w(old)}, "epsRevisions": {"upLast30days": w(up), "downLast30days": w(down)},
         "earningsEstimate": {"numberOfAnalysts": w(n)}}
    return {"ticker": t, "status": "ok", "data": {"earningsTrend": {"trend": [{"period": p, **q} for p in f.YEARS]}}}


class Forward(unittest.TestCase):
    def test_parts(self):
        x = f.revisions([row("UP", 3, 1, 4, 1, 10), row("PLAIN", 3, 1, 4, 1, 10, False), row("LOSS", -1, -3, 0, 12, 10),
                         row("SAME", 2, 2, 0, 0, 5), row("FEW", 3, 1, 1, 0, 2), row("GAP", 3, None, 1, 0, 9),
                         {"ticker": "NONE", "status": "empty", "data": None}, {**row("OTHER", 3, 1, 4, 1, 10), "status": "name_mismatch"}])
        self.assertEqual(sorted(x.index), ["LOSS", "PLAIN", "SAME", "UP"])
        self.assertTrue(np.allclose(x.loc["UP"], [1.0, 0.3]) and np.allclose(x.loc["PLAIN"], x.loc["UP"]))
        self.assertTrue(np.allclose(x.loc["LOSS"], [1.0, -1.0]))       # a smaller loss is an increase; share is capped
        self.assertTrue(np.allclose(x.loc["SAME"], [0.0, 0.0]))

    def test_zero_90_days_ago_is_missing(self):
        # Yahoo sends 0 when it has no estimate for that day. Read as a number it is the largest possible increase, 2.0.
        half = row("HALF", 0.9, 1.1, 1, 4, 12)
        half["data"]["earningsTrend"]["trend"][1]["epsTrend"]["90daysAgo"] = {"raw": 0.0, "fmt": "0"}
        for rows in ([row("NEW", 0.9, 0, 1, 4, 12)], [row("PLAIN", 0.9, 0.0, 1, 4, 12, False)], [row("BOTH", 0, 0, 0, 0, 5)], [half]):
            x = f.revisions(rows + [row("UP", 3, 1, 4, 1, 10)])
            self.assertEqual(list(x.index), ["UP"])
        x = f.revisions([row("NOW", 0, 1, 0, 3, 10), row("TURN", 1, -1, 3, 0, 10)])      # 0 today and a real move from loss to profit stay
        self.assertTrue(np.allclose(x["change"], [-2.0, 2.0]))

    def test_snapshot_must_be_seen_before_the_close(self):
        s = {k: pd.Timestamp(v, tz="UTC") for k, v in
             {"old": "2026-12-20 03:00", "good": "2026-12-27 03:00", "after": "2026-12-31 21:00"}.items()}
        self.assertEqual(f.newest(s, pd.Timestamp("2026-12-31")), "good")      # the close is 21:00 UTC
        self.assertIsNone(f.newest({"old": s["old"]}, pd.Timestamp("2026-12-31")))

    def test_score_ignores_later_prices_and_past_returns(self):
        g, days, names = np.random.default_rng(0), pd.bdate_range("2025-01-01", periods=400), [f"S{i}" for i in range(50)]
        A = pd.DataFrame(np.exp(g.normal(0, 0.02, (400, 50)).cumsum(0)), days, names)
        x = pd.DataFrame(g.normal(size=(50, 2)), names, ["change", "breadth"])
        B = A.copy()
        B.iloc[301:] *= 5
        s = f.score(x, A, names, {n: str(i % 3) for i, n in enumerate(names)}, days[300])
        pd.testing.assert_frame_equal(s, f.score(x, B, names, {n: str(i % 3) for i, n in enumerate(names)}, days[300]))
        self.assertAlmostEqual(s["score"].corr(s["r12"].rank()), 0, places=8)


if __name__ == "__main__":
    unittest.main()
