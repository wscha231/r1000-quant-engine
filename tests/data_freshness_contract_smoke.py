"""Smoke tests for tools/run_data_freshness_contract.py."""
from __future__ import annotations

import importlib.util
import csv
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch


REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("dfc", str(REPO / "tools" / "run_data_freshness_contract.py"))
dfc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dfc)


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = sorted({key for row in rows for key in row})
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def core_candidate_row(ticker: str = "AAA", **overrides) -> dict:
    row = {
        "ticker": ticker,
        "px": 100.0,
        "score_total": 1.0,
        "mom_1m": 0.01,
        "mom_3m": 0.03,
        "mom_6m": 0.06,
        "mom_12m": 0.12,
        "relative_strength_composite": 0.50,
        "valuation_price_cutoff_date": "2026-06-15",
        "feature_available_from": "2026-06-16T01:00:00Z",
    }
    row.update(overrides)
    return row


def base_fixture(tmp: Path) -> tuple[Path, Path]:
    dfc.REPO_ROOT = tmp
    latest = tmp / "outputs"
    price = tmp / "cache_prices"
    write_json(
        latest / "data_readiness" / "summary.json",
        {
            "status": "ok",
            "ready_for_policy_replay": True,
            "ready_for_fullrun": True,
            "latest_target_date": "2026-06-15",
            "latest_observable_close_date": "2026-06-15",
            "effective_latest_target_date": "2026-06-15",
            "blockers": [],
            "warnings": [],
            "feature_source_coverage": {"overall": {"pit_future_available_from_rows": 0}},
        },
    )
    write_json(
        price / "replay_price_cache_manifest.json",
        {
            "start": "2018-06-01",
            "end": "2026-06-15",
            "ticker_count": 3,
            "failed_count": 0,
            "status": "already_cached",
        },
    )
    (tmp / "data_pit" / "macro").mkdir(parents=True, exist_ok=True)
    (tmp / "data_pit" / "macro" / "latest.json").write_text("{}", encoding="utf-8")
    write_json(
        latest / "reports" / "operating_target_books_summary.json",
        {
            "status": "completed",
            "books": [
                {"portfolio": "main", "operating_book_current": True},
                {"portfolio": "concentrated", "operating_book_current": True},
            ],
        },
    )
    write_csv(
        latest / "reports" / "operating_main_target_book.csv",
        [{"rebalance_date": "2026-06-15", "ticker": "AAA", "weight": 0.5}],
    )
    write_csv(
        latest / "reports" / "operating_concentrated_target_book.csv",
        [{"rebalance_date": "2026-06-15", "ticker": "AAA", "weight": 0.5}],
    )
    write_csv(latest / "scored_latest.csv", [core_candidate_row()])
    write_json(
        latest / "sec_enriched_candidate_replay" / "summary.json",
        {
            "status": "ok",
            "row_count": 10,
            "coverage_etf_ratio": 0.0,
            "coverage_ratio": 0.12,
            "coverage_13f_ratio": 0.80,
            "coverage_smart_money_ratio": 0.70,
            "coverage_top_manager_ratio": 0.10,
        },
    )
    return latest, price


def args(tmp: Path, latest: Path, price: Path, **overrides):
    values = {
        "latest_run": str(latest),
        "price_cache": str(price),
        "output_dir": str(tmp / "contract"),
        "asof_date": "2026-06-16",
        "require_current_operating_books": True,
        "require_coverage_layers": "",
        "warn_only_coverage_layers": "etf,sec_v1_evidence,13f,smart_money,top_manager",
        "minimum_core_candidate_coverage": 0.98,
        "strict_selection": False,
        "strict_promotion": False,
        "source_run_id": "123",
        "source_commit_sha": "abc",
        "source_branch": "test",
        "source_artifact_name": "artifact",
        "source_context": "unit_test",
        "readiness_gate": "policy_replay",
        "freshness_contract_non_fatal": False,
        "max_prices_stale_days": 3,
        "max_macro_stale_days": 3,
        "max_sec_companyfacts_stale_days": 7,
        "max_form4_transactions_stale_days": 5,
        "max_institutional_13f_holdings_stale_days": 100,
        "max_etf_holdings_stale_days": 40,
        "max_free_data_manifest_stale_days": 3,
        "max_daily_market_snapshot_stale_days": 3,
    }
    values.update(overrides)
    return type("Args", (), values)()


def test_healthy_core_allows_selection(tmp: Path) -> None:
    latest, price = base_fixture(tmp)
    payload = dfc.build_payload(args(tmp, latest, price))
    assert payload["selection_allowed"] is True, payload["blockers"]
    assert payload["promotion_allowed"] is False, "ETF/sec_v1 coverage warnings should keep promotion conservative"
    assert payload["source_context"] == "unit_test"
    assert payload["freshness_contract_non_fatal"] is False
    assert payload["core_candidate_coverage"]["passed"] is True
    assert payload["core_candidate_coverage"]["coverage_ratio"] == 1.0
    assert any(w["source_name"] == "prices" for w in payload["watermarks"])
    macro_sources = [w for w in payload["watermarks"] if w["source_name"] == "macro"]
    assert macro_sources and macro_sources[0]["freshness_basis"] == "directory_mtime_proxy", macro_sources
    assert any("macro freshness uses directory_mtime_proxy" in w for w in payload["warnings"]), payload["warnings"]
    print("PASS test_healthy_core_allows_selection")


def test_stale_price_blocks_selection(tmp: Path) -> None:
    latest, price = base_fixture(tmp)
    write_json(price / "replay_price_cache_manifest.json", {"start": "2018-01-01", "end": "2026-05-01"})
    payload = dfc.build_payload(args(tmp, latest, price))
    assert payload["selection_allowed"] is False
    assert any("prices is stale" in b for b in payload["blockers"]), payload["blockers"]
    print("PASS test_stale_price_blocks_selection")


def test_future_available_from_blocks_selection(tmp: Path) -> None:
    latest, price = base_fixture(tmp)
    summary = json.loads((latest / "data_readiness" / "summary.json").read_text(encoding="utf-8"))
    summary["feature_source_coverage"]["overall"]["pit_future_available_from_rows"] = 2
    write_json(latest / "data_readiness" / "summary.json", summary)
    payload = dfc.build_payload(args(tmp, latest, price))
    assert payload["selection_allowed"] is False
    assert any("future available_from" in b for b in payload["blockers"])
    print("PASS test_future_available_from_blocks_selection")


