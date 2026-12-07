#!/usr/bin/env python3
from __future__ import annotations

import json
import io
import contextlib
import zipfile
from unittest.mock import patch
import hashlib
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.audit_data_readiness import build_payload  # noqa: E402


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_pit_evidence_store(root: Path) -> None:
    sec = root / "data_pit" / "sec"
    etf = root / "data_pit" / "etf_holdings"
    sec.mkdir(parents=True, exist_ok=True)
    etf.mkdir(parents=True, exist_ok=True)
    (sec / "form4_transactions.parquet").write_bytes(b"pit")
    (sec / "institutional_13f_holdings.parquet").write_bytes(b"pit")
    (etf / "etf_holdings.parquet").write_bytes(b"pit")
    latest = root / "outputs"
    write_json(
        latest / "universe_health" / "universe_source_audit.json",
        {
            "status": "ready",
            "universe_breadth_gate_pass": True,
            "r1000_base_count": 1000,
            "min_r1000_base": 400,
        },
    )
    reports = latest / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    candidate = reports / "candidate_replay_book.csv"
    pd.DataFrame(
        {
            "rebalance_date": ["2026-05-11"],
            "ticker": ["AAA"],
            "valuation_price_cutoff_date": ["2026-05-11"],
            "feature_available_from": ["2026-05-11T20:00:00Z"],
        }
    ).to_csv(candidate, index=False)
    sidecar = latest / "sec_enriched_candidate_replay"
    sidecar.mkdir(parents=True, exist_ok=True)
    enriched = sidecar / "candidate_replay_book_sec_enriched.csv"
    pd.DataFrame(
        {
            "rebalance_date": ["2026-05-11"],
            "ticker": ["AAA"],
            "smart_money_shadow_score": [0.0],
        }
    ).to_csv(enriched, index=False)
    source_manifest = sidecar / "source_manifest.json"
    write_json(
        source_manifest,
        {
            "schema_version": "run287-sec-enriched-source-manifest-v1",
            "status": "STRICT_PIT_SOURCE_CONTRACT_READY",
            "strict_source_contract": True,
            "contract_failures": [],
            "sources": {
                "candidate_book": {"path": str(candidate), "sha256": sha256(candidate)},
                "form4_transactions": {
                    "path": str(sec / "form4_transactions.parquet"),
                    "sha256": sha256(sec / "form4_transactions.parquet"),
                },
                "institutional_13f_holdings": {
                    "path": str(sec / "institutional_13f_holdings.parquet"),
                    "sha256": sha256(sec / "institutional_13f_holdings.parquet"),
                },
                "etf_holdings": {
                    "path": str(etf / "etf_holdings.parquet"),
                    "sha256": sha256(etf / "etf_holdings.parquet"),
                },
            },
            "output": {"path": str(enriched), "sha256": sha256(enriched)},
        },
    )
    write_json(
        sidecar / "summary.json",
        {
            "status": "ok",
            "source_contract_status": "STRICT_PIT_SOURCE_CONTRACT_READY",
            "candidate_book_sha256": sha256(candidate),
            "output_csv_sha256": sha256(enriched),
            "source_manifest_sha256": sha256(source_manifest),
        },
    )


