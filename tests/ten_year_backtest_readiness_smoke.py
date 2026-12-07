from __future__ import annotations

import json
import sys
import tempfile
from argparse import Namespace
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.check_10y_backtest_readiness import build_dispatch_payloads, build_payload, run


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def write_target_book(path: Path, start: str, end: str) -> None:
    dates = pd.date_range(start, end, freq="MS")
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(
        [{"rebalance_date": dt.date().isoformat(), "ticker": "AAA", "weight": 1.0} for dt in dates]
    ).to_csv(path, index=False)


def args(root: Path, *, min_years: float = 9.8, output_name: str = "ten_year_backtest_readiness") -> Namespace:
    return Namespace(
        latest_run=str(root / "latest"),
        coverage=str(root / "data_pit" / "free" / "coverage_audit.json"),
        manifest=str(root / "manifests" / "free_data" / "latest_manifest.json"),
        price_cache=str(root / "cache_prices"),
        price_manifest=str(root / "data_raw" / "free" / "prices" / "replay_price_cache_manifest.json"),
        min_years=min_years,
        output_dir=str(root / "outputs" / output_name),
        ref="codex/self-sustaining-loop-20260615",
        repo="wscha231/r1000-quant-engine",
    )


def test_ten_year_readiness_distinguishes_proxy_from_official() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        latest = root / "latest"
        write_target_book(latest / "reports" / "main_monthly_weights.csv", "2019-05-01", "2026-05-01")
        write_target_book(latest / "reports" / "concentrated_strategy_holdings.csv", "2019-05-01", "2026-05-01")
        write_json(
            latest / "broker_replay" / "main" / "metrics.json",
            {"status": "completed", "start_date": "2019-05-01", "end_date": "2026-05-08", "cagr": 0.2},
        )
        write_json(
            latest / "broker_replay" / "concentrated" / "metrics.json",
            {"status": "completed", "start_date": "2019-05-01", "end_date": "2026-05-08", "cagr": 0.3},
        )
        write_json(
            root / "data_pit" / "free" / "coverage_audit.json",
            {
                "readiness": "ready_for_proxy_replay",
                "pit_label": "pit_proxy_universe",
                "sources": {
                    "prices": {
                        "cache_data_file_count": 514,
                        "required_target_book_ticker_count": 386,
                    },
                    "sec_companyfacts": {"status": "missing"},
                },
                "known_gaps": ["historical Russell 1000 membership is not proven PIT-safe in the free tier"],
            },
        )
        write_json(root / "manifests" / "free_data" / "latest_manifest.json", {"generated_at_utc": "2026-05-10T00:00:00Z"})
        write_json(
            root / "data_raw" / "free" / "prices" / "replay_price_cache_manifest.json",
            {"start": "2016-01-01", "end": "2026-05-12", "book_ticker_count": 386, "ticker_count": 514},
        )
        payload = run(args(root))
        assert payload["status"] == "proxy_10y_price_ready"
        assert payload["window_slug"] == "ten_year"
        assert payload["proxy_price_ready"] is True
        assert payload["proxy_10y_price_ready"] is True
        assert payload["official_10y_ready"] is False
        assert any("monthly target books" in item for item in payload["blockers"])
        dispatches = payload["workflow_dispatch_payloads"]
        assert [row["plan_id"] for row in dispatches] == ["full_rebuild_ten_year_official_window"]
        assert dispatches[0]["workflow_id"] == "full_rebuild_manual.yml"
        assert dispatches[0]["depends_on_plan_ids"] == []
        assert dispatches[0]["inputs"]["backtest_years"] == "10"
        assert dispatches[0]["inputs"]["portfolio_policy"] == "alphaops_vnext_production"
        plan = payload["data_extension_plan"]
        assert plan["window_label"] == "10-year"
        assert plan["hard_blocker_count"] >= 3
        assert "main_target_book_window" in plan["hard_blockers"]
        assert "pit_universe_label" in plan["hard_blockers"]
        assert (root / "outputs" / "ten_year_backtest_readiness" / "data_extension_plan.json").exists()
        assert (root / "outputs" / "ten_year_backtest_readiness" / "data_extension_tasks.csv").exists()


