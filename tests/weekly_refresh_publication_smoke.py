#!/usr/bin/env python3
"""Weekly publication regressions with real Parquet and the existing verifier."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools import package_weekly_refresh as weekly_tool
from tools.package_weekly_refresh import package_weekly_refresh
from tools.verify_run287_artifact_manifest import verify_manifest


class WeeklyPublicationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.features = self.root / "features.parquet"
        self.theme = self.root / "theme.json"
        self.frame = pd.DataFrame({"ticker": ["AAA", "BBB"],
            "fh_rec_total": [8.0, 12.0],
            "collected_at": ["2026-12-01T04:10:00", "2026-12-01T04:20:00"],
            "fh_rec_latest_period": ["2026-11-01", "2026-10-01"],
            "fh_mspr_latest_period": ["2026-11", None],
            "fh_next_earnings_date": ["2027-03-01", "2026-12-05"]})
        self.frame.to_parquet(self.features)
        self.theme.write_text(json.dumps({"timestamp": "2026-12-01T04:30:00",
                                           "n_proposals": 0, "proposals": []}))
        self.kwargs = dict(features=self.features, theme=self.theme, output=self.root / "artifact",
            started_at="2026-12-01T04:00:00Z", generated_at="2026-12-01T04:40:00Z",
            source_timezone="UTC", source_commit="a" * 40, source_run_id="123",
            repository="example/research", finnhub_status="0", theme_status="0")

    def package(self, **overrides):
        return package_weekly_refresh(**{**self.kwargs, **overrides})

    def assertBlocked(self, result, blocker):
        self.assertEqual(result["exit_code"], 2)
        self.assertEqual(result["summary"]["status"], "BLOCKED")
        self.assertIn(blocker, result["summary"]["blockers"])
        self.assertTrue(result["verification"]["trusted"])

    def test_zero_proposals_and_observation_event_clocks_are_separate(self):
        result = self.package()
        self.assertEqual(result["exit_code"], 0)
        self.assertTrue(result["verification"]["trusted"])
        self.assertEqual(result["verification"]["root"], str(self.kwargs["output"].resolve()))
        summary = result["summary"]
        self.assertEqual(summary["theme"]["n_proposals"], 0)
        self.assertIsNone(summary["theme"]["price_observation_end"])
        observed = summary["finnhub"]["observation_periods"]
        self.assertTrue(observed["fh_rec_latest_period"]["max"].startswith("2026-11-01"))
        self.assertTrue(summary["finnhub"]["scheduled_events"]["fh_next_earnings_date"]["max"].startswith("2027-03-01"))
        self.assertEqual(summary["consumer_ack"], "NOT_VERIFIED")
        self.assertFalse(summary["pit_admission_allowed"])
        self.assertFalse(summary["production_mutation_allowed"])
        self.assertEqual({x["path"] for x in json.loads((self.kwargs["output"] / "manifest.json").read_text())["files"]},
            {"finnhub/r1000_features.parquet", "theme_discovery/latest.json", "summary.json", "summary.md"})

    def test_restored_old_parquet_is_blocked_even_when_collector_exits_zero(self):
        self.frame.loc[0, "collected_at"] = "2026-11-24T04:10:00"
        self.frame.to_parquet(self.features)
        self.assertBlocked(self.package(), "FINNHUB_NOT_GENERATED_IN_CURRENT_ATTEMPT")

    def test_future_or_missing_collection_clock_is_blocked(self):
        for value in (None, "2026-12-02T04:10:00", "invalid"):
            with self.subTest(value=value):
                self.frame.loc[0, "collected_at"] = value
                self.frame.to_parquet(self.features)
                self.assertBlocked(self.package(output=self.root / f"case-{str(value)[:10]}"),
                                   "FINNHUB_NOT_GENERATED_IN_CURRENT_ATTEMPT")

    def test_upstream_failure_cannot_reuse_current_looking_payload(self):
        self.assertBlocked(self.package(finnhub_status="1"), "FINNHUB_COLLECTION_FAILED_OR_MISSING")

    def test_missing_and_corrupt_payloads_leave_blocked_diagnostics(self):
        self.features.unlink()
        self.assertBlocked(self.package(), "FINNHUB_PAYLOAD_MISSING_OR_UNREADABLE")
        self.features.write_bytes(b"not parquet")
        self.assertBlocked(self.package(output=self.root / "corrupt"), "FINNHUB_PAYLOAD_INVALID")

    def test_naive_timestamp_requires_explicit_source_timezone(self):
        self.assertBlocked(self.package(source_timezone="unknown"), "FINNHUB_NOT_GENERATED_IN_CURRENT_ATTEMPT")

    def test_stale_or_corrupt_theme_is_blocked(self):
        self.theme.write_text(json.dumps({"timestamp": "2026-11-24T04:30:00", "n_proposals": 0, "proposals": []}))
        self.assertBlocked(self.package(), "THEME_NOT_GENERATED_IN_CURRENT_ATTEMPT")
        self.theme.write_text(json.dumps({"timestamp": "2026-12-01T04:30:00", "n_proposals": 1, "proposals": []}))
        self.assertBlocked(self.package(output=self.root / "bad-count"), "THEME_PAYLOAD_INVALID")

    def test_partial_error_rows_do_not_report_success(self):
        self.frame["_error"] = ["", "provider unavailable"]
        self.frame.to_parquet(self.features)
        self.assertBlocked(self.package(), "FINNHUB_ERROR_OR_NO_USABLE_FEATURE_ROWS")

    def test_calendar_dates_alone_are_not_feature_values(self):
        self.frame.drop(columns=["fh_rec_total"]).to_parquet(self.features)
        self.assertBlocked(self.package(), "FINNHUB_ERROR_OR_NO_USABLE_FEATURE_ROWS")

    def test_content_mutation_or_undeclared_file_is_rejected_by_existing_verifier(self):
        self.package()
        artifact = self.kwargs["output"]
        theme = artifact / "theme_discovery/latest.json"
        theme.write_bytes(theme.read_bytes().replace(b'"n_proposals": 0', b'"n_proposals": 1'))
        verification = verify_manifest(artifact)
        self.assertFalse(verification["trusted"])
        self.assertIn("SHA256_MISMATCH", {x["code"] for x in verification["errors"]})
        (artifact / "unexpected.json").write_text("{}")
        self.assertIn("UNDECLARED_FILE", {x["code"] for x in verify_manifest(artifact)["errors"]})

    def test_failed_stage_manifest_does_not_publish_an_artifact(self):
        original_theme = self.theme.read_bytes()

        def verify_with_modified_theme(stage):
            copy = stage / "theme_discovery/latest.json"
            copy.write_bytes(copy.read_bytes().replace(b'"n_proposals": 0', b'"n_proposals": 1'))
            return verify_manifest(stage)

        with patch.object(weekly_tool, "verify_manifest", side_effect=verify_with_modified_theme):
            result = self.package()
        self.assertEqual(result["exit_code"], 2)
        self.assertEqual(result["summary"]["status"], "BLOCKED")
        self.assertIn("MANIFEST_VERIFICATION_FAILED", result["summary"]["blockers"])
        self.assertIn("SHA256_MISMATCH", {row["code"] for row in result["verification"]["errors"]})
        self.assertFalse(self.kwargs["output"].exists())
        self.assertEqual(self.theme.read_bytes(), original_theme)

    def test_upload_signal_requires_verification_even_for_blocked_diagnostics(self):
        for trusted in (True, False):
            with self.subTest(trusted=trusted):
                output = self.root / f"artifact-{trusted}"
                step_output = self.root / f"step-output-{trusted}"
                argv = ["package_weekly_refresh.py", "--features", str(self.features), "--theme", str(self.theme),
                        "--output", str(output), "--started-at", self.kwargs["started_at"], "--source-timezone", "UTC",
                        "--source-commit", self.kwargs["source_commit"], "--source-run-id", "123",
                        "--repository", "example/research", "--finnhub-status", "1", "--theme-status", "0",
                        "--github-output", str(step_output)]

                def verify(stage):
                    if not trusted:
                        (stage / "summary.md").unlink()
                    return verify_manifest(stage)

                with patch.object(sys, "argv", argv), patch.object(weekly_tool, "verify_manifest", side_effect=verify), \
                     contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(weekly_tool.main(), 2)
                if trusted:
                    self.assertEqual(step_output.read_text(), "artifact_verified=true\n")
                    self.assertEqual(json.loads((output / "summary.json").read_bytes())["status"], "BLOCKED")
                    self.assertTrue(verify_manifest(output)["trusted"])
                    next_step_output = self.root / "next-attempt-output"
                    with patch.object(sys, "argv", [*argv[:-1], str(next_step_output)]), \
                         self.assertRaisesRegex(ValueError, "must be empty"):
                        weekly_tool.main()
                    self.assertFalse(next_step_output.exists())
                else:
                    self.assertFalse(step_output.exists())
                    self.assertFalse(output.exists())

    def test_missing_start_cannot_be_treated_as_current(self):
        self.assertBlocked(self.package(started_at="missing"), "INVALID_COLLECTION_START")

    def test_existing_package_cannot_be_reused_by_a_new_attempt(self):
        self.package()
        with self.assertRaisesRegex(ValueError, "must be empty"):
            self.package()


if __name__ == "__main__":
    unittest.main()