def test_data_readiness_detects_fresh_operating_books_and_snapshots() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        latest = root / "outputs"
        reports = latest / "reports"
        cache = root / "cache_prices"
        free = root / "data_raw" / "free"
        pit = root / "data_pit" / "free"
        manifests = root / "manifests" / "free_data"
        cache.mkdir(parents=True)
        reports.mkdir(parents=True)
        for idx in range(3):
            (cache / f"{idx}.parquet").write_bytes(b"placeholder")
        write_json(
            free / "prices" / "replay_price_cache_manifest.json",
            {"start": "2019-01-01", "end": "2026-05-15", "ticker_count": 3, "failed_count": 0, "status": "completed"},
        )
        (free / "sec").mkdir(parents=True)
        (free / "sec" / "companyfacts.zip").write_bytes(b"zip")
        (root / "data_pit" / "macro").mkdir(parents=True)
        (root / "data_pit" / "macro" / "long_crisis_daily_features.parquet").write_bytes(b"macro")
        write_pit_evidence_store(root)
        write_json(pit / "coverage_audit.json", {"readiness": "ready_for_proxy_replay", "pit_label": "pit_proxy_universe", "known_gaps": []})
        write_json(manifests / "latest_manifest.json", {"status": "completed", "generated_at_utc": "2026-05-12T00:00:00Z"})
        pd.DataFrame({"ticker": ["AAA", "BBB"], "feature_date": ["2026-05-11", "2026-05-11"], "score": [1, 2]}).to_csv(
            latest / "scored_latest.csv", index=False
        )
        pd.DataFrame({"ticker": ["AAA"], "weight": [1.0], "feature_date": ["2026-05-11"]}).to_csv(latest / "portfolio_latest.csv", index=False)
        pd.DataFrame({"ticker": ["BBB"], "weight": [1.0], "feature_date": ["2026-05-11"]}).to_csv(
            latest / "concentrated_portfolio_latest.csv", index=False
        )
        pd.DataFrame({"rebalance_date": ["2026-05-11"], "ticker": ["AAA"], "weight": [1.0]}).to_csv(
            reports / "main_monthly_weights.csv", index=False
        )
        pd.DataFrame({"rebalance_date": ["2026-05-11"], "ticker": ["BBB"], "weight": [1.0]}).to_csv(
            reports / "concentrated_strategy_holdings.csv", index=False
        )
        pd.DataFrame({"rebalance_date": ["2026-05-11"], "ticker": ["AAA"], "weight": [1.0], "smart_money_score": [0.0]}).to_csv(
            reports / "operating_main_target_book.csv", index=False
        )
        pd.DataFrame({"rebalance_date": ["2026-05-11"], "ticker": ["BBB"], "weight": [1.0], "smart_money_score": [0.0]}).to_csv(
            reports / "operating_concentrated_target_book.csv", index=False
        )
        write_json(latest / "target_snapshots" / "latest_manifest.json", {"snapshot_date": "2026-05-11"})

        args = Namespace(
            latest_run=str(latest),
            price_cache=str(cache),
            free_data_root=str(free),
            coverage=str(pit / "coverage_audit.json"),
            manifest=str(manifests / "latest_manifest.json"),
            output_dir=str(root / "audit"),
            max_stale_days=999,
            min_price_files=3,
            min_scored_rows=2,
            strict=False,
        )
        payload = build_payload(args)
        assert payload["status"] == "ready"
        assert payload["ready_for_skip_collector_replay"] is True
        assert payload["ready_for_policy_replay"] is True
        assert payload["blockers"] == []

        # Old promotion vocabulary (including a true value) is never a fallback.
        checks = unittest.TestCase()
        audit_path = latest / "universe_health" / "universe_source_audit.json"
        scoped = json.loads(audit_path.read_text())
        for value in (False, None, "true", 1):
            write_json(audit_path, {**scoped, "universe_breadth_gate_pass": value, "promotion_allowed": True})
            blocked = build_payload(args)
            checks.assertIs(blocked["ready_for_policy_replay"], False)
            checks.assertTrue(any("universe breadth gate failed" in x for x in blocked["blockers"]))
        legacy = {k: v for k, v in scoped.items() if k != "universe_breadth_gate_pass"}
        write_json(audit_path, {**legacy, "promotion_allowed": True})
        checks.assertIs(build_payload(args)["ready_for_policy_replay"], False)
        write_json(audit_path, {**scoped, "promotion_allowed": False})
        checks.assertIs(build_payload(args)["ready_for_policy_replay"], True)

        (latest / "universe_health" / "universe_source_audit.json").unlink()
        missing_audit = build_payload(args)
        assert missing_audit["ready_for_policy_replay"] is False
        assert "policy replay requires a completed universe health audit" in missing_audit["policy_replay_blockers"]