def test_ten_year_readiness_can_pass_official_gate() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        latest = root / "latest"
        write_target_book(latest / "reports" / "main_monthly_weights.csv", "2016-01-01", "2026-05-01")
        write_target_book(latest / "reports" / "concentrated_strategy_holdings.csv", "2016-01-01", "2026-05-01")
        for portfolio in ["main", "concentrated"]:
            write_json(
                latest / "broker_replay" / portfolio / "metrics.json",
                {
                    "status": "completed",
                    "start_date": "2016-01-01",
                    "end_date": "2026-05-08",
                    "cagr": 0.3,
                    "valid_for_production": True,
                },
            )
        write_json(
            root / "data_pit" / "free" / "coverage_audit.json",
            {
                "readiness": "ready_for_proxy_replay",
                "pit_label": "pit_safe",
                "sources": {
                    "prices": {
                        "cache_data_file_count": 386,
                        "required_target_book_ticker_count": 386,
                    },
                    "sec_companyfacts": {"status": "available"},
                },
                "known_gaps": [],
            },
        )
        write_json(root / "manifests" / "free_data" / "latest_manifest.json", {"generated_at_utc": "2026-05-10T00:00:00Z"})
        write_json(
            root / "data_raw" / "free" / "prices" / "replay_price_cache_manifest.json",
            {"start": "2016-01-01", "end": "2026-05-12", "book_ticker_count": 386, "ticker_count": 386},
        )
        payload = run(args(root))
        assert payload["status"] == "official_10y_ready"
        assert payload["official_window_ready"] is True
        assert payload["workflow_dispatch_payload_count"] == 0
        assert payload["broker_replay"]["window_ready"] is True
        assert payload["data_extension_plan"]["hard_blocker_count"] == 0
        assert (root / "outputs" / "ten_year_backtest_readiness" / "summary.json").exists()
        assert (root / "outputs" / "ten_year_backtest_readiness" / "report.md").exists()
        assert (root / "outputs" / "ten_year_backtest_readiness" / "data_extension_plan.md").exists()


def test_eight_year_readiness_reports_official_window_separately() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        latest = root / "latest"
        write_target_book(latest / "reports" / "main_monthly_weights.csv", "2018-06-01", "2026-06-01")
        write_target_book(latest / "reports" / "concentrated_strategy_holdings.csv", "2018-06-01", "2026-06-01")
        for portfolio in ["main", "concentrated"]:
            write_json(
                latest / "broker_replay" / portfolio / "metrics.json",
                {
                    "status": "completed",
                    "start_date": "2018-06-01",
                    "end_date": "2026-06-12",
                    "cagr": 0.3,
                    "valid_for_production": True,
                },
            )
        write_json(
            root / "data_pit" / "free" / "coverage_audit.json",
            {
                "readiness": "ready_for_proxy_replay",
                "pit_label": "pit_safe",
                "sources": {
                    "prices": {
                        "cache_data_file_count": 500,
                        "required_target_book_ticker_count": 400,
                    },
                    "sec_companyfacts": {"status": "available"},
                },
                "known_gaps": [],
            },
        )
        write_json(root / "manifests" / "free_data" / "latest_manifest.json", {"generated_at_utc": "2026-06-15T00:00:00Z"})
        write_json(
            root / "data_raw" / "free" / "prices" / "replay_price_cache_manifest.json",
            {"start": "2018-05-15", "end": "2026-06-12", "book_ticker_count": 400, "ticker_count": 500},
        )
        payload = run(args(root, min_years=8.0, output_name="eight_year_backtest_readiness"))
        assert payload["status"] == "official_eight_year_ready"
        assert payload["window_slug"] == "eight_year"
        assert payload["official_window_ready"] is True
        assert payload["official_10y_ready"] is False
        assert payload["workflow_dispatch_payload_count"] == 0
        assert payload["price_cache"]["window_ready"] is True
        assert payload["data_extension_plan"]["target_start_date"] <= "2018-06-13"
        assert payload["data_extension_plan"]["hard_blocker_count"] == 0
        assert (root / "outputs" / "eight_year_backtest_readiness" / "summary.json").exists()
        assert "8-year" in (root / "outputs" / "eight_year_backtest_readiness" / "report.md").read_text(encoding="utf-8")


