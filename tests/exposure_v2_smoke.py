"""Offline checks of research/qqq_core/exposure_v2.py on made-up data. Run: python tests/exposure_v2_smoke.py"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["R1000_PRIVATE_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "qqq_core"))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import exposure_v2 as x  # noqa: E402

M = pd.period_range("2000-01", periods=60, freq="M")
RNG = np.random.default_rng(5)


def daily(n=500):
    i = pd.bdate_range("2001-01-02", periods=n)
    one = pd.Series(RNG.normal(0.0005, 0.01, n), index=i)
    return pd.DataFrame({"one": one, "two": 2 * one - 0.0001, "cash": 0.0001})


class ExposureV2(unittest.TestCase):
    def test_ladder_matches_plain_loops(self):
        px = pd.Series(100 * np.exp(np.cumsum(RNG.normal(0, 0.06, 60))), index=M)
        u = pd.Series(RNG.normal(5, 1, 60), index=M)
        for lag in (1, 2):
            got = x.ladder(px, u, lag)
            seen = set()
            for i in range(60):
                if i < 12 + lag:
                    self.assertTrue(np.isnan(got.iloc[i]))
                    continue
                low = px.iloc[i] < px.iloc[i - 9:i + 1].mean()
                bad = u.iloc[i - lag] > u.iloc[i - lag - 12]
                near = px.iloc[i] > px.iloc[i - 2:i + 1].mean()
                want = 1.25 if not low else 1.0 if not bad else 0.75 if near else 0.5
                self.assertEqual(got.iloc[i], want)
                seen.add(want)
            self.assertEqual(seen, {1.25, 1.0, 0.75, 0.5})

    def test_missing_jobless_month_keeps_last_view(self):
        px = pd.Series(np.linspace(200, 100, 60), index=M)
        u = pd.Series(np.linspace(3, 9, 60), index=M)
        gap = u.copy()
        gap.iloc[40] = np.nan
        pd.testing.assert_series_equal(x.ladder(px, u, 1).iloc[:52], x.ladder(px, gap, 1).iloc[:52])

    def test_ladder_does_not_look_ahead(self):
        px = pd.Series(100 * np.exp(np.cumsum(RNG.normal(0, 0.06, 60))), index=M)
        u = pd.Series(RNG.normal(5, 1, 60), index=M)
        p2, u2 = px.copy(), u.copy()
        p2.iloc[41:] *= 3
        u2.iloc[40:] += 9
        pd.testing.assert_series_equal(x.ladder(px, u, 1).iloc[:41], x.ladder(p2, u2, 1).iloc[:41])

    def test_foreign_position_starts_two_months_later(self):
        over = pd.Series(RNG.normal(0, 0.04, 60), index=M)
        e = pd.Series(1.0, index=M)
        e.iloc[30] = 0.5
        pos = pd.Series(1.0, index=M[2:])
        pos.iloc[30] = 0.5
        s, o = pos * over.iloc[2:], over.iloc[2:]
        want = s - np.polyfit(o, s, 1)[0] * o
        pd.testing.assert_series_equal(x.market_skill(e, over), want, check_names=False)

    def test_account_matches_plain_loops(self):
        R = daily()
        months = pd.period_range("2000-12", "2002-12", freq="M")
        e = pd.Series([1.25, 0.5, 1.0, 0.75, 1.25] * 5, index=months)
        for late in (0, 1):
            hold, cash_nav, prev = {"one": 1.0, "two": 0.0, "cash": 0.0}, [1.0], R.index[0]
            hold = {k: v * (1 - 0.0025) for k, v in hold.items()}
            for d in R.index[1:]:
                hold = {k: v * (1 + R.loc[d, k]) for k, v in hold.items()}
                if d.month != prev.month:
                    t = e.get(d.to_period("M") - 1 - late, 1.0)
                    want = {"one": 2 - t, "two": t - 1, "cash": 0} if t > 1 else {"one": t, "two": 0, "cash": 1 - t}
                    v = sum(hold.values())
                    paid = 0.0025 * sum(abs(want[k] * v - hold[k]) for k in ("one", "two"))
                    hold = {k: want[k] * (v - paid) for k in hold}
                cash_nav.append(sum(hold.values()))
                prev = d
            np.testing.assert_allclose(x.account(R, e, 0.0025, late), cash_nav, rtol=1e-12)

    def test_judge(self):
        q = {k: {"cagr": 0.10, "mdd": -0.5} for k in x.WINDOWS}
        good = {k: {"cagr": 0.106, "mdd": -0.5} for k in x.WINDOWS}
        self.assertEqual(x.judge(2.0, good, q, q)["verdict"], "PASS")
        self.assertEqual(x.judge(1.99, good, q, q)["verdict"], "FAIL")
        self.assertFalse(x.judge(3, {**good, "recent": {"cagr": 0.104, "mdd": 0}}, q, q)["gates"]["both_windows"])
        self.assertFalse(x.judge(3, {**good, "full": {"cagr": 0.2, "mdd": -0.51}}, q, q)["gates"]["drawdown"])
        self.assertFalse(x.judge(3, good, q, {"full": {"cagr": 0.09}})["gates"]["one_month_late"])

    def test_registered_values(self):
        self.assertEqual((x.UP, x.NORMAL, x.WARNING, x.EARLY, x.LONG, x.SHORT), (1.25, 1.0, 0.5, 0.75, 10, 3))
        self.assertEqual((x.COST, x.PASS_T, x.EDGE, len(x.MARKETS)), (0.0025, 2.0, 0.005, 17))


if __name__ == "__main__":
    unittest.main()
