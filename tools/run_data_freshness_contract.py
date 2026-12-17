#!/usr/bin/env python3
"""Build the data freshness contract used before operating selection.

The engine intentionally keeps large data outside git. This tool turns the
restored local copy into a machine-readable contract:

* which source was restored;
* how fresh each source is;
* whether operating target books are current enough for recommendations;
* which data snapshot was used by this run.

It is read-only. It never mutates target books, scores, gates, or production
policy. Downstream tools should treat ``selection_allowed=false`` as
DO_NOT_USE for current recommendations, even when research artifacts exist.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parent.parent


DATA_SOURCES: list[dict[str, Any]] = [
    {
        "name": "prices",
        "layer": "prices",
        "provider": "yfinance_cache_reconciled_later",
        "path": "cache_prices/replay_price_cache_manifest.json",
        "alternate_path": "data_raw/free/prices/replay_price_cache_manifest.json",
        "cadence_days": 3,
        "owner_workflow": "free_data_daily_update.yml",
        "hard_required_for_selection": True,
        "latest_key": "end",
    },
    {
        "name": "daily_market_snapshot",
        "layer": "market_snapshot",
        "provider": "price_cache_plus_yfinance_shares",
        "path": "data_pit/free/market_snapshot/latest_manifest.json",
        "alternate_path": "outputs/daily_market_snapshot/summary.json",
        "cadence_days": 3,
        "owner_workflow": "daily_operating_selection_refresh.yml",
        "hard_required_for_selection": False,
        "latest_key": "generated_at_utc",
    },
    {
        "name": "macro",
        "layer": "macro",
        "provider": "FRED_yfinance_market_snapshot",
        "path": "data_pit/macro",
        "alternate_path": "data_raw/free/macro",
        "cadence_days": 3,
        "owner_workflow": "daily_crisis_monitor.yml/free_data_daily_update.yml",
        "hard_required_for_selection": True,
    },
    {
        "name": "sec_companyfacts",
        "layer": "fundamentals",
        "provider": "SEC_companyfacts_bulk",
        "path": "data_raw/free/sec/companyfacts.zip",
        "cadence_days": 7,
        "owner_workflow": "data_readiness_preflight.yml/free_data_daily_update.yml",
        "hard_required_for_selection": False,
    },
    {
        "name": "form4_transactions",
        "layer": "form4",
        "provider": "SEC_EDGAR_Archives",
        "path": "data_pit/sec/form4_transactions.parquet",
        "cadence_days": 5,
        "owner_workflow": "sec_form4_daily_refresh.yml",
        "hard_required_for_selection": False,
    },
    {
        "name": "institutional_13f_holdings",
        "layer": "13f",
        "provider": "SEC_EDGAR_13F",
        "path": "data_pit/sec/institutional_13f_holdings.parquet",
        "cadence_days": 100,
        "owner_workflow": "sec_13f_quarterly_refresh.yml",
        "hard_required_for_selection": False,
    },
    {
        "name": "etf_holdings",
        "layer": "etf",
        "provider": "ETF_provider_plus_SEC_NPORT",
        "path": "data_pit/etf_holdings/etf_holdings.parquet",
        "cadence_days": 40,
        "owner_workflow": "etf_holdings_monthly_refresh.yml",
        "hard_required_for_selection": False,
    },
    {
        "name": "free_data_manifest",
        "layer": "manifest",
        "provider": "internal_manifest",
        "path": "manifests/free_data/latest_manifest.json",
        "cadence_days": 3,
        "owner_workflow": "free_data_daily_update.yml",
        "hard_required_for_selection": False,
        "latest_key": "generated_at_utc",
    },
]

COVERAGE_KEYS = {
    "etf": "coverage_etf_ratio",
    "sec_v1_evidence": "coverage_ratio",
    "13f": "coverage_13f_ratio",
    "smart_money": "coverage_smart_money_ratio",
    "top_manager": "coverage_top_manager_ratio",
}

COVERAGE_FLOORS = {
    "etf": 0.30,
    "sec_v1_evidence": 0.20,
    "13f": 0.50,
    "smart_money": 0.50,
    "top_manager": 0.05,
}

CORE_CANDIDATE_REQUIRED_COLUMNS = (
    "ticker",
    "px",
    "score_total",
    "mom_1m",
    "mom_3m",
    "mom_6m",
    "mom_12m",
    "relative_strength_composite",
    "valuation_price_cutoff_date",
    "feature_available_from",
)
CORE_CANDIDATE_NUMERIC_COLUMNS = {
    "px",
    "score_total",
    "mom_1m",
    "mom_3m",
    "mom_6m",
    "mom_12m",
    "relative_strength_composite",
}
CORE_CANDIDATE_DATETIME_COLUMNS = {
    "valuation_price_cutoff_date",
    "feature_available_from",
}
CORE_CANDIDATE_CASH_TICKERS = {"CASH", "__CASH__", "USD", "BIL", "SHV", "SGOV"}
CORE_CANDIDATE_INVALID_TICKERS = {
    "",
    "N/A",
    "NA",
    "NAN",
    "NONE",
    "NULL",
    "UNKNOWN",
}


def repo_path(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else REPO_ROOT / path


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def parse_dt(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        out = datetime.fromisoformat(text[:10] if len(text) == 10 else text)
    except ValueError:
        return None
    if out.tzinfo is None:
        out = out.replace(tzinfo=timezone.utc)
    return out.astimezone(timezone.utc)


def parse_date(value: Any) -> date | None:
    dt = parse_dt(value)
    return dt.date() if dt else None


def days_old(value: Any, *, today: date | None = None) -> float | None:
    dt = parse_date(value)
    if dt is None:
        return None
    today = today or now_utc().date()
    return float((today - dt).days)


def sha256_file(path: Path, *, max_bytes: int | None = 50_000_000) -> str:
    if (
        not path.exists()
        or not path.is_file()
        or (max_bytes is not None and path.stat().st_size > max_bytes)
    ):
        return ""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def path_stats(
    path: Path,
    *,
    hash_max_bytes: int | None = 50_000_000,
) -> dict[str, Any]:
    if not path.exists():
        return {"exists": False, "path": str(path)}
    if path.is_dir():
        files = [p for p in path.rglob("*") if p.is_file()]
        latest_mtime = max((p.stat().st_mtime for p in files), default=None)
        return {
            "exists": True,
            "path": str(path),
            "kind": "dir",
            "file_count": len(files),
            "bytes": int(sum(p.stat().st_size for p in files)),
            "modified_utc": datetime.fromtimestamp(latest_mtime, tz=timezone.utc).isoformat()
            if latest_mtime
            else "",
        }
    stat = path.stat()
    return {
        "exists": True,
        "path": str(path),
        "kind": "file",
        "bytes": int(stat.st_size),
        "modified_utc": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
        "sha256": sha256_file(path, max_bytes=hash_max_bytes),
    }


def csv_summary(path: Path, date_cols: tuple[str, ...] = ("rebalance_date", "date")) -> dict[str, Any]:
    if not path.exists():
        return {"exists": False, "path": str(path), "rows": 0}
    rows = 0
    tickers: set[str] = set()
    dates: list[date] = []
    with path.open("r", encoding="utf-8", errors="ignore", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames or []
        for row in reader:
            rows += 1
            ticker = str(row.get("ticker") or "").strip().upper()
            if ticker and ticker not in {"CASH", "__CASH__"}:
                tickers.add(ticker)
            for col in date_cols:
                if col in fields:
                    dt = parse_date(row.get(col))
                    if dt:
                        dates.append(dt)
                    break
    return {
        "exists": True,
        "path": str(path),
        "rows": rows,
        "ticker_count": len(tickers),
        "min_date": min(dates).isoformat() if dates else "",
        "max_date": max(dates).isoformat() if dates else "",
    }


def select_existing_path(primary: str, alternate: str = "", alternate_paths: list[str] | None = None) -> Path:
    p = repo_path(primary)
    if p.exists():
        return p
    candidates = list(alternate_paths or [])
    if alternate:
        candidates.append(alternate)
    for candidate in candidates:
        alt = repo_path(candidate)
        if alt.exists():
            return alt
    return p


def directory_manifest_watermark(path: Path) -> tuple[str, str, str]:
    for name in ("latest_manifest.json", "manifest.json", "summary.json", "latest.json"):
        candidate = path / name
        payload = read_json(candidate)
        if not payload:
            continue
        for key in (
            "latest_asof",
            "asof_date",
            "latest_observable_close_date",
            "effective_latest_target_date",
            "generated_at_utc",
            "end",
            "date",
        ):
            value = str(payload.get(key) or "")
            if value:
                return value, str(candidate), key
    return "", "", ""


def source_watermark(spec: dict[str, Any], today: date) -> dict[str, Any]:
    path = select_existing_path(
        str(spec["path"]),
        str(spec.get("alternate_path") or ""),
        list(spec.get("alternate_paths") or []),
    )
    stats = path_stats(path)
    latest_value = ""
    freshness_basis = ""
    manifest_payload: dict[str, Any] = {}
    if path.is_file() and path.suffix.lower() == ".json":
        manifest_payload = read_json(path)
        latest_key = str(spec.get("latest_key") or "")
        if latest_key:
            latest_value = str(manifest_payload.get(latest_key) or "")
            if latest_value:
                freshness_basis = f"manifest:{latest_key}"
    if path.is_dir():
        latest_value, manifest_path, manifest_key = directory_manifest_watermark(path)
        if latest_value:
            freshness_basis = f"manifest:{manifest_key}"
            stats["freshness_manifest_path"] = manifest_path
    if not latest_value:
        latest_value = str(stats.get("modified_utc") or "")
        if latest_value:
            freshness_basis = "directory_mtime_proxy" if path.is_dir() else "file_mtime"
    age = days_old(latest_value, today=today)
    cadence = int(spec.get("cadence_days") or 0)
    exists = bool(stats.get("exists"))
    hard = bool(spec.get("hard_required_for_selection"))
    status = "ok"
    if not exists:
        status = "missing"
    elif age is None:
        status = "unknown"
    elif cadence > 0 and age > cadence:
        status = "stale"
    return {
        "source_name": spec["name"],
        "layer": spec["layer"],
        "provider": spec["provider"],
        "canonical_path": str(spec["path"]),
        "resolved_path": str(path),
        "owner_workflow": spec["owner_workflow"],
        "cadence_days": cadence,
        "latest_asof": latest_value,
        "freshness_basis": freshness_basis or "missing",
        "age_days": age,
        "status": status,
        "hard_required_for_selection": hard,
        "stats": stats,
    }


def price_common_coverage(
    watermarks: list[dict[str, Any]],
    *,
    today: date,
) -> tuple[dict[str, Any], list[str]]:
    """Report the price manifest's common_coverage_end next to its end.

    ``end`` is the newest bar of any ticker, so one fresh ticker hides every
    stale one. The selection gate keeps judging ``end`` (changing a hard gate
    is an owner decision); this adds the all-ticker view as a warning only.
    """
    item = next((w for w in watermarks if w.get("source_name") == "prices"), None)
    if not item or not str(item.get("resolved_path") or "").endswith(".json"):
        return {}, []
    manifest = read_json(Path(str(item["resolved_path"])))
    if not manifest:
        return {}, []
    cadence = int(item.get("cadence_days") or 0)
    common = manifest.get("common_coverage_end")
    age = days_old(common, today=today) if common else None
    out = {
        "manifest_path": str(item["resolved_path"]),
        "end": manifest.get("end") or "",
        "common_coverage_end": common,
        "common_coverage_age_days": age,
        "cadence_days": cadence,
        "gate_judged_by": "end",
    }
    warnings: list[str] = []
    if "common_coverage_end" not in manifest:
        warnings.append("prices manifest has no common_coverage_end; per-ticker coverage is not visible")
    elif not common:
        warnings.append("prices common_coverage_end is empty: at least one manifest ticker has no cached bars")
    elif age is not None and cadence > 0 and age > cadence:
        warnings.append(
            f"prices common_coverage_end is stale (common_coverage_end={common}, end={manifest.get('end') or ''})"
        )
    return out, warnings


def operating_book_status(latest_run: Path, require_current: bool) -> tuple[dict[str, Any], list[str], list[str]]:
    blockers: list[str] = []
    warnings: list[str] = []
    summary_path = latest_run / "reports" / "operating_target_books_summary.json"
    payload = read_json(summary_path)
    books = []
    if payload:
        books = list(payload.get("books") or [])
        if payload.get("status") == "blocked":
            blockers.append(str(payload.get("blocked_reason") or "operating target book builder reported blocked"))
        if require_current:
            for row in books:
                if not bool(row.get("operating_book_current")):
                    blockers.append(f"{row.get('portfolio')}: operating target book is not current")
    else:
        warnings.append("operating_target_books_summary.json is missing")

    fallback_books = {
        "main": csv_summary(latest_run / "reports" / "operating_main_target_book.csv"),
        "concentrated": csv_summary(latest_run / "reports" / "operating_concentrated_target_book.csv"),
    }
    if require_current and not payload:
        for name, item in fallback_books.items():
            if not item.get("exists"):
                blockers.append(f"{name}: operating target book is missing")
    return {
        "summary_path": str(summary_path),
        "summary_exists": bool(payload),
        "require_current": bool(require_current),
        "builder_status": payload.get("status") if payload else "",
        "books": books,
        "fallback_books": fallback_books,
    }, blockers, warnings


READINESS_GATE_POLICY_REPLAY = "policy_replay"
READINESS_GATE_EXACT_PACKET_PRESELECTION = "exact_packet_preselection"
READINESS_GATE_CHOICES = {
    READINESS_GATE_POLICY_REPLAY,
    READINESS_GATE_EXACT_PACKET_PRESELECTION,
}


def readiness_status(
    latest_run: Path,
    *,
    readiness_gate: str = READINESS_GATE_POLICY_REPLAY,
) -> tuple[dict[str, Any], list[str], list[str]]:
    path = latest_run / "data_readiness" / "summary.json"
    payload = read_json(path)
    blockers: list[str] = []
    warnings: list[str] = []
    if not payload:
        blockers.append("data_readiness/summary.json is missing")
        return {"path": str(path), "exists": False}, blockers, warnings
    blockers.extend(str(item) for item in (payload.get("blockers") or []) if str(item).strip())
    warnings.extend(str(item) for item in (payload.get("warnings") or []) if str(item).strip())
    policy_replay_blockers = [
        str(item)
        for item in (payload.get("policy_replay_blockers") or [])
        if str(item).strip()
    ]
    if readiness_gate == READINESS_GATE_POLICY_REPLAY:
        if not bool(payload.get("ready_for_policy_replay")):
            blockers.append("data_readiness.ready_for_policy_replay is false")
    elif readiness_gate == READINESS_GATE_EXACT_PACKET_PRESELECTION:
        if not bool(payload.get("ready_for_fullrun")):
            blockers.append("data_readiness.ready_for_fullrun is false")
        if not bool(payload.get("ready_for_policy_replay")):
            warnings.append(
                "policy replay readiness is deferred to the attempt-specific "
                "exact-packet universe, PIT, and source/hash gates"
            )
    else:
        blockers.append(f"unsupported readiness gate: {readiness_gate}")
    future_rows = int(
        ((payload.get("feature_source_coverage") or {}).get("overall") or {}).get("pit_future_available_from_rows")
        or 0
    )
    if future_rows:
        blockers.append(f"feature_source_coverage has {future_rows} future available_from row(s)")
    return {
        "path": str(path),
        "exists": True,
        "status": payload.get("status"),
        "ready_for_fullrun": bool(payload.get("ready_for_fullrun")),
        "ready_for_policy_replay": bool(payload.get("ready_for_policy_replay")),
        "readiness_gate": readiness_gate,
        "policy_replay_blockers": policy_replay_blockers,
        "policy_replay_validation_deferred": bool(
            readiness_gate == READINESS_GATE_EXACT_PACKET_PRESELECTION
            and not bool(payload.get("ready_for_policy_replay"))
        ),
        "latest_target_date": payload.get("latest_target_date"),
        "latest_observable_close_date": payload.get("latest_observable_close_date"),
        "effective_latest_target_date": payload.get("effective_latest_target_date"),
        "pit_future_available_from_rows": future_rows,
    }, blockers, warnings


def coverage_status(latest_run: Path, required_layers: set[str], warn_layers: set[str]) -> tuple[dict[str, Any], list[str], list[str]]:
    path = latest_run / "sec_enriched_candidate_replay" / "summary.json"
    payload = read_json(path)
    blockers: list[str] = []
    warnings: list[str] = []
    layers: list[dict[str, Any]] = []
    if not payload:
        warnings.append("sec_enriched_candidate_replay/summary.json is missing; evidence is not proven materialized")
        return {"path": str(path), "exists": False, "layers": layers}, blockers, warnings
    for layer, key in COVERAGE_KEYS.items():
        raw = payload.get(key)
        try:
            value = float(raw) if raw is not None else None
        except (TypeError, ValueError):
            value = None
        floor = float(COVERAGE_FLOORS[layer])
        ok = value is not None and value >= floor
        severity = "required" if layer in required_layers else "warn"
        status = "ok" if ok else ("FAIL" if severity == "required" else "WARN")
        item = {
            "layer": layer,
            "source_key": key,
            "coverage": value,
            "floor": floor,
            "status": status,
            "severity": severity,
            "present": key in payload,
        }
        layers.append(item)
        if not ok:
            message = f"{layer} coverage {value} < floor {floor}"
            if layer in required_layers and layer not in warn_layers:
                blockers.append(message)
            else:
                warnings.append(message)
    return {
        "path": str(path),
        "exists": True,
        "status": payload.get("status"),
        "row_count": payload.get("row_count"),
        "production_activation_allowed": bool(payload.get("production_activation_allowed", False)),
        "layers": layers,
    }, blockers, warnings


def _core_value_is_valid(column: str, value: Any) -> bool:
    text = str(value or "").strip()
    if not text:
        return False
    if column == "ticker":
        return text.upper() not in CORE_CANDIDATE_INVALID_TICKERS
    if column in CORE_CANDIDATE_NUMERIC_COLUMNS:
        try:
            numeric = float(text)
            return math.isfinite(numeric) and (column != "px" or numeric > 0.0)
        except (TypeError, ValueError):
            return False
    if column in CORE_CANDIDATE_DATETIME_COLUMNS:
        return parse_dt(text) is not None
    return True


def core_candidate_ticker_set_sha256(tickers: list[str] | tuple[str, ...] | set[str]) -> str:
    normalized = sorted(
        {
            str(value or "").strip().upper()
            for value in tickers
            if str(value or "").strip().upper() not in CORE_CANDIDATE_CASH_TICKERS
        }
    )
    payload = ("\n".join(normalized) + ("\n" if normalized else "")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def core_candidate_coverage_semantic_view(
    payload: dict[str, Any] | None,
) -> dict[str, Any]:
    """Return the portable coverage contract, excluding location-only metadata."""
    return {
        key: value
        for key, value in dict(payload or {}).items()
        if key != "path"
    }


def core_candidate_coverage_for_path(
    path: Path,
    *,
    minimum_ratio: float,
    expected_row_count: int | None = None,
    expected_valuation_date: str = "",
    decision_time_utc: str = "",
    expected_ticker_set_sha256: str = "",
) -> tuple[dict[str, Any], list[str]]:
    required = minimum_ratio > 0.0
    expected_date = parse_date(expected_valuation_date)
    decision_time = parse_dt(decision_time_utc)
    result: dict[str, Any] = {
        "schema_version": "run287-core-candidate-coverage-v1",
        "path": str(path),
        "coverage_semantics": (
            "complete finite core candidate data fields over the declared "
            "expected candidate universe; ranking eligibility flags are "
            "validated by the exact-packet selector, not counted as data coverage"
        ),
        "required_for_target_mutation": required,
        "minimum_coverage_ratio": float(minimum_ratio),
        "expected_row_count": (
            int(expected_row_count) if expected_row_count is not None else None
        ),
        "expected_valuation_date": (
            expected_date.isoformat() if expected_date is not None else ""
        ),
        "decision_time_utc": (
            decision_time.isoformat() if decision_time is not None else ""
        ),
        "expected_ticker_set_sha256": str(expected_ticker_set_sha256 or "").lower(),
        "ticker_set_sha256": "",
        "ticker_set_matches_expected": None,
        "source_sha256": "",
        "source_bytes": 0,
        "required_columns": list(CORE_CANDIDATE_REQUIRED_COLUMNS),
        "exists": path.is_file(),
        "row_count": 0,
        "coverage_denominator_count": 0,
        "missing_expected_row_count": 0,
        "unexpected_row_count": 0,
        "complete_row_count": 0,
        "invalid_row_count": 0,
        "coverage_ratio": 0.0,
        "missing_columns": list(CORE_CANDIDATE_REQUIRED_COLUMNS),
        "invalid_by_column": {},
        "hard_integrity_invalid_by_column": {},
        "duplicate_ticker_count": 0,
        "invalid_examples": [],
        "passed": False,
    }
    blockers: list[str] = []
    if expected_row_count is not None and expected_row_count <= 0:
        blockers.append("core candidate expected row count must be positive")
    if expected_valuation_date and expected_date is None:
        blockers.append("core candidate expected valuation date is invalid")
    if decision_time_utc and decision_time is None:
        blockers.append("core candidate decision time is invalid")
    expected_ticker_hash = str(expected_ticker_set_sha256 or "").lower()
    if expected_ticker_hash and (
        len(expected_ticker_hash) != 64
        or any(character not in "0123456789abcdef" for character in expected_ticker_hash)
    ):
        blockers.append("core candidate expected ticker-set SHA-256 is invalid")
    if not path.is_file():
        if required:
            blockers.append("core candidate coverage source scored_latest.csv is missing")
        return result, blockers

    source_before = path_stats(path, hash_max_bytes=None)
    result["source_sha256"] = str(source_before.get("sha256") or "")
    result["source_bytes"] = int(source_before.get("bytes") or 0)
    invalid_by_column = {column: 0 for column in CORE_CANDIDATE_REQUIRED_COLUMNS}
    invalid_examples: list[dict[str, Any]] = []
    seen_tickers: set[str] = set()
    duplicate_tickers: set[str] = set()
    row_count = 0
    complete_count = 0
    with path.open("r", encoding="utf-8-sig", errors="strict", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = set(reader.fieldnames or [])
        missing_columns = [
            column for column in CORE_CANDIDATE_REQUIRED_COLUMNS if column not in fields
        ]
        result["missing_columns"] = missing_columns
        for row_number, row in enumerate(reader, start=2):
            ticker = str(row.get("ticker") or "").strip().upper()
            if ticker in CORE_CANDIDATE_CASH_TICKERS:
                continue
            row_count += 1
            if ticker:
                if ticker in seen_tickers:
                    duplicate_tickers.add(ticker)
                seen_tickers.add(ticker)
            invalid_fields = [
                column
                for column in CORE_CANDIDATE_REQUIRED_COLUMNS
                if column in fields and not _core_value_is_valid(column, row.get(column))
            ]
            if (
                "valuation_price_cutoff_date" in fields
                and expected_date is not None
                and parse_date(row.get("valuation_price_cutoff_date"))
                != expected_date
            ):
                invalid_fields.append("valuation_price_cutoff_date")
            if "feature_available_from" in fields and decision_time is not None:
                available_from = parse_dt(row.get("feature_available_from"))
                if available_from is None or available_from > decision_time:
                    invalid_fields.append("feature_available_from")
            invalid_fields.extend(missing_columns)
            invalid_fields = sorted(set(invalid_fields))
            if invalid_fields:
                for column in invalid_fields:
                    invalid_by_column[column] += 1
                if len(invalid_examples) < 10:
                    invalid_examples.append(
                        {
                            "row_number": row_number,
                            "ticker": ticker,
                            "invalid_fields": invalid_fields,
                        }
                    )
            else:
                complete_count += 1

    source_after = path_stats(path, hash_max_bytes=None)
    if (
        source_after.get("sha256") != source_before.get("sha256")
        or source_after.get("bytes") != source_before.get("bytes")
    ):
        blockers.append("core candidate coverage source changed while being validated")
    result["source_sha256"] = str(source_after.get("sha256") or "")
    result["source_bytes"] = int(source_after.get("bytes") or 0)
    ticker_set_sha256 = core_candidate_ticker_set_sha256(seen_tickers)
    ticker_set_matches_expected = (
        ticker_set_sha256 == expected_ticker_hash if expected_ticker_hash else None
    )
    denominator = (
        int(expected_row_count)
        if expected_row_count is not None and expected_row_count > 0
        else row_count
    )
    missing_expected = max(denominator - row_count, 0)
    unexpected_rows = max(row_count - denominator, 0)
    ratio = float(complete_count / denominator) if denominator else 0.0
    result.update(
        {
            "row_count": int(row_count),
            "coverage_denominator_count": int(denominator),
            "missing_expected_row_count": int(missing_expected),
            "unexpected_row_count": int(unexpected_rows),
            "complete_row_count": int(complete_count),
            "invalid_row_count": int(row_count - complete_count),
            "coverage_ratio": ratio,
            "invalid_by_column": {
                column: int(count)
                for column, count in invalid_by_column.items()
                if count
            },
            "duplicate_ticker_count": int(len(duplicate_tickers)),
            "duplicate_ticker_examples": sorted(duplicate_tickers)[:10],
            "ticker_set_sha256": ticker_set_sha256,
            "ticker_set_matches_expected": ticker_set_matches_expected,
            "invalid_examples": invalid_examples,
        }
    )
    hard_integrity_counts = {
        column: int(invalid_by_column.get(column) or 0)
        for column in (
            "ticker",
            "px",
            "valuation_price_cutoff_date",
            "feature_available_from",
        )
        if int(invalid_by_column.get(column) or 0) > 0
    }
    result["hard_integrity_invalid_by_column"] = hard_integrity_counts
    if required:
        for column, count in hard_integrity_counts.items():
            blockers.append(
                f"core candidate hard integrity violation in {column}: {count} row(s)"
            )
    result["passed"] = bool(
        row_count > 0
        and not result["missing_columns"]
        and ratio >= minimum_ratio
        and not duplicate_tickers
        and unexpected_rows == 0
        and not hard_integrity_counts
        and ticker_set_matches_expected is not False
        and not blockers
    )
    if required:
        if row_count <= 0:
            blockers.append("core candidate coverage has no non-cash rows")
        if result["missing_columns"]:
            blockers.append(
                "core candidate coverage is missing required columns: "
                + ",".join(result["missing_columns"])
            )
        if ratio < minimum_ratio:
            blockers.append(
                f"core candidate coverage {ratio:.6f} < required {minimum_ratio:.6f}"
            )
        if duplicate_tickers:
            blockers.append(
                f"core candidate coverage has {len(duplicate_tickers)} duplicate ticker(s)"
            )
        if unexpected_rows:
            blockers.append(
                f"core candidate coverage has {unexpected_rows} row(s) above the expected universe"
            )
        if ticker_set_matches_expected is False:
            blockers.append("core candidate ticker set does not match the expected universe")
    result["passed"] = bool(result["passed"] and not blockers)
    return result, blockers


def core_candidate_coverage_status(
    latest_run: Path,
    *,
    minimum_ratio: float,
) -> tuple[dict[str, Any], list[str]]:
    return core_candidate_coverage_for_path(
        latest_run / "scored_latest.csv",
        minimum_ratio=minimum_ratio,
    )


def build_snapshot_manifest(
    *,
    latest_run: Path,
    price_cache: Path,
    watermarks: list[dict[str, Any]],
    readiness: dict[str, Any],
    operating: dict[str, Any],
    coverage: dict[str, Any],
    core_candidate_coverage: dict[str, Any],
    args: argparse.Namespace,
) -> dict[str, Any]:
    files = [
        latest_run / "scored_latest.csv",
        latest_run / "reports" / "candidate_replay_book.csv",
        latest_run / "sec_enriched_candidate_replay" / "candidate_replay_book_sec_enriched.csv",
        latest_run / "reports" / "operating_main_target_book.csv",
        latest_run / "reports" / "operating_concentrated_target_book.csv",
        price_cache / "replay_price_cache_manifest.json",
    ]
    entries = []
    for path in files:
        # These exact bytes can authorize a paper target proposal. Unlike
        # diagnostic source watermarks, mutation-bound snapshot members must
        # always receive a streaming SHA-256, even when a candidate CSV is
        # larger than the diagnostic 50 MB hashing budget.
        stats = path_stats(path, hash_max_bytes=None)
        entries.append(
            {
                "path": str(path),
                "exists": bool(stats.get("exists")),
                "bytes": stats.get("bytes", 0),
                "sha256": stats.get("sha256", ""),
                "modified_utc": stats.get("modified_utc", ""),
            }
        )
    return {
        "schema_version": "data-snapshot-manifest-v1",
        "generated_at_utc": now_utc().isoformat(),
        "source_run_id": str(args.source_run_id or os.environ.get("GITHUB_RUN_ID") or "local"),
        "source_commit_sha": str(args.source_commit_sha or os.environ.get("GITHUB_SHA") or ""),
        "source_branch": str(args.source_branch or os.environ.get("GITHUB_REF_NAME") or ""),
        "source_artifact_name": str(args.source_artifact_name or ""),
        "source_context": str(getattr(args, "source_context", "") or ""),
        "readiness_gate": str(
            getattr(args, "readiness_gate", READINESS_GATE_POLICY_REPLAY)
            or READINESS_GATE_POLICY_REPLAY
        ),
        "freshness_contract_non_fatal": bool(getattr(args, "freshness_contract_non_fatal", False)),
        "latest_run": str(latest_run),
        "price_cache": str(price_cache),
        "watermarks": watermarks,
        "readiness": readiness,
        "operating_target_books": operating,
        "evidence_coverage": coverage,
        "core_candidate_coverage": core_candidate_coverage,
        "files": entries,
        "production_mutation_allowed": False,
    }


def render_report(payload: dict[str, Any]) -> str:
    lines = [
        "# Data Freshness Contract",
        "",
        f"- status: `{payload.get('status')}`",
        f"- selection_allowed: `{str(payload.get('selection_allowed')).lower()}`",
        f"- promotion_allowed: `{str(payload.get('promotion_allowed')).lower()}`",
        f"- latest_observable_close_date: `{(payload.get('readiness') or {}).get('latest_observable_close_date') or ''}`",
        f"- effective_latest_target_date: `{(payload.get('readiness') or {}).get('effective_latest_target_date') or ''}`",
        f"- production_mutation_allowed: `{str(payload.get('production_mutation_allowed')).lower()}`",
        f"- core_candidate_coverage_ratio: `{(payload.get('core_candidate_coverage') or {}).get('coverage_ratio')}`",
        f"- core_candidate_coverage_floor: `{(payload.get('core_candidate_coverage') or {}).get('minimum_coverage_ratio')}`",
        f"- core_candidate_coverage_passed: `{str((payload.get('core_candidate_coverage') or {}).get('passed')).lower()}`",
        "",
        "## Blockers",
        "",
    ]
    blockers = payload.get("blockers") or []
    lines.extend([f"- {item}" for item in blockers] or ["- none"])
    lines.extend(["", "## Warnings", ""])
    warnings = payload.get("warnings") or []
    lines.extend([f"- {item}" for item in warnings] or ["- none"])
    lines.extend(
        [
            "",
            "## Watermarks",
            "",
            "| source | status | latest_asof | age_days | cadence_days | owner |",
            "| --- | --- | --- | ---: | ---: | --- |",
        ]
    )
    for item in payload.get("watermarks") or []:
        age = item.get("age_days")
        age_text = "" if age is None else f"{float(age):.1f}"
        lines.append(
            f"| {item.get('source_name')} | {item.get('status')} | {item.get('latest_asof') or ''} | {age_text} | {item.get('cadence_days')} | {item.get('owner_workflow')} |"
        )
    lines.extend(["", "## Evidence Coverage", ""])
    for item in ((payload.get("evidence_coverage") or {}).get("layers") or []):
        lines.append(
            f"- `{item.get('layer')}`: status `{item.get('status')}`, coverage `{item.get('coverage')}`, floor `{item.get('floor')}`"
        )
    lines.append("")
    return "\n".join(lines)


def build_payload(args: argparse.Namespace) -> dict[str, Any]:
    latest_run = repo_path(args.latest_run)
    price_cache = repo_path(args.price_cache)
    output_dir = repo_path(args.output_dir)
    today = parse_date(args.asof_date) or now_utc().date()
    source_specs = [dict(item) for item in DATA_SOURCES]
    for item in source_specs:
        if item["name"] == "prices":
            item["path"] = str(price_cache / "replay_price_cache_manifest.json")
            item["alternate_paths"] = [
                str(latest_run / "manifests" / "replay_price_cache_manifest.json"),
                str(latest_run / "cache_prices" / "replay_price_cache_manifest.json"),
                str(REPO_ROOT / "data_raw" / "free" / "prices" / "replay_price_cache_manifest.json"),
            ]
        if item["name"] == "macro":
            item["alternate_paths"] = [
                str(latest_run / "data_pit" / "macro"),
                str(latest_run / "daily_crisis_monitor" / "daily_features.parquet"),
            ]
        item["cadence_days"] = int(getattr(args, f"max_{item['name']}_stale_days", item["cadence_days"]))

    watermarks = [source_watermark(spec, today=today) for spec in source_specs]
    blockers: list[str] = []
    warnings: list[str] = []
    for item in watermarks:
        if item.get("source_name") == "macro" and item.get("freshness_basis") == "directory_mtime_proxy":
            warnings.append("macro freshness uses directory_mtime_proxy; add a macro latest_manifest.json/asof watermark")
        if item["status"] in {"missing", "stale", "unknown"}:
            msg = f"{item['source_name']} is {item['status']} (latest_asof={item.get('latest_asof') or ''})"
            if item.get("hard_required_for_selection"):
                blockers.append(msg)
            else:
                warnings.append(msg)
    price_coverage, price_warnings = price_common_coverage(watermarks, today=today)
    warnings.extend(price_warnings)

    readiness_gate = str(
        getattr(args, "readiness_gate", READINESS_GATE_POLICY_REPLAY)
        or READINESS_GATE_POLICY_REPLAY
    )
    source_context = str(getattr(args, "source_context", "") or "")
    readiness, r_blockers, r_warnings = readiness_status(
        latest_run,
        readiness_gate=readiness_gate,
    )
    blockers.extend(r_blockers)
    warnings.extend(r_warnings)
    if (
        readiness_gate == READINESS_GATE_EXACT_PACKET_PRESELECTION
        and source_context != "daily_operating_refresh"
    ):
        blockers.append(
            "exact_packet_preselection readiness gate requires "
            "source_context=daily_operating_refresh"
        )

    operating, o_blockers, o_warnings = operating_book_status(
        latest_run,
        require_current=bool(args.require_current_operating_books),
    )
    blockers.extend(o_blockers)
    warnings.extend(o_warnings)

    required_layers = {item.strip() for item in str(args.require_coverage_layers or "").split(",") if item.strip()}
    warn_layers = {item.strip() for item in str(args.warn_only_coverage_layers or "").split(",") if item.strip()}
    coverage, c_blockers, c_warnings = coverage_status(latest_run, required_layers, warn_layers)
    blockers.extend(c_blockers)
    warnings.extend(c_warnings)

    minimum_core_candidate_coverage = float(
        getattr(args, "minimum_core_candidate_coverage", 0.0) or 0.0
    )
    core_candidate_coverage, core_blockers = core_candidate_coverage_status(
        latest_run,
        minimum_ratio=minimum_core_candidate_coverage,
    )
    blockers.extend(core_blockers)

    selection_allowed = not blockers
    promotion_blockers = list(blockers)
    if readiness_gate == READINESS_GATE_EXACT_PACKET_PRESELECTION:
        promotion_blockers.append(
            "exact_packet_preselection is a selection-only gate and is never promotion-ready"
        )
    if not coverage.get("exists"):
        promotion_blockers.append("evidence coverage manifest is missing")
    for layer in (coverage.get("layers") or []):
        if layer.get("status") != "ok":
            promotion_blockers.append(f"{layer.get('layer')} coverage is not promotion-ready")
    promotion_allowed = not promotion_blockers
    status = "pass" if selection_allowed else "blocked"

    snapshot = build_snapshot_manifest(
        latest_run=latest_run,
        price_cache=price_cache,
        watermarks=watermarks,
        readiness=readiness,
        operating=operating,
        coverage=coverage,
        core_candidate_coverage=core_candidate_coverage,
        args=args,
    )
    payload = {
        "schema_version": "data-freshness-contract-v1",
        "generated_at_utc": now_utc().isoformat(),
        "asof_date": today.isoformat(),
        "status": status,
        "selection_allowed": bool(selection_allowed),
        "recommendation_status": "READY_FOR_OPERATING_SELECTION" if selection_allowed else "DO_NOT_USE_REVIEW_REQUIRED",
        "promotion_allowed": bool(promotion_allowed),
        "production_mutation_allowed": False,
        "source_context": source_context,
        "readiness_gate": readiness_gate,
        "freshness_contract_non_fatal": bool(getattr(args, "freshness_contract_non_fatal", False)),
        "source_run_id": str(args.source_run_id or os.environ.get("GITHUB_RUN_ID") or "local"),
        "source_commit_sha": str(args.source_commit_sha or os.environ.get("GITHUB_SHA") or ""),
        "source_branch": str(args.source_branch or os.environ.get("GITHUB_REF_NAME") or ""),
        "source_artifact_name": str(args.source_artifact_name or ""),
        "latest_run": str(latest_run),
        "price_cache": str(price_cache),
        "readiness": readiness,
        "operating_target_books": operating,
        "evidence_coverage": coverage,
        "core_candidate_coverage": core_candidate_coverage,
        "watermarks": watermarks,
        "price_common_coverage": price_coverage,
        "blockers": sorted(set(blockers)),
        "warnings": sorted(set(warnings)),
        "promotion_blockers": sorted(set(promotion_blockers)),
        "outputs": {
            "status_json": str(output_dir / "status.json"),
            "data_watermarks_json": str(output_dir / "data_watermarks.json"),
            "data_snapshot_manifest_json": str(output_dir / "data_snapshot_manifest.json"),
            "report_md": str(output_dir / "report.md"),
        },
    }
    payload["data_snapshot_manifest"] = snapshot
    return payload


# ---------------------------------------------------------------------------
# Data freshness board (Tier B diagnostic, M5-9)
# ---------------------------------------------------------------------------
# The board lists every data feed the system reads with one status each:
# OK, STALE, FAILED, MISSING or UNKNOWN. It is a diagnostic only: it never
# changes selection_allowed, promotion_allowed or any gate above. A feed this
# job did not restore is UNKNOWN or MISSING, never OK. Dates are the last
# observed value in the data itself wherever the format allows; a file
# modification time is used only when labelled as such.

BOARD_SCHEMA = "data-freshness-board-v1"
BOARD_STATUSES = ("FAILED", "STALE", "MISSING", "UNKNOWN", "OK")
PRICE_FILE_RE = re.compile(r"^[0-9a-f]{16}\.parquet$")
FREQUENCY_MAX_AGE_DAYS = {"daily": 7, "weekly": 14, "monthly": 100}
FAILED_CONCLUSIONS = {"failure", "cancelled", "timed_out", "startup_failure", "action_required"}
WORKFLOW_EVIDENCE_STEPS = {
    "daily_operating_selection_refresh.yml": ("refresh", "Check latest NYSE close", "market_session_gate",
                                               "python tools/run_daily_market_session_gate.py"),
    "run287_daily_research_monitor.yml": ("monitor", "Collect read-only daily research evidence", "research_monitor",
                                         "python tools/run_run287_daily_research_monitor.py"),
    "etf_holdings_monthly_refresh.yml": ("etf_holdings_monthly", "Build ETF N-PORT historical PIT series", "nport_build",
                                         "python tools/build_etf_nport_history.py"),
    "free_data_daily_update.yml": ("daily_update", "Run free data daily validation", "proxy_replay",
                                   "python tools/run_free_data_lake_bootstrap.py"),
    "layer4_monthly_swap.yml": ("layer4_swap", "Record disabled Layer 4 status", "layer4_diagnostic",
                                "python - <<'PY_DIAGNOSTIC'"),
}

# Engine current-value macro cache: r1000_config.MACRO_FRED_SERIES written by
# r1000_pipeline.load_fred_series as cache_macro/fred_<name>_<SERIES>.parquet
# (columns date, value). tests/data_freshness_contract_smoke.py keeps this
# tuple equal to the engine config.
CACHE_MACRO_FRED_SERIES: tuple[tuple[str, str, str], ...] = (
    ("vix", "VIXCLS", "daily"),
    ("dgs3mo", "DGS3MO", "daily"),
    ("dgs10", "DGS10", "daily"),
    ("dxy", "DTWEXBGS", "daily"),
    ("m2", "M2SL", "monthly"),
    ("fed_assets", "WALCL", "weekly"),
    ("reverse_repo", "RRPTSYD", "daily"),
    ("tga", "WDTGAL", "weekly"),
    ("sp500", "SP500", "daily"),
    ("hy_oas", "BAMLH0A0HYM2", "daily"),
    ("cpi", "CPIAUCSL", "monthly"),
    ("core_cpi", "CPILFESL", "monthly"),
    ("ppi", "PPIFDG", "monthly"),
    ("unrate", "UNRATE", "monthly"),
    ("sahm", "SAHMREALTIME", "monthly"),
)

# File-backed feeds. kind: json_date (date key in a JSON file), parquet_date
# (max of a date column), dir_glob_date (date in the newest file name),
# dir_any (any file; modification time only), mtime (file modification time).
BOARD_FILE_ITEMS: list[dict[str, Any]] = [
    {"item": "daily_macro_snapshot", "group": "macro_current", "path": "data_pit/macro/latest.json",
     "kind": "json_date", "keys": ("asof_date", "date"), "max_age_days": 4,
     "owner_workflow": "daily_operating_selection_refresh.yml", "work_item": "M5-6"},
    {"item": "fred_forward_series", "group": "macro_extended", "path": "data_pit/macro/series",
     "kind": "dir_any", "max_age_days": 4, "owner_workflow": "free_data_daily_update.yml", "work_item": "M5-5"},
    {"item": "fiscal_series", "group": "macro_extended", "path": "data_pit/fiscal",
     "kind": "dir_any", "max_age_days": 7, "owner_workflow": "free_data_daily_update.yml", "work_item": "M5-5"},
    {"item": "sec_companyfacts", "group": "fundamentals", "path": "data_raw/free/sec/companyfacts.zip",
     "kind": "mtime", "max_age_days": 7, "owner_workflow": "data_readiness_preflight.yml/free_data_daily_update.yml",
     "work_item": "M5-7"},
    {"item": "form4_transactions", "group": "events", "path": "data_pit/sec/form4_transactions.parquet",
     "kind": "parquet_date", "column": "available_from", "max_age_days": 5,
     "owner_workflow": "sec_form4_daily_refresh.yml", "work_item": "keep"},
    {"item": "institutional_13f_holdings", "group": "events", "path": "data_pit/sec/institutional_13f_holdings.parquet",
     "kind": "parquet_date", "column": "available_from", "max_age_days": 100,
     "owner_workflow": "sec_13f_quarterly_refresh.yml", "work_item": "M1-7"},
    {"item": "etf_holdings", "group": "events", "path": "data_pit/etf_holdings/etf_holdings.parquet",
     "kind": "parquet_date", "column": "available_from", "max_age_days": 40,
     "owner_workflow": "etf_holdings_monthly_refresh.yml", "work_item": "keep"},
    {"item": "earnings_estimate_snapshots", "group": "estimates", "path": "data_pit/events/earnings_estimates",
     "kind": "dir_glob_date", "glob": "estimates_*.parquet", "max_age_days": 4,
     "owner_workflow": "earnings_estimates_daily.yml", "work_item": "M1-5"},
    {"item": "earnings_dates_8k", "group": "estimates", "path": "data_pit/events/earnings_8k",
     "kind": "dir_any", "max_age_days": 4, "owner_workflow": "free_data_daily_update.yml", "work_item": "M5-8"},
    {"item": "free_data_manifest", "group": "manifest", "path": "manifests/free_data/latest_manifest.json",
     "kind": "json_date", "keys": ("generated_at_utc",), "max_age_days": 3,
     "owner_workflow": "free_data_daily_update.yml", "work_item": "keep"},
]

# Feeds kept in content-addressed stores that only their own verified Reader
# may open. The board never reads them directly; their owning job row below
# carries the evidence, and the lake quality report fills per-series rows
# when it is supplied.
READER_ONLY_ITEMS: list[dict[str, Any]] = [
    {"item": "long_history_lake", "group": "macro_history", "owner_workflow": "long_history_research.yml",
     "work_item": "M5-10", "path": "drive:long-history-v1"},
    {"item": "a4_primary_sources", "group": "a4", "owner_workflow": "scheduled macro research",
     "work_item": "M5-5", "path": "drive:research/macro_technical_evidence/v1"},
]


def price_cache_file_name(ticker: str) -> str:
    """Same name as r1000_helpers.px_cache_name (checked by the smoke test)."""
    return f"{hashlib.sha1(ticker.encode('utf-8')).hexdigest()[:16]}.parquet"


def board_resolve(roots: list[Path], relative: str) -> Path:
    for root in roots:
        candidate = root / relative
        if candidate.exists():
            return candidate
    return roots[0] / relative


def completed_nyse_sessions(now: datetime, count: int = 40) -> tuple[list[date], str]:
    """Completed NYSE sessions up to ``now``, oldest first."""
    start = (now - timedelta(days=int(count * 1.6) + 10)).date()
    try:
        import pandas as pd
        import pandas_market_calendars as mcal

        schedule = mcal.get_calendar("NYSE").schedule(start_date=start, end_date=now.date())
        stamp = pd.Timestamp(now)
        stamp = stamp.tz_localize("UTC") if stamp.tzinfo is None else stamp.tz_convert("UTC")
        closes = pd.to_datetime(schedule["market_close"], utc=True)
        done = schedule.index[closes <= stamp]
        sessions = [pd.Timestamp(value).date() for value in done]
        return sessions[-count:], "NYSE"
    except Exception:
        # Weekdays cannot establish exchange sessions: holidays, early closes
        # and daylight saving all change the completed-session boundary.
        # Keep the diagnostic available without inventing freshness evidence.
        return [], "UNAVAILABLE"


def sessions_behind(last: date | None, sessions: list[date]) -> int | None:
    """Completed sessions after ``last``; None when ``last`` is unknown."""
    if last is None:
        return None
    return sum(1 for session in sessions if session > last)


def board_row(item: str, group: str, **fields: Any) -> dict[str, Any]:
    row = {
        "item": item,
        "group": group,
        "status": "UNKNOWN",
        "last_value_date": "",
        "age_days": None,
        "max_age_days": None,
        "basis": "",
        "path": "",
        "owner_workflow": "",
        "work_item": "",
        "detail": {},
    }
    row.update(fields)
    if row["status"] not in BOARD_STATUSES:
        raise ValueError(f"invalid_board_status:{row['status']}")
    return row


def age_status(last: date | None, today: date, max_age_days: int) -> tuple[str, float | None]:
    if last is None:
        return "UNKNOWN", None
    age = float((today - last).days)
    if age < 0:
        return "FAILED", age
    return ("STALE" if age > max_age_days else "OK"), age


def parquet_last_index_date(path: Path) -> date | None:
    import pandas as pd

    frame = pd.read_parquet(path, columns=[])
    index = frame.index
    if not isinstance(index, pd.DatetimeIndex):
        full = pd.read_parquet(path)
        for column in ("Date", "date", "Datetime", "datetime"):
            if column in full.columns:
                index = pd.DatetimeIndex(pd.to_datetime(full[column], errors="coerce", utc=True))
                break
        else:
            return None
    if index.tz is not None:
        index = index.tz_convert("UTC").tz_localize(None)
    index = index.dropna()
    if index.empty:
        return None
    return pd.Timestamp(index.max()).date()


def parquet_column_last_date(path: Path, column: str, *, value_column: str = "") -> date | None:
    import pandas as pd

    columns = [column] + ([value_column] if value_column else [])
    frame = pd.read_parquet(path, columns=columns)
    if value_column:
        frame = frame[pd.to_numeric(frame[value_column], errors="coerce").notna()]
    values = pd.to_datetime(frame[column], errors="coerce", utc=True).dropna()
    if values.empty:
        return None
    return values.max().date()


def read_ticker_list(path: Path) -> list[str]:
    tickers: list[str] = []
    with path.open("r", encoding="utf-8", errors="ignore", newline="") as handle:
        for row in csv.DictReader(handle):
            ticker = str(row.get("ticker") or "").strip().upper()
            if ticker and ticker not in {"CASH", "__CASH__"} and ticker not in tickers:
                tickers.append(ticker)
    return tickers


def last_date_distribution(values: list[date]) -> dict[str, Any]:
    if not values:
        return {}
    ordered = sorted(values)

    def quantile(q: float) -> str:
        return ordered[min(len(ordered) - 1, int(q * (len(ordered) - 1)))].isoformat()

    counts: dict[str, int] = {}
    for value in ordered:
        counts[value.isoformat()] = counts.get(value.isoformat(), 0) + 1
    top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    return {
        "min": ordered[0].isoformat(),
        "p05": quantile(0.05),
        "p25": quantile(0.25),
        "median": quantile(0.5),
        "p75": quantile(0.75),
        "max": ordered[-1].isoformat(),
        "most_common_last_dates": [{"date": d, "files": n} for d, n in top],
    }


def price_manifest_row(price_cache: Path, sessions: list[date], max_lag: int) -> dict[str, Any]:
    manifest_path = price_cache / "replay_price_cache_manifest.json"
    base = dict(path=str(manifest_path), owner_workflow="free_data_daily_update.yml",
                work_item="M5-4", max_age_days=None)
    if not manifest_path.exists():
        return board_row("prices/replay_manifest", "prices", status="MISSING", basis="manifest", **base)
    manifest = read_json(manifest_path)
    if not manifest:
        return board_row("prices/replay_manifest", "prices", status="FAILED", basis="manifest",
                         detail={"reason": "unreadable_manifest"}, **base)
    cache_files = manifest.get("cache_files") if isinstance(manifest.get("cache_files"), dict) else {}
    behind: list[str] = []
    future: list[str] = []
    latest = sessions[-1] if sessions else None
    for ticker, entry in sorted(cache_files.items()):
        name = str((entry or {}).get("file") or price_cache_file_name(ticker))
        try:
            last = parquet_last_index_date(price_cache / name) if (price_cache / name).exists() else None
        except Exception:
            last = None
        if last is not None and latest is not None and last > latest:
            future.append(ticker)
        lag = sessions_behind(last, sessions)
        if lag is None or lag > max_lag:
            behind.append(ticker)
    detail = {
        "manifest_end": manifest.get("end") or "",
        "common_coverage_end": manifest.get("common_coverage_end"),
        "manifest_tickers": len(cache_files),
        "tickers_behind": len(behind),
        "tickers_behind_sample": behind[:20],
        "future_tickers": len(future),
        "future_tickers_sample": future[:20],
        "latest_completed_session": sessions[-1].isoformat() if sessions else "",
        "max_lag_sessions": max_lag,
        "judged_by": "common_coverage_end and tickers_behind, not manifest end",
    }
    if latest is None:
        return board_row("prices/replay_manifest", "prices", status="UNKNOWN",
                         basis="completed sessions unavailable", detail=detail, **base)
    future_fields = [key for key in ("end", "common_coverage_end")
                     if (value := parse_date(manifest.get(key))) is not None and value > latest]
    if future or future_fields:
        detail.update(reason="price_date_after_latest_completed_session", future_manifest_fields=future_fields)
        return board_row("prices/replay_manifest", "prices", status="FAILED",
                         basis="observed dates exceed completed session", detail=detail, **base)
    if "common_coverage_end" not in manifest:
        return board_row("prices/replay_manifest", "prices", status="UNKNOWN",
                         basis="manifest predates common_coverage_end", detail=detail, **base)
    common = parse_date(manifest.get("common_coverage_end"))
    if common is None:
        detail["reason"] = "a manifest ticker has no cached bars"
        return board_row("prices/replay_manifest", "prices", status="FAILED",
                         basis="manifest:common_coverage_end", detail=detail, **base)
    end = parse_date(manifest.get("end"))
    if end is None:
        detail["reason"] = "manifest_end_missing_or_invalid"
        return board_row("prices/replay_manifest", "prices", status="FAILED",
                         basis="manifest:end", detail=detail, **base)
    if common > end:
        detail["reason"] = "common_coverage_end_exceeds_end"
        return board_row("prices/replay_manifest", "prices", status="FAILED",
                         basis="manifest coverage consistency", detail=detail, **base)
    lag = sessions_behind(common, sessions) or 0
    detail["common_coverage_lag_sessions"] = lag
    status = "STALE" if lag > max_lag or behind else "OK"
    return board_row("prices/replay_manifest", "prices", status=status, last_value_date=common.isoformat(),
                     basis="manifest:common_coverage_end", detail=detail, **base)


def price_universe_row(
    price_cache: Path,
    sessions: list[date],
    *,
    universe_csv: Path | None,
    max_lag: int,
    max_stale_ratio: float,
) -> dict[str, Any]:
    base = dict(path=str(price_cache), owner_workflow="free_data_daily_update.yml", work_item="M5-4")
    if not price_cache.is_dir():
        return board_row("prices/universe_cache", "prices", status="MISSING", basis="price files", **base)
    tickers = read_ticker_list(universe_csv) if universe_csv and universe_csv.exists() else []
    if tickers:
        targets = [(ticker, price_cache / price_cache_file_name(ticker)) for ticker in tickers]
        basis = "universe tickers"
    else:
        targets = [(path.name, path) for path in sorted(price_cache.iterdir()) if PRICE_FILE_RE.match(path.name)]
        basis = "all price files (no universe list)"
    if not targets:
        return board_row("prices/universe_cache", "prices", status="MISSING", basis=basis, **base)
    last_dates: list[date] = []
    stale: list[str] = []
    future: list[str] = []
    latest = sessions[-1] if sessions else None
    missing_files = 0
    unreadable = 0
    for name, path in targets:
        if not path.exists():
            missing_files += 1
            stale.append(name)
            continue
        try:
            last = parquet_last_index_date(path)
        except Exception:
            last = None
        if last is None:
            unreadable += 1
            stale.append(name)
            continue
        last_dates.append(last)
        if latest is not None and last > latest:
            future.append(name)
        lag = sessions_behind(last, sessions) or 0
        if lag > max_lag:
            stale.append(name)
    behind_latest = sum(1 for value in last_dates if latest is not None and value < latest)
    distribution = last_date_distribution(last_dates)
    detail = {
        "targets": len(targets),
        "files_read": len(last_dates),
        "missing_files": missing_files,
        "unreadable_files": unreadable,
        "future_tickers": len(future),
        "future_tickers_sample": future[:20],
        "missing_latest_session_bar": behind_latest + missing_files + unreadable,
        "stale_tickers": len(stale),
        "stale_ratio": round(len(stale) / len(targets), 6),
        "max_stale_ratio": max_stale_ratio,
        "max_lag_sessions": max_lag,
        "latest_completed_session": latest.isoformat() if latest else "",
        "last_date_distribution": distribution,
        "stale_sample": stale[:20] if tickers else [],
        "universe_csv": str(universe_csv) if tickers and universe_csv else "",
    }
    if latest is None:
        status = "UNKNOWN"
        detail["reason"] = "completed sessions unavailable"
        last_value = distribution.get("max", "")
    elif future:
        # A future bar is invalid, regardless of the allowed stale ratio or
        # whether the universe list is available. Never average it away.
        status = "FAILED"
        detail["reason"] = "price_date_after_latest_completed_session"
        last_value = distribution.get("max", "")
    elif tickers:
        status = "STALE" if detail["stale_ratio"] > max_stale_ratio else "OK"
        last_value = distribution.get("p05", "")
    else:
        # Without a universe list, delisted names would read as stale
        # forever. Judge by the median file instead, and say so.
        median = parse_date(distribution.get("median")) if distribution else None
        lag = sessions_behind(median, sessions)
        status = "UNKNOWN" if lag is None else ("STALE" if lag > max_lag else "OK")
        last_value = distribution.get("median", "")
    return board_row("prices/universe_cache", "prices", status=status, last_value_date=last_value,
                     basis=basis, detail=detail, **base)


def cache_macro_rows(roots: list[Path], today: date) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    specs = [(f"fred_{name}_{series}", "date", "value", frequency) for name, series, frequency in CACHE_MACRO_FRED_SERIES]
    specs.append(("cnn_fear_greed", "date", "", "daily"))
    for stem, date_column, value_column, frequency in specs:
        path = board_resolve(roots, f"cache_macro/{stem}.parquet")
        max_age = FREQUENCY_MAX_AGE_DAYS[frequency]
        base = dict(path=str(path), max_age_days=max_age, owner_workflow="free_data_daily_update.yml",
                    work_item="M5-5", basis=f"observation_date ({frequency})")
        if not path.exists():
            rows.append(board_row(f"cache_macro/{stem}", "macro_current", status="MISSING", **base))
            continue
        try:
            last = parquet_column_last_date(path, date_column, value_column=value_column)
        except Exception as exc:
            rows.append(board_row(f"cache_macro/{stem}", "macro_current", status="FAILED",
                                  detail={"error_type": type(exc).__name__}, **base))
            continue
        status, age = age_status(last, today, max_age)
        rows.append(board_row(f"cache_macro/{stem}", "macro_current", status=status,
                              last_value_date=last.isoformat() if last else "", age_days=age, **base))
    return rows


def file_item_row(
    spec: dict[str, Any],
    roots: list[Path],
    today: date,
    remote_mtimes: dict[str, str] | None = None,
) -> dict[str, Any]:
    path = board_resolve(roots, spec["path"])
    max_age = int(spec["max_age_days"])
    base = dict(path=str(path), max_age_days=max_age, owner_workflow=spec["owner_workflow"],
                work_item=spec["work_item"])
    remote = (remote_mtimes or {}).get(spec["path"])
    if not path.exists() and remote and spec["kind"] in {"mtime", "dir_any"}:
        # Large or many-file feeds are listed on Drive, not downloaded.
        last = parse_date(remote)
        status, age = age_status(last, today, max_age)
        return board_row(spec["item"], spec["group"], status=status,
                         last_value_date=last.isoformat() if last else "", age_days=age,
                         basis="Drive modification time (proxy)", **{**base, "path": "drive:" + spec["path"]})
    if not path.exists():
        return board_row(spec["item"], spec["group"], status="MISSING", basis=spec["kind"], **base)
    detail: dict[str, Any] = {}
    try:
        kind = spec["kind"]
        if kind == "json_date":
            payload = read_json(path)
            last = next((parse_date(payload.get(key)) for key in spec["keys"] if parse_date(payload.get(key))), None)
            basis = "json:" + "/".join(spec["keys"])
        elif kind == "parquet_date":
            last = parquet_column_last_date(path, spec["column"])
            basis = f"max {spec['column']}"
        elif kind == "dir_glob_date":
            files = sorted(path.glob(spec["glob"]))
            detail["files"] = len(files)
            last = None
            for candidate in reversed(files):
                digits = re.sub(r"\D", "", candidate.stem)
                if len(digits) >= 8:
                    try:
                        last = datetime.strptime(digits[:8], "%Y%m%d").date()
                        detail["latest_file"] = candidate.name
                        break
                    except ValueError:
                        continue
            basis = "date in newest file name"
        elif kind in {"dir_any", "mtime"}:
            files = [p for p in path.rglob("*") if p.is_file()] if path.is_dir() else [path]
            detail["files"] = len(files)
            mtime = max((p.stat().st_mtime for p in files), default=None)
            last = datetime.fromtimestamp(mtime, tz=timezone.utc).date() if mtime else None
            basis = "file modification time (proxy)"
            if not files:
                return board_row(spec["item"], spec["group"], status="MISSING", basis="empty directory",
                                 detail=detail, **base)
        else:
            raise ValueError("unsupported_board_kind")
    except Exception as exc:
        return board_row(spec["item"], spec["group"], status="FAILED", basis=spec["kind"],
                         detail={"error_type": type(exc).__name__}, **base)
    status, age = age_status(last, today, max_age)
    return board_row(spec["item"], spec["group"], status=status, last_value_date=last.isoformat() if last else "",
                     age_days=age, basis=basis, detail=detail, **base)


def estimate_coverage(roots: list[Path], universe_csv: Path | None) -> dict[str, Any]:
    directory = board_resolve(roots, "data_pit/events/earnings_estimates")
    files = sorted(directory.glob("estimates_*.parquet")) if directory.is_dir() else []
    if not files:
        return {}
    import pandas as pd

    try:
        frame = pd.read_parquet(files[-1])
    except Exception as exc:
        return {"latest_file": files[-1].name, "error_type": type(exc).__name__}
    tickers = set(frame["ticker"].dropna().astype(str).str.upper()) if "ticker" in frame.columns else set()
    with_estimate = tickers
    if "has_forward_estimate" in frame.columns and "ticker" in frame.columns:
        flag = pd.to_numeric(frame["has_forward_estimate"], errors="coerce").fillna(0).gt(0)
        with_estimate = set(frame.loc[flag, "ticker"].dropna().astype(str).str.upper())
    universe = set(read_ticker_list(universe_csv)) if universe_csv and universe_csv.exists() else set()
    out: dict[str, Any] = {
        "latest_file": files[-1].name,
        "tickers_in_snapshot": len(tickers),
        "tickers_with_forward_estimate": len(with_estimate),
    }
    if universe:
        out["universe_tickers"] = len(universe)
        out["universe_coverage_ratio"] = round(len(with_estimate & universe) / len(universe), 6)
    return out


def scheduled_workflows(workflow_dir: Path) -> dict[str, list[str]]:
    """Workflow file name -> cron expressions, for files with a schedule."""
    out: dict[str, list[str]] = {}
    for path in sorted(workflow_dir.glob("*.yml")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        crons = re.findall(r"^\s*-\s*cron:\s*['\"]([^'\"]+)['\"]", text, flags=re.M)
        if crons:
            out[path.name] = crons
    return out


def cron_field_values(field: str, low: int, high: int) -> set[int]:
    values: set[int] = set()
    for part in field.split(","):
        step = 1
        if "/" in part:
            part, step_text = part.split("/", 1)
            step = int(step_text)
        if part in ("*", ""):
            start, stop = low, high
        elif "-" in part:
            start_text, stop_text = part.split("-", 1)
            start, stop = int(start_text), int(stop_text)
        else:
            start = stop = int(part)
        values.update(range(start, stop + 1, step))
    return values


def cron_fire_days(cron: str, start: date, end: date) -> list[date]:
    """Calendar days on which a 5-field cron fires (time of day ignored)."""
    fields = cron.split()
    if len(fields) != 5:
        raise ValueError(f"unsupported_cron:{cron}")
    _minute, _hour, dom, month, dow = fields
    doms = cron_field_values(dom, 1, 31)
    months = cron_field_values(month, 1, 12)
    dows = {value % 7 for value in cron_field_values(dow, 0, 7)}
    days: list[date] = []
    day = start
    while day <= end:
        cron_dow = (day.weekday() + 1) % 7
        dom_hit = day.day in doms
        dow_hit = cron_dow in dows
        if dom != "*" and dow != "*":
            hit = dom_hit or dow_hit
        else:
            hit = dom_hit and dow_hit
        if day.month in months and hit:
            days.append(day)
        day += timedelta(days=1)
    return days


def schedule_limit_days(crons: list[str], today: date) -> int:
    """Longest gap between scheduled days over the past year, plus slack."""
    start = today - timedelta(days=400)
    days = sorted({d for cron in crons for d in cron_fire_days(cron, start, today)})
    if len(days) < 2:
        return 400
    gap = max((later - earlier).days for earlier, later in zip(days, days[1:]))
    return gap + 2


def load_workflow_runs(path: Path | None) -> dict[str, dict[str, Any]]:
    if path is None or not path.exists():
        return {}
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return {}
    try:
        payload = json.loads(text)
        records = payload if isinstance(payload, list) else [payload]
    except json.JSONDecodeError:
        records = [json.loads(line) for line in text.splitlines() if line.strip()]
    return {str(r.get("workflow")): r for r in records if isinstance(r, dict) and r.get("workflow")}


def github_workflow_bytes(repository: str, endpoint: str, *, limit: int) -> bytes:
    # Only the typed summaries below reach the board. Keep raw logs out of artifacts and stderr.
    with tempfile.TemporaryFile() as response:
        subprocess.run(["gh", "api", f"repos/{repository}/{endpoint}"], stdout=response,
                       stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, check=True, timeout=30)
        if response.tell() > limit:
            raise ValueError("workflow_evidence_too_large")
        response.seek(0)
        return response.read()


def workflow_step_messages(raw: bytes, start: datetime, end: datetime, next_start: datetime | None,
                           command: str) -> list[str]:
    # GitHub's step timestamps have second precision. The runner's command groups
    # delimit actual output when two steps start or finish within the same second.
    entries = []
    boundary = end + timedelta(seconds=1)
    for line in raw.decode("utf-8", errors="replace").splitlines():
        stamp, separator, message = line.partition(" ")
        clock = parse_dt(stamp) if separator and stamp.endswith("Z") else None
        if clock is not None and start <= clock < boundary:
            entries.append((clock, message))
    groups = [index for index, (_, message) in enumerate(entries) if message.startswith("##[group]Run ")]
    matches = []
    for first, stop in zip(groups, groups[1:] + [len(entries)]):
        if entries[first][0].replace(microsecond=0) != start:
            continue
        echo_end = next((index for index in range(first + 1, stop) if entries[index][1] == "##[endgroup]"), None)
        if echo_end is None or not any(command in message for _, message in entries[first:echo_end]):
            continue
        if (next_start is not None and next_start <= end
                and (stop == len(entries) or entries[stop][0].replace(microsecond=0) != next_start)):
            continue
        matches.append([message for _, message in entries[echo_end + 1:stop]])
    return matches[0] if len(matches) == 1 else []


def workflow_json_outputs(messages: list[str]):
    block: list[str] = []
    size = 0
    for message in messages:
        if message.startswith("{"):
            block = []
            size = 0
        elif not block:
            continue
        block.append(message)
        size += len(message)
        if size > 256_000:
            block = []
        elif message == "}" or (len(block) == 1 and message.endswith("}")):
            try:
                output = json.loads("\n".join(block))
            except json.JSONDecodeError:
                output = None
            if isinstance(output, dict):
                yield output
            block = []


def workflow_outcomes(scope: str, messages: list[str]):
    if scope == "nport_build":
        universe_counts = {int(match.group(1)) for message in messages
                           if (match := re.fullmatch(r"\[nport\] universe etfs=([0-9]{1,8})\s+offline=False", message))}
        if len(universe_counts) > 1:
            return
        expected = next(iter(universe_counts), None)
        for message in messages:
            match = re.fullmatch(r"\[nport\] history rows=([0-9]{1,12})\s+etfs=([0-9]{1,8})", message)
            if match:
                rows, etfs = map(int, match.groups())
                if ((rows == etfs == 0) or 0 < etfs <= rows) and (expected is None or etfs <= expected):
                    yield ("PROCESSED" if rows else "HOLLOW_SUCCESS"), {
                        "row_count": rows, "etf_count": etfs, "expected_etf_count": expected}
        return

    if scope == "proxy_replay":
        # The replay emits this ordered header before a potentially large coverage body.
        blocked_header = ('"status": "blocked",', '"reason": "target_fill_coverage_incomplete",',
                          '"metric_mode": "DO_NOT_USE"')
        for fields in zip(messages, messages[1:], messages[2:]):
            header = tuple(field.strip() for field in fields)
            if header[:2] == blocked_header[:2] and header[2].rstrip(",") == blocked_header[2]:
                yield "BLOCKED", {"reason": "target_fill_coverage_incomplete", "metric_mode": "DO_NOT_USE"}
        return

    for output in workflow_json_outputs(messages):
        if (scope == "market_session_gate" and output.get("schema_version") == "daily-market-session-gate-v1"
                and output.get("ready") is False and output.get("status") == "SKIP_STALE_SESSION"):
            session = parse_date(output.get("session_date"))
            if session is not None:
                yield "SKIPPED_STALE", {"observed_session": session.isoformat()}
        elif scope == "research_monitor" and isinstance(output.get("alerts"), list):
            state = output.get("status")
            session = parse_date(output.get("expected_us_session"))
            if session is not None and state in ("ATTENTION_REQUIRED", "OBSERVATIONS_COLLECTED"):
                yield ("ATTENTION" if state == "ATTENTION_REQUIRED" else "PROCESSED"), {
                    "observed_session": session.isoformat(), "alert_count": len(output["alerts"])}
        elif (scope == "layer4_diagnostic" and output.get("status") == "DISABLED"
              and output.get("reason") == "RS_ONLY_SWAP_DISABLED" and output.get("execution_completed") is False):
            yield "DISABLED", {"reason": "RS_ONLY_SWAP_DISABLED"}


def workflow_effective_status(name: str, latest: dict, now: datetime, repository: str) -> tuple[str, dict]:
    if latest.get("conclusion") in FAILED_CONCLUSIONS:
        return "FAILED", {}
    if latest.get("conclusion") != "success" or name not in WORKFLOW_EVIDENCE_STEPS:
        return "UNKNOWN", {}
    run_id, attempt, head = (latest.get(key) for key in ("id", "run_attempt", "head_sha"))
    if (not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository)
            or type(run_id) is not int or run_id <= 0 or type(attempt) is not int or attempt <= 0
            or not isinstance(head, str) or not re.fullmatch(r"[0-9a-f]{40}", head)):
        return "UNKNOWN", {}
    job_name, step_name, scope, command = WORKFLOW_EVIDENCE_STEPS[name]
    try:
        listing = json.loads(github_workflow_bytes(repository,
            f"actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100", limit=2_000_000))
        jobs = listing.get("jobs", [])
        if listing.get("total_count") != len(jobs) or len(jobs) > 100:
            return "UNKNOWN", {}
        job, = (j for j in jobs if j.get("name") == job_name)
        job_id = job.get("id")
        if (job.get("run_id") != run_id or job.get("run_attempt") != attempt or job.get("head_sha") != head
                or job.get("status") != "completed" or type(job_id) is not int or job_id <= 0):
            return "UNKNOWN", {}
        steps = job.get("steps", [])
        numbers = [item.get("number") for item in steps]
        if any(type(number) is not int or number <= 0 for number in numbers) or len(set(numbers)) != len(numbers):
            return "UNKNOWN", {}
        step, = (s for s in steps if s.get("name") == step_name)
        start, end = parse_dt(step.get("started_at")), parse_dt(step.get("completed_at"))
        if step.get("conclusion") != "success" or start is None or end is None or not start <= end <= now:
            return "UNKNOWN", {}
        following = min((item for item in steps if item["number"] > step["number"] and item.get("conclusion") != "skipped"),
                        key=lambda item: item["number"], default=None)
        next_start = parse_dt(following.get("started_at")) if following is not None else None
        if following is not None and (next_start is None or next_start < end):
            return "UNKNOWN", {}
        raw = github_workflow_bytes(repository, f"actions/jobs/{job_id}/logs", limit=8_000_000)
        matches = list(workflow_outcomes(scope, workflow_step_messages(raw, start, end, next_start, command)))
        if matches and all(item == matches[0] for item in matches):
            status, evidence = matches[0]
            return status, {**evidence, "scope": scope, "run_id": run_id, "run_attempt": attempt,
                            "head_sha": head, "job_id": job_id, "step": step_name,
                            "log_sha256": hashlib.sha256(raw).hexdigest()}
    except (AttributeError, OSError, ValueError, TypeError, subprocess.SubprocessError):
        pass  # Unavailable, ambiguous, or malformed evidence leaves the result unknown.
    return "UNKNOWN", {}


def workflow_rows(workflow_dir: Path, runs_path: Path | None, now: datetime, *, repository: str = "") -> list[dict[str, Any]]:
    runs = load_workflow_runs(runs_path)
    rows: list[dict[str, Any]] = []
    for name, crons in scheduled_workflows(workflow_dir).items():
        max_age = schedule_limit_days(crons, now.date())
        base = dict(path=f".github/workflows/{name}", owner_workflow=name, work_item="",
                    max_age_days=max_age, basis="last successful run vs longest schedule gap")
        record = runs.get(name)
        if record is None:
            rows.append(board_row(f"job/{name}", "jobs", status="UNKNOWN",
                                  effective_status="UNKNOWN", detail={"reason": "run history not supplied"}, **base))
            continue
        success = record.get("last_success") or {}
        latest = record.get("latest") or {}
        success_at = parse_dt(success.get("created_at") or success.get("run_started_at"))
        detail = {
            "last_success_run_id": success.get("id"),
            "latest_run_id": latest.get("id"),
            "latest_conclusion": latest.get("conclusion") or latest.get("status") or "",
            "crons": crons,
        }
        effective_status, evidence = workflow_effective_status(name, latest, now, repository)
        if evidence:
            detail["execution_evidence"] = evidence
        if success_at is None:
            rows.append(board_row(f"job/{name}", "jobs", status="FAILED", effective_status=effective_status,
                                  detail={**detail, "reason": "no successful run on record"}, **base))
            continue
        age = round((now - success_at).total_seconds() / 86400.0, 2)
        status = "OK"
        if age > max_age:
            status = "FAILED" if str(detail["latest_conclusion"]) in FAILED_CONCLUSIONS else "STALE"
        if detail["latest_conclusion"]:
            # A job still inside its window but failing now is worth seeing.
            base = {**base, "basis": f"{base['basis']}; latest run {detail['latest_conclusion']}"}
        rows.append(board_row(f"job/{name}", "jobs", status=status, last_value_date=success_at.date().isoformat(),
                              effective_status=effective_status, age_days=age, detail=detail, **base))
    return rows


def long_history_rows(quality_path: Path | None, today: date) -> list[dict[str, Any]]:
    spec = READER_ONLY_ITEMS[0]
    base = dict(path=spec["path"], owner_workflow=spec["owner_workflow"], work_item=spec["work_item"])
    quality = read_json(quality_path) if quality_path else {}
    coverage = quality.get("macro_coverage") if isinstance(quality.get("macro_coverage"), dict) else {}
    if not coverage:
        return [board_row(spec["item"], spec["group"], status="UNKNOWN", basis="reader required",
                          detail={"reason": "lake quality report not supplied; see job/long_history_research.yml"},
                          **base)]
    rows = []
    for key, entry in sorted(coverage.items()):
        if not key.startswith("alfred/") or not isinstance(entry, dict):
            continue
        last = parse_date(entry.get("latest"))
        lake_status = str(entry.get("status") or "")
        status, age = age_status(last, today, FREQUENCY_MAX_AGE_DAYS["monthly"])
        if lake_status == "BLOCKED":
            status = "FAILED"
        elif lake_status == "STALE_RETAINED" and status == "OK":
            status = "STALE"
        rows.append(board_row(f"long_history/{key}", spec["group"], status=status,
                              last_value_date=last.isoformat() if last else "", age_days=age,
                              max_age_days=FREQUENCY_MAX_AGE_DAYS["monthly"], basis="lake quality: latest observation",
                              detail={"lake_status": lake_status, "first_vintage_date": entry.get("first_vintage_date")},
                              **base))
    return rows


def load_remote_mtimes(path: Path | None) -> dict[str, str]:
    """``{relative_path: newest modification time}`` from a Drive listing."""
    if path is None or not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(payload, dict):
        return {}
    return {str(k): str(v) for k, v in payload.items() if isinstance(v, str) and v}


def board_price_files(price_cache: Path, universe_csv: Path | None) -> list[str]:
    """Price cache file names the board reads: manifest, its tickers, universe."""
    names = ["replay_price_cache_manifest.json"]
    manifest = read_json(price_cache / "replay_price_cache_manifest.json")
    cache_files = manifest.get("cache_files") if isinstance(manifest.get("cache_files"), dict) else {}
    for ticker, entry in sorted(cache_files.items()):
        names.append(str((entry or {}).get("file") or price_cache_file_name(ticker)))
    if universe_csv is not None and universe_csv.exists():
        names.extend(price_cache_file_name(ticker) for ticker in read_ticker_list(universe_csv))
    return list(dict.fromkeys(name for name in names if "/" not in name and name))


def build_freshness_board(
    *,
    roots: list[Path],
    price_cache: Path,
    now: datetime,
    universe_csv: Path | None = None,
    workflow_dir: Path | None = None,
    workflow_runs: Path | None = None,
    workflow_repository: str = "",
    long_history_quality: Path | None = None,
    remote_mtimes: Path | None = None,
    max_price_lag_sessions: int = 1,
    max_price_stale_ratio: float = 0.02,
) -> dict[str, Any]:
    today = now.date()
    sessions, calendar = completed_nyse_sessions(now)
    rows: list[dict[str, Any]] = [
        price_manifest_row(price_cache, sessions, max_price_lag_sessions),
        price_universe_row(price_cache, sessions, universe_csv=universe_csv,
                           max_lag=max_price_lag_sessions, max_stale_ratio=max_price_stale_ratio),
    ]
    rows.extend(cache_macro_rows(roots, today))
    listed = load_remote_mtimes(remote_mtimes)
    rows.extend(file_item_row(spec, roots, today, listed) for spec in BOARD_FILE_ITEMS)
    for row in rows:
        if row["item"] == "earnings_estimate_snapshots":
            row["detail"]["coverage"] = estimate_coverage(roots, universe_csv)
    rows.extend(long_history_rows(long_history_quality, today))
    a4 = READER_ONLY_ITEMS[1]
    rows.append(board_row(a4["item"], a4["group"], status="UNKNOWN", basis="reader required", path=a4["path"],
                          owner_workflow=a4["owner_workflow"], work_item=a4["work_item"],
                          detail={"reason": "primary-source store is read by its own Reader; see the job rows"}))
    if workflow_dir is not None and workflow_dir.is_dir():
        rows.extend(workflow_rows(workflow_dir, workflow_runs, now, repository=workflow_repository))
    counts = {status: sum(1 for row in rows if row["status"] == status) for status in BOARD_STATUSES}
    return {
        "schema_version": BOARD_SCHEMA,
        "generated_at_utc": now.isoformat(),
        "asof_date": today.isoformat(),
        "calendar": calendar,
        "latest_completed_session": sessions[-1].isoformat() if sessions else "",
        "tier": "B_DIAGNOSTIC",
        "changes_selection_gate": False,
        "status_counts": counts,
        "effective_workflow_counts": {
            status: sum(row.get("effective_status") == status for row in rows)
            for status in sorted({row["effective_status"] for row in rows if "effective_status" in row})
        },
        "items": rows,
    }


def render_board_markdown(board: dict[str, Any]) -> str:
    counts = board.get("status_counts") or {}
    lines = [
        "## Data freshness board",
        "",
        f"- as of `{board.get('asof_date')}` (latest completed {board.get('calendar')} session "
        f"`{board.get('latest_completed_session')}`)",
        "- " + ", ".join(f"{status} {counts.get(status, 0)}" for status in BOARD_STATUSES),
        "- Tier B diagnostic: this table never changes the selection gate.",
        "",
        "| item | last value date | age (days) | limit (days) | basis | status | effective status | work item |",
        "| --- | --- | ---: | ---: | --- | --- | --- | --- |",
    ]
    order = {status: index for index, status in enumerate(BOARD_STATUSES)}
    for row in sorted(board.get("items") or [], key=lambda r: (order.get(r["status"], 9), r["group"], r["item"])):
        age = row.get("age_days")
        limit = row.get("max_age_days")
        effective = row.get("effective_status", "")
        evidence = (row.get("detail") or {}).get("execution_evidence", {})
        if evidence:
            reference = f"{evidence['scope']}, run {evidence['run_id']}/{evidence['run_attempt']}"
            if evidence.get("observed_session"):
                reference += f", session {evidence['observed_session']}"
            if evidence.get("expected_etf_count") is not None:
                reference += f", ETFs {evidence['etf_count']}/{evidence['expected_etf_count']}"
            effective = f"{effective} ({reference})"
        lines.append(
            f"| {row['item']} | {row.get('last_value_date') or ''} | {'' if age is None else f'{float(age):.1f}'} "
            f"| {'' if limit is None else limit} | {row.get('basis') or ''} | {row['status']} | {effective} | {row.get('work_item') or ''} |"
        )
    for row in board.get("items") or []:
        if row["item"].startswith("prices/"):
            detail = row.get("detail") or {}
            lines.append("")
            lines.append(
                f"- `{row['item']}`: stale/behind {detail.get('stale_tickers', detail.get('tickers_behind'))}, "
                f"missing latest-session bar {detail.get('missing_latest_session_bar', '')}, "
                f"common_coverage_end `{detail.get('common_coverage_end', '')}`, "
                f"distribution {json.dumps(detail.get('last_date_distribution', {}), sort_keys=True)}"
            )
    lines.append("")
    return "\n".join(lines)


def run_board(args: argparse.Namespace) -> dict[str, Any]:
    def option(name: str, default: Any = "") -> Any:
        return getattr(args, name, default)

    def optional_path(name: str) -> Path | None:
        value = option(name)
        return repo_path(value) if value else None

    roots = [repo_path(value) for value in (option("board_root", None) or ["."])]
    now = parse_dt(option("board_now")) if option("board_now") else now_utc()
    if now is None:
        raise SystemExit("--board-now must be an ISO timestamp")
    board = build_freshness_board(
        roots=roots,
        price_cache=repo_path(args.price_cache),
        now=now,
        universe_csv=optional_path("board_universe_csv"),
        workflow_dir=optional_path("board_workflow_dir"),
        workflow_runs=optional_path("board_workflow_runs"),
        workflow_repository=option("board_workflow_repository"),
        long_history_quality=optional_path("board_long_history_quality"),
        remote_mtimes=optional_path("board_remote_mtimes"),
        max_price_lag_sessions=int(option("board_max_price_lag_sessions", 1)),
        max_price_stale_ratio=float(option("board_max_price_stale_ratio", 0.02)),
    )
    output = repo_path(args.board_output)
    write_json(output, board)
    output.with_suffix(".md").write_text(render_board_markdown(board), encoding="utf-8")
    return board


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--latest-run", default="outputs")
    parser.add_argument("--price-cache", default="cache_prices")
    parser.add_argument("--output-dir", default="outputs/data_freshness_contract")
    parser.add_argument("--asof-date", default="")
    parser.add_argument("--require-current-operating-books", action="store_true")
    parser.add_argument("--require-coverage-layers", default="")
    parser.add_argument("--warn-only-coverage-layers", default="etf,sec_v1_evidence,13f,smart_money,top_manager")
    parser.add_argument("--minimum-core-candidate-coverage", type=float, default=0.0)
    parser.add_argument("--strict-selection", action="store_true")
    parser.add_argument("--strict-promotion", action="store_true")
    parser.add_argument("--source-run-id", default="")
    parser.add_argument("--source-commit-sha", default="")
    parser.add_argument("--source-branch", default="")
    parser.add_argument("--source-artifact-name", default="")
    parser.add_argument("--source-context", default="")
    parser.add_argument(
        "--readiness-gate",
        choices=sorted(READINESS_GATE_CHOICES),
        default=READINESS_GATE_POLICY_REPLAY,
        help=(
            "policy_replay requires the restored replay contract; "
            "exact_packet_preselection permits only the daily workflow to "
            "defer universe and enriched-source validation to its bounded, "
            "attempt-specific same-close producer"
        ),
    )
    parser.add_argument("--freshness-contract-non-fatal", action="store_true")
    parser.add_argument("--max-prices-stale-days", type=int, default=3)
    parser.add_argument("--max-macro-stale-days", type=int, default=3)
    parser.add_argument("--max-sec-companyfacts-stale-days", type=int, default=7)
    parser.add_argument("--max-form4-transactions-stale-days", type=int, default=5)
    parser.add_argument("--max-institutional-13f-holdings-stale-days", type=int, default=100)
    parser.add_argument("--max-etf-holdings-stale-days", type=int, default=40)
    parser.add_argument("--max-free-data-manifest-stale-days", type=int, default=3)
    parser.add_argument("--max-daily-market-snapshot-stale-days", type=int, default=3)
    board = parser.add_argument_group("data freshness board (Tier B diagnostic, never a gate)")
    board.add_argument("--board-output", default="", help="write the board JSON here (and a .md next to it)")
    board.add_argument("--board-only", action="store_true", help="write only the board; skip the selection gate")
    board.add_argument("--board-root", action="append", default=None,
                       help="directory to resolve board paths in; repeat for fallbacks (first hit wins)")
    board.add_argument("--board-now", default="", help="ISO timestamp for tests; default is now")
    board.add_argument("--board-universe-csv", default="", help="CSV with a ticker column (active universe)")
    board.add_argument("--board-workflow-dir", default="", help="workflow directory, e.g. .github/workflows")
    board.add_argument("--board-workflow-runs", default="", help="JSON/JSONL of last runs per workflow")
    board.add_argument("--board-workflow-repository", default="",
                       help="owner/repo for optional read-only exact-attempt GitHub evidence via gh")
    board.add_argument("--board-long-history-quality", default="", help="long-history lake quality.json")
    board.add_argument("--board-max-price-lag-sessions", type=int, default=1)
    board.add_argument("--board-max-price-stale-ratio", type=float, default=0.02)
    board.add_argument("--board-remote-mtimes", default="",
                       help="JSON {relative path: Drive modification time} for feeds not downloaded")
    board.add_argument("--list-scheduled-workflows", action="store_true",
                       help="print scheduled workflow file names, one per line, and exit")
    board.add_argument("--list-price-files", action="store_true",
                       help="print the price cache file names the board reads (for rclone --files-from)")
    return parser.parse_args()


def board_summary(board: dict[str, Any]) -> dict[str, Any]:
    return {
        "board_schema": board["schema_version"],
        "board_status_counts": board["status_counts"],
        "effective_workflow_counts": board.get("effective_workflow_counts", {}),
        "board_not_ok": [
            f"{row['item']}={row['status']}" for row in board["items"] if row["status"] != "OK"
        ][:40],
    }


def main() -> int:
    args = parse_args()
    if getattr(args, "list_scheduled_workflows", False):
        directory = repo_path(getattr(args, "board_workflow_dir", "") or ".github/workflows")
        for name in scheduled_workflows(directory):
            print(name)
        return 0
    if getattr(args, "list_price_files", False):
        universe = getattr(args, "board_universe_csv", "")
        for name in board_price_files(repo_path(args.price_cache), repo_path(universe) if universe else None):
            print(name)
        return 0
    if getattr(args, "board_only", False):
        if not getattr(args, "board_output", ""):
            raise SystemExit("--board-only requires --board-output")
        board = run_board(args)
        print(json.dumps(board_summary(board), indent=2, sort_keys=True))
        return 0
    if not 0.0 <= float(args.minimum_core_candidate_coverage) <= 1.0:
        raise SystemExit("--minimum-core-candidate-coverage must be between 0 and 1")
    output_dir = repo_path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    status_path = output_dir / "status.json"
    status_path.unlink(missing_ok=True)
    payload = build_payload(args)
    write_json(output_dir / "data_watermarks.json", {"schema_version": "data-watermarks-v1", "watermarks": payload["watermarks"]})
    write_json(output_dir / "data_snapshot_manifest.json", payload["data_snapshot_manifest"])
    (output_dir / "report.md").write_text(render_report(payload), encoding="utf-8")
    write_json(status_path, {k: v for k, v in payload.items() if k != "data_snapshot_manifest"})
    print(
        json.dumps(
            {
                "status": payload["status"],
                "selection_allowed": payload["selection_allowed"],
                "promotion_allowed": payload["promotion_allowed"],
                "blockers": payload["blockers"],
                "warnings": payload["warnings"][:10],
                "output_dir": str(output_dir),
            },
            indent=2,
            sort_keys=True,
        )
    )
    if getattr(args, "board_output", ""):
        # The board is diagnostic. Its failure must never decide the gate.
        try:
            print(json.dumps(board_summary(run_board(args)), indent=2, sort_keys=True))
        except Exception as exc:  # pragma: no cover - defensive
            print(f"[freshness-board] not written: {type(exc).__name__}: {exc}", file=sys.stderr)
    if args.strict_selection and not payload["selection_allowed"]:
        return 2
    if args.strict_promotion and not payload["promotion_allowed"]:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