def test_data_readiness_reports_feature_source_coverage_and_pit_dates() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        latest = root / "outputs"
        reports = latest / "reports"
        cache = root / "cache_prices"
        free = root / "data_raw" / "free"
        pit = root / "data_pit" / "free"
        manifests = root / "manifests" / "free_data"
        cache.mkdir(parents=True)
        reports.mkdir(parents=True)
        for idx in range(3):
            (cache / f"{idx}.parquet").write_bytes(b"placeholder")
        write_json(
            free / "prices" / "replay_price_cache_manifest.json",
            {"start": "2019-01-01", "end": "2026-05-31", "ticker_count": 3, "failed_count": 0, "status": "completed"},
        )
        (free / "sec").mkdir(parents=True)
        (free / "sec" / "companyfacts.zip").write_bytes(b"zip")
        (root / "data_pit" / "macro").mkdir(parents=True)
        (root / "data_pit" / "macro" / "long_crisis_daily_features.parquet").write_bytes(b"macro")
        write_pit_evidence_store(root)
        write_json(pit / "coverage_audit.json", {"readiness": "ready_for_proxy_replay", "pit_label": "pit_proxy_universe", "known_gaps": []})
        write_json(manifests / "latest_manifest.json", {"status": "completed", "generated_at_utc": "2026-05-31T00:00:00Z"})
        pd.DataFrame({"ticker": ["AAA", "BBB"], "feature_date": ["2026-05-31", "2026-05-31"], "score": [1, 2]}).to_csv(
            latest / "scored_latest.csv", index=False
        )
        pd.DataFrame({"ticker": ["AAA"], "weight": [1.0], "feature_date": ["2026-05-31"]}).to_csv(latest / "portfolio_latest.csv", index=False)
        pd.DataFrame({"ticker": ["BBB"], "weight": [1.0], "feature_date": ["2026-05-31"]}).to_csv(
            latest / "concentrated_portfolio_latest.csv", index=False
        )
        target_rows = [
            {
                "rebalance_date": "2026-05-31",
                "ticker": "AAA",
                "weight": 0.6,
                "ticker_ret_1m": 0.08,
                "rs_benchmark_1m": 0.03,
                "spy_1m_return": 0.02,
                "qqq_1m_return": 0.01,
                "market_style_regime_label": "balanced",
                "leadership_theme": "ai_compute",
                "smart_money_score": 0.4,
                "sec_13f_smart_money_score": 0.6,
                "selection_confirmation_score": 0.7,
                "target_n": 15,
                "action": "NEW",
                "latest_available_from": "2026-06-02",
            },
            {
                "rebalance_date": "2026-05-31",
                "ticker": "BBB",
                "weight": 0.4,
                "ticker_ret_1m": 0.02,
                "rs_benchmark_1m": -0.01,
                "spy_1m_return": 0.02,
                "qqq_1m_return": 0.01,
                "market_style_regime_label": "balanced",
                "leadership_theme": "industrial_rebuild",
                "smart_money_score": 0.1,
                "sec_13f_smart_money_score": 0.2,
                "selection_confirmation_score": 0.4,
                "target_n": 15,
                "action": "HOLD",
                "latest_available_from": "2026-05-30",
            },
        ]
        pd.DataFrame(target_rows).to_csv(reports / "operating_main_target_book.csv", index=False)
        pd.DataFrame([{**row, "target_n": 5} for row in target_rows]).to_csv(reports / "operating_concentrated_target_book.csv", index=False)
        write_json(latest / "target_snapshots" / "latest_manifest.json", {"snapshot_date": "2026-05-31"})

        args = Namespace(
            latest_run=str(latest),
            price_cache=str(cache),
            free_data_root=str(free),
            coverage=str(pit / "coverage_audit.json"),
            manifest=str(manifests / "latest_manifest.json"),
            output_dir=str(root / "audit"),
            max_stale_days=999,
            min_price_files=3,
            min_scored_rows=2,
            strict=False,
        )
        payload = build_payload(args)
        coverage = payload["feature_source_coverage"]
        main = coverage["books"]["main"]
        assert main["categories"]["price_momentum"]["present_count"] >= 2
        assert main["categories"]["macro_regime"]["present_count"] >= 3
        assert main["categories"]["sec_smart_money"]["present_count"] >= 2
        assert main["categories"]["theme_leadership"]["present_columns"] == ["leadership_theme"]
        assert coverage["overall"]["pit_future_available_from_rows"] == 2
        assert main["pit_available_from_check"]["rows_with_any_future_available_from"] == 1
        assert any("available_from after rebalance_date" in item for item in payload["warnings"])