def test_latest_run_price_manifest_fallback(tmp: Path) -> None:
    latest, price = base_fixture(tmp)
    (price / "replay_price_cache_manifest.json").unlink()
    write_json(
        latest / "manifests" / "replay_price_cache_manifest.json",
        {
            "start": "2018-06-01",
            "end": "2026-06-15",
            "ticker_count": 3,
            "failed_count": 0,
            "status": "already_cached",
        },
    )
    payload = dfc.build_payload(args(tmp, latest, price))
    assert payload["selection_allowed"] is True, payload["blockers"]
    price_sources = [w for w in payload["watermarks"] if w["source_name"] == "prices"]
    assert price_sources and "latest_run_price_manifest_fallback" not in payload["blockers"]
    assert "manifests" in price_sources[0]["resolved_path"], price_sources[0]
    print("PASS test_latest_run_price_manifest_fallback")


def test_noncurrent_operating_book_blocks_when_required(tmp: Path) -> None:
    latest, price = base_fixture(tmp)
    write_json(
        latest / "reports" / "operating_target_books_summary.json",
        {"status": "completed", "books": [{"portfolio": "main", "operating_book_current": False}]},
    )
    payload = dfc.build_payload(args(tmp, latest, price))
    assert payload["selection_allowed"] is False
    assert any("not current" in b for b in payload["blockers"])
    print("PASS test_noncurrent_operating_book_blocks_when_required")


def test_source_context_non_fatal_metadata(tmp: Path) -> None:
    latest, price = base_fixture(tmp)
    payload = dfc.build_payload(
        args(
            tmp,
            latest,
            price,
            source_context="full_rebuild_sidecar",
            freshness_contract_non_fatal=True,
        )
    )
    assert payload["source_context"] == "full_rebuild_sidecar"
    assert payload["freshness_contract_non_fatal"] is True
    assert payload["data_snapshot_manifest"]["freshness_contract_non_fatal"] is True
    print("PASS test_source_context_non_fatal_metadata")


def test_core_candidate_coverage_floor_is_fail_closed(tmp: Path) -> None:
    latest, price = base_fixture(tmp)
    rows = [core_candidate_row(f"T{i:03d}") for i in range(100)]
    rows[0]["mom_12m"] = ""
    rows[1]["mom_12m"] = ""
    write_csv(latest / "scored_latest.csv", rows)
    boundary = dfc.build_payload(args(tmp, latest, price))
    assert boundary["selection_allowed"] is True, boundary["blockers"]
    assert boundary["core_candidate_coverage"]["coverage_ratio"] == 0.98

    rows[2]["mom_12m"] = ""
    write_csv(latest / "scored_latest.csv", rows)
    blocked = dfc.build_payload(args(tmp, latest, price))
    assert blocked["selection_allowed"] is False
    assert blocked["core_candidate_coverage"]["coverage_ratio"] == 0.97
    assert any("core candidate coverage 0.970000 < required 0.980000" in item for item in blocked["blockers"])
    print("PASS test_core_candidate_coverage_floor_is_fail_closed")


def test_core_candidate_identity_and_temporal_contract(tmp: Path) -> None:
    path = tmp / "scored_latest.csv"
    rows = [core_candidate_row(f"T{i:03d}") for i in range(100)]
    expected_hash = dfc.core_candidate_ticker_set_sha256(
        [row["ticker"] for row in rows]
    )
    write_csv(path, rows)
    valid, failures = dfc.core_candidate_coverage_for_path(
        path,
        minimum_ratio=0.98,
        expected_row_count=100,
        expected_valuation_date="2026-06-15",
        decision_time_utc="2026-06-16T01:00:00Z",
        expected_ticker_set_sha256=expected_hash,
    )
    assert not failures, failures
    assert valid["passed"] is True
    assert valid["ticker_set_matches_expected"] is True
    assert valid["source_sha256"] == dfc.sha256_file(path, max_bytes=None)

    rows[0]["ticker"] = "REPLACEMENT"
    write_csv(path, rows)
    substituted, failures = dfc.core_candidate_coverage_for_path(
        path,
        minimum_ratio=0.98,
        expected_row_count=100,
        expected_valuation_date="2026-06-15",
        decision_time_utc="2026-06-16T01:00:00Z",
        expected_ticker_set_sha256=expected_hash,
    )
    assert substituted["passed"] is False
    assert substituted["ticker_set_matches_expected"] is False
    assert any("ticker set" in item for item in failures)

    rows = [core_candidate_row(f"T{i:03d}") for i in range(100)]
    rows[0]["feature_available_from"] = "2026-06-16T01:00:01Z"
    write_csv(path, rows)
    future, failures = dfc.core_candidate_coverage_for_path(
        path,
        minimum_ratio=0.98,
        expected_row_count=100,
        expected_valuation_date="2026-06-15",
        decision_time_utc="2026-06-16T01:00:00Z",
        expected_ticker_set_sha256=expected_hash,
    )
    assert future["coverage_ratio"] == 0.99
    assert future["passed"] is False
    assert any(
        "hard integrity violation in feature_available_from" in item
        for item in failures
    )

    rows = [core_candidate_row(f"T{i:03d}") for i in range(100)]
    rows[0]["px"] = 0.0
    write_csv(path, rows)
    nonpositive_price, failures = dfc.core_candidate_coverage_for_path(
        path,
        minimum_ratio=0.98,
        expected_row_count=100,
        expected_valuation_date="2026-06-15",
        decision_time_utc="2026-06-16T01:00:00Z",
        expected_ticker_set_sha256=expected_hash,
    )
    assert nonpositive_price["coverage_ratio"] == 0.99
    assert nonpositive_price["passed"] is False
    assert any(
        "hard integrity violation in px" in item
        for item in failures
    )

    rows = [core_candidate_row(f"T{i:03d}") for i in range(100)]
    rows[0]["ticker"] = "NAN"
    rows[1]["valuation_price_cutoff_date"] = "2026-06-14"
    rows[2]["feature_available_from"] = "2026-06-16T01:00:01Z"
    write_csv(path, rows)
    invalid, failures = dfc.core_candidate_coverage_for_path(
        path,
        minimum_ratio=0.98,
        expected_row_count=100,
        expected_valuation_date="2026-06-15",
        decision_time_utc="2026-06-16T01:00:00Z",
        expected_ticker_set_sha256=expected_hash,
    )
    assert invalid["passed"] is False
    assert invalid["coverage_ratio"] == 0.97
    assert invalid["invalid_by_column"]["ticker"] == 1
    assert invalid["invalid_by_column"]["valuation_price_cutoff_date"] == 1
    assert invalid["invalid_by_column"]["feature_available_from"] == 1
    print("PASS test_core_candidate_identity_and_temporal_contract")


