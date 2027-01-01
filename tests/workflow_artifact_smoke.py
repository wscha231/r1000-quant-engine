#!/usr/bin/env python3
"""Static checks for full rebuild artifact/export hygiene."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "full_rebuild_manual.yml"
REPLAY_WORKFLOW = ROOT / ".github" / "workflows" / "alphaops_replay_sidecars_manual.yml"
FREE_DATA_WORKFLOW = ROOT / ".github" / "workflows" / "free_data_lake_bootstrap.yml"
FREE_DATA_DAILY_WORKFLOW = ROOT / ".github" / "workflows" / "free_data_daily_update.yml"
DAILY_AUTOLEARNING_WORKFLOW = ROOT / ".github" / "workflows" / "daily_autolearning_scan.yml"
DATA_PREFLIGHT_WORKFLOW = ROOT / ".github" / "workflows" / "data_readiness_preflight.yml"
DAILY_OPERATING_WORKFLOW = ROOT / ".github" / "workflows" / "daily_operating_selection_refresh.yml"
RUN287_RECOVERY_PREFLIGHT_WORKFLOW = (
    ROOT
    / ".github"
    / "workflows"
    / "run287_risk_outcome_recovery_preflight.yml"
)
PAGES_WORKFLOW = ROOT / ".github" / "workflows" / "pages_deploy.yml"
PR_VALIDATION_WORKFLOW = ROOT / ".github" / "workflows" / "pr_validation.yml"
PORTFOLIO_GUARD_WORKFLOW = ROOT / ".github" / "workflows" / "portfolio_system_guard.yml"
PIPELINE = ROOT / "r1000_pipeline.py"

MONTHLY_BOOK_TOKENS = [
    "outputs/reports/main_monthly_weights.csv",
    "outputs/reports/tactical_monthly_weights.csv",
    "outputs/reports/alpha_sprint_monthly_weights.csv",
    "outputs/reports/regime_by_month.csv",
    "outputs/reports/sleeve_returns_by_month.csv",
    "outputs/reports/candidate_replay_book.csv",
    "outputs/reports/concentrated_strategy_monthly.csv",
    "outputs/reports/concentrated_strategy_holdings.csv",
    "outputs/reports/operating_*_target_book.csv",
    "outputs/reports/operating_target_books_*",
    "outputs/target_snapshots/",
    "outputs/data_readiness/",
    "outputs/universe_health/",
    "outputs/reports/leader_drop_diagnostics_*.csv",
    "outputs/reports/leader_drop_diagnostics_summary.json",
    "outputs/reports/leader_drop_diagnostics_report.md",
    "outputs/reports/dataset_coverage_audit.*",
]


def read_tracked_text(relative_path: str) -> str:
    """Read a tracked file even when a Tier-1 sparse checkout omits its cone."""
    path = ROOT / relative_path
    if path.is_file():
        return path.read_text(encoding="utf-8")
    return subprocess.check_output(
        ["git", "show", f"HEAD:{relative_path}"],
        cwd=ROOT,
    ).decode("utf-8")


def extract_yaml_literal_run(text: str, step_name: str) -> str:
    lines = text.splitlines()
    marker = f"- name: {step_name}"
    step_index = next(
        index
        for index, line in enumerate(lines)
        if line.lstrip() == marker
    )
    step_indent = len(lines[step_index]) - len(lines[step_index].lstrip())
    run_index = next(
        index
        for index in range(step_index + 1, len(lines))
        if (
            len(lines[index]) - len(lines[index].lstrip()) > step_indent
            and lines[index].lstrip() == "run: |"
        )
    )
    run_indent = len(lines[run_index]) - len(lines[run_index].lstrip())
    raw_block: list[str] = []
    for line in lines[run_index + 1 :]:
        indent = len(line) - len(line.lstrip())
        if line.strip() and indent <= run_indent:
            break
        raw_block.append(line)
    content_indent = min(
        len(line) - len(line.lstrip())
        for line in raw_block
        if line.strip()
    )
    return "\n".join(
        line[content_indent:] if line.strip() else ""
        for line in raw_block
    )


def bash_executable() -> str:
    discovered = shutil.which("bash")
    if discovered:
        return discovered
    for candidate in (
        Path("C:/Program Files/Git/bin/bash.exe"),
        Path("C:/Program Files/Git/usr/bin/bash.exe"),
    ):
        if candidate.is_file():
            return str(candidate)
    raise AssertionError("bash executable is required for workflow syntax smoke")


def test_workflow_yaml_files_parse() -> None:
    try:
        import yaml  # type: ignore[import-not-found]
    except Exception:
        return
    for path in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        try:
            yaml.safe_load(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise AssertionError(f"{path.name} is not valid YAML: {exc}") from exc


def test_run287_recovery_preflight_is_exact_head_and_read_only() -> None:
    text = RUN287_RECOVERY_PREFLIGHT_WORKFLOW.read_text(encoding="utf-8")
    import yaml  # type: ignore[import-not-found]

    workflow = yaml.safe_load(text)
    installer_env = workflow["jobs"]["preflight"]["env"]
    assert installer_env["RUN287_PREFLIGHT_RCLONE_VERSION"] == "1.75.0"
    assert installer_env["RUN287_PREFLIGHT_RCLONE_ZIP_SHA256"] == (
        "aa2804e08f48250e71009c727124b6341cd0288465804a9a09d14663cabafbaa"
    )
    assert "RCLONE_VERSION" not in installer_env
    assert "RCLONE_ZIP_SHA256" not in installer_env
    for token in (
        "workflow_dispatch:",
        "expected_master_sha:",
        "session_date:",
        "permissions:\n  contents: read",
        "group: daily-operating-selection-refresh",
        "persist-credentials: false",
        "Prove exact current master before secrets",
        '"${GITHUB_SHA:-}" != "$EXPECTED_MASTER_SHA"',
        "/git/ref/heads/${DEFAULT_BRANCH}",
        'test "$(git rev-parse HEAD)" = "$EXPECTED_MASTER_SHA"',
        "Prove exact latest completed NYSE session",
        'gate.get("latest_completed_session_date") != expected',
        "Configure temporary read-only rclone",
        "RUN287_PREFLIGHT_RCLONE_VERSION: 1.75.0",
        "RUN287_PREFLIGHT_RCLONE_ZIP_SHA256: aa2804e08f48250e71009c727124b6341cd0288465804a9a09d14663cabafbaa",
        '"https://downloads.rclone.org/v${RUN287_PREFLIGHT_RCLONE_VERSION}/rclone-v${RUN287_PREFLIGHT_RCLONE_VERSION}-linux-amd64.zip"',
        "sha256sum --check --strict",
        'RCLONE_BIN="$RCLONE_INSTALL/rclone-v${RUN287_PREFLIGHT_RCLONE_VERSION}-linux-amd64/rclone"',
        'grep -Fx "rclone v${RUN287_PREFLIGHT_RCLONE_VERSION}"',
        "scope = drive.readonly",
        "RCLONE_CONFIG_GDRIVE_SCOPE=drive.readonly",
        "export RCLONE_CONFIG=\"$RCLONE_CONFIG_PATH\"",
        'RCLONE_CONFIG_PATH="$RUNNER_TEMP/run287-rclone.conf"',
        'SERVICE_ACCOUNT_PATH="$RUNNER_TEMP/run287-service-account.json"',
        'echo "RCLONE_CONFIG=$RCLONE_CONFIG_PATH"',
        'echo "RUN287_SERVICE_ACCOUNT_PATH=$SERVICE_ACCOUNT_PATH"',
        "Download and checksum exact durable evidence",
        '"$RCLONE_BIN" copy "$remote/" "$destination/"',
        '"$RCLONE_BIN" check "$remote/" "$destination/"',
        "--checksum --checkers 4",
        "accepted-head namespace is not exactly empty",
        "run287_daily_simulated_fill_ledger/",
        "run287_daily_simulated_fill_ledger_heads/",
        "run287_risk_outcome_archive/",
        "--select-immutable-heads-root \"$RUN287_PAPER_HEADS_LOCAL\"",
        "--safe-diagnostic-copy-source",
        "--verifier-receipt-output \"$VERIFIER\"",
        "build_run287_risk_outcome_parent_preflight.py",
        "--remote-committed-head-count 0",
        "--remote-legacy-outcome-state PRESENT_FETCHED",
        "BLOCKED_ONE_TIME_LEGACY_QUARANTINE_AUTHORIZATION_REQUIRED",
        "explicit_workflow_dispatch_authorization_required",
        'if [ "$PREFLIGHT_EXIT" -ne 2 ]; then',
        "Reconfirm durable evidence remained unchanged",
        "accepted-head namespace appeared during audit",
        "accepted-head namespace changed during audit",
        "PASS_READ_ONLY_RECOVERY_PREFLIGHT",
        '"migration_authorized": False',
        "Upload read-only recovery evidence",
        "outputs/run287_risk_outcome_recovery_preflight/",
        "Remove temporary credentials",
        '"$RUNNER_TEMP/run287-rclone.conf"',
        '"$RUNNER_TEMP/run287-service-account.json"',
    ):
        assert token in text, token

    assert text.count("workflow_dispatch:") == 1
    assert "schedule:" not in text
    assert "pull_request:" not in text
    assert "push:" not in text
    exact_head_idx = text.index("Prove exact current master before secrets")
    session_idx = text.index("Prove exact latest completed NYSE session")
    secret_idx = text.index("secrets.RUN287_DURABLE_GOOGLE_SERVICE_ACCOUNT_KEY")
    drive_idx = text.index("Download and checksum exact durable evidence")
    preflight_idx = text.index("build_run287_risk_outcome_parent_preflight.py")
    result_idx = text.index("PASS_READ_ONLY_RECOVERY_PREFLIGHT")
    upload_idx = text.index("Upload read-only recovery evidence")
    final_recheck_idx = text.index("Reconfirm durable evidence remained unchanged")
    cleanup_idx = text.index("Remove temporary credentials")
    cleanup_registration_indices = (
        text.index('echo "RCLONE_CONFIG=$RCLONE_CONFIG_PATH"'),
        text.index(
            'echo "RUN287_SERVICE_ACCOUNT_PATH=$SERVICE_ACCOUNT_PATH"'
        ),
    )
    first_credential_write_idx = min(
        text.index("printf '%s' \"$RCLONE_CONFIG_GDRIVE\" > \"$RCLONE_CONFIG_PATH\""),
        text.index("printf '%s' \"$GOOGLE_SERVICE_ACCOUNT_KEY\" > \"$SERVICE_ACCOUNT_PATH\""),
    )
    assert (
        exact_head_idx
        < session_idx
        < secret_idx
        < drive_idx
        < preflight_idx
        < final_recheck_idx
        < result_idx
        < cleanup_idx
        < upload_idx
    )
    assert max(cleanup_registration_indices) < first_credential_write_idx
    for forbidden_installer_env in (
        "\n      RCLONE_VERSION:",
        "\n      RCLONE_ZIP_SHA256:",
        "${RCLONE_VERSION}",
        '"$RCLONE_ZIP_SHA256"',
    ):
        assert forbidden_installer_env not in text, forbidden_installer_env

    rclone_commands = [
        line.strip()
        for line in text.splitlines()
        if line.lstrip().startswith('"$RCLONE_BIN" ')
    ]
    assert len(rclone_commands) == 12, rclone_commands
    for command in rclone_commands:
        assert re.match(
            r'^"\$RCLONE_BIN" (?:version|lsd|lsf|copy|check)\b',
            command,
        ), command
    assert sum('"$RCLONE_BIN" version' in command for command in rclone_commands) == 1
    assert sum('"$RCLONE_BIN" copy ' in command for command in rclone_commands) == 1
    assert sum('"$RCLONE_BIN" check' in command for command in rclone_commands) == 4

    for step_name in (
        "Prove exact current master before secrets",
        "Install dependencies",
        "Prove exact latest completed NYSE session",
        "Configure temporary read-only rclone",
        "Download and checksum exact durable evidence",
        "Reverify paper chain and build diagnostic receipt",
        "Require the exact next authorization blocker",
        "Reconfirm durable evidence remained unchanged",
        "Bind exact read-only current truth",
        "Remove temporary credentials",
    ):
        syntax = subprocess.run(
            [bash_executable(), "-n"],
            input=extract_yaml_literal_run(text, step_name) + "\n",
            text=True,
            capture_output=True,
            check=False,
        )
        assert syntax.returncode == 0, f"{step_name}: {syntax.stderr}"

    for forbidden in (
        "rclone sync",
        "rclone copyto",
        "rclone move",
        "rclone moveto",
        "rclone delete",
        "rclone deletefile",
        "rclone purge",
        "rclone mkdir",
        "rclone rmdir",
        "rclone rmdirs",
        "rclone touch",
        "rclone rcat",
        "manage_run287_risk_outcome_accepted_heads.py",
        "build_run287_risk_outcome_parent_anchor.py",
        "resolve_run287_risk_outcomes.py",
        "run_daily_simulated_fill_ledger.py",
        "run_local.py --full",
        "allow-quarantined-legacy-outcome-parent",
        "allow-risk-outcome-genesis-bootstrap",
        "outputs/daily_simulated_fill_ledger/",
        "rclone-current",
    ):
        assert forbidden not in text, forbidden


def test_pr_workflows_sparse_checkout_only_required_rebuild_data() -> None:
    required_paths = [
        ".github",
        "aggressive",
        "auto_learning_v2",
        "backtest_results",
        "data_static",
        "docs",
        "outputs",
        "reports",
        "research",
        "tests",
        "tools",
    ]
    for workflow in (PR_VALIDATION_WORKFLOW, PORTFOLIO_GUARD_WORKFLOW):
        text = workflow.read_text(encoding="utf-8")
        assert "sparse-checkout: |" in text, workflow.name
        assert "sparse-checkout-cone-mode: true" in text, workflow.name
        for path in required_paths:
            assert f"            {path}\n" in text, f"{workflow.name}: {path}"
        sparse_block = text.split("sparse-checkout: |", 1)[1].split(
            "sparse-checkout-cone-mode:", 1
        )[0]
        assert "cloud_results/" not in sparse_block
        assert "tests" in sparse_block


def test_pr_validation_does_not_duplicate_same_sha_push_and_pr_jobs() -> None:
    text = PR_VALIDATION_WORKFLOW.read_text(encoding="utf-8")
    trigger_block = text.split("on:", 1)[1].split("permissions:", 1)[0]
    assert "pull_request:" in trigger_block
    assert "workflow_dispatch:" in trigger_block
    assert "push:" not in trigger_block
    assert "check_run287_artifact_hygiene.py" in text


def test_portfolio_guard_requires_checksum_locked_fixture() -> None:
    text = PORTFOLIO_GUARD_WORKFLOW.read_text(encoding="utf-8")
    assert 'default: "tests/fixtures/run287_canonical_baseline"' in text
    assert "verify_run287_artifact_manifest.py" in text
    assert "RUN287_LATEST_RUN" in text
    assert "UNSUPPORTED_BASELINE_PATH" in (
        ROOT / "tools" / "verify_run287_artifact_manifest.py"
    ).read_text(encoding="utf-8")


def test_workflow_keeps_monthly_books() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    for token in MONTHLY_BOOK_TOKENS:
        assert token in text, token
    assert "outputs/equity_curve.csv" in text
    for token in (
        "outputs/main_v2_backtest/",
        "outputs/concentrated_policy_replay/",
        "outputs/target_snapshots/",
        "outputs/data_readiness/",
        "outputs/universe_health/",
        "outputs/data_freshness_contract/",
        "outputs/concentrated_trade_journal/",
        "outputs/alpha_sprint_backtest/",
        "outputs/position_aware_risk_replay/",
        "outputs/position_risk_weekly_validation/",
        "outputs/broker_replay/",
        "outputs/legacy_monthly_broker_replay/",
        "outputs/event_target_books/",
        "outputs/event_broker_replay/",
        "outputs/weekly_leader_snapshots/",
        "outputs/weekly_leader_broker_replay/",
        "outputs/cost_sensitivity/",
        "outputs/trade_attribution/",
        "copy_dir_clean outputs/trade_attribution",
        "outputs/broker_position_risk_replay/",
        "outputs/broker_position_risk_grid_wide_trailing/",
        "outputs/broker_parabolic_risk_replay/",
        "outputs/broker_execution_policy_replay/",
        "outputs/mdd_cash_overlay_research/",
        "outputs/operating_event_backtest/",
        "outputs/broker_gap_attribution/",
        "outputs/broker_trade_journal/",
        "outputs/account_ledger_preview/",
        "outputs/live_trading_safety/",
        "outputs/live_trading_risk_controls/",
        "outputs/monster_recommendations/",
        "outputs/operating_snapshot/",
        "outputs/user_portfolio_reports/",
        "outputs/portfolio_system_guard/",
        "outputs/system_acceptance_audit/",
        "outputs/review_dispatcher/",
        "outputs/review_dispatcher_self_correction/",
        "outputs/self_correction_queue/",
        "outputs/ab_result_verifier/",
        "outputs/adr_candidates/",
        "outputs/account_evaluation/",
        "outputs/oos_lock/",
        "outputs/eight_year_backtest_readiness/",
        "outputs/era_aware_scoring_challenger/",
        "outputs/metric_hygiene/",
        "outputs/governance_catalyst/",
        "outputs/style_regime_report/",
        "outputs/macro_policy_engine/",
        "outputs/cash_policy/",
        "outputs/stock_selection_quality/",
        "outputs/entry_exit_timing_audit/",
        "outputs/cash_reentry_quality/",
        "outputs/data_freshness_contract/",
        "outputs/alpha_plane_measurement_status.json",
        "outputs/alpha_beta_attribution/",
        "outputs/fusion_candidate_review/",
        "outputs/cagr_walkforward/",
        "outputs/daily_market_snapshot/",
        "outputs/full_rebuild_logs/alpha_beta_attribution.log",
        "outputs/full_rebuild_logs/fusion_candidate_review.log",
        "outputs/full_rebuild_logs/cagr_walkforward.log",
        "outputs/full_rebuild_logs/daily_market_snapshot.log",
        "copy_dir_clean outputs/stock_selection_quality",
        "copy_dir_clean outputs/entry_exit_timing_audit",
        "copy_dir_clean outputs/cash_reentry_quality",
        "copy_dir_clean outputs/data_freshness_contract",
        'cp outputs/alpha_plane_measurement_status.json "$DEST/"',
        "outputs/main_cash_drag_replay/",
        "outputs/crisis_reentry_replay/",
        "outputs/broker_crisis_reentry_replay/",
        "outputs/monster_lifecycle_replay/",
        "outputs/lifecycle_review_overlay_main/",
        "outputs/monster_lifecycle_review_main/",
        "outputs/monster_lifecycle_review_concentrated/",
        "outputs/historical_trade_journey/",
        "outputs/selection_audit/",
        "outputs/eight_year_backtest_readiness/",
        "outputs/era_aware_scoring_challenger/",
        "outputs/ten_year_backtest_readiness/",
        "outputs/weekly_evaluation/",
        "outputs/theme_leadership_tape/",
        "outputs/theme_concentration_challenger/",
        "outputs/baseline_lock/",
        "outputs/sec_enriched_candidate_replay/",
        "outputs/market_leader_challenger/",
        "outputs/superperformance_trader_replay/",
        "outputs/integrated_theme_leader_crisis_replay/",
        "outputs/strategy_logic_ledger/",
        "outputs/shadow_operating/",
        "outputs/promotion_review/",
        "outputs/promotion_review/era_aware_approved_target_policy_candidate.json",
        "outputs/decision_cadence/",
        "outputs/patch_application_manifest.json",
        "outputs/replay_integrity/patch_application_manifest.json",
        "outputs/auto_learning_v2/",
        "outputs/winner_lifecycle/",
        "outputs/winner_onset_study/",
        "outputs/shakeout_breakdown_study/",
        "outputs/autolearning_winner_challenger/",
        "outputs/policy_fusion/",
    ):
        assert token in text, token


def test_operating_minimal_artifact_is_phase_g_replay_ready() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    for token in [
        "name: user-operating-minimal-${{ inputs.universe_mode }}-${{ github.run_id }}",
        "outputs/backtest_metrics.json",
        "outputs/concentrated_backtest_metrics.json",
        "outputs/portfolio_latest.csv",
        "outputs/concentrated_portfolio_latest.csv",
        "outputs/scored_latest.csv",
        "outputs/reports/main_monthly_weights.csv",
        "outputs/reports/concentrated_strategy_holdings.csv",
        "outputs/reports/regime_by_month.csv",
        "outputs/reports/operating_*_target_book.csv",
        "outputs/reports/operating_target_books_*",
        "outputs/reports/candidate_replay_book.csv",
        "outputs/reports/dataset_coverage_audit.*",
        "cache_prices/replay_price_cache_manifest.json",
        "outputs/sec_enriched_candidate_replay/candidate_replay_book_sec_enriched.csv",
        "outputs/sec_enriched_candidate_replay/summary.json",
        "outputs/sec_enriched_candidate_replay/report.md",
        "outputs/data_readiness/",
        "outputs/universe_health/",
        "outputs/metric_hygiene/",
        "outputs/portfolio_system_guard/",
        'cp outputs/backtest_metrics.json "$DEST/"',
        "outputs/broker_replay/main/trades.csv",
        "outputs/broker_replay/main/cash_ledger.csv",
        "outputs/broker_replay/main/equity_curve.csv",
        "outputs/broker_replay/concentrated/trades.csv",
        'for file in metrics.json account_state_latest.json positions_latest.csv trades.csv cash_ledger.csv equity_curve.csv target_vs_actual_weights.csv; do',
        'cp outputs/reports/main_monthly_weights.csv "$DEST/reports/"',
        'cp outputs/reports/regime_by_month.csv "$DEST/reports/"',
        'cp outputs/reports/dataset_coverage_audit.* "$DEST/reports/"',
        'cp cache_prices/replay_price_cache_manifest.json "$DEST/manifests/"',
        'copy_dir_clean outputs/data_readiness "$DEST/data_readiness"',
        'copy_dir_clean outputs/universe_health "$DEST/universe_health"',
        'copy_dir_clean outputs/sec_enriched_candidate_replay "$DEST/sec_enriched_candidate_replay"',
        "--target outputs/reports/operating_main_target_book.csv",
        "--target outputs/reports/operating_concentrated_target_book.csv",
    ]:
        assert token in text, token


def test_official_artifact_keeps_market_leader_replay_source() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    for token in [
        "name: official-broker-ledger-${{ inputs.universe_mode }}-${{ github.run_id }}",
        "outputs/reports/candidate_replay_book.csv",
        "cache_prices/replay_price_cache_manifest.json",
        "outputs/sec_enriched_candidate_replay/",
        "outputs/integrated_theme_leader_crisis_replay/",
        "outputs/strategy_logic_ledger/",
        "outputs/patch_application_manifest.json",
        "outputs/replay_integrity/patch_application_manifest.json",
        'cp outputs/reports/candidate_replay_book.csv "$DEST/reports/"',
    ]:
        assert token in text, token


def test_cloud_results_copy_is_not_nested() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "copy_dir_clean()" in text
    bad_tokens = [
        'cp -r outputs/orchestrator "$DEST/orchestrator"',
        'cp -r outputs/trade_journal "$DEST/trade_journal"',
        'cp -r outputs/concentrated_trade_journal "$DEST/concentrated_trade_journal"',
        'cp -r outputs/auto_learning "$DEST/auto_learning"',
        'cp -r outputs/orchestrator_replay "$DEST/orchestrator_replay"',
        'cp -r outputs/portfolio_goal_search "$DEST/portfolio_goal_search"',
    ]
    for token in bad_tokens:
        assert token not in text, token


def test_pipeline_exports_monthly_books() -> None:
    text = PIPELINE.read_text(encoding="utf-8")
    for token in [
        "main_monthly_weights_path",
        "tactical_monthly_weights_path",
        "alpha_sprint_monthly_weights_path",
        "regime_by_month_path",
        "sleeve_returns_by_month_path",
        "candidate_replay_book_path",
        "_write_monthly_mandate_books()",
    ]:
        assert token in text, token
    for token in [
        'replay_source["source_universe"] = source_values',
        "annotate_effective_portfolio_candidate_gate(replay_source.copy(), cfg)",
        '"revenues_ttm"',
        '"gross_profit_ttm"',
        '"sales_growth_yoy"',
        '"eps_growth_yoy"',
        '"mom_1m"',
        '"mom_3m"',
        '"rs_benchmark_3m"',
        '"cash_weight_start"',
        '"cash_weight_end"',
        "avg_cash_weight_start",
        "avg_cash_weight_end",
    ]:
        assert token in text, token


def test_workflow_runs_latest_diagnostics_sidecars() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    sidecar_tool = (ROOT / "tools" / "run_full_rebuild_sidecars.py").read_text(encoding="utf-8")
    combined = text + "\n" + sidecar_tool
    for token in [
        "tools/run_leader_drop_diagnostics_sidecar.py",
        "tools/run_governance_catalyst_report.py",
        "tools/run_style_regime_report.py",
        "tools/run_macro_policy_engine.py",
        "tools/run_cash_policy_attribution.py",
        "tools/run_stock_selection_quality_audit.py",
        "tools/run_entry_exit_timing_audit.py",
        "tools/run_cash_reentry_quality_audit.py",
        "tools/run_alpha_beta_attribution.py",
        "tools/run_fusion_candidate_review.py",
        "tools/run_data_freshness_contract.py",
        "tools/run_universe_health_audit.py",
        "run_universe_health_audit",
        "outputs/universe_health/",
        "--min-r1000-base 400",
        "run_data_freshness_contract",
        "outputs/data_freshness_contract/",
        "--source-context full_rebuild_sidecar",
        "--strict-selection",
        "write_alpha_plane_measurement_status",
        "alpha_plane_measurement_status_v1",
        "--source-run-id",
        "--source-artifact-name",
        "tools/run_main_cash_drag_replay.py",
        "tools/run_crisis_reentry_replay.py",
        "tools/run_broker_crisis_reentry_replay.py",
        "tools/run_position_risk_weekly_validation.py",
        "tools/build_operating_target_books.py",
        "tools/build_replay_price_cache.py",
        "tools/build_daily_market_snapshot.py",
        "tools/run_cagr_walkforward.py",
        "tools/build_event_target_books.py",
        "tools/build_weekly_leader_target_books.py",
        "tools/archive_target_snapshots.py",
        "tools/run_broker_ledger_replay.py",
        "tools/run_broker_position_risk_replay.py",
        "tools/run_broker_position_risk_grid_sweep.py",
        "--disable-distribution-exit",
        "--candidate-id main_broker_parabolic_risk_replay",
        "tools/run_broker_execution_policy_replay.py",
        "tools/run_mdd_cash_overlay_research.py",
        "tools/run_operating_event_backtest.py",
        "tools/run_broker_gap_attribution.py",
        "tools/run_broker_trade_journal.py",
        "tools/run_account_order_preview.py",
        "tools/run_live_trading_safety_audit.py",
        "tools/run_live_trading_risk_controls.py",
        "tools/run_monster_recommendation_bridge.py",
        "tools/run_operating_snapshot.py",
        "tools/run_user_portfolio_reports.py",
        "tools/run_position_cleanup_review.py",
        "tools/run_portfolio_system_guard.py",
        "tools/run_adr_candidate_scanner.py",
        "tools/run_system_acceptance_audit.py",
        "tools/run_review_dispatcher.py",
        "tools/run_metric_hygiene_report.py",
        "--account-mode simulated",
        "tools/run_account_evaluation.py",
        "tools/run_oos_lock_audit.py",
        "tools/check_10y_backtest_readiness.py --latest-run outputs --min-years 8 --output-dir outputs/eight_year_backtest_readiness",
        'tools/check_10y_backtest_readiness.py --latest-run outputs --min-years 8 --output-dir outputs/eight_year_backtest_readiness --ref "${GITHUB_REF_NAME:-master}" --repo "${GITHUB_REPOSITORY:-wscha231/r1000-quant-engine}"',
        "tools/run_era_aware_scoring_challenger.py",
        "--max-fill-lag-days 7",
        "tools/run_selection_audit.py",
        "tools/run_dataset_coverage_audit.py",
        "tools/check_10y_backtest_readiness.py",
        "tools/audit_data_readiness.py",
        "tools/run_weekly_evaluation.py",
        "tools/run_theme_leadership_tape.py",
        "tools/run_theme_concentration_challenger.py",
        "tools/create_healthy_baseline_lock.py",
        "tools/run_market_leader_challenger.py",
        "tools/run_sec_enriched_candidate_replay.py",
        "tools/run_superperformance_trader_replay.py",
        "tools/run_integrated_theme_leader_crisis_replay.py",
        "tools/run_strategy_logic_ledger.py",
        "tools/run_sidecar_promotion_bridge.py",
        "tools/run_decision_cadence_review.py",
        "tools/run_patch_application_manifest.py",
        "tools/run_alphaops_vnext_policy_replay.py",
        "tools/run_auto_learning_v2.py",
        "tools/run_winner_lifecycle_reports.py",
        "tools/run_winner_onset_study.py",
        "tools/run_shakeout_breakdown_study.py",
        "tools/run_shakeout_disclosure_reversal_study.py",
        "tools/run_autolearning_winner_challenger.py",
        "tools/run_alphaops_policy_fusion.py",
        "data_raw/free/sec/companyfacts.zip",
        "cp outputs/companyfacts.zip data_raw/free/sec/companyfacts.zip",
        "--max-age-days 3",
        "VALID_PRIMARY_OUTPUTS",
        "RUN_ARTIFACT_VALID",
        "GUARD_HARD_ERRORS",
        "portfolio_system_guard_hard_errors",
        "BRANCH_NAME",
        "SAFE_BRANCH",
        "GDRIVE_SCOPE",
        "research_runs/${SAFE_BRANCH}/${GITHUB_RUN_ID}/outputs",
        "failed_runs/${GITHUB_RUN_ID}",
        "Failed/cancelled partial runs must not overwrite",
        "outputs/full_rebuild_logs/leader_drop_diagnostics_sidecar.log",
        "outputs/full_rebuild_logs/governance_catalyst_report.log",
        "outputs/full_rebuild_logs/style_regime_report.log",
        "outputs/full_rebuild_logs/macro_policy_engine.log",
        "outputs/full_rebuild_logs/cash_policy_attribution.log",
        "outputs/full_rebuild_logs/main_cash_drag_replay.log",
        "outputs/full_rebuild_logs/crisis_reentry_replay.log",
        "outputs/full_rebuild_logs/broker_crisis_reentry_replay.log",
        "outputs/full_rebuild_logs/position_risk_weekly_validation_main.log",
        "outputs/full_rebuild_logs/position_risk_weekly_validation_main_v2.log",
        "outputs/full_rebuild_logs/position_risk_weekly_validation_concentrated.log",
        "outputs/full_rebuild_logs/operating_target_books.log",
        "outputs/full_rebuild_logs/replay_price_cache_refresh.log",
        "outputs/full_rebuild_logs/target_snapshot_archive.log",
        "outputs/full_rebuild_logs/data_readiness.log",
        "outputs/full_rebuild_logs/data_readiness_pre_broker.log",
        "outputs/full_rebuild_logs/universe_health_audit.log",
        "outputs/full_rebuild_logs/data_freshness_contract.log",
        "outputs/full_rebuild_logs/broker_ledger_replay_main.log",
        "outputs/full_rebuild_logs/broker_ledger_replay_concentrated.log",
        "outputs/full_rebuild_logs/subdaily_exit_grid_wide_trailing.log",
        "outputs/full_rebuild_logs/broker_position_risk_grid_wide_trailing.log",
        "outputs/full_rebuild_logs/legacy_monthly_broker_replay_main.log",
        "outputs/full_rebuild_logs/legacy_monthly_broker_replay_concentrated.log",
        "outputs/full_rebuild_logs/event_target_books.log",
        "outputs/full_rebuild_logs/event_broker_replay_main.log",
        "outputs/full_rebuild_logs/event_broker_replay_concentrated.log",
        "outputs/full_rebuild_logs/weekly_leader_target_books.log",
        "outputs/full_rebuild_logs/weekly_leader_broker_replay_main.log",
        "outputs/full_rebuild_logs/weekly_leader_broker_replay_concentrated.log",
        "outputs/full_rebuild_logs/cost_sensitivity_main.log",
        "outputs/full_rebuild_logs/cost_sensitivity_concentrated.log",
        "outputs/full_rebuild_logs/macro_circuit_filter_main_factor25.log",
        "outputs/full_rebuild_logs/macro_circuit_filter_main_factor00.log",
        "outputs/full_rebuild_logs/macro_circuit_broker_replay_main_factor25.log",
        "outputs/full_rebuild_logs/macro_circuit_broker_replay_main_factor00.log",
        "outputs/full_rebuild_logs/regime_capacity_filter_concentrated_neutral90.log",
        "outputs/full_rebuild_logs/regime_capacity_broker_replay_concentrated_neutral90.log",
        "outputs/full_rebuild_logs/broker_position_risk_replay_main.log",
        "outputs/full_rebuild_logs/broker_position_risk_replay_concentrated.log",
        "outputs/full_rebuild_logs/broker_parabolic_risk_replay_main.log",
        "outputs/full_rebuild_logs/broker_parabolic_risk_replay_concentrated.log",
        "outputs/full_rebuild_logs/broker_execution_policy_replay_main.log",
        "outputs/full_rebuild_logs/broker_execution_policy_replay_concentrated.log",
        "outputs/full_rebuild_logs/mdd_cash_overlay_research.log",
        "outputs/full_rebuild_logs/operating_event_backtest.log",
        "outputs/full_rebuild_logs/broker_gap_attribution.log",
        "outputs/full_rebuild_logs/broker_trade_journal.log",
        "outputs/full_rebuild_logs/account_order_preview_main.log",
        "outputs/full_rebuild_logs/account_order_preview_concentrated.log",
        "outputs/full_rebuild_logs/live_trading_safety_audit.log",
        "outputs/full_rebuild_logs/live_trading_risk_controls.log",
        "outputs/full_rebuild_logs/monster_recommendations.log",
        "outputs/full_rebuild_logs/operating_snapshot.log",
        "outputs/full_rebuild_logs/user_portfolio_reports.log",
        "outputs/full_rebuild_logs/position_cleanup_review.log",
        "outputs/full_rebuild_logs/portfolio_system_guard.log",
        "outputs/full_rebuild_logs/adr_candidate_scanner.log",
        "outputs/full_rebuild_logs/system_acceptance_audit.log",
        "outputs/full_rebuild_logs/review_dispatcher.log",
        "outputs/full_rebuild_logs/review_dispatcher_self_correction.log",
        "outputs/full_rebuild_logs/account_evaluation.log",
        "outputs/full_rebuild_logs/oos_lock.log",
        "outputs/full_rebuild_logs/alpha_beta_attribution.log",
        "outputs/full_rebuild_logs/fusion_candidate_review.log",
        "outputs/full_rebuild_logs/metric_hygiene_report.log",
        "outputs/full_rebuild_logs/selection_audit.log",
        "outputs/full_rebuild_logs/dataset_coverage_audit.log",
        "outputs/full_rebuild_logs/eight_year_backtest_readiness.log",
        "outputs/full_rebuild_logs/era_aware_scoring_challenger.log",
        "outputs/full_rebuild_logs/ten_year_backtest_readiness.log",
        "outputs/full_rebuild_logs/weekly_evaluation.log",
        "outputs/full_rebuild_logs/theme_leadership_tape.log",
        "outputs/full_rebuild_logs/theme_concentration_challenger.log",
        "outputs/full_rebuild_logs/baseline_lock.log",
        "outputs/full_rebuild_logs/sec_enriched_candidate_replay.log",
        "outputs/full_rebuild_logs/market_leader_challenger.log",
        "outputs/full_rebuild_logs/superperformance_trader_replay.log",
        "outputs/full_rebuild_logs/integrated_theme_leader_crisis_replay.log",
        "outputs/full_rebuild_logs/strategy_logic_ledger.log",
        "outputs/full_rebuild_logs/sidecar_promotion_bridge.log",
        "outputs/full_rebuild_logs/decision_cadence_review.log",
        "outputs/full_rebuild_logs/patch_application_manifest.log",
        "outputs/full_rebuild_logs/auto_learning_v2.log",
        "outputs/full_rebuild_logs/winner_lifecycle.log",
        "outputs/full_rebuild_logs/winner_onset_study.log",
        "outputs/full_rebuild_logs/shakeout_breakdown_study.log",
        "outputs/full_rebuild_logs/shakeout_disclosure_reversal_study.log",
        "outputs/full_rebuild_logs/autolearning_winner_challenger.log",
        "outputs/full_rebuild_logs/policy_fusion.log",
        "tools/build_concentrated_trade_journal.py",
        "--extra-trades outputs/concentrated_trade_journal/trades.csv",
        "tools/auto_learning_promote.py --dry-run",
        "outputs/reports/main_monthly_weights.csv --period-map outputs/reports/regime_by_month.csv --price-cache cache_prices --portfolio-kind main --output-dir outputs/position_risk_weekly_validation/main",
        "--target-book outputs/reports/operating_main_target_book.csv",
        "--target-book outputs/reports/operating_concentrated_target_book.csv",
        "portfolio_policy",
        "alphaops_vnext_production",
        "approved_target_policy_path",
        "pre_broker_replay_target_override_hook",
        "--portfolio-policy",
        "--approved-target-policy-path",
        "outputs/operator_review/projected_holdings_after_integrated_target.csv",
        "outputs/operator_review/projected_holdings_after_market_leader_target.csv",
        "outputs/alphaops_vnext/",
        "outputs/full_rebuild_logs/alphaops_vnext_policy_replay.log",
        "market_leader_shadow",
        "--target-book outputs/reports/event_main_target_book.csv",
        "--target-book outputs/reports/event_concentrated_target_book.csv",
        "outputs/reports/event_*_target_book.csv",
        "outputs/event_target_books/",
        "outputs/event_broker_replay/",
        "outputs/reports/weekly_leader_*_target_book.csv",
        "outputs/weekly_leader_snapshots/",
        "outputs/weekly_leader_broker_replay/",
        "outputs/subdaily_exit_grid_wide_trailing",
        "outputs/broker_position_risk_grid_wide_trailing",
        "outputs/cost_sensitivity/",
        "outputs/trade_attribution/",
        "outputs/target_snapshots/latest_manifest.json",
        "outputs/data_readiness/summary.json",
        "outputs/main_v2_backtest/monthly_holdings.csv --period-map outputs/reports/regime_by_month.csv --price-cache cache_prices --portfolio-kind main --output-dir outputs/position_risk_weekly_validation/main_v2",
        "--output-dir outputs/subdaily_exit_grid_wide_trailing --portfolio-kind both --hard-stop-grid=disabled --trailing-stop-grid=-0.25,-0.30,-0.35,-0.45 --trailing-activation 0.30 --relative-trim-threshold -99 --relative-exit-threshold -99",
        "--output-dir outputs/broker_position_risk_grid_wide_trailing --portfolio-kind both --hard-stop-grid=disabled --trailing-stop-grid=-0.25,-0.30,-0.35,-0.45 --trailing-activation 0.30 --relative-trim-threshold -99 --relative-exit-threshold -99",
    ]:
        assert token in combined, token


def test_sidecar_promotion_hook_runs_before_primary_broker_replay() -> None:
    sidecar_tool = (ROOT / "tools" / "run_full_rebuild_sidecars.py").read_text(encoding="utf-8")
    operating_idx = sidecar_tool.index('if [ "$SIDECAR_PROFILE" = "operating_minimal" ]')
    refresh_idx = sidecar_tool.index("refresh_replay_price_cache", operating_idx)
    build_idx = sidecar_tool.index("tools/build_operating_target_books.py")
    hook_idx = sidecar_tool.index("run_sidecar_promotion_hook", build_idx)
    runtime_bind_idx = sidecar_tool.index(
        "capture_operating_runtime_source_manifest", hook_idx
    )
    readiness_idx = sidecar_tool.index("data_readiness_pre_broker.log", runtime_bind_idx)
    replay_idx = sidecar_tool.index("--target-book outputs/reports/operating_main_target_book.csv", build_idx)
    assert refresh_idx < build_idx
    assert build_idx < hook_idx < runtime_bind_idx < readiness_idx < replay_idx
    assert "build_long_crisis_inputs" in sidecar_tool
    assert "tools/run_long_crisis_dataset_builder.py" in sidecar_tool


def test_sec_enrichment_is_strict_hash_bound_and_precedes_policy_replay() -> None:
    sidecar_tool = (ROOT / "tools" / "run_full_rebuild_sidecars.py").read_text(encoding="utf-8")
    assert "--strict-source-contract" in sidecar_tool
    assert "STRICT_PIT_SOURCE_CONTRACT_READY" in sidecar_tool
    assert "source_manifest.json" in sidecar_tool
    assert "rm -f" in sidecar_tool
    assert '"$enriched" \\' in sidecar_tool
    assert "using existing enriched candidate" not in sidecar_tool
    assert sidecar_tool.count("build_sec_enriched_candidate_book") == 3

    enrichment_call = next(
        line for line in sidecar_tool.splitlines()
        if "python tools/run_sec_enriched_candidate_replay.py" in line
    )
    assert "|| true" not in enrichment_call
    readiness_calls = [
        line for line in sidecar_tool.splitlines()
        if "data_readiness_pre_broker.log" in line
    ]
    assert len(readiness_calls) == 2
    assert all("--require-policy-replay-ready" in line for line in readiness_calls)
    assert all("|| true" not in line for line in readiness_calls)
    universe_body = sidecar_tool[
        sidecar_tool.index("run_universe_health_audit()") :
        sidecar_tool.index("write_alpha_plane_measurement_status()")
    ]
    assert "--strict" in universe_body
    assert "|| true" not in universe_body
    freshness_body = sidecar_tool[
        sidecar_tool.index("run_data_freshness_contract()") :
        sidecar_tool.index("run_universe_health_audit()")
    ]
    assert "--strict-selection" in freshness_body
    assert "--freshness-contract-non-fatal" not in freshness_body
    assert "|| true" not in freshness_body
    assert sidecar_tool.count("run_required_cost_sensitivity_sidecars") == 3
    required_cost_body = sidecar_tool[
        sidecar_tool.index("run_required_cost_sensitivity_sidecars()") :
        sidecar_tool.index("capture_operating_runtime_source_manifest()")
    ]
    assert "--cost-bps-list 25 50 100" in required_cost_body
    assert "|| true" not in required_cost_body

    operating_idx = sidecar_tool.index('if [ "$SIDECAR_PROFILE" = "operating_minimal" ]')
    operating_enrichment = sidecar_tool.index("build_sec_enriched_candidate_book", operating_idx)
    operating_targets = sidecar_tool.index("tools/build_operating_target_books.py", operating_enrichment)
    operating_readiness = sidecar_tool.index("data_readiness_pre_broker.log", operating_targets)
    operating_broker = sidecar_tool.index(
        "--target-book outputs/reports/operating_main_target_book.csv",
        operating_readiness,
    )
    assert operating_enrichment < operating_targets < operating_readiness < operating_broker

    research_idx = sidecar_tool.index("refresh_replay_price_cache", operating_broker)
    research_enrichment = sidecar_tool.index("build_sec_enriched_candidate_book", research_idx)
    research_targets = sidecar_tool.index("tools/build_operating_target_books.py", research_enrichment)
    research_readiness = sidecar_tool.index("data_readiness_pre_broker.log", research_targets)
    research_broker = sidecar_tool.index(
        "--target-book outputs/reports/operating_main_target_book.csv",
        research_readiness,
    )
    assert research_enrichment < research_targets < research_readiness < research_broker


def test_subdaily_wide_trailing_grid_runs_after_primary_broker_replay() -> None:
    sidecar_tool = (ROOT / "tools" / "run_full_rebuild_sidecars.py").read_text(encoding="utf-8")
    build_idx = sidecar_tool.index("tools/build_operating_target_books.py")
    replay_idx = sidecar_tool.index("--target-book outputs/reports/operating_concentrated_target_book.csv", build_idx)
    grid_idx = sidecar_tool.index("tools/run_subdaily_exit_grid_sweep.py", replay_idx)
    broker_grid_idx = sidecar_tool.index("tools/run_broker_position_risk_grid_sweep.py", grid_idx)
    mdd_idx = sidecar_tool.index("tools/run_mdd_cash_overlay_research.py", broker_grid_idx)
    assert replay_idx < grid_idx < broker_grid_idx < mdd_idx
    grid_call = sidecar_tool[grid_idx:broker_grid_idx]
    assert "--latest-run outputs" in grid_call
    assert "--portfolio-kind both" in grid_call
    assert "--hard-stop-grid=disabled" in grid_call
    assert "--relative-trim-threshold -99" in grid_call
    broker_grid_call = sidecar_tool[broker_grid_idx:mdd_idx]
    assert "--latest-run outputs" in broker_grid_call
    assert "--portfolio-kind both" in broker_grid_call
    assert "--hard-stop-grid=disabled" in broker_grid_call
    assert "--relative-trim-threshold -99" in broker_grid_call


def test_operating_acceptance_audit_runs_after_attribution_inputs() -> None:
    sidecar_tool = (ROOT / "tools" / "run_full_rebuild_sidecars.py").read_text(encoding="utf-8")
    operating_idx = sidecar_tool.index('if [ "$SIDECAR_PROFILE" = "operating_minimal" ]')
    mdd_idx = sidecar_tool.index("tools/run_mdd_cash_overlay_research.py", operating_idx)
    trade_idx = sidecar_tool.index("tools/run_trade_attribution_analysis.py", operating_idx)
    is_idx = sidecar_tool.index("tools/run_is_attribution.py", operating_idx)
    alpha_beta_idx = sidecar_tool.index("tools/run_alpha_beta_attribution.py", operating_idx)
    fusion_idx = sidecar_tool.index("tools/run_fusion_candidate_review.py", alpha_beta_idx)
    era_idx = sidecar_tool.index("tools/run_era_leadership_sidecar.py", operating_idx)
    oos_idx = sidecar_tool.index("tools/run_oos_lock_audit.py", operating_idx)
    adr_idx = sidecar_tool.index("tools/run_adr_candidate_scanner.py", operating_idx)
    self_correction_idx = sidecar_tool.index("tools/run_self_correction_router.py", operating_idx)
    self_dispatcher_idx = sidecar_tool.index("--payloads outputs/self_correction_router/workflow_dispatch_payloads.json", self_correction_idx)
    acceptance_idx = sidecar_tool.index("tools/run_system_acceptance_audit.py", operating_idx)
    dispatcher_idx = sidecar_tool.index("--payloads outputs/system_acceptance_audit/workflow_dispatch_payloads.json", acceptance_idx)
    assert mdd_idx < acceptance_idx
    assert trade_idx < acceptance_idx
    assert is_idx < acceptance_idx
    assert is_idx < alpha_beta_idx < acceptance_idx
    assert alpha_beta_idx < fusion_idx < acceptance_idx
    assert era_idx < acceptance_idx
    assert oos_idx < acceptance_idx
    assert adr_idx < acceptance_idx
    assert self_correction_idx < self_dispatcher_idx < acceptance_idx
    assert acceptance_idx < dispatcher_idx
    self_correction_call = sidecar_tool[self_correction_idx:acceptance_idx]
    assert "--latest-run outputs" in self_correction_call
    assert '--ref "${GITHUB_REF_NAME:-master}"' in self_correction_call
    assert '--repo "${GITHUB_REPOSITORY:-wscha231/r1000-quant-engine}"' in self_correction_call
    assert "--output-dir outputs/review_dispatcher_self_correction" in self_correction_call


def test_fast_replay_workflow_uses_artifacts_not_full_rebuild() -> None:
    text = REPLAY_WORKFLOW.read_text(encoding="utf-8")
    import yaml

    workflow = yaml.safe_load(text)
    steps = workflow["jobs"]["replay_sidecars"]["steps"]
    assert all(len(step.get("run", "")) <= 21000 for step in steps)
    replay = next(step for step in steps if step.get("name") == "Run fast replay sidecars")
    assert replay["run"] == "bash tools/run_alphaops_replay_sidecars.sh"
    assert replay["env"]["DECISION_TIME_UTC"] == "${{ inputs.decision_time_utc }}"
    script = (ROOT / "tools" / "run_alphaops_replay_sidecars.sh").read_text(encoding="utf-8")
    assert "${{" not in script
    assert '--decision-time-utc "$DECISION_TIME_UTC"' in script
    text += "\n" + script
    for token in [
        "AlphaOps Replay Sidecars",
        "source_run_id",
        "gh run download",
        "tools/build_replay_price_cache.py",
        "tools/build_operating_target_books.py",
        "tools/run_alphaops_vnext_policy_replay.py",
        "tools/build_event_target_books.py",
        "tools/build_weekly_leader_target_books.py",
        "tools/archive_target_snapshots.py",
        "tools/run_broker_trade_journal.py",
        "tools/run_account_order_preview.py",
        "tools/run_live_trading_safety_audit.py",
        "tools/run_live_trading_risk_controls.py",
        "tools/run_monster_recommendation_bridge.py",
        "tools/run_operating_snapshot.py",
        "tools/run_user_portfolio_reports.py",
        "tools/run_user_current_report.py",
        "tools/run_position_cleanup_review.py",
        "tools/run_patch_application_manifest.py",
        "--account-mode simulated",
        "tools/run_account_evaluation.py",
        "tools/audit_data_readiness.py",
        "tools/run_broker_position_risk_replay.py",
        "tools/run_broker_execution_policy_replay.py",
        "tools/run_broker_gap_attribution.py",
        "collector-cache--${{ runner.os }}-",
        "Run this workflow from a branch that contains the AlphaOps replay tools",
        "restored price cache files",
        "refreshing missing/stale replay price cache",
        "--required-tickers SPY QQQ",
        "--refresh-stale-days 2",
        "Restore evidence overlays from Google Drive",
        "outputs/sec_institutional_signals",
        "outputs/sec_ownership_signals",
        "data_pit/sec",
        "data_pit/etf_holdings",
        "data_pit/macro",
        "sec_evidence_restore_manifest.json",
        "using restored enriched candidate book for vNext",
        "built enriched candidate book for vNext",
        "outputs/reports/main_monthly_weights.csv",
        "outputs/reports/operating_main_target_book.csv",
        "outputs/reports/operating_concentrated_target_book.csv",
        "outputs/reports/operating_target_books_*",
        "outputs/reports/operating_*_target_book_regime_capacity*.csv",
        "outputs/reports/operating_*_target_book_macro*.csv",
        "portfolio_policy",
        "alphaops_vnext_production",
        "--portfolio-policy \"$PORTFOLIO_POLICY\"",
        "source_vnext_official_main_target_book.csv",
        "candidate_replay_book missing; restoring archived vNext official operating target books",
        "alphaops_vnext_production requires candidate_replay_book or archived official vNext target books",
        "sync_replay_to_gdrive",
        "inputs.sync_replay_to_gdrive",
        "run_extended_research_sidecars",
        "inputs.run_extended_research_sidecars",
        "leader_gate_enabled",
        "cycle_leadership_mask_enabled",
        "PHASE_LEADER_GATE_ENABLED",
        "PHASE_CYCLE_LEADERSHIP_MASK_ENABLED",
        "skipping extended research sidecars",
        "outputs/sec_enriched_candidate_replay/candidate_replay_book_sec_enriched.csv",
        "!outputs/alphaops_vnext/lane_scores_history.csv",
        "!outputs/alphaops_vnext/rejected_by_reason.csv",
        "Upload extended replay research artifact",
        "outputs/alphaops_vnext/",
        "outputs/full_rebuild_logs/alphaops_vnext_policy_replay.log",
        "outputs/target_snapshots/",
        "outputs/data_readiness/",
        "outputs/sec_enriched_candidate_replay/summary.json",
        "outputs/reports/dataset_coverage_audit.*",
        "outputs/reports/regime_by_month.csv",
        "outputs/position_risk_weekly_validation/main",
        "outputs/position_risk_weekly_validation/main_v2",
        "tools/run_broker_ledger_replay.py",
        "--target-book outputs/reports/operating_main_target_book.csv",
        "--target-book outputs/reports/operating_concentrated_target_book.csv",
        "--target-book outputs/reports/main_monthly_weights.csv",
        "--target-book outputs/reports/concentrated_strategy_holdings.csv",
        "--target-book outputs/reports/event_main_target_book.csv",
        "--target-book outputs/reports/event_concentrated_target_book.csv",
        "outputs/reports/event_*_target_book.csv",
        "outputs/event_target_books/",
        "outputs/event_broker_replay/",
        "outputs/reports/weekly_leader_*_target_book.csv",
        "outputs/weekly_leader_snapshots/",
        "outputs/weekly_leader_broker_replay/",
        "outputs/cost_sensitivity/",
        "outputs/trade_attribution/",
        "outputs/full_rebuild_logs/event_target_books.log",
        "outputs/full_rebuild_logs/event_broker_replay_main.log",
        "outputs/full_rebuild_logs/event_broker_replay_concentrated.log",
        "outputs/full_rebuild_logs/weekly_leader_target_books.log",
        "outputs/full_rebuild_logs/weekly_leader_broker_replay_main.log",
        "outputs/full_rebuild_logs/weekly_leader_broker_replay_concentrated.log",
        "outputs/full_rebuild_logs/cost_sensitivity_main.log",
        "outputs/full_rebuild_logs/cost_sensitivity_concentrated.log",
        "tools/run_operating_event_backtest.py",
        "outputs/operating_event_backtest/",
        "outputs/broker_position_risk_replay/",
        "outputs/broker_parabolic_risk_replay/",
        "outputs/legacy_monthly_broker_replay/",
        "outputs/broker_execution_policy_replay/",
        "outputs/broker_gap_attribution/",
        "outputs/broker_trade_journal/",
        "outputs/account_ledger_preview/",
        "outputs/live_trading_safety/",
        "outputs/live_trading_risk_controls/",
        "outputs/monster_recommendations/",
        "outputs/operating_snapshot/",
        "outputs/user_portfolio_reports/",
        "outputs/user_current/",
        "outputs/operator_review/",
        "outputs/account_evaluation/",
        "outputs/metric_hygiene/",
        "outputs/full_rebuild_logs/target_snapshot_archive.log",
        "outputs/full_rebuild_logs/data_readiness.log",
        "tools/run_theme_leadership_tape.py",
        "tools/run_theme_concentration_challenger.py",
        "tools/run_portfolio_goal_search.py",
        "tools/run_account_evaluation.py",
        "tools/run_metric_hygiene_report.py",
        "tools/run_portfolio_system_guard.py",
        "tools/create_healthy_baseline_lock.py",
        "tools/run_long_crisis_dataset_builder.py",
        "tools/run_long_crisis_signal_learning.py",
        "tools/run_long_crisis_threshold_search.py",
        "tools/run_sec_enriched_candidate_replay.py",
        "tools/run_superperformance_trader_replay.py",
        "tools/run_integrated_theme_leader_crisis_replay.py",
        "tools/run_strategy_logic_ledger.py",
        "tools/run_patch_application_manifest.py",
        "research_runs/${SAFE_BRANCH}/${GITHUB_RUN_ID}/replay_outputs",
        "outputs/baseline_lock/",
        "outputs/sec_enriched_candidate_replay/",
        "outputs/superperformance_trader_replay/",
        "outputs/integrated_theme_leader_crisis_replay/",
        "outputs/strategy_logic_ledger/",
        "outputs/patch_application_manifest.json",
        "outputs/full_rebuild_logs/integrated_theme_leader_crisis_replay.log",
        "outputs/full_rebuild_logs/superperformance_trader_replay.log",
        "outputs/full_rebuild_logs/strategy_logic_ledger.log",
        "outputs/full_rebuild_logs/patch_application_manifest.log",
        "outputs/full_rebuild_logs/position_cleanup_review.log",
        "outputs/full_rebuild_logs/metric_hygiene_report.log",
        "BASE_SRC=\"$(find source_artifacts -type f -name backtest_metrics.json -print -quit | xargs -r dirname)\"",
        "base source=$BASE_SRC",
        "CANDIDATE_SRC=\"$(dirname \"$(dirname \"$CANDIDATE_BOOK\")\")\"",
        "SOURCE_REPORT_CANDIDATE_BOOK=\"$(find source_artifacts -type f -path '*/reports/candidate_replay_book.csv' -print -quit)\"",
        "SOURCE_ENRICHED_CANDIDATE_BOOK=\"$(find source_artifacts -type f -path '*/sec_enriched_candidate_replay/candidate_replay_book_sec_enriched.csv' -print -quit)\"",
        "CANDIDATE_BOOK=\"${SOURCE_ENRICHED_CANDIDATE_BOOK:-${SOURCE_REPORT_CANDIDATE_BOOK:-$REPO_FALLBACK_CANDIDATE_BOOK}}\"",
        "REPO_FALLBACK_CANDIDATE_BOOK=\"$(find cloud_results/full_rebuild/failed_runs -type f -path \"*/${{ inputs.source_run_id }}_*/reports/candidate_replay_book.csv\" -print -quit 2>/dev/null || true)\"",
        "selected source with replay candidate",
        "policy replay may restore archived target books",
        "using restored enriched candidate book for vNext",
        "using base candidate book for vNext",
        "continue-on-error: true",
    ]:
        assert token in text, token
    for forbidden in [
        "python run_local.py --full",
        "Refresh SEC companyfacts bulk archive",
        "Full Rebuild START",
        "rm -f outputs/sec_enriched_candidate_replay/candidate_replay_book_sec_enriched.csv",
    ]:
        assert forbidden not in text, forbidden


def test_free_data_lake_workflow_restores_drive_and_runs_proxy_replay() -> None:
    text = FREE_DATA_WORKFLOW.read_text(encoding="utf-8")
    for token in [
        "Free Data Lake Bootstrap",
        "tools/run_free_data_lake_bootstrap.py",
        "tools/run_free_data_engine_validation.py",
        "tools/check_10y_backtest_readiness.py",
        '--ref "${GITHUB_REF_NAME:-master}"',
        '--repo "${GITHUB_REPOSITORY:-wscha231/r1000-quant-engine}"',
        "data_raw/free",
        "data_pit/free",
        "manifests/free_data",
        "cache_prices",
        "companyfacts.zip",
        "GOOGLE_SERVICE_ACCOUNT_KEY",
        "RCLONE_CONFIG_GDRIVE",
        "gdrive_smoke_test",
        "run_proxy_replay",
        "tools/run_broker_ledger_replay.py",
        "outputs/free_data_proxy_backtest/",
        "outputs/free_data_engine_validation/",
        "outputs/ten_year_backtest_readiness/",
        "data_pit/free/coverage_audit.json",
        "manifests/free_data/latest_manifest.json",
        "SAFE_BRANCH",
        "research_runs/${SAFE_BRANCH}/${GITHUB_RUN_ID}/free_data_lake_bootstrap",
        "research_runs/${SAFE_BRANCH}/${GITHUB_RUN_ID}/ten_year_backtest_readiness",
    ]:
        assert token in text, token
    for forbidden in [
        "git commit",
        "python run_local.py --full",
    ]:
        assert forbidden not in text, forbidden


def test_free_data_daily_workflow_updates_metrics_after_close() -> None:
    text = FREE_DATA_DAILY_WORKFLOW.read_text(encoding="utf-8")
    for token in [
        "Free Data Daily Update",
        "schedule:",
        "30 0 * * 2-6",
        "tools/run_daily_market_session_gate.py",
        "outputs/free_data_daily_update/market_gate.json",
        "outputs/free_data_daily_update/operating_status.json",
        "--min-close-age-minutes 90",
        "--max-close-age-hours 18",
        "SKIPPED",
        "WAITING",
        "if-no-files-found: error",
        "tools/run_free_data_lake_bootstrap.py",
        "price-mode target_books",
        "tools/run_broker_ledger_replay.py",
        "outputs/free_data_proxy_backtest/",
        "tools/run_free_data_engine_validation.py",
        "tools/check_10y_backtest_readiness.py",
        '--ref "${GITHUB_REF_NAME:-master}"',
        '--repo "${GITHUB_REPOSITORY:-wscha231/r1000-quant-engine}"',
        "outputs/free_data_engine_validation/",
        "outputs/ten_year_backtest_readiness/",
        "CAGR",
        "MaxDD",
        "sec_companyfacts",
        "SEC_COMPANYFACTS",
        "--sec-companyfacts",
        "--sec-max-age-days",
    ]:
        assert token in text, token
    for forbidden in [
        "python run_local.py --full",
        "git commit",
        'sched["market_close"].max()',
    ]:
        if forbidden in text:
            raise AssertionError(forbidden)


def test_daily_autolearning_installs_market_calendar_and_remains_report_only() -> None:
    text = DAILY_AUTOLEARNING_WORKFLOW.read_text(encoding="utf-8")
    for token in [
        "AutoLearning Scan (Manual)",
        "contents: read",
        "pandas-market-calendars",
        "tools/run_autolearning_winner_challenger.py",
        "outputs/autolearning_winner_challenger/",
    ]:
        assert token in text, token
    for forbidden in [
        "contents: write",
        "git commit",
        "git push",
    ]:
        assert forbidden not in text, forbidden


def test_data_readiness_preflight_workflow_restores_drive_and_audits_without_full_rebuild() -> None:
    text = DATA_PREFLIGHT_WORKFLOW.read_text(encoding="utf-8")
    for token in [
        "Data Readiness Preflight",
        "workflow_run:",
        'workflows: ["Free Data Daily Update"]',
        "branches: [master]",
        "types: [completed]",
        "github.event.workflow_run.head_repository.full_name == github.repository",
        "github.event.workflow_run.path == '.github/workflows/free_data_daily_update.yml'",
        "source-completion-event",
        'SOURCE_ARGS+=(--source-completion-event "$SOURCE_COMPLETION_EVENT")',
        "actions: read",
        "persist-credentials: false",
        "set -euo pipefail",
        "tools/audit_data_readiness.py",
        "cache_prices",
        "data_raw/free",
        "data_pit/free",
        "data_pit/sec",
        "data_pit/etf_holdings",
        "data_pit/macro",
        "manifests/free_data",
        "LATEST_RUN_INPUT",
        "restore_requested_latest_run",
        'restore_requested_latest_run "$LATEST_RUN_INPUT"',
        "skip unsafe latest_run restore path",
        "companyfacts.zip",
        "sec_companyfacts",
        "sec_max_age_days",
        "Refresh SEC companyfacts when requested",
        "tools/refresh_companyfacts_bulk.py",
        "sec_companyfacts_refresh.log",
        "rclone copyto data_raw/free/sec/companyfacts.zip",
        "outputs/data_readiness/",
        "outputs/full_rebuild_logs/data_readiness.log",
        "data-readiness-preflight-${{ github.run_id }}",
        "research_runs/${SAFE_BRANCH}/${GITHUB_RUN_ID}/data_readiness",
        "RCLONE_CONFIG_GDRIVE",
        "GOOGLE_SERVICE_ACCOUNT_KEY",
    ]:
        assert token in text, token
    assert "  schedule:" not in text
    assert "github.event.workflow_run.conclusion == 'success'" not in text
    assert "github.event_name == 'workflow_dispatch' && inputs.sec_companyfacts" in text
    assert "contents: write" not in text
    assert "ref: ${{ github.event.workflow_run.head_sha }}" not in text


def test_data_readiness_source_completion_binds_exact_run_and_preserves_skips() -> None:
    import copy
    import hashlib
    import io
    import zipfile
    from datetime import datetime, timezone

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from tools.audit_data_readiness import source_completion_receipt

    repository = {"id": 22, "full_name": "wscha231/r1000-quant-engine", "default_branch": "master"}
    run = {
        "id": 9, "run_attempt": 1, "head_sha": "a" * 40, "head_branch": "master",
        "name": "Free Data Daily Update", "path": ".github/workflows/free_data_daily_update.yml",
        "event": "schedule", "status": "completed", "conclusion": "success",
        "created_at": "2026-12-01T01:00:00Z", "updated_at": "2026-12-01T02:00:00Z",
        "repository": repository, "head_repository": repository,
    }
    marker = {
        "schema": "a1-managed-no-capture-v1", "status": "SKIP_MARKET_WINDOW",
        "run_id": 9, "run_attempt": 1, "source_sha": "a" * 40,
        "observed_at_utc": "2026-12-01T01:15:00Z", "phase": "BEFORE_CREDENTIALS",
        "provider_requests": 0, "drive_requests": 0, "dispatches": 0,
        "collection_enabled": False, "source_admission": False, "pit_verified": False,
        "economic_authority": False,
    }

    class FixtureGitHub:
        def __init__(self, source_run, result, meter):
            self.run = source_run
            self.paths = []
            archive = io.BytesIO()
            with zipfile.ZipFile(archive, "w") as output:
                output.writestr("managed_result.json", json.dumps(result))
                output.writestr("managed_meter.json", json.dumps(meter))
                output.writestr("do_not_execute.py", "raise RuntimeError('artifact code must never execute')")
            self.raw = archive.getvalue()
            self.digest = "sha256:" + hashlib.sha256(self.raw).hexdigest()
            self.artifact = {
                "id": 10, "name": "a1-managed-ohlcv-9", "expired": False,
                "size_in_bytes": len(self.raw), "digest": self.digest,
                "created_at": "2026-12-01T01:30:00Z",
                "workflow_run": {"id": 9, "head_sha": source_run["head_sha"], "head_branch": "master",
                                 "repository_id": 22, "head_repository_id": 22},
            }

        def json(self, path):
            self.paths.append(path)
            if path == "/actions/runs/9":
                return self.run
            if path == f"/actions/runs/9/attempts/{self.run['run_attempt']}/jobs?per_page=100":
                if getattr(self, "bad_jobs", False):
                    return {"total_count": 2, "jobs": []}
                jobs = [{"id": i + 1, "name": name, "run_id": 9, "run_attempt": self.run["run_attempt"],
                         "head_sha": self.run["head_sha"], "status": "completed",
                         "conclusion": self.run["conclusion"]}
                        for i, name in enumerate(("daily_update", "Managed A1 private OHLCV refresh"))]
                return {"total_count": len(jobs), "jobs": jobs}
            if path == "/actions/runs/9/artifacts?per_page=100":
                return {"total_count": 1, "artifacts": [self.artifact]}
            raise AssertionError(f"unexpected or latest-run fallback request: {path}")

        def archive(self, artifact_id, destination, limit):
            assert artifact_id == 10 and len(self.raw) <= limit
            destination.write_bytes(self.raw)
            return self.digest

    def observe(result=marker, meter=None, *, change_run=None, change_event=None, bad_digest=False, bad_jobs=False):
        source_run = copy.deepcopy(run)
        if change_run:
            source_run.update(change_run)
        fixture = FixtureGitHub(source_run, result, result if meter is None else meter)
        fixture.bad_jobs = bad_jobs
        if bad_digest:
            fixture.artifact["digest"] = "sha256:" + "f" * 64
        event = {"action": "completed", "repository": repository, "workflow_run": copy.deepcopy(source_run)}
        if change_event:
            event["workflow_run"].update(change_event)
        with tempfile.TemporaryDirectory(prefix="preflight-completion-test-") as folder:
            event_path = Path(folder) / "event.json"
            event_path.write_text(json.dumps(event), encoding="utf-8")
            receipt = source_completion_receipt(event_path, client=fixture,
                now=datetime(2026, 12, 1, 3, tzinfo=timezone.utc), expected_session="2026-11-30")
            assert not (Path(folder) / "do_not_execute.py").exists()
        assert not any("/actions/workflows/" in path for path in fixture.paths)
        for key in ("data_ready", "restored_inputs_bound_to_source", "source_admission", "pit_verified",
                    "economic_authority", "dispatch"):
            assert receipt[key] is False, (key, receipt)
        return receipt

    skipped = observe()
    assert skipped["status"] == "SKIP_MARKET_WINDOW", skipped
    assert skipped["artifact_hash_verified"] is True
    assert skipped["trigger"]["run_id"] == 9 and skipped["trigger"]["head_sha"] == "a" * 40
    assert skipped["managed_generation"]["checkpoint_sha256"] is None
    assert observe(change_event={"head_sha": "b" * 40})["status"] == "BLOCKED_SOURCE_COMPLETION"
    assert observe(change_run={"head_repository": {"full_name": "someone/fork"}})["status"] == "BLOCKED_SOURCE_COMPLETION"
    assert observe(change_run={"event": "pull_request"})["status"] == "BLOCKED_SOURCE_COMPLETION"
    assert observe(change_run={"run_attempt": 2})["status"] == "UNVERIFIED_RUN_ATTEMPT"
    assert observe(bad_digest=True)["status"] == "BLOCKED_SOURCE"
    malformed_jobs = observe(bad_jobs=True)
    assert malformed_jobs["status"] == "BLOCKED_SOURCE", malformed_jobs
    assert malformed_jobs["reason"] == "forward_job_list_incomplete", malformed_jobs
    assert observe(change_run={"conclusion": "failure"})["status"] == "UPSTREAM_FAILED"

    checkpoint = {"status": "REFRESH_CHECKPOINT_VERIFIED", "session": "2026-11-30",
                  "checkpoint_sha256": "c" * 64, "source_admission": False,
                  "pit_verified": False, "economic_authority": False}
    meter = {"schema": "a1-sip-campaign-meter-v1", "run_id": 9, "run_attempt": 1,
             "source_sha": "a" * 40, "finalized": True, "status": "COMPLETE",
             "managed_checkpoint_sha256": "c" * 64, "source_admission": False,
             "pit_verified": False, "economic_authority": False}
    current = observe(checkpoint, meter)
    assert current["status"] == "MANAGED_CHECKPOINT_REPORTED_FOR_SESSION", current
    assert current["managed_generation"]["checkpoint_sha256"] == "c" * 64
    assert observe(dict(checkpoint, session="2026-11-27"), meter)["status"] == "STALE"


def test_daily_operating_selection_refresh_workflow_updates_fresh_data_contract() -> None:
    text = DAILY_OPERATING_WORKFLOW.read_text(encoding="utf-8")
    for token in [
        "Daily Operating Selection Refresh",
        "15 1 * * 2-6",
        "force_run",
        "strict_selection",
        "allow_risk_outcome_genesis_bootstrap",
        "allow_quarantined_legacy_outcome_parent",
        "Reject risk-outcome migration authority in ordinary daily",
        "use a separately reviewed migration-only workflow",
        "LATEST_RUN_INPUT",
        "hydrate outputs/ from requested latest_run",
        "cache_prices",
        "data_pit/sec",
        "data_pit/etf_holdings",
        "data_pit/macro",
        "Refresh current price cache",
        "Build daily market snapshot",
        "Label restored-target revaluation input",
        "Build operating target books",
        "tools/build_replay_price_cache.py",
        "tools/build_daily_market_snapshot.py",
        "outputs/portfolio_latest.csv",
        "outputs/concentrated_portfolio_latest.csv",
        "timeout 8m python tools/build_replay_price_cache.py",
        "timeout 10m python tools/build_daily_market_snapshot.py",
        "outputs/daily_market_snapshot/",
        "data_pit/free/market_snapshot/",
        "data_raw/free/market_snapshot/",
        "outputs/full_rebuild_logs/daily_market_snapshot.log",
        "daily market snapshot failed or timed out",
        "tools/build_operating_target_books.py",
        "timeout 3m python tools/build_operating_target_books.py",
        "tools/run_sec_enriched_candidate_replay.py",
        "timeout 8m python tools/run_sec_enriched_candidate_replay.py",
        "using restored SEC-enriched candidate replay",
        "SEC-enriched candidate replay failed or timed out",
        "daily_sec_enriched_candidate_replay.log",
        "restored_target_revaluation_candidate_book.csv",
        "RESTORED_TARGET_REVALUATION_ONLY",
        "same_close_selector_recomputed",
        "daily_candidate_source",
        "LAST_NYSE_SESSION_DATE",
        "tools/run_daily_market_session_gate.py",
        "--min-close-age-minutes 90",
        "--max-close-age-hours 18",
        "Record completed market session gate",
        "tools/validate_daily_close_prices.py",
        "Require exact completed-session close prices",
        "outputs/daily_market_session_gate/",
        "close_price_coverage.json",
        "exact_close_coverage",
        "building SEC-enriched candidate replay",
        "outputs/sec_enriched_candidate_replay/",
        "--require-current-latest-target",
        "--required-tickers SPY QQQ SMH SOXX",
        '--refresh-through-date "$LAST_NYSE_SESSION_DATE"',
        "--max-scored 0",
        "Refresh daily macro snapshot",
        "tools/macro_daily_snapshot.py",
        "--out-dir data_pit/macro",
        "data_pit/macro/latest.json",
        "data_raw/free/macro/daily_snapshot/latest.json",
        "outputs/full_rebuild_logs/daily_macro_snapshot.log",
        "tools/audit_data_readiness.py",
        "tools/run_data_freshness_contract.py",
        "--require-current-operating-books",
        "--source-context daily_operating_refresh",
        "outputs/data_freshness_contract/",
        "outputs/daily_operating_selection_refresh/",
        "Ensure review-only forward paper bootstrap",
        "tools/bootstrap_run287_daily_paper_accounts.py",
        "outputs/daily_simulated_fill_ledger/bootstrap/main_account.json",
        "outputs/daily_simulated_fill_ledger/bootstrap/concentrated_account.json",
        "daily_paper_bootstrap.log",
        "--expected-seed-date 2026-07-13",
        "--starting-capital 100000",
        "tools/run_daily_simulated_fill_ledger.py",
        "--decision-time-utc \"$DECISION_CUTOFF_UTC\"",
        "--security-lifecycle-events data_static/run287_exact_packet/security_lifecycle_events.csv",
        "outputs/daily_simulated_fill_ledger/",
        "daily_simulated_fill_ledger.log",
        "paper_archive/run287_daily_simulated_fill_ledger",
        "tools/build_run287_holding_risk_watch.py",
        "outputs/holding_risk_watch/",
        "daily_holding_risk_watch.log",
        "paper_archive/run287_holding_risk_watch",
        "tools/run_run287_exact_packet_upstream.py",
        "outputs/run287_exact_packet_upstream/",
        "outputs/run287_exact_packet_input_sources/",
        "daily_run287_exact_packet_upstream.log",
        "--attempt-id \"${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}\"",
        "--allow-network",
        "run287_exact_static_archive_v1.zip",
        "66ca4b6a6a61cb7e9a3a47e2f6d26aa42f30a9b96a25d07699c6cdeb8faf1d84",
        "tools/restore_run287_exact_static_archive.py",
        "run287_research_static",
        "research_static/run287_exact_static_archive_v1.zip",
        "git fetch --no-tags --depth=1 origin 15176",
        "feature_store/scored_oos_latest.parquet",
        "restore_dir models models",
        "restore_file data_raw/sec/company_tickers.json data_raw/free/sec/company_tickers.json",
        "tools/build_run287_exact_packet_input_registry.py",
        "outputs/run287_exact_packet_input_registry/",
        "run287_exact_packet_input_sources/source_bundle.json",
        "daily_run287_exact_packet_input_registry.log",
        "tools/run_run287_exact_packet_producer.py",
        "outputs/run287_exact_packet_producer/",
        "run287_exact_packet_input_registry/registry.json",
        "daily_run287_exact_packet_producer.log",
        "tools/build_run287_same_close_target_books.py",
        "outputs/run287_same_close_decision/",
        "daily_run287_same_close_target_books.log",
        "--suppress-new-orders",
        "zero new orders generated",
        "run287_current_selector_no_write_exact_close_",
        "run287_candidate_risk_watch_exact_close_",
        "exact_packet_ready",
        "tools/archive_run287_decision_observation.py",
        "outputs/run287_decision_observation_archive/",
        "daily_run287_decision_observation_archive.log",
        "Restore verified risk-outcome accepted head",
        "tools/manage_run287_risk_outcome_accepted_heads.py",
        "paper_archive/run287_risk_outcome_accepted_heads",
        "outputs/run287_risk_outcome_parent_accepted/manifest.json",
        "outputs/run287_risk_outcome_accepted_head_bundles",
        "outputs/run287_risk_outcome_accepted_head_manifests",
        "tools/build_run287_risk_outcome_parent_preflight.py",
        "outputs/run287_risk_outcome_parent_preflight/receipt.json",
        "daily_run287_risk_outcome_parent_preflight.log",
        "--immutable-head-selection \"$PAPER_INTEGRITY_SELECTION_EVIDENCE\"",
        "--verifier-receipt-output \"$PAPER_INTEGRITY_VERIFIER_RECEIPT\"",
        "--safe-diagnostic-copy-source \"$PAPER_INTEGRITY_SOURCE\"",
        "--safe-diagnostic-copy-output \"$PAPER_INTEGRITY_DIAGNOSTIC_COPY\"",
        "--paper-integrity-verifier-receipt \"$PAPER_INTEGRITY_VERIFIER_RECEIPT\"",
        "--paper-immutable-head-selection \"$PAPER_INTEGRITY_SELECTION_EVIDENCE\"",
        "--paper-integrity outputs/daily_simulated_fill_ledger/snapshot_integrity.json",
        "daily_paper_preflight_snapshot_integrity.json",
        "PAPER_INTEGRITY_SOURCE_SHA_BEFORE",
        '"$PAPER_INTEGRITY_SOURCE_SHA_BEFORE" = "$PAPER_INTEGRITY_SOURCE_SHA_AFTER"',
        '"$PAPER_INTEGRITY_SOURCE_SHA_FINAL" != "$PAPER_INTEGRITY_COPY_SHA"',
        "preflight manifest diagnostic copy is not byte-exact",
        "--remote-head-discovery-confirmed",
        '--remote-committed-head-count "${REMOTE_COMMITTED_HEAD_COUNT}"',
        '--remote-legacy-outcome-state "${REMOTE_LEGACY_OUTCOME_STATE}"',
        '--event-name "${GITHUB_EVENT_NAME}"',
        '--source-run-attempt "${GITHUB_RUN_ATTEMPT}"',
        '--source-job-key "${GITHUB_JOB}"',
        "quarantined invalid GitHub-cache accepted head",
        "transient paper-archive discovery failure",
        "authoritative configured-base absence confirmed; first bootstrap may create it",
        "authoritative outcome configured-base absence confirmed; first bootstrap may create it",
        'rclone lsf "gdrive:" --dirs-only',
        "PAPER_CANONICAL_REMOTE_STATE=PROVEN_PRESENT",
        "PAPER_CANONICAL_REMOTE_STATE=PROVEN_ABSENT",
        "PAPER_DURABLE_RESTORE_MODE=UNAVAILABLE",
        "PAPER_DURABLE_RESTORE_MODE=IMMUTABLE_HEAD",
        "PAPER_DURABLE_RESTORE_MODE=VERIFIED_CANONICAL",
        "PAPER_DURABLE_RESTORE_MODE=VERIFIED_LEGACY_MIGRATION_SOURCE",
        "assert_remote_canonical_absent",
        "canonical Drive state appeared after authoritative absence preflight",
        "transient paper-head listing failure",
        "discard partial remote view and use only verified cache state",
        "authoritative Drive head discovery is unavailable",
        "cached accepted-state manifest has no complete verified bundle or authoritative remote commit",
        "cached accepted-publication marker is absent from the complete verified cache/remote union",
        "authoritative legacy outcome archive could not be fetched exactly",
        "outcome genesis requires proven absence of authoritative legacy state",
        'PREFLIGHT_EXIT="${PIPESTATUS[0]}"',
        'exit "$PREFLIGHT_EXIT"',
        "allow_verified_paper_canonical_head_bootstrap",
        "ALLOW_VERIFIED_PAPER_CANONICAL_HEAD_BOOTSTRAP",
        "run287-verified-paper-canonical-bootstrap-v1",
        "EXPLICIT_ONE_TIME_MIGRATION_AUTHORIZED",
        "explicitly adopted integrity-valid pre-head Drive canonical",
        "PAPER_VERIFIED_CANONICAL_BOOTSTRAP_PENDING",
        "migration evidence mismatch",
        "committed explicitly attested pre-head canonical in the verified immutable chain",
        "persist_immutable_paper_head",
        "--select-immutable-heads-root",
        "--install-immutable-heads-root",
        "select_head_set \"$PAPER_PROSPECTIVE_HEADS\"",
        "committed immutable terminal differs from local state",
        "immutable terminal changed during canonical mirror publication",
        "ignore incomplete uncommitted immutable head",
        "--exclude snapshot_integrity.json",
        '"$remote_head/snapshot_integrity.json"',
        "daily_run287_outcome_parent_paper_continuity.json",
        "ACCEPTED_OUTCOME_PAPER_IS_ANCESTOR",
        "ancestor_snapshot_hashes",
        "persist_immutable_outcome_head",
        "Freeze accepted risk-outcome parent",
        "tools/build_run287_risk_outcome_parent_anchor.py",
        "outputs/run287_risk_outcome_parent_anchor/anchor.json",
        "daily_run287_risk_outcome_parent_anchor.log",
        "--parent-accepted-manifest",
        "--expected-parent-accepted-manifest-sha256",
        "--allow-quarantined-legacy-parent",
        "--parent-anchor outputs/run287_risk_outcome_parent_anchor/anchor.json",
        "--expected-prior-invocation-summary-sha256",
        "Resolve append-only forward outcomes",
        "tools/resolve_run287_risk_outcomes.py",
        "Build runtime operating scorecard",
        "tools/build_run287_operating_scorecard.py",
        '--expected-session-date "$LAST_NYSE_SESSION_DATE"',
        "READY_LATEST_CLOSE_REVIEW_ONLY",
        "latest-close performance is missing, stale, or untrusted",
        "outputs/run287_operating_scorecard/",
        "daily_run287_operating_scorecard.log",
        "Evaluate single promotion and rollback gate",
        "data_static/run287_multiple_testing_approved_pointer.json",
        "READY_REVIEWED_IMMUTABLE_BUNDLE",
        "advanced promotion state lacks an approved multiple-testing bundle",
        "--multiple-testing-gate",
        "--expected-multiple-testing-gate-sha256",
        "--multiple-testing-contract",
        "--multiple-testing-experiment-ledger",
        "--multiple-testing-return-matrix",
        "--multiple-testing-promotion-state-snapshot",
        "--multiple-testing-repository-root",
        '"${MULTIPLE_TESTING_ARGS[@]}"',
        "Build post-gate operating reports",
        "outputs/user_current/10_latest_close_performance.json",
        "--require-latest-close",
        "tools/build_daily_user_current_contract.py",
        "Verify accepted publication manifest",
        "tools/build_run287_accepted_publication_manifest.py",
        "outputs/run287_accepted_publication/manifest.json",
        "id: paper_integrity",
        "id: risk_outcome_accepted_parent",
        "id: risk_outcome_parent",
        "id: risk_outcomes",
        "id: operating_scorecard",
        "id: promotion_gate",
        "id: accepted_publication",
        "promotion_gate_sha256=",
        "--expected-risk-outcome-parent-anchor-sha256",
        "--expected-promotion-gate-sha256",
        "manifest_sha256=",
        "--expected-manifest-sha256",
        "--verify-manifest",
        "Reverify accepted publication before GitHub publication",
        "Reverify accepted publication before refreshed cache",
        "id: paper_persist",
        "steps.accepted_publication.outcome == 'success'",
        "if-no-files-found: error",
        "${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}/accepted_paper_transaction",
        "paper_archive/run287_decision_observation_archive",
        "--allow-missing",
        "--require-exact-close",
        "GENERATED_AT_UTC=\"$(date -u +'%Y-%m-%dT%H:%M:%SZ')\"",
        "--available-from \"$GENERATED_AT_UTC\"",
        "catchup_price_evidence_run_id",
        "catchup_price_evidence_artifact_digest",
        "catchup_secret_scope_attestation_comment_id",
        "Restore immutable catch-up price evidence",
        "Restore validated cross-mode paper continuity cache",
        "Verify owner scope attestation for catch-up",
        "Consume owner scope attestation once",
        "Reverify one-time scope attestation before local paper transaction",
        "Enforce one-time durable scope before local paper transaction",
        "Reverify one-time scope attestation before durable persistence",
        "durable_scope_persist_preflight",
        "run287_durable_scope_persist.json",
        "run287_durable_scope_consumption_persist.json",
        "exact workflow-run lease expired before persistence start",
        "Enforce durable Drive for chronological catch-up",
        "tools/check_run287_catchup_drive_readiness.py",
        "RUN287_DURABLE_GOOGLE_SERVICE_ACCOUNT_KEY",
        "RUN287_DURABLE_RCLONE_CONFIG_GDRIVE",
        "RUN287_DURABLE_ENVIRONMENT_ATTESTATION",
        "RUN287_DURABLE_ENVIRONMENT_NAME",
        "run287_durable_scope_initial.json",
        "tools/verify_run287_catchup_scope_attestation.py",
        "tools/run287_catchup_scope_consumption.py",
        "RUN287_DURABLE_SCOPE_CONSUMPTION_COMMENT_ID",
        "--phase mutation",
        "daily-paper-continuity-v1-",
        "outputs/run287_paper_immutable_head_bundles",
        "origin_verification_mode",
        "DEFAULT_BRANCH_ANCESTOR",
        "APPROVED_LEGACY_ARTIFACT_PIN",
        "workflow_identity_verified",
        "repository_identity_verified",
        "head_lineage_verified",
        "actions/runs/${EVIDENCE_RUN_ID}",
        "actions/workflows/daily_operating_selection_refresh.yml",
        "compare/${ARTIFACT_HEAD_SHA}...${GITHUB_SHA}",
        "validate_github_compare_payload",
        "unsafe catch-up artifact archive member",
        "tools/build_run287_catchup_price_evidence.py",
        "tools/build_run287_catchup_target_evidence.py",
        "Restore immutable catch-up target evidence for legacy migration",
        "id: catchup_target_evidence",
        "env.PAPER_LEGACY_MIGRATION_PENDING == 'yes'",
        "outputs/run287_catchup_target_evidence/",
        "outputs/run287_catchup_target_evidence_status.json",
        "--price-evidence-manifest",
        "--replay-only",
        "Enforce default-branch sole writer",
        "Persist validated forward paper ledger state",
        "Reverify default head before accepted publication and cache",
        "default_head_publication_gate",
        "Reverify default head immediately before accepted cache saves",
        "default_head_cache_gate",
        "Reverify default head after accepted publication",
        "final_default_head_gate",
        "assert_current_default_head",
        "--max-fill-lag-days 7",
        "daily-operating-selection-refresh",
        "cancel-in-progress: false",
        "environment: run287-paper-durable",
        "review_only",
        "canonical_production_sync",
        "live_trading_enabled",
        "production_mutation_allowed",
        "human_approval_required",
        "source_of_truth_level",
        "tools/build_daily_user_current_contract.py",
        "outputs/user_current/02_target_weights.csv",
        "outputs/user_current/03_order_preview.csv",
        "outputs/user_current/08_rebalance_decision.json",
        "outputs/user_current/DAILY_REVIEW_ONLY.md",
        "outputs/full_rebuild_logs/daily_user_current_contract.log",
        "STRICT_SELECTION",
        'if [ "${GITHUB_EVENT_NAME}" = "workflow_dispatch" ] && [ "${STRICT_SELECTION:-false}" != "true" ]; then',
        "daily target mutation is always fail-closed",
        '--asof-date "$LAST_NYSE_SESSION_DATE"',
        "--strict-selection",
        "--readiness-gate exact_packet_preselection",
        'status.get("readiness_gate") != "exact_packet_preselection"',
        'core_coverage.get("required_for_target_mutation") is not False',
        "--freshness-status outputs/data_freshness_contract/status.json",
        "--freshness-snapshot-manifest outputs/data_freshness_contract/data_snapshot_manifest.json",
        '--expected-source-run-id "${GITHUB_RUN_ID}"',
        '--expected-source-commit-sha "${GITHUB_SHA}"',
        '--expected-source-branch "${GITHUB_REF_NAME}"',
        '--expected-source-artifact-name "daily-operating-selection-refresh-${GITHUB_RUN_ID}"',
        "fail-closed freshness mutation gate is not satisfied",
        "outputs/full_rebuild_logs/data_freshness_contract.log",
        "daily-operating-selection-refresh-${{ github.run_id }}",
        "research_runs/${SAFE_BRANCH}/${GITHUB_RUN_ID}/daily_operating_selection_refresh",
        "actions/cache/save@v4",
        "RCLONE_CONFIG_GDRIVE",
        "GOOGLE_SERVICE_ACCOUNT_KEY",
    ]:
        assert token in text, token
    for forbidden in (
        "ALLOW_RISK_OUTCOME_GENESIS_BOOTSTRAP",
        "ALLOW_QUARANTINED_LEGACY_OUTCOME_PARENT",
        "--allow-risk-outcome-genesis-bootstrap",
        "--allow-quarantined-legacy-outcome-parent",
        "PAPER_INTEGRITY_DIAGNOSTIC_TMP",
        'cp "$PAPER_INTEGRITY_SOURCE"',
    ):
        assert forbidden not in text, forbidden
    reject_migration = text.index(
        "- name: Reject risk-outcome migration authority in ordinary daily"
    )
    assert reject_migration < text.index("- name: Checkout")
    # Each deprecated authority appears once in the ordinary-daily reject gate
    # and once in the independent capture-only dispatch-shape reject gate.
    assert text.count("inputs.allow_risk_outcome_genesis_bootstrap") == 2
    assert text.count("inputs.allow_quarantined_legacy_outcome_parent") == 2
    approved_pointer = json.loads(
        (
            ROOT
            / "data_static"
            / "run287_multiple_testing_approved_pointer.json"
        ).read_text(encoding="utf-8")
    )
    assert (
        approved_pointer["schema_version"]
        == "run287-approved-multiple-testing-pointer-v1"
    )
    assert approved_pointer["status"] == "UNAVAILABLE_RESEARCH_ONLY"
    assert approved_pointer["automatic_promotion_allowed"] is False
    assert approved_pointer["production_activation_allowed"] is False
    assert approved_pointer["live_trading_enabled"] is False
    assert "--minimum-core-candidate-coverage 0.98" not in text
    price_refresh_step = text[
        text.index("- name: Refresh current price cache"):
        text.index("- name: Build daily market snapshot")
    ]
    assert "price cache refresh failed or timed out" not in price_refresh_step
    assert "||" not in price_refresh_step
    for token in (
        "set -euo pipefail",
        'rm -f "$PRICE_REFRESH_ATTEMPT" "$PRICE_REFRESH_PRIOR_MANIFEST"',
        "set +e",
        "PRICE_REFRESH_EXIT=$?",
        'PRICE_REFRESH_STATUS="failed_missing_books"',
        'PRICE_REFRESH_STATUS="failed"',
        "tools/write_run287_price_refresh_attempt.py",
        "--phase initial_current_books",
        "--exact-operating-universe",
        'exit "$PRICE_REFRESH_EXIT"',
    ):
        assert token in price_refresh_step, token
    assert 'rm -f "$PRICE_REFRESH_MANIFEST"' not in price_refresh_step
    parsed_price_refresh = extract_yaml_literal_run(
        text,
        "Refresh current price cache",
    )
    assert parsed_price_refresh.startswith("set -euo pipefail")
    assert parsed_price_refresh.index("set +e") < parsed_price_refresh.index(
        "PRICE_REFRESH_EXIT=$?"
    )
    assert parsed_price_refresh.index("PRICE_REFRESH_EXIT=$?") < (
        parsed_price_refresh.index("set -e", 1)
    )
    bash_syntax = subprocess.run(
        [bash_executable(), "-n"],
        input=parsed_price_refresh + "\n",
        text=True,
        capture_output=True,
        check=False,
    )
    assert bash_syntax.returncode == 0, bash_syntax.stderr
    evidence_upload_step = text[
        text.index("- name: Upload daily operating evidence artifact"):
        text.index("- name: Reverify accepted publication before GitHub publication")
    ]
    for token in (
        "if: always()",
        "outputs/full_rebuild_logs/daily_operating_price_cache_refresh.log",
        "outputs/full_rebuild_logs/daily_operating_price_cache_refresh_attempt.json",
        "outputs/full_rebuild_logs/daily_operating_initial_price_cache_refresh_attempt.json",
        "outputs/full_rebuild_logs/daily_operating_price_cache_refresh_prior_manifest.json",
        "cache_prices/replay_price_cache_manifest.json",
        "cache_prices/replay_price_cache_transaction.json",
    ):
        assert token in evidence_upload_step, token
    final_price_refresh_step = text[
        text.index(
            "- name: Complete exact close cache for final operating universe"
        ):
        text.index("- name: Require exact completed-session close prices")
    ]
    for token in (
        "set -euo pipefail",
        "tools/build_replay_price_cache.py",
        "outputs/reports/operating_main_target_book.csv",
        "outputs/reports/operating_concentrated_target_book.csv",
        "--account outputs/daily_simulated_fill_ledger/bootstrap/main_account.json",
        "--account outputs/daily_simulated_fill_ledger/bootstrap/concentrated_account.json",
        "--state-dir outputs/daily_simulated_fill_ledger",
        "--exact-operating-universe",
        "--required-tickers SPY QQQ SMH SOXX",
        '--refresh-through-date "$LAST_NYSE_SESSION_DATE"',
        "daily_operating_final_price_cache_refresh.log",
        "daily_operating_initial_price_cache_refresh_attempt.json",
        "tools/write_run287_price_refresh_attempt.py",
        "--phase final_operating_universe",
        "PRICE_REFRESH_EXIT=$?",
        'exit "$PRICE_REFRESH_EXIT"',
    ):
        assert token in final_price_refresh_step, token
    assert "||" not in final_price_refresh_step
    final_refresh_syntax = subprocess.run(
        [bash_executable(), "-n"],
        input=extract_yaml_literal_run(
            text,
            "Complete exact close cache for final operating universe",
        )
        + "\n",
        text=True,
        capture_output=True,
        check=False,
    )
    assert final_refresh_syntax.returncode == 0, final_refresh_syntax.stderr
    exact_close_step = text[
        text.index("- name: Require exact completed-session close prices"):
        text.index("- name: Refresh daily macro snapshot")
    ]
    for token in (
        "CATCHUP_PRICE_CACHE: ${{ steps.catchup_price_evidence.outputs.price_cache }}",
        "CATCHUP_MAIN_TARGET: ${{ steps.catchup_target_evidence.outputs.main_target }}",
        "CATCHUP_CONCENTRATED_TARGET: ${{ steps.catchup_target_evidence.outputs.concentrated_target }}",
        "CATCHUP_TARGET_MANIFEST: ${{ steps.catchup_target_evidence.outputs.target_manifest }}",
        'CLOSE_PRICE_CACHE="cache_prices"',
        'CLOSE_MAIN_TARGET="outputs/reports/operating_main_target_book.csv"',
        'CLOSE_CONCENTRATED_TARGET="outputs/reports/operating_concentrated_target_book.csv"',
        'if [ "${PAPER_CATCHUP_MODE:-no}" = "yes" ]; then',
        'CLOSE_PRICE_CACHE="${CATCHUP_PRICE_CACHE:?missing immutable catch-up price cache}"',
        'CLOSE_MAIN_TARGET="${CATCHUP_MAIN_TARGET:?missing immutable catch-up main target}"',
        'CLOSE_CONCENTRATED_TARGET="${CATCHUP_CONCENTRATED_TARGET:?missing immutable catch-up concentrated target}"',
        'CLOSE_MAIN_TARGET="outputs/daily_simulated_fill_ledger/main/effective_target_latest.csv"',
        'CLOSE_CONCENTRATED_TARGET="outputs/daily_simulated_fill_ledger/concentrated/effective_target_latest.csv"',
        'test -s "$CLOSE_PRICE_CACHE/manifest.json"',
        'test -s "${CATCHUP_TARGET_MANIFEST:?missing immutable catch-up target manifest}"',
        '--price-cache "$CLOSE_PRICE_CACHE"',
        '--target "$CLOSE_MAIN_TARGET"',
        '--target "$CLOSE_CONCENTRATED_TARGET"',
    ):
        assert token in exact_close_step, token
    assert "--price-cache cache_prices" not in exact_close_step
    drive_sync_step = text[
        text.index("- name: Sync daily operating artifact to Google Drive"):
        text.index(
            "- name: Reverify one-time scope attestation before durable persistence"
        )
    ]
    for token in (
        "RUN_JOB_STATUS: ${{ job.status }}",
        'if [ "${RUN_JOB_STATUS:-failure}" = "success" ]',
        "daily_operating_price_cache_refresh_attempt.json",
        "daily_operating_initial_price_cache_refresh_attempt.json",
        "daily_operating_price_cache_refresh_prior_manifest.json",
        "daily_operating_final_price_cache_refresh.log",
        "cache_prices/replay_price_cache_transaction.json",
        'p.get("refresh_through_date")==s',
        'p.get("common_coverage_end")==s',
        'p.get("refresh_through_exact_coverage") is True',
        'a.get("phase")=="final_operating_universe"',
        'a.get("manifest_sha256")==hashlib.sha256(raw).hexdigest()',
        "current price manifest not published",
    ):
        assert token in drive_sync_step, token
    drive_sync_syntax = subprocess.run(
        [bash_executable(), "-n"],
        input=extract_yaml_literal_run(
            text,
            "Sync daily operating artifact to Google Drive",
        )
        + "\n",
        text=True,
        capture_output=True,
        check=False,
    )
    assert drive_sync_syntax.returncode == 0, drive_sync_syntax.stderr
    paper_step = text[
        text.index("- name: Run transactional paper ledger and same-close selector"):
        text.index("- name: Verify transactional forward paper snapshot")
    ]
    for token in (
        'PAPER_MAIN_TARGET="outputs/reports/operating_main_target_book.csv"',
        'PAPER_CONCENTRATED_TARGET="outputs/reports/operating_concentrated_target_book.csv"',
        'PAPER_MAIN_TARGET="${CATCHUP_MAIN_TARGET:?missing immutable catch-up main target}"',
        'PAPER_CONCENTRATED_TARGET="${CATCHUP_CONCENTRATED_TARGET:?missing immutable catch-up concentrated target}"',
        'CATCHUP_TARGET_SOURCE_DIR="outputs/run287_catchup_target_source/${PAPER_AS_OF}"',
        'DURABLE_TARGET_SOURCE_DIR="outputs/daily_simulated_fill_ledger/replay_target_source/${PAPER_AS_OF}"',
        'PAPER_STATE_AS_OF="$(python -c',
        'if [ "$PAPER_STATE_AS_OF" = "$PAPER_AS_OF" ]; then',
        'if [ -s "$DURABLE_TARGET_SOURCE_DIR/main.csv" ]',
        'SOURCE_MAIN_TARGET="$DURABLE_TARGET_SOURCE_DIR/main.csv"',
        'SOURCE_CONCENTRATED_TARGET="$DURABLE_TARGET_SOURCE_DIR/concentrated.csv"',
        '"pre-field replay target source backfill blocked:"',
        'manifest.get("source_target_sha256")',
        'rm -f',
        '"$CATCHUP_TARGET_SOURCE_DIR/main.csv"',
        '"$CATCHUP_TARGET_SOURCE_DIR/concentrated.csv"',
        'cmp -s',
        'PAPER_MAIN_TARGET="$CATCHUP_TARGET_SOURCE_DIR/main.csv"',
        'PAPER_CONCENTRATED_TARGET="$CATCHUP_TARGET_SOURCE_DIR/concentrated.csv"',
        '--main-target "$PAPER_MAIN_TARGET"',
        '--concentrated-target "$PAPER_CONCENTRATED_TARGET"',
    ):
        assert token in paper_step, token
    for forbidden in [
        "python run_local.py --full",
        "git commit",
        "tools/run_broker_ledger_replay.py",
        'payload.get("head_commit")',
    ]:
        assert forbidden not in text, forbidden
    freshness_idx = text.index("python tools/run_data_freshness_contract.py")
    persistent_restore_idx = text.index(
        "- name: Restore persistent data and operating outputs"
    )
    catchup_target_evidence_idx = text.index(
        "- name: Restore immutable catch-up target evidence for legacy migration"
    )
    exact_close_gate_idx = text.index(
        "- name: Require exact completed-session close prices"
    )
    final_price_refresh_idx = text.index(
        "- name: Complete exact close cache for final operating universe"
    )
    durable_catchup_drive_idx = text.index(
        "- name: Enforce durable Drive for chronological catch-up"
    )
    paper_idx = text.index("python tools/run_daily_simulated_fill_ledger.py")
    accepted_parent_restore_idx = text.index(
        "- name: Restore verified risk-outcome accepted head"
    )
    outcome_parent_preflight_idx = text.index(
        "python tools/build_run287_risk_outcome_parent_preflight.py"
    )
    paper_verifier_receipt_idx = text.index(
        '--verifier-receipt-output "$PAPER_INTEGRITY_VERIFIER_RECEIPT"'
    )
    paper_diagnostic_copy_idx = text.index(
        '--safe-diagnostic-copy-source "$PAPER_INTEGRITY_SOURCE"'
    )
    paper_diagnostic_publish_idx = text.index(
        '--safe-diagnostic-copy-output '
        '"$PAPER_INTEGRITY_DIAGNOSTIC_COPY"'
    )
    paper_diagnostic_selection_idx = text.index(
        '--immutable-head-selection '
        '"$PAPER_INTEGRITY_SELECTION_EVIDENCE"',
        paper_diagnostic_copy_idx,
    )
    paper_diagnostic_initial_compare_idx = text.index(
        'cmp -s "$PAPER_INTEGRITY_SOURCE" '
        '"$PAPER_INTEGRITY_DIAGNOSTIC_COPY"'
    )
    paper_diagnostic_final_compare_idx = text.index(
        'cmp -s "$PAPER_INTEGRITY_SOURCE" '
        '"$PAPER_INTEGRITY_DIAGNOSTIC_COPY"',
        paper_diagnostic_initial_compare_idx + 1,
    )
    paper_selection_evidence_idx = text.index(
        'cp "$PAPER_IMMUTABLE_SELECTION" '
        '"$PAPER_INTEGRITY_SELECTION_EVIDENCE"'
    )
    holding_risk_idx = text.index("python tools/build_run287_holding_risk_watch.py")
    exact_upstream_idx = text.index("python tools/run_run287_exact_packet_upstream.py")
    input_registry_idx = text.index("python tools/build_run287_exact_packet_input_registry.py")
    exact_packet_idx = text.index("python tools/run_run287_exact_packet_producer.py")
    same_close_idx = text.index("python tools/build_run287_same_close_target_books.py")
    selected_paper_idx = text.index("python tools/run_daily_simulated_fill_ledger.py", paper_idx + 1)
    integrity_idx = text.index(
        "python tools/run287_paper_ledger_integrity.py", selected_paper_idx
    )
    parent_clear_idx = text.index(
        "rm -rf outputs/run287_risk_outcome_parent_anchor"
    )
    parent_idx = text.index(
        "python tools/build_run287_risk_outcome_parent_anchor.py"
    )
    decision_archive_idx = text.index("python tools/archive_run287_decision_observation.py")
    outcome_idx = text.index("python tools/resolve_run287_risk_outcomes.py", decision_archive_idx)
    scorecard_clear_idx = text.index(
        "rm -rf outputs/run287_operating_scorecard"
    )
    scorecard_idx = text.index("python tools/build_run287_operating_scorecard.py")
    promotion_clear_idx = text.index("rm -rf outputs/run287_promotion_gate")
    promotion_idx = text.index("python tools/run_run287_promotion_gate.py")
    snapshot_idx = text.index("python tools/run_operating_snapshot.py")
    accepted_clear_idx = text.index(
        "rm -rf outputs/run287_accepted_publication"
    )
    accepted_idx = text.index(
        "python tools/build_run287_accepted_publication_manifest.py"
    )
    diagnostic_upload_idx = text.index(
        "- name: Upload daily operating evidence artifact"
    )
    assert freshness_idx < paper_idx, "freshness must fail closed before any paper-ledger mutation"
    assert (
        persistent_restore_idx
        < catchup_target_evidence_idx
        < final_price_refresh_idx
        < exact_close_gate_idx
        < paper_idx
    ), (
        "legacy target evidence must be restored only after durable-state "
        "classification and before close validation or paper mutation"
    )
    assert durable_catchup_drive_idx < paper_idx, (
        "catch-up must prove durable Drive availability before any paper-ledger mutation"
    )
    assert (
        paper_selection_evidence_idx
        < accepted_parent_restore_idx
        < paper_diagnostic_copy_idx
        < paper_diagnostic_publish_idx
        < paper_diagnostic_selection_idx
        < paper_diagnostic_initial_compare_idx
        < paper_verifier_receipt_idx
        < paper_diagnostic_final_compare_idx
        < outcome_parent_preflight_idx
        < paper_idx
        < snapshot_idx
        < diagnostic_upload_idx
    ), (
        "the immutable prior outcome head or a durable fail-closed preflight "
        "receipt must be established before the paper account is advanced"
    )
    assert paper_idx < holding_risk_idx < snapshot_idx, "holding risk must use the marked paper account before reports"
    assert holding_risk_idx < exact_upstream_idx < input_registry_idx < exact_packet_idx < same_close_idx < selected_paper_idx < integrity_idx < parent_clear_idx < parent_idx < decision_archive_idx < outcome_idx < scorecard_idx < promotion_idx < snapshot_idx < accepted_idx, "paper ledger must verify integrity and freeze the restored outcome parent before outcomes; scorecard, promotion, and reports must be hash-bound before accepted publication"
    assert text.count(
        "--parent-anchor outputs/run287_risk_outcome_parent_anchor/anchor.json"
    ) == 1, "both resolver invocations must reuse the single frozen parent through RISK_OUTCOME_ARGS"
    assert text.count("--expected-prior-invocation-summary-sha256") == 1
    assert text.index(
        "python tools/manage_run287_risk_outcome_accepted_heads.py select"
    ) < parent_idx
    accepted_head_verify_idx = text.index(
        "python tools/manage_run287_risk_outcome_accepted_heads.py verify",
        accepted_parent_restore_idx,
    )
    accepted_paper_continuity_idx = text.index(
        "daily_run287_outcome_parent_paper_continuity.json"
    )
    accepted_head_install_idx = text.index(
        'cp -a "$SELECTED_HEAD/run287_risk_outcome_archive"'
    )
    assert (
        accepted_head_verify_idx
        < accepted_paper_continuity_idx
        < accepted_head_install_idx
    ), "an accepted outcome head must prove paper ancestry before installation"
    assert text.index(
        "python tools/manage_run287_risk_outcome_accepted_heads.py stage"
    ) > accepted_idx
    assert outcome_idx < scorecard_clear_idx < scorecard_idx
    assert scorecard_idx < promotion_clear_idx < promotion_idx
    assert snapshot_idx < accepted_clear_idx < accepted_idx
    assert "run_daily_simulated_fill_ledger.py --" not in text
    assert "daily_simulated_fill_ledger.log || true" not in text
    for log_name in (
        "daily_operating_snapshot.log",
        "daily_user_portfolio_reports.log",
        "daily_user_current_report.log",
        "daily_user_current_contract.log",
    ):
        assert f"{log_name} || true" not in text, (
            "post-gate operating report failures must block accepted publication"
        )
    assert text.count("steps.accepted_publication.outcome == 'success'") >= 5
    diagnostic_upload = text[
        text.index("- name: Upload daily operating evidence artifact"):
        text.index("- name: Reverify accepted publication before GitHub publication")
    ]
    assert "outputs/run287_risk_outcome_parent_preflight/" in diagnostic_upload
    assert "outputs/daily_simulated_fill_ledger/" not in diagnostic_upload
    assert (
        "outputs/full_rebuild_logs/"
        "daily_paper_preflight_snapshot_integrity.json"
        in diagnostic_upload
    )
    assert (
        "outputs/full_rebuild_logs/"
        "daily_paper_integrity_verifier_receipt.json"
        in diagnostic_upload
    )
    assert (
        "outputs/full_rebuild_logs/"
        "daily_paper_immutable_head_selection.json"
        in diagnostic_upload
    )
    risk_parent_restore_syntax = subprocess.run(
        [bash_executable(), "-n"],
        input=(
            extract_yaml_literal_run(
                text,
                "Restore verified risk-outcome accepted head",
            )
            + "\n"
        ),
        text=True,
        capture_output=True,
        check=False,
    )
    assert risk_parent_restore_syntax.returncode == 0, (
        risk_parent_restore_syntax.stderr
    )
    accepted_upload = text[
        text.index("- name: Upload accepted paper transaction artifact"):
        text.index("- name: Save validated forward paper state cache")
    ]
    for path in (
        "outputs/run287_decision_observation_archive/",
        "outputs/run287_risk_outcome_parent_accepted/",
        "outputs/run287_risk_outcome_parent_anchor/",
        "outputs/run287_risk_outcome_accepted_head_bundles/",
        "outputs/run287_risk_outcome_accepted_head_manifests/",
        "outputs/run287_risk_outcome_archive/",
        "outputs/run287_risk_outcome_price_cache/",
        "outputs/run287_operating_scorecard/",
        "outputs/run287_promotion_gate/",
        "outputs/run287_accepted_publication/",
        "outputs/run287_paper_immutable_head_bundles/",
    ):
        assert path in accepted_upload, path
    accepted_drive = text[
        text.index("- name: Sync accepted paper transaction to Google Drive"):
        text.index("- name: Save refreshed GitHub cache")
    ]
    persist_step_idx = text.index(
        "- name: Persist validated forward paper ledger state"
    )
    accepted_upload_idx = text.index(
        "- name: Upload accepted paper transaction artifact"
    )
    accepted_cache_idx = text.index(
        "- name: Save validated forward paper state cache"
    )
    continuity_cache_idx = text.index(
        "- name: Save validated cross-mode paper continuity cache"
    )
    accepted_drive_idx = text.index(
        "- name: Sync accepted paper transaction to Google Drive"
    )
    assert (
        persist_step_idx
        < accepted_upload_idx
        < accepted_cache_idx
        < continuity_cache_idx
        < accepted_drive_idx
    ), "canonical paper persistence must precede every accepted publication/cache"
    assert (
        'DEST="${BASE}research_runs/${SAFE_BRANCH}/${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}/accepted_paper_transaction"'
        in accepted_drive
    )
    assert (
        '${GITHUB_RUN_ID}/daily_operating_selection_refresh' not in accepted_drive
    ), "accepted Drive publication must not share the always-on diagnostic namespace"
    assert "outputs/run287_decision_observation_archive" in accepted_drive
    assert "outputs/run287_risk_outcome_parent_accepted" in accepted_drive
    assert "outputs/run287_risk_outcome_parent_anchor" in accepted_drive
    assert "outputs/run287_risk_outcome_accepted_head_manifests" in accepted_drive
    assert "outputs/run287_risk_outcome_price_cache" in accepted_drive
    assert accepted_drive.index(
        'rclone copyto "$f" "$DEST/$f"'
    ) < accepted_drive.index(
        "rclone copy outputs/run287_accepted_publication"
    ), "the accepted manifest must be the final remote acceptance marker"
    diagnostic_drive = text[
        text.index("- name: Sync daily operating artifact to Google Drive"):
        text.index("- name: Persist validated forward paper ledger state")
    ]
    assert "--verify-manifest" not in diagnostic_drive, (
        "always-on diagnostic publication must not require an accepted manifest"
    )
    assert "outputs/run287_risk_outcome_parent_preflight" in diagnostic_drive
    assert "outputs/run287_risk_outcome_parent_anchor" in diagnostic_drive
    assert "outputs/run287_risk_outcome_parent_accepted" in diagnostic_drive
    assert "outputs/run287_risk_outcome_accepted_head_manifests" in diagnostic_drive
    cache_save = text[
        text.index("- name: Save validated forward paper state cache"):
        text.index("- name: Sync accepted paper transaction to Google Drive")
    ]
    assert "outputs/run287_accepted_publication" in cache_save
    assert "outputs/run287_risk_outcome_accepted_head_bundles" in cache_save
    assert "outputs/run287_risk_outcome_accepted_head_manifests" in cache_save
    assert "daily-paper-continuity-v1-" in cache_save
    assert "outputs/run287_paper_immutable_head_bundles" in cache_save
    assert text.count("--verify-manifest") >= 4
    assert text.count("--expected-manifest-sha256") >= 4


def test_daily_operating_catchup_capture_is_read_only_and_closed() -> None:
    import yaml  # type: ignore[import-not-found]

    text = DAILY_OPERATING_WORKFLOW.read_text(encoding="utf-8")
    workflow = yaml.safe_load(text)
    trigger = workflow.get("on") or workflow.get(True)
    inputs = trigger["workflow_dispatch"]["inputs"]
    assert set(inputs) == {
        "force_run",
        "session_date",
        "capture_catchup_evidence_only",
        "catchup_price_evidence_run_id",
        "catchup_price_evidence_artifact_digest",
        "catchup_secret_scope_attestation_comment_id",
        "latest_run",
        "strict_selection",
        "allow_risk_outcome_genesis_bootstrap",
        "allow_quarantined_legacy_outcome_parent",
        "allow_verified_paper_canonical_head_bootstrap",
    }
    assert inputs["capture_catchup_evidence_only"] == {
        "description": (
            "Read-only only: capture exact historical close evidence through "
            "session_date; disables the transactional refresh job"
        ),
        "type": "boolean",
        "default": False,
    }

    refresh = workflow["jobs"]["refresh"]
    capture = workflow["jobs"]["capture_catchup_evidence"]
    assert str(refresh["if"]) == (
        "github.event_name != 'workflow_dispatch' || "
        "inputs.capture_catchup_evidence_only != true"
    )
    assert str(capture["if"]) == (
        "github.event_name == 'workflow_dispatch' && "
        "inputs.capture_catchup_evidence_only == true"
    )
    assert capture["permissions"] == {"actions": "read", "contents": "read"}
    assert capture["environment"] == "run287-paper-durable"
    assert capture["env"] == {
        "RUN287_CAPTURE_RCLONE_VERSION": "1.75.0",
        "RUN287_CAPTURE_RCLONE_ZIP_SHA256": (
            "aa2804e08f48250e71009c727124b6341cd0288465804a9a09d14663cabafbaa"
        ),
    }

    steps = capture["steps"]
    names = [str(step.get("name")) for step in steps]
    by_name = {str(step.get("name")): step for step in steps}
    assert names == [
        "Checkout exact capture ref without credentials",
        "Reject every non-capture dispatch shape",
        "Prove exact current default branch before secrets",
        "Set up Python for capture",
        "Install capture dependencies",
        "Prove exact latest completed capture session",
        "Configure temporary read-only rclone for capture",
        "Download exact canonical paper evidence read only",
        "Freeze catch-up sessions and ticker union",
        "Build isolated exact-close source cache",
        "Build immutable multi-session capture",
        "Reconfirm Drive and default branch unchanged",
        "Remove temporary capture credentials",
        "Upload immutable catch-up capture artifact",
    ]
    assert by_name["Checkout exact capture ref without credentials"]["with"][
        "persist-credentials"
    ] is False

    reject_idx = names.index("Reject every non-capture dispatch shape")
    default_idx = names.index("Prove exact current default branch before secrets")
    secret_idx = names.index("Configure temporary read-only rclone for capture")
    download_idx = names.index("Download exact canonical paper evidence read only")
    plan_idx = names.index("Freeze catch-up sessions and ticker union")
    cache_idx = names.index("Build isolated exact-close source cache")
    build_idx = names.index("Build immutable multi-session capture")
    reconfirm_idx = names.index("Reconfirm Drive and default branch unchanged")
    cleanup_idx = names.index("Remove temporary capture credentials")
    upload_idx = names.index("Upload immutable catch-up capture artifact")
    assert (
        reject_idx
        < default_idx
        < secret_idx
        < download_idx
        < plan_idx
        < cache_idx
        < build_idx
        < reconfirm_idx
        < cleanup_idx
        < upload_idx
    )

    reject = by_name["Reject every non-capture dispatch shape"]
    assert set(reject["env"]) == {
        "CAPTURE_ONLY",
        "FORCE_RUN",
        "REQUESTED_SESSION_DATE",
        "EVIDENCE_RUN_ID",
        "EVIDENCE_DIGEST",
        "SCOPE_COMMENT_ID",
        "LATEST_RUN",
        "STRICT_SELECTION",
        "ALLOW_OUTCOME_GENESIS",
        "ALLOW_OUTCOME_QUARANTINE",
        "ALLOW_PAPER_BOOTSTRAP",
    }
    for token in (
        '"${GITHUB_RUN_ATTEMPT:-}" != "1"',
        '"${CAPTURE_ONLY:-false}" != "true"',
        '"${FORCE_RUN:-false}" != "false"',
        '"${LATEST_RUN:-outputs}" != "outputs"',
        '"${STRICT_SELECTION:-true}" != "true"',
        '"${ALLOW_OUTCOME_GENESIS:-false}" != "false"',
        '"${ALLOW_OUTCOME_QUARANTINE:-false}" != "false"',
        '"${ALLOW_PAPER_BOOTSTRAP:-false}" != "false"',
        "dispatch inputs are not the exact read-only capture shape",
    ):
        assert token in reject["run"], token

    configure = by_name["Configure temporary read-only rclone for capture"]
    assert configure["env"]["GOOGLE_SERVICE_ACCOUNT_KEY"] == (
        "${{ secrets.RUN287_DURABLE_GOOGLE_SERVICE_ACCOUNT_KEY }}"
    )
    assert configure["env"]["RCLONE_CONFIG_GDRIVE"] == (
        "${{ secrets.RUN287_DURABLE_RCLONE_CONFIG_GDRIVE }}"
    )
    assert "scope = drive.readonly" in configure["run"]
    assert "RCLONE_CONFIG_GDRIVE_SCOPE=drive.readonly" in configure["run"]
    for token in (
        'rclone-v${RUN287_CAPTURE_RCLONE_VERSION}-linux-amd64/rclone',
        'downloads.rclone.org/v${RUN287_CAPTURE_RCLONE_VERSION}/',
        '"$RUN287_CAPTURE_RCLONE_ZIP_SHA256"',
        'grep -Fx "rclone v${RUN287_CAPTURE_RCLONE_VERSION}"',
    ):
        assert token in configure["run"], token
    for forbidden_installer_env in (
        "${RCLONE_VERSION}",
        '"$RCLONE_ZIP_SHA256"',
    ):
        assert forbidden_installer_env not in configure["run"], (
            forbidden_installer_env
        )

    download = by_name["Download exact canonical paper evidence read only"]["run"]
    for token in (
        "paper_archive/run287_daily_simulated_fill_ledger",
        "paper_archive/run287_daily_simulated_fill_ledger_heads",
        '"$RCLONE_BIN" copy "$remote/" "$destination/"',
        '"$RCLONE_BIN" check "$remote/" "$destination/"',
    ):
        assert token in download, token
    for forbidden in (" copyto ", " sync ", " move ", " delete ", " purge "):
        assert forbidden not in download, forbidden

    plan = by_name["Freeze catch-up sessions and ticker union"]["run"]
    source_cache = by_name["Build isolated exact-close source cache"]["run"]
    build = by_name["Build immutable multi-session capture"]["run"]
    reconfirm = by_name["Reconfirm Drive and default branch unchanged"]["run"]
    assert "build_run287_catchup_price_capture.py plan" in plan
    assert "--state-dir \"$RUN287_CAPTURE_PAPER_CANONICAL_LOCAL\"" in plan
    assert "--heads-root \"$RUN287_CAPTURE_PAPER_HEADS_LOCAL\"" in plan
    assert "build_replay_price_cache.py" in source_cache
    assert "--exact-operating-universe" in source_cache
    assert '--refresh-through-date "$REQUESTED_SESSION_DATE"' in source_cache
    assert "build_run287_catchup_price_capture.py build" in build
    assert '--event-name "$GITHUB_EVENT_NAME"' in build
    assert '--job-key "$GITHUB_JOB"' in build
    assert reconfirm.count('"$RCLONE_BIN" check') == 2
    assert "default branch advanced during capture" in reconfirm
    assert "git ls-remote" not in reconfirm
    assert by_name["Reconfirm Drive and default branch unchanged"]["env"][
        "GH_TOKEN"
    ] == "${{ github.token }}"
    assert "/git/ref/heads/${DEFAULT_BRANCH:?}" in reconfirm

    capture_run_text = "\n".join(
        str(step.get("run") or "") for step in steps
    )
    for forbidden in (
        "run_daily_simulated_fill_ledger.py",
        "build_run287_same_close_target_books.py",
        "risk_outcome_migration",
        "run_local.py --full",
        "run_broker_ledger_replay.py",
        "rclone copyto",
        "rclone sync",
        "rclone move",
        "rclone delete",
        "rclone purge",
        "git push",
        "git commit",
    ):
        assert forbidden not in capture_run_text, forbidden

    cleanup = by_name["Remove temporary capture credentials"]
    assert str(cleanup["if"]) == "always()"
    assert "run287-capture-rclone.conf" in cleanup["run"]
    assert "run287-capture-service-account.json" in cleanup["run"]
    upload = by_name["Upload immutable catch-up capture artifact"]
    assert str(upload["if"]) == "success()"
    assert upload["with"]["name"] == (
        "daily-operating-selection-refresh-${{ github.run_id }}"
    )
    assert upload["with"]["path"] == (
        "run287_catchup_price_capture_artifact_root.json\n"
        "outputs/run287_catchup_price_capture/\n"
    )
    assert upload["with"]["if-no-files-found"] == "error"

    for step in steps:
        run = step.get("run")
        if not isinstance(run, str):
            continue
        assert "${{" not in run, step.get("name")
        syntax = subprocess.run(
            [bash_executable(), "-n"],
            input=run + "\n",
            text=True,
            capture_output=True,
            check=False,
        )
        assert syntax.returncode == 0, (step.get("name"), syntax.stderr)


def test_daily_operating_capture_config_is_visible_in_current_step() -> None:
    """Execute the native config-writing shell without installer or Drive IO."""
    import os

    checks = unittest.TestCase()
    run = extract_yaml_literal_run(
        DAILY_OPERATING_WORKFLOW.read_text(encoding="utf-8"),
        "Configure temporary read-only rclone for capture",
    )
    setup = run[:run.index("curl --fail --silent --show-error --location")]
    credentials = run[run.index('if [ -n "${RCLONE_CONFIG_GDRIVE:-}" ]; then'):]
    script = setup + 'RCLONE_BIN="$RUN287_TEST_RCLONE_PROBE"\n' + credentials
    probe_code = '''import configparser, json, os, pathlib, stat, sys
if sys.argv[1:] != ["lsd", "gdrive:"]:
    sys.exit("unexpected transport command")
selected = os.environ.get("RCLONE_CONFIG")
if not selected or not pathlib.Path(selected).is_file():
    sys.exit("current command cannot find the configured remote")
config = configparser.ConfigParser()
config.read(selected)
if not config.has_section("gdrive"):
    sys.exit("current command selected an ambient config without gdrive")
receipt = {"config_path": selected,
           "config_mode": stat.S_IMODE(pathlib.Path(selected).stat().st_mode),
           "scope": os.environ.get("RCLONE_CONFIG_GDRIVE_SCOPE"),
           "remote_type": config["gdrive"].get("type")}
if receipt["remote_type"] == "drive":
    account = pathlib.Path(config["gdrive"]["service_account_file"])
    receipt["service_account_fixture"] = json.loads(account.read_text())
    receipt["service_account_mode"] = stat.S_IMODE(account.stat().st_mode)
pathlib.Path(os.environ["RUN287_CAPTURE_PROBE_RECEIPT"]).write_text(json.dumps(receipt))
'''
    for credential_kind in ("rclone", "service_account"):
        for ambient_config in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                fixture = Path(tmp)
                probe = fixture / "rclone-probe"
                probe.write_text("#!" + sys.executable + "\n" + probe_code, encoding="utf-8")
                probe.chmod(0o700)
                inherited = fixture / "ambient.conf"
                inherited.write_text("[other]\ntype = alias\nremote = .\n", encoding="utf-8")
                github_env = fixture / "github.env"
                receipt_path = fixture / "receipt.json"
                env = {key: value for key, value in os.environ.items()
                       if not key.startswith("RCLONE_")}
                env.update({
                    "RUNNER_TEMP": tmp,
                    "GITHUB_ENV": str(github_env),
                    "RUN287_CAPTURE_RCLONE_VERSION": "1.75.0",
                    "RUN287_TEST_RCLONE_PROBE": str(probe),
                    "RUN287_CAPTURE_PROBE_RECEIPT": str(receipt_path),
                    "RCLONE_CONFIG_GDRIVE": (
                        "[gdrive]\ntype = alias\nremote = .\n"
                        if credential_kind == "rclone" else ""
                    ),
                    "GOOGLE_SERVICE_ACCOUNT_KEY": (
                        json.dumps({"offline_fixture": True})
                        if credential_kind == "service_account" else ""
                    ),
                    "GDRIVE_ROOT_FOLDER_ID": "",
                })
                if ambient_config:
                    env["RCLONE_CONFIG"] = str(inherited)
                result = subprocess.run(
                    [bash_executable()], input=script, env=env,
                    text=True, capture_output=True, check=False,
                )
                checks.assertEqual(result.returncode, 0, result.stderr)
                receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
                expected_config = str(fixture / "run287-capture-rclone.conf")
                checks.assertEqual(receipt["config_path"], expected_config)
                checks.assertEqual(receipt["config_mode"], 0o600)
                checks.assertEqual(receipt["scope"], "drive.readonly")
                checks.assertIn("RCLONE_CONFIG=" + expected_config,
                                github_env.read_text(encoding="utf-8").splitlines())
                if credential_kind == "service_account":
                    checks.assertEqual(receipt["service_account_fixture"], {"offline_fixture": True})
                    checks.assertEqual(receipt["service_account_mode"], 0o600)


def test_full_rebuild_binds_approved_session_and_preflight_artifacts() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    session_step = extract_yaml_literal_run(
        text, "Resolve approved fullrun market session"
    )
    rebuild_step = extract_yaml_literal_run(text, "Run FULL rebuild")
    assert "run_daily_market_session_gate.py" in session_step
    assert '--now-utc "$DECISION_TIME_UTC"' in session_step
    assert "outputs/fullrun_market_session_gate.json" in session_step
    assert "approved_source_manifest_path:" in text
    assert "manifests/fullrun/" in text
    assert text.index("- name: Checkout") < text.index("Free disk space on runner")
    assert text.count("tools/verify_fullrun_source_manifest.py") == 2
    assert "--resolved-session-date \"$LAST_NYSE_SESSION_DATE\"" in text
    assert "outputs/fullrun_source_manifest_preflight.json" in text
    assert "outputs/fullrun_source_manifest_verification.json" in text
    assert "outputs/fullrun_approved_source_manifest.json" in text
    dependency_step = extract_yaml_literal_run(
        text, "Capture resolved dependency identity"
    )
    assert "importlib.metadata.distributions()" in dependency_step
    assert "outputs/fullrun_resolved_dependencies.json" in dependency_step
    assert text.index("- name: Capture resolved dependency identity") < text.index(
        "- name: Run FULL rebuild"
    )
    runtime_step = rebuild_step
    assert "tools/build_fullrun_runtime_source_manifest.py" in runtime_step
    assert "--stage engine_pre_run" in runtime_step
    assert "--collector-only" in rebuild_step
    assert "run_local.py --full --no-collector" in rebuild_step
    assert "--bound-inputs-only" in rebuild_step
    assert "sudo --preserve-env unshare --net" in rebuild_step
    assert rebuild_step.index("tools/build_fullrun_runtime_source_manifest.py") < rebuild_step.index(
        "sudo --preserve-env unshare --net"
    )
    assert rebuild_step.index("--collector-only") < rebuild_step.index(
        "tools/build_fullrun_runtime_source_manifest.py"
    ) < rebuild_step.index("run_local.py --full --no-collector")
    assert "refusing an unapproved collector fallback" in rebuild_step
    run_full_block = text[
        text.index("- name: Run FULL rebuild") :
        text.index("- name: Auto-learning diagnostics (sidecar)")
    ]
    assert "DECISION_TIME_UTC: ${{ inputs.decision_time_utc }}" in run_full_block
    sidecar_step = text[
        text.index("- name: Portfolio target replay + goal search (sidecar)") :
        text.index("- name: Verdict (post-sidecar Cell E equivalent)")
    ]
    assert "if: success()" in sidecar_step
    assert 'FULLRUN_RUNTIME_BINDING_REQUIRED: "true"' in sidecar_step
    assert 'export REQUESTED_SKIP_COLLECTOR="${FULLRUN_EFFECTIVE_SKIP_COLLECTOR:' in sidecar_step
    assert "${{ env.FULLRUN_EFFECTIVE_SKIP_COLLECTOR }}" not in sidecar_step
    assert text.index("Resolve approved fullrun market session") < text.index(
        "Restore collector cache"
    )
    assert '--end-date "$LAST_NYSE_SESSION_DATE"' in rebuild_step
    assert rebuild_step.count('--end-date "$LAST_NYSE_SESSION_DATE"') == 4
    assert "--target-book-scope operating" in rebuild_step
    assert '--max-signal-date "$LAST_NYSE_SESSION_DATE"' in rebuild_step
    assert "tools/run_fullrun_latest_cross_section_preflight.py" in rebuild_step
    assert '--valuation-date "$LAST_NYSE_SESSION_DATE"' in rebuild_step
    assert '--decision-time-utc "$DECISION_TIME_UTC"' in rebuild_step
    assert "--strict" in rebuild_step
    assert rebuild_step.index("run_local.py --full") < rebuild_step.index(
        "tools/build_operating_target_books.py"
    ) < rebuild_step.index(
        "run_fullrun_latest_cross_section_preflight.py"
    ) < rebuild_step.index("run_clean7y_window_preflight.py", rebuild_step.index("run_local.py --full"))

    minimal = text[
        text.index("- name: Upload artifact (user operating minimal)") :
        text.index("- name: Upload artifact (official broker-ledger evidence)")
    ]
    official = text[
        text.index("- name: Upload artifact (official broker-ledger evidence)") :
        text.index("- name: Upload artifact (research full diagnostics)")
    ]
    research = text[text.index("- name: Upload artifact (research full diagnostics)") :]
    for block in (minimal, official):
        for token in (
            "outputs/fullrun_market_session_gate.json",
            "outputs/fullrun_approved_source_manifest.json",
            "outputs/fullrun_source_manifest_preflight.json",
            "outputs/fullrun_source_manifest_verification.json",
            "outputs/fullrun_resolved_dependencies.json",
            "outputs/fullrun_runtime_source_manifest.json",
            "outputs/fullrun_runtime_operating_source_manifest.json",
            "outputs/fullrun_latest_cross_section_preflight/",
            "outputs/clean7y_window_preflight_source/",
            "outputs/clean7y_window_preflight/",
            "outputs/full_rebuild_logs/clean7y_window_preflight_source.log",
            "outputs/full_rebuild_logs/clean7y_window_preflight.log",
            "outputs/full_rebuild_logs/fullrun_latest_cross_section_preflight.log",
            "outputs/cost_sensitivity/",
        ):
            assert token in block, token
    for token in (
        "outputs/fullrun_runtime_source_manifest.json",
        "outputs/fullrun_runtime_operating_source_manifest.json",
        "outputs/fullrun_resolved_dependencies.json",
    ):
        assert token in research, token


def test_fullrun_publication_is_fail_closed_and_preserves_cost_evidence() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    gdrive_step = text[
        text.index("- name: Sync outputs to user's Google Drive") :
        text.index("- name: Telegram alert + zip results")
    ]
    assert "if: success()" in gdrive_step
    assert "if: always()" not in gdrive_step

    commit_step = text[text.index("- name: Commit verdict + portfolio CSVs") :]
    assert "if: success()" in commit_step.split("run: |", 1)[0]
    assert "copy_dir_clean outputs/cost_sensitivity" in commit_step
    minimal_publication = commit_step[
        commit_step.index('if [ "$INPUT_ARTIFACT_PROFILE" != "research_full" ]') :
        commit_step.index("else", commit_step.index('if [ "$INPUT_ARTIFACT_PROFILE" != "research_full" ]'))
    ]
    for token in (
        "fullrun_source_manifest_verification.json",
        "fullrun_runtime_source_manifest.json",
        "fullrun_runtime_operating_source_manifest.json",
        "fullrun_resolved_dependencies.json",
        "required minimal publication identity is missing or empty",
    ):
        assert token in minimal_publication, token

    gdrive_manifest = (
        ROOT / "tools" / "build_gdrive_sync_manifest.py"
    ).read_text(encoding="utf-8")
    for token in (
        "cost_sensitivity/main/summary.json",
        "cost_sensitivity/main/report.md",
        "cost_sensitivity/concentrated/summary.json",
        "cost_sensitivity/concentrated/report.md",
        "required=name in REQUIRED_OFFICIAL_FILES",
        "fullrun_source_manifest_verification.json",
        "fullrun_runtime_source_manifest.json",
        "fullrun_runtime_operating_source_manifest.json",
        "fullrun_resolved_dependencies.json",
    ):
        assert token in gdrive_manifest, token
    sidecar_source = (ROOT / "tools" / "run_full_rebuild_sidecars.py").read_text(encoding="utf-8")
    assert sidecar_source.count('--max-signal-date "${LAST_NYSE_SESSION_DATE:') == 2

    approved = json.loads(
        read_tracked_text("manifests/fullrun/run287_canonical_a_20260731.json")
    )
    engine_groups = approved["runtime_source_contract"]["stages"]["engine_pre_run"]["groups"]
    operating_groups = approved["runtime_source_contract"]["stages"]["operating_pre_broker"]["groups"]
    consumed_paths = {
        path
        for group in engine_groups.values()
        for path in group.get("paths", [])
    }
    assert {"cache_sec_actual", "cache_misc", "cache_live_fund"}.issubset(
        consumed_paths
    )
    assert engine_groups["resolved_dependencies"] == {
        "paths": ["outputs/fullrun_resolved_dependencies.json"],
        "min_files": 1,
    }
    assert operating_groups["resolved_dependencies"] == engine_groups["resolved_dependencies"]
    run_local_source = (ROOT / "run_local.py").read_text(encoding="utf-8")
    assert "apply_bound_input_no_refresh_overrides(pipeline_cfg)" in run_local_source
    collector_source = (ROOT / "r1000_data_collector.py").read_text(encoding="utf-8")
    assert '"mktcap_proxy_max_new_per_run": 0' in collector_source
    assert run_local_source.index('pipeline_cfg["industry_metadata_refresh_days"] = 60') < run_local_source.index(
        "apply_bound_input_no_refresh_overrides(pipeline_cfg)"
    )


def test_latest_run_hydration_preserves_reverified_paper_head_evidence() -> None:
    text = DAILY_OPERATING_WORKFLOW.read_text(encoding="utf-8")
    restore = extract_yaml_literal_run(
        text,
        "Restore persistent data and operating outputs",
    )
    for token in (
        'PAPER_HEAD_CACHE_ANCHOR="$RUNNER_TEMP/run287_paper_immutable_head_bundles_cache_anchor"',
        'PAPER_HEAD_CACHE_ANCHOR_SELECTION="$RUNNER_TEMP/run287_paper_head_cache_anchor_selection.json"',
        '--reconcile-immutable-head-cache "$PAPER_HEAD_CACHE_ANCHOR"',
        '--merge-immutable-heads-root "$PAPER_HEAD_CACHE"',
        'LATEST_RUN_HYDRATION_SOURCE="$RUNNER_TEMP/run287_latest_run_hydration_source"',
        'cp -a "$LATEST_RUN_INPUT"/. "$LATEST_RUN_HYDRATION_SOURCE"/',
        'cp -a "$LATEST_RUN_HYDRATION_SOURCE"/. outputs/',
        '--reconcile-immutable-head-cache "$PAPER_HEAD_CACHE"',
        '--merge-immutable-heads-root "$PAPER_HEAD_CACHE_ANCHOR"',
        '--expected-terminal-hash "$CACHED_TERMINAL_HASH"',
        '--select-immutable-heads-root "$PAPER_HEAD_CACHE"',
        '--output "$PAPER_INTEGRITY_SELECTION_EVIDENCE"',
        'cmp -s',
        '"$PAPER_HEAD_CACHE_SELECTION"',
        '"$PAPER_INTEGRITY_SELECTION_EVIDENCE"',
        'ignored unanchored immutable heads supplied by output hydration',
        'restored and reverified immutable cache head evidence after output hydration',
        'deferred cache ledger/head parity: authoritative Drive discovery must supply and verify the descendant head chain',
    ):
        assert token in restore, token

    initial_select_idx = restore.index(
        '--select-immutable-heads-root "$PAPER_HEAD_CACHE"'
    )
    preserve_idx = restore.index(
        '--reconcile-immutable-head-cache "$PAPER_HEAD_CACHE_ANCHOR"'
    )
    stage_latest_idx = restore.index(
        'cp -a "$LATEST_RUN_INPUT"/. "$LATEST_RUN_HYDRATION_SOURCE"/'
    )
    hydrate_clear_idx = restore.index("rm -rf outputs", stage_latest_idx)
    restore_heads_idx = restore.index(
        '--reconcile-immutable-head-cache "$PAPER_HEAD_CACHE"',
        hydrate_clear_idx,
    )
    restored_select_idx = restore.index(
        '--select-immutable-heads-root "$PAPER_HEAD_CACHE"',
        restore_heads_idx,
    )
    compare_idx = restore.index(
        '"$PAPER_HEAD_CACHE_SELECTION"',
        restored_select_idx,
    )
    selection_publish_idx = restore.index(
        '--output "$PAPER_INTEGRITY_SELECTION_EVIDENCE"',
        restored_select_idx,
    )
    remote_discovery_idx = restore.index(
        'PAPER_REMOTE_CANDIDATE="$RUNNER_TEMP/run287_daily_simulated_fill_ledger_remote"'
    )
    remote_continuity_idx = restore.index(
        '--install-immutable-heads-root "$PAPER_IMMUTABLE_HEADS_LOCAL"',
        remote_discovery_idx,
    )
    remote_continuity_required_idx = restore.index(
        "--require-install-continuity",
        remote_continuity_idx,
    )
    assert "restored continuity ledger/head terminal mismatch" not in restore
    assert (
        initial_select_idx
        < preserve_idx
        < stage_latest_idx
        < hydrate_clear_idx
        < restore_heads_idx
        < restored_select_idx
        < selection_publish_idx
        < compare_idx
        < remote_discovery_idx
        < remote_continuity_idx
        < remote_continuity_required_idx
    ), (
        "verified cache heads must survive outside outputs, then be restored, "
        "reselected, compared, and published before authoritative Drive "
        "discovery proves the descendant continuity relation"
    )

    parsed_restore = extract_yaml_literal_run(
        text,
        "Restore persistent data and operating outputs",
    )
    restore_syntax = subprocess.run(
        [bash_executable(), "-n"],
        input=parsed_restore + "\n",
        text=True,
        capture_output=True,
        check=False,
    )
    assert restore_syntax.returncode == 0, restore_syntax.stderr


def test_pages_deploy_checks_out_public_validator_runtime() -> None:
    # Full-checkout PR validation can pass while the sparse Pages job cannot
    # import the very same validator (deployment run 34672956065).
    import yaml

    workflow = yaml.safe_load(PAGES_WORKFLOW.read_text(encoding="utf-8"))
    steps = workflow["jobs"]["build"]["steps"]
    checkout = next(step for step in steps if step.get("uses", "").startswith("actions/checkout@"))
    patterns = checkout["with"]["sparse-checkout"].splitlines()
    for required in ["/*.py", "tools", "tests", "docs/public", "data_static/run287_promotion_state.json"]:
        assert required in patterns, f"Pages validator runtime omitted: {required}"
    validation_index = next(i for i, step in enumerate(steps) if "python tests/public_portfolio_dashboard_smoke.py" in step.get("run", ""))
    install_commands = "\n".join(step.get("run", "") for step in steps[:validation_index])
    assert "python -m pip install" in install_commands
    for package in ["pandas", "numpy", "pyarrow", "pandas_market_calendars", "requests", "pyyaml"]:
        assert package in install_commands, f"Pages validator dependency omitted: {package}"
    upload = next(step for step in steps if step.get("uses", "").startswith("actions/upload-pages-artifact@"))
    assert upload["with"]["path"] == "docs/public", "Internal validator sources must not be published"


def test_pages_deploy_keeps_prior_site_without_completed_session_artifact() -> None:
    # The published portfolio is preserved, while independent quote status may
    # refresh. A failed daily run must still never enter the account builder.
    text = PAGES_WORKFLOW.read_text(encoding="utf-8")
    for token in [
        "Check for completed-session daily artifact",
        "actions/github-script@v7",
        "daily-operating-selection-refresh-${runId}",
        "no completed-session artifact",
        "Resolve Pages publication gate",
        "deploy_ready",
        "steps.publish_gate.outputs.ready == 'yes'",
        "needs.build.outputs.deploy_ready == 'yes'",
    ]:
        assert token in text, token
    assert "github.event.workflow_run.conclusion == 'success'" in text
    assert text.count("if: steps.daily_artifact.outputs.available == 'yes'") == 2
    assert "--preserve-deployed" in text
    assert text.index("uses: actions/configure-pages@v5") < text.index("--preserve-deployed")
    assert "PUBLIC_PAGES_BASE_URL: ${{ steps.pages.outputs.base_url }}" in text
    assert '--deployed-url "${PUBLIC_PAGES_BASE_URL%/}/data/dashboard.json"' in text
    refresh = text.index("--source .dashboard-source")
    assert text.index("cp docs/public/data/dashboard.json .dashboard-previous.json") < refresh
    assert text.index("--preserve-from .dashboard-previous.json") > refresh
    assert "python -m tools.refresh_public_market_quotes" in text


def test_full_rebuild_routes_only_from_scoped_breadth_gate() -> None:
    """Execute only the two read-only Python predicates, never the workflow."""
    text = WORKFLOW.read_text(encoding="utf-8")
    predicates = re.findall(r'UNIVERSE_HEALTHY="\$\(python -c \'([^\']+)\'', text)
    checks = unittest.TestCase()
    checks.assertEqual(len(predicates), 2)
    for code in predicates:
        checks.assertIn('get("universe_breadth_gate_pass") is True', code)
        checks.assertNotIn('promotion_allowed', code)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            audit = root / "outputs/universe_health/universe_source_audit.json"
            audit.parent.mkdir(parents=True)
            scored = root / "outputs/scored_latest.csv"
            scored.write_text("ticker,universe_source\n" + "".join(
                f"T{i},current_constituents_proxy\n" for i in range(450)
            ))
            cases = [
                ({"universe_breadth_gate_pass": True, "promotion_allowed": False}, "yes"),
                ({"universe_breadth_gate_pass": False, "promotion_allowed": True}, "no"),
                ({"promotion_allowed": True}, "no"),
                ({"universe_breadth_gate_pass": "true"}, "no"),
                ({"universe_breadth_gate_pass": 1}, "no"),
                ({"universe_breadth_gate_pass": None}, "no"),
            ]
            for payload, expected in cases:
                audit.write_text(json.dumps(payload))
                result = subprocess.run([sys.executable, "-c", code], cwd=root,
                                        capture_output=True, text=True, check=True)
                checks.assertEqual(result.stdout.strip(), expected)
            # Preserve the existing no-audit breadth fallback in both paths.
            audit.unlink()
            result = subprocess.run([sys.executable, "-c", code], cwd=root,
                                    capture_output=True, text=True, check=True)
            checks.assertEqual(result.stdout.strip(), "yes")
            scored.write_text("ticker,universe_source\nA,leader_rescue_only\n")
            result = subprocess.run([sys.executable, "-c", code], cwd=root,
                                    capture_output=True, text=True, check=True)
            checks.assertEqual(result.stdout.strip(), "no")


def test_legacy_migration_workflow_is_dispatch_only_and_manifest_last() -> None:
    import os
    import yaml
    checks = unittest.TestCase()
    text = (ROOT / ".github/workflows/run287_risk_outcome_legacy_migration.yml").read_text()
    workflow = yaml.safe_load(text)
    trigger = workflow.get("on", workflow.get(True))
    checks.assertEqual(set(trigger), {"workflow_dispatch"})
    inputs = trigger["workflow_dispatch"]["inputs"]
    checks.assertEqual(set(inputs), {"expected_master_sha", "session_date",
                                    "allow_quarantined_legacy_outcome_parent"})
    checks.assertEqual(inputs["allow_quarantined_legacy_outcome_parent"]["type"], "boolean")
    checks.assertIs(inputs["allow_quarantined_legacy_outcome_parent"]["default"], False)
    checks.assertEqual(workflow["concurrency"], {"group": "daily-operating-selection-refresh",
                                              "cancel-in-progress": False})
    job = workflow["jobs"]["migration"]
    checks.assertEqual(job["environment"], "run287-paper-durable")
    steps = job["steps"]
    names = [step["name"] for step in steps]
    secret_index = next(i for i, step in enumerate(steps) if "secrets." in str(step))
    checks.assertLess(names.index("Prove exact current master before secrets"), secret_index)
    checks.assertLess(names.index("Prove exact latest completed NYSE session"), secret_index)
    for step in steps:
        if "run" in step:
            result = subprocess.run([bash_executable(), "-n"], input=step["run"],
                                    capture_output=True, text=True, encoding="utf-8")
            checks.assertEqual(result.returncode, 0, result.stderr)
    script = extract_yaml_literal_run(text, "Restore reverify and migrate only the quarantined root")
    checks.assertNotIn("--allow-risk-outcome-genesis-bootstrap", script)
    checks.assertIn("--allow-quarantined-legacy-outcome-parent", script)
    checks.assertLess(script.index('test "$(discover)" = EMPTY'), script.index('"$RCLONE_BIN" copy "$STAGED/"'))
    checks.assertLess(script.index('cmp "$ROOT/expected.txt" "$ROOT/observed.txt"'),
                     script.index('"$RCLONE_BIN" copyto'))
    checks.assertEqual(script.count('"$RCLONE_BIN" copyto'), 1)
    checks.assertIn('--exclude manifest.json --immutable', script)
    checks.assertIn('"$ACCEPTED/$HEAD_SHA/manifest.json" --immutable', script)
    checks.assertIn('copy_checked "$ACCEPTED" "$ROOT/accepted"', script)
    checks.assertIn('python "$BUILDER" verify', script)
    checks.assertIn('python "$BUILDER" receipt', script)
    checks.assertIn('copy_checked "$ARCHIVE/run287_daily_simulated_fill_ledger" "$ROOT/paper_current"', script)
    checks.assertIn('copy_checked "$ARCHIVE/run287_risk_outcome_archive" "$ROOT/legacy_current"', script)
    checks.assertNotIn('current_verifier.json', script)
    checks.assertNotIn('--state-dir "$ROOT/paper_current" --require-integrity', script)
    checks.assertIn('--state-dir "$ROOT/paper" --require-integrity', script)
    checks.assertLess(script.index('copy_checked "$ACCEPTED" "$ROOT/accepted"'),
                     script.index('python "$BUILDER" prepare'))
    checks.assertIn('HEAD_SHA="$(python "$BUILDER" prepare --root "$ROOT" --code-sha "$EXPECTED_MASTER_SHA")"', script)
    checks.assertIn('test "$(discover)" = "$EXPECTED_INVENTORY"', script)
    checks.assertIn('BEFORE_COUNT="$(printf \'%s\\n\' "$BEFORE" | wc -l)"', script)
    for forbidden in ("rclone sync", "workflow_dispatch --", "run_daily_simulated_fill_ledger.py",
                      "build_run287_same_close_target_books", "full_rebuild.py", "--allow-genesis"):
        checks.assertNotIn(forbidden, text)
    discover = script[script.index("discover() {"):script.index("copy_checked() {")]
    with tempfile.TemporaryDirectory() as tmp:
        fixture = Path(tmp)
        # Exercise the real remote-discovery function: a failed parent listing
        # cannot be converted into an empty accepted-head inventory.
        broken = """set -euo pipefail