def test_data_readiness_caps_target_freshness_to_observable_close() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        latest = root / "outputs"
        reports = latest / "reports"
        cache = root / "cache_prices"
        free = root / "data_raw" / "free"
        pit = root / "data_pit" / "free"
        manifests = root / "manifests" / "free_data"
        cache.mkdir(parents=True)
        reports.mkdir(parents=True)
        for idx in range(3):
            (cache / f"{idx}.parquet").write_bytes(b"placeholder")
        write_json(
            free / "prices" / "replay_price_cache_manifest.json",
            {"start": "2019-01-01", "end": "2026-05-15", "ticker_count": 3, "failed_count": 0, "status": "completed"},
        )
        (free / "sec").mkdir(parents=True)
        (free / "sec" / "companyfacts.zip").write_bytes(b"zip")
        (root / "data_pit" / "macro").mkdir(parents=True)
        (root / "data_pit" / "macro" / "long_crisis_daily_features.parquet").write_bytes(b"macro")
        write_pit_evidence_store(root)
        write_json(pit / "coverage_audit.json", {"readiness": "ready_for_proxy_replay", "pit_label": "pit_proxy_universe", "known_gaps": []})
        write_json(manifests / "latest_manifest.json", {"status": "completed", "generated_at_utc": "2026-05-12T00:00:00Z"})
        pd.DataFrame({"ticker": ["AAA", "BBB"], "feature_date": ["2026-05-12", "2026-05-12"], "score": [1, 2]}).to_csv(
            latest / "scored_latest.csv", index=False
        )
        pd.DataFrame({"ticker": ["AAA"], "weight": [1.0], "feature_date": ["2026-05-12"]}).to_csv(latest / "portfolio_latest.csv", index=False)
        pd.DataFrame({"ticker": ["BBB"], "weight": [1.0], "feature_date": ["2026-05-12"]}).to_csv(
            latest / "concentrated_portfolio_latest.csv", index=False
        )
        pd.DataFrame({"rebalance_date": ["2026-05-11"], "ticker": ["AAA"], "weight": [1.0], "smart_money_score": [0.0]}).to_csv(
            reports / "operating_main_target_book.csv", index=False
        )
        pd.DataFrame({"rebalance_date": ["2026-05-11"], "ticker": ["BBB"], "weight": [1.0], "smart_money_score": [0.0]}).to_csv(
            reports / "operating_concentrated_target_book.csv", index=False
        )
        write_json(
            reports / "operating_target_books_summary.json",
            {
                "books": [
                    {"portfolio": "main", "latest_price_close_date": "2026-05-11", "output_max_rebalance_date": "2026-05-11"},
                    {"portfolio": "concentrated", "latest_price_close_date": "2026-05-11", "output_max_rebalance_date": "2026-05-11"},
                ]
            },
        )
        write_json(latest / "target_snapshots" / "latest_manifest.json", {"snapshot_date": "2026-05-11"})

        args = Namespace(
            latest_run=str(latest),
            price_cache=str(cache),
            free_data_root=str(free),
            coverage=str(pit / "coverage_audit.json"),
            manifest=str(manifests / "latest_manifest.json"),
            output_dir=str(root / "audit"),
            max_stale_days=999,
            min_price_files=3,
            min_scored_rows=2,
            strict=False,
        )
        payload = build_payload(args)
        assert payload["latest_target_date"] == "2026-05-12"
        assert payload["latest_observable_close_date"] == "2026-05-11"
        assert payload["effective_latest_target_date"] == "2026-05-11"
        assert payload["ready_for_fullrun"] is True
        assert payload["ready_for_policy_replay"] is True
        assert payload["blockers"] == []
        assert any("freshness gate uses observable close" in item for item in payload["warnings"])


def test_data_readiness_blocks_future_price_manifest() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        latest = root / "outputs"
        reports = latest / "reports"
        cache = root / "cache_prices"
        free = root / "data_raw" / "free"
        pit = root / "data_pit" / "free"
        manifests = root / "manifests" / "free_data"
        cache.mkdir(parents=True)
        reports.mkdir(parents=True)
        for idx in range(3):
            (cache / f"{idx}.parquet").write_bytes(b"placeholder")
        write_json(
            free / "prices" / "replay_price_cache_manifest.json",
            {"start": "2019-01-01", "end": "2099-01-02", "ticker_count": 3, "failed_count": 0, "status": "completed"},
        )
        (free / "sec").mkdir(parents=True)
        (free / "sec" / "companyfacts.zip").write_bytes(b"zip")
        (root / "data_pit" / "macro").mkdir(parents=True)
        (root / "data_pit" / "macro" / "long_crisis_daily_features.parquet").write_bytes(b"macro")
        write_pit_evidence_store(root)
        write_json(pit / "coverage_audit.json", {"readiness": "ready_for_proxy_replay", "pit_label": "pit_proxy_universe", "known_gaps": []})
        write_json(manifests / "latest_manifest.json", {"status": "completed", "generated_at_utc": "2026-05-12T00:00:00Z"})
        pd.DataFrame({"ticker": ["AAA", "BBB"], "feature_date": ["2026-05-11", "2026-05-11"], "score": [1, 2]}).to_csv(
            latest / "scored_latest.csv", index=False
        )
        pd.DataFrame({"ticker": ["AAA"], "weight": [1.0], "feature_date": ["2026-05-11"]}).to_csv(latest / "portfolio_latest.csv", index=False)
        pd.DataFrame({"ticker": ["BBB"], "weight": [1.0], "feature_date": ["2026-05-11"]}).to_csv(
            latest / "concentrated_portfolio_latest.csv", index=False
        )
        pd.DataFrame({"rebalance_date": ["2026-05-11"], "ticker": ["AAA"], "weight": [1.0], "smart_money_score": [0.0]}).to_csv(
            reports / "operating_main_target_book.csv", index=False
        )
        pd.DataFrame({"rebalance_date": ["2026-05-11"], "ticker": ["BBB"], "weight": [1.0], "smart_money_score": [0.0]}).to_csv(
            reports / "operating_concentrated_target_book.csv", index=False
        )
        write_json(latest / "target_snapshots" / "latest_manifest.json", {"snapshot_date": "2026-05-11"})

        args = Namespace(
            latest_run=str(latest),
            price_cache=str(cache),
            free_data_root=str(free),
            coverage=str(pit / "coverage_audit.json"),
            manifest=str(manifests / "latest_manifest.json"),
            output_dir=str(root / "audit"),
            max_stale_days=999,
            min_price_files=3,
            min_scored_rows=2,
            strict=False,
        )
        payload = build_payload(args)
        assert payload["status"] == "blocked"
        assert payload["ready_for_fullrun"] is False
        assert payload["ready_for_policy_replay"] is False
        assert any("price cache manifest end date" in item and "after audit date" in item for item in payload["blockers"])
        assert any("future-dated price manifests" in item for item in payload["next_actions"])


