"""Offline checks of the Nasdaq-100 tilt test. Run: python tests/library_stocks_smoke.py"""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "qqq_core"))
import library_stocks as ls  # noqa: E402
import library_v1 as lib  # noqa: E402

DAY = pd.Timestamp


def accounts(n=20, **k):
    end = pd.date_range("2010-03-31", periods=n, freq="QE")
    d = pd.DataFrame({"end": end, "name": "a", "avail": end + pd.Timedelta(days=40)})
    for c in list(ls.FLOW) + list(ls.STOCK):
        d[c] = np.nan
    d["at"], d["equity"], d["ca"], d["cl"], d["cash"] = 100.0, 50.0, 40.0, 20.0, 10.0
    for c, v in k.items():
        d[c] = v
    return d


class Stocks(unittest.TestCase):
    def test_every_chosen_signal_is_used_or_named_as_left_out(self):
        import json
        chosen = set(json.loads(lib.RESULT.read_text())["chosen"])
        self.assertEqual(chosen, set(ls.SIGN) | ls.LEFT_OUT)
        self.assertFalse(set(ls.SIGN) & ls.LEFT_OUT)

    def test_accounting_values(self):
        n = 20
        x = ls.signals(accounts(n, cfo=12.0, ni=10.0, op=15.0, da=5.0, rd=2.0, rev=np.arange(100.0, 100 + n), dl=np.arange(n) * 1.0, inv=np.arange(n) + 1.0)).iloc[-1]
        self.assertAlmostEqual(x.ocf_at, .12)
        self.assertAlmostEqual(x.oaccruals_at, -.02)
        self.assertAlmostEqual(x.cop_at, (20 + 2 + 2) / 100)
        self.assertAlmostEqual(x.dbnetis_at, .04)                    # four more of debt in a year
        self.assertAlmostEqual(x.noa_at, (50 + 19 - 10) / 100)
        self.assertAlmostEqual(x.inv_gr1, 20 / 16 - 1)
        self.assertAlmostEqual(x.dsale_dinv, 119 / 115 - 20 / 16)
        self.assertAlmostEqual(x.debt_gr3, 19 / 7 - 1)

    def test_profit_surprise_uses_the_quarters_before_it(self):
        ni = np.cumsum([0.0] + [1.0, -1.0] * 8 + [1.0, -1.0, 9.0])    # changes of the yearly sum
        x = ls.signals(accounts(20, ni=ni))
        self.assertAlmostEqual(x.niq_su.iloc[-1], 9.0 / np.std([1, -1] * 4, ddof=1))

    def test_a_filing_counts_only_from_the_day_after_it(self):
        x = ls.signals(accounts(20, cfo=np.arange(20.0)))
        t = x.avail.iloc[-1]
        self.assertAlmostEqual(ls.asof(x, ["a"], t).ocf_at.iloc[0], .19)
        self.assertAlmostEqual(ls.asof(x, ["a"], t - pd.Timedelta(days=1)).ocf_at.iloc[0], .18)
        self.assertTrue(np.isnan(ls.asof(x, ["a"], t + pd.Timedelta(days=300)).ocf_at.iloc[0]))

    def test_a_correction_never_replaces_the_first_filing(self):
        row = lambda filed, v: {"end": "2020-12-31", "start": "2020-01-01", "filed": filed, "accn": filed, "val": v}  # noqa: E731
        at = [{"end": "2020-12-31", "filed": "2021-02-01", "accn": "a", "val": 100}]
        f = {"us-gaap": {"Assets": {"units": {"USD": at}}, "NetIncomeLoss": {"units": {"USD": [row("2021-02-01", 5), row("2022-02-01", 50)]}}}}
        d = ls.company(f, "a")
        self.assertEqual((d.ni.iloc[0], d.avail.iloc[0]), (5.0, DAY("2021-02-02")))

    def test_an_item_first_shown_a_year_later_does_not_delay_the_quarter(self):
        v = lambda filed, x: {"end": "2020-12-31", "filed": filed, "accn": filed, "val": x}  # noqa: E731
        ni = {"end": "2020-12-31", "start": "2020-01-01", "filed": "2021-02-01", "accn": "a", "val": 5}
        f = {"us-gaap": {"Assets": {"units": {"USD": [v("2021-02-01", 100)]}}, "NetIncomeLoss": {"units": {"USD": [ni]}},
                         "InventoryNet": {"units": {"USD": [v("2022-02-01", 7)]}}}}
        d = ls.company(f, "a")
        self.assertEqual(d.avail.iloc[0], DAY("2021-02-02"))
        self.assertTrue(np.isnan(d.inv.iloc[0]))

    def test_price_signals(self):
        i = pd.period_range("2015-01", periods=38, freq="M")
        M = pd.DataFrame({"a": np.arange(1.0, 39.0), "new": [np.nan] * 30 + [1.0] * 8}, i)
        F = pd.DataFrame(np.random.default_rng(0).normal(0, .01, (38, 4)), i, ["mkt", "smb", "hml", "rf"])
        x = ls.price_signals(M, F, None)
        self.assertAlmostEqual(x.ret_12_7["a"], 31 / 26 - 1)          # five months, ending seven months ago
        self.assertTrue(np.isnan(x.resff3_12_1["new"]))
        G = M.copy()
        G.iloc[-1] *= 5                                              # the latest month is not used
        self.assertAlmostEqual(ls.price_signals(G, F, None).resff3_12_1["a"], x.resff3_12_1["a"])

    def test_score_needs_five_themes_and_weighs_themes_equally(self):
        th = pd.Series({c: c[0] for c in "abcdef"} | {"a2": "a", "a3": "a"})
        s = pd.DataFrame({c: [1.0, 2.0, 3.0] for c in "abcde"})
        s["a2"] = s["a3"] = [3.0, 2.0, 1.0]
        s.loc[3] = [9.0] * 4 + [np.nan] * 3
        p = ls.score(s, th)
        self.assertTrue(np.isnan(p[3]))
        self.assertEqual(list(p[:3].round(3)), [.167, .5, .833])

    def test_tilt(self):
        w = pd.Series({"a": .6, "b": .3, "c": .08, "d": .02})
        x = ls.tilt(w, pd.Series({"a": .5, "b": 1.0, "c": 0.0}))      # d has no score: index weight
        raw = np.array([.6, .3 + .5, 0, .02])
        np.testing.assert_allclose(x, raw / raw.sum())

    def test_company_value_from_the_middle_company(self):
        w = pd.Series({"a": .5, "b": .3, "c": .2})
        got = ls.caps(w, pd.Series({"a": 10.0, "b": 10.0, "c": 10.0}), pd.Series({"a": 50.0, "b": 30.0, "c": 9999.0}))
        np.testing.assert_allclose(got, w * 1000)


if __name__ == "__main__":
    unittest.main(verbosity=1)