def test_pre_refresh_core_coverage_can_be_diagnostic(tmp: Path) -> None:
    latest, price = base_fixture(tmp)
    (latest / "scored_latest.csv").unlink()
    payload = dfc.build_payload(
        args(tmp, latest, price, minimum_core_candidate_coverage=0.0)
    )
    assert payload["selection_allowed"] is True, payload["blockers"]
    coverage = payload["core_candidate_coverage"]
    assert coverage["required_for_target_mutation"] is False
    assert coverage["passed"] is False
    print("PASS test_pre_refresh_core_coverage_can_be_diagnostic")


def test_daily_preselection_defers_only_attempt_specific_policy_checks(tmp: Path) -> None:
    latest, price = base_fixture(tmp)
    summary_path = latest / "data_readiness" / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary["ready_for_policy_replay"] = False
    summary["policy_replay_blockers"] = [
        "policy replay requires a completed universe health audit",
        "SEC enriched candidate source/hash contract is not ready",
    ]
    write_json(summary_path, summary)

    strict_replay = dfc.build_payload(args(tmp, latest, price))
    assert strict_replay["selection_allowed"] is False
    assert "data_readiness.ready_for_policy_replay is false" in strict_replay["blockers"]

    preselection = dfc.build_payload(
        args(
            tmp,
            latest,
            price,
            source_context="daily_operating_refresh",
            readiness_gate="exact_packet_preselection",
            minimum_core_candidate_coverage=0.0,
        )
    )
    assert preselection["selection_allowed"] is True, preselection["blockers"]
    assert preselection["promotion_allowed"] is False
    assert any(
        "selection-only gate" in item
        for item in preselection["promotion_blockers"]
    )
    assert preselection["readiness_gate"] == "exact_packet_preselection"
    assert preselection["readiness"]["policy_replay_validation_deferred"] is True
    assert preselection["readiness"]["policy_replay_blockers"] == summary["policy_replay_blockers"]
    assert preselection["data_snapshot_manifest"]["readiness_gate"] == "exact_packet_preselection"
    assert preselection["data_snapshot_manifest"]["source_context"] == "daily_operating_refresh"
    assert any("attempt-specific exact-packet" in item for item in preselection["warnings"])

    wrong_context = dfc.build_payload(
        args(
            tmp,
            latest,
            price,
            readiness_gate="exact_packet_preselection",
            minimum_core_candidate_coverage=0.0,
        )
    )
    assert wrong_context["selection_allowed"] is False
    assert any("requires source_context" in item for item in wrong_context["blockers"])
    print("PASS test_daily_preselection_defers_only_attempt_specific_policy_checks")


def test_main_removes_stale_ready_marker_before_parse_failure(tmp: Path) -> None:
    latest, price = base_fixture(tmp)
    output = tmp / "contract"
    write_json(output / "status.json", {"status": "pass", "selection_allowed": True})
    (latest / "scored_latest.csv").write_bytes(b"\xff")
    parsed = args(tmp, latest, price)
    original_parse_args = dfc.parse_args
    dfc.parse_args = lambda: parsed
    try:
        try:
            dfc.main()
        except UnicodeDecodeError:
            pass
        else:
            raise AssertionError("invalid UTF-8 scored file unexpectedly parsed")
    finally:
        dfc.parse_args = original_parse_args
    assert not (output / "status.json").exists()
    print("PASS test_main_removes_stale_ready_marker_before_parse_failure")


def test_strict_main_returns_nonzero_for_blocked_selection(tmp: Path) -> None:
    latest, price = base_fixture(tmp)
    write_json(
        price / "replay_price_cache_manifest.json",
        {"start": "2018-01-01", "end": "2026-05-01"},
    )
    parsed = args(tmp, latest, price, strict_selection=True)
    original_parse_args = dfc.parse_args
    dfc.parse_args = lambda: parsed
    try:
        assert dfc.main() == 2
    finally:
        dfc.parse_args = original_parse_args
    status = json.loads((Path(parsed.output_dir) / "status.json").read_text(encoding="utf-8"))
    assert status["selection_allowed"] is False
    print("PASS test_strict_main_returns_nonzero_for_blocked_selection")


def test_mutation_snapshot_stream_hashes_files_above_diagnostic_limit(tmp: Path) -> None:
    large = tmp / "candidate_replay_book.csv"
    with large.open("wb") as handle:
        handle.seek(50_000_000)
        handle.write(b"x")
    diagnostic = dfc.path_stats(large)
    mutation_bound = dfc.path_stats(large, hash_max_bytes=None)
    assert diagnostic["bytes"] == 50_000_001
    assert diagnostic["sha256"] == ""
    assert len(mutation_bound["sha256"]) == 64
    print("PASS test_mutation_snapshot_stream_hashes_files_above_diagnostic_limit")


def test_main_writes_contract_files(tmp: Path) -> None:
    latest, price = base_fixture(tmp)
    parsed = args(tmp, latest, price)
    payload = dfc.build_payload(parsed)
    out = Path(parsed.output_dir)
    dfc.write_json(out / "status.json", {k: v for k, v in payload.items() if k != "data_snapshot_manifest"})
    dfc.write_json(out / "data_watermarks.json", {"schema_version": "data-watermarks-v1", "watermarks": payload["watermarks"]})
    dfc.write_json(out / "data_snapshot_manifest.json", payload["data_snapshot_manifest"])
    (out / "report.md").write_text(dfc.render_report(payload), encoding="utf-8")
    for name in ["status.json", "data_watermarks.json", "data_snapshot_manifest.json", "report.md"]:
        assert (out / name).exists(), name
    print("PASS test_main_writes_contract_files")