def test_data_readiness_blocks_missing_price_manifest_end() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        latest = root / "outputs"
        reports = latest / "reports"
        cache = root / "cache_prices"
        free = root / "data_raw" / "free"
        pit = root / "data_pit" / "free"
        manifests = root / "manifests" / "free_data"
        cache.mkdir(parents=True)
        reports.mkdir(parents=True)
        for idx in range(3):
            (cache / f"{idx}.parquet").write_bytes(b"placeholder")
        write_json(
            free / "prices" / "replay_price_cache_manifest.json",
            {"start": "2019-01-01", "ticker_count": 3, "failed_count": 0, "status": "completed"},
        )
        (free / "sec").mkdir(parents=True)
        (free / "sec" / "companyfacts.zip").write_bytes(b"zip")
        (root / "data_pit" / "macro").mkdir(parents=True)
        (root / "data_pit" / "macro" / "long_crisis_daily_features.parquet").write_bytes(b"macro")
        write_pit_evidence_store(root)
        write_json(pit / "coverage_audit.json", {"readiness": "ready_for_proxy_replay", "pit_label": "pit_proxy_universe", "known_gaps": []})
        write_json(manifests / "latest_manifest.json", {"status": "completed", "generated_at_utc": "2026-05-12T00:00:00Z"})
        pd.DataFrame({"ticker": ["AAA", "BBB"], "feature_date": ["2026-05-11", "2026-05-11"], "score": [1, 2]}).to_csv(
            latest / "scored_latest.csv", index=False
        )
        pd.DataFrame({"ticker": ["AAA"], "weight": [1.0], "feature_date": ["2026-05-11"]}).to_csv(latest / "portfolio_latest.csv", index=False)
        pd.DataFrame({"ticker": ["BBB"], "weight": [1.0], "feature_date": ["2026-05-11"]}).to_csv(
            latest / "concentrated_portfolio_latest.csv", index=False
        )
        pd.DataFrame({"rebalance_date": ["2026-05-11"], "ticker": ["AAA"], "weight": [1.0], "smart_money_score": [0.0]}).to_csv(
            reports / "operating_main_target_book.csv", index=False
        )
        pd.DataFrame({"rebalance_date": ["2026-05-11"], "ticker": ["BBB"], "weight": [1.0], "smart_money_score": [0.0]}).to_csv(
            reports / "operating_concentrated_target_book.csv", index=False
        )
        write_json(latest / "target_snapshots" / "latest_manifest.json", {"snapshot_date": "2026-05-11"})

        args = Namespace(
            latest_run=str(latest),
            price_cache=str(cache),
            free_data_root=str(free),
            coverage=str(pit / "coverage_audit.json"),
            manifest=str(manifests / "latest_manifest.json"),
            output_dir=str(root / "audit"),
            max_stale_days=999,
            min_price_files=3,
            min_scored_rows=2,
            strict=False,
        )
        payload = build_payload(args)
        assert payload["status"] == "blocked"
        assert payload["ready_for_fullrun"] is False
        assert payload["ready_for_policy_replay"] is False
        assert "price cache manifest end date is missing" in payload["blockers"]
        assert any("actual observed cached bars" in item for item in payload["next_actions"])


