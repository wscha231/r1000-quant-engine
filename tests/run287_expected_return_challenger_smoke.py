#!/usr/bin/env python3
"""Smoke tests for the PIT-purged Run287 expected-return challenger."""
from __future__ import annotations

import copy
import io
import json
import sys
import tempfile
import warnings
import zipfile
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import run_run287_expected_return_challenger as MOD  # noqa: E402


CONTRACT_PATH = ROOT / "docs" / "run287_expected_return_challenger_contract.json"


def contract() -> dict:
    return MOD.validate_contract(MOD.read_json(CONTRACT_PATH))


def valid_u0() -> dict:
    audit_sha = MOD.git_head()
    source = valid_source_u0(audit_sha)
    gate = contract()["historical_gate"]
    trial_floor = 5
    return {
        "schema_version": "run287-u0-v3-recovery-census-v1",
        "repository": MOD.REPOSITORY,
        "audit_default_branch": "master",
        "audit_default_branch_sha": audit_sha,
        "source_observed_at_utc": source["generated_at_utc"],
        "repository_namespace_sha256": MOD.canonical_sha256(
            MOD.source_repository_namespace(source)
        ),
        "source_census_sha256": MOD.canonical_sha256(source),
        "source_inventory_sha256": MOD.git_json_blob_canonical_sha256(
            audit_sha, "docs/run287_u0_experiment_inventory.json"
        ),
        "recovery_contract_sha256": gate[
            "accepted_u0_recovery_contract_sha256"
        ],
        "safety": {
            "metadata_only": True,
            "fullrun_allowed": False,
            "target_order_ledger_mutation_allowed": False,
            "production_or_live_trading_allowed": False,
            "automatic_promotion_allowed": False,
            "acceptance_gate_migration_allowed_by_this_contract": False,
        },
        "summary": {
            "historical_experiment_census_complete": True,
            "historical_challenger_preregistration_ready": True,
            "historical_challenger_allowed": False,
            "conservative_historical_trial_count_lower_bound": trial_floor,
        },
        "census_completion_blockers": [],
        "acceptance_migration_blockers": gate[
            "required_recovery_migration_blockers"
        ],
        "recovered_candidates": [],
    }


def valid_source_u0(audit_sha: str | None = None) -> dict:
    audit_sha = audit_sha or MOD.git_head()
    branches = [
        {
            "name": "master",
            "head_sha": audit_sha,
            "ancestry": "IDENTICAL_TO_AUDIT_HEAD",
        }
    ]
    pull_requests = [
        {
            "number": 1,
            "head_branch": "legacy-1",
            "head_sha": "c" * 40,
            "base_sha": audit_sha,
            "updated_at": "2026-08-10T00:00:00Z",
        }
    ]
    source_contract = {
        "branch_payload_sha256": "a" * 64,
        "pull_request_payload_sha256": "b" * 64,
        "metadata_only": True,
        "fullrun_executed": False,
        "production_or_live_mutated": False,
        "champion_changed": False,
    }
    source_contract["normalized_branch_rows_sha256"] = MOD.canonical_sha256(
        branches
    )
    source_contract["normalized_pull_request_rows_sha256"] = (
        MOD.canonical_sha256(pull_requests)
    )
    return {
        "schema_version": "run287-u0-v2-github-census-v1",
        "repository": MOD.REPOSITORY,
        "audit_default_branch": "master",
        "audit_default_branch_sha": audit_sha,
        "generated_at_utc": "2026-08-11T00:00:00+00:00",
        "source_contract": source_contract,
        "branches": branches,
        "pull_requests": pull_requests,
        "summary": {
            "historical_experiment_census_complete": True,
            "historical_challenger_allowed": True,
        },
        "promotion_blockers": [],
    }


def accepted_u0_evidence(census: dict) -> dict:
    gate = contract()["historical_gate"]
    source = valid_source_u0(census["audit_default_branch_sha"])
    trial_floor = census["summary"][
        "conservative_historical_trial_count_lower_bound"
    ]
    return {
        "schema_version": "run287-u0-v3-accepted-evidence-v1",
        "repository": MOD.REPOSITORY,
        "workflow_identity": "run287-u0-v3-acceptance",
        "audit_default_branch": "master",
        "audit_default_branch_sha": census["audit_default_branch_sha"],
        "source_observed_at_utc": source["generated_at_utc"],
        "repository_namespace_sha256": MOD.canonical_sha256(
            MOD.source_repository_namespace(source)
        ),
        "source_census_sha256": MOD.canonical_sha256(source),
        "recovery_census_sha256": MOD.canonical_sha256(census),
        "source_inventory_sha256": census["source_inventory_sha256"],
        "recovery_contract_sha256": gate[
            "accepted_u0_recovery_contract_sha256"
        ],
        "acceptance_contract_sha256": gate[
            "accepted_u0_acceptance_contract_sha256"
        ],
        "conservative_historical_trial_count_lower_bound": trial_floor,
        "historical_experiment_census_complete": True,
        "historical_challenger_preregistration_ready": True,
        "historical_challenger_research_fit_allowed": True,
        "historical_broker_backtest_allowed": False,
        "legacy_result_promotion_allowed": False,
        "promotion_blockers": [],
        "target_order_ledger_mutation_allowed": False,
        "production_or_live_trading_allowed": False,
        "automatic_promotion_allowed": False,
        "fullrun_allowed": False,
    }


def canonical_u0_artifact(census: dict, evidence: dict) -> dict:
    source = valid_source_u0(census["audit_default_branch_sha"])
    namespace_sha256 = MOD.canonical_sha256(
        MOD.source_repository_namespace(source)
    )
    return {
        "verified": True,
        "artifact_id": 287,
        "workflow_run_id": 2870805,
        "workflow_path": ".github/workflows/run287_u0_acceptance.yml",
        "head_sha": census["audit_default_branch_sha"],
        "artifact_digest": "sha256:" + "a" * 64,
        "source_observed_at_utc": source["generated_at_utc"],
        "repository_namespace_sha256": namespace_sha256,
        "live_repository_namespace_sha256": namespace_sha256,
        "source_census": source,
        "census": json.loads(json.dumps(census)),
        "accepted_evidence": json.loads(json.dumps(evidence)),
    }


def run_with_accepted_test_u0(args: Namespace) -> dict:
    census = MOD.read_json(Path(args.u0_census))
    audit_sha = str(census["audit_default_branch_sha"])
    evidence_path = Path(args.u0_census).with_name("accepted_evidence.json")
    evidence_path.write_text(
        json.dumps(accepted_u0_evidence(census)), encoding="utf-8"
    )
    args.u0_accepted_evidence = str(evidence_path)
    evidence = accepted_u0_evidence(census)
    original_default = MOD.git_default_branch_sha
    original_ancestor = MOD.git_is_ancestor
    original_loader = MOD.load_canonical_u0_artifact
    MOD.git_default_branch_sha = lambda: audit_sha
    MOD.git_is_ancestor = lambda ancestor, descendant: (
        ancestor == audit_sha and descendant == MOD.git_head()
    )
    MOD.load_canonical_u0_artifact = lambda artifact_id, _contract: (
        canonical_u0_artifact(census, evidence)
        if artifact_id == 287
        else (_ for _ in ()).throw(ValueError("unexpected artifact id"))
    )
    args.u0_accepted_artifact_id = 287
    try:
        return MOD.run(args)
    finally:
        MOD.git_default_branch_sha = original_default
        MOD.git_is_ancestor = original_ancestor
        MOD.load_canonical_u0_artifact = original_loader


def u0_gate_with_accepted_test_default(census: dict) -> list[str]:
    accepted_sha = str(valid_u0()["audit_default_branch_sha"])
    original_default = MOD.git_default_branch_sha
    original_ancestor = MOD.git_is_ancestor
    MOD.git_default_branch_sha = lambda: accepted_sha
    MOD.git_is_ancestor = lambda ancestor, descendant: (
        ancestor == accepted_sha and descendant == MOD.git_head()
    )
    try:
        evidence = accepted_u0_evidence(census)
        return MOD.u0_gate(
            census,
            evidence,
            canonical_u0_artifact(census, evidence),
            contract(),
        )
    finally:
        MOD.git_default_branch_sha = original_default
        MOD.git_is_ancestor = original_ancestor


def blocked_u0() -> dict:
    return {
        "schema_version": "run287-u0-v3-recovery-census-v1",
        "summary": {
            "historical_experiment_census_complete": False,
            "historical_challenger_preregistration_ready": False,
            "historical_challenger_allowed": False,
        },
        "census_completion_blockers": ["unmapped_trials"],
    }


def synthetic_frame(months: int = 96, tickers: int = 25) -> pd.DataFrame:
    cfg = contract()
    dates = pd.date_range("2018-01-31", periods=months, freq="ME")
    start = dates.min() - pd.Timedelta(days=10)
    end = dates.max() + pd.Timedelta(days=260)
    sessions = MOD.NYSE.valid_days(start_date=start, end_date=end).tz_localize(None).normalize()
    all_features = sorted(
        {
            feature
            for horizon in MOD.HORIZONS
            for feature in cfg["features"][str(horizon)]
        }
    )
    rows: list[dict[str, object]] = []
    for month_index, date in enumerate(dates):
        future = sessions[sessions > pd.Timestamp(date)]
        assert len(future) > 126
        for ticker_index in range(tickers):
            latent = (ticker_index - (tickers - 1) / 2.0) / tickers
            row: dict[str, object] = {
                "feature_date": date,
                "rebalance_date": date,
                "ticker": f"T{ticker_index:03d}",
                "sector": f"S{ticker_index % 5}",
                "benchmark_identity": "SPY",
                "benchmark_source": "YF:SPY",
            }
            for feature_index, feature in enumerate(all_features):
                row[feature] = (
                    latent
                    + 0.03
                    * np.sin(
                        month_index * 0.31
                        + ticker_index * 0.17
                        + feature_index * 0.11
                    )
                )
            for horizon, label in ((21, "1m"), (63, "3m"), (126, "6m")):
                benchmark = 0.004 * (horizon / 21.0)
                noise = 0.004 * np.sin(month_index * 0.7 + ticker_index * 0.9)
                stock = benchmark + latent * 0.18 * (horizon / 63.0) + noise
                row[f"r_{label}"] = stock
                row[f"bench_r_{label}"] = benchmark
                row[f"r_{label}_label_end_date"] = future[horizon]
                row[f"bench_r_{label}_label_end_date"] = future[horizon]
            rows.append(row)
    return pd.DataFrame(rows)


def test_contract_is_fixed_and_leakage_features_are_rejected() -> None:
    cfg = contract()
    features = [
        feature
        for horizon in MOD.HORIZONS
        for feature in cfg["features"][str(horizon)]
    ]
    assert cfg["horizons"]["21"]["score_weight"] == 0.0
    assert cfg["horizons"]["63"]["score_weight"] == 0.65
    assert cfg["horizons"]["126"]["score_weight"] == 0.35
    assert not any(MOD.FORBIDDEN_FEATURE_RE.search(feature) for feature in features)
    tampered = json.loads(json.dumps(cfg))
    tampered["features"]["63"].append("future_return_leak")
    try:
        MOD.validate_contract(tampered)
    except ValueError as exc:
        assert "future/label columns" in str(exc)
    else:
        raise AssertionError("a future-return feature entered the whitelist")

    wrong_cadence = json.loads(json.dumps(cfg))
    wrong_cadence["horizons"]["63"]["score_weight"] = 0.60
    wrong_cadence["horizons"]["126"]["score_weight"] = 0.40
    try:
        MOD.validate_contract(wrong_cadence)
    except ValueError as exc:
        assert "fixed horizon score weight mismatch" in str(exc)
    else:
        raise AssertionError("an unapproved 63D/126D cadence was accepted")

    weak_embargo = json.loads(json.dumps(cfg))
    weak_embargo["purge_and_windows"]["embargo_nyse_sessions"] = 1
    try:
        MOD.validate_contract(weak_embargo)
    except ValueError as exc:
        assert "embargo must equal 126" in str(exc)
    else:
        raise AssertionError("a weakened embargo was accepted")

    wrong_alpha_mix = json.loads(json.dumps(cfg))
    wrong_alpha_mix["target_contract"]["benchmark_sector_mix"] = {
        "benchmark_excess": 0.0,
        "sector_neutral": 1.0,
    }
    try:
        MOD.validate_contract(wrong_alpha_mix)
    except ValueError as exc:
        assert "fixed alpha target mix mismatch" in str(exc)
    else:
        raise AssertionError("an unapproved alpha target mix was accepted")

    unregistered_hyperparameter = json.loads(json.dumps(cfg))
    unregistered_hyperparameter["model"]["ridge_alpha"] = 9.0
    try:
        MOD.validate_contract(unregistered_hyperparameter)
    except ValueError as exc:
        assert "contract hash mismatch" in str(exc)
    else:
        raise AssertionError("an unregistered contract mutation was accepted")


def test_u0_gate_blocks_model_fit_and_all_mutations() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        feature_store = root / "features.parquet"
        synthetic_frame(months=18).to_parquet(feature_store)
        census_payload = blocked_u0()
        census = root / "census.json"
        census.write_text(json.dumps(census_payload), encoding="utf-8")
        evidence = root / "accepted_evidence.json"
        evidence.write_text(
            json.dumps(
                {
                    "schema_version": "run287-u0-v3-accepted-evidence-v1",
                    "repository": MOD.REPOSITORY,
                    "workflow_identity": "run287-u0-v3-acceptance",
                    "audit_default_branch_sha": "",
                    "recovery_census_sha256": MOD.canonical_sha256(
                        census_payload
                    ),
                    "historical_experiment_census_complete": False,
                    "historical_challenger_research_fit_allowed": False,
                    "promotion_blockers": ["unmapped_trials"],
                }
            ),
            encoding="utf-8",
        )
        output = root / "out"
        original = MOD.walk_forward_predictions

        def forbidden_fit(*_args, **_kwargs):
            raise AssertionError("historical fit ran through a blocked U0 gate")

        MOD.walk_forward_predictions = forbidden_fit
        try:
            summary = MOD.run(
                Namespace(
                    contract=str(CONTRACT_PATH),
                    u0_census=str(census),
                    u0_accepted_evidence=str(evidence),
                    feature_store=str(feature_store),
                    output_dir=str(output),
                )
            )
        finally:
            MOD.walk_forward_predictions = original
        assert summary["status"] == MOD.BLOCKED_STATUS
        assert (
            "u0_historical_challenger_preregistration_not_ready"
            in summary["blockers"]
        )
        assert summary["historical_model_fit_executed"] is False
        assert summary["historical_backtest_executed"] is False
        assert summary["target_books_written"] is False
        assert summary["orders_generated"] is False
        assert summary["portfolio_or_ledger_mutated"] is False

    assert "u0_accepted_evidence_not_an_object" in MOD.u0_gate(
        valid_u0(), None, None, contract()
    )
    accepted = valid_u0()
    accepted_evidence = accepted_u0_evidence(accepted)
    canonical = canonical_u0_artifact(accepted, accepted_evidence)
    truncated = json.loads(json.dumps(accepted))
    truncated["summary"][
        "conservative_historical_trial_count_lower_bound"
    ] = 6
    forged_evidence = accepted_u0_evidence(truncated)
    forged_blockers = MOD.u0_gate(
        truncated, forged_evidence, canonical, contract()
    )
    assert "u0_census_not_exact_canonical_artifact" in forged_blockers
    assert "u0_evidence_not_exact_canonical_artifact" in forged_blockers

    broadened_evidence = json.loads(json.dumps(accepted_evidence))
    broadened_evidence["historical_broker_backtest_allowed"] = True
    broadened_canonical = canonical_u0_artifact(
        accepted, broadened_evidence
    )
    assert "u0_accepted_evidence_not_approved" in MOD.u0_gate(
        accepted,
        broadened_evidence,
        broadened_canonical,
        contract(),
    )

    original_blob_hash = MOD.git_json_blob_canonical_sha256
    MOD.git_json_blob_canonical_sha256 = lambda _sha, _path: "0" * 64
    try:
        inventory_blockers = MOD.u0_gate(
            accepted,
            accepted_evidence,
            canonical,
            contract(),
        )
    finally:
        MOD.git_json_blob_canonical_sha256 = original_blob_hash
    assert "u0_source_inventory_not_current_runner_git_blob" in inventory_blockers

    wrong_source = json.loads(json.dumps(accepted))
    wrong_source["source_census_sha256"] = "0" * 64
    wrong_source_evidence = accepted_u0_evidence(wrong_source)
    wrong_source_canonical = canonical_u0_artifact(
        wrong_source, wrong_source_evidence
    )
    assert "u0_recovery_source_census_hash_mismatch" in MOD.u0_gate(
        wrong_source,
        wrong_source_evidence,
        wrong_source_canonical,
        contract(),
    )

    forged = valid_u0()
    forged_sha = "d" * 40
    forged["audit_default_branch_sha"] = forged_sha
    assert "u0_census_audit_sha_not_current_default_branch" in (
        u0_gate_with_accepted_test_default(forged)
    )


def test_u0_canonical_artifact_is_verified_from_github() -> None:
    census = valid_u0()
    evidence = accepted_u0_evidence(census)
    archive_buffer = io.BytesIO()
    with zipfile.ZipFile(archive_buffer, "w") as archive:
        archive.writestr(
            "github_census.json",
            json.dumps(valid_source_u0(census["audit_default_branch_sha"])),
        )
        archive.writestr("github_recovery_census.json", json.dumps(census))
        archive.writestr("u0_accepted_evidence.json", json.dumps(evidence))
    artifact_id = 287
    run_id = 2870805
    audit_sha = census["audit_default_branch_sha"]
    artifact = {
        "id": artifact_id,
        "name": "run287-u0-accepted-evidence",
        "expired": False,
        "digest": "sha256:" + "a" * 64,
        "workflow_run": {
            "id": run_id,
            "head_sha": audit_sha,
            "head_branch": "master",
        },
    }
    run = {
        "id": run_id,
        "path": ".github/workflows/run287_u0_acceptance.yml",
        "event": "workflow_dispatch",
        "head_branch": "master",
        "head_sha": audit_sha,
        "status": "completed",
        "conclusion": "success",
    }
    live_branches = [
        {"name": "master", "commit": {"sha": audit_sha}}
    ]
    live_pull_requests = [
        {
            "number": 1,
            "head": {"ref": "legacy-1", "sha": "c" * 40},
            "base": {"sha": audit_sha},
            "updated_at": "2026-08-10T00:00:00Z",
        }
    ]
    namespace_stale = False
    original = MOD.subprocess.check_output

    def fake_check_output(command, **_kwargs):
        endpoint = command[-1]
        if endpoint.endswith(f"/artifacts/{artifact_id}"):
            return json.dumps(artifact).encode("utf-8")
        if endpoint.endswith(f"/runs/{run_id}"):
            return json.dumps(run).encode("utf-8")
        if endpoint.endswith(f"/artifacts/{artifact_id}/zip"):
            return archive_buffer.getvalue()
        if endpoint.endswith("/branches?per_page=100"):
            rows = list(live_branches)
            if namespace_stale:
                rows.append(
                    {"name": "new-experiment", "commit": {"sha": "d" * 40}}
                )
            return json.dumps([rows]).encode("utf-8")
        if endpoint.endswith("/pulls?state=all&per_page=100"):
            return json.dumps([live_pull_requests]).encode("utf-8")
        raise AssertionError(f"unexpected GitHub API endpoint:{endpoint}")

    MOD.subprocess.check_output = fake_check_output
    try:
        canonical = MOD.load_canonical_u0_artifact(artifact_id, contract())
    finally:
        MOD.subprocess.check_output = original
    assert canonical["verified"] is True
    assert canonical["workflow_run_id"] == run_id
    assert MOD.canonical_sha256(canonical["census"]) == MOD.canonical_sha256(
        census
    )
    assert MOD.canonical_sha256(
        canonical["source_census"]
    ) == MOD.canonical_sha256(valid_source_u0(audit_sha))
    assert MOD.canonical_sha256(
        canonical["accepted_evidence"]
    ) == MOD.canonical_sha256(evidence)
    assert canonical["source_observed_at_utc"] == (
        valid_source_u0(audit_sha)["generated_at_utc"]
    )
    assert canonical["live_repository_namespace_sha256"] == canonical[
        "repository_namespace_sha256"
    ]

    namespace_stale = True
    MOD.subprocess.check_output = fake_check_output
    try:
        MOD.load_canonical_u0_artifact(artifact_id, contract())
    except ValueError as exc:
        assert "stale for the live repository namespace" in str(exc)
    else:
        raise AssertionError("stale U0 repository namespace was accepted")
    finally:
        MOD.subprocess.check_output = original
    namespace_stale = False

    duplicate_archive = io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        with zipfile.ZipFile(duplicate_archive, "w") as archive:
            archive.writestr(
                "github_census.json",
                json.dumps(
                    valid_source_u0(census["audit_default_branch_sha"])
                ),
            )
            archive.writestr("github_census.json", json.dumps({}))
            archive.writestr("github_recovery_census.json", json.dumps(census))
            archive.writestr("u0_accepted_evidence.json", json.dumps(evidence))
    archive_buffer = duplicate_archive
    MOD.subprocess.check_output = fake_check_output
    try:
        MOD.load_canonical_u0_artifact(artifact_id, contract())
    except ValueError as exc:
        assert "missing or duplicated" in str(exc)
    else:
        raise AssertionError("non-canonical U0 artifact layout was accepted")
    finally:
        MOD.subprocess.check_output = original