BOARD_NOW = "2026-12-05T06:00:00+00:00"  # Saturday; latest completed session 2026-12-04


def write_price_file(path: Path, last: str) -> None:
    import pandas as pd

    path.parent.mkdir(parents=True, exist_ok=True)
    index = pd.bdate_range(end=last, periods=30, name="Date")
    pd.DataFrame({"Close": range(len(index)), "Adj Close": range(len(index))}, index=index).to_parquet(path)


def write_macro_file(path: Path, last: str, freq: str = "B") -> None:
    import pandas as pd

    path.parent.mkdir(parents=True, exist_ok=True)
    dates = pd.date_range(end=last, periods=20, freq=freq)
    frame = pd.DataFrame({"date": dates, "value": [1.0] * len(dates)})
    frame.loc[len(frame)] = [pd.Timestamp(last) + pd.Timedelta(days=1), float("nan")]  # FRED "." row
    frame.to_parquet(path, index=False)


def board_fixture(tmp: Path, *, common_end: str = "2026-07-02", bbb_last: str = "2026-07-02") -> dict:
    dfc.REPO_ROOT = tmp
    price = tmp / "cache_prices"
    write_price_file(price / dfc.price_cache_file_name("AAA"), "2026-12-04")
    write_price_file(price / dfc.price_cache_file_name("BBB"), bbb_last)
    write_json(
        price / "replay_price_cache_manifest.json",
        {
            "start": "2016-01-04",
            "end": "2026-12-04",
            "common_coverage_end": common_end,
            "cache_files": {
                "AAA": {"file": dfc.price_cache_file_name("AAA")},
                "BBB": {"file": dfc.price_cache_file_name("BBB")},
            },
        },
    )
    write_csv(tmp / "universe.csv", [{"ticker": "AAA"}, {"ticker": "BBB"}, {"ticker": "CCC"}])
    write_macro_file(tmp / "cache_macro" / "fred_vix_VIXCLS.parquet", "2026-12-03")
    write_macro_file(tmp / "cache_macro" / "fred_m2_M2SL.parquet", "2026-04-01", freq="MS")
    write_json(tmp / "data_pit" / "macro" / "latest.json", {"asof_date": "2026-12-04"})
    estimates = tmp / "data_pit" / "events" / "earnings_estimates"
    estimates.mkdir(parents=True, exist_ok=True)
    import pandas as pd

    pd.DataFrame({"ticker": ["AAA", "BBB"], "has_forward_estimate": [1, 0]}).to_parquet(
        estimates / "estimates_20261003.parquet", index=False
    )
    workflows = tmp / "workflows"
    workflows.mkdir(parents=True, exist_ok=True)
    (workflows / "daily_job.yml").write_text(
        "on:\n  schedule:\n    - cron: '30 0 * * 2-6'\n", encoding="utf-8"
    )
    (workflows / "broken_job.yml").write_text(
        "on:\n  schedule:\n    - cron: '35 0 * * 2-6'\n", encoding="utf-8"
    )
    (workflows / "manual_only.yml").write_text("on:\n  workflow_dispatch:\n", encoding="utf-8")
    runs = tmp / "workflow_runs.jsonl"
    runs.write_text(
        json.dumps({"workflow": "daily_job.yml", "last_success": {"id": 1, "created_at": "2026-12-05T00:31:00Z"},
                    "latest": {"id": 1, "conclusion": "success"}}) + "\n"
        + json.dumps({"workflow": "broken_job.yml", "last_success": {"id": 2, "created_at": "2026-10-03T00:40:00Z"},
                      "latest": {"id": 3, "conclusion": "failure"}}) + "\n",
        encoding="utf-8",
    )
    return {
        "roots": [tmp],
        "price_cache": price,
        "now": dfc.parse_dt(BOARD_NOW),
        "universe_csv": tmp / "universe.csv",
        "workflow_dir": workflows,
        "workflow_runs": runs,
    }


def board_items(board: dict) -> dict:
    return {row["item"]: row for row in board["items"]}