def test_data_readiness_allows_policy_replay_with_pit_stores_without_companyfacts() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        latest = root / "outputs"
        reports = latest / "reports"
        cache = root / "cache_prices"
        free = root / "data_raw" / "free"
        pit = root / "data_pit"
        manifests = root / "manifests" / "free_data"
        cache.mkdir(parents=True)
        reports.mkdir(parents=True)
        for idx in range(3):
            (cache / f"{idx}.parquet").write_bytes(b"placeholder")
        write_json(
            free / "prices" / "replay_price_cache_manifest.json",
            {"start": "2019-01-01", "end": "2026-05-11", "ticker_count": 3, "failed_count": 0, "status": "completed"},
        )
        (pit / "sec").mkdir(parents=True)
        (pit / "sec" / "form4_transactions.parquet").write_bytes(b"pit")
        (pit / "sec" / "institutional_13f_holdings.parquet").write_bytes(b"pit")
        (pit / "macro").mkdir(parents=True)
        (pit / "macro" / "long_crisis_daily_features.parquet").write_bytes(b"macro")
        write_pit_evidence_store(root)
        write_json(root / "data_pit" / "free" / "coverage_audit.json", {"readiness": "ready_for_proxy_replay", "known_gaps": []})
        write_json(manifests / "latest_manifest.json", {"status": "completed", "generated_at_utc": "2026-05-12T00:00:00Z"})
        pd.DataFrame({"ticker": ["AAA", "BBB"], "feature_date": ["2026-05-11", "2026-05-11"], "score": [1, 2]}).to_csv(
            latest / "scored_latest.csv", index=False
        )
        pd.DataFrame({"ticker": ["AAA"], "weight": [1.0], "feature_date": ["2026-05-11"]}).to_csv(latest / "portfolio_latest.csv", index=False)
        pd.DataFrame({"ticker": ["BBB"], "weight": [1.0], "feature_date": ["2026-05-11"]}).to_csv(
            latest / "concentrated_portfolio_latest.csv", index=False
        )
        pd.DataFrame({"rebalance_date": ["2026-05-11"], "ticker": ["AAA"], "weight": [1.0], "smart_money_score": [0.0]}).to_csv(
            reports / "operating_main_target_book.csv", index=False
        )
        pd.DataFrame({"rebalance_date": ["2026-05-11"], "ticker": ["BBB"], "weight": [1.0], "smart_money_score": [0.0]}).to_csv(
            reports / "operating_concentrated_target_book.csv", index=False
        )
        write_json(latest / "target_snapshots" / "latest_manifest.json", {"snapshot_date": "2026-05-11"})

        args = Namespace(
            latest_run=str(latest),
            price_cache=str(cache),
            free_data_root=str(free),
            coverage=str(root / "data_pit" / "free" / "coverage_audit.json"),
            manifest=str(manifests / "latest_manifest.json"),
            output_dir=str(root / "audit"),
            max_stale_days=999,
            min_price_files=3,
            min_scored_rows=2,
            strict=False,
        )
        payload = build_payload(args)
        assert payload["ready_for_fullrun"] is False
        assert payload["ready_for_skip_collector_replay"] is False
        assert payload["ready_for_policy_replay"] is True
        assert payload["policy_replay_blockers"] == []
        assert any("companyfacts" in item for item in payload["blockers"])

        (pit / "sec" / "form4_transactions.parquet").write_bytes(b"changed-after-enrichment")
        stale_payload = build_payload(args)
        assert stale_payload["ready_for_policy_replay"] is False
        assert any(
            "source_manifest_source_hash_mismatch:form4_transactions" in item
            for item in stale_payload["policy_replay_blockers"]
        )


def test_data_readiness_reports_stale_operating_book() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        latest = root / "outputs"
        reports = latest / "reports"
        reports.mkdir(parents=True)
        pd.DataFrame({"ticker": ["AAA", "BBB"], "feature_date": ["2026-05-11", "2026-05-11"]}).to_csv(latest / "scored_latest.csv", index=False)
        pd.DataFrame({"ticker": ["AAA"], "weight": [1.0], "feature_date": ["2026-05-11"]}).to_csv(latest / "portfolio_latest.csv", index=False)
        pd.DataFrame({"ticker": ["BBB"], "weight": [1.0], "feature_date": ["2026-05-11"]}).to_csv(
            latest / "concentrated_portfolio_latest.csv", index=False
        )
        pd.DataFrame({"rebalance_date": ["2026-03-02"], "ticker": ["AAA"], "weight": [1.0]}).to_csv(
            reports / "operating_main_target_book.csv", index=False
        )
        pd.DataFrame({"rebalance_date": ["2026-03-02"], "ticker": ["BBB"], "weight": [1.0]}).to_csv(
            reports / "operating_concentrated_target_book.csv", index=False
        )
        args = Namespace(
            latest_run=str(latest),
            price_cache=str(root / "missing_cache"),
            free_data_root=str(root / "missing_free"),
            coverage=str(root / "missing_coverage.json"),
            manifest=str(root / "missing_manifest.json"),
            output_dir=str(root / "audit"),
            max_stale_days=3,
            min_price_files=1,
            min_scored_rows=2,
            strict=False,
        )
        payload = build_payload(args)
        assert payload["status"] == "blocked"
        assert any("operating target book max date" in item for item in payload["blockers"])