fake_rclone() {
  if [ "$SCENARIO" = accepted ] && [ "${3:-}" = --dirs-only ]; then
    printf '%s\\n' 'run287_risk_outcome_accepted_heads/'
    return 0
  fi
  return 23
}
""" + discover + "\nBEFORE=\"$(discover)\"\n"
        for scenario in ("parent", "accepted"):
            result = subprocess.run([bash_executable()], input=broken,
                                    env={**os.environ, "ROOT": fixture.as_posix(),
                                         "ARCHIVE": "synthetic", "ACCEPTED": "synthetic/accepted",
                                         "RCLONE_BIN": "fake_rclone", "SCENARIO": scenario},
                                    text=True, encoding="utf-8", capture_output=True)
            checks.assertNotEqual(result.returncode, 0)
    # Execute the real pre-secret identity guard against stubbed read-only tools.
    guard = extract_yaml_literal_run(text, "Prove exact current master before secrets")
    with tempfile.TemporaryDirectory() as tmp:
        fixture = Path(tmp)
        env = {**os.environ, "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_REF_TYPE": "branch",
               "GITHUB_REF_NAME": "master", "DEFAULT_BRANCH": "master", "ALLOW_LEGACY": "true",
               "GITHUB_SHA": "a" * 40, "EXPECTED_MASTER_SHA": "  " + ("a" * 40) + "\n",
               "GITHUB_ENV": str(fixture / "github_env"),
               "GH_TOKEN": "synthetic", "GITHUB_API_URL": "synthetic", "GITHUB_REPOSITORY": "synthetic",
               "RUNNER_TEMP": fixture.as_posix(), "TEST_REMOTE_SHA": "a" * 40, "TEST_CODE_SHA": "a" * 40,
               "TEST_DEFAULT_BRANCH": "master"}
        stub = """curl() { printf '{"default_branch":"%s","object":{"sha":"%s"}}' "$TEST_DEFAULT_BRANCH" "$TEST_REMOTE_SHA"; }
