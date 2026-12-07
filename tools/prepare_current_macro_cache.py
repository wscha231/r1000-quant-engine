#!/usr/bin/env python3
"""Prepare six current-only engine caches from one verified local Lake mirror.

This adapter performs no provider/Drive calls and never activates a cache. The
isolated output is unsuitable for historical PIT, cash carry, or target approval.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys
import tempfile

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from r1000_config import MACRO_FRED_SERIES
from tools import long_history_lake as history
from tools.macro_history_sources import digest, encoded, registry
from tools.macro_research_checkpoint import LocalTransport
from tools.research_data_access import pinned_lake, clock as reader_clock

SCHEMA = "current-macro-cache-preparation-v1"
SERIES = {"dgs3mo": "DGS3MO", "m2": "M2SL", "fed_assets": "WALCL",
          "sp500": "SP500", "cpi": "CPIAUCSL", "unrate": "UNRATE"}
SCOPED = {"VIXCLS", "DGS10", "BAMLH0A0HYM2", "DTWEXBGS", "RRPTSYD", "WDTGAL",
          "CPILFESL", "PPIFDG", "SAHMREALTIME"}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def clock(value):
    return reader_clock(value)


def file_hash(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def no_symlinks(path):
    path = Path(path).absolute()
    require(not any(p.is_symlink() for p in (path, *path.parents)), "symlink_path")
    return path.resolve()


def current_frame(key, entry, rows, spec, through, decision):
    """Validate row clocks without relabelling current vintages as history."""
    series = key.removeprefix("current/")
    require(entry.get("status") in {"COLLECTED", "UNCHANGED"}, "dataset_unavailable")
    require(entry.get("series") == series and entry.get("evidence") == "current_only", "dataset_identity")
    require(entry.get("unit") == spec["unit"] and entry.get("frequency") == spec["frequency"], "dataset_units")
    retrieved, checked = clock(entry.get("retrieved_at")), clock(entry.get("checked_at"))
    require(retrieved <= checked <= decision, "dataset_clock_order")
    require((decision - checked).total_seconds() <= 3 * 86400, "source_check_stale")
    require(type(entry.get("rows")) is int and len(rows) == entry["rows"] and rows, "dataset_row_count")
    seen, selected = set(), []
    for row in rows:
        observed = row.get("observation_date")
        require(isinstance(observed, str) and date.fromisoformat(observed).isoformat() == observed,
                "observation_date_invalid")
        require(observed <= decision.date().isoformat(), "future_observation")
        require(observed not in seen, "duplicate_observation")
        seen.add(observed)
        require(row.get("series") == series and row.get("evidence") == "current_only", "row_identity")
        value = row.get("value")
        require(type(value) in (int, float) and math.isfinite(value), "nonfinite_or_untyped_value")
        # The existing collector removes repeated row clocks before storing
        # normalized current data. Retained rows carry their original clock;
        # ordinary rows inherit the verified dataset's retrieval clock.
        origin = row.get("source_retrieved_at")
        inherited = origin or entry["retrieved_at"]
        available_raw, retrieved_raw = row.get("available_at", inherited), row.get("retrieved_at", inherited)
        available, row_retrieved = clock(available_raw), clock(retrieved_raw)
        require(available <= decision and row_retrieved <= decision, "future_row_knowledge")
        require(available == row_retrieved, "current_row_clock_mismatch")
        if origin is not None:
            require(clock(origin) == row_retrieved <= retrieved, "retained_source_clock")
        else:
            require(row_retrieved == retrieved, "current_source_clock")
        require(observed <= row_retrieved.date().isoformat(), "observation_after_source_retrieval")
        if observed <= through:
            selected.append({"date": pd.Timestamp(observed), "value": float(value),
                             "source_available_at": available_raw,
                             "source_retrieved_at": origin or retrieved_raw,
                             "source_evidence": "current_only"})
    require(bool(selected), "empty_observation_prefix")
    frame = pd.DataFrame(selected).sort_values("date").reset_index(drop=True)
    evidence = {"input_rows": len(rows), "output_rows": len(frame), "excluded_after_through": len(rows)-len(frame),
                "observation_start": frame["date"].min().date().isoformat(),
                "observation_end": frame["date"].max().date().isoformat(),
                "source_retrieved_at": entry["retrieved_at"], "source_checked_at": entry["checked_at"],
                "source_check_age_seconds": (decision-checked).total_seconds(),
                "observation_freshness_verified": False,
                "observation_freshness_note": "source check age is not the release-calendar freshness of an observation",
                "normalized_sha256": entry["normalized"], "raw_object_sha256s": entry.get("raw_objects", []),
                "retained_source_object_sha256s": entry.get("retained_source_objects", []),
                "retained_from_commit": entry.get("retained_from_commit"),
                "raw_redistribution": entry.get("raw_redistribution", "source_terms_review_required")}
    return frame, evidence


def verify_bundle(output, request_hash):
    manifest_path = output / "current_macro_preparation.json"
    require(manifest_path.is_file() and not manifest_path.is_symlink(), "existing_bundle_incomplete")
    manifest = json.loads(manifest_path.read_text())
    require(manifest.get("schema") == SCHEMA and manifest.get("request_sha256") == request_hash,
            "existing_bundle_request_conflict")
    require(manifest.get("status") == "PREPARED_CURRENT_ONLY_NOT_ACTIVATED" and
            manifest.get("historical_pit_certified") is False and manifest.get("canonical_cache_updated") is False,
            "existing_bundle_authority_conflict")
    rows = manifest.get("series", [])
    require(len(rows) == 6 and {r.get("engine_name") for r in rows} == set(SERIES), "existing_bundle_scope")
    expected_files = {"current_macro_preparation.json"}
    for row in rows:
        expected = "cache_macro/fred_" + row["engine_name"] + "_" + SERIES[row["engine_name"]] + ".parquet"
        require(row.get("path") == expected, "existing_bundle_path")
        path = no_symlinks(output / expected)
        require(path.is_file() and path.stat().st_size == row["bytes"] and file_hash(path) == row["sha256"],
                "existing_bundle_hash")
        expected_files.add(expected)
    require(not any(p.is_symlink() for p in output.rglob("*")), "existing_bundle_symlink")
    require({p.relative_to(output).as_posix() for p in output.rglob("*") if p.is_file()} == expected_files,
            "existing_bundle_inventory")
    return manifest


def prepare(*, lake_root, output_dir, commit_sha256, catalog_sha256,
            execution_receipt_sha256, decision_time_utc, observation_through):
    source, output = no_symlinks(lake_root), no_symlinks(output_dir)
    require(source.is_dir(), "local_mirror_required")
    require(not output.is_relative_to(source) and not source.is_relative_to(output), "source_output_overlap")
    require(not output.is_relative_to(ROOT) or output.is_relative_to(ROOT / "outputs" / "data_refresh_prepare"),
            "active_repository_path_forbidden")
    decision = clock(decision_time_utc)
    require(decision <= datetime.now(timezone.utc), "future_decision")
    require(date.fromisoformat(observation_through).isoformat() == observation_through and
            observation_through <= decision.date().isoformat(), "observation_window")
    require({k: v for k, v in MACRO_FRED_SERIES.items() if v not in SCOPED} == SERIES, "engine_scope_changed")
    catalog_registry = registry()
    registry_hash = digest(encoded(catalog_registry))
    request = {"schema": SCHEMA, "commit_sha256": commit_sha256, "catalog_sha256": catalog_sha256,
               "execution_receipt_sha256": execution_receipt_sha256,
               "decision_time_utc": decision.isoformat(), "observation_through": observation_through,
               "registry_canonical_sha256": registry_hash, "builder_sha256": file_hash(__file__)}
    request_hash = digest(encoded(request))
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".macro-prepare-", dir=output.parent) as temporary:
        temporary = Path(temporary)
        lake = pinned_lake(LocalTransport(source), temporary / "reader", commit_sha256=commit_sha256,
                           catalog_sha256=catalog_sha256, execution_receipt_sha256=execution_receipt_sha256)
        receipt = lake.verified_execution()
        require(receipt.get("study_recomputed_from_drive") is True, "source_study_readback_unverified")
        require(lake.catalog["config"].get("registry_sha256") == registry_hash, "source_registry_mismatch")
        specs = {row["id"]: row for row in catalog_registry["series"]}
        keys = ["current/" + series for series in SERIES.values()]
        require(all(key in lake.catalog["datasets"] for key in keys), "dataset_missing")
        consumption = history.materialization_clock(lake, keys, observation_through, decision_time_utc)
        stage = temporary / "bundle"
        (stage / "cache_macro").mkdir(parents=True)
        series_rows = []
        for name, series in SERIES.items():
            key = "current/" + series
            frame, evidence = current_frame(key, lake.catalog["datasets"][key], lake.get_records(key),
                                            specs[series], observation_through, decision)
            relative = "cache_macro/fred_" + name + "_" + series + ".parquet"
            path = stage / relative
            frame.to_parquet(path, index=False)
            pd.testing.assert_frame_equal(pd.read_parquet(path), frame, check_exact=True)
            series_rows.append({**evidence, "engine_name": name, "series_id": series, "lake_key": key,
                                "unit": specs[series]["unit"], "frequency": specs[series]["frequency"],
                                "path": relative, "bytes": path.stat().st_size, "sha256": file_hash(path),
                                "file_readback_verified": True})
        manifest = {**request, "request_sha256": request_hash, "status": "PREPARED_CURRENT_ONLY_NOT_ACTIVATED",
                    "source_quality_status": receipt["quality_status"], "source_generation": lake.catalog["generation"],
                    "consumption_clock": consumption, "series": series_rows, "series_count": 6,
                    "provider_requests": 0, "remote_write_performed": False, "remote_readback_verified": False,
                    "current_only": True, "historical_pit_certified": False, "eligible_for_selector": False,
                    "production_mutation_allowed": False, "canonical_cache_updated": False,
                    "consumer_ack": {"status": "NOT_VERIFIED", "scope": "downstream_runtime"},
                    "unconnected_consumers": ["historical_cash_carry", "sp500_benchmark_alias", "A4_native", "historical_fullrun"]}
        (stage / "current_macro_preparation.json").write_bytes(encoded(manifest))
        verify_bundle(stage, request_hash)
        if output.exists():
            old = verify_bundle(output, request_hash)
            require(old == manifest, "existing_bundle_content_conflict")
            return old
        stage.rename(output)
    return verify_bundle(output, request_hash)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("lake-root", "output-dir", "commit-sha256", "catalog-sha256", "execution-receipt-sha256",
                 "decision-time-utc", "observation-through"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    try:
        result = prepare(**vars(args))
    except (OSError, ValueError, KeyError, TypeError, AssertionError):
        print(json.dumps({"status": "BLOCKED_CURRENT_MACRO_PREPARATION", "current_only": True,
                          "historical_pit_certified": False, "canonical_cache_updated": False}))
        return 2
    print(json.dumps({"status": result["status"], "series_count": result["series_count"],
                      "request_sha256": result["request_sha256"], "canonical_cache_updated": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