def test_data_readiness_blocks_invalid_universe_health() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        latest = root / "outputs"
        reports = latest / "reports"
        cache = root / "cache_prices"
        free = root / "data_raw" / "free"
        pit = root / "data_pit" / "free"
        manifests = root / "manifests" / "free_data"
        cache.mkdir(parents=True)
        reports.mkdir(parents=True)
        for idx in range(3):
            (cache / f"{idx}.parquet").write_bytes(b"placeholder")
        write_json(
            free / "prices" / "replay_price_cache_manifest.json",
            {"start": "2019-01-01", "end": "2026-05-15", "ticker_count": 3, "failed_count": 0, "status": "completed"},
        )
        (free / "sec").mkdir(parents=True)
        (free / "sec" / "companyfacts.zip").write_bytes(b"zip")
        (root / "data_pit" / "macro").mkdir(parents=True)
        (root / "data_pit" / "macro" / "long_crisis_daily_features.parquet").write_bytes(b"macro")
        write_pit_evidence_store(root)
        write_json(pit / "coverage_audit.json", {"readiness": "ready_for_proxy_replay", "pit_label": "pit_proxy_universe", "known_gaps": []})
        write_json(manifests / "latest_manifest.json", {"status": "completed", "generated_at_utc": "2026-05-12T00:00:00Z"})
        pd.DataFrame({"ticker": ["AAA", "BBB"], "feature_date": ["2026-05-11", "2026-05-11"], "score": [1, 2]}).to_csv(
            latest / "scored_latest.csv", index=False
        )
        pd.DataFrame({"ticker": ["AAA"], "weight": [1.0], "feature_date": ["2026-05-11"]}).to_csv(latest / "portfolio_latest.csv", index=False)
        pd.DataFrame({"ticker": ["BBB"], "weight": [1.0], "feature_date": ["2026-05-11"]}).to_csv(
            latest / "concentrated_portfolio_latest.csv", index=False
        )
        pd.DataFrame({"rebalance_date": ["2026-05-11"], "ticker": ["AAA"], "weight": [1.0], "smart_money_score": [0.0]}).to_csv(
            reports / "operating_main_target_book.csv", index=False
        )
        pd.DataFrame({"rebalance_date": ["2026-05-11"], "ticker": ["BBB"], "weight": [1.0], "smart_money_score": [0.0]}).to_csv(
            reports / "operating_concentrated_target_book.csv", index=False
        )
        write_json(latest / "target_snapshots" / "latest_manifest.json", {"snapshot_date": "2026-05-11"})
        write_json(
            latest / "universe_health" / "universe_source_audit.json",
            {
                "status": "invalid_universe",
                "universe_breadth_gate_pass": False,
                "r1000_base_count": 259,
                "min_r1000_base": 400,
                "primary_universe_source": "leader_rescue_only",
                "fallback_used": False,
            },
        )

        args = Namespace(
            latest_run=str(latest),
            price_cache=str(cache),
            free_data_root=str(free),
            coverage=str(pit / "coverage_audit.json"),
            manifest=str(manifests / "latest_manifest.json"),
            output_dir=str(root / "audit"),
            max_stale_days=999,
            min_price_files=3,
            min_scored_rows=2,
            strict=False,
        )
        payload = build_payload(args)
        assert payload["status"] == "blocked"
        assert payload["ready_for_policy_replay"] is False
        assert payload["universe_health"]["universe_breadth_gate_pass"] is False
        assert any("universe breadth gate failed" in item for item in payload["blockers"])


def test_companyfacts_small_response_retries_and_preserves_previous_archive():
    from tools import refresh_companyfacts_bulk as bulk
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "companyfacts.zip"
        previous = b"previous accepted bytes"
        target.write_bytes(previous)
        def response(*args, **kwargs):
            assert target.read_bytes() == previous
            return io.BytesIO(b"partial")
        with patch.object(bulk.urllib.request, "urlopen", side_effect=response) as request, \
             patch.object(bulk.time, "sleep") as sleep, contextlib.redirect_stdout(io.StringIO()):
            with unittest.TestCase().assertRaisesRegex(RuntimeError, r"download failed after 4 attempts: download too small \(7 bytes"):
                bulk.download_with_retry(bulk.SEC_BULK_URL, target, "offline-test", retries=4)
        assert request.call_count == 4
        assert [call.args[0] for call in sleep.call_args_list] == [2, 4, 8]
        assert target.read_bytes() == previous
        assert not target.with_suffix(".zip.part").exists()