git() { echo "$TEST_CODE_SHA"; }
"""
        for changes, succeeds in (({}, True), ({"GITHUB_EVENT_NAME": "schedule"}, False),
                                  ({"DEFAULT_BRANCH": "other"}, False), ({"ALLOW_LEGACY": "false"}, False),
                                  ({"TEST_REMOTE_SHA": "b" * 40}, False), ({"TEST_CODE_SHA": "b" * 40}, False),
                                  ({"TEST_DEFAULT_BRANCH": "other"}, False),
                                  ({"GITHUB_SHA": "b" * 40}, False)):
            result = subprocess.run([bash_executable()], input=stub + guard,
                                    env={**env, **changes}, text=True, encoding="utf-8", capture_output=True)
            checks.assertEqual(result.returncode == 0, succeeds, result.stderr)
    # Exercise the actual persistence segment with a synthetic rclone function.
    # No external command can reach Drive; record payload/manifest attempts locally.
    commit = script[script.index("# Recheck source state"):script.index("BEFORE_COUNT=0")]
    with tempfile.TemporaryDirectory() as tmp:
        fixture = Path(tmp)
        env = {**os.environ, "ROOT": fixture.as_posix(), "HEAD_SHA": "a" * 64,
               "ARCHIVE": "synthetic", "ACCEPTED": "synthetic/accepted", "STAGED": "synthetic/staged",
               "RCLONE_BIN": "fake_rclone"}
        stub = r'''set -euo pipefail
assert_master() { :; }
discover() { if [ "$SCENARIO" = before ]; then echo concurrent; else echo EMPTY; fi; }
fake_rclone() {
  case "$1" in
    check) return 0 ;;
    copy) echo payload >> "$ROOT/writes.txt" ;;
    copyto) echo manifest >> "$ROOT/writes.txt" ;;
    lsf)
      printf '%s\n' "$HEAD_SHA/run287_risk_outcome_archive/risk_outcome_events.jsonl" "$HEAD_SHA/run287_risk_outcome_archive/summary.json"
      if [ "$SCENARIO" = commit ]; then printf '%s\n' 'concurrent/manifest.json'; fi
      ;;
    *) return 99 ;;
  esac
}
'''
        for scenario, expected_writes, succeeds in (("clean", ["payload", "manifest"], True),
                                                   ("before", [], False), ("commit", ["payload"], False)):
            writes = fixture / "writes.txt"
            if writes.exists():
                writes.unlink()
            result = subprocess.run([bash_executable()], input=stub + commit,
                                    env={**env, "SCENARIO": scenario}, text=True, encoding="utf-8", capture_output=True)
            checks.assertEqual(result.returncode == 0, succeeds, result.stderr)
            checks.assertEqual(writes.read_text().splitlines() if writes.exists() else [], expected_writes)
    session = extract_yaml_literal_run(text, "Prove exact latest completed NYSE session")
    checks.assertIn('gate.get("latest_completed_session_date") != expected', session)
    checks.assertIn('gate.get("calendar") != "NYSE"', session)
    validation = session.split("<<'PY'\n", 1)[1].split("\nPY", 1)[0]
    with tempfile.TemporaryDirectory() as tmp:
        gate_path = Path(tmp) / "session.json"
        requested = "2026-09-29"
        for gate, succeeds in (({"ready": True, "calendar": "NYSE",
                                  "session_date": requested,
                                  "latest_completed_session_date": requested}, True),
                                ({"ready": True, "calendar": "NYSE",
                                  "session_date": requested,
                                  "latest_completed_session_date": "2026-09-28"}, False),
                                ({"ready": False, "calendar": "NYSE",
                                  "session_date": requested,
                                  "latest_completed_session_date": requested}, False)):
            gate_path.write_text(json.dumps(gate), encoding="utf-8")
            result = subprocess.run([sys.executable, "-c", validation,
                                     str(gate_path), requested],
                                    capture_output=True, text=True, encoding="utf-8")
            checks.assertEqual(result.returncode == 0, succeeds, result.stderr)


def test_weekly_publication_uses_verified_artifact_without_git_writes():
    import yaml
    checks = unittest.TestCase()
    # Reproduce the original ignored-path failure using real Git, not a stub
    # whose unconditional `git add` success hid this production regression.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        (root / ".gitignore").write_text("cloud_results/\n", encoding="utf-8")
        payload = root / "cloud_results/theme_discovery/latest.json"
        payload.parent.mkdir(parents=True)
        payload.write_text("{}", encoding="utf-8")
        ignored = subprocess.run(["git", "add", "--", str(payload)], cwd=root,
                                 text=True, capture_output=True)
        checks.assertNotEqual(ignored.returncode, 0)
        checks.assertIn("ignored", ignored.stderr)
        checks.assertEqual(subprocess.check_output(
            ["git", "diff", "--cached", "--name-only"], cwd=root, text=True), "")
    workflow = yaml.safe_load((ROOT / ".github/workflows/weekly_data_refresh.yml").read_text())
    checks.assertEqual(workflow["permissions"]["contents"], "read")
    job = workflow["jobs"]["weekly_refresh"]
    checks.assertEqual(job["env"]["TZ"], "UTC")
    runs = "\n".join(s.get("run", "") for s in job["steps"])
    for forbidden in ("git add", "git commit", "git push", "git pull"):
        checks.assertNotIn(forbidden, runs)
    package = next(s for s in job["steps"] if s.get("name") == "Package weekly evidence")
    checks.assertEqual(package["if"], "always()")
    checks.assertIn("tools/package_weekly_refresh.py", package["run"])
    checks.assertIn('--started-at "${WEEKLY_STARTED_AT:-missing}"', package["run"])
    checks.assertIn('--github-output "$GITHUB_OUTPUT"', package["run"])
    upload = next(s for s in job["steps"] if s.get("name") == "Upload weekly artifacts")
    checks.assertEqual(upload["if"], f"always() && steps.{package['id']}.outputs.artifact_verified == 'true'")
    checks.assertEqual(upload["with"]["if-no-files-found"], "error")
    checks.assertEqual(upload["with"]["path"], "outputs/weekly_data_refresh/")


def test_freshness_board_restore_failures_survive_runner_errexit() -> None:
    """Run the exact diagnostic shell under the hosted runner's bash -e.

    Transport and child commands are local stubs; this proves continuation,
    original restore status, missing-cache routing and diagnostic publication.
    It does not run the Form4 transaction or change its failure handling.
    """
    import os

    text = read_tracked_text(".github/workflows/sec_form4_daily_refresh.yml")
    body = extract_yaml_literal_run(text, "Data freshness board (Tier B diagnostic)")
    stub = r'''
rclone() {
  if [ "$1" = lsf ]; then
    printf '%s\n' 'estimates_20261204.parquet'
    return "$ESTIMATE_LIST_RC"
  fi
  if [ "$1" = copyto ]; then
    case "${@: -1}" in
      board_inputs/data_pit/events/earnings_estimates/*)
        printf '%s\n' "${@: -1}" >> estimate_copy_paths.txt ;;
    esac
  fi
  if [ "$1" = copyto ] && [ "${@: -1}" = board_inputs/cache_prices/replay_price_cache_manifest.json ] && [ "$MAKE_MANIFEST" = yes ]; then
    mkdir -p board_inputs/cache_prices
    printf '%s\n' '{}' > board_inputs/cache_prices/replay_price_cache_manifest.json
  fi
  return 0
}
timeout() {
  printf '%s\n' "$RESTORE_RC" > restore_called.txt
  return "$RESTORE_RC"
}
gh() { printf '%s\n' '{}'; }
python() {
  if [ "$1" = tools/run_data_freshness_contract.py ]; then
    shift
    case "$1" in
      --list-price-files) printf '%s\n' fixture.parquet ;;
      --list-scheduled-workflows) printf '%s\n' fixture.yml ;;
      --board-only)
        while [ "$#" -gt 0 ]; do
          if [ "$1" = --price-cache ]; then
            shift
            printf '%s\n' "$1" > board_price_cache.txt
          fi
          shift
        done
        printf '%s\n' '{"fixture_board_invoked":true}' > outputs/reports/data_freshness.json
        printf '%s\n' 'fixture board diagnostic' > outputs/reports/data_freshness.md
        printf '%s\n' 'BOARD_COMMAND_REACHED'
        ;;
      *) return 99 ;;
    esac
  elif [ "$1" = - ]; then
    cat > /dev/null
    printf '%s\n' '{}'
  else
    command "$FRESHNESS_TEST_PYTHON" "$@"
  fi
}
'''
    cases = (
        (0, "yes", "board_inputs/cache_prices", 0),
        (3, "yes", "board_inputs/cache_prices", 0),
        (124, "yes", "board_inputs/price_cache_not_restored", 0),
        (7, "no", "board_inputs/price_cache_not_restored", 0),
        (0, "yes", "board_inputs/cache_prices", 7),
    )
    for code, has_manifest, expected_cache, estimate_code in cases:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = {
                **os.environ,
                "RESTORE_RC": str(code), "MAKE_MANIFEST": has_manifest,
                "ESTIMATE_LIST_RC": str(estimate_code),
                "GDRIVE_READY": "yes", "GDRIVE_ROOT_FOLDER_ID": "fixture",
                "GDRIVE_FOLDER_NAME": "fixture", "UNIVERSE_CSV": "fixture.csv",
                "GITHUB_REPOSITORY": "fixture/repository",
                "GITHUB_STEP_SUMMARY": str(root / "summary.md"),
                "FRESHNESS_TEST_PYTHON": sys.executable,
            }
            script = stub + body + '\nprintf "%s\\n" "$rc" > restore_observed_rc.txt\nprintf "%s\\n" "$latest_estimate" > estimate_list_value.txt\n'
            result = subprocess.run(
                [bash_executable(), "--noprofile", "--norc", "-e", "-o", "pipefail"],
                input=script, cwd=tmp, env=env, text=True, capture_output=True, timeout=15,
            )
            assert result.returncode == 0, (code, estimate_code, result.returncode, result.stdout, result.stderr)
            assert (root / "restore_called.txt").read_text().strip() == str(code)
            assert (root / "restore_observed_rc.txt").read_text().strip() == str(code)
            assert (root / "board_price_cache.txt").read_text().strip() == expected_cache
            assert (root / "outputs/reports/workflow_runs.jsonl").stat().st_size > 0
            assert (root / "outputs/reports/data_freshness.json").is_file()
            assert "BOARD_COMMAND_REACHED" in (root / "outputs/full_rebuild_logs/data_freshness_board.log").read_text()
            assert (root / "summary.md").is_file()
            if estimate_code:
                assert (root / "estimate_list_value.txt").read_text().strip() == ""
                assert not (root / "estimate_copy_paths.txt").exists()
                assert "estimate listing unavailable; estimate rows will read MISSING" in result.stdout
            else:
                assert (root / "estimate_list_value.txt").read_text().strip() == "estimates_20261204.parquet"
                assert (root / "estimate_copy_paths.txt").is_file()
            if expected_cache.endswith("price_cache_not_restored"):
                assert f"restore incomplete (rc={code})" in result.stdout
                assert "price rows will read MISSING" in result.stdout


def drive_double_slash_uses(text: str) -> list[tuple[int, str]]:
    """Lines that add a slash to a variable holding a Drive root that already ends with one."""
    roots = re.findall(r"""\b([A-Za-z_]\w*)=["']?(gdrive:[^\s"';]*)""", text)
    names = "|".join(sorted({name for name, value in roots if value == "gdrive:" or value.endswith("/")}))
    if not names:
        return []
    # Closing quotes may sit between the variable and the slash: "$BASE"/x
    use = re.compile(rf"""\$(?:\{{(?:{names})\}}|(?:{names})\b)["']*/""")
    return [(number, line.strip()) for number, line in enumerate(text.splitlines(), 1) if use.search(line)]


def test_drive_roots_ending_with_a_slash_get_no_second_slash() -> None:
    """rclone matches the empty part of folder//x to the first folder it lists, so results go astray."""
    for root in ('BASE="gdrive:${GDRIVE_FOLDER_NAME}/"', 'BASE="gdrive:"', "BASE=gdrive:folder/"):
        for bad in ('"$BASE/runs/"', '"${BASE}/runs/"', '"$BASE"/runs/', '"$BASE""/runs/"'):
            assert drive_double_slash_uses(f"{root}\nrclone copy out {bad}\n"), (root, bad)
        for good in ('"${BASE}runs/"', '"$BASE$d/"', '"$BASE""runs/"', '"$BASE_DIR/runs/"'):
            assert not drive_double_slash_uses(f"{root}\nrclone copy out {good}\n"), (root, good)
    # A root without a trailing slash needs the separator.
    assert not drive_double_slash_uses('BASE="gdrive:folder/paper"\nrclone copy out "$BASE/runs/"\n')

    workflows = {path.name: path.read_text(encoding="utf-8")
                 for path in sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))}
    for path in (FREE_DATA_DAILY_WORKFLOW, ROOT / ".github/workflows/free_historical_data_backfill.yml"):
        assert '"${BASE}research_runs/${SAFE_BRANCH}/${GITHUB_RUN_ID}/' in workflows[path.name], path.name
    found = [f"{name}:{number}: {line}" for name, text in workflows.items()
             for number, line in drive_double_slash_uses(text)]
    assert not found, 'use "${BASE}path", not "$BASE/path":\n' + "\n".join(found)


