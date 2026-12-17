import unittest
from research.clean_v2.cap_research import _allocate, compare_caps


class Projection(unittest.TestCase):
    def test_shared_issuer(self):
        for c in (.2, .4, .5):
            x = _allocate({"A": 9., "B": 1., "C": 1.},
                          [("issuer", {"A", "B"}, c), ("sector", {"A", "B"}, .3)], 1.)
            self.assertAlmostEqual(x["weights"]["A"] + x["weights"]["B"], min(c, .3))
            self.assertAlmostEqual(sum(x["weights"].values()), 1.)

    def test_cash_and_no_fallback(self):
        self.assertEqual(_allocate({"A": 0.}, [], 1.)["cash"], 1.)
        self.assertEqual(compare_caps(None, expected_sha256=None, cutoff=None)["status"], "BLOCKED_INPUT")
        self.assertEqual(_allocate({"A": 2.}, [("limit", {"A"}, .2)], 1.)["cash"], .8)

    def test_panel(self):
        from research.a2_research_intake_v1 import digest, canonical
        start, end = "2026-12-01T00:00:00+00:00", "2026-12-31T00:00:00+00:00"
        names = [f"US:S{i}" for i in range(20)]
        rows = []
        for i, t in enumerate(names):
            er = dict(asset_id=t, issuer_id=t, unit="RETURN_FRACTION",
                      validation_status="WALK_FORWARD_VALIDATED", benchmark_id="US:SPY",
                      net_of_costs=True, expected_drawdown=.1, downside_probability=.3)
            for h in ("1m", "3m", "6m", "12m"):
                er["expected_return_" + h] = .03
                er["benchmark_expected_return_" + h] = .01
            rows.append(dict(asset_id=t, issuer_id=t, sector="S", themes=["T"],
                             reviewed=True, liquidity_pass=True, net_er=er,
                             signal_confidence=1., thesis_confidence=1., upside_share=.6,
                             alpha_error=0., liquidity_capacity_nav=.6,
                             available_at=start, expires_at=end))
        packet = dict(rows=rows, selected=names, available_at=start, expires_at=end,
                      group_limits={"sector:S": 1., "theme:T": 1.}, issuer_limit=1.,
                      correlation=[[int(i == j) for j in range(20)] for i in range(20)],
                      max_security_weight=.5, max_gross=1.)
        def compute():
            return compare_caps(packet, expected_sha256=digest(canonical(packet)), cutoff=start)
        self.assertEqual(compute()["status"], "IDENTICAL_PORTFOLIOS")
        rows[0]["net_er"]["expected_return_1m"] = .99
        result = compute()
        for cap, arm in result["arms"].items():
            self.assertAlmostEqual(arm["weights"][names[0]], float(cap))
        rows[0]["available_at"] = end
        with self.assertRaises(ValueError):
            compute()