def test_missing_exact_label_provenance_blocks_even_with_u0_allowed() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        frame = synthetic_frame(months=18)
        frame = frame.drop(columns=["r_6m_label_end_date"])
        frame["bench_r_3m"] = np.nan
        feature_store = root / "features.parquet"
        frame.to_parquet(feature_store)
        census = root / "census.json"
        census.write_text(json.dumps(valid_u0()), encoding="utf-8")
        summary = run_with_accepted_test_u0(
            Namespace(
                contract=str(CONTRACT_PATH),
                u0_census=str(census),
                feature_store=str(feature_store),
                output_dir=str(root / "out"),
            )
        )
        joined = "|".join(summary["blockers"])
        assert "feature_store_missing_required_columns:r_6m_label_end_date" in joined
        assert summary["historical_model_fit_executed"] is False


def test_zero_weight_21d_labels_are_optional_for_monthly_selection() -> None:
    cfg = contract()
    optional_columns = [
        cfg["horizons"]["21"][key]
        for key in (
            "stock_return",
            "benchmark_return",
            "stock_label_end",
            "benchmark_label_end",
        )
    ]
    missing = synthetic_frame(months=48).drop(columns=optional_columns)
    assert not MOD.input_readiness(missing, cfg)
    prepared = MOD.prepare_frame(missing, cfg)
    predictions, audit, _ = MOD.walk_forward_predictions(prepared, cfg)
    assert not predictions.empty
    assert predictions["expected_alpha_21d"].isna().all()
    assert predictions["expected_alpha_63d"].notna().all()
    assert (
        audit.loc[audit["horizon"].eq(21), "status"]
        .eq("UNAVAILABLE_TIMING_ONLY_INSUFFICIENT_TRAINING")
        .any()
    )

    all_null = synthetic_frame(months=18)
    for column in optional_columns:
        all_null[column] = pd.NaT if column.endswith("_date") else np.nan
    assert not MOD.input_readiness(all_null, cfg)

    missing_timing_feature = synthetic_frame(months=48).drop(columns=["atr14_pct"])
    assert not MOD.input_readiness(missing_timing_feature, cfg)
    prepared_timing = MOD.prepare_frame(missing_timing_feature, cfg)
    timing_predictions, timing_audit, _ = MOD.walk_forward_predictions(
        prepared_timing, cfg
    )
    assert not timing_predictions.empty
    assert timing_predictions["entry_timing_score"].isna().all()
    assert timing_audit["status"].eq("UNAVAILABLE_TIMING_ONLY_MISSING_FEATURES").any()


def test_required_selection_features_must_be_usable() -> None:
    cfg = contract()
    unusable = synthetic_frame(months=18)
    unusable["rs_benchmark_3m"] = "not-numeric"
    blockers = MOD.input_readiness(unusable, cfg)
    assert "selection_feature_unusable:63:rs_benchmark_3m" in blockers

    latest_unusable = synthetic_frame(months=18)
    latest = latest_unusable["feature_date"].max()
    latest_unusable.loc[
        latest_unusable["feature_date"].eq(latest), "rs_benchmark_3m"
    ] = np.nan
    latest_blockers = MOD.input_readiness(latest_unusable, cfg)
    assert (
        "selection_feature_unusable_on_decision_date:63:rs_benchmark_3m"
        in latest_blockers
    )

    historical_gap = synthetic_frame(months=18)
    middle = sorted(historical_gap["feature_date"].unique())[5]
    historical_gap.loc[
        historical_gap["feature_date"].eq(middle), "rs_benchmark_3m"
    ] = np.nan
    assert (
        "selection_feature_unusable_on_decision_date:63:rs_benchmark_3m"
        in MOD.input_readiness(historical_gap, cfg)
    )


def test_walk_forward_is_exactly_purged_and_learns_expected_return() -> None:
    cfg = contract()
    raw = synthetic_frame()
    raw["future_return_leak"] = np.arange(len(raw), dtype=float)
    prepared = MOD.prepare_frame(raw, cfg)
    predictions, audit, latest_models = MOD.walk_forward_predictions(prepared, cfg)
    assert not predictions.empty
    fitted = audit[audit["status"].eq("FIT_PIT_PURGED")]
    assert not fitted.empty
    assert fitted["label_strictly_before_decision"].astype(bool).all()
    assert fitted["training_feature_on_or_before_embargo"].astype(bool).all()
    assert (
        pd.to_datetime(fitted["max_label_available_at"])
        < pd.to_datetime(fitted["decision_date"])
    ).all()
    assert (
        pd.to_datetime(fitted["max_training_feature_date"])
        <= pd.to_datetime(fitted["embargo_cutoff"])
    ).all()
    used_features = {
        feature
        for horizon in latest_models["horizons"].values()
        for feature in horizon["features"]
    }
    assert "future_return_leak" not in used_features
    assert used_features.issubset(
        {
            feature
            for horizon in MOD.HORIZONS
            for feature in cfg["features"][str(horizon)]
        }
    )

    metrics = MOD.evaluate_predictions(predictions, cfg)
    full_63 = metrics["windows"]["full"]["horizons"]["63"][
        "benchmark_excess"
    ]
    oos_63 = metrics["windows"]["oos"]["horizons"]["63"][
        "benchmark_excess"
    ]
    assert full_63["rows"] > 500
    assert full_63["mean_monthly_spearman_ic"] > 0.7
    assert full_63["top_bottom_realized_spread"] > 0.05
    assert oos_63["rows"] > 100
    assert oos_63["mean_monthly_spearman_ic"] > 0.7

    proposal = MOD.public_latest_proposal(predictions)
    assert not proposal.empty
    assert not any(column.startswith("realized_") for column in proposal.columns)
    assert not any(column.startswith("label_available_at_") for column in proposal.columns)
    assert proposal["research_only"].eq(True).all()
    assert "entry_timing_score" in proposal.columns


def test_benchmark_identity_and_forward_dates_are_fail_closed() -> None:
    cfg = contract()
    inconsistent = synthetic_frame(months=18)
    same_date = inconsistent["feature_date"].eq(inconsistent["feature_date"].iloc[0])
    first_index = inconsistent.index[same_date][0]
    inconsistent.loc[first_index, "bench_r_3m"] = 0.99
    try:
        MOD.prepare_frame(inconsistent, cfg)
    except ValueError as exc:
        assert "benchmark return is not unique" in str(exc)
    else:
        raise AssertionError("inconsistent benchmark return was accepted")

    nonforward = synthetic_frame(months=18)
    first_decision = nonforward["feature_date"].eq(nonforward.loc[0, "feature_date"])
    nonforward.loc[first_decision, "r_1m_label_end_date"] = nonforward.loc[
        first_decision, "feature_date"
    ]
    nonforward.loc[first_decision, "bench_r_1m_label_end_date"] = nonforward.loc[
        first_decision, "feature_date"
    ]
    try:
        MOD.prepare_frame(nonforward, cfg)
    except ValueError as exc:
        assert "label end is not exact NYSE horizon:21" in str(exc)
    else:
        raise AssertionError("same-day forward label was accepted")

    wrong_benchmark = synthetic_frame(months=18)
    wrong_benchmark["benchmark_identity"] = "^GSPC"
    try:
        MOD.prepare_frame(wrong_benchmark, cfg)
    except ValueError as exc:
        assert "benchmark identity provenance mismatch" in str(exc)
    else:
        raise AssertionError("a non-SPY benchmark was accepted")

    mismatched_end = synthetic_frame(months=18)
    mismatched_end.loc[0, "r_3m_label_end_date"] = (
        pd.Timestamp(mismatched_end.loc[0, "r_3m_label_end_date"])
        + pd.Timedelta(days=1)
    )
    try:
        MOD.prepare_frame(mismatched_end, cfg)
    except ValueError as exc:
        assert "stock/benchmark label end mismatch" in str(exc)
    else:
        raise AssertionError("mismatched stock/benchmark label ends were accepted")

    mixed_end = synthetic_frame(months=18)
    shifted = pd.Timestamp(mixed_end.loc[0, "r_6m_label_end_date"]) + pd.Timedelta(days=1)
    mixed_end.loc[0, "r_6m_label_end_date"] = shifted
    mixed_end.loc[0, "bench_r_6m_label_end_date"] = shifted
    try:
        MOD.prepare_frame(mixed_end, cfg)
    except ValueError as exc:
        assert (
            "mixed cross-sectional label end dates" in str(exc)
            or "benchmark label end is not unique" in str(exc)
        )
    else:
        raise AssertionError("mixed cross-sectional label ends were accepted")

    wrong_horizon = synthetic_frame(months=18)
    first_date = pd.Timestamp(wrong_horizon.loc[0, "feature_date"])
    next_session = MOD.NYSE.valid_days(
        start_date=first_date + pd.Timedelta(days=1),
        end_date=first_date + pd.Timedelta(days=10),
    ).tz_localize(None).normalize()[0]
    first_rows = wrong_horizon["feature_date"].eq(first_date)
    wrong_horizon.loc[first_rows, "r_3m_label_end_date"] = next_session
    wrong_horizon.loc[first_rows, "bench_r_3m_label_end_date"] = next_session
    try:
        MOD.prepare_frame(wrong_horizon, cfg)
    except ValueError as exc:
        assert "label end is not exact NYSE horizon:63" in str(exc)
    else:
        raise AssertionError("a non-63-session label horizon was accepted")

    partial_required = synthetic_frame(months=18)
    partial_required.loc[0, "r_3m_label_end_date"] = ""
    try:
        MOD.prepare_frame(partial_required, cfg)
    except ValueError as exc:
        assert "partial required label provenance:63" in str(exc)
    else:
        raise AssertionError("a partial required label row was accepted")

    unparseable_required = synthetic_frame(months=18)
    unparseable_required["r_6m"] = unparseable_required["r_6m"].astype(object)
    unparseable_required.loc[0, "r_6m"] = "not-a-return"
    try:
        MOD.prepare_frame(unparseable_required, cfg)
    except ValueError as exc:
        assert "unparseable required label provenance:126" in str(exc)
    else:
        raise AssertionError("an unparseable required label row was accepted")

    null_ticker = synthetic_frame(months=18)
    null_ticker.loc[0, "ticker"] = None
    try:
        MOD.prepare_frame(null_ticker, cfg)
    except ValueError as exc:
        assert "null ticker" in str(exc)
    else:
        raise AssertionError("a null ticker identity was accepted")

    blank_sector = synthetic_frame(months=18)
    blank_sector.loc[0, "sector"] = "  "
    try:
        MOD.prepare_frame(blank_sector, cfg)
    except ValueError as exc:
        assert "empty sector" in str(exc)
    else:
        raise AssertionError("a blank sector identity was accepted")


def test_21d_timing_unavailability_does_not_block_monthly_selection() -> None:
    cfg = contract()
    raw = synthetic_frame()
    raw["r_1m"] = 0.05
    prepared = MOD.prepare_frame(raw, cfg)
    predictions, audit, latest_models = MOD.walk_forward_predictions(prepared, cfg)
    assert not predictions.empty
    unavailable = audit[
        audit["status"].eq("UNAVAILABLE_TIMING_ONLY_INSUFFICIENT_TRAINING")
        & audit["horizon"].eq(21)
    ]
    assert not unavailable.empty
    assert predictions["expected_alpha_21d"].isna().all()
    assert predictions["entry_timing_score"].isna().all()
    assert predictions["expected_alpha_63d"].notna().all()
    assert predictions["expected_alpha_126d"].notna().all()
    assert latest_models["horizons"]["21"]["status"].startswith("UNAVAILABLE_TIMING_ONLY")


def test_semantic_failure_and_stale_latest_are_auditable_blocks() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        census = root / "census.json"
        census.write_text(json.dumps(valid_u0()), encoding="utf-8")

        duplicate = pd.concat(
            [synthetic_frame(months=18), synthetic_frame(months=18).iloc[[0]]],
            ignore_index=True,
        )
        duplicate_store = root / "duplicate.parquet"
        duplicate.to_parquet(duplicate_store)
        duplicate_output = root / "duplicate_out"
        duplicate_summary = run_with_accepted_test_u0(
            Namespace(
                contract=str(CONTRACT_PATH),
                u0_census=str(census),
                feature_store=str(duplicate_store),
                output_dir=str(duplicate_output),
            )
        )
        assert duplicate_summary["status"] == MOD.BLOCKED_STATUS
        assert "feature_store_semantic_validation_failed" in "|".join(
            duplicate_summary["blockers"]
        )
        assert (duplicate_output / "summary.json").is_file()
        assert (duplicate_output / "source_manifest.json").is_file()

        valid_store = root / "valid.parquet"
        synthetic_frame(months=48).to_parquet(valid_store)
        stale_output = root / "stale_out"
        original = MOD.walk_forward_predictions

        def stale_predictions(prepared, cfg):
            predictions, audit, models = original(prepared, cfg)
            latest = predictions["feature_date"].max()
            return predictions[predictions["feature_date"].lt(latest)], audit, models

        MOD.walk_forward_predictions = stale_predictions
        try:
            stale_summary = run_with_accepted_test_u0(
                Namespace(
                    contract=str(CONTRACT_PATH),
                    u0_census=str(census),
                    feature_store=str(valid_store),
                    output_dir=str(stale_output),
                )
            )
        finally:
            MOD.walk_forward_predictions = original
        assert stale_summary["status"] == MOD.BLOCKED_STATUS
        assert "latest_input_decision_not_scored" in "|".join(stale_summary["blockers"])
        assert pd.read_csv(stale_output / "latest_expected_return_proposal.csv").empty


def test_undersized_latest_sectors_are_not_scored() -> None:
    cfg = contract()
    raw = synthetic_frame()
    latest = raw["feature_date"].max()
    latest_index = raw.index[raw["feature_date"].eq(latest)]
    raw.loc[latest_index[:4], "sector"] = "TINY"
    prepared = MOD.prepare_frame(raw, cfg)
    predictions, audit, _ = MOD.walk_forward_predictions(prepared, cfg)
    latest_predictions = predictions[predictions["feature_date"].eq(latest)]
    assert not latest_predictions.empty
    assert "TINY" not in set(latest_predictions["sector"])
    source_latest = raw[raw["feature_date"].eq(latest)]
    sector_sizes = source_latest.groupby("sector")["ticker"].size()
    assert latest_predictions["sector"].map(sector_sizes).ge(5).all()
    latest_audit = audit[
        audit["decision_date"].eq(latest)
        & audit["horizon"].isin([63, 126])
    ]
    assert latest_audit["scoring_sector_ineligible_rows"].gt(0).all()


def test_unreadable_u0_census_writes_blocked_packet() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        feature_store = root / "features.parquet"
        synthetic_frame(months=18).to_parquet(feature_store)
        census = root / "census.json"
        census.write_text('{"duplicate": 1, "duplicate": 2}', encoding="utf-8")
        output = root / "out"
        summary = MOD.run(
            Namespace(
                contract=str(CONTRACT_PATH),
                u0_census=str(census),
                feature_store=str(feature_store),
                output_dir=str(output),
            )
        )
        assert summary["status"] == MOD.BLOCKED_STATUS
        assert "u0_census_unreadable:ValueError" in summary["blockers"]
        assert (output / "summary.json").is_file()
        assert (output / "source_manifest.json").is_file()


def test_allowed_synthetic_run_writes_only_research_outputs() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        feature_store = root / "features.parquet"
        synthetic_frame(months=48).to_parquet(feature_store)
        census = root / "census.json"
        census.write_text(json.dumps(valid_u0()), encoding="utf-8")
        output = root / "out"
        summary = run_with_accepted_test_u0(
            Namespace(
                contract=str(CONTRACT_PATH),
                u0_census=str(census),
                feature_store=str(feature_store),
                output_dir=str(output),
            )
        )
        assert summary["status"] == MOD.READY_STATUS
        assert summary["historical_model_fit_executed"] is True
        assert summary[
            "conservative_historical_trial_count_lower_bound"
        ] == 5
        assert summary["historical_backtest_executed"] is False
        assert summary["target_books_written"] is False
        assert summary["orders_generated"] is False
        assert not (output / "main_target.csv").exists()
        assert not (output / "concentrated_target.csv").exists()
        manifest = json.loads(
            (output / "source_manifest.json").read_text(encoding="utf-8")
        )
        assert manifest["historical_fit_executed"] is True
        assert manifest[
            "conservative_historical_trial_count_lower_bound"
        ] == 5
        assert manifest["historical_backtest_executed"] is False
        metrics = json.loads(
            (output / "expected_return_metrics.json").read_text(
                encoding="utf-8"
            )
        )
        assert metrics["multiple_testing_context"][
            "conservative_historical_trial_count_lower_bound"
        ] == 5
        proposal = pd.read_csv(output / "latest_expected_return_proposal.csv")
        assert not any(column.startswith("realized_") for column in proposal.columns)
        assert "target_weight" not in proposal.columns


def test_source_contains_no_broker_or_promotion_execution() -> None:
    source = (ROOT / "tools" / "run_run287_expected_return_challenger.py").read_text(
        encoding="utf-8"
    )
    assert "run_broker_ledger_replay" not in source
    assert "target_books_written\": True" not in source
    assert "automatic_promotion_allowed\": True" not in source


def test_feature_store_builder_materializes_spy_provenance() -> None:
    from r1000_config import EngineConfig
    import r1000_pipeline as pipeline

    cfg = EngineConfig()
    cfg.benchmark_history_source = "yfinance"
    cfg.benchmark_ticker = "SPY"
    decision = pd.Timestamp("2022-01-31")
    sessions = MOD.NYSE.valid_days(
        start_date=decision - pd.Timedelta(days=10),
        end_date=decision + pd.Timedelta(days=1200),
    ).tz_localize(None).normalize()
    close = pd.Series(
        np.linspace(100.0, 200.0, len(sessions)), index=sessions
    )
    original = pipeline.load_benchmark_price_series
    pipeline.load_benchmark_price_series = lambda _cfg, _paths: close
    try:
        frame = pipeline.attach_benchmark_forward_returns(
            cfg, {}, pd.DataFrame({"rebalance_date": [decision]})
        )
    finally:
        pipeline.load_benchmark_price_series = original
    assert frame.loc[0, "benchmark_identity"] == "SPY"
    assert frame.loc[0, "benchmark_source"] == "YF:SPY"
    assert pd.Timestamp(frame.loc[0, "bench_r_3m_label_end_date"]) == (
        sessions[sessions > decision][cfg.target_3m_days]
    )