def test_board_distinguishes_run_conclusion_from_workflow_evidence(tmp: Path) -> None:
    workflow_dir = tmp / "workflows"
    workflow_dir.mkdir()
    inputs = {
        "daily_operating_selection_refresh.yml": (
            "refresh", "Check latest NYSE close", "SKIPPED_STALE",
            {"schema_version": "daily-market-session-gate-v1", "ready": False,
             "status": "SKIP_STALE_SESSION", "session_date": "2026-11-30"}),
        "run287_daily_research_monitor.yml": (
            "monitor", "Collect read-only daily research evidence", "ATTENTION",
            {"status": "ATTENTION_REQUIRED", "expected_us_session": "2026-12-04", "alerts": ["test_alert"]}),
        "etf_holdings_monthly_refresh.yml": (
            "etf_holdings_monthly", "Build ETF N-PORT historical PIT series", "HOLLOW_SUCCESS",
            "[nport] universe etfs=16  offline=False\n[nport] history rows=0  etfs=0"),
        "free_data_daily_update.yml": (
            "daily_update", "Run free data daily validation", "BLOCKED",
            '***\n  "status": "blocked",\n  "reason": "target_fill_coverage_incomplete",\n  "metric_mode": "DO_NOT_USE",'),
        "layer4_monthly_swap.yml": (
            "layer4_swap", "Record disabled Layer 4 status", "DISABLED",
            {"status": "DISABLED", "reason": "RS_ONLY_SWAP_DISABLED", "execution_completed": False}),
        "unsupported.yml": (None, None, "UNKNOWN", None),
        "recent_failure.yml": (None, None, "FAILED", None),
    }
    head = "1" * 40
    api = {}
    records = []
    now = dfc.parse_dt("2026-12-07T00:00:00Z")
    for run_id, (name, (job, step, _, output)) in enumerate(inputs.items(), 1):
        (workflow_dir / name).write_text("on:\n  schedule:\n    - cron: '30 0 * * 2-6'\n", encoding="utf-8")
        records.append({"workflow": name, "last_success": {"id": run_id, "created_at": "2026-12-06T01:00:00Z"},
                        "latest": {"id": run_id, "run_attempt": 1, "head_sha": head, "status": "completed",
                                   "conclusion": "failure" if name == "recent_failure.yml" else "success"}})
        if job is None:
            continue
        job_id = run_id + 10
        api[f"actions/runs/{run_id}/attempts/1/jobs?per_page=100"] = json.dumps({"total_count": 1, "jobs": [{
            "id": job_id, "name": job, "run_id": run_id, "run_attempt": 1, "head_sha": head,
            "status": "completed", "steps": [{"name": step, "number": 2, "conclusion": "success",
                                               "started_at": "2026-12-06T01:10:00Z",
                                               "completed_at": "2026-12-06T01:12:00Z"}],
        }]}).encode()
        body = output if isinstance(output, str) else json.dumps(output, indent=2)
        command = dfc.WORKFLOW_EVIDENCE_STEPS[name][3]
        command_group = (f"2026-12-06T01:10:00.100Z ##[group]Run fixture\n"
                         f"2026-12-06T01:10:00.101Z {command}\n"
                         "2026-12-06T01:10:00.102Z ##[endgroup]\n")
        api[f"actions/jobs/{job_id}/logs"] = (command_group + "\n".join(
            f"2026-12-06T01:11:00.1234567Z {line}" for line in body.splitlines()) + "\n").encode()

    path = tmp / "runs.json"
    write_json(path, records)

    def fetch(repository, endpoint, *, limit):
        assert repository == "wscha231/r1000-quant-engine"
        return api[endpoint]

    with patch.object(dfc, "github_workflow_bytes", side_effect=fetch):
        rows = dfc.workflow_rows(workflow_dir, path, now, repository="wscha231/r1000-quant-engine")
        by_name = {row["owner_workflow"]: row for row in rows}
        assert {name: row["effective_status"] for name, row in by_name.items()} == {
            name: status for name, (_, _, status, _) in inputs.items()}
        assert by_name["recent_failure.yml"]["status"] == "OK", "legacy schedule classification is still reported"
        etf = by_name["etf_holdings_monthly_refresh.yml"]["detail"]["execution_evidence"]
        assert etf["row_count"] == etf["etf_count"] == 0
        assert etf["expected_etf_count"] == 16
        assert etf["run_id"] == 3 and etf["job_id"] == 13 and len(etf["log_sha256"]) == 64
        report = dfc.render_board_markdown({"items": rows})
        assert "effective status" in report and "HOLLOW_SUCCESS" in report

        etf_path = "actions/runs/3/attempts/1/jobs?per_page=100"
        etf_job = json.loads(api[etf_path])
        etf_job["jobs"][0]["steps"].append({"name": "Upload ETF holdings artifact", "number": 3,
                                           "started_at": "2026-12-06T01:12:00Z",
                                           "completed_at": "2026-12-06T01:13:00Z", "conclusion": "success"})
        api[etf_path] = json.dumps(etf_job).encode()
        group = b"\n".join(api["actions/jobs/13/logs"].splitlines()[:3]) + b"\n"
        following = b"2026-12-06T01:12:00.125Z ##[group]Run actions/upload-artifact@v4\n"
        invalid_logs = {
            "next_step": group + following + b"2026-12-06T01:12:00.250Z [nport] history rows=0  etfs=0\n",
            "missing_next_boundary": group + b"2026-12-06T01:12:00.250Z [nport] history rows=0  etfs=0\n",
            "conflicting_denominator": (
                group + b"2026-12-06T01:11:00.000Z [nport] universe etfs=16  offline=False\n"
                b"2026-12-06T01:11:00.001Z [nport] universe etfs=12  offline=False\n"
                b"2026-12-06T01:11:00.002Z [nport] history rows=0  etfs=0\n"
                + following
            ),
        }
        false_positives = []
        for case, raw in invalid_logs.items():
            api["actions/jobs/13/logs"] = raw
            actual, _ = dfc.workflow_effective_status("etf_holdings_monthly_refresh.yml", records[2]["latest"],
                                                       now, "wscha231/r1000-quant-engine")
            if actual != "UNKNOWN":
                false_positives.append((case, actual))
        assert not false_positives, false_positives
        api["actions/jobs/13/logs"] = (group + b"2026-12-06T01:11:00.000Z [nport] universe etfs=16  offline=False\n"
                                    b"2026-12-06T01:12:00.100Z [nport] history rows=0  etfs=0\n" + following)
        status, _ = dfc.workflow_effective_status("etf_holdings_monthly_refresh.yml", records[2]["latest"],
                                                   now, "wscha231/r1000-quant-engine")
        assert status == "HOLLOW_SUCCESS", "the actual output precedes the next group within the same second"

        etf_job["jobs"][0]["steps"][-1]["started_at"] = None
        api[etf_path] = json.dumps(etf_job).encode()
        api["actions/jobs/13/logs"] = group + b"2026-12-06T01:12:00.250Z [nport] history rows=0  etfs=0\n"
        status, _ = dfc.workflow_effective_status("etf_holdings_monthly_refresh.yml", records[2]["latest"],
                                                   now, "wscha231/r1000-quant-engine")
        assert status == "UNKNOWN", "a completed following step with no start clock leaves the boundary unresolved"

        # A different attempt or evidence outside the selected step can't be reused.
        api["actions/jobs/13/logs"] = b"2026-12-06T01:13:00.0000000Z [nport] history rows=0  etfs=0\n"
        api["actions/runs/2/attempts/1/jobs?per_page=100"] = api[
            "actions/runs/2/attempts/1/jobs?per_page=100"].replace(b'"run_attempt": 1', b'"run_attempt": 2')
        rows = dfc.workflow_rows(workflow_dir, path, now, repository="wscha231/r1000-quant-engine")
        by_name = {row["owner_workflow"]: row for row in rows}
        for name in ("etf_holdings_monthly_refresh.yml", "run287_daily_research_monitor.yml"):
            assert by_name[name]["effective_status"] == "UNKNOWN"
    print("PASS test_board_distinguishes_run_conclusion_from_workflow_evidence")


