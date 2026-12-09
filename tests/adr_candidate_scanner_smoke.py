#!/usr/bin/env python3
"""Smoke test for review-only ADR candidate scanner."""
from __future__ import annotations

import json
import io
import hashlib
import contextlib
import unittest
import sys
from argparse import Namespace
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from tools.run_adr_candidate_scanner import run  # noqa: E402


def test_adr_candidate_scanner_outputs_review_artifact_without_yaml_mutation() -> None:
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        yaml_path = root / "adr_universe.yaml"
        yaml_path.write_text("- ticker: BABA\n", encoding="utf-8")
        before = yaml_path.read_text(encoding="utf-8")
        candidates = root / "candidates.csv"
        pd.DataFrame(
            [
                {"ticker": "BABA", "exchange": "NYSE", "is_adr": True, "last_price": 80, "avg_volume_20d": 2_000_000, "market_cap": 100_000_000_000, "alpaca_tradable": True},
                {"ticker": "TSM", "exchange": "NYSE", "is_adr": True, "last_price": 170, "avg_volume_20d": 9_000_000, "market_cap": 700_000_000_000, "alpaca_tradable": True},
            ]
        ).to_csv(candidates, index=False)
        out = root / "out"
        summary = run(
            Namespace(
                price_cache=str(root / "cache_prices"),
                adr_universe=str(yaml_path),
                candidate_csv=str(candidates),
                output_dir=str(out),
                min_price=5.0,
                min_dollar_volume=5_000_000.0,
                min_market_cap=1_000_000_000.0,
                scan_price_cache=False,
                max_files=100,
            )
        )
        assert summary["production_mutation_allowed"] is False
        assert summary["review_add_count"] == 1
        assert summary["manual_review_required"] is True
        assert summary["proposed_add_count"] == 1
        assert yaml_path.read_text(encoding="utf-8") == before
        review = pd.read_csv(out / "adr_candidate_review.csv")
        assert set(review["candidate_status"]) == {"already_listed", "review_add"}
        assert (out / "adr_candidate_review.md").exists()
        manifest = json.loads((out / "adr_universe_update_manifest.json").read_text(encoding="utf-8"))
        assert manifest["production_mutation_allowed"] is False
        assert manifest["manual_review_required"] is True
        assert manifest["proposed_additions"][0]["ticker"] == "TSM"
        fragment = (out / "adr_universe_additions.yaml").read_text(encoding="utf-8")
        assert "ticker: TSM" in fragment
        assert "ADR_REVIEW_REQUIRED" in fragment


class AdrInputTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.yaml_path = self.root / "adr_universe.yaml"
        self.yaml_path.write_text("- ticker: BABA\n")
        self.output = self.root / "out"
        self.cache = self.root / "cache"
        self.args = Namespace(price_cache=str(self.cache), adr_universe=str(self.yaml_path),
            candidate_csv="", output_dir=str(self.output), min_price=5.0,
            min_dollar_volume=5_000_000.0, min_market_cap=1_000_000_000.0,
            scan_price_cache=True, max_files=100)

    def execute(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return run(self.args)

    def assertBlocked(self, result, blocker):
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn(blocker, result["blockers"])
        self.assertEqual(result["proposed_add_count"], 0)
        self.assertFalse(result["production_mutation_allowed"])
        self.assertEqual(self.yaml_path.read_text(), "- ticker: BABA\n")
        self.assertTrue(pd.read_csv(self.output / "adr_candidate_review.csv").empty)
        manifest = json.loads((self.output / "adr_universe_update_manifest.json").read_text())
        self.assertEqual(manifest["status"], "BLOCKED")
        self.assertEqual(manifest["proposed_additions"], [])
        self.assertTrue((self.output / "adr_candidate_review.md").is_file())
        self.assertTrue((self.output / "adr_universe_additions.yaml").is_file())

    def cache_fixture(self, *, exact_date=None):
        from tools.run_weekly_evaluation import px_cache_name
        self.cache.mkdir(exist_ok=True)
        path = self.cache / px_cache_name("TSM")
        pd.DataFrame({"Close": [170.0, 171.0], "Volume": [1000000.0, 2000000.0]},
            index=pd.to_datetime(["2026-12-02", "2026-12-03"])).to_parquet(path)
        manifest = {"schema_version": "run287-replay-price-cache-manifest-v2", "status": "completed",
            "cache_files": {"TSM": {"file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}}}
        if exact_date:
            manifest.update(refresh_through_date=exact_date, refresh_through_exact_coverage=True,
                refresh_through_missing_tickers=[], refresh_through_exact_ticker_count=1,
                refresh_through_ticker_count=1, ticker_count=1)
        target = self.cache / "replay_price_cache_manifest.json"
        target.write_text(json.dumps(manifest))
        return path, target, manifest

    def test_missing_cache_has_blocked_artifacts_and_exit_two(self):
        self.assertBlocked(self.execute(), "price_cache_missing")
        from tools.run_adr_candidate_scanner import main
        with contextlib.redirect_stdout(io.StringIO()):
            status = main(["--scan-price-cache", "--price-cache", str(self.cache),
                "--adr-universe", str(self.yaml_path), "--output-dir", str(self.output)])
        self.assertEqual(status, 2)

    def test_no_input_selected_is_blocked(self):
        self.args.scan_price_cache = False
        self.assertBlocked(self.execute(), "no_usable_candidate_input")

    def test_explicit_bad_csv_cannot_fall_back_to_good_cache(self):
        self.cache_fixture()
        source = self.root / "candidate.csv"
        self.args.candidate_csv = str(source)
        cases = [(None, "candidate_csv_missing"), ("", "candidate_csv_empty"),
                 ("price\n12\n", "candidate_csv_ticker_column_missing"),
                 ('ticker,price\n"unterminated,12\n', "candidate_csv_unreadable"),
                 ("ticker,price\n,12\n", "candidate_csv_no_valid_tickers")]
        for content, blocker in cases:
            with self.subTest(blocker=blocker):
                if content is not None:
                    source.write_text(content)
                self.assertBlocked(self.execute(), blocker)

    def test_hash_filename_requires_identity_manifest(self):
        path, manifest, _ = self.cache_fixture()
        manifest.unlink()
        self.assertBlocked(self.execute(), "price_cache_manifest_missing")

    def test_verified_hash_filename_is_tsm_and_remains_review_watch(self):
        self.cache_fixture()
        result = self.execute()
        self.assertEqual(result["status"], "REVIEW_READY")
        review = pd.read_csv(self.output / "adr_candidate_review.csv")
        self.assertEqual(review["ticker"].tolist(), ["TSM"])
        self.assertEqual(review["candidate_status"].tolist(), ["review_watch"])
        self.assertEqual(result["proposed_add_count"], 0)
        source = result["input_sources"][0]
        self.assertEqual(source["selected_entry_count"], 1)
        self.assertTrue(source["observation_end"].startswith("2026-12-03"))

    def test_identity_hash_and_exact_close_failures_block(self):
        path, manifest_path, manifest = self.cache_fixture(exact_date="2026-12-04")
        self.assertBlocked(self.execute(), "price_cache_exact_close_missing")
        manifest.pop("refresh_through_date")
        for field, value in (("file", "another.parquet"), ("sha256", "a" * 64), ("bytes", True)):
            with self.subTest(field=field):
                changed = json.loads(json.dumps(manifest))
                changed["cache_files"]["TSM"][field] = value
                manifest_path.write_text(json.dumps(changed))
                result = self.execute()
                self.assertEqual(result["status"], "BLOCKED")
                self.assertEqual(result["proposed_add_count"], 0)
        manifest_path.write_text(json.dumps(manifest))
        (self.cache / "replay_price_cache_transaction.json").write_text("{}")
        self.assertBlocked(self.execute(), "price_cache_transaction_pending")

    def test_future_or_missing_last_close_cannot_use_older_price(self):
        path, manifest_path, manifest = self.cache_fixture()
        for frame, code in (
            (pd.DataFrame({"Close": [170.0]}, index=pd.to_datetime(["2099-01-01"])), "price_cache_future_observation"),
            (pd.DataFrame({"Close": [170.0, None]}, index=pd.to_datetime(["2026-12-02", "2026-12-03"])), "price_cache_close_invalid"),
        ):
            with self.subTest(code=code):
                frame.to_parquet(path)
                manifest["cache_files"]["TSM"].update(sha256=hashlib.sha256(path.read_bytes()).hexdigest(), bytes=path.stat().st_size)
                manifest_path.write_text(json.dumps(manifest))
                self.assertBlocked(self.execute(), code)

    def test_offset_cannot_shift_a_future_session_label_into_today(self):
        path, manifest_path, manifest = self.cache_fixture()
        tomorrow = (pd.Timestamp.now(tz="UTC").normalize() + pd.Timedelta(days=1)).tz_localize(None)
        frame = pd.DataFrame({"Close": [170.0]}, index=pd.DatetimeIndex([tomorrow]).tz_localize("Etc/GMT-14"))
        frame.to_parquet(path)
        manifest["cache_files"]["TSM"].update(sha256=hashlib.sha256(path.read_bytes()).hexdigest(), bytes=path.stat().st_size)
        manifest_path.write_text(json.dumps(manifest))
        self.assertBlocked(self.execute(), "price_cache_future_observation")

    def test_manifest_key_must_be_a_ticker_not_arbitrary_text(self):
        from tools.run_weekly_evaluation import px_cache_name
        path, manifest_path, manifest = self.cache_fixture()
        invalid = "NOT A TICKER"
        entry = manifest["cache_files"].pop("TSM")
        entry["file"] = px_cache_name(invalid)
        path.rename(self.cache / entry["file"])
        manifest["cache_files"][invalid] = entry
        manifest_path.write_text(json.dumps(manifest))
        self.assertBlocked(self.execute(), "price_cache_identity_invalid")


if __name__ == "__main__":
    test_adr_candidate_scanner_outputs_review_artifact_without_yaml_mutation()
    unittest.main()