def main() -> int:
    test_weekly_publication_uses_verified_artifact_without_git_writes()
    subprocess.run([sys.executable, str(ROOT / "tests/weekly_refresh_publication_smoke.py")], check=True)
    test_freshness_board_restore_failures_survive_runner_errexit()
    test_legacy_migration_workflow_is_dispatch_only_and_manifest_last()
    test_full_rebuild_routes_only_from_scoped_breadth_gate()
    test_workflow_yaml_files_parse()
    test_drive_roots_ending_with_a_slash_get_no_second_slash()
    # This registered Tier-1 smoke also executes the read-only research handoff
    # regressions; no protected validation-runner publication needs changing.
    subprocess.run(
        [sys.executable, str(ROOT / "tests/run287_daily_research_monitor_smoke.py")],
        check=True,
    )
    test_run287_recovery_preflight_is_exact_head_and_read_only()
    test_pr_workflows_sparse_checkout_only_required_rebuild_data()
    test_pr_validation_does_not_duplicate_same_sha_push_and_pr_jobs()
    test_portfolio_guard_requires_checksum_locked_fixture()
    test_workflow_keeps_monthly_books()
    test_full_rebuild_binds_approved_session_and_preflight_artifacts()
    test_cloud_results_copy_is_not_nested()
    test_pipeline_exports_monthly_books()
    test_workflow_runs_latest_diagnostics_sidecars()
    test_sidecar_promotion_hook_runs_before_primary_broker_replay()
    test_sec_enrichment_is_strict_hash_bound_and_precedes_policy_replay()
    test_fullrun_publication_is_fail_closed_and_preserves_cost_evidence()
    test_fast_replay_workflow_uses_artifacts_not_full_rebuild()
    test_free_data_lake_workflow_restores_drive_and_runs_proxy_replay()
    test_free_data_daily_workflow_updates_metrics_after_close()
    test_daily_autolearning_installs_market_calendar_and_remains_report_only()
    test_data_readiness_preflight_workflow_restores_drive_and_audits_without_full_rebuild()
    test_data_readiness_source_completion_binds_exact_run_and_preserves_skips()
    test_daily_operating_selection_refresh_workflow_updates_fresh_data_contract()
    test_daily_operating_catchup_capture_is_read_only_and_closed()
    test_daily_operating_capture_config_is_visible_in_current_step()
    test_latest_run_hydration_preserves_reverified_paper_head_evidence()
    test_pages_deploy_checks_out_public_validator_runtime()
    test_pages_deploy_keeps_prior_site_without_completed_session_artifact()
    print("workflow artifact smoke passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