def test_board_marks_stale_fixture_feeds(tmp: Path) -> None:
    board = dfc.build_freshness_board(**board_fixture(tmp))
    items = board_items(board)
    assert board["latest_completed_session"] == "2026-12-04", board["latest_completed_session"]
    assert board["changes_selection_gate"] is False
    manifest = items["prices/replay_manifest"]
    assert manifest["status"] == "STALE", manifest
    assert manifest["last_value_date"] == "2026-07-02"
    assert manifest["detail"]["manifest_end"] == "2026-12-04"
    assert manifest["detail"]["tickers_behind_sample"] == ["BBB"], manifest["detail"]
    universe = items["prices/universe_cache"]
    assert universe["status"] == "STALE", universe
    assert universe["detail"]["stale_tickers"] == 2 and universe["detail"]["missing_files"] == 1
    assert universe["detail"]["missing_latest_session_bar"] == 2, universe["detail"]
    assert set(universe["detail"]["stale_sample"]) == {"BBB", "CCC"}
    assert items["cache_macro/fred_vix_VIXCLS"]["status"] == "OK"
    assert items["cache_macro/fred_vix_VIXCLS"]["last_value_date"] == "2026-12-03", "NaN rows are not observations"
    assert items["cache_macro/fred_m2_M2SL"]["status"] == "STALE"
    assert items["cache_macro/fred_dgs3mo_DGS3MO"]["status"] == "MISSING"
    assert items["cache_macro/cnn_fear_greed"]["status"] == "MISSING"
    assert items["daily_macro_snapshot"]["status"] == "OK"
    estimates = items["earnings_estimate_snapshots"]
    assert estimates["status"] == "STALE" and estimates["last_value_date"] == "2026-10-03", estimates
    assert estimates["detail"]["coverage"]["universe_coverage_ratio"] == round(1 / 3, 6)
    assert items["fiscal_series"]["status"] == "MISSING"
    assert items["earnings_dates_8k"]["status"] == "MISSING"
    assert items["long_history_lake"]["status"] == "UNKNOWN"
    assert items["a4_primary_sources"]["status"] == "UNKNOWN"
    assert items["job/daily_job.yml"]["status"] == "OK", items["job/daily_job.yml"]
    assert items["job/broken_job.yml"]["status"] == "FAILED", items["job/broken_job.yml"]
    assert "job/manual_only.yml" not in items
    markdown = dfc.render_board_markdown(board)
    assert "| item | last value date |" in markdown and "STALE" in markdown
    print("PASS test_board_marks_stale_fixture_feeds")


def test_board_fresh_prices_are_ok(tmp: Path) -> None:
    fixture = board_fixture(tmp, common_end="2026-12-04", bbb_last="2026-12-04")
    write_price_file(fixture["price_cache"] / dfc.price_cache_file_name("CCC"), "2026-12-04")
    items = board_items(dfc.build_freshness_board(**fixture))
    assert items["prices/replay_manifest"]["status"] == "OK", items["prices/replay_manifest"]
    assert items["prices/universe_cache"]["status"] == "OK", items["prices/universe_cache"]
    assert items["prices/universe_cache"]["detail"]["missing_latest_session_bar"] == 0
    print("PASS test_board_fresh_prices_are_ok")


def test_board_manifest_without_common_end_fails_closed(tmp: Path) -> None:
    fixture = board_fixture(tmp, common_end="")
    items = board_items(dfc.build_freshness_board(**fixture))
    assert items["prices/replay_manifest"]["status"] == "FAILED", items["prices/replay_manifest"]
    manifest = json.loads((fixture["price_cache"] / "replay_price_cache_manifest.json").read_text())
    manifest.pop("common_coverage_end")
    write_json(fixture["price_cache"] / "replay_price_cache_manifest.json", manifest)
    items = board_items(dfc.build_freshness_board(**fixture))
    assert items["prices/replay_manifest"]["status"] == "UNKNOWN", items["prices/replay_manifest"]
    print("PASS test_board_manifest_without_common_end_fails_closed")


def test_board_future_price_dates_fail_closed(tmp: Path) -> None:
    fixture = board_fixture(tmp, common_end="2026-12-04", bbb_last="2026-12-04")
    cache = fixture["price_cache"]
    write_price_file(cache / dfc.price_cache_file_name("CCC"), "2026-12-04")
    sessions = [dfc.parse_date("2026-12-03"), dfc.parse_date("2026-12-04")]
    manifest_path = cache / "replay_price_cache_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    for key in ("end", "common_coverage_end"):
        write_json(manifest_path, {**manifest, key: "2026-12-07"})
        row = dfc.price_manifest_row(cache, sessions, 1)
        assert row["status"] == "FAILED", (key, row)
        assert key in row["detail"]["future_manifest_fields"], row
    write_json(manifest_path, manifest)
    write_price_file(cache / dfc.price_cache_file_name("BBB"), "2026-12-07")
    row = dfc.price_manifest_row(cache, sessions, 1)
    assert row["status"] == "FAILED", row
    assert row["detail"]["future_tickers_sample"] == ["BBB"], row
    for universe in (fixture["universe_csv"], None):
        row = dfc.price_universe_row(cache, sessions, universe_csv=universe,
                                     max_lag=1, max_stale_ratio=1.0)
        assert row["status"] == "FAILED", row
        assert row["detail"]["future_tickers"] == 1, row
        assert row["detail"]["reason"] == "price_date_after_latest_completed_session", row
    print("PASS test_board_future_price_dates_fail_closed")


def test_board_common_coverage_requires_a_consistent_end(tmp: Path) -> None:
    fixture = board_fixture(tmp, common_end="2026-12-04", bbb_last="2026-12-04")
    cache = fixture["price_cache"]
    sessions = [dfc.parse_date("2026-12-03"), dfc.parse_date("2026-12-04")]
    manifest_path = cache / "replay_price_cache_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    assert dfc.price_manifest_row(cache, sessions, 1)["status"] == "OK"
    legacy = {key: value for key, value in manifest.items() if key != "common_coverage_end"}
    write_json(manifest_path, legacy)
    assert dfc.price_manifest_row(cache, sessions, 1)["status"] == "UNKNOWN"
    cases = [{key: value for key, value in manifest.items() if key != "end"}]
    cases.extend({**manifest, "end": value} for value in (None, "", "not-a-date", "2020-12-04"))
    for candidate in cases:
        write_json(manifest_path, candidate)
        row = dfc.price_manifest_row(cache, sessions, 1)
        assert row["status"] == "FAILED", (candidate, row)
        expected = ("common_coverage_end_exceeds_end" if candidate.get("end") == "2020-12-04"
                    else "manifest_end_missing_or_invalid")
        assert row["detail"]["reason"] == expected, (candidate, row)
    print("PASS test_board_common_coverage_requires_a_consistent_end")


