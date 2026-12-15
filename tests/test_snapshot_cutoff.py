"""Guard monthly factors against current-only inputs before any derived score."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd
import r1000_features as ft
import r1000_pipeline as pipe
from r1000_config import EngineConfig, DEFAULT_FEATURES, LIVE_EVENT_ALERT_COLUMNS


def historical(frame, payload):
    cfg = EngineConfig()
    data = pipe.merge_live_fundamentals(frame, payload)
    data = pipe.compute_live_factor_columns(data, cfg)
    data = pipe.compute_latest_flow_factor_columns(data)
    data = pipe.apply_latest_only_signal_guard(data)
    data = pipe.compute_valuation_columns(data, cfg)
    return pipe.compute_strategy_blueprint_columns(data, cfg)


class TestSnapshotCutoff(unittest.TestCase):
    def setUp(self):
        self.monthly = pd.DataFrame(dict(
            ticker=list("ABCD") * 2, sector="Tech",
            rebalance_date=pd.to_datetime(["2023-01-31"] * 4 + ["2026-01-30"] * 4),
            close=[10., 18., 25., 36.] * 2, mktcap=[100., 180., 250., 360.] * 2,
            revenues_ttm=[50., 70., 120., 110.] * 2,
            sales_growth_yoy=[.05, .10, .15, .20] * 2,
            net_income_ttm=[8., 9., 10., 11.] * 2, ocf_ttm=15., capex_ttm=3.))
        self.live = pd.DataFrame(dict(
            ticker=list("ABCD"), price_to_sales=[3., 8., 1., 2.],
            revenue_growth=[.5, .4, .3, .2], forward_pe=[25., 29., 11., 12.],
            institutional_holders_shares=12345., insider_net_shares=250.))

    def test_historical_values_masks_dtypes_and_ranks(self):
        with patch.object(ft, "_load_finnhub_features_for_fallback") as fallback:
            for frame in (self.monthly, self.monthly.head(4)):
                control = historical(frame, pd.DataFrame())
                self.assertTrue(control.forward_ps_final.notna().any())
                for payload in (self.live, self.live.assign(price_to_sales=[1., 2., 8., 3.])):
                    actual = historical(frame, payload)
                    pd.testing.assert_frame_equal(control, actual, check_exact=True)
                    features = [f for f in DEFAULT_FEATURES if f in actual]
                    self.assertIn("forward_ps_final", features)
                    pd.testing.assert_frame_equal(control[features].rank(), actual[features].rank())
            fallback.assert_not_called()

    def test_cached_raw_and_repaired_values(self):
        dirty = self.monthly.assign(price_to_sales=125., revenue_growth_final=10.,
                                    av_stmt_revenue_growth_yoy_actual=7., _fh_lookup_pe=500.)
        with patch.object(ft, "_load_finnhub_features_for_fallback") as fallback:
            clean = ft.compute_live_factor_columns(self.monthly)
            tested = ft.compute_live_factor_columns(dirty)
            pd.testing.assert_frame_equal(clean, tested[clean.columns], check_exact=True)
            self.assertTrue(tested.av_stmt_revenue_growth_yoy_actual.isna().all())
            fallback.assert_not_called()

    def test_strict_snapshot_bypasses_statement_and_diagnostic_repairs(self):
        source = self.monthly.head(4).copy()
        source.loc[source.ticker.eq("A"), "revenues_ttm"] = float("nan")
        with patch.object(pipe, "repair_latest_history_depth_from_diagnostics") as depth, \
             patch.object(pipe, "repair_latest_statement_fundamentals") as repair:
            result = pipe.normalize_latest_fundamental_snapshot(
                EngineConfig(), {}, source, clear_latest_only_signals=True,
                apply_statement_repair=True, add_fundamental_flags=False)
            depth.assert_not_called()
            repair.assert_not_called()
            self.assertTrue(pd.isna(result.forward_ps_final.iloc[0]))

    def test_cached_copied_repair_cannot_survive_raw_clear(self):
        outputs = []
        for amount in (200., 500.):
            dirty = self.monthly.head(4).copy()
            dirty["latest_statement_repair_used"] = dirty.ticker.eq("A")
            dirty.loc[dirty.ticker.eq("A"), ["revenues_ttm", "av_stmt_revenues_ttm"]] = amount
            result = historical(dirty, pd.DataFrame())
            self.assertTrue(pd.isna(result.revenues_ttm.iloc[0]))
            self.assertTrue(pd.isna(result.forward_ps_final.iloc[0]))
            self.assertEqual(result.revenues_ttm.iloc[1], 70.)
            outputs.append(result)
        pd.testing.assert_frame_equal(*outputs, check_exact=True)

    def test_normalized_repair_cannot_reenter_through_cached_ratios(self):
        import io
        source = self.monthly.head(4).assign(op_income_ttm=20.)
        source.loc[source.ticker.eq("A"), "revenues_ttm"] = float("nan")
        history, margins = [], []
        for amount in (200., 500.):
            def vendor(cfg, paths, ticker):
                return {"ticker": ticker, "av_stmt_revenues_ttm": amount}

            cfg = EngineConfig()
            cfg.alpha_vantage_api_key = "offline-test-placeholder"
            with patch.object(pipe, "repair_latest_history_depth_from_diagnostics",
                              side_effect=lambda paths, frame: frame), \
                 patch.object(ft, "effective_latest_statement_repair_tickers", return_value=4), \
                 patch.object(ft, "load_or_fetch_alpha_vantage_statement_snapshot",
                              side_effect=vendor) as fetch, \
                 patch.object(ft, "_load_finnhub_features_for_fallback", return_value=pd.DataFrame()):
                current = pipe.normalize_latest_fundamental_snapshot(
                    cfg, {}, source, apply_statement_repair=True, add_fundamental_flags=False)
                self.assertGreater(fetch.call_count, 0)
            margins.append(current.op_margin_ttm.iat[0])
            current["unknown_derived_factor"] = current.op_margin_ttm
            restored = pd.read_parquet(io.BytesIO(current.to_parquet(index=False)))
            scored = historical(restored, pd.DataFrame())
            self.assertTrue(scored.loc[0, ["revenues_ttm", "op_margin_ttm",
                                           "unknown_derived_factor"]].isna().all())
            self.assertEqual(scored.revenues_ttm.iat[1], 70.)
            history.append(scored)
            cfg.alpha_vantage_api_key = ""
            with patch.object(pipe, "repair_latest_history_depth_from_diagnostics",
                              side_effect=lambda paths, frame: frame), \
                 patch.object(ft, "load_or_fetch_alpha_vantage_statement_snapshot") as provider, \
                 patch.object(ft, "_load_finnhub_features_for_fallback", return_value=pd.DataFrame()):
                for _ in range(2):
                    restored = pipe.normalize_latest_fundamental_snapshot(
                        cfg, {}, restored, apply_statement_repair=True, add_fundamental_flags=False)
                    restored = pd.read_parquet(io.BytesIO(restored.to_parquet(index=False)))
                    self.assertTrue(restored.latest_statement_repair_used.iat[0])
                    after = historical(restored, pd.DataFrame())
                    self.assertTrue(after.loc[0, ["revenues_ttm", "op_margin_ttm",
                                                  "forward_ps_final"]].isna().all())
                provider.assert_not_called()
        self.assertEqual(margins, [.10, .04])
        pd.testing.assert_frame_equal(*history, check_exact=True)

    def test_new_repairs_cannot_clear_older_markers(self):
        cfg = EngineConfig()
        cfg.alpha_vantage_api_key = "offline-test-placeholder"
        source = self.monthly.head(2).assign(latest_statement_repair_used=[True, False])
        source.loc[1, "revenues_ttm"] = float("nan")
        with patch.object(ft, "effective_latest_statement_repair_tickers", return_value=2), \
             patch.object(ft, "load_or_fetch_alpha_vantage_statement_snapshot",
                          return_value={"ticker": "B", "av_stmt_revenues_ttm": 90.,
                                        "latest_statement_repair_used": False}):
            repaired = ft.repair_latest_statement_fundamentals(cfg, {}, source)
        self.assertEqual(repaired.latest_statement_repair_used.tolist(), [True, True])
        self.assertTrue(historical(repaired, pd.DataFrame()).revenues_ttm.isna().all())

    def test_current_view_reacts_without_mutating_history(self):
        history = historical(self.monthly, self.live)
        view = history.tail(4)
        original = history.copy()
        with patch.object(ft, "_load_finnhub_features_for_fallback", return_value=pd.DataFrame()):
            for price_sales in (3., 1.):
                live = self.live.assign(price_to_sales=price_sales)
                current = ft.merge_live_fundamentals(view, live, latest_view=True)
                scored = ft.compute_live_factor_columns(current, latest_view=True)
                self.assertAlmostEqual(scored.forward_ps_final.iloc[0], price_sales / 1.5)
        pd.testing.assert_frame_equal(history, original, check_exact=True)

    def test_no_date_promotion_or_ticker_fanout(self):
        with self.assertRaisesRegex(ValueError, "single_session"):
            ft.merge_live_fundamentals(self.monthly, self.live, latest_view=True)
        with self.assertRaisesRegex(ValueError, "single_session"):
            ft.compute_live_factor_columns(self.monthly, latest_view=True)
        with self.assertRaises(pd.errors.MergeError):
            ft.merge_live_fundamentals(self.monthly.tail(4), pd.concat([self.live] * 2), latest_view=True)

    def test_period_and_trade_date_are_not_filing_evidence(self):
        for normalize in (pipe.normalize_sec_13f_snapshot, pipe.normalize_sec_form345_snapshot):
            raw = pd.DataFrame(dict(ticker=["XYZ"], report_date=["2022-12-31"],
                                    transaction_date=["2023-01-02"], net_shares=1., shares=1.))
            self.assertTrue(normalize(raw).empty)
            raw["filed_at"] = "2023-01-31"
            for value in ("2023-01-31", "2023/01/31", "20230131", 20230131,
                          pd.Timestamp("2023-01-31")):
                self.assertEqual(normalize(raw.assign(filed_at=value)).filed_at.iloc[0],
                                 pd.Timestamp("2023-02-01"))
            raw["received_at"] = "2023-02-15T19:00:00Z"
            self.assertEqual(normalize(raw).filed_at.iloc[0], pd.Timestamp("2023-02-15 19:00"))
            self.assertTrue(normalize(raw.assign(received_at="broken")).empty)

    def test_disclosures_and_events_after_cutoff(self):
        base = self.monthly[self.monthly.ticker.eq("A")].copy()
        dated = pd.DataFrame(dict(ticker=["A"], filed_at=["2024-04-01"]))
        rows = pipe.merge_sec_actual_snapshots(
            base, dated.assign(sec13f_shares=10.), dated.assign(sec_form345_net_shares=15.))
        event = pd.DataFrame([dict(event_date="2024-04-02", live_event_alert_label="test",
                                   **dict.fromkeys(LIVE_EVENT_ALERT_COLUMNS, 2.))])
        with patch.object(pipe, "build_live_event_alert_table", return_value=event):
            rows = pipe.merge_live_event_alert_features(EngineConfig(), {}, rows)
        for col in ["sec13f_shares", "sec_form345_net_shares", *LIVE_EVENT_ALERT_COLUMNS]:
            self.assertTrue(pd.isna(rows[col].iloc[0]))
            self.assertTrue(pd.notna(rows[col].iloc[1]))


if __name__ == "__main__":
    unittest.main()
