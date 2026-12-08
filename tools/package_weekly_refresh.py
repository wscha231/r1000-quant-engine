#!/usr/bin/env python3
"""Retain weekly research outputs with clock evidence, without Git publication.

This receipt proves which bytes were retained. It does not grant PIT admission,
prove provider-cache freshness, or acknowledge consumption by the engine.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools.verify_run287_artifact_manifest import SCHEMA_VERSION, verify_manifest


def _identity(path: Path) -> dict:
    return {"size_bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def _utc(value, source_timezone: str) -> pd.Timestamp:
    parsed = pd.Timestamp(value)
    if pd.isna(parsed):
        raise ValueError("missing timestamp")
    if parsed.tzinfo is None:
        if source_timezone != "UTC":
            raise ValueError("naive source timestamp requires explicit UTC evidence")
        parsed = parsed.tz_localize("UTC")
    return parsed.tz_convert("UTC")


def _clock_range(values, *, source_timezone: str, role: str) -> tuple[dict, list]:
    present = [v for v in values if pd.notna(v) and str(v).strip()]
    parsed = []
    for value in present:
        try:
            parsed.append(_utc(value, source_timezone))
        except (ValueError, TypeError, OverflowError):
            pass
    return ({"clock_role": role, "nonempty_count": len(present),
             "valid_count": len(parsed), "invalid_count": len(present) - len(parsed),
             "min": min(parsed).isoformat() if parsed else None,
             "max": max(parsed).isoformat() if parsed else None}, parsed)


def package_weekly_refresh(*, features: Path, theme: Path, output: Path,
                           started_at: str, source_commit: str, source_run_id: str,
                           repository: str, run_attempt: str = "1",
                           finnhub_status: str = "missing", theme_status: str = "missing",
                           source_timezone: str = "unknown", generated_at=None) -> dict:
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError("weekly staging directory must be empty")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".weekly-refresh-", dir=output.parent) as temporary:
        stage = Path(temporary) / "bundle"
        stage.mkdir()
        result = _stage_weekly_refresh(
            features=features, theme=theme, output=stage, started_at=started_at,
            source_commit=source_commit, source_run_id=source_run_id, repository=repository,
            run_attempt=run_attempt, finnhub_status=finnhub_status, theme_status=theme_status,
            source_timezone=source_timezone, generated_at=generated_at,
        )
        verification = result["verification"]
        if verification["trusted"]:
            if output.exists():
                output.rmdir()
            stage.rename(output)
            verification["root"] = str(output.resolve())
            verification["manifest"] = str((output / "manifest.json").resolve())
        return result


def _stage_weekly_refresh(*, features: Path, theme: Path, output: Path,
                          started_at: str, source_commit: str, source_run_id: str,
                          repository: str, run_attempt: str, finnhub_status: str,
                          theme_status: str, source_timezone: str, generated_at) -> dict:
    generated = _utc(generated_at or datetime.now(timezone.utc), "UTC")
    blockers = []
    try:
        started = _utc(started_at, "unknown")
        if started > generated:
            raise ValueError("start is after generation")
    except (ValueError, TypeError, OverflowError):
        started = None
        blockers.append("INVALID_COLLECTION_START")
    for name, status in (("FINNHUB", finnhub_status), ("THEME", theme_status)):
        if str(status) != "0":
            blockers.append(f"{name}_COLLECTION_FAILED_OR_MISSING")
    if not all((source_commit, source_run_id, repository, run_attempt)):
        blockers.append("MISSING_RUN_IDENTITY")

    payloads = {}
    for name, source, relative in (("finnhub", features, "finnhub/r1000_features.parquet"),
                                    ("theme", theme, "theme_discovery/latest.json")):
        destination = output / relative
        try:
            if not source.is_file() or source.stat().st_size == 0:
                raise ValueError("missing or empty payload")
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
            payloads[name] = {"source_path": str(source), "artifact_path": relative,
                              **_identity(destination)}
        except (OSError, ValueError):
            blockers.append(f"{name.upper()}_PAYLOAD_MISSING_OR_UNREADABLE")

    finnhub = {}
    if "finnhub" in payloads:
        try:
            frame = pd.read_parquet(output / payloads["finnhub"]["artifact_path"])
            if frame.empty or not {"ticker", "collected_at"}.issubset(frame.columns):
                raise ValueError("empty payload or missing required columns")
            tickers = frame["ticker"].fillna("").astype(str).str.strip()
            errors = frame.get("_error", pd.Series("", index=frame.index)).fillna("").astype(str)
            clock_columns = {"fh_rec_latest_period", "fh_mspr_latest_period", "fh_next_earnings_date",
                             "fh_next_earnings_hour", "fh_days_to_next_earnings"}
            feature_columns = [c for c in frame.columns if str(c).startswith("fh_") and c not in clock_columns]
            feature_values = frame[feature_columns].replace(r"^\s*$", pd.NA, regex=True)
            usable = int(feature_values.notna().any(axis=1).sum()) if feature_columns else 0
            collected, times = _clock_range(frame["collected_at"], source_timezone=source_timezone,
                                             role="collection_time_not_observation_time")
            finnhub = {"rows": len(frame), "unique_tickers": int(tickers.nunique()),
                       "error_rows": int(errors.str.strip().ne("").sum()),
                       "rows_with_feature_values": usable, "collected_at": collected,
                       "observation_periods": {}, "scheduled_events": {}}
            if tickers.eq("").any() or tickers.duplicated().any():
                blockers.append("FINNHUB_TICKER_IDENTITY_INVALID")
            if finnhub["error_rows"] or not usable:
                blockers.append("FINNHUB_ERROR_OR_NO_USABLE_FEATURE_ROWS")
            # A parquet restored by actions/cache can survive the collector's CSV
            # fallback. Require every row's consolidation clock from this attempt.
            if started is None or len(times) != len(frame) or any(t < started or t > generated for t in times):
                blockers.append("FINNHUB_NOT_GENERATED_IN_CURRENT_ATTEMPT")
            for field in ("fh_rec_latest_period", "fh_mspr_latest_period"):
                finnhub["observation_periods"][field], _ = _clock_range(
                    frame.get(field, []), source_timezone="UTC", role="observed_period_not_publication_time")
            finnhub["scheduled_events"]["fh_next_earnings_date"], _ = _clock_range(
                frame.get("fh_next_earnings_date", []), source_timezone="UTC", role="future_expected_event_date")
        except (OSError, ValueError, TypeError, ImportError):
            blockers.append("FINNHUB_PAYLOAD_INVALID")

    theme_summary = {"price_observation_end": None,
                     "price_observation_end_reason": "NOT_RECORDED_BY_EXISTING_THEME_PAYLOAD"}
    if "theme" in payloads:
        try:
            data = json.loads((output / payloads["theme"]["artifact_path"]).read_text())
            proposals, count = data.get("proposals"), data.get("n_proposals")
            if not isinstance(proposals, list) or type(count) is not int or count != len(proposals):
                raise ValueError("proposal count mismatch")
            timestamp = _utc(data.get("timestamp"), source_timezone)
            theme_summary.update({"timestamp_raw": data["timestamp"], "generated_at": timestamp.isoformat(),
                                  "n_proposals": count})
            if started is None or timestamp < started or timestamp > generated:
                blockers.append("THEME_NOT_GENERATED_IN_CURRENT_ATTEMPT")
        except (OSError, ValueError, TypeError, AttributeError, OverflowError):
            blockers.append("THEME_PAYLOAD_INVALID")

    summary = {"schema_version": "weekly-research-publication-v1",
               "status": "BLOCKED" if blockers else "READY_RESEARCH_ARTIFACT",
               "blockers": sorted(set(blockers)), "repository": repository,
               "source_commit": source_commit, "source_run_id": source_run_id, "run_attempt": run_attempt,
               "generated_at": generated.isoformat(), "collection_started_at": started_at,
               "source_timezone_evidence": source_timezone,
               "collector_status": {"finnhub": str(finnhub_status), "theme": str(theme_status)},
               "payloads": payloads, "finnhub": finnhub, "theme": theme_summary,
               "source_cache_freshness": "NOT_VERIFIED", "consumer_ack": "NOT_VERIFIED",
               "pit_admission_allowed": False, "production_mutation_allowed": False}
    (output / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    lines = ["# Weekly research artifact", "", f"Status: {summary['status']}",
             f"Run: {repository}/actions/runs/{source_run_id} (attempt {run_attempt})",
             f"Code: {source_commit}", f"Packaged at: {generated.isoformat()}", "",
             "Collection and generation clocks are not observation or publication clocks.",
             "Provider cache freshness and engine consumption are NOT_VERIFIED.", ""]
    for field, bounds in finnhub.get("observation_periods", {}).items():
        lines.append(f"- {field}: {bounds['min']} .. {bounds['max']} ({bounds['valid_count']} valid)")
    events = finnhub.get("scheduled_events", {}).get("fh_next_earnings_date", {})
    lines += [f"- Expected earnings (future schedule): {events.get('min')} .. {events.get('max')}",
              "- Theme price observation end: unknown (not in upstream payload)",
              f"- Theme proposals: {theme_summary.get('n_proposals')}", "",
              "Blockers: " + (", ".join(summary["blockers"]) or "none")]
    (output / "summary.md").write_text("\n".join(lines) + "\n")
    manifest = {"schema_version": SCHEMA_VERSION, "source_commit": source_commit,
                "source_run_id": source_run_id, "generated_at": generated.isoformat(),
                "retention_policy": "GitHub Actions artifact, 90 days",
                "restore_command": f"gh run download {source_run_id} --repo {repository} --name weekly-data-refresh-{source_run_id}",
                "privacy_safety": "Only existing Finnhub/theme research payloads and summary; no credentials or accounts",
                "files": [{"path": p.relative_to(output).as_posix(), **_identity(p)}
                          for p in sorted(output.rglob("*")) if p.is_file()]}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    verification = verify_manifest(output)
    if not verification["trusted"]:
        summary["status"] = "BLOCKED"
        summary["blockers"] = sorted({*summary["blockers"], "MANIFEST_VERIFICATION_FAILED"})
    # File integrity can pass for a deliberately BLOCKED diagnostic artifact.
    return {"summary": summary, "verification": verification,
            "exit_code": 0 if not blockers and verification["trusted"] else 2}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", type=Path, default=Path("aggressive/state/finnhub/r1000_features.parquet"))
    parser.add_argument("--theme", type=Path, default=Path("aggressive/state/theme_discovery/latest.json"))
    parser.add_argument("--output", type=Path, default=Path("outputs/weekly_data_refresh"))
    parser.add_argument("--started-at", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--source-run-id", required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--run-attempt", default="1")
    parser.add_argument("--finnhub-status", default="missing")
    parser.add_argument("--theme-status", default="missing")
    parser.add_argument("--source-timezone", choices=("unknown", "UTC"), default="unknown")
    parser.add_argument("--github-output", type=Path)
    args = parser.parse_args()
    options = vars(args).copy()
    github_output = options.pop("github_output")
    result = package_weekly_refresh(**options)
    if github_output is not None and result["verification"]["trusted"]:
        with github_output.open("a", encoding="utf-8") as stream:
            stream.write("artifact_verified=true\n")
    print(json.dumps({"status": result["summary"]["status"], "blockers": result["summary"]["blockers"],
                      "verification": result["verification"]}, indent=2))
    return result["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