def test_canonical_u0_workflow_is_research_only() -> None:
    path = ROOT / ".github" / "workflows" / "run287_u0_acceptance.yml"
    source = path.read_text(encoding="utf-8")
    assert "workflow_dispatch:" in source
    assert "refs/heads/master" in source
    assert "run287-u0-accepted-evidence" in source
    assert "build_run287_u0_v3_acceptance.py" in source
    assert "github_recovery_census.json" in source
    assert "+refs/pull/*/head:refs/run287-u0-pull-heads/*" in source
    assert "run287-u0-v2-acceptance" not in source
    assert "actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02" in source
    diagnostic = "name: run287-u0-census-diagnostic"
    accepted = "name: run287-u0-accepted-evidence"
    gate = "- name: Require complete U0 and create acceptance envelope"
    assert diagnostic in source
    assert "github_census_summary.json" in source
    assert "experiment_candidates.csv" in source
    assert source.index(diagnostic) < source.index(gate) < source.index(accepted)
    assert source.count(accepted) == 1
    forbidden = (
        "run_broker_ledger_replay",
        "main_target.csv",
        "concentrated_target.csv",
        "git push",
        "production_or_live_trading_enabled: true",
    )
    assert not any(token in source for token in forbidden)




def _er_v2_h1_fixture():
    cfg = MOD.read_json(ROOT / "docs" / "run287_expected_return_v2_contract.json")
    decision = "2026-10-19T15:00:00Z"
    entry_day = pd.Timestamp("2025-09-15")
    end = MOD.expected_nyse_label_ends(pd.Series([entry_day]), 252).iloc[0]
    close = MOD.NYSE.schedule(start_date=end, end_date=end)["market_close"].iloc[0]
    row = {
        "asset_id": "US:EXAMPLE-SECURITY", "issuer_id": "CIK:0000000001",
        "feature_date": entry_day, "benchmark_identity": "SPY",
        "benchmark_source": "YF:SPY", "security_lifecycle_status": "ACTIVE",
        "stock_return_basis": "TOTAL_RETURN", "benchmark_return_basis": "TOTAL_RETURN",
        "r_12m": 0.12, "bench_r_12m": 0.06,
        "r_12m_label_end_date": end, "bench_r_12m_label_end_date": end,
        "label_12m_available_at": (close + pd.Timedelta(seconds=1)).isoformat(),
    }
    return cfg, row, decision


@patch.object(MOD, "_v2_h1_observed_at", return_value=pd.Timestamp("2026-12-01T00:00:00Z"))
def test_er_v2_h1_252_contract_and_labels(_clock) -> None:
    """V2 H1 is label-only: no model, ER, A5, or historical PIT authority."""
    def check(value, name):
        # Still executable under python -O; no assert-based safety guards.
        if not value:
            raise AssertionError(name)
    cfg = MOD.read_json(ROOT / "docs" / "run287_expected_return_v2_contract.json")
    check(MOD.validate_v2_h1_252_contract(cfg) is cfg, "V2 contract acceptance")
    check(MOD.HORIZONS == (21, 63, 126), "V1 horizon preservation")
    check(cfg["purge_and_windows"]["embargo_nyse_sessions"] == 252, "252 embargo")
    check(cfg["safety"]["model_fit_allowed"] is False, "V2 model fit disabled")
    check(cfg["safety"]["validated_er_allowed"] is False, "V2 validated ER disabled")

    for key, value in (("version", "IMPROPER"),
                       ("purge_and_windows", {"embargo_nyse_sessions": 126})):
        changed = json.loads(json.dumps(cfg))
        changed[key] = value
        try:
            MOD.validate_v2_h1_252_contract(changed)
        except ValueError:
            pass
        else:
            raise AssertionError("a modified V2 H1 contract passed")

    _, row, decision = _er_v2_h1_fixture()
    entry_day = row["feature_date"]
    end = row["r_12m_label_end_date"]
    close = MOD.NYSE.schedule(start_date=end, end_date=end)["market_close"].iloc[0]
    ok = MOD.audit_v2_h1_252_labels(pd.DataFrame([row]), cfg, decision_at=decision)
    check(ok["cohort_denominator"] == 1, "positive denominator")
    check(ok["precheck_consistent_rows"] == 1, "positive precheck")
    check(ok["records"][0]["observed_excess_return"] == 0.06, "excess arithmetic")
    check(ok["records"][0]["net_expected_return_12m"] is None, "net ER null")
    check(ok["model_fit_allowed"] is False and ok["A5_eligible_input"] is False, "no economic authority")

    cases = (
        ({"bench_r_12m_label_end_date": end + pd.Timedelta(days=1)}, "BENCHMARK_LABEL_END_NOT_EXACT_252"),
        ({"r_12m_label_end_date": None}, "STOCK_LABEL_END_MISSING"),
        ({"r_12m": None}, "STOCK_RETURN_INVALID_OR_MISSING"),
        ({"bench_r_12m": float("nan")}, "BENCHMARK_RETURN_INVALID_OR_MISSING"),
        ({"r_12m": True}, "STOCK_RETURN_INVALID_OR_MISSING"),
        ({"r_12m": -1.1}, "STOCK_RETURN_INVALID_OR_MISSING"),
        ({"r_12m": "0.14"}, "STOCK_RETURN_INVALID_OR_MISSING"),
        ({"benchmark_identity": "QQQ"}, "BENCHMARK_IDENTITY_MISMATCH"),
        ({"benchmark_source": "INDEX:SP500"}, "BENCHMARK_SOURCE_MISMATCH"),
        ({"benchmark_return_basis": "PROVIDER_ADJUSTED_CLOSE_PROXY"}, "RETURN_BASIS_MISMATCH_OR_UNKNOWN"),
        ({"security_lifecycle_status": "DELISTED"}, "TERMINAL_PROCEEDS_A1_ADMISSION_REQUIRED"),
        ({"security_lifecycle_status": []}, "LIFECYCLE_UNKNOWN"),
        ({"security_lifecycle_status": {"ACTIVE": True}}, "LIFECYCLE_UNKNOWN"),
        ({"label_12m_available_at": "2026-10-19"}, "LABEL_AVAILABILITY_MISSING_OR_UNVERIFIED_CLOCK"),
        ({"label_12m_available_at": decision}, "LABEL_NOT_MATURE_STRICTLY_BEFORE_DECISION"),
        ({"label_12m_available_at": (close - pd.Timedelta(seconds=1)).isoformat()},
         "LABEL_AVAILABLE_BEFORE_ACTUAL_NYSE_CLOSE"),
        ({"feature_date": pd.Timestamp("2026-04-01")}, "FEATURE_WITHIN_252_SESSION_EMBARGO"),
    )
    for mutation, expected_blocker in cases:
        candidate = row.copy(); candidate.update(mutation)
        result = MOD.audit_v2_h1_252_labels(pd.DataFrame([candidate]), cfg, decision_at=decision)
        check(result["cohort_denominator"] == 1, "negative case denominator")
        check(result["precheck_consistent_rows"] == 0, "negative case refused")
        check(expected_blocker in result["records"][0]["blockers"], repr((mutation, result)))
        check(result["records"][0]["net_expected_return_12m"] is None, "blocked net ER null")

    both = pd.DataFrame([row,row.copy()])
    try:
        MOD.audit_v2_h1_252_labels(both,cfg,decision_at=decision)
    except ValueError as exc:
        check("duplicate_asset_decision" in str(exc), "duplicate refusal")
    else:
        raise AssertionError("duplicate security/decision accepted")

    # Exact NYSE calendar includes U.S. holidays, early closures and leap years.
    for date in ("2025-04-17", "2025-11-28", "2025-10-20"):
        expected = MOD.expected_nyse_label_ends(pd.Series([pd.Timestamp(date)]),252).iloc[0]
        sessions = MOD.NYSE.valid_days(
            start_date=date, end_date=pd.Timestamp(date)+pd.Timedelta(days=770)
        ).tz_localize(None).normalize()
        future = sessions[sessions > pd.Timestamp(date)]
        check(expected == future[252], "exact NYSE 252 price interval")
    check(MOD.nyse_embargo_cutoffs([pd.Timestamp("2026-10-19")],252)[pd.Timestamp("2026-10-19")] < pd.Timestamp("2026-10-19"), "embargo cutoff")

    # UTC midnight must never advance a U.S. NYSE embargo clock.
    for when, session in (
        ("2026-10-19T23:30:00Z", "2026-10-19"),
        ("2026-10-20T00:30:00Z", "2026-10-19"),
        ("2026-10-20T13:00:00Z", "2026-10-19"),
        ("2026-10-20T21:00:00Z", "2026-10-20"),
        ("2026-10-18T17:00:00Z", "2026-10-16"),
        ("2026-11-29T17:00:00Z", "2026-11-27"),
    ):
        boundary = MOD.audit_v2_h1_252_labels(pd.DataFrame([row]), cfg, decision_at=when)
        check(boundary["decision_completed_nyse_session"] == session,
              "NY-clock session mismatch: " + when)
    for before, after in (
        ("2026-10-19T23:30:00Z", "2026-10-20T00:30:00Z"),
        ("2026-10-20T13:00:00Z", "2026-10-20T21:00:00Z"),
    ):
        first = MOD.audit_v2_h1_252_labels(pd.DataFrame([row]), cfg, decision_at=before)
        second = MOD.audit_v2_h1_252_labels(pd.DataFrame([row]), cfg, decision_at=after)
        if first["decision_completed_nyse_session"] == second["decision_completed_nyse_session"]:
            check(first["embargo_cutoff_nyse_session"] == second["embargo_cutoff_nyse_session"],
                  "same U.S. session changed 252 embargo")


def _er_v2_h1_check(value, reason):
    if not value:
        raise AssertionError(reason)


def test_er_v2_h1_benchmark_cohort_conflicts() -> None:
    cfg, row, decision = _er_v2_h1_fixture()
    second = dict(row, asset_id="US:OTHER-SECURITY", issuer_id="CIK:0000000002")
    with patch.object(MOD, "_v2_h1_observed_at", return_value=pd.Timestamp("2026-10-20T18:00:00Z")):
        equal = MOD.audit_v2_h1_252_labels(pd.DataFrame([row, second]), cfg, decision_at=decision)
        _er_v2_h1_check(equal["precheck_consistent_rows"] == 2, "consistent cohort accepted")
        conflicting = dict(second, bench_r_12m=0.07)
        for supplied in ([row, conflicting], [conflicting, row],
                         [row, dict(conflicting, security_lifecycle_status="DELISTED")]):
            result = MOD.audit_v2_h1_252_labels(pd.DataFrame(supplied), cfg, decision_at=decision)
            _er_v2_h1_check(result["cohort_denominator"] == 2, "conflicting cohort rows retained")
            _er_v2_h1_check(result["precheck_consistent_rows"] == 0, "conflicting cohort rejected")
            for record in result["records"]:
                _er_v2_h1_check("BENCHMARK_RETURN_CONFLICT_FOR_FEATURE_DATE" in record["blockers"], "SPY conflict recorded on every affected row")
                _er_v2_h1_check(record["observed_spy_return"] is None, "conflicted SPY value remains null")
                _er_v2_h1_check(record["observed_excess_return"] is None, "conflicted excess return remains null")
        other_date = dict(second, feature_date=pd.Timestamp("2025-09-12"), bench_r_12m=0.07)
        other_end = MOD.expected_nyse_label_ends(pd.Series([other_date["feature_date"]]), 252).iloc[0]
        other_date.update(r_12m_label_end_date=other_end, bench_r_12m_label_end_date=other_end,
                         label_12m_available_at=row["label_12m_available_at"])
        independent = MOD.audit_v2_h1_252_labels(pd.DataFrame([row, other_date]), cfg, decision_at=decision)
        _er_v2_h1_check(independent["precheck_consistent_rows"] == 2, "different feature dates remain independent")


def test_er_v2_h1_noncanonical_identities() -> None:
    cfg, row, decision = _er_v2_h1_fixture()
    for field in ("asset_id", "issuer_id"):
        for value in (row[field] + " ", " " + row[field], row[field] + "\n",
                      row[field] + "\t", "US:bad identity", "US:\u200bID", "/ID", "a" * 201,
                      "", None, [], {}):
            try:
                MOD.audit_v2_h1_252_labels(pd.DataFrame([row, dict(row, **{field: value})]),
                                           cfg, decision_at=decision)
            except ValueError as exc:
                _er_v2_h1_check("noncanonical_security_identity" in str(exc), "identity rejected before deduplication")
            else:
                raise AssertionError("noncanonical " + field + " accepted: " + repr(value))


def test_er_v2_h1_decision_bounded_by_observed_clock() -> None:
    cfg, row, _ = _er_v2_h1_fixture()
    observed = pd.Timestamp("2026-10-20T18:00:00Z")
    with patch.object(MOD, "_v2_h1_observed_at", return_value=observed) as clock:
        result = MOD.audit_v2_h1_252_labels(pd.DataFrame([row]), cfg,
                                           decision_at="2026-10-21T03:00:00+09:00")
        _er_v2_h1_check(result["precheck_consistent_rows"] == 1, "decision equal to observation accepted")
        _er_v2_h1_check(result["observed_at"] == observed.isoformat(), "receipt uses runtime UTC snapshot")
        _er_v2_h1_check(clock.call_count == 1, "runtime clock sampled once")
    for future in ("2026-10-20T18:00:00.000001Z", "2030-10-20T18:00:00Z"):
        with patch.object(MOD, "_v2_h1_observed_at", return_value=observed):
            try:
                # A claimed availability before a fake future decision is still future evidence.
                MOD.audit_v2_h1_252_labels(pd.DataFrame([dict(row,
                    label_12m_available_at="2026-10-20T18:00:00.000001Z")]),
                    cfg, decision_at=future)
            except ValueError as exc:
                _er_v2_h1_check(str(exc) == "v2_h1_future_decision", "future decision rejected before labels")
            else:
                raise AssertionError("caller-supplied future decision accepted")


def _pre_fit_check(condition, message):
    if not condition:
        raise AssertionError(message)


def _pre_fit_fixture(history=("2024-01-31", "2024-02-29", "2024-03-28", "2024-04-30"), *, size=50):
    """200 mature rows on four dates plus 50 unlabelled prediction rows.

    All originals are disposable synthetic metadata, never Source admission.
    The denominator includes selection failures and unknowns, not winners only.
    """
    cfg = contract()
    days = pd.to_datetime([*history, "2026-11-10"])
    decision = "2026-11-11T08:00:00Z"
    features = sorted({n for names in cfg["features"].values() for n in names})
    ends = {h: MOD.expected_nyse_label_ends(pd.Series(days), h) for h in MOD.HORIZONS}
    rows, universe, actions, clocks, labels = [], [], [], [], []
    requests = [dict(role=role, dataset_id=dataset, data_generation_id=str(i+1)*64,
        expected_row_set_sha256=str(i+3)*64, instrument_ids=[role+":T"+str(n) for n in range(size)],
        required_sessions=[d.date().isoformat() for d in days], required_start=str(days[0].date()),
        required_end=str(days[-1].date()), minimum_rows=5, consumer_id="SYNTHETIC:PREFIT:"+role)
        for i, (role, dataset) in enumerate(MOD.PRE_FIT_DATASETS.items())]
    row_sets = {r["role"]: r["expected_row_set_sha256"] for r in requests}
    close_cache = {}
    def after_close(day):
        day = pd.Timestamp(day)
        if day not in close_cache:
            close_cache[day] = (pd.Timestamp(MOD.NYSE.schedule(start_date=day, end_date=day).iloc[0]["market_close"])
                                + pd.Timedelta(minutes=1)).isoformat()
        return close_cache[day]
    for di, day in enumerate(days):
        for ti in range(size):
            ticker = "T"+str(ti)
            key = dict(feature_date=day.date().isoformat(), ticker=ticker)
            row = dict(feature_date=day, rebalance_date=day, ticker=ticker, sector="S"+str(ti%5),
                benchmark_identity="SPY", benchmark_source="YF:SPY",
                **{n: ti/100+ni/1000 for ni,n in enumerate(features)})
            for h, spec in cfg["horizons"].items():
                horizon = int(h); latest = di == len(days)-1
                row[spec["stock_return"]] = np.nan if latest else .10+ti/1000
                row[spec["benchmark_return"]] = np.nan if latest else .03
                row[spec["stock_label_end"]] = row[spec["benchmark_label_end"]] = pd.NaT if latest else ends[horizon].iloc[di]
                labels.append(dict(**key,horizon=horizon,benchmark_identity="SPY",benchmark_source="YF:SPY",
                    source_row_sets=row_sets,available_at=None if latest else after_close(ends[horizon].iloc[di]),
                    **{name:MOD.json_clean(row[spec[name]]) for name in
                       ("stock_return","benchmark_return","stock_label_end","benchmark_label_end")}))
            rows.append(row)
            status = ("SELECTED","UNSELECTED","BLOCKED","UNKNOWN")[ti%4]
            universe.append(dict(**key,selection_status=status,issuer_id="SYNTHETIC:ISSUER:"+str(ti),
                reader_instrument_ids={role:role+":"+ticker for role in MOD.PRE_FIT_DATASETS}))
            actions.append(dict(**key,selection_status=status,
                action={"SELECTED":"HOLD","UNSELECTED":"UNSELECTED","BLOCKED":"BLOCKED","UNKNOWN":"UNKNOWN"}[status],
                original_decision_sha256=MOD.canonical_sha256(key)))
            clocks.append(dict(**key,decision_at=after_close(day),available_at=after_close(day),
                feature_sha256=MOD._binding_features(row,features),source_row_sets=row_sets))
    values = dict(universe=dict(rows=universe),decisions=dict(rows=actions),features=dict(rows=clocks),
        labels=dict(rows=labels),reader_requests=dict(requests=requests),
        experiment=dict(candidate_id="SYNTHETIC:ONE_FIXED_DECISION",experiment_ledger_sha256="a"*64,do_not_repeat_sha256="b"*64))
    return pd.DataFrame(rows), values, cfg, decision


def _pre_fit_binding(values, decision, feature_hash="f"*64):
    blobs = {role:json.dumps(MOD.json_clean(value),sort_keys=True,allow_nan=False).encode() for role,value in values.items()}
    refs = {role:dict(path=role+".json",bytes=len(raw),sha256=MOD.hashlib.sha256(raw).hexdigest()) for role,raw in blobs.items()}
    binding = dict(schema=MOD.PRE_FIT_BINDING_SCHEMA,decision_time=decision,
        feature_store_sha256=feature_hash,contract_sha256=MOD.EXPECTED_CONTRACT_SHA256,code_sha=MOD.git_head(),refs=refs)
    return binding, lambda ref:blobs[next(role for role,r in refs.items() if r==ref)], blobs


def _pre_fit_validate(frame, values, cfg, decision):
    binding, resolver, _ = _pre_fit_binding(values, decision)
    return MOD.validate_pre_fit_binding(frame,binding,cfg,feature_store_sha256="f"*64,artifact_resolver=resolver)


