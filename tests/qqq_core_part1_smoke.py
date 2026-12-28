"""Offline checks of research/qqq_core/part1.py on made-up prices. Run: python tests/qqq_core_part1_smoke.py"""
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["R1000_PRIVATE_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "qqq_core"))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import part1 as p  # noqa: E402

RNG = np.random.default_rng(1)
N = 3200
IDX = pd.bdate_range("2000-01-03", periods=N)
VOL = np.exp(np.cumsum(RNG.normal(0, 0.05, N)) * 0.4)
RET = pd.Series(RNG.normal(0, 0.01, N) * np.clip(VOL, 0.4, 4), index=IDX)
PX = 100 * (1 + RET).cumprod()


def frame(r, a):
    return pd.DataFrame({"one": r, "two": 2 * r, "cash": 0.0}).iloc[a:]


class Part1(unittest.TestCase):
    def test_target_matches_plain_loops(self):
        t = p.target(PX)
        r2 = [math.log(PX.iloc[i] / PX.iloc[i - 1]) ** 2 for i in range(1, N)]
        for close in (1261, 2000, 2521, 3199):
            seen = r2[:close]
            vols = []
            for lam in (0.94, 0.97):
                v = sum(seen[:60]) / 60
                for x in seen[60:]:
                    v = lam * v + (1 - lam) * x
                vols.append(v)
            w = seen[-2520:] if close >= 2521 else seen
            want = min(1.5, math.sqrt(sum(w) / len(w) / max(vols)))
            self.assertAlmostEqual(t.iloc[close], want, places=10)
        self.assertTrue(t.iloc[:1261].isna().all())

    def test_no_look_ahead(self):
        t = p.target(PX)
        a, _, _ = p.simulate(frame(RET, 1300), t)
        px2 = PX.copy()
        px2.iloc[2500:] *= np.exp(np.cumsum(RNG.normal(0, 0.05, N - 2500)))
        r2 = px2.pct_change()
        r2.iloc[0] = RET.iloc[0]
        b, _, _ = p.simulate(frame(r2, 1300), p.target(px2))
        pd.testing.assert_series_equal(a.iloc[:1200], b.iloc[:1200])
        self.assertNotAlmostEqual(a.iloc[-1], b.iloc[-1])

    def test_trade_happens_at_next_close(self):
        t = pd.Series(1.0, index=IDX[:20])
        t.iloc[10:] = 0.5
        r = pd.Series(0.01, index=IDX[:20])
        for lag, first_smaller in ((1, 12), (2, 13)):
            nav, tr, ex = p.simulate(frame(r, 3), t, lag)
            g = nav.pct_change()
            self.assertAlmostEqual(g[IDX[first_smaller - 1]], 0.01)
            self.assertAlmostEqual(g[IDX[first_smaller]], 0.005)
            self.assertEqual(set(tr.date[1:]), {IDX[first_smaller - 1]})

    def test_small_difference_is_not_traded(self):
        t = pd.Series(1.0, index=IDX[:20])
        t.iloc[10:] = 0.81
        _, tr, _ = p.simulate(frame(pd.Series(0.0, index=IDX[:20]), 3), t)
        self.assertEqual(len(tr), 1)
        t.iloc[10:] = 0.80
        _, tr, _ = p.simulate(frame(pd.Series(0.0, index=IDX[:20]), 3), t)
        self.assertEqual(tr.date.nunique(), 2)

    def test_weights(self):
        for e in (0.0, 0.4, 1.0, 1.3, 1.5):
            w = p.split(e)
            self.assertAlmostEqual(w.sum(), 1.0)
            self.assertAlmostEqual(w[0] + 2 * w[1], e)
            self.assertGreaterEqual(w.min(), 0.0)
        self.assertAlmostEqual(p.split(1.5)[1], 0.5)

    def test_full_exposure_equals_buy_and_hold_with_first_cost(self):
        R = frame(RET, 1300)
        nav0, tr, _ = p.simulate(R, pd.Series(1.0, index=IDX))
        a, b = p.with_cost(nav0, tr, 0.0025), p.buy_hold(R["one"], 0.0025)
        np.testing.assert_allclose(a, b, rtol=1e-12)
        self.assertEqual(a.iloc[0], 1.0)
        self.assertAlmostEqual(a.iloc[-1] / nav0.iloc[-1], 0.9975)

    def test_skill_recovers_alpha(self):
        x = pd.Series(RNG.normal(0, 0.01, N), index=IDX)
        u, b = p.skill(0.8 * x + 0.0002, x)
        self.assertAlmostEqual(b, 0.8)
        self.assertAlmostEqual(u.mean(), 0.0002)
        v = pd.Series(np.tile([1.0, 2, 3, 4, 5, 2, 3, 4, 5, 6], 10))
        s = np.tile([15.0, 20.0], 10)
        self.assertAlmostEqual(p.t5(v)[0], s.mean() / (s.std(ddof=1) / 20 ** 0.5))

    def test_judge_edges(self):
        w = lambda c, m: {k: {"cagr": c, "mdd": m} for k in p.WINDOWS}
        self.assertEqual(p.judge(w(0.11, -0.3), w(0.10, -0.3), 0.10, 1.65)["verdict"], "PASS")
        self.assertFalse(p.judge(w(0.104, -0.3), w(0.10, -0.3), 0.10, 1.7)["gates"]["full_window"])
        self.assertFalse(p.judge(w(0.11, -0.31), w(0.10, -0.3), 0.10, 1.7)["gates"]["drawdown"])
        self.assertFalse(p.judge(w(0.11, -0.3), w(0.10, -0.3), 0.09, 1.7)["gates"]["delay"])
        self.assertFalse(p.judge(w(0.11, -0.3), w(0.10, -0.3), 0.10, 1.64)["gates"]["skill_t"])


if __name__ == "__main__":
    unittest.main()