def test_board_prices_without_completed_sessions_are_unknown(tmp: Path) -> None:
    fixture = board_fixture(tmp, common_end="2026-12-04", bbb_last="2026-12-04")
    cache = fixture["price_cache"]
    write_price_file(cache / dfc.price_cache_file_name("CCC"), "2026-12-04")
    assert dfc.price_manifest_row(cache, [], 1)["status"] == "UNKNOWN"
    for universe in (fixture["universe_csv"], None):
        row = dfc.price_universe_row(cache, [], universe_csv=universe,
                                     max_lag=1, max_stale_ratio=0.02)
        assert row["status"] == "UNKNOWN", row
    print("PASS test_board_prices_without_completed_sessions_are_unknown")


def test_board_calendar_failure_cannot_admit_a_holiday_price(tmp: Path) -> None:
    from unittest.mock import patch

    fixture = board_fixture(tmp, common_end="2026-07-03", bbb_last="2026-07-03")
    fixture["now"] = dfc.parse_dt("2026-07-03T22:00:00+00:00")
    for ticker in ("AAA", "BBB", "CCC"):
        write_price_file(fixture["price_cache"] / dfc.price_cache_file_name(ticker), "2026-07-03")
    manifest_path = fixture["price_cache"] / "replay_price_cache_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    write_json(manifest_path, {**manifest, "end": "2026-07-03"})

    actual = dfc.build_freshness_board(**fixture)
    assert actual["latest_completed_session"] == "2026-07-02", actual
    for name in ("prices/replay_manifest", "prices/universe_cache"):
        assert board_items(actual)[name]["status"] == "FAILED", actual

    parsed = type("Args", (), {
        "price_cache": str(fixture["price_cache"]),
        "board_output": str(tmp / "reports" / "data_freshness.json"),
        "board_only": True,
        "board_root": [str(tmp)],
        "board_now": fixture["now"].isoformat(),
        "board_universe_csv": str(fixture["universe_csv"]),
        "board_workflow_dir": str(fixture["workflow_dir"]),
        "board_workflow_runs": str(fixture["workflow_runs"]),
        "board_long_history_quality": "",
        "board_max_price_lag_sessions": 1,
        "board_max_price_stale_ratio": 0.02,
        "list_scheduled_workflows": False,
    })()
    with patch("pandas_market_calendars.get_calendar", side_effect=RuntimeError("calendar unavailable")):
        with patch.object(dfc, "parse_args", return_value=parsed):
            assert dfc.main() == 0
    board = json.loads((tmp / "reports" / "data_freshness.json").read_text(encoding="utf-8"))
    assert board["calendar"] == "UNAVAILABLE", board
    assert board["latest_completed_session"] == "", board
    for name in ("prices/replay_manifest", "prices/universe_cache"):
        assert board_items(board)[name]["status"] == "UNKNOWN", board
    assert "job/broken_job.yml" in board_items(board)
    assert board["changes_selection_gate"] is False
    assert (tmp / "reports" / "data_freshness.md").exists()
    assert not (tmp / "contract" / "status.json").exists()
    print("PASS test_board_calendar_failure_cannot_admit_a_holiday_price")


def test_board_without_universe_judges_median_file(tmp: Path) -> None:
    fixture = board_fixture(tmp)
    fixture["universe_csv"] = None
    items = board_items(dfc.build_freshness_board(**fixture))
    universe = items["prices/universe_cache"]
    assert universe["basis"].startswith("all price files"), universe
    assert universe["status"] == "STALE", universe  # median of {12-04, 07-02} is the older file
    print("PASS test_board_without_universe_judges_median_file")


def test_board_only_main_never_blocks(tmp: Path) -> None:
    fixture = board_fixture(tmp)
    parsed = type("Args", (), {
        "price_cache": str(fixture["price_cache"]),
        "board_output": str(tmp / "reports" / "data_freshness.json"),
        "board_only": True,
        "board_root": [str(tmp)],
        "board_now": BOARD_NOW,
        "board_universe_csv": str(tmp / "universe.csv"),
        "board_workflow_dir": str(fixture["workflow_dir"]),
        "board_workflow_runs": str(fixture["workflow_runs"]),
        "board_long_history_quality": "",
        "board_max_price_lag_sessions": 1,
        "board_max_price_stale_ratio": 0.02,
        "list_scheduled_workflows": False,
    })()
    original_parse_args = dfc.parse_args
    dfc.parse_args = lambda: parsed
    try:
        assert dfc.main() == 0
    finally:
        dfc.parse_args = original_parse_args
    board = json.loads((tmp / "reports" / "data_freshness.json").read_text(encoding="utf-8"))
    assert board["schema_version"] == "data-freshness-board-v1"
    assert board["status_counts"]["STALE"] >= 3, board["status_counts"]
    assert (tmp / "reports" / "data_freshness.md").exists()
    assert not (tmp / "contract" / "status.json").exists(), "board-only must not write a gate status"
    print("PASS test_board_only_main_never_blocks")


def test_long_history_quality_rows(tmp: Path) -> None:
    quality = tmp / "quality.json"
    write_json(quality, {"macro_coverage": {
        "alfred/UNRATE": {"status": "COLLECTED", "latest": "2026-10-01"},
        "alfred/WALCL": {"status": "BLOCKED", "latest": "2026-09-30"},
        "current/UNRATE": {"status": "COLLECTED", "latest": "2026-11-01"},
    }})
    rows = {row["item"]: row for row in dfc.long_history_rows(quality, dfc.parse_date("2026-12-05"))}
    assert rows["long_history/alfred/UNRATE"]["status"] == "OK", rows
    assert rows["long_history/alfred/WALCL"]["status"] == "FAILED", rows
    assert "long_history/current/UNRATE" not in rows
    print("PASS test_long_history_quality_rows")


def test_schedule_limits_follow_cron_gaps(tmp: Path) -> None:
    today = dfc.parse_date("2026-12-06")
    assert dfc.schedule_limit_days(["30 0 * * 2-6"], today) == 5
    assert dfc.schedule_limit_days(["55 23 1 * *"], today) == 33
    # Daily on Tue-Sat but only outside 13F months: one month gap, not a quarter.
    assert dfc.schedule_limit_days(["20 0 * 1,3,4,6,7,9,10,12 2-6"], today) == 35
    print("PASS test_schedule_limits_follow_cron_gaps")