def test_pre_fit_partitioned_cohort_keeps_the_whole_denominator():
    for size in (257, 606, 920):
        frame, values, cfg, decision = _pre_fit_fixture(size=size)
        price, financial = values["reader_requests"]["requests"]
        ids = price["instrument_ids"]
        prices = [dict(price, instrument_ids=ids[offset:offset + 256],
                       data_generation_id=MOD.canonical_sha256(["price", offset]),
                       expected_row_set_sha256=MOD.canonical_sha256(["price_rows", offset]))
                  for offset in range(0, size, 256)]
        by_security = {security: request for request in prices for security in request["instrument_ids"]}
        # Two classes of one issuer keep distinct price histories.
        issuers = {}
        for member in values["universe"]["rows"]:
            if member["ticker"] == "T256":
                member["issuer_id"] = "SYNTHETIC:ISSUER:0"
            issuers.setdefault(member["issuer_id"], set()).add(member["reader_instrument_ids"]["financial"])
        financial_by_issuer = {
            issuer: dict(financial, issuer_id=issuer, instrument_ids=sorted(financial_ids),
                         data_generation_id=MOD.canonical_sha256(["financial", issuer]),
                         expected_row_set_sha256=MOD.canonical_sha256(["financial_rows", issuer]))
            for issuer, financial_ids in issuers.items()}
        for role in ("features", "labels"):
            for row in values[role]["rows"]:
                ticker = row["ticker"]
                issuer = "SYNTHETIC:ISSUER:" + ("0" if ticker == "T256" else ticker[1:])
                sources = [by_security["prices:" + ticker], financial_by_issuer[issuer]]
                row.update(price_generation_id=sources[0]["data_generation_id"],
                           financial_generation_id=sources[1]["data_generation_id"],
                           source_row_sets={r["role"]: r["expected_row_set_sha256"] for r in sources})
        requests = prices + list(financial_by_issuer.values())

        def validate(selected, error=None):
            values["reader_requests"]["requests"] = selected
            binding, resolver, _ = _pre_fit_binding(values, decision)
            binding["schema"] = MOD.PRE_FIT_PARTITION_BINDING_SCHEMA
            try:
                result = MOD.validate_pre_fit_binding(
                    frame, binding, cfg, feature_store_sha256="f" * 64, artifact_resolver=resolver)
            except ValueError as exc:
                _pre_fit_check(error is not None and error in str(exc), str(exc))
                return None
            _pre_fit_check(error is None, "unexpected validation success")
            return result

        result = validate(requests)
        _pre_fit_check(result["denominator_rows"] == size * 5 and len(result["prediction_keys"]) == size and
                       sum(result["selection_counts"].values()) == size * 5 and
                       result["mature_rows"]["63"] == result["mature_rows"]["126"] == size * 4,
                       "all candidates and label statuses are preserved")
        _pre_fit_check(not result["source_admission_granted"] and not result["learning_eligible"],
                       "fixture metadata has no training authority")
        members = [r for group in result["price_partition_features"].values() for r in group]
        actual = {(r["session"], r["ticker"]): (r["selection_status"], r["action"]) for r in members}
        expected = {(r["feature_date"], r["ticker"]): (r["selection_status"], r["action"])
                    for r in values["decisions"]["rows"]}
        _pre_fit_check(len(members) == size * 5 and actual == expected,
                       "candidate-specific selection states survive the partition join")
        if size == 920:
            reordered = validate(list(reversed(requests)))
            for key in ("training_input_sha256", "price_partitions_sha256", "label_replay_rows_sha256"):
                _pre_fit_check(reordered[key] == result[key], "order-independent " + key)
            _pre_fit_check(reordered["binding_sha256"] != result["binding_sha256"], "exact reference bytes")
            validate(requests[:3] + requests[4:], "price_partition_full_denominator")
            for replacements, reason in (
                (dict(instrument_ids=prices[-1]["instrument_ids"] + ["EXTRA"]), "price_partition_full_denominator"),
                (dict(instrument_ids=prices[-1]["instrument_ids"] + [ids[0]]), "price_partition_identity_conflict"),
                (dict(data_generation_id=requests[-1]["data_generation_id"]), "financial_price_generation_alias"),
                (dict(required_sessions=price["required_sessions"][1:]), "price_partition_feature_session"),
                (dict(expected_row_set_sha256="0" * 64), "feature_source_join"),
            ):
                validate(prices[:-1] + [dict(prices[-1], **replacements)] + requests[4:], reason)
            label = values["labels"]["rows"][0]
            original = label["price_generation_id"]
            label["price_generation_id"] = prices[-1]["data_generation_id"]
            validate(requests, "label_provider_or_source_join")
            label.update(price_generation_id=original, available_at="2027-01-04T22:00:00Z")
            late = validate(requests)
            _pre_fit_check(late["labels"][0]["status"] == "IMMATURE" and
                           not late["labels"][0]["training_eligible"] and
                           late["label_replay_rows_sha256"] != result["label_replay_rows_sha256"],
                           "immature label cannot enter protected replay")


def test_pre_fit_separate_issuer_generations():
    frame, values, cfg, decision = _pre_fit_fixture()
    members = values["universe"]["rows"]
    # Multiple share classes can point at the same issuer's financial statements.
    issuers = [f"CIK:{i}" for i in range(1, 11)]
    for member in members:
        issuer = issuers[int(member["ticker"][1:]) % len(issuers)]
        member["issuer_id"] = member["reader_instrument_ids"]["financial"] = issuer
    price, template = values["reader_requests"]["requests"]
    financial = [dict(template, issuer_id=issuer, instrument_ids=[issuer],
                      data_generation_id=MOD.canonical_sha256(issuer))
                 for issuer in issuers]
    requests = [*reversed(financial), price]
    values["reader_requests"]["requests"] = requests
    # Both requests deliberately advertise the SAME row hash. Generation and
    # issuer must still be bound for every feature row and horizon, even UNKNOWNs.
    by_key = {MOD._binding_key(m): m["issuer_id"] for m in members}
    for role in ("features", "labels"):
        for row in values[role]["rows"]:
            row["financial_generation_id"] = MOD.canonical_sha256(by_key[MOD._binding_key(row)])

    def validate(code_sha=None):
        binding, resolver, _ = _pre_fit_binding(values, decision)
        binding["schema"] = MOD.PRE_FIT_ISSUER_BINDING_SCHEMA
        if code_sha is not None:
            binding["code_sha"] = code_sha
        return MOD.validate_pre_fit_binding(frame, binding, cfg,
            feature_store_sha256=binding["feature_store_sha256"], artifact_resolver=resolver)

    result = validate()
    _pre_fit_check(result["schema"] == MOD.PRE_FIT_ISSUER_BINDING_SCHEMA and
                   result["denominator_rows"] == 250 and len(result["reader_requests"]) == 11 and
                   result["mature_rows"]["63"] == 200 and not result["learning_eligible"],
                   "issuer-specific metadata binding beyond eight descriptors")
    for role, reason in (("features", "feature_source_join"), ("labels", "label_provider_or_source_join")):
        row = values[role]["rows"][-1]
        original = row["financial_generation_id"]
        row["financial_generation_id"] = next(r["data_generation_id"] for r in financial
                                              if r["data_generation_id"] != original)
        try:
            validate()
        except ValueError as exc:
            _pre_fit_check(reason in str(exc), str(exc))
        else:
            raise AssertionError("cross-issuer generation used by " + role)
        row["financial_generation_id"] = original

    keyed = {MOD._binding_key(m): m for m in members}
    def sources(reqs, universe=keyed):
        return MOD._pre_fit_source_bindings(reqs, universe, MOD.PRE_FIT_ISSUER_BINDING_SCHEMA)
    _pre_fit_check(sources(requests) == sources(list(reversed(requests))), "request order must not select the issuer")
    tail = financial[2:]
    for bad, reason in (
        ([price, *financial[:-1]], "financial_and_price_origins_required"),
        ([price, financial[0], financial[0], *tail], "financial_issuer_request"),
        ([price, dict(financial[0], issuer_id="OTHER"), *financial[1:]], "financial_issuer_request"),
        ([price, financial[0], dict(financial[1], instrument_ids=["CIK:1"]), *tail], "reader_denominator_identity"),
        ([price, financial[0], dict(financial[1], data_generation_id=financial[0]["data_generation_id"]), *tail],
         "duplicate_financial_generation"),
        ([dict(price, data_generation_id=financial[0]["data_generation_id"]), *financial],
         "financial_price_generation_alias"),
        ([*financial, dict(price, data_generation_id=financial[0]["data_generation_id"])],
         "financial_price_generation_alias"),
        ([price, price, *financial[1:]], "reader_component_roles"),
        (requests + [financial[0]], "reader_requests"),
    ):
        try:
            sources(bad)
        except ValueError as exc:
            _pre_fit_check(reason in str(exc), str(exc))
        else:
            raise AssertionError("bad financial request passed: " + reason)
    conflict = copy.deepcopy(keyed)
    conflict[next(iter(conflict))]["issuer_id"] = "CIK:2"
    try:
        sources(requests, conflict)
    except ValueError as exc:
        _pre_fit_check("financial_instrument_issuer_conflict" in str(exc), str(exc))
    else:
        raise AssertionError("cross-issuer financial instrument accepted")
    shared_price = copy.deepcopy(keyed)
    first, second = list(shared_price)[:2]
    shared_price[second]["reader_instrument_ids"]["prices"] = shared_price[first]["reader_instrument_ids"]["prices"]
    try:
        sources(requests, shared_price)
    except ValueError as exc:
        _pre_fit_check("price_instrument_issuer_conflict" in str(exc), str(exc))
    else:
        raise AssertionError("one price instrument used for two issuers on the same date")
    registry_only_commit = validate("a" * 40)
    _pre_fit_check(registry_only_commit["training_input_sha256"] == result["training_input_sha256"] and
                   registry_only_commit["binding_sha256"] != result["binding_sha256"], "approval has no Git commit cycle")
    try:
        MOD.replay_pre_fit_training_sources(result, ".")
    except ValueError as exc:
        _pre_fit_check("HISTORICAL_FINANCIAL_TRAINING_RELEASE_MISSING" in str(exc), str(exc))
    else:
        raise AssertionError("metadata binding authorized a fit")


def test_pre_fit_mature_history_cannot_substitute_for_recent_cohort():
    # All labels mature and all dates pass embargo. Only three dates are inside
    # the fixed 36-month window, so the fit's recent sample still falls short.
    frame, values, cfg, decision = _pre_fit_fixture(
        ("2023-10-31", "2023-11-30", "2024-02-29", "2024-03-28"))
    result = _pre_fit_validate(frame, values, cfg, decision)
    recent = result["recent_mature_cohort"]
    _pre_fit_check(recent["start_inclusive"] == "2023-11-10", "same inclusive V1 cutoff")
    for horizon in ("63", "126"):
        _pre_fit_check(result["mature_rows"][horizon] == 200 and
                       recent["by_horizon"][horizon] == {"rows": 150, "decision_dates": 3},
                       "separate full and recent mature cohorts")
    _pre_fit_check(recent["horizons_below_minimum"] == ["63", "126"] and
                   not result["learning_eligible"], "metadata surfaces both recent shortfalls")


def test_pre_fit_full_denominator_and_unlabelled_latest_prefix() -> None:
    frame,values,cfg,decision = _pre_fit_fixture()
    result = _pre_fit_validate(frame,values,cfg,decision)
    _pre_fit_check(result["denominator_rows"]==250 and len(result["prediction_keys"])==50,"latest rows retained")
    _pre_fit_check(result["mature_rows"]["63"]==result["mature_rows"]["126"]==200,"nonempty mature cohort")
    _pre_fit_check(all(result["selection_counts"][s]>0 for s in ("SELECTED","UNSELECTED","BLOCKED","UNKNOWN")),"whole denominator")
    _pre_fit_check(sum(r["status"]=="UNKNOWN" for r in result["labels"])==150,"latest labels remain unknown")
    _pre_fit_check(not result["learning_eligible"] and result["source_authentication"]=="NOT_REPLAYED","metadata is not authority")
    future = frame.iloc[-1:].copy();future["feature_date"]=future["rebalance_date"]=pd.Timestamp("2026-11-12")
    future["mom_3m"] = 1e50
    extended = _pre_fit_validate(pd.concat([frame,future],ignore_index=True),values,cfg,decision)
    _pre_fit_check(extended["outside_decision_prefix_rows"]==1 and
        extended["training_cohort_sha256"]==result["training_cohort_sha256"] and
        extended["prediction_keys"]==result["prediction_keys"],"future-tail invariance")
    late = copy.deepcopy(values);late["labels"]["rows"][0]["available_at"]="2026-11-11T09:00:00Z"
    delayed = _pre_fit_validate(frame,late,cfg,decision)
    _pre_fit_check(delayed["labels"][0]["status"]=="IMMATURE" and not delayed["labels"][0]["training_eligible"],"late label not training")


def test_pre_fit_clock_denominator_provider_and_role_refusals() -> None:
    frame,values,cfg,decision = _pre_fit_fixture()
    def refuse(data,reason,other_frame=frame):
        try:_pre_fit_validate(other_frame,data,cfg,decision)
        except ValueError as exc:_pre_fit_check(reason in str(exc),str(exc))
        else:raise AssertionError("invalid input accepted: "+reason)
    for mutation,reason in (
        (lambda v:v["universe"]["rows"].pop(),"full_denominator:universe"),
        (lambda v:v["features"]["rows"][0].update(decision_at="2024-01-31T20:59:00Z",available_at="2024-01-31T20:58:00Z"),"feature_availability"),
        (lambda v:v["features"]["rows"][0].update(available_at="2024-02-01T22:00:00Z"),"feature_availability"),
        (lambda v:v["features"]["rows"][0].update(decision_at="2024-01-31T22:00:00"),"aware_clock_required"),
        (lambda v:v["reader_requests"]["requests"][1].update(dataset_id=MOD.PRE_FIT_DATASETS["prices"]),"reader_role_dataset_identity"),
        (lambda v:v["labels"]["rows"][0].update(benchmark_source="ALPACA:SPY"),"label_provider_or_source_join"),
        (lambda v:v["features"]["rows"][0].update(feature_sha256="0"*64),"feature_row_hash")):
        altered=copy.deepcopy(values);mutation(altered);refuse(altered,reason)
    old = {role:copy.deepcopy(value) for role,value in values.items()}
    for role in ("universe","decisions","features","labels"):
        old[role]["rows"]=[r for r in old[role]["rows"] if r["feature_date"]!="2026-11-10"]
    refuse(old,"latest_prediction_rows_missing",frame.loc[frame["feature_date"]!=pd.Timestamp("2026-11-10")])
    for stamp,expected in (("2026-03-09T19:59:00Z","2026-03-06"),("2026-03-09T20:01:00Z","2026-03-09"),
                           ("2025-07-03T16:59:00Z","2025-07-02"),("2025-07-03T17:01:00Z","2025-07-03")):
        _pre_fit_check(str(MOD._v2_h1_last_completed_nyse_session(pd.Timestamp(stamp)).date())==expected,"actual close/DST/halfday")


def _pre_fit_local(root):
    frame,values,cfg,decision = _pre_fit_fixture();feature=root/"features.parquet";frame.to_parquet(feature,index=False)
    binding,_,blobs = _pre_fit_binding(values,decision,MOD.sha256_file(feature))
    for role,raw in blobs.items():(root/(role+".json")).write_bytes(raw)
    path=root/"binding.json";path.write_text(json.dumps(binding),encoding="utf-8")
    args=Namespace(feature_store=str(feature),input_binding=str(path),expected_input_binding_sha256=MOD.sha256_file(path),
        input_binding_root=str(root),reader_root=str(root),stock_leader_family=True,pre_fit_only=True,
        output_dir=str(root/"out"),contract=str(CONTRACT_PATH),u0_census=None)
    return args,frame,cfg


def test_pre_fit_cli_without_u0_and_financial_training_fail_closed() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        args,frame,cfg = _pre_fit_local(Path(tmp))
        actual_blob=MOD.git_blob_bytes
        def current_code(sha,path):
            return Path(MOD.__file__).read_bytes() if path=="tools/run_run287_expected_return_challenger.py" else actual_blob(sha,path)
        with patch.object(MOD,"git_blob_bytes",side_effect=current_code), \
             patch.object(MOD,"load_canonical_u0_artifact",side_effect=AssertionError("GH called")), \
             patch.object(MOD,"replay_pre_fit_training_sources",side_effect=AssertionError("Reader called")), \
             patch.object(MOD,"walk_forward_predictions",side_effect=AssertionError("fit called")):
            argv=["runner","--feature-store",args.feature_store,"--output-dir",args.output_dir,"--pre-fit-only",
                "--input-binding",args.input_binding,"--expected-input-binding-sha256",args.expected_input_binding_sha256]
            with patch.object(sys,"argv",argv),patch("sys.stdout",new_callable=io.StringIO) as output:
                MOD.main()
            result=json.loads(output.getvalue())
            _pre_fit_check(result["denominator_rows"]==250 and len(result["prediction_keys"])==50,"real offline CLI with no U0")
            _pre_fit_check(not result["model_fit"] and not result["source_admission_granted"],"offline limits")
        args.pre_fit_only=False
        with patch.object(MOD,"git_blob_bytes",side_effect=current_code), \
             patch.object(MOD,"load_canonical_u0_artifact",side_effect=AssertionError("GH before Source admission")), \
             patch.object(MOD,"walk_forward_predictions",side_effect=AssertionError("fit before Source admission")):
            result=MOD.run(args)
        _pre_fit_check(result["status"]==MOD.BLOCKED_STATUS and
            "FINANCIAL_TRAINING_ADMISSION_UNSUPPORTED" in str(result["blockers"]),"normal route typed financial refusal")


def test_pre_fit_hash_path_code_and_parquet_budgets_precede_decode() -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq
    with tempfile.TemporaryDirectory() as tmp:
        args,frame,cfg = _pre_fit_local(Path(tmp))
        with patch.object(MOD,"git_blob_bytes",return_value=b"SYNTHETIC:OTHER_CONSUMER_CODE"):
            try:MOD.load_pre_fit_binding(args,cfg)
            except ValueError as exc:_pre_fit_check("consumer_code_identity" in str(exc),"changed code rejected")
            else:raise AssertionError("changed code self-authenticated")
        args.expected_input_binding_sha256="0"*64
        with patch.object(pq,"ParquetFile",side_effect=AssertionError("decode before binding hash")):
            try:MOD.load_pre_fit_binding(args,cfg)
            except ValueError as exc:_pre_fit_check("binding_hash" in str(exc),str(exc))
            else:raise AssertionError("wrong binding hash accepted")
        args.expected_input_binding_sha256=MOD.sha256_file(Path(args.input_binding))
        original=pq.ParquetFile;reads=[]
        class Bounded:
            def __init__(self,*a,**kw):
                self.original=original(*a,**kw);self.metadata=self.original.metadata;self.schema_arrow=self.original.schema_arrow
            def read(self,*a,**kw):reads.append(True);raise AssertionError("decoded despite footer budget")
            def close(self):self.original.close()
        with patch.object(pq,"ParquetFile",Bounded),patch.object(MOD,"PRE_FIT_MAX_ROWS",249):
            try:MOD.load_pre_fit_binding(args,cfg)
            except ValueError as exc:_pre_fit_check("decoded_feature_store_budget" in str(exc),str(exc))
            else:raise AssertionError("oversized projected rows accepted")
        _pre_fit_check(not reads,"allocation refused before table read")
        # Genuine dictionary compression: one 600k-byte sector repeated 250
        # times would expand past128MiB. Build it dictionary-encoded too, so the
        # negative fixture never allocates that expanded table itself.
        table=pa.Table.from_pandas(frame,preserve_index=False)
        repeated=pa.DictionaryArray.from_arrays(pa.array(np.zeros(250,dtype=np.int32)),pa.array(["X"*600000]))
        table=table.set_column(table.schema.get_field_index('sector'),'sector',repeated)
        pq.write_table(table,args.feature_store)
        path=Path(args.input_binding);binding=json.loads(path.read_bytes())
        binding['feature_store_sha256']=MOD.sha256_file(Path(args.feature_store))
        path.write_text(json.dumps(binding),encoding='utf-8');args.expected_input_binding_sha256=MOD.sha256_file(path)
        class EncodedTable:
            def __init__(self,value):self.value=value;self.nbytes=value.nbytes
            def column(self,name):return self.value.column(name)
            def to_pandas(self):raise AssertionError('dictionary expansion reached pandas')
        class DictionaryBounded(Bounded):
            def read(self,*a,**kw):return EncodedTable(self.original.read(*a,**kw))
        with patch.object(pq,'ParquetFile',DictionaryBounded):
            try:MOD.load_pre_fit_binding(args,cfg)
            except ValueError as exc:_pre_fit_check('feature_store_text_value_budget' in str(exc),str(exc))
            else:raise AssertionError('unbounded dictionary expansion accepted')
        nested=pa.StructArray.from_arrays([pa.array(np.arange(250))]*3,names=['a','b','c'])
        table=table.add_column(0,'unused_struct',nested)
        pq.write_table(table,args.feature_store)
        binding['feature_store_sha256']=MOD.sha256_file(Path(args.feature_store))
        path.write_text(json.dumps(binding),encoding='utf-8');args.expected_input_binding_sha256=MOD.sha256_file(path)
        inspected=original(args.feature_store)
        try:
            top=inspected.schema_arrow.names.index('sector');meta=inspected.metadata
            physical=next(i for i in range(meta.num_columns) if meta.row_group(0).column(i).path_in_schema=='sector')
            _pre_fit_check(top!=physical and meta.row_group(0).column(physical).total_uncompressed_size>
                100*meta.row_group(0).column(top).total_uncompressed_size,'nonvacuous physical-footer index mismatch')
        finally:inspected.close()
        class FlatBeforeBudget(Bounded):
            def __init__(self,*a,**kw):
                super().__init__(*a,**kw)
                class NeverCharge:
                    def row_group(self,*unused):raise AssertionError('nested schema reached physical-column budget')
                self.metadata=NeverCharge()
        with patch.object(pq,'ParquetFile',FlatBeforeBudget):
            try:MOD.load_pre_fit_binding(args,cfg)
            except ValueError as exc:_pre_fit_check('nested_feature_store_schema' in str(exc),str(exc))
            else:raise AssertionError('unused nested column bypassed flat-schema preflight')
        for relative in ("../outside.json","https://invalid/x","nested/../../outside"):
            try:MOD._binding_local_file(Path(tmp),relative,1024)
            except ValueError as exc:_pre_fit_check("local_reference_path" in str(exc),str(exc))
            else:raise AssertionError("unsafe relative ref accepted")


