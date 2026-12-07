#!/usr/bin/env python3
"""Prepare bounded filing metadata from retained SEC JSON, without fetching.

This adapter reuses the submissions parser/output format. Explicit CIKs, a
closed date window and positive file limits prevent an implicit full-universe
run. Outputs never establish current-source checks or an earnings release time.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
import sys
import tempfile

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import run_sec_submissions_collector as collector
from tools.research_data_access import clock

SCHEMA = "sec-cached-event-preparation-v1"
MAX_FILE_BYTES = 32 * 1024 * 1024


class PreparationError(ValueError):
    pass


def require(ok, code):
    if not ok:
        raise PreparationError(code)


def resolved(path):
    path = Path(path).absolute()
    require(not any(p.is_symlink() for p in (path, *path.parents)), "symlink_path")
    return path.resolve()


def source_payload(path, root, cik, checks):
    path = resolved(path)
    require(path.is_file() and path.is_relative_to(root), "required_cache_missing")
    size = path.stat().st_size
    require(0 < size <= MAX_FILE_BYTES, "cache_byte_limit")
    raw_hash = collector.file_hash(path)
    payload = json.loads(path.read_bytes())
    require(isinstance(payload, dict), "cache_object_required")
    require(collector.file_hash(path) == raw_hash and path.stat().st_size == size, "cache_changed_during_read")
    checks.append({"path": path.relative_to(root).as_posix(), "bytes": size, "raw_sha256": raw_hash,
                   "payload_sha256": collector.content_hash(payload), "cik10": cik,
                   "status": "CACHED_NOT_CHECKED", "checked_at": None})
    return payload


def identities(values):
    require(isinstance(values, list) and values, "explicit_ciks_required")
    result = []
    for value in values:
        require(isinstance(value, str), "invalid_cik_scope")
        label, sep, raw = value.partition(":")
        if not sep:
            raw, label = label, "CIK" + label.zfill(10)
        require(bool(re.fullmatch(r"[A-Za-z0-9_.-]+", label)) and bool(re.fullmatch(r"[0-9]{1,10}", raw)) and
                int(raw) > 0, "invalid_cik_scope")
        result.append({"ticker": label.upper(), "cik10": raw.zfill(10)})
    require(len({r["cik10"] for r in result}) == len(result) and len({r["ticker"] for r in result}) == len(result),
            "duplicate_cik_scope")
    return result


def verify_output(output):
    output = resolved(output)
    manifest_path = resolved(output / "cached_preparation.json")
    require(manifest_path.is_file(), "prepared_manifest_required")
    manifest = json.loads(manifest_path.read_bytes())
    require(manifest.get("schema") == SCHEMA and manifest.get("status") == "PREPARED_BOUNDED_CACHED_NOT_CURRENT" and
            all(manifest.get(k) is False for k in ("current_eligible", "historical_pit_certified", "production_activation_allowed",
                                                   "event_actual_refresh_gate_resolved", "canonical_cache_updated")),
            "prepared_authority")
    expected = {"sec_filings_index.parquet", "sec_filings_index.csv", "sec_filings_index_summary.json"}
    files = manifest.get("output_sha256")
    require(isinstance(files, dict) and set(files) == expected, "prepared_inventory")
    for name, digest in files.items():
        path = resolved(output / name)
        require(path.is_file() and collector.file_hash(path) == digest, "prepared_hash")
    require(not any(p.is_symlink() for p in output.rglob("*")) and
            {p.relative_to(output).as_posix() for p in output.rglob("*") if p.is_file()} == expected | {"cached_preparation.json"},
            "prepared_inventory")
    summary = json.loads((output / "sec_filings_index_summary.json").read_bytes())
    require(summary.get("last_successful_source_check") is None and
            summary.get("status") == "SOURCE_CHECK_INCOMPLETE" and summary["source_coverage"]["complete"] is False,
            "cached_check_cannot_be_current")
    return manifest


def prepare(*, raw_dir, output_dir, ciks, history_start, history_end, decision_time_utc,
            max_ciks, max_submission_files, include_older_submissions=False):
    roster = identities(ciks)
    require(type(max_ciks) is int and max_ciks > 0 and len(roster) <= max_ciks and
            type(max_submission_files) is int and max_submission_files > 0, "positive_scope_limits_required")
    decision = clock(decision_time_utc)
    require(decision <= datetime.now(timezone.utc), "future_decision")
    start, end = date.fromisoformat(history_start), date.fromisoformat(history_end)
    require(start.isoformat() == history_start and end.isoformat() == history_end and start <= end <= decision.date(),
            "closed_history_window_required")
    source, output = resolved(raw_dir), resolved(output_dir)
    require(source.is_dir(), "cache_root_missing")
    require(not output.exists(), "output_generation_already_exists")
    require(not output.is_relative_to(source) and not source.is_relative_to(output), "source_output_overlap")
    require(not output.is_relative_to(ROOT) or output.is_relative_to(ROOT / "outputs/data_refresh_prepare"),
            "active_repository_path_forbidden")
    frames, checks, archives = [], [], []
    for row in roster:
        cik, label = row["cik10"], row["ticker"]
        payload = source_payload(source / "submissions" / f"CIK{cik}.json", source, cik, checks)
        collector.validate_submissions(payload, cik)
        require("cik" in payload and collector.cik10(payload["cik"]) == cik, "cached_recent_cik_required")
        frames.append(collector.filings_from_submissions(label, cik, payload,
                                                       source="sec_submissions_recent_cached"))
        listed = collector.older_submission_file_names(payload)
        original_files = payload["filings"].get("files", [])
        require(isinstance(original_files, list) and len(original_files) == len(listed), "archive_list_schema")
        require(len(listed) == len(set(listed)) and all(re.fullmatch(r"CIK" + cik + r"-submissions-[0-9]+\.json", name)
                                                     for name in listed), "archive_identity")
        selected = listed[:max_submission_files] if include_older_submissions else []
        archives.append({"cik10": cik, "listed": len(listed), "selected": len(selected),
                         "excluded_by_bound_or_mode": len(listed) - len(selected)})
        for name in selected:
            archive = source_payload(source / "submissions" / name, source, cik, checks)
            require("cik" not in archive or collector.cik10(archive["cik"]) == cik, "archive_cik_conflict")
            frames.append(collector.filings_from_submissions(label, cik, archive,
                                                           source="sec_submissions_archive:" + name))
    all_filings = pd.concat(frames, ignore_index=True)
    events = all_filings[all_filings["form_type"].isin({"8-K", "8-K/A"})]
    require(events.empty or events["accession_number"].str.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}").all(),
            "filing_accession_identity")
    accession_key = ["cik10", "accession_number"]
    event_accessions = events[accession_key].drop_duplicates()
    # Compare every form associated with the accessions in scope for publication.
    candidates = all_filings.merge(event_accessions, on=accession_key)
    stable_columns = [c for c in collector.FILING_COLUMNS if c not in {"source"}]
    for _, group in candidates.groupby(accession_key):
        require(len(group[stable_columns].fillna("").drop_duplicates()) == 1, "conflicting_cached_accession")
    combined = events.drop_duplicates(accession_key).copy()
    known = pd.to_datetime(combined["sec_available_at_exact"], format="ISO8601", utc=True, errors="coerce")
    filing_dates = pd.to_datetime(combined["filing_date"], format="%Y-%m-%d", utc=True, errors="coerce")
    selection_clock = known.where(known.notna(), filing_dates)
    start_clock = pd.Timestamp(history_start, tz="UTC")
    end_clock = pd.Timestamp(history_end, tz="UTC") + pd.Timedelta(days=1)
    selected = selection_clock.ge(start_clock) & selection_clock.lt(end_clock) & selection_clock.le(pd.Timestamp(decision))
    frame = combined[selected].copy().reset_index(drop=True)
    for check in checks:
        path = resolved(source / check["path"])
        require(path.is_file() and path.stat().st_size == check["bytes"] and collector.file_hash(path) == check["raw_sha256"],
                "cached_source_changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".sec-events-prepare-", dir=output.parent) as temporary:
        stage = Path(temporary) / "bundle"
        collector.write_outputs(frame, stage, collection_metadata={"source_checks": checks, "cached_only": True})
        pd.testing.assert_frame_equal(pd.read_parquet(stage / "sec_filings_index.parquet"), frame, check_dtype=False)
        summary_path = stage / "sec_filings_index_summary.json"
        summary = json.loads(summary_path.read_bytes())
        summary.update(parquet=str(output / "sec_filings_index.parquet"), csv=str(output / "sec_filings_index.csv"))
        collector.atomic_json(summary_path, summary)
        for check in checks:
            path = resolved(source / check["path"])
            require(path.is_file() and path.stat().st_size == check["bytes"] and collector.file_hash(path) == check["raw_sha256"],
                    "cached_source_changed")
        manifest = {"schema": SCHEMA, "status": "PREPARED_BOUNDED_CACHED_NOT_CURRENT", "roster": roster,
                    "history_start": history_start, "history_end": history_end, "decision_time_utc": decision.isoformat(),
                    "max_ciks": max_ciks, "max_submission_files_per_cik": max_submission_files, "archive_scope": archives,
                    "source_checks": checks, "input_event_rows": len(combined), "selected_event_rows": len(frame),
                    "excluded_outside_window_or_unknown_clock": int((~selected).sum()),
                    "selected_exact_acceptance_rows": int(frame["acceptance_clock_status"].eq("EXACT_AWARE").sum()),
                    "item_2_02_metadata_rows": int(frame["item_2_02_reported_results"].sum()),
                    "output_sha256": {p.name: collector.file_hash(p) for p in stage.iterdir() if p.is_file()},
                    "code_sha256": {"builder": collector.file_hash(Path(__file__)),
                                    "collector": collector.file_hash(Path(collector.__file__)),
                                    "clock_reader": collector.file_hash(ROOT / "tools/research_data_access.py")},
                    "provider_requests": 0, "source_files_mutated": False, "remote_write_performed": False,
                    "current_eligible": False, "historical_pit_certified": False, "production_activation_allowed": False,
                    "event_actual_refresh_gate_resolved": False, "canonical_cache_updated": False,
                    "full_historical_coverage_verified": False, "earnings_announcement_time_verified": False,
                    "runtime_consumer_ack": "NOT_VERIFIED"}
        collector.atomic_json(stage / "cached_preparation.json", manifest)
        verify_output(stage)
        stage.rename(output)
    return verify_output(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("raw-dir", "output-dir", "history-start", "history-end", "decision-time-utc"):
        parser.add_argument("--" + field, required=True)
    parser.add_argument("--cik", dest="ciks", action="append", required=True, help="CIK or label:CIK; repeat for explicit scope")
    parser.add_argument("--max-ciks", type=int, required=True)
    parser.add_argument("--max-submission-files", type=int, required=True)
    parser.add_argument("--include-older-submissions", action="store_true")
    args = parser.parse_args()
    try:
        result = prepare(**vars(args))
    except (ValueError, OSError, KeyError, TypeError, AssertionError) as exc:
        reason = str(exc) if isinstance(exc, PreparationError) else "cached_input_validation_failed"
        print(json.dumps({"status": "BLOCKED_CACHED_SEC_PREPARATION", "blocker": reason, "current_eligible": False}))
        return 2
    print(json.dumps({"status": result["status"], "selected_event_rows": result["selected_event_rows"], "current_eligible": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