def test_board_mirrors_engine_macro_and_price_names(tmp: Path) -> None:
    import ast
    import hashlib

    config = ast.parse((REPO / "r1000_config.py").read_text(encoding="utf-8"))
    engine_series = None
    for node in config.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "MACRO_FRED_SERIES" for t in node.targets):
            engine_series = ast.literal_eval(node.value)
    assert engine_series, "MACRO_FRED_SERIES not found"
    board_series = {name: series for name, series, _freq in dfc.CACHE_MACRO_FRED_SERIES}
    assert board_series == engine_series, sorted(set(board_series.items()) ^ set(engine_series.items()))
    helpers = ast.parse((REPO / "r1000_helpers.py").read_text(encoding="utf-8"))
    function = next(n for n in helpers.body if isinstance(n, ast.FunctionDef) and n.name == "px_cache_name")
    namespace: dict = {"hashlib": hashlib}
    exec(compile(ast.Module(body=[function], type_ignores=[]), "r1000_helpers", "exec"), namespace)
    for ticker in ("AAA", "BRK.B", "GOOG"):
        assert namespace["px_cache_name"](ticker) == dfc.price_cache_file_name(ticker)
    print("PASS test_board_mirrors_engine_macro_and_price_names")


def test_gate_warns_but_does_not_block_on_stale_common_coverage(tmp: Path) -> None:
    latest, price = base_fixture(tmp)
    manifest = json.loads((price / "replay_price_cache_manifest.json").read_text(encoding="utf-8"))
    manifest["common_coverage_end"] = "2026-05-01"
    write_json(price / "replay_price_cache_manifest.json", manifest)
    payload = dfc.build_payload(args(tmp, latest, price))
    assert payload["selection_allowed"] is True, payload["blockers"]
    assert any("common_coverage_end is stale" in w for w in payload["warnings"]), payload["warnings"]
    assert payload["price_common_coverage"]["common_coverage_end"] == "2026-05-01"
    assert payload["price_common_coverage"]["gate_judged_by"] == "end"
    print("PASS test_gate_warns_but_does_not_block_on_stale_common_coverage")


def test_board_remote_listing_and_price_file_list(tmp: Path) -> None:
    fixture = board_fixture(tmp)
    listing = tmp / "remote_mtimes.json"
    write_json(listing, {"data_raw/free/sec/companyfacts.zip": "2026-06-16", "data_pit/fiscal": "2026-12-04"})
    items = board_items(dfc.build_freshness_board(**fixture, remote_mtimes=listing))
    assert items["sec_companyfacts"]["status"] == "STALE", items["sec_companyfacts"]
    assert items["sec_companyfacts"]["basis"] == "Drive modification time (proxy)"
    assert items["sec_companyfacts"]["path"] == "drive:data_raw/free/sec/companyfacts.zip"
    assert items["fiscal_series"]["status"] == "OK", items["fiscal_series"]
    assert items["form4_transactions"]["status"] == "MISSING", "content feeds are never judged by a listing"
    assert "latest run failure" in items["job/broken_job.yml"]["basis"], items["job/broken_job.yml"]
    names = dfc.board_price_files(fixture["price_cache"], fixture["universe_csv"])
    assert names[0] == "replay_price_cache_manifest.json"
    assert names.count(dfc.price_cache_file_name("AAA")) == 1, "manifest and universe tickers are listed once"
    assert dfc.price_cache_file_name("CCC") in names
    print("PASS test_board_remote_listing_and_price_file_list")


def main() -> int:
    failed = 0
    tests = [
        test_healthy_core_allows_selection,
        test_stale_price_blocks_selection,
        test_future_available_from_blocks_selection,
        test_latest_run_price_manifest_fallback,
        test_noncurrent_operating_book_blocks_when_required,
        test_source_context_non_fatal_metadata,
        test_core_candidate_coverage_floor_is_fail_closed,
        test_core_candidate_identity_and_temporal_contract,
        test_pre_refresh_core_coverage_can_be_diagnostic,
        test_daily_preselection_defers_only_attempt_specific_policy_checks,
        test_main_removes_stale_ready_marker_before_parse_failure,
        test_strict_main_returns_nonzero_for_blocked_selection,
        test_mutation_snapshot_stream_hashes_files_above_diagnostic_limit,
        test_main_writes_contract_files,
        test_board_distinguishes_run_conclusion_from_workflow_evidence,
        test_board_marks_stale_fixture_feeds,
        test_board_fresh_prices_are_ok,
        test_board_manifest_without_common_end_fails_closed,
        test_board_future_price_dates_fail_closed,
        test_board_common_coverage_requires_a_consistent_end,
        test_board_prices_without_completed_sessions_are_unknown,
        test_board_calendar_failure_cannot_admit_a_holiday_price,
        test_board_without_universe_judges_median_file,
        test_board_only_main_never_blocks,
        test_long_history_quality_rows,
        test_schedule_limits_follow_cron_gaps,
        test_board_mirrors_engine_macro_and_price_names,
        test_gate_warns_but_does_not_block_on_stale_common_coverage,
        test_board_remote_listing_and_price_file_list,
    ]
    tmp = Path(tempfile.mkdtemp())
    for test in tests:
        case = tmp / test.__name__
        case.mkdir(parents=True, exist_ok=True)
        try:
            test(case)
        except AssertionError as exc:
            print(f"FAIL {test.__name__}: {exc}")
            failed += 1
        except Exception as exc:
            print(f"ERROR {test.__name__}: {exc!r}")
            failed += 1
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    # Keep legacy input regression coverage inside the already registered
    # freshness smoke. Do not change the frozen Tier-1 publication registry.
    import unittest
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    suite = unittest.TestSuite(
        unittest.defaultTestLoader.loadTestsFromName(name)
        for name in ('test_unified_bridge_integrity', 'test_legacy_input_integrity')
    )
    result = unittest.TextTestRunner().run(suite)
    return 1 if failed or not result.wasSuccessful() or result.testsRun == 0 else 0


if __name__ == "__main__":
    sys.exit(main())