def test_pre_fit_optional_timing_and_peer_actual_maturity() -> None:
    frame,values,cfg,decision=_pre_fit_fixture()
    names=sorted({n for columns in cfg['features'].values() for n in columns})
    row=frame.iloc[0].to_dict()
    _pre_fit_check(MOD._binding_features(row,names)==MOD.canonical_sha256({n:MOD.json_clean(row[n]) for n in names}),
        'present timing fields preserve original hash')
    optional=set(cfg['features']['21'])-(set(cfg['features']['63'])|set(cfg['features']['126']))
    partial=frame.drop(columns=sorted(optional));modified=copy.deepcopy(values)
    by_key={MOD._binding_key(r):r for r in partial.to_dict('records')}
    for clock in modified['features']['rows']:
        clock['feature_sha256']=MOD._binding_features(by_key[MOD._binding_key(clock)],names)
    result=_pre_fit_validate(partial,modified,cfg,decision)
    _pre_fit_check(result['mature_rows']['63']==result['mature_rows']['126']==200,'21 warning absence preserves selection')
    try:_pre_fit_validate(partial.drop(columns=['mom_6m']),modified,cfg,decision)
    except ValueError as exc:_pre_fit_check('missing_required_columns' in str(exc),str(exc))
    else:raise AssertionError('mandatory63/126 feature became optional')
    # One peer's outcome exists by May but was actually available in September.
    # Its early peer's sector-neutral target also consumes that return. The
    # final November supplied frame must not let a January replay train on it.
    late=copy.deepcopy(values)
    peer=next(r for r in late['labels']['rows'] if r['feature_date']=='2024-01-31' and r['ticker']=='T0' and r['horizon']==63)
    peer['available_at']='2025-09-02T21:01:00Z'
    readiness=_pre_fit_validate(frame,late,cfg,decision)
    prepared=MOD.prepare_frame(frame,cfg)
    peer_mask=prepared['feature_date'].eq(pd.Timestamp('2024-01-31'))
    historical=pd.Timestamp('2025-01-31')
    _pre_fit_check(prepared.loc[peer_mask,'label_available_at_63d'].lt(historical).all(),'nonvacuous old end-date counterexample')
    MOD.apply_pre_fit_label_clocks(prepared,readiness)
    _pre_fit_check(prepared.loc[peer_mask,'label_available_at_63d'].eq(pd.Timestamp('2025-09-02T21:01:00')).all(),
        'complete peers share derived latest actual availability')
    _pre_fit_check(not prepared.loc[peer_mask,'label_available_at_63d'].lt(historical).any(),'historical replay excludes every affected peer')
    original=next(r for r in readiness['labels'] if r['ticker']=='T1' and r['feature_date']=='2024-01-31' and r['horizon']==63)
    _pre_fit_check(original['available_at']!='2025-09-02T21:01:00Z' and
        pd.Timestamp(original['training_available_at'])==pd.Timestamp('2025-09-02T21:01:00Z'),'original clock preserved separately')


def test_pre_fit_optional_21_labels_absent_remain_unknown() -> None:
    frame,values,cfg,decision=_pre_fit_fixture()
    optional=[cfg['horizons']['21'][name] for name in
        ('stock_return','benchmark_return','stock_label_end','benchmark_label_end')]
    frame=frame.drop(columns=optional)
    for label in values['labels']['rows']:
        if label['horizon']==21:
            label.update(stock_return=None,benchmark_return=None,stock_label_end=None,benchmark_label_end=None,available_at=None)
    checked=_pre_fit_validate(frame,values,cfg,decision)
    _pre_fit_check(checked['mature_rows']['63']==checked['mature_rows']['126']==200 and
        len(checked['prediction_keys'])==50,'selection and unlabelled latest remain present')
    _pre_fit_check(all(r['status']=='UNKNOWN' and not r['training_eligible']
        for r in checked['labels'] if r['horizon']==21),'absent optional timing outcomes are unknown')
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);feature=root/'optional.parquet';frame.to_parquet(feature,index=False)
        binding,_,blobs=_pre_fit_binding(values,decision,MOD.sha256_file(feature))
        for role,raw in blobs.items():(root/(role+'.json')).write_bytes(raw)
        path=root/'binding.json';path.write_text(json.dumps(binding),encoding='utf-8')
        args=Namespace(feature_store=str(feature),input_binding=str(path),input_binding_root=str(root),
            expected_input_binding_sha256=MOD.sha256_file(path))
        actual=MOD.git_blob_bytes
        def current(sha,name):return Path(MOD.__file__).read_bytes() if name=='tools/run_run287_expected_return_challenger.py' else actual(sha,name)
        with patch.object(MOD,'git_blob_bytes',side_effect=current):loaded,result=MOD.load_pre_fit_binding(args,cfg)
        _pre_fit_check(len(loaded)==250 and result['mature_rows']['126']==200,'actual bounded Parquet loader preserves optional labels')
    try:_pre_fit_validate(frame.drop(columns=[cfg['horizons']['63']['stock_return']]),values,cfg,decision)
    except ValueError as exc:_pre_fit_check('missing_required_columns' in str(exc),str(exc))
    else:raise AssertionError('required63-session labels became optional')


def test_pre_fit_batch_masks_and_clocks_preserve_rows_with_linear_key_work() -> None:
    frame,values,cfg,decision=_pre_fit_fixture()
    late='2026-11-11T09:00:00Z'
    for label in values['labels']['rows']:
        if label['horizon']==21 and label['available_at'] is not None:
            label['available_at']=late
    counter=dict(active=False, comparisons=0)
    class CountedKey(tuple):
        __hash__=tuple.__hash__
        def __eq__(self, other):
            counter['comparisons']+=1
            return tuple.__eq__(self,other)
    original_key,original_validate=MOD._binding_key,MOD.validate_pre_fit_binding
    def key(row):
        value=original_key(row)
        return CountedKey(value) if counter['active'] else value
    def validated(*args,**kwargs):
        result=original_validate(*args,**kwargs)
        counter.update(active=True,comparisons=0)
        return result
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);feature=root/'features.parquet';frame.to_parquet(feature,index=False)
        binding,_,blobs=_pre_fit_binding(values,decision,MOD.sha256_file(feature))
        for role,raw in blobs.items():(root/(role+'.json')).write_bytes(raw)
        path=root/'binding.json';path.write_text(json.dumps(binding),encoding='utf-8')
        args=Namespace(feature_store=str(feature),input_binding=str(path),input_binding_root=str(root),
            expected_input_binding_sha256=MOD.sha256_file(path))
        actual=MOD.git_blob_bytes
        def current(sha,name):return Path(MOD.__file__).read_bytes() if name=='tools/run_run287_expected_return_challenger.py' else actual(sha,name)
        with patch.object(MOD,'git_blob_bytes',side_effect=current), \
                patch.object(MOD,'validate_pre_fit_binding',side_effect=validated), \
                patch.object(MOD,'_binding_key',side_effect=key):
            loaded,readiness=MOD.load_pre_fit_binding(args,cfg)
        _pre_fit_check(counter['comparisons']<20*len(frame),'immature mask does not rescan every row for each label')
    spec=cfg['horizons']['21']
    _pre_fit_check(len(loaded)==250 and readiness['mature_rows']['63']==readiness['mature_rows']['126']==200,
        'whole denominator and mandatory mature horizons preserved')
    _pre_fit_check(all(loaded[spec[name]].isna().all() for name in
        ('stock_return','benchmark_return','stock_label_end','benchmark_label_end')),'all200 immature21 outcomes cleared')
    _pre_fit_check(loaded[cfg['horizons']['63']['stock_return']].notna().sum()==200,'mature63 outcomes preserved')
    prepared=MOD.prepare_frame(loaded,cfg)
    extra=prepared.iloc[[0]].copy();extra['ticker']='OUTSIDE'
    extra['label_available_at_21d']=pd.Timestamp('1999-01-01')
    prepared=pd.concat([prepared,extra]);prepared.index=[0]*len(prepared)
    counter['comparisons']=0
    with patch.object(MOD,'_binding_key',side_effect=key):MOD.apply_pre_fit_label_clocks(prepared,readiness)
    _pre_fit_check(counter['comparisons']<20*len(prepared),'clock injection does not scan the cohort per label')
    known=prepared['ticker'].ne('OUTSIDE') & prepared['feature_date'].lt(pd.Timestamp('2026-11-10'))
    _pre_fit_check(prepared.loc[known,'label_available_at_21d'].eq(pd.Timestamp(late).tz_localize(None)).all(),
        'late actual clocks preserved with duplicate frame indices')
    _pre_fit_check(prepared.loc[prepared['ticker'].eq('OUTSIDE'),'label_available_at_21d'].eq(pd.Timestamp('1999-01-01')).all(),
        'unmatched row clocks remain unchanged')


def test_pre_fit_public_price_reader_replay_is_not_financial_authority() -> None:
    from tests.research_data_access_smoke import ReaderTest,DECISION
    holder=ReaderTest('runTest');holder.setUp()
    try:
        options=holder.real_session("2026-10-01","2026-10-01T20:00:00Z")
        generation=holder.generation();observed=holder.read(generation,purpose="training",**options)
        request=dict(role="prices",dataset_id=MOD.PRE_FIT_DATASETS["prices"],data_generation_id=generation,
            expected_row_set_sha256=observed.receipt["row_set_sha256"],consumer_id="SYNTHETIC:PREFIT",**options)
        result=MOD.replay_pre_fit_price_source(request,decision_time=DECISION,root=holder.root/"archive")
        _pre_fit_check(result["generation"]==generation and result["row_set_sha256"]==request["expected_row_set_sha256"],"actual public Reader join")
        forged=dict(request,role="financial")
        try:MOD.replay_pre_fit_price_source(forged,decision_time=DECISION,root=holder.root/"archive")
        except ValueError as exc:_pre_fit_check("reader_role_dataset_identity" in str(exc),str(exc))
        else:raise AssertionError("price generation used as financial evidence")
        try:MOD.replay_pre_fit_training_sources(dict(reader_requests=[dict(forged,dataset_id=MOD.PRE_FIT_DATASETS['financial'])]),holder.root)
        except ValueError as exc:_pre_fit_check("FINANCIAL_TRAINING_ADMISSION_UNSUPPORTED" in str(exc),str(exc))
        else:raise AssertionError("research-only financial route trained")
    finally:holder.doCleanups()


def test_pre_fit_partition_replay_real_reader_refuses_late_partition():
    from tests.research_data_access_smoke import ReaderTest, DECISION, instrument, prices as bars

    holder = ReaderTest("runTest")
    holder.setUp()
    try:
        root = holder.root / "archive"
        session = "2026-10-01"
        available = session + "T20:05:00Z"
        options = holder.real_session(session, available)
        holder.spec["files"] = []

        def add(ticker, *, source_ticker=None, bar_clock=available):
            identity = dict(instrument(ticker), calendar="NYSE", adjustment_basis="TOTAL_RETURN",
                            ticker=source_ticker or ticker)
            original = holder.add_file([dict(bars(ticker)[0], session_date=session,
                                             ticker=identity["ticker"], available_from=bar_clock)],
                                       identity=identity)
            generation = holder.generation()
            holder.spec["files"] = []
            request = dict(options, instrument_ids=[identity["instrument_id"]], consumer_id="SYNTHETIC")
            read = holder.read(generation, purpose="training", **request)
            return dict(request, role="prices", dataset_id=MOD.PRE_FIT_DATASETS["prices"],
                        data_generation_id=generation, expected_row_set_sha256=read.receipt["row_set_sha256"]), original

        left, _ = add("AAA")
        right, original = add("BBB")
        same_ticker, _ = add("DUAL", source_ticker="AAA")
        future = "2026-10-01T20:30:00Z"
        holder.spec["source"].update(available_from=future, collected_at=future)
        holder.manifest["created_at"] = future
        delayed, _ = add("DDD", bar_clock=future)

        def replay(selected, error=None, observed=DECISION, *, labels=()):
            readiness = {
                "schema": MOD.PRE_FIT_PARTITION_BINDING_SCHEMA, "decision_time": DECISION,
                "price_partition_features": {r["data_generation_id"]: [
                    dict(security_id=r["instrument_ids"][0], session=session,
                         ticker="AAA" if r is same_ticker else r["instrument_ids"][0].split(":")[-1],
                         available_at=available, decision_at=future)] for r in selected},
            }
            with patch.object(MOD, "_v2_h1_observed_at", return_value=pd.Timestamp(observed)), \
                    patch.object(MOD, "_prepare_pre_fit_label_replay", return_value=(labels, {}, {})):
                try:
                    result = MOD._replay_pre_fit_price_partitions(selected, readiness, None, root, None)
                except (OSError, ValueError) as exc:
                    _pre_fit_check(error is not None and error in str(exc), str(exc))
                    return
                _pre_fit_check(error is None and len(result) == len(selected), "all Reader partitions returned")
                _pre_fit_check(all(item["rows"] == 1 and item["raw_source_sha256"] for item in result),
                               "verified partition source pins")

        replay([left, right])
        replay([left, same_ticker], "price_partition_ticker_overlap")
        replay([left, delayed], "price_partition_feature_source_clock_or_identity")
        replay([left, right], "price_partition_source_expired", observed="2026-10-10T00:00:00Z")
        replay([left, right], "price_partition_replay_identity",
               labels=[dict(security_id=left["instrument_ids"][0], price_generation_id=right["data_generation_id"])])
        with patch.object(MOD, "PRE_FIT_PRICE_READ_LIMIT", 3):
            replay([left, right], "price_cohort_read_budget")
        with patch.object(MOD, "PRE_FIT_PRICE_ENCODED_BUDGET", 1):
            replay([left, right], "price_cohort_encoded_budget")
        path = root / "shared-research-v1" / "objects" / original["sha256"]
        path.write_bytes(path.read_bytes() + b"X")
        replay([left, right], "HASH_MISMATCH")
        path.unlink()
        replay([left, right], "price_partition_archive_object_missing")
    finally:
        holder.doCleanups()


