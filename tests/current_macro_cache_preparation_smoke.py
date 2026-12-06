"""Offline current-only cache preparation; all market values are synthetic."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import prepare_current_macro_cache as adapter


class RowContractTests(unittest.TestCase):
    def setUp(self):
        self.entry = dict(status="COLLECTED", series="DGS3MO", evidence="current_only", unit="percent",
                          frequency="daily", retrieved_at="2026-12-05T10:00:00Z",
                          checked_at="2026-12-05T10:01:00Z", rows=1, normalized="a"*64,
                          raw_objects=["b"*64])
        self.row = dict(series="DGS3MO", evidence="current_only", observation_date="2026-12-04", value=3.0)
        self.spec = {"unit": "percent", "frequency": "daily"}
        self.decision = adapter.clock("2026-12-06T01:00:00Z")

    def frame(self, entry=None, rows=None):
        return adapter.current_frame("current/DGS3MO", entry or self.entry, rows or [self.row],
                                     self.spec, "2026-12-05", self.decision)

    def test_stored_row_inherits_verified_retrieval_clock(self):
        frame, meta = self.frame()
        self.assertEqual(frame["source_available_at"].tolist(), [self.entry["retrieved_at"]])
        self.assertFalse(meta["observation_freshness_verified"])
        self.assertEqual(meta["output_rows"], 1)

    def test_invalid_exact_clocks_and_future_source_observation_refuse(self):
        for value in ("2026-12-05", "2026-12-05T10:00:00", "2026-12-05T10:00:00-00:00",
                      "2026-12-05T10:00:00+00:99"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                adapter.clock(value)
        with self.assertRaisesRegex(ValueError, "observation_after_source_retrieval"):
            self.frame(rows=[dict(self.row, observation_date="2026-12-06")])

    def test_missing_stale_duplicate_and_untyped_values_refuse(self):
        for status in ("STALE_RETAINED", "BLOCKED", "COVERAGE_GAP"):
            with self.subTest(status=status), self.assertRaises(ValueError):
                self.frame(entry=dict(self.entry, status=status))
        with self.assertRaisesRegex(ValueError, "source_check_stale"):
            self.frame(entry=dict(self.entry, retrieved_at="2026-11-01T10:00:00Z", checked_at="2026-11-01T10:01:00Z"))
        with self.assertRaisesRegex(ValueError, "duplicate_observation"):
            self.frame(entry=dict(self.entry, rows=2), rows=[self.row, self.row])
        for value in (True, float("nan"), float("inf"), "3.0", None):
            with self.subTest(kind=type(value).__name__), self.assertRaises(ValueError):
                self.frame(rows=[dict(self.row, value=value)])
        with self.assertRaisesRegex(ValueError, "row_identity"):
            self.frame(rows=[dict(self.row, series="M2SL")])

    def test_retained_prefix_preserves_original_clock(self):
        entry = dict(self.entry, series="SP500", unit="index", retained_expired_provider_rows=1,
                     retained_source_objects=["c"*64])
        row = dict(self.row, series="SP500", observation_date="2026-01-02",
                   source_retrieved_at="2026-01-03T10:00:00Z")
        frame, _ = adapter.current_frame("current/SP500", entry, [row], {"unit":"index", "frequency":"daily"},
                                         "2026-12-05", self.decision)
        self.assertEqual(frame["source_available_at"].tolist(), [row["source_retrieved_at"]])
        self.assertEqual(frame["source_retrieved_at"].tolist(), [row["source_retrieved_at"]])
        for changes, reason in (({"observation_date": "2026-01-05"}, "observation_after_source_retrieval"),
                                ({"available_at": entry["retrieved_at"], "retrieved_at": entry["retrieved_at"]},
                                 "retained_source_clock")):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, reason):
                adapter.current_frame("current/SP500", entry, [dict(row, **changes)],
                                      {"unit": "index", "frequency": "daily"}, "2026-12-05", self.decision)


class CompleteMirrorTests(unittest.TestCase):
    def test_real_pinned_reader_bundle_and_consumer_boundaries(self):
        spec = importlib.util.spec_from_file_location("macro_prepare_existing_fixture", ROOT / "tests/long_history_lake_smoke.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        fixture = module.HybridHistoryTest()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        from tools.macro_history_sources import parse_current
        h = fixture.h
        writer = h.Lake(fixture.t, fixture.root / "macro-writer")
        specs = {row["id"]: row for row in h.registry()["series"]}
        for series in adapter.SERIES.values():
            observed = "2026-09-01" if specs[series]["frequency"] == "monthly" else "2026-10-22"
            raw = f"observation_date,{series}\n{observed},1.25\n".encode()
            rows, missing = parse_current([raw], series, "1996-01-01", "2026-10-23", "2026-10-24T00:20:00Z")
            # Match the real collect_macros normalized storage shape.
            rows = [{key: value for key, value in row.items() if key not in {"available_at", "retrieved_at"}}
                    for row in rows]
            writer.dataset("current/" + series, [raw], rows, dict(series=series, evidence="current_only",
                frequency=specs[series]["frequency"], unit=specs[series]["unit"], retrieved_at="2026-10-24T00:20:00Z",
                requested_start="1996-01-01", requested_through="2026-10-23", rows=len(rows),
                earliest=observed, latest=observed, missing_values=len(missing)))
        result = writer.publish("synthetic_current_macro_adapter", dict(fixture.config, through="2026-10-23"))
        restored = h.Lake(fixture.t, fixture.root / "restored")
        quality = dict(h.diagnostics(restored), status="PARTIAL")
        with patch.object(h, "diagnostics", return_value=quality):
            receipt = fixture.receipt(restored, result)
        source = fixture.root / "remote"
        inventory = {p.relative_to(source).as_posix(): adapter.file_hash(p) for p in source.rglob("*") if p.is_file()}
        args = dict(lake_root=source, output_dir=fixture.root / "prepared", commit_sha256=result["commit_sha256"],
                    catalog_sha256=result["catalog_sha256"], execution_receipt_sha256=receipt,
                    decision_time_utc="2026-10-24T00:30:00Z", observation_through="2026-10-23")
        with patch("requests.get", side_effect=AssertionError("provider forbidden")) as provider:
            prepared = adapter.prepare(**args)
        provider.assert_not_called()
        self.assertEqual(prepared["source_quality_status"], "PARTIAL")
        self.assertEqual(prepared["series_count"], 6)
        for field in ("historical_pit_certified", "eligible_for_selector", "canonical_cache_updated", "remote_readback_verified"):
            self.assertIs(prepared[field], False)
        self.assertEqual(prepared["consumer_ack"]["status"], "NOT_VERIFIED")
        self.assertIn("sec/0000000001", restored.catalog["datasets"])
        self.assertIn("worldbank/" + h.WB_INDICATORS[0], restored.catalog["datasets"])
        self.assertEqual(inventory, {p.relative_to(source).as_posix(): adapter.file_hash(p)
                                    for p in source.rglob("*") if p.is_file()})
        from r1000_config import EngineConfig
        import r1000_pipeline as engine
        config = EngineConfig(fred_api_key="", alpha_vantage_api_key="", macro_refresh_days=999)
        with patch.object(engine, "http_get", side_effect=AssertionError("engine network forbidden")) as network:
            for name, series in adapter.SERIES.items():
                consumed = engine.load_fred_series(config, {"cache_macro": args["output_dir"] / "cache_macro"}, name, series)
                self.assertEqual(consumed.tolist(), [1.25])
        network.assert_not_called()
        self.assertEqual(adapter.prepare(**args), prepared)
        for field in ("commit_sha256", "catalog_sha256", "execution_receipt_sha256"):
            bad_output = fixture.root / ("bad-" + field)
            with self.subTest(field=field), self.assertRaises(ValueError):
                adapter.prepare(**{**args, field: "0"*64, "output_dir": bad_output})
            self.assertFalse(bad_output.exists())
        original_write = pd.DataFrame.to_parquet
        count = [0]
        def fail_fourth(frame, *pos, **kw):
            count[0] += 1
            if count[0] == 4:
                raise OSError("synthetic write failure")
            return original_write(frame, *pos, **kw)
        failed_output = fixture.root / "incomplete"
        with patch.object(pd.DataFrame, "to_parquet", fail_fourth), self.assertRaises(OSError):
            adapter.prepare(**{**args, "output_dir": failed_output})
        self.assertFalse(failed_output.exists())
        adapter.verify_bundle(args["output_dir"], prepared["request_sha256"])
        path = args["output_dir"] / prepared["series"][0]["path"]
        path.write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "existing_bundle_hash"):
            adapter.prepare(**args)
        self.assertEqual(path.read_bytes(), b"tampered")

    def test_paths_and_future_decisions_refuse_before_source_reader(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source = root / "source"; source.mkdir()
            args = dict(lake_root=source, output_dir=root / "out", commit_sha256="a"*64,
                        catalog_sha256="b"*64, execution_receipt_sha256="c"*64,
                        decision_time_utc="2026-10-24T00:30:00Z", observation_through="2026-10-23")
            for changes in ({"output_dir": source / "out"}, {"output_dir": ROOT / "cache_macro"},
                            {"decision_time_utc": "2099-01-01T00:00:00Z"}):
                with self.subTest(changes=changes), patch.object(adapter, "pinned_lake", side_effect=AssertionError("reader must not run")), self.assertRaises(ValueError):
                    adapter.prepare(**{**args, **changes})
            link = root / "linked"; link.symlink_to(source, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "symlink_path"):
                adapter.prepare(**{**args, "lake_root": link})


def run_smoke():
    suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(RowContractTests),
                               unittest.defaultTestLoader.loadTestsFromTestCase(CompleteMirrorTests)])
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    if not result.wasSuccessful():
        raise AssertionError("current macro preparation regression failed")


if __name__ == "__main__":
    run_smoke()