def test_eight_year_readiness_emits_bootstrap_dependency_when_price_not_ready() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        latest = root / "latest"
        write_target_book(latest / "reports" / "main_monthly_weights.csv", "2019-06-01", "2026-06-01")
        write_target_book(latest / "reports" / "concentrated_strategy_holdings.csv", "2019-06-01", "2026-06-01")
        for portfolio in ["main", "concentrated"]:
            write_json(
                latest / "broker_replay" / portfolio / "metrics.json",
                {
                    "status": "completed",
                    "start_date": "2019-06-03",
                    "end_date": "2026-06-12",
                    "cagr": 0.3,
                },
            )
        write_json(
            root / "data_pit" / "free" / "coverage_audit.json",
            {
                "readiness": "manifest_only",
                "pit_label": "pit_proxy_universe",
                "sources": {
                    "prices": {
                        "cache_data_file_count": 50,
                        "required_target_book_ticker_count": 400,
                    },
                    "sec_companyfacts": {"status": "missing"},
                },
                "known_gaps": [],
            },
        )
        write_json(root / "manifests" / "free_data" / "latest_manifest.json", {"generated_at_utc": "2026-06-15T00:00:00Z"})
        write_json(
            root / "data_raw" / "free" / "prices" / "replay_price_cache_manifest.json",
            {"start": "2019-06-03", "end": "2026-06-12", "book_ticker_count": 400, "ticker_count": 50},
        )
        payload = run(args(root, min_years=8.0, output_name="eight_year_backtest_readiness"))
        assert payload["status"] == "not_ready"
        assert payload["workflow_dispatch_payload_count"] == 2
        dispatches = payload["workflow_dispatch_payloads"]
        assert [row["plan_id"] for row in dispatches] == [
            "bootstrap_free_data_for_eight_year_window",
            "full_rebuild_eight_year_official_window",
        ]
        assert dispatches[0]["workflow_id"] == "free_data_lake_bootstrap.yml"
        assert dispatches[0]["inputs"]["latest_run"] == "cloud_results/full_rebuild/latest_global_alpha_universe"
        assert dispatches[0]["inputs"]["price_mode"] == "target_books"
        assert dispatches[0]["inputs"]["max_price_tickers"] == "0"
        assert dispatches[1]["depends_on_plan_ids"] == ["bootstrap_free_data_for_eight_year_window"]
        plan = payload["data_extension_plan"]
        assert plan["window_label"] == "8-year"
        assert plan["target_start_date"] <= "2018-06-13"
        assert "price_cache_window" in plan["hard_blockers"]
        assert "price_cache_ticker_count" in plan["hard_blockers"]
        assert "main_broker_replay_window" in plan["hard_blockers"]
        task_rows = (root / "outputs" / "eight_year_backtest_readiness" / "data_extension_tasks.csv").read_text(encoding="utf-8")
        assert "price_cache_window" in task_rows
        assert "full_rebuild_manual.yml" in task_rows
        commands = (root / "outputs" / "eight_year_backtest_readiness" / "workflow_dispatch_commands.sh").read_text(encoding="utf-8")
        assert "gh workflow run free_data_lake_bootstrap.yml" in commands
        assert "blocked until completed_plan_id: bootstrap_free_data_for_eight_year_window" in commands
        assert "# gh workflow run full_rebuild_manual.yml" in commands
        assert "\ngh workflow run full_rebuild_manual.yml" not in commands
        assert "backtest_years=8" in commands


