#!/usr/bin/env python3
"""Smoke test AlphaOps policy fusion artifact arbitration."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from tools.run_alphaops_policy_fusion import run, score_policy  # noqa: E402
from mission_contract import mission_identity
from r1000_config import PORTFOLIO_MISSION_TARGETS


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def write_rows(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields: list[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


class Args:
    def __init__(self, latest_run: Path, output_dir: Path) -> None:
        self.latest_run = str(latest_run)
        self.output_dir = str(output_dir)


def build_fixture(base: Path) -> None:
    write_json(
        base / "backtest_metrics.json",
        {"cagr": 0.23, "max_dd": -0.27, "sharpe": 1.10, "avg_cash_weight": 0.21},
    )
    write_json(
        base / "concentrated_backtest_metrics.json",
        {"cagr": 0.35, "max_dd": -0.23, "sharpe": 1.18},
    )
    write_json(
        base / "main_v2_backtest" / "metrics.json",
        {"cagr": 0.29, "max_dd": -0.20, "sharpe": 1.22, "avg_turnover_monthly": 0.18},
    )
    write_json(
        base / "concentrated_position_risk_replay" / "metrics.json",
        {"cagr": 0.51, "max_dd": -0.17, "sharpe": 1.75, "avg_turnover_monthly": 0.25},
    )
    write_json(
        base / "crisis_reentry_replay" / "metrics.json",
        {
            "best_by_cagr": {
                "policy_id": "fast_reentry",
                "cagr": 0.32,
                "max_dd": -0.11,
                "sharpe": 1.98,
                "avg_turnover_monthly": 0.20,
            }
        },
    )
    write_json(
        base / "main_cash_drag_replay" / "summary.json",
        {
            "best_by_cagr": {
                "model": "cash0.00_cap0.25",
                "cagr": 0.28,
                "max_dd": -0.24,
                "sharpe": 1.30,
            }
        },
    )
    write_rows(
        base / "historical_trade_journey" / "historical_decision_priorities.csv",
        [
            {"action": "current_position_stale_review", "ticker": "AAA", "priority": 110},
            {"action": "study_premature_exit_or_fast_capture", "ticker": "BBB", "priority": 85},
        ],
    )
    write_json(
        base / "macro_policy_engine" / "summary.json",
        {"latest": {"macro_risk_state": "green", "macro_style_state": "breakout_growth"}},
    )
    write_json(
        base / "winner_onset_study" / "pattern_summary.json",
        {"event_count": 4, "production_activation_allowed": False},
    )
    write_json(
        base / "shakeout_breakdown_study" / "pattern_summary.json",
        {"event_count": 3, "production_activation_allowed": False},
    )
    write_json(
        base / "autolearning_winner_challenger" / "summary.json",
        {"status": "proposal_only", "production_activation_allowed": False},
    )


def test_policy_fusion_smoke() -> None:
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        latest = root / "latest"
        out = root / "out"
        build_fixture(latest)
        payload = run(Args(latest, out))
        assert payload["production_mutation_allowed"] is False
        policy_ids = {row["policy_id"] for row in payload["policy_candidates"]}
        assert "macro_crisis_cash_ladder" in policy_ids
        assert "position_hard_stop_distribution" in policy_ids
        assert "stale_leader_trim" in policy_ids
        assert "auto_learning_policy_candidate" in policy_ids
        assert (out / "policy_fusion_summary.json").exists()
        assert (out / "activation_plan.yaml").exists()
        matrix = (out / "conflict_matrix.csv").read_text(encoding="utf-8")
        assert "macro_crisis_cash_ladder" in matrix
        assert "idle_cash_redeploy" in matrix


def test_policy_fusion_uses_canonical_mission_for_activation() -> None:
    main = score_policy(
        policy_id="style_macro_router",
        portfolio="main",
        evidence_type="production",
        metrics={"cagr": 0.31, "max_dd": -0.24, "sharpe": 1.3},
        production={"cagr": 0.30, "max_dd": -0.24, "sharpe": 1.2},
        source="synthetic",
        notes="mission contract smoke",
        production_ready=True,
    )
    assert main["cagr_target"] == 0.35
    assert main["max_dd_target"] == -0.30
    assert main["target_pass"] is False
    assert main["activation_stage"] != "ready_for_human_activation_review"

    concentrated = score_policy(
        policy_id="style_macro_router",
        portfolio="concentrated",
        evidence_type="production",
        metrics={"cagr": 0.51, "max_dd": -0.301, "sharpe": 1.5},
        production={"cagr": 0.50, "max_dd": -0.24, "sharpe": 1.4},
        source="synthetic",
        notes="mission contract smoke",
        production_ready=True,
    )
    assert concentrated["cagr_target"] == 0.50
    assert concentrated["max_dd_target"] == -0.30
    assert concentrated["target_pass"] is False
    assert concentrated["activation_stage"] != "ready_for_human_activation_review"


def test_execution_candidate_keeps_the_original_producer_mission() -> None:
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        latest = root / "latest"
        build_fixture(latest)
        original = {name: {**target, "max_dd": -.25} for name, target in PORTFOLIO_MISSION_TARGETS.items()}
        current = {**mission_identity(PORTFOLIO_MISSION_TARGETS), "metric_mode": "broker_ledger_next_close",
                   "status": "completed", "valid_for_production": True,
                   "cagr": .55, "max_dd": -.27, "sharpe": 1.5}
        cases = (({}, True), (mission_identity(original), False),
                 ({"status": "blocked", "reason": "synthetic broker unavailable"}, False),
                 ({"metric_mode": "weight_only"}, False), ({"valid_for_production": "false"}, False),
                 ({"cagr": None}, False), ({"cagr": True}, False),
                 ({"max_dd": False}, False), ({"cagr": "0.55"}, False),
                 ({"cagr": float("inf")}, False))
        for overrides, expected in cases:
            for name in PORTFOLIO_MISSION_TARGETS:
                producer = latest / "broker_execution_policy_replay" / name / "metrics.json"
                write_json(producer, {**current, **overrides})
            result = run(Args(latest, root / "out"))
            rows = [row for row in result["policy_candidates"] if row["policy_id"] == "account_aware_execution"]
            assert {row["portfolio"] for row in rows} == set(PORTFOLIO_MISSION_TARGETS)
            for row in rows:
                assert row["production_ready"] is expected, (overrides, row)
                assert (row["activation_stage"] == "ready_for_human_activation_review") is expected, (overrides, row)


def main() -> int:
    test_policy_fusion_smoke()
    test_policy_fusion_uses_canonical_mission_for_activation()
    test_execution_candidate_keeps_the_original_producer_mission()
    print("alphaops policy fusion smoke passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