def test_companyfacts_small_response_then_valid_archive_replaces_atomically():
    from tools import refresh_companyfacts_bulk as bulk
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as archive:
        for index in range(1000):
            archive.writestr(f"CIK{index:010d}.json", "{}")
    payload = body.getvalue()
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "companyfacts.zip"
        previous = b"previous accepted bytes"
        target.write_bytes(previous)
        responses = iter([b"partial", payload])
        def response(*args, **kwargs):
            assert target.read_bytes() == previous
            return io.BytesIO(next(responses))
        with patch.object(bulk.urllib.request, "urlopen", side_effect=response) as request, \
             patch.object(bulk.time, "sleep") as sleep, patch.object(bulk, "MIN_VALID_BYTES", 1024), \
             contextlib.redirect_stdout(io.StringIO()):
            bulk.download_with_retry(bulk.SEC_BULK_URL, target, "offline-test", retries=4)
        assert request.call_count == 2
        assert [call.args[0] for call in sleep.call_args_list] == [2]
        assert target.read_bytes() == payload
        assert not target.with_suffix(".zip.part").exists()
        with zipfile.ZipFile(target) as archive:
            assert archive.testzip() is None and len(archive.namelist()) == 1000


def test_companyfacts_crc_failure_closes_archive_before_retry():
    from tools import refresh_companyfacts_bulk as bulk

    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as archive:
        for index in range(1000):
            archive.writestr(f"CIK{index:010d}.json", b"crc-pass" if index == 0 else b"{}")
    valid = body.getvalue()
    corrupt = valid.replace(b"crc-pass", b"crc-fail", 1)
    open_zip = zipfile.ZipFile
    unlink = Path.unlink

    for recover in (False, True):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "companyfacts.zip"
            partial = target.with_suffix(".zip.part")
            previous = b"previous accepted bytes"
            target.write_bytes(previous)
            inputs = iter([corrupt, valid] if recover else [corrupt] * 4)
            opened_archives = []

            def response(*args, **kwargs):
                assert target.read_bytes() == previous
                return io.BytesIO(next(inputs))

            def track_archive(*args, **kwargs):
                archive = open_zip(*args, **kwargs)
                opened_archives.append(archive)
                return archive

            def require_closed(path, *, missing_ok=False):
                if path == partial and any(archive.fp is not None for archive in opened_archives):
                    raise PermissionError("cannot remove an open ZIP")
                return unlink(path, missing_ok=missing_ok)

            with (patch.object(bulk.urllib.request, "urlopen", side_effect=response) as request,
                  patch.object(bulk.time, "sleep") as sleep,
                  patch.object(bulk, "MIN_VALID_BYTES", 1024),
                  patch.object(bulk.zipfile, "ZipFile", side_effect=track_archive),
                  patch.object(Path, "unlink", require_closed),
                  contextlib.redirect_stdout(io.StringIO())):
                if recover:
                    bulk.download_with_retry(bulk.SEC_BULK_URL, target, "offline-test")
                else:
                    with unittest.TestCase().assertRaisesRegex(RuntimeError, "zip integrity failed at member"):
                        bulk.download_with_retry(bulk.SEC_BULK_URL, target, "offline-test")
            assert request.call_count == (2 if recover else 4)
            assert [call.args[0] for call in sleep.call_args_list] == ([2] if recover else [2, 4, 8])
            assert target.read_bytes() == (valid if recover else previous)
            assert not partial.exists()


if __name__ == "__main__":
    import importlib.util
    spec = importlib.util.spec_from_file_location("sec_financial_preparation_smoke", ROOT / "tests/sec_financial_preparation_smoke.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.run_smoke()
    test_companyfacts_small_response_retries_and_preserves_previous_archive()
    test_companyfacts_small_response_then_valid_archive_replaces_atomically()
    test_companyfacts_crc_failure_closes_archive_before_retry()
    test_data_readiness_detects_fresh_operating_books_and_snapshots()
    test_data_readiness_reports_feature_source_coverage_and_pit_dates()
    test_data_readiness_caps_target_freshness_to_observable_close()
    test_data_readiness_blocks_future_price_manifest()
    test_data_readiness_blocks_missing_price_manifest_end()
    test_data_readiness_allows_policy_replay_with_pit_stores_without_companyfacts()
    test_data_readiness_reports_stale_operating_book()
    test_data_readiness_blocks_invalid_universe_health()
    print("data_readiness_smoke: PASS")