def test_pre_fit_historical_financial_release_is_bound_and_fail_closed():
    """Synthetic proofs exercise the reviewed route without issuing an approval."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        issuer = "CIK:0000001234"
        accession = "0000001234-24-000020"
        decision = "2025-08-29T20:10:00Z"
        binding = "b" * 64
        price = dict(role="prices", dataset_id=MOD.PRE_FIT_DATASETS["prices"],
                     data_generation_id="c" * 64)
        registry = {
            "schema": "research-dataset-registry-v1", "mode": "RESEARCH_ONLY",
            "eligible_for_selector": False, "admitted_frozen_generations": [],
            "reviewed_run287_training_releases": [],
        }
        row = dict(feature_date="2024-11-29", ticker="AAA", security_id="AAA-SHARES",
                   financial_instrument_id=issuer, decision_at="2024-11-29T18:05:00Z",
                   feature_available_at="2024-11-29T18:00:00Z", feature_sha256="e" * 64)
        original = (
            b"<SEC-HEADER>\n<ACCEPTANCE-DATETIME>20241112100500\n"
            b"ACCESSION NUMBER: 0000001234-24-000020\nCENTRAL INDEX KEY: 0000001234\n"
            b"CONFORMED SUBMISSION TYPE: 10-Q\nCONFORMED PERIOD OF REPORT: 20240930\n"
            b"FILED AS OF DATE: 20241112\nDATE AS OF CHANGE: 20241112\n"
            b"</SEC-HEADER>\n<DOCUMENT>\nfixture only\n</DOCUMENT>\n"
        )

        def store(directory, value):
            raw = value if type(value) is bytes else MOD.canonical_bytes(value)
            pin = MOD.hashlib.sha256(raw).hexdigest()
            path = root / "shared-research-v1" / directory / pin
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
            return pin

        original_pin = store("objects", original)
        rights_pin = store("objects", b"synthetic rights source")
        features_pin = store("objects", b"synthetic feature replay evidence")
        identity_pin = store("objects", b"synthetic identity replay evidence")
        entry = "2024-12-02"
        end = MOD.expected_nyse_label_ends(pd.Series([row["feature_date"]]), 63).iloc[0].date().isoformat()
        long_end = MOD.expected_nyse_label_ends(pd.Series([row["feature_date"]]), 126).iloc[0].date().isoformat()
        stock_rows = [dict(instrument_id=row["security_id"], ticker=row["ticker"], session_date=day,
                           available_from=day + "T22:00:00Z", open=value)
                      for day, value in ((entry, 100.0), (end, 110.0))]
        long_stock = dict(stock_rows[-1], session_date=long_end, open=120.0,
                          available_from=long_end + "T22:00:00Z")
        label = dict(feature_date=row["feature_date"], ticker=row["ticker"], security_id=row["security_id"],
                     horizon=63, stock_return=110.0 / 100.0 - 1, benchmark_return=105.0 / 100.0 - 1,
                     stock_label_end=end, benchmark_label_end=end, available_at=end + "T23:00:00+00:00")
        def chart(rows):
            return store("objects", {"chart": {"result": [{
                "meta": {"symbol": "SPY", "currency": "USD", "instrumentType": "ETF",
                         "exchangeTimezoneName": "America/New_York"},
                "timestamp": [int(pd.Timestamp(day + "T15:00:00Z").timestamp()) for day, _ in rows],
                "indicators": {"quote": [{"close": [value for _, value in rows], "volume": [100] * len(rows)}],
                               "adjclose": [{"adjclose": [value for _, value in rows]}]},
            }]}})

        def observation(source, raw, observed, basis):
            return store("objects", {"schema": "run287-historical-original-observation-v1",
                                     "source": source, "raw_source_sha256": raw,
                                     "observed_at": observed, "basis": basis})

        def benchmark_pair(vintage, *, future_chart=False, late_capture=False, split_vintages=False):
            result = []
            capture_basis = "CONTEMPORANEOUS_VERIFIED_CAPTURE"
            chart_vintage = [*vintage, ("2025-09-02", 130.0)] if future_chart else vintage
            for day, value in vintage:
                raw_pin = chart([(day, value)] if split_vintages else chart_vintage)
                observed_day = day if split_vintages else vintage[-1][0]
                observed = observed_day + ("T23:00:01Z" if late_capture else "T23:00:00Z")
                clock = dict(session_date=day, available_from=observed_day + "T23:00:00Z", raw_source_sha256=raw_pin)
                clock_pin = store("objects", {
                    "schema": "run287-benchmark-original-availability-v1", "source": "YF:SPY",
                    "security_id": "CUSIP:78462F103", "rows": [clock], "raw_source_sha256": raw_pin,
                    "availability_basis": capture_basis,
                    "original_observation_sha256": observation("YF:SPY", raw_pin, observed, capture_basis),
                })
                result.append(dict(clock, ticker="SPY", source="YF:SPY", security_id="CUSIP:78462F103",
                                   availability_proof_sha256=clock_pin, close=value))
            return result

        def prepare(*, available="2024-11-12T15:06:00Z", purpose="training",
                    primary_pin=original_pin, row_overrides=None, bad_benchmark=None,
                    future_chart=False, late_capture=False, split_vintages=False, both_horizons=False,
                    partitioned=False, omit_partition_rights=False, wrong_a6_binding=False,
                    expires_at="2025-09-01T00:00:00Z"):
            proof = dict(schema="sec-as-filed-availability-proof-v1", accession=accession,
                         original_sha256=primary_pin, available_at=available,
                         basis="ORIGINAL_DISSEMINATION", original_observation_sha256=observation(
                             "SEC_EDGAR_AS_FILED", primary_pin, "2024-11-12T15:06:00Z", "ORIGINAL_DISSEMINATION"))
            filing = dict(accession=accession, cik="0000001234", form="10-Q",
                          accepted_at="2024-11-12T15:05:00Z", available_at=available,
                          availability_basis="ORIGINAL_DISSEMINATION", original_sha256=primary_pin,
                          availability_proof_sha256=store("objects", proof))
            rows = [dict(row, **(row_overrides or {}), source_accessions=[accession])]
            generation = store("generations", {
                "schema": MOD.PRE_FIT_FINANCIAL_GENERATION_SCHEMA,
                "dataset_id": MOD.PRE_FIT_DATASETS["financial"], "provider": "SEC_EDGAR_AS_FILED",
                "issuer_id": issuer, "consumer_id": "SYNTHETIC", "eligible_for_selector": False,
                "filings": [filing], "rows": rows,
            })
            financial = dict(role="financial", dataset_id=MOD.PRE_FIT_DATASETS["financial"],
                             issuer_id=issuer, data_generation_id=generation, consumer_id="SYNTHETIC",
                             instrument_ids=[issuer], required_sessions=["2024-11-29"],
                             required_start="2024-11-29", required_end="2024-11-29", minimum_rows=1,
                             expected_row_set_sha256=MOD.canonical_sha256(rows))
            schema = MOD.PRE_FIT_ISSUER_BINDING_SCHEMA
            price_scope = dict(price_generation_id=price["data_generation_id"])
            price_rights = rights_pin
            requested_prices = [price]
            labels_price = {}
            if partitioned:
                first = dict(price, instrument_ids=[row["security_id"]], required_sessions=["2024-11-29"],
                             required_start="2024-11-29", required_end="2024-11-29", minimum_rows=1,
                             consumer_id="SYNTHETIC", expected_row_set_sha256="3" * 64)
                second = dict(first, instrument_ids=["SYNTHETIC:SECOND"],
                              data_generation_id="d" * 64, expected_row_set_sha256="4" * 64)
                requested_prices = [first, second]
                schema = MOD.PRE_FIT_PARTITION_BINDING_SCHEMA
                price_scope = dict(price_partitions_sha256=MOD.canonical_sha256(requested_prices))
                price_rights = {r["data_generation_id"]: rights_pin for r in requested_prices}
                labels_price = dict(price_generation_id=first["data_generation_id"])
                if omit_partition_rights:
                    price_rights.pop(second["data_generation_id"])
            scope = dict(training_input_sha256=binding, financial_generations={issuer: generation},
                         benchmark_source="YF:SPY", **price_scope)
            rights = store("objects", dict(scope, schema="run287-historical-training-rights-v1",
                purpose=purpose, valid_from="2025-08-01T00:00:00Z", expires_at=expires_at,
                original_rights_sha256=dict(prices=price_rights, benchmark=rights_pin, financial=rights_pin)))
            benchmark = benchmark_pair([(entry, 100.0), (end, 105.0)], future_chart=future_chart,
                                       late_capture=late_capture, split_vintages=split_vintages)
            if bad_benchmark:
                benchmark[-1].update(bad_benchmark)
            plain_labels = [dict(label, **labels_price)]
            labels = [dict(plain_labels[0], entry_session=entry, endpoint_row_sha256=[
                MOD.canonical_sha256(bar) for bar in [*stock_rows, *benchmark]])]
            if both_horizons:
                long_benchmark = benchmark_pair([(entry, 98.0), (long_end, 109.0)])
                long_label = dict(label, horizon=126, stock_return=120.0 / 100.0 - 1,
                                  benchmark_return=109.0 / 98.0 - 1, stock_label_end=long_end,
                                  benchmark_label_end=long_end, available_at=long_end + "T23:00:00+00:00")
                labels.append(dict(long_label, entry_session=entry, endpoint_row_sha256=[
                    MOD.canonical_sha256(bar) for bar in [stock_rows[0], long_stock, *long_benchmark]]))
                plain_labels.append(long_label)
                benchmark.extend(long_benchmark)
            replay = store("objects", {
                "schema": MOD.PRE_FIT_LABEL_REPLAY_SCHEMA, "training_input_sha256": binding,
                **price_scope, "benchmark_source": "YF:SPY",
                "benchmark_security_id": "CUSIP:78462F103", "benchmark_adjustment_basis": "TOTAL_RETURN",
                "labels": labels, "benchmark_rows": benchmark,
            })
            a6 = store("objects", {
                "schema": "run287-historical-training-a6-v1", "training_input_sha256": binding,
                "training_rights_sha256": rights, "status": "VERIFIED_ORIGINAL_FEATURE_LABEL_REPLAY",
                "reviewed_at": "2025-08-28T20:00:00Z",
                **(dict(price_partitions_sha256="0" * 64) if wrong_a6_binding else price_scope),
                "original_replay_sha256": dict(financial_features=features_pin, security_identity=identity_pin,
                                               label_availability=replay),
            })
            review = store("objects", dict(scope, schema=MOD.PRE_FIT_FINANCIAL_REVIEW_SCHEMA,
                purpose="training", classification="REAL_SOURCE", runner_sha256="d" * 64, training_rights_sha256=rights,
                independent_a6_sha256=a6, reviewed_at="2025-08-29T18:00:00Z", expires_at="2025-09-01T00:00:00Z"))
            accepted = {"schema": MOD.PRE_FIT_FINANCIAL_REVIEW_SCHEMA, "training_input_sha256": binding,
                        "review_sha256": review}
            readiness = {"schema": schema, "training_input_sha256": binding, **price_scope,
                         "decision_time": decision, "reader_requests": [*requested_prices, financial],
                         "recent_mature_cohort": {"horizons_below_minimum": []},
                         "label_replay_rows_sha256": MOD.canonical_sha256(plain_labels),
                         "financial_feature_rows_sha256": {issuer: MOD.canonical_sha256([row])}}
            return readiness, accepted

        def validate(readiness, accepted=(), expected_error=None, observed=decision, head="1" * 40,
                     replay_rows=stock_rows, expected_price_calls=0, replay_completed_at=None):
            partitioned = readiness["schema"] == MOD.PRE_FIT_PARTITION_BINDING_SCHEMA

            def price_reader(*args, verify_labels, **kwargs):
                if partitioned:
                    feature = dict(instrument_id=row["security_id"], ticker=row["ticker"],
                                   session_date=row["feature_date"], available_from=row["feature_available_at"])
                    if args[0]["data_generation_id"] == price["data_generation_id"]:
                        verify_labels([feature, *replay_rows])
                    else:
                        verify_labels([dict(feature, instrument_id="SYNTHETIC:SECOND", ticker="BBB")])
                else:
                    verify_labels(replay_rows)
                return {"role": "prices", "source_expires_at": "2025-09-03T00:00:00Z"}

            with patch.object(MOD, "git_blob_bytes", return_value=MOD.canonical_bytes(
                    dict(registry, reviewed_run287_training_releases=list(accepted)))), \
                    patch.object(MOD, "git_default_branch_sha", return_value="1" * 40), \
                    patch.object(MOD, "git_head", return_value=head), \
                    patch.object(MOD, "git_blob_sha256", return_value="d" * 64), \
                    patch.object(MOD, "_v2_h1_observed_at",
                                 side_effect=[pd.Timestamp(observed), pd.Timestamp(replay_completed_at or observed)]), \
                    patch.object(MOD, "replay_pre_fit_price_source", side_effect=price_reader) as reader:
                if expected_error is not None:
                    try:
                        MOD.replay_pre_fit_training_sources(readiness, root)
                    except ValueError as exc:
                        _pre_fit_check(expected_error in str(exc), str(exc))
                    else:
                        raise AssertionError("unqualified financial release was replayed")
                    _pre_fit_check(reader.call_count == expected_price_calls, "refusal at expected stage")
                    return
                result = MOD.replay_pre_fit_training_sources(readiness, root)
                reviewed_prices = 2 if partitioned else 1
                _pre_fit_check(reader.call_count == reviewed_prices and len(result) == reviewed_prices + 1,
                               "both routes replay")
                _pre_fit_check(result[-1]["review_sha256"] == accepted[0]["review_sha256"], "release pin")

        readiness, approved = prepare()
        validate(readiness, expected_error="HISTORICAL_FINANCIAL_TRAINING_RELEASE_MISSING")
        validate(readiness, [approved])
        validate(readiness, [approved, approved], "historical_training_duplicate_registry_binding")
        validate(readiness, [approved], "historical_label_endpoints", replay_rows=stock_rows[:1],
                 expected_price_calls=1)
        wrong_price, approval = prepare(bad_benchmark={"close": 107.0})
        validate(wrong_price, [approval], "historical_label_original_benchmark_close", expected_price_calls=1)
        wrong_clock, approval = prepare(bad_benchmark={"available_from": end + "T23:30:00Z"})
        validate(wrong_clock, [approval], "historical_label_benchmark_publication_clock", expected_price_calls=1)
        late_original, approval = prepare(late_capture=True)
        validate(late_original, [approval], "historical_label_benchmark_publication_clock", expected_price_calls=1)
        future_original, approval = prepare(future_chart=True)
        validate(future_original, [approval], "historical_label_benchmark_original_after_observation",
                 expected_price_calls=1)
        mixed_vintage, approval = prepare(split_vintages=True)
        validate(mixed_vintage, [approval], "historical_label_benchmark_adjustment_vintage", expected_price_calls=1)
        overlapping, approval = prepare(both_horizons=True)
        validate(overlapping, [approval], replay_rows=[*stock_rows, long_stock])
        validate(readiness, [approved], "historical_training_exact_default_branch_required", head="2" * 40)
        validate(readiness, [approved], "historical_training_review_clock", observed="2025-09-01T00:00:00Z")
        undersized = dict(readiness, recent_mature_cohort={"horizons_below_minimum": ["126"]})
        validate(undersized, [approved], "insufficient_recent_mature_training_cohort")
        missing_rights, approval = prepare(purpose="research")
        validate(missing_rights, [approval], "historical_training_rights")
        incomplete, approval = prepare(partitioned=True, omit_partition_rights=True)
        validate(incomplete, [approval], "price_partition_rights_coverage")
        expired, approval = prepare(partitioned=True, expires_at="2025-08-29T20:15:00Z")
        validate(expired, [approval], "historical_training_rights", observed="2025-08-29T20:20:00Z")
        mismatched_a6, approval = prepare(partitioned=True, wrong_a6_binding=True)
        validate(mismatched_a6, [approval], "price_partition_independent_replay")
        complete, approval = prepare(partitioned=True)
        complete["price_partition_features"] = {
            request["data_generation_id"]: [dict(security_id=request["instrument_ids"][0],
                session=row["feature_date"], ticker=ticker, available_at=row["feature_available_at"],
                decision_at=row["decision_at"])]
            for request, ticker in zip(complete["reader_requests"], ("AAA", "BBB"))
        }
        validate(complete, [approval])
        validate(complete, [approval], "price_partition_training_expired", expected_price_calls=2,
                 replay_completed_at="2025-09-01T00:00:00Z")
        validate(complete, [approval], "historical_label_endpoints", replay_rows=stock_rows[:1],
                 expected_price_calls=1)
        late, approval = prepare(available="2024-11-29T18:06:00Z")
        validate(late, [approval], "historical_financial_decision_clock")
        relabelled, approval = prepare(row_overrides={"security_id": "ANOTHER-SHARE-CLASS"})
        validate(relabelled, [approval], "historical_financial_feature_join")
        unrelated_pin = store("objects", original.replace(b"0000001234-24-000020", b"0000001234-24-000021"))
        wrong_filing, approval = prepare(primary_pin=unrelated_pin)
        validate(wrong_filing, [approval], "historical_financial_original_filing")
        later_amendment = store("objects", original.replace(b"CHANGE: 20241112", b"CHANGE: 20241205"))
        changed_filing, approval = prepare(primary_pin=later_amendment)
        validate(changed_filing, [approval], "historical_financial_original_version_clock")
        (root / "shared-research-v1" / "objects" / original_pin).write_bytes(original + b"changed")
        validate(readiness, [approved], "historical_training_object_bytes")


def _calendar_check(condition, reason):
    if not condition:
        raise AssertionError(reason)


def _calendar_audit(cutoff):
    cfg = MOD.read_json(ROOT / MOD.CALENDAR_EXPOSURE_CONTRACT)
    with patch.object(MOD, "_v2_h1_observed_at", return_value=pd.Timestamp("2030-01-01T00:00:00Z")):
        return MOD.audit_calendar_12m_exposure(decision_at=cutoff, contract=cfg)


def test_calendar_exposure_native_clock_is_not_252_or_a_label():
    result = _calendar_audit("2021-10-01T20:05:00Z")
    proposed = result["proposed_executable_window"]
    _calendar_check(proposed["entry_session"] == "2021-10-04", "next-close entry")
    _calendar_check(proposed["calendar_anniversary"] == "2022-10-01", "calendar anniversary")
    _calendar_check(proposed["mark_session"] == "2022-09-30", "weekend anniversary rolls mark only")
    exact252 = MOD.expected_nyse_label_ends(pd.Series([pd.Timestamp("2021-10-01")]), 252).iloc[0]
    _calendar_check(exact252.date().isoformat() != proposed["mark_session"], "252 is not calendar12m")
    _calendar_check(result["comparison"]["covariance_interval_difference"] == 1, "pre-entry interval disclosed")
    _calendar_check(result["comparison"]["target_cash_day_difference"] == 4, "entry gap and weekend cash disclosed")
    _calendar_check(result["actual_a5_clock"]["covariance_scale_sessions"] == proposed["held_price_intervals"] + 1,
                    "actual A5 count retained")
    for key in ("baseline_a5_clock_changed", "source_data_read", "source_pit_authenticated", "model_fit_allowed",
                "validated_er_available", "A5_eligible_input", "fullrun_executed", "orders_generated",
                "portfolio_or_ledger_mutated", "production_or_live_trading_enabled"):
        _calendar_check(result[key] is False, key)


def test_calendar_exposure_leap_dst_and_actual_early_close():
    leap = _calendar_audit("2024-02-29T21:05:00Z")["proposed_executable_window"]
    _calendar_check(leap["calendar_anniversary"] == "2025-02-28", "leap clip")
    dst = _calendar_audit("2024-03-08T21:05:00Z")["proposed_executable_window"]
    _calendar_check(dst["entry_at"] == "2024-03-11T20:00:00+00:00", "DST next close")
    before = _calendar_audit("2024-11-29T17:59:00Z")
    after = _calendar_audit("2024-11-29T18:01:00Z")
    _calendar_check(before["decision_completed_nyse_session"] == "2024-11-27", "no future early-close session")
    _calendar_check(after["decision_completed_nyse_session"] == "2024-11-29", "early close completed")
    _calendar_check(after["proposed_executable_window"]["entry_at"] == "2024-12-02T21:00:00+00:00",
                    "weekend next close")


def test_calendar_exposure_refuses_future_naive_or_changed_contract():
    cfg = MOD.read_json(ROOT / MOD.CALENDAR_EXPOSURE_CONTRACT)
    cases = [("2031-01-01T00:00:00Z", cfg), ("2024-01-01T00:00:00", cfg),
             ("1980-01-01T00:00:00Z", cfg),
             ("2024-01-01T00:00:00Z", dict(cfg, mode="FIT"))]
    for cutoff, candidate in cases:
        with patch.object(MOD, "_v2_h1_observed_at", return_value=pd.Timestamp("2030-01-01T00:00:00Z")):
            try:
                MOD.audit_calendar_12m_exposure(decision_at=cutoff, contract=candidate)
            except ValueError:
                pass
            else:
                raise AssertionError("invalid calendar audit accepted")


def test_calendar_exposure_matching_counts_still_cannot_issue_er():
    from research.multi_asset_v1 import decisions
    actual = _calendar_audit("2021-10-01T20:05:00Z")
    baseline = copy.deepcopy(actual["actual_a5_clock"])
    proposed = actual["proposed_executable_window"]
    baseline["covariance_scale_sessions"] = proposed["held_price_intervals"]
    baseline["carry_calendar_days"] = proposed["target_cash_calendar_days"]
    with patch.object(decisions, "stock_decision_clock", return_value=baseline):
        aligned = _calendar_audit("2021-10-01T20:05:00Z")
    _calendar_check(aligned["blockers"] == ["AUTHENTIC_ER_ENTRY_MARK_BINDING_REQUIRED"], "no clock self-admission")
    _calendar_check(aligned["status"] == "BLOCKED_CALENDAR_ER_EXPOSURE_CONTRACT", "still blocked")
    baseline["earliest_fill_at"] = "2021-10-05T20:00:00Z"
    with patch.object(decisions, "stock_decision_clock", return_value=baseline):
        try:
            _calendar_audit("2021-10-01T20:05:00Z")
        except ValueError:
            pass
        else:
            raise AssertionError("native next-close disagreement accepted")


def test_calendar_exposure_cli_isolated_and_create_only():
    import contextlib
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder) / "audit"
        argv = ["runner", "--calendar-exposure-audit", "--decision-at", "2021-10-01T20:05:00Z",
                "--output-dir", str(output)]
        with patch.object(sys, "argv", argv), contextlib.ExitStack() as stack:
            for target in ("validate_contract", "load_canonical_u0_artifact", "replay_pre_fit_training_sources",
                           "fit_regression_pair", "write_json"):
                stack.enter_context(patch.object(MOD, target, side_effect=AssertionError("normal path used")))
            stack.enter_context(patch.object(MOD.pd, "read_parquet", side_effect=AssertionError("feature store read")))
            args = MOD.parse_args()
            result = MOD.run(args)
            path = output / "calendar_exposure_audit.json"
            original = path.read_bytes()
            _calendar_check(json.loads(original) == result, "actual CLI artifact")
            try:
                MOD.run(args)
            except FileExistsError:
                pass
            else:
                raise AssertionError("prior audit overwritten")
            _calendar_check(path.read_bytes() == original, "prior audit retained")
        for extra in (["--feature-store", "missing.parquet"], ["--pre-fit-only"], ["--u0-census", "missing.json"]):
            with patch.object(sys, "argv", argv + extra), contextlib.redirect_stderr(io.StringIO()):
                try:
                    MOD.parse_args()
                except SystemExit as exc:
                    _calendar_check(exc.code == 2, "bad mixed mode")
                else:
                    raise AssertionError("calendar audit mixed with training accepted")
        with patch.object(sys, "argv", ["runner", "--feature-store", "missing.parquet", "--output-dir", str(output)]), \
                contextlib.redirect_stderr(io.StringIO()):
            try:
                MOD.parse_args()
            except SystemExit as exc:
                _calendar_check(exc.code == 2, "original U0 arguments still required")
            else:
                raise AssertionError("normal training U0 gate bypassed")


def test_calendar_exposure_direct_script_outside_repository():
    import os
    import subprocess
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder) / "direct"
        argv = [sys.executable, "-B"] + (["-O"] if sys.flags.optimize else []) + [
            str(ROOT / "tools/run_run287_expected_return_challenger.py"), "--calendar-exposure-audit",
            "--decision-at", "2021-10-01T23:00:00Z", "--output-dir", str(output)]
        env = {key: value for key, value in os.environ.items() if key.upper() != "PYTHONPATH"}
        done = subprocess.run(argv, cwd=folder, env=env, capture_output=True, text=True, timeout=20, check=False)
        _calendar_check(done.returncode == 0, "direct script failed:" + done.stderr[-1000:])
        result = json.loads(done.stdout)
        _calendar_check(result["audit_completed"] is True and result["model_fit_allowed"] is False,
                        "direct path audit only")
        _calendar_check(result == json.loads((output / "calendar_exposure_audit.json").read_text(encoding="utf-8")),
                        "direct CLI artifact readback")


def _price63_fixture():
    feature_day = pd.Timestamp("2024-11-27")
    end = MOD.expected_nyse_label_ends(pd.Series([feature_day]), 63).iloc[0]
    schedule = MOD.NYSE.schedule(start_date="2024-11-28", end_date=end)
    candidate = dict(security_id="sec:stock", benchmark_security_id="sec:spy", benchmark_identity="SPY",
                     feature_session="2024-11-27", decision_at="2024-11-27T21:05:00Z",
                     feature_available_at="2024-11-27T21:01:00Z", feature_sha256="f" * 64,
                     selection_status="SELECTED")
    sources = []
    for k, security in enumerate(("sec:stock", "sec:spy")):
        bars = [dict(session=day.date().isoformat(), close=100.0 + i * (2 - k),
                     available_at=(pd.Timestamp(close) + pd.Timedelta(minutes=1)).isoformat(),
                     row_sha256=MOD.canonical_sha256([security, day.date().isoformat(), i]))
                for i, (day, close) in enumerate(zip(schedule.index, schedule["market_close"]))]
        sources.append(dict(security_id=security, issuer_id="issuer:" + str(k),
                            generation_sha256=str(k + 1) * 64, row_set_sha256=str(k + 3) * 64,
                            price_basis="SPLIT_ADJUSTED_CLOSE", return_kind="PRICE_RETURN",
                            currency="USD", bars=bars))
    return candidate, sources


def _price63_project(candidates, sources, cutoff="2025-04-01T00:00:00Z"):
    return MOD.project_price63_next_close_labels(candidates, sources, training_cutoff=cutoff)


def _price63_reject(candidates, sources, expected):
    try:
        _price63_project(candidates, sources)
    except (ValueError, TypeError) as exc:
        _calendar_check(expected in str(exc), "wrong price63 refusal:" + str(exc))
    else:
        raise AssertionError("price63 malformed input accepted:" + expected)


def test_price63_next_close_exact_grid_and_no_admission():
    candidate, sources = _price63_fixture()
    before = MOD.canonical_bytes([candidate, sources])
    with patch.object(MOD, "fit_regression_pair", side_effect=AssertionError("fit used")), \
            patch.object(MOD, "replay_pre_fit_price_source", side_effect=AssertionError("Reader used")):
        result = _price63_project([candidate], sources)
    row = result["records"][0]
    _calendar_check(result["consistent_rows"] == 1 and row["entry_session"] == "2024-11-29", "next session")
    _calendar_check(len(row["used_grid"]) == 128 and row["horizon_nyse_intervals"] == 63, "64 closes per asset")
    _calendar_check(abs(row["realized_stock_return"] - 1.26) < 1e-12, "close-to-close return")
    _calendar_check(abs(row["realized_benchmark_return"] - .63) < 1e-12, "SPY same grid")
    _calendar_check(sources[0]["bars"][0]["available_at"] == "2024-11-29T18:01:00+00:00", "actual early close")
    _calendar_check(result["model_fit_allowed"] is False and result["validated_er_available"] is False
                    and row["training_authorized"] is False and row["A5_eligible_input"] is False,
                    "H1 only")
    _calendar_check(before == MOD.canonical_bytes([candidate, sources]), "inputs mutated")
    _calendar_check(MOD.HORIZONS == (21, 63, 126)
                    and MOD.canonical_sha256(contract()) == MOD.EXPECTED_CONTRACT_SHA256, "V1 unchanged")


def test_price63_missing_immature_and_unselected_denominator():
    candidate, sources = _price63_fixture()
    second = dict(candidate, security_id="sec:missing", selection_status="NOT_SELECTED")
    held = _price63_project([candidate, second], sources)
    _calendar_check(held["denominator_rows"] == 2 and held["consistent_rows"] == 1, "full denominator")
    _calendar_check(held["records"][1]["realized_stock_return"] is None
                    and held["records"][1]["selection_status"] == "NOT_SELECTED", "unknown candidate retained")
    for edit in ("missing_session", "unknown_close", "unknown_clock", "before_close"):
        changed = copy.deepcopy(sources)
        if edit == "missing_session":
            del changed[0]["bars"][17]
        elif edit == "unknown_close":
            changed[0]["bars"][17]["close"] = None
        elif edit == "unknown_clock":
            changed[0]["bars"][17]["available_at"] = None
        else:
            changed[0]["bars"][0]["available_at"] = "2024-11-29T17:59:00Z"
        row = _price63_project([candidate], changed)["records"][0]
        _calendar_check(row["realized_stock_return"] is None and row["label_available_at"] is None,
                        "gap must not use a later available bar:" + edit)
    exact_available = sources[0]["bars"][-1]["available_at"]
    row = _price63_project([candidate], sources, cutoff=exact_available)["records"][0]
    _calendar_check("LABEL_NOT_MATURE_STRICTLY_BEFORE_TRAINING_CUTOFF" in row["blockers"]
                    and row["realized_excess_return"] is None, "strict maturity equality")
    changed = copy.deepcopy(sources)
    changed[0]["bars"][17]["available_at"] = "2025-04-02T00:00:00Z"
    row = _price63_project([candidate], changed)["records"][0]
    _calendar_check("LABEL_NOT_MATURE_STRICTLY_BEFORE_TRAINING_CUTOFF" in row["blockers"]
                    and row["realized_excess_return"] is None, "late interior observation maturity")


def test_price63_identity_basis_and_bar_boundary_refusals():
    candidate, sources = _price63_fixture()
    for field, value in (("currency", "EUR"), ("price_basis", "DIVIDEND_REINVESTED_TOTAL_RETURN_INDEX")):
        changed = copy.deepcopy(sources)
        changed[1][field] = value
        if field == "price_basis":
            changed[1]["return_kind"] = "TOTAL_RETURN"
        row = _price63_project([candidate], changed)["records"][0]
        _calendar_check("STOCK_BENCHMARK_BASIS_OR_CURRENCY_MISMATCH" in row["blockers"], "pair mismatch")
    changed = copy.deepcopy(sources)
    for source in changed:
        source["price_basis"] = "DIVIDEND_REINVESTED_TOTAL_RETURN_INDEX"
        source["return_kind"] = "TOTAL_RETURN"
    row = _price63_project([candidate], changed)["records"][0]
    _calendar_check(row["source_refs"]["stock"]["return_kind"] == "TOTAL_RETURN", "TR explicit")
    changed[0]["return_kind"] = "PRICE_RETURN"
    _price63_reject([candidate], changed, "basis_return_kind")
    for value in (0, -1, float("nan"), float("inf"), True, 10**400):
        changed = copy.deepcopy(sources)
        changed[0]["bars"][0]["close"] = value
        _price63_reject([candidate], changed, "nonpositive_or_nonfinite_close")
    changed = copy.deepcopy(sources)
    changed[0]["bars"][1] = copy.deepcopy(changed[0]["bars"][0])
    _price63_reject([candidate], changed, "bar_grid_order_or_duplicate")
    changed = copy.deepcopy(sources)
    changed[0]["bars"].reverse()
    _price63_reject([candidate], changed, "bar_grid_order_or_duplicate")
    changed = copy.deepcopy(sources)
    changed[0]["bars"][0]["session"] = "2024-11-28"
    _price63_reject([candidate], changed, "non_nyse_price_session")
    _price63_reject([dict(candidate, benchmark_identity="QQQ")], sources, "benchmark_identity")
    _price63_reject([dict(candidate, feature_available_at="2024-11-27T21:06:00Z")], sources,
                    "feature_availability_or_decision")
    _price63_reject([dict(candidate, feature_available_at="2024-11-27T20:59:00Z")], sources,
                    "feature_available_before_nyse_close")
    _price63_reject([dict(candidate, feature_sha256="")], sources, "feature_hash")
    _price63_reject([candidate, candidate], sources, "duplicate_candidate")
    _price63_reject([candidate], sources * 2, "duplicate_security")
    _price63_reject([candidate] * 513, [], "candidate_budget")


def test_price63_future_append_preserves_completed_outcome():
    candidate, sources = _price63_fixture()
    old = _price63_project([candidate], sources)["records"][0]
    changed = copy.deepcopy(sources)
    end = pd.Timestamp(old["exit_session"])
    future = MOD.NYSE.schedule(start_date=end + pd.Timedelta(days=1), end_date=end + pd.Timedelta(days=15))
    for source in changed:
        source["generation_sha256"] = "e" * 64  # New supplied generations stay visible in provenance.
        source["bars"] += [dict(session=day.date().isoformat(), close=1000000.0,
                                 available_at=(pd.Timestamp(close) + pd.Timedelta(minutes=1)).isoformat(),
                                 row_sha256="a" * 64)
                           for day, close in zip(future.index, future["market_close"])]
    new = _price63_project([candidate], changed)["records"][0]
    for field in ("entry_session", "exit_session", "used_grid", "used_grid_sha256", "label_available_at",
                  "realized_stock_return", "realized_benchmark_return", "realized_excess_return", "status"):
        _calendar_check(old[field] == new[field], "future row changed past completed label:" + field)
    _calendar_check(old["source_refs"] != new["source_refs"], "new generation provenance hidden")


def _price63_h2_feature_row(candidate, value=0.1):
    features = {name: value for name in MOD.price63_h2_profile()["feature_definitions"]}
    return dict(candidate, feature_sha256=MOD.canonical_sha256(features), features=features,
                feature_artifact_ref=dict(artifact_id="synthetic:price-feature", sha256="b" * 64,
                                          available_at=candidate["feature_available_at"]),
                feature_reconstruction=dict(mode="ORIGINAL_ASOF", reconstructed_asof=None,
                    artifact_created_at=candidate["feature_available_at"],
                    artifact_observed_at=candidate["feature_available_at"]))


def test_price63_h2_immutable_profile_binding_and_no_admission():
    profile = MOD.price63_h2_profile()
    before_v1 = MOD.canonical_sha256(contract())
    changed = copy.deepcopy(profile)
    changed["model"]["ridge_alpha"] = 1
    try:
        MOD.validate_price63_h2_profile(changed)
    except ValueError as exc:
        _calendar_check("immutable_profile" in str(exc), "wrong profile refusal")
    else:
        raise AssertionError("mutable H2 profile accepted")
    candidate, sources = _price63_fixture()
    row = _price63_h2_feature_row(candidate)
    second = _price63_h2_feature_row(dict(candidate, security_id="sec:missing", selection_status="UNKNOWN"))
    second["features"]["return_20s"] = None
    second["feature_sha256"] = MOD.canonical_sha256(second["features"])
    before = MOD.canonical_bytes([row, second, sources])
    with patch.object(MOD, "fit_regression_pair", side_effect=AssertionError("fit used")),             patch.object(MOD, "replay_pre_fit_price_source", side_effect=AssertionError("Reader used")):
        bound = MOD.bind_price63_h2_inputs([row, second], sources,
                    training_cutoff="2025-04-01T00:00:00Z", profile=profile)
    _calendar_check(bound["denominator_rows"] == 2 and len(bound["records"]) == 2, "UNKNOWN denominator")
    _calendar_check(bound["records"][0]["realized_excess_return"] is not None, "H1 label replay")
    _calendar_check(bound["records"][1]["features"]["return_20s"] is None, "missing feature imputed")
    _calendar_check(bound["records"][1]["selection_status"] == "UNKNOWN", "selection status lost")
    _calendar_check(before == MOD.canonical_bytes([row, second, sources]), "caller input mutated")
    _calendar_check(not bound["training_authorized"] and not bound["u0_admission_issued"]
                    and not bound["validated_er_available"] and not bound["A5_eligible_input"], "admission issued")
    bad = copy.deepcopy(row)
    bad["features"]["return_20s"] += 1
    try:
        MOD.bind_price63_h2_inputs([bad], sources, training_cutoff="2025-04-01T00:00:00Z", profile=profile)
    except ValueError as exc:
        _calendar_check("feature_values_hash" in str(exc), "wrong values refusal")
    else:
        raise AssertionError("changed feature values accepted")
    _calendar_check(MOD.HORIZONS == (21, 63, 126) and before_v1 == MOD.EXPECTED_CONTRACT_SHA256, "V1 changed")


def test_price63_h2_guard_unknown_and_class_history_hold_without_fit():
    candidate, sources = _price63_fixture()
    row = _price63_h2_feature_row(candidate)
    args = dict(training_cutoff="2025-04-01T00:00:00Z", profile=MOD.price63_h2_profile())
    with patch.object(MOD, "fit_regression_pair", side_effect=AssertionError("fit used")),             patch.object(MOD, "fit_classifier_pair", side_effect=AssertionError("fit used")),             patch.object(MOD, "replay_pre_fit_price_source", side_effect=AssertionError("Reader used")):
        try:
            MOD.project_price63_h2_predictions([row], sources, **args)
        except ValueError as exc:
            _calendar_check("external_fit_guard_required" in str(exc), "missing external scope accepted")
        else:
            raise AssertionError("missing scope hook accepted")
        try:
            MOD.project_price63_h2_predictions([row], sources, fit_guard=lambda _: False, **args)
        except ValueError as exc:
            _calendar_check("external_fit_scope_refused" in str(exc), "scope refusal ignored")
        else:
            raise AssertionError("refused scope accepted")
        events = []
        result = MOD.project_price63_h2_predictions([row], sources,
                    fit_guard=lambda event: events.append(event) or True, **args)
    _calendar_check(result["kernel_calls"] == 0 and result["records"][0]["predicted_gross_excess_return"] is None,
                    "insufficient history fitted or zero-filled")
    _calendar_check([event["event"] for event in events] == ["BEFORE_ANY_FIT", "BEFORE_RETURN"], "scope boundaries")
    _calendar_check(result["denominator_rows"] == 1 and result["unvalidated"] and result["gross_only"]
                    and not result["calibration_produced"] and not result["formal_validation_produced"], "gross scope")


def _price63_h2_history_fixture():
    schedule = MOD.NYSE.schedule(start_date="2020-01-02", end_date="2021-08-31")
    sources = []
    for k, security in enumerate(("sec:stock", "sec:spy")):
        bars = [dict(session=day.date().isoformat(), close=float(100 + 15 * np.sin(i / (7 + k)) + .02 * i),
                     available_at=(pd.Timestamp(close) + pd.Timedelta(minutes=1)).isoformat(),
                     row_sha256=MOD.canonical_sha256([security, day.date().isoformat(), i]))
                for i, (day, close) in enumerate(zip(schedule.index, schedule["market_close"]))]
        sources.append(dict(security_id=security, issuer_id="issuer:" + str(k), generation_sha256=str(k+1)*64,
                            row_set_sha256=str(k+3)*64, price_basis="SPLIT_ADJUSTED_CLOSE",
                            return_kind="PRICE_RETURN", currency="USD", bars=bars))
    rows = []
    for i, (day, close) in enumerate(zip(schedule.index[:285], schedule["market_close"].iloc[:285])):
        candidate = dict(security_id="sec:stock", benchmark_security_id="sec:spy", benchmark_identity="SPY",
                         feature_session=day.date().isoformat(),
                         decision_at=(pd.Timestamp(close)+pd.Timedelta(minutes=5)).isoformat(),
                         feature_available_at=(pd.Timestamp(close)+pd.Timedelta(minutes=1)).isoformat(),
                         selection_status=("NOT_SELECTED" if i % 2 else "UNKNOWN"))
        rows.append(_price63_h2_feature_row(candidate, value=float(i / 100)))
    return rows, sources


def test_price63_h2_causal_orchestration_with_stubbed_kernels():
    rows, sources = _price63_h2_history_fixture()
    seen, events = [], []
    def fake_kernel(train, recent, test, names, target, profile):
        decision = test["decision_at"].iloc[0]
        day = test["feature_date"].iloc[0]
        cutoff = MOD.nyse_embargo_cutoffs([day], 63)[day]
        _calendar_check(train["feature_date"].le(cutoff).all() and train["exit_session"].lt(day).all(), "purge/63 embargo")
        _calendar_check(train["label_available_at"].lt(decision).all(), "label not strictly mature")
        _calendar_check(train["feature_date"].max() < test["feature_date"].min(), "future train feature")
        seen.append((target, train["row_index"].tolist(), names))
        value = float(train[target].mean())
        metadata = dict(synthetic_stub_only=True, target=target,
            long_history=dict(training_rows=len(train), scaler_mean={name: 0.0 for name in names},
                              coefficients={name: 0.0 for name in names}),
            recent_36_month=dict(training_rows=len(recent), scaler_scale={name: 1.0 for name in names}))
        return np.full(len(test), value), np.zeros(len(test)), metadata
    args = dict(training_cutoff="2022-01-01T00:00:00Z", profile=MOD.price63_h2_profile(), fit_guard=lambda event: events.append(event) or True)
    with patch.object(MOD, "fit_regression_pair", side_effect=fake_kernel),             patch.object(MOD, "fit_classifier_pair", side_effect=fake_kernel),             patch.object(MOD, "replay_pre_fit_price_source", side_effect=AssertionError("Reader used")):
        prefix = MOD.project_price63_h2_predictions(rows[:-1], sources, **args)
        first = MOD.project_price63_h2_predictions(rows, sources, **args)
        changed = copy.deepcopy(rows)
        changed[-1]["features"] = {name: 1000000.0 for name in changed[-1]["features"]}
        changed[-1]["feature_sha256"] = MOD.canonical_sha256(changed[-1]["features"])
        second = MOD.project_price63_h2_predictions(changed, sources, **args)
    _calendar_check(first["prediction_rows"] > 0 and len(seen) > 0, "stubbed prediction path not exercised")
    _calendar_check(first["denominator_rows"] == len(rows) and len(first["records"]) == len(rows), "unselected cohort lost")
    for old, new in zip(prefix["records"], first["records"][:-1]):
        _calendar_check(old["predicted_gross_excess_return"] == new["predicted_gross_excess_return"]
                        and old["uncalibrated_downside_probability"] == new["uncalibrated_downside_probability"],
                        "future appended feature row changed a historical prediction")
    for old, new in zip(first["records"][:-1], second["records"][:-1]):
        _calendar_check(old["predicted_gross_excess_return"] == new["predicted_gross_excess_return"], "future feature changed old prediction")
    _calendar_check(first["fit_attempt_upper_bound"] == 2 * first["kernel_calls"], "kernel upper bound")
    completed = [event for event in events if event["event"] == "AFTER_KERNEL"
                 and event["input_sha256"] == first["input_sha256"]]
    _calendar_check(len(completed) == first["kernel_completed_calls"] == first["kernel_calls"], "completed hook count")
    for event in completed:
        receipt = event["completed_kernel_receipt"]
        _calendar_check(event["completed_kernel_sha256"] == MOD.canonical_sha256(receipt), "completed receipt hash")
        _calendar_check(receipt["model_metadata"]["synthetic_stub_only"] is True
                        and receipt["model_metadata_sha256"] == MOD.canonical_sha256(receipt["model_metadata"]),
                        "returned model metadata erased")
        _calendar_check(receipt["training_bindings"]["train"]["rows"] >= 200
                        and receipt["training_bindings"]["recent"]["rows"] >= 200
                        and receipt["training_bindings"]["train"]["feature_and_label_rows_sha256"],
                        "train/recent model binding absent")
        audit = next(item for item in first["audit"] if item["decision_at"] == event["decision_at"])
        _calendar_check(audit["kernels"][event["kernel"]] == receipt, "successful model receipt lost from audit")
    _calendar_check(first["actual_estimator_fit_attempts"] is None
                    and first["actual_estimator_fit_completions"] is None, "upper bound mislabeled actual fit count")
    _calendar_check(not first["training_authorized"] and not first["validated_er_available"]
                    and not first["A5_eligible_input"] and not first["formal_A3_complete"], "formal promotion")


def test_price63_h2_train_only_standardization():
    train = np.array([[1., 10.], [3., 14.], [5., 18.]])
    test = np.array([[1000000., -1000000.]])
    scaled_train, _, scaler = MOD._standardize_fit(train, test)
    _calendar_check(np.allclose(scaler.mean_, train.mean(axis=0)), "test distribution entered scaler")
    _calendar_check(np.allclose(scaled_train.mean(axis=0), [0., 0.]), "train-only centering")


def test_price63_h2_failure_preserves_before_kernel_reservation_hook():
    rows, sources = _price63_h2_history_fixture()
    events = []
    def owner_hook(event):
        events.append(event)  # Synthetic stand-in for an owner's durable private log.
        return True
    with patch.object(MOD, "fit_regression_pair", side_effect=RuntimeError("synthetic kernel failure")),             patch.object(MOD, "fit_classifier_pair", side_effect=AssertionError("later kernel used")):
        try:
            MOD.project_price63_h2_predictions(rows, sources, training_cutoff="2022-01-01T00:00:00Z",
                                              profile=MOD.price63_h2_profile(), fit_guard=owner_hook)
        except RuntimeError as exc:
            _calendar_check(str(exc) == "synthetic kernel failure", "original kernel failure hidden")
        else:
            raise AssertionError("kernel failure became success")
    before = [event for event in events if event["event"] == "BEFORE_KERNEL"]
    failures = [event for event in events if event["event"] == "KERNEL_FAILED"]
    _calendar_check(len(before) == len(failures) == 1 and before[0]["status"] == "RESERVED_BEFORE_KERNEL",
                    "failed kernel reservation lost")
    _calendar_check(failures[0]["reservation_retained"] is True and failures[0]["failure_class"] == "RuntimeError"
                    and failures[0]["actual_estimator_fit_attempts"] is None, "failed fit count fabricated")
    _calendar_check(before[0]["training_bindings"] == failures[0]["training_bindings"]
                    and before[0]["prediction_binding"] == failures[0]["prediction_binding"], "failure input binding changed")
    _calendar_check(not any(event["event"] in ("AFTER_KERNEL", "BEFORE_RETURN") for event in events),
                    "failed kernel claimed completion")
    events.clear()
    def refuse_after(event):
        events.append(event)
        return event["event"] != "AFTER_KERNEL"
    def returned_kernel(train, recent, test, names, target, profile):
        return np.zeros(len(test)), np.zeros(len(test)), {"synthetic_stub_only": True, "coefficients": [1.0]}
    with patch.object(MOD, "fit_regression_pair", side_effect=returned_kernel):
        try:
            MOD.project_price63_h2_predictions(rows, sources, training_cutoff="2022-01-01T00:00:00Z",
                                              profile=MOD.price63_h2_profile(), fit_guard=refuse_after)
        except ValueError as exc:
            _calendar_check("external_fit_scope_refused" in str(exc), "after-kernel owner refusal hidden")
        else:
            raise AssertionError("owner persistence refusal became success")
    failed = next(event for event in events if event["event"] == "KERNEL_FAILED")
    _calendar_check(failed["failure_stage"] == "AFTER_KERNEL_OWNER_HOOK" and failed["kernel_return_preserved"],
                    "completed kernel confused with estimator failure")
    _calendar_check(failed["completed_kernel_receipt"]["model_metadata"]["coefficients"] == [1.0],
                    "model lost after owner persistence refusal")


def _price63_h2_reconstruction_fixture():
    candidate, sources = _price63_fixture()
    row = _price63_h2_feature_row(candidate)
    row["feature_artifact_ref"]["available_at"] = "2026-01-02T00:01:00Z"
    row["feature_reconstruction"] = dict(mode="RECONSTRUCTED_ASOF",
        reconstructed_asof=candidate["decision_at"], artifact_created_at="2026-01-02T00:00:00Z",
        artifact_observed_at="2026-01-02T00:02:00Z")
    return candidate, row, sources


def test_price63_h2_reconstruction_keeps_actual_later_artifact_clock():
    candidate, row, sources = _price63_h2_reconstruction_fixture()
    before = MOD.canonical_bytes([row, sources])
    with patch.object(MOD, "fit_regression_pair", side_effect=AssertionError("fit used")),             patch.object(MOD, "replay_pre_fit_price_source", side_effect=AssertionError("Reader used")):
        result = MOD.bind_price63_h2_inputs([row], sources, training_cutoff="2026-02-01T00:00:00Z",
                                           profile=MOD.price63_h2_profile())
    bound = result["records"][0]
    _calendar_check(bound["feature_available_at"] == candidate["feature_available_at"], "historical input clock changed")
    _calendar_check(bound["feature_artifact_ref"]["available_at"] == "2026-01-02T00:01:00Z"
                    and bound["feature_reconstruction"] == row["feature_reconstruction"], "actual artifact backdated")
    _calendar_check(MOD._v2_h1_aware_stamp(bound["feature_artifact_ref"]["available_at"])
                    > MOD._v2_h1_aware_stamp(bound["decision_at"]), "later reconstruction not exercised")
    _calendar_check(before == MOD.canonical_bytes([row, sources]), "original/reference clocks mutated")
    _calendar_check(not result["source_pit_authenticated"] and not result["training_authorized"]
                    and not result["validated_er_available"] and not result["A5_eligible_input"], "reconstruction admitted")


def test_price63_h2_future_artifact_after_training_cutoff_refused():
    _, row, sources = _price63_h2_reconstruction_fixture()
    row["feature_artifact_ref"]["available_at"] = "2026-02-02T00:00:00Z"
    row["feature_reconstruction"]["artifact_observed_at"] = "2026-02-02T00:01:00Z"
    try:
        MOD.bind_price63_h2_inputs([row], sources, training_cutoff="2026-02-01T00:00:00Z",
                                   profile=MOD.price63_h2_profile())
    except ValueError as exc:
        _calendar_check("actual_feature_artifact_clock" in str(exc), "future artifact wrong refusal")
    else:
        raise AssertionError("artifact after actual training cutoff accepted")


def test_price63_h2_reconstruction_cannot_relax_historical_input_clock():
    candidate, row, sources = _price63_h2_reconstruction_fixture()
    row["feature_available_at"] = "2024-11-27T21:06:00Z"  # Decision is21:05Z.
    try:
        MOD.bind_price63_h2_inputs([row], sources, training_cutoff="2026-02-01T00:00:00Z",
                                   profile=MOD.price63_h2_profile())
    except ValueError as exc:
        _calendar_check("feature_availability_or_decision" in str(exc), "future input wrong refusal")
    else:
        raise AssertionError("future historical input accepted via reconstruction")
    row["feature_available_at"] = candidate["feature_available_at"]
    row["feature_reconstruction"]["mode"] = "ORIGINAL_ASOF"
    row["feature_reconstruction"]["reconstructed_asof"] = None
    try:
        MOD.bind_price63_h2_inputs([row], sources, training_cutoff="2026-02-01T00:00:00Z",
                                   profile=MOD.price63_h2_profile())
    except ValueError as exc:
        _calendar_check("original_feature_not_available_asof" in str(exc), "original false label wrong refusal")
    else:
        raise AssertionError("current reconstruction relabeled as historical original")


def main() -> int:
    test_price63_h2_immutable_profile_binding_and_no_admission()
    test_price63_h2_guard_unknown_and_class_history_hold_without_fit()
    test_price63_h2_causal_orchestration_with_stubbed_kernels()
    test_price63_h2_train_only_standardization()
    test_price63_h2_failure_preserves_before_kernel_reservation_hook()
    test_price63_h2_reconstruction_keeps_actual_later_artifact_clock()
    test_price63_h2_future_artifact_after_training_cutoff_refused()
    test_price63_h2_reconstruction_cannot_relax_historical_input_clock()
    test_price63_next_close_exact_grid_and_no_admission()
    test_price63_missing_immature_and_unselected_denominator()
    test_price63_identity_basis_and_bar_boundary_refusals()
    test_price63_future_append_preserves_completed_outcome()
    test_calendar_exposure_direct_script_outside_repository()
    test_calendar_exposure_native_clock_is_not_252_or_a_label()
    test_calendar_exposure_leap_dst_and_actual_early_close()
    test_calendar_exposure_refuses_future_naive_or_changed_contract()
    test_calendar_exposure_matching_counts_still_cannot_issue_er()
    test_calendar_exposure_cli_isolated_and_create_only()
    test_contract_is_fixed_and_leakage_features_are_rejected()
    test_u0_gate_blocks_model_fit_and_all_mutations()
    test_u0_canonical_artifact_is_verified_from_github()
    test_missing_exact_label_provenance_blocks_even_with_u0_allowed()
    test_zero_weight_21d_labels_are_optional_for_monthly_selection()
    test_required_selection_features_must_be_usable()
    test_walk_forward_is_exactly_purged_and_learns_expected_return()
    test_benchmark_identity_and_forward_dates_are_fail_closed()
    test_21d_timing_unavailability_does_not_block_monthly_selection()
    test_semantic_failure_and_stale_latest_are_auditable_blocks()
    test_undersized_latest_sectors_are_not_scored()
    test_unreadable_u0_census_writes_blocked_packet()
    test_allowed_synthetic_run_writes_only_research_outputs()
    test_source_contains_no_broker_or_promotion_execution()
    test_feature_store_builder_materializes_spy_provenance()
    test_canonical_u0_workflow_is_research_only()
    test_er_v2_h1_252_contract_and_labels()
    test_er_v2_h1_benchmark_cohort_conflicts()
    test_er_v2_h1_noncanonical_identities()
    test_er_v2_h1_decision_bounded_by_observed_clock()
    test_pre_fit_full_denominator_and_unlabelled_latest_prefix()
    test_pre_fit_clock_denominator_provider_and_role_refusals()
    test_pre_fit_cli_without_u0_and_financial_training_fail_closed()
    test_pre_fit_hash_path_code_and_parquet_budgets_precede_decode()
    test_pre_fit_separate_issuer_generations()
    test_pre_fit_mature_history_cannot_substitute_for_recent_cohort()
    test_pre_fit_public_price_reader_replay_is_not_financial_authority()
    test_pre_fit_partitioned_cohort_keeps_the_whole_denominator()
    test_pre_fit_partition_replay_real_reader_refuses_late_partition()
    test_pre_fit_historical_financial_release_is_bound_and_fail_closed()
    test_pre_fit_optional_timing_and_peer_actual_maturity()
    test_pre_fit_optional_21_labels_absent_remain_unknown()
    test_pre_fit_batch_masks_and_clocks_preserve_rows_with_linear_key_work()
    test_pre_fit_eligibility_diagnostics_preserve_overlap_and_never_fit()
    test_pre_fit_diagnostics_keep_session_dates_and_reject_temporal_numbers()
    print("run287_expected_return_challenger_smoke: PASS")
    return 0


def test_pre_fit_eligibility_diagnostics_preserve_overlap_and_never_fit():
    contract = MOD.read_json(MOD.REPO_ROOT / "docs/run287_expected_return_challenger_contract.json")
    decision = pd.Timestamp("2026-12-01T22:30:00Z")
    feature_names = {name for names in contract["features"].values() for name in names}
    dates = ["2024-01-31", "2024-01-31", "2024-02-29"]
    frame = pd.DataFrame([dict.fromkeys(feature_names, 0.1) for _ in dates])
    frame["feature_date"], frame["ticker"] = dates, ["BRK.B", "BBB", "BRK.B"]
    frame.loc[1, "fcf_growth_yoy"] = None
    frame["r_3m"] = [.1, .2, None]
    frame["bench_r_3m"] = [.01, None, None]
    report = MOD.pre_fit_eligibility_diagnostics(frame, contract, decision=decision)
    h = report["by_horizon"]["63"]
    _pre_fit_check((report["denominator_rows"], report["distinct_tickers"], report["distinct_decision_dates"])
                   == (3, 2, 2), "historical denominator changed")
    _pre_fit_check(h["rows_by_reason"]["required_feature_value_missing"] == 1, str(h["rows_by_reason"]))
    _pre_fit_check(h["rows_by_reason"]["stock_total_return_unverified"] == 3
                   and h["rows_by_reason"]["spy_total_return_unverified"] == 3
                   and h["value_coverage"]["numeric_stock_return_rows"] == 2
                   and h["value_coverage"]["numeric_spy_return_rows"] == 1,
                   "research prices promoted")
    _pre_fit_check(h["rows_with_multiple_reasons"] == 3 and h["rows_with_all_evidence"] == 0
                   and sum(row["rows"] for row in h["reason_combinations"]) == 3,
                   "overlap incorrectly summed or denominator lost")
    bound = dict(universe_completeness_certified=False,
                 labels=[dict(feature_date=dates[0], ticker="BRK-B", horizon=63, training_eligible=True)])
    bound_h = MOD.pre_fit_eligibility_diagnostics(frame, contract, decision=decision, binding=bound,
                                                  reader_replay=True)["by_horizon"]["63"]
    _pre_fit_check(bound_h["pre_fit_metadata_maturity"]["rows"] == 1
                   and bound_h["rows_by_reason"]["security_identity_unverified"] == 2,
                   "dotted share-class key lost its existing binding")
    with tempfile.TemporaryDirectory() as temp:
        store = Path(temp) / "features.parquet"
        frame.to_parquet(store, index=False)
        args = Namespace(pre_fit_diagnostics_only=True,
            contract=MOD.REPO_ROOT / "docs/run287_expected_return_challenger_contract.json",
            decision_at=decision.isoformat(), feature_store=store,
            expected_feature_store_sha256=MOD.sha256_file(store), output_dir=Path(temp) / "audit",
            input_binding=None, reader_root=None)
        with patch.object(MOD, "walk_forward_predictions", side_effect=AssertionError("fit ran")), \
                patch.object(MOD, "load_canonical_u0_artifact", side_effect=AssertionError("U0 touched")):
            value = MOD.run(args)
        out = args.output_dir / "pre_fit_eligibility_diagnostics.json"
        _pre_fit_check(value == MOD.read_json(out) and not value["training_admission_granted"], "audit output")
        other_binding = Path(temp) / "binding.json"
        other_binding.write_text(json.dumps({"feature_store_sha256": "a" * 64}), encoding="utf-8")
        args.input_binding = other_binding
        args.expected_input_binding_sha256 = MOD.sha256_file(other_binding)
        args.output_dir = Path(temp) / "binding-mismatch"
        refused = MOD.run(args)
        _pre_fit_check(refused["binding_or_reader_result"].endswith("diagnostic_binding_feature_store_mismatch")
                       and refused["denominator_rows"] == 3, str(refused["binding_or_reader_result"]))
        args.expected_feature_store_sha256 = "a" * 64
        try:
            MOD.run(args)
        except ValueError as exc:
            _pre_fit_check("feature_store_hash" in str(exc), str(exc))
        else:
            raise AssertionError("diagnosis accepted altered store")


def test_pre_fit_diagnostics_keep_session_dates_and_reject_temporal_numbers():
    contract = MOD.read_json(MOD.REPO_ROOT / "docs/run287_expected_return_challenger_contract.json")
    decision = pd.Timestamp("2026-12-01T22:30:00Z")
    features = {name for names in contract["features"].values() for name in names}
    frame = pd.DataFrame([dict.fromkeys(features, .1) for _ in range(3)])
    frame["ticker"] = ["AAA", "BBB", "CCC"]
    frame["feature_date"] = pd.to_datetime(["2024-01-31", "2026-12-01", "2026-12-02"], utc=True)
    frame["fcf_growth_yoy"] = pd.to_datetime(["2024-01-31", None, "2024-02-29"])
    frame["r_3m"] = pd.to_datetime(["2024-01-31", None, "2024-02-29"])
    frame["bench_r_3m"] = .02
    frame["bench_r_3m_label_end_date"] = [0, 20240131, 1]
    frame["sales_growth_yoy"] = pd.to_timedelta([1, None, 3], unit="D")
    frame["r_6m"] = frame["sales_growth_yoy"]
    with tempfile.TemporaryDirectory() as temp:
        store = Path(temp) / "typed.parquet"
        frame.to_parquet(store, index=False)
        args = Namespace(pre_fit_diagnostics_only=True,
            contract=MOD.REPO_ROOT / "docs/run287_expected_return_challenger_contract.json",
            decision_at=decision.isoformat(), feature_store=store,
            expected_feature_store_sha256=MOD.sha256_file(store), output_dir=Path(temp) / "audit",
            input_binding=None, reader_root=None)
        result = MOD.run(args)
        try:
            MOD.read_pre_fit_feature_store(store, contract, args.expected_feature_store_sha256)
        except ValueError as exc:
            _pre_fit_check("unsupported_feature_store_type" in str(exc), str(exc))
        else:
            raise AssertionError("training reader accepted a duration")
        _pre_fit_check(result["by_horizon"]["126"]["value_coverage"]["numeric_stock_return_rows"] == 0,
                       "duration return counted from Parquet")
        h = result["by_horizon"]["63"]
        coverage = h["value_coverage"]
        _pre_fit_check(coverage["feature_nonmissing_rows"]["sales_growth_yoy"] == 0, "duration feature counted")
        _pre_fit_check(result["denominator_rows"] == 3 and result["distinct_decision_dates"] == 3
                       and h["rows_by_reason"]["invalid_or_outside_decision_scope"] == 1, "UTC date or cutoff")
        _pre_fit_check(coverage["complete_feature_rows"] == coverage["numeric_stock_return_rows"] == 0
                       and coverage["feature_nonmissing_rows"]["fcf_growth_yoy"] == 0
                       and coverage["numeric_spy_return_rows"] == 3 and coverage["spy_endpoint_rows"] == 0,
                       "timestamps, durations or integer endpoints counted as evidence")
    frame["feature_date"] = ["2026-12-01T23:30:00-05:00", "2026-12-02T00:00:00+09:00", "invalid"]
    frame["fcf_growth_yoy"] = pd.to_timedelta([1, None, 3], unit="D")
    h = MOD.pre_fit_eligibility_diagnostics(frame, contract, decision=decision)["by_horizon"]["126"]
    _pre_fit_check(h["rows_by_reason"]["invalid_or_outside_decision_scope"] == 2
                   and h["value_coverage"]["feature_nonmissing_rows"]["fcf_growth_yoy"] == 0
                   and sum(group["rows"] for group in h["reason_combinations"]) == 3, "mixed date denominator")


if __name__ == "__main__":
    raise SystemExit(main())