def test_price_window_uses_common_coverage_end() -> None:
    """A fresh manifest end must not hide tickers whose bars stopped earlier."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        latest = root / "latest"
        write_target_book(latest / "reports" / "main_monthly_weights.csv", "2016-04-01", "2026-05-01")
        write_target_book(latest / "reports" / "concentrated_strategy_holdings.csv", "2016-04-01", "2026-05-01")
        write_json(
            root / "data_pit" / "free" / "coverage_audit.json",
            {
                "readiness": "ready_for_proxy_replay",
                "pit_label": "pit_safe",
                "sources": {"prices": {"cache_data_file_count": 386, "required_target_book_ticker_count": 386}},
                "known_gaps": [],
            },
        )
        write_json(root / "manifests" / "free_data" / "latest_manifest.json", {"generated_at_utc": "2026-05-10T00:00:00Z"})
        manifest = root / "data_raw" / "free" / "prices" / "replay_price_cache_manifest.json"
        write_json(manifest, {"start": "2016-04-01", "end": "2026-05-12", "book_ticker_count": 386,
                              "ticker_count": 386, "common_coverage_end": "2026-05-12"})
        assert run(args(root))["proxy_price_ready"] is True
        write_json(manifest, {"start": "2016-04-01", "end": "2026-05-12", "book_ticker_count": 386,
                              "ticker_count": 386, "common_coverage_end": "2026-01-02"})
        payload = run(args(root))
        assert payload["proxy_price_ready"] is False, payload["price_cache"]
        assert payload["price_cache"]["common_coverage_end"] == "2026-01-02"
        assert payload["price_cache"]["window_end_basis"] == "common_coverage_end"
        assert any("lags end" in warning for warning in payload["warnings"]), payload["warnings"]


def test_present_invalid_common_coverage_blocks_readiness() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        write_json(root / "data_pit/free/coverage_audit.json", {
            "readiness": "ready_for_proxy_replay",
            "pit_label": "pit_proxy_universe",
            "sources": {"prices": {"cache_data_file_count": 1}},
        })
        manifest = root / "data_raw/free/prices/replay_price_cache_manifest.json"
        legacy = {"start": "2016-01-01", "end": "2026-12-04", "book_ticker_count": 1, "ticker_count": 1}
        write_json(manifest, legacy)
        payload = run(args(root))
        assert payload["proxy_price_ready"] is True, payload["price_cache"]
        assert payload["price_cache"]["window_end_basis"] == "end"
        for value in (None, "", "not-a-date"):
            write_json(manifest, {**legacy, "common_coverage_end": value})
            payload = run(args(root))
            assert payload["proxy_price_ready"] is False, (value, payload["price_cache"])
            assert payload["price_cache"]["window_end_basis"] == "common_coverage_end"
            assert any("common_coverage_end" in item for item in payload["blockers"]), payload["blockers"]
            assert payload["workflow_dispatch_payloads"][0]["workflow_id"] == "free_data_lake_bootstrap.yml"


def readiness_price_fixture(root: Path, manifest: dict) -> Namespace:
    write_json(root / "data_pit/free/coverage_audit.json", {
        "readiness": "ready_for_proxy_replay",
        "pit_label": "pit_proxy_universe",
        "sources": {"prices": {"cache_data_file_count": 1}},
    })
    write_json(root / "data_raw/free/prices/replay_price_cache_manifest.json", manifest)
    return args(root)


def test_extension_plan_keeps_observed_target_separate_from_common_cutoff() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        legacy = {"start": "2016-01-01", "end": "2026-12-04", "book_ticker_count": 1, "ticker_count": 1}
        now = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)
        for common in ("2026-07-02", None, "", "invalid"):
            payload = build_payload(readiness_price_fixture(root, {**legacy, "common_coverage_end": common}), now_utc=now)
            plan = payload["data_extension_plan"]
            assert plan["target_end_date"] == "2026-12-04", (common, plan)
            current_end = "2026-07-02" if common == "2026-07-02" else None
            assert plan["tasks"][0]["current"]["end_date"] == current_end, (common, plan)
            if current_end is None:
                assert payload["proxy_price_ready"] is False, payload
                assert plan["tasks"][0]["hard_blocker"] is True, plan


def test_price_readiness_reuses_completed_close_upper_bound_only() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        legacy = {"start": "2016-01-01", "end": "2026-12-04", "book_ticker_count": 1, "ticker_count": 1}
        before = datetime(2026, 12, 4, 20, 59, tzinfo=timezone.utc)
        closed = datetime(2026, 12, 4, 21, 0, tzinfo=timezone.utc)
        # Absence of common_coverage_end still uses end for valid legacy files.
        for extra in ({}, {"common_coverage_end": "2026-12-04"}):
            fixture_args = readiness_price_fixture(root, {**legacy, **extra})
            pending = build_payload(fixture_args, now_utc=before)
            assert pending["proxy_price_ready"] is False, pending
            assert pending["price_cache"]["latest_completed_session_date"] == "2026-12-03", pending
            assert "end" in pending["price_cache"]["future_date_fields"], pending
            complete = build_payload(fixture_args, now_utc=closed)
            assert complete["proxy_price_ready"] is True, complete
            assert complete["price_cache"]["latest_completed_session_date"] == "2026-12-04", complete
        # A historical window is valid even while the daily workflow would be
        # stale or waiting for a settlement buffer; no freshness rule is added.
        historical = {**legacy, "end": "2026-07-02"}
        payload = build_payload(readiness_price_fixture(root, historical), now_utc=before)
        assert payload["proxy_price_ready"] is True, payload
        assert payload["price_cache"]["window_end_basis"] == "end", payload
        assert payload["data_extension_plan"]["target_end_date"] == "2026-07-02", payload


def test_future_manifest_ends_and_unavailable_clock_block_readiness() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        legacy = {"start": "2016-01-01", "end": "2026-12-04", "book_ticker_count": 1, "ticker_count": 1}
        now = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)
        for manifest, expected_field in (({**legacy, "end": "2030-01-01"}, "end"),
                                         ({**legacy, "common_coverage_end": "2030-01-01"}, "common_coverage_end")):
            payload = build_payload(readiness_price_fixture(root, manifest), now_utc=now)
            assert payload["proxy_price_ready"] is False, payload
            assert expected_field in payload["price_cache"]["future_date_fields"], payload
            assert any("latest completed NYSE" in item for item in payload["blockers"]), payload
            assert payload["data_extension_plan"]["tasks"][0]["hard_blocker"] is True, payload
            assert payload["data_extension_plan"]["target_end_date"] == "2026-12-04", payload
        fixture_args = readiness_price_fixture(root, legacy)
        for clock_result in ({"latest_completed_session_date": ""}, RuntimeError("calendar unavailable")):
            kwargs = {"side_effect": clock_result} if isinstance(clock_result, Exception) else {"return_value": clock_result}
            with patch("tools.run_daily_market_session_gate.evaluate_market_session", **kwargs):
                payload = build_payload(fixture_args, now_utc=now)
            assert payload["proxy_price_ready"] is False, payload
            assert payload["price_cache"]["clock_error"] == "completed NYSE session unavailable", payload
            assert "completed NYSE session unavailable" in payload["blockers"], payload


def test_common_coverage_requires_a_valid_consistent_manifest_end() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        now = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)
        base = {"start": "2016-01-01", "end": "2026-12-04", "book_ticker_count": 1, "ticker_count": 1}
        # An absent common key keeps the existing legacy end-only contract.
        legacy = build_payload(readiness_price_fixture(root, base), now_utc=now)
        assert legacy["proxy_price_ready"] is True, legacy
        assert legacy["price_cache"]["window_end_basis"] == "end", legacy
        valid = {**base, "common_coverage_end": "2026-12-04"}
        assert build_payload(readiness_price_fixture(root, valid), now_utc=now)["proxy_price_ready"] is True
        cases = [{key: value for key, value in valid.items() if key != "end"}]
        cases.extend({**valid, "end": value} for value in (None, "", "not-a-date", "2020-12-04"))
        for manifest in cases:
            payload = build_payload(readiness_price_fixture(root, manifest), now_utc=now)
            assert payload["proxy_price_ready"] is False, (manifest, payload)
            assert payload["official_window_ready"] is False, (manifest, payload)
            reason = payload["price_cache"]["coverage_metadata_error"]
            assert reason and reason in payload["blockers"], (manifest, payload)
            price_task = payload["data_extension_plan"]["tasks"][0]
            assert price_task["hard_blocker"] is True, (manifest, price_task)
            assert price_task["current"]["end_date"] is None, (manifest, price_task)
            dispatches = build_dispatch_payloads(payload)
            assert dispatches[0]["workflow_id"] == "free_data_lake_bootstrap.yml", dispatches
            assert dispatches[-1]["depends_on_plan_ids"] == [dispatches[0]["plan_id"]], dispatches
            if manifest.get("end") == "2020-12-04":
                assert reason == "price manifest common_coverage_end exceeds end", reason
                assert payload["data_extension_plan"]["target_end_date"] == "2020-12-04", payload


def main() -> int:
    test_ten_year_readiness_distinguishes_proxy_from_official()
    test_ten_year_readiness_can_pass_official_gate()
    test_eight_year_readiness_reports_official_window_separately()
    test_eight_year_readiness_emits_bootstrap_dependency_when_price_not_ready()
    test_price_window_uses_common_coverage_end()
    test_present_invalid_common_coverage_blocks_readiness()
    test_extension_plan_keeps_observed_target_separate_from_common_cutoff()
    test_price_readiness_reuses_completed_close_upper_bound_only()
    test_future_manifest_ends_and_unavailable_clock_block_readiness()
    test_common_coverage_requires_a_valid_consistent_manifest_end()
    print("ten year backtest readiness smoke passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
