#!/usr/bin/env python3
"""Read-only diagnostics for the existing local dataset inventory.

Walks the engine's scattered data lakes (data_pit/, data_raw/, cache_prices/,
key outputs/) against a registry and emits ``data/catalog.json``: for each
dataset, its path, existence, size, last-modified, row/ticker counts,
available_from date range, column list, the workflow that OWNS it, and a
freshness verdict against an expected cadence. Missing or stale feeds are
visible at a glance instead of silently producing zero alpha.

DATASETS describes local workflow outputs, not every retained Drive generation.
The existing docs/research_data_access.json routes callers to the authoritative
Reader, Lake and managed-price receipts. This diagnostic never grants admission.

Read-only. Loads parquet/csv/normalized JSONL rows for observed date ranges; it
never mutates data, never hits the network.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Optional

import pandas as pd


REPO_ROOT = Path(__file__).resolve().parent.parent


# layer: logical evidence group. cadence_days: expected max age before STALE.
DATASETS: list[dict[str, Any]] = [
    # --- SEC / smart money ---
    {"name": "sec_13f_holdings", "path": "data_pit/sec/institutional_13f_holdings.parquet",
     "kind": "parquet", "ticker_col": "ticker_mapped", "date_col": "available_from",
     "layer": "13f", "owner_workflow": "sec_13f_quarterly_refresh.yml", "cadence_days": 100},
    {"name": "form4_ownership_signals", "path": "data_pit/sec/sec_ownership_signals.parquet",
     "kind": "parquet", "ticker_col": "issuer_ticker", "date_col": "available_from",
     "layer": "form4", "owner_workflow": "sec_form4_daily_refresh.yml", "cadence_days": 5},
    {"name": "form4_transactions", "path": "data_pit/sec/form4_transactions.parquet",
     "kind": "parquet", "ticker_col": "issuer_ticker", "date_col": "available_from",
     "layer": "form4", "owner_workflow": "sec_form4_daily_refresh.yml", "cadence_days": 5},
    {"name": "top_manager_cohorts", "path": "data_pit/sec/pit_top_manager_cohorts.parquet",
     "kind": "parquet", "ticker_col": "manager_cik", "date_col": "cohort_date",
     "layer": "top7", "owner_workflow": "post_disclosure_alpha_pipeline.yml", "cadence_days": 100},
    {"name": "top_manager_follow_events", "path": "data_pit/sec/top_manager_13f_follow_events.parquet",
     "kind": "parquet", "ticker_col": "ticker", "date_col": "available_from_ts",
     "layer": "top7", "owner_workflow": "post_disclosure_alpha_pipeline.yml", "cadence_days": 100},
    {"name": "top_manager_discovery_signals", "path": "data_pit/sec/top_manager_discovery_signals.parquet",
     "kind": "parquet", "ticker_col": "ticker", "date_col": "rebalance_date",
     "layer": "top7", "owner_workflow": "full_rebuild_manual.yml", "cadence_days": 40},
    {"name": "post_disclosure_labels", "path": "data_pit/sec/post_disclosure_alpha_labels.parquet",
     "kind": "parquet", "ticker_col": "ticker", "date_col": "available_from",
     "layer": "post_disclosure", "owner_workflow": "post_disclosure_alpha_pipeline.yml", "cadence_days": 100},
    {"name": "companyfacts_zip", "path": "data_raw/free/sec/companyfacts.zip",
     "kind": "zip", "layer": "fundamentals", "owner_workflow": "free_data_daily_update.yml", "cadence_days": 7},
    {"name": "sec_company_tickers_reference", "path": "data_pit/free/sec_company_tickers.parquet",
     "kind": "parquet", "ticker_col": "ticker", "date_col": "available_from",
     "layer": "sec_identity_reference", "owner_workflow": "free_historical_data_backfill.yml", "cadence_days": 7},
    {"name": "av_listing_status", "path": "data_pit/free/av_listing_status.parquet",
     "kind": "parquet", "ticker_col": "symbol", "date_col": "collected_at_utc",
     "layer": "listing_lifecycle", "owner_workflow": "free_data_lake_bootstrap.yml", "cadence_days": 31},
    {"name": "fmp_earnings_calendar_history", "path": "data_pit/events/earnings_calendar_history.parquet",
     "kind": "parquet", "ticker_col": "ticker", "date_col": "event_date",
     "layer": "earnings_events", "owner_workflow": "free_data_lake_bootstrap.yml", "cadence_days": 31},
    {"name": "forward_earnings_estimate_snapshots", "path": "data_pit/events/earnings_estimates",
     "kind": "dir", "file_glob": "estimates_*.parquet", "layer": "forward_estimates",
     "owner_workflow": "earnings_estimates_daily.yml", "cadence_days": 4},
    {"name": "forward_estimate_collection_universe", "path": "data_pit/events/earnings_estimates/collection_universe.csv",
     "kind": "csv", "ticker_col": "ticker", "date_col": "", "layer": "forward_estimates",
     "owner_workflow": "earnings_estimates_daily.yml", "cadence_days": 14},
    {"name": "forward_estimate_collection_checkpoint", "path": "data_pit/events/earnings_estimates/collection_checkpoint.json",
     "kind": "json", "layer": "forward_estimates", "owner_workflow": "earnings_estimates_daily.yml", "cadence_days": 4},
    {"name": "forward_earnings_revision_signals", "path": "data_pit/events/earnings_revision_signals.parquet",
     "kind": "parquet", "ticker_col": "ticker", "date_col": "available_from",
     "layer": "forward_estimates", "owner_workflow": "earnings_estimates_daily.yml", "cadence_days": 4},
    # --- ETF ---
    {"name": "etf_holdings", "path": "data_pit/etf_holdings/etf_holdings.parquet",
     "kind": "parquet", "ticker_col": "holding_ticker", "date_col": "available_from",
     "layer": "etf", "owner_workflow": "etf_holdings_monthly_refresh.yml", "cadence_days": 40},
    {"name": "etf_nport_history", "path": "data_pit/etf_holdings/etf_holdings_nport_history.parquet",
     "kind": "parquet", "ticker_col": "holding_ticker", "date_col": "available_from",
     "layer": "etf", "owner_workflow": "etf_holdings_monthly_refresh.yml", "cadence_days": 40},
    # --- macro (current values, forward series, fiscal) ---
    {"name": "cache_macro_fred", "path": "cache_macro",
     "kind": "dir", "file_glob": "fred_*.parquet", "layer": "macro_current",
     "owner_workflow": "free_data_daily_update.yml", "cadence_days": 4},
    {"name": "daily_macro_snapshots", "path": "data_pit/macro",
     "kind": "dir", "file_glob": "snapshot_*.json", "layer": "macro_current",
     "owner_workflow": "daily_operating_selection_refresh.yml", "cadence_days": 4},
    {"name": "fred_forward_series", "path": "data_pit/macro/series",
     "kind": "dir", "layer": "macro_extended", "owner_workflow": "free_data_daily_update.yml", "cadence_days": 4},
    {"name": "fiscal_series", "path": "data_pit/fiscal",
     "kind": "dir", "layer": "macro_extended", "owner_workflow": "free_data_daily_update.yml", "cadence_days": 7},
    {"name": "earnings_dates_8k", "path": "data_pit/events/earnings_8k",
     "kind": "dir", "layer": "earnings_events", "owner_workflow": "free_data_daily_update.yml", "cadence_days": 4},
    # --- prices ---
    {"name": "price_cache_manifest", "path": "data_raw/free/prices/replay_price_cache_manifest.json",
     "kind": "json", "layer": "prices", "owner_workflow": "after_close_daily.yml", "cadence_days": 4},
    {"name": "price_cache_dir", "path": "cache_prices",
     "kind": "dir", "layer": "prices", "owner_workflow": "after_close_daily.yml", "cadence_days": 4},
    # --- materialised candidate / scored books ---
    {"name": "scored_latest", "path": "outputs/scored_latest.csv",
     "kind": "csv", "ticker_col": "ticker", "date_col": "", "layer": "scored",
     "owner_workflow": "full_rebuild_manual.yml", "cadence_days": 14},
    {"name": "candidate_replay_book", "path": "outputs/reports/candidate_replay_book.csv",
     "kind": "csv", "ticker_col": "ticker", "date_col": "rebalance_date", "layer": "candidate",
     "owner_workflow": "full_rebuild_manual.yml", "cadence_days": 14},
    {"name": "sec_enriched_candidate_book", "path": "outputs/sec_enriched_candidate_replay/candidate_replay_book_sec_enriched.csv",
     "kind": "csv", "ticker_col": "ticker", "date_col": "rebalance_date", "layer": "enriched_candidate",
     "owner_workflow": "full_rebuild_manual.yml", "cadence_days": 14},
]


def repo_path(value: str | Path) -> Path:
    p = Path(value)
    return p if p.is_absolute() else REPO_ROOT / p


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _age_days(modified_utc: Optional[datetime]) -> Optional[float]:
    if modified_utc is None:
        return None
    return round((now_utc() - modified_utc).total_seconds() / 86400.0, 3)


def _load_frame(path: Path, kind: str, max_rows: int = 0) -> Optional[pd.DataFrame]:
    try:
        if kind == "parquet":
            return pd.read_parquet(path)
        if kind == "csv":
            return pd.read_csv(path, low_memory=False, nrows=(max_rows or None))
        if kind == "jsonl_gzip":
            return pd.read_json(path, lines=True, compression="gzip", convert_dates=False)
    except Exception:
        return None
    return None


def _observed_dates(values: pd.Series, date_format: str | None = None) -> pd.Series:
    # Numeric YYYYMMDD / epoch values need an explicit recipe. Otherwise pandas
    # can silently turn them into 1970 nanoseconds and invent historical coverage.
    if date_format:
        return pd.to_datetime(values.astype("string"), format=date_format, errors="coerce", utc=True)
    def unambiguous(value: Any) -> Any:
        if isinstance(value, (date, datetime, pd.Timestamp)):
            return value
        if isinstance(value, str) and re.match(r"^\d{4}-\d{2}-\d{2}(?:$|[T ])", value):
            return value
        return None
    safe = values.map(unambiguous)
    return pd.to_datetime(safe, format="mixed", errors="coerce", utc=True)


def _frame_coverage(frame: pd.DataFrame, spec: dict[str, Any]) -> dict[str, Any]:
    dcol = spec.get("date_col")
    coverage: dict[str, Any] = {
        "state": "UNKNOWN", "date_column": dcol or None,
        "date_role": spec.get("date_role", "UNSPECIFIED"),
        "expected_sessions_verified": False, "internal_gaps": "UNKNOWN",
    }
    if not dcol or dcol not in frame.columns:
        coverage["reason"] = "NO_DECLARED_DATE_COLUMN"
        return coverage
    dates = _observed_dates(frame[dcol], spec.get("date_format"))
    valid = dates.dropna()
    coverage["valid_date_rows"] = int(valid.size)
    coverage["invalid_or_missing_date_rows"] = int(dates.isna().sum())
    if valid.empty:
        coverage["reason"] = "NO_PARSEABLE_DATES"
        return coverage
    coverage.update(state="OBSERVED_ROWS_ONLY", start=valid.min().isoformat(),
                    end=valid.max().isoformat(), distinct_dates=int(valid.nunique()))
    identity_cols = spec.get("identity_cols") or ([spec["ticker_col"]] if spec.get("ticker_col") else [])
    if identity_cols and all(column in frame.columns for column in identity_cols):
        identities = frame[identity_cols].copy()
        identities["_observed_date"] = dates
        # Missing identity is not a security called "nan"; disclose it separately.
        present = identities[identity_cols].notna().all(axis=1)
        coverage["missing_identity_rows"] = int((~present).sum())
        groups = identities.loc[present].groupby(identity_cols, sort=True, dropna=False)
        coverage["identity_columns"] = identity_cols
        coverage["identity_count"] = int(groups.ngroups)
        coverage["entities"] = []
        for key, rows in groups:
            if len(coverage["entities"]) >= 2000:
                break
            values = key if isinstance(key, tuple) else (key,)
            observed = rows["_observed_date"].dropna()
            coverage["entities"].append({
                "identity": {column: str(value) for column, value in zip(identity_cols, values)},
                "rows": int(len(rows)), "valid_date_rows": int(observed.size),
                "start": observed.min().isoformat() if not observed.empty else None,
                "end": observed.max().isoformat() if not observed.empty else None,
                "distinct_dates": int(observed.nunique()),
            })
        coverage["entities_truncated"] = groups.ngroups > len(coverage["entities"])
    return coverage


def _inspect_dataset(spec: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    path = repo_path(spec["path"])
    entry["exists"] = path.exists()
    if not entry["exists"]:
        entry["action"] = f"MISSING — expected to be written by {spec['owner_workflow']}"
        return entry
    if (spec["kind"] == "dir") != path.is_dir():
        raise ValueError("dataset_path_kind_mismatch")

    stat = path.stat() if not path.is_dir() else None
    if path.is_dir():
        file_glob = str(spec.get("file_glob") or "").strip()
        files = [p for p in (path.glob(file_glob) if file_glob else path.rglob("*")) if p.is_file()]
        if file_glob:
            entry["file_glob"] = file_glob
        entry["bytes"] = sum(p.stat().st_size for p in files)
        entry["file_count"] = len(files)
        if not files:
            entry["modified_utc"] = None
            entry["age_days"] = None
            entry["freshness"] = "unknown"
            entry["status"] = "empty"
            entry["action"] = f"EMPTY — no {file_glob or 'data'} files written by {spec['owner_workflow']}"
            return entry
        mtime = max((p.stat().st_mtime for p in files), default=None)
    else:
        entry["bytes"] = stat.st_size
        mtime = stat.st_mtime
    modified = datetime.fromtimestamp(mtime, tz=timezone.utc) if mtime else None
    entry["modified_utc"] = modified.isoformat() if modified else None
    entry["age_days"] = _age_days(modified)

    # Freshness verdict
    age = entry.get("age_days")
    if age is None:
        entry["freshness"] = "unknown"
    elif modified > now_utc():
        entry["freshness"] = "unknown"
        entry["clock_issue"] = "FUTURE_FILESYSTEM_MTIME"
    elif age > float(spec["cadence_days"]):
        entry["freshness"] = "STALE"
    else:
        entry["freshness"] = "fresh"

    if spec["kind"] == "zip":
        with zipfile.ZipFile(path) as z:
            entry["zip_member_count"] = len(z.namelist())
            # Listing a central directory is not a payload hash/CRC verification.
            entry["archive_member_bytes_verified"] = False
        if not entry["zip_member_count"]:
            entry.update(status="empty", action="EMPTY — archive has no members")
            return entry
    elif spec["kind"] == "json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        entry["json_keys"] = sorted(payload)[:20] if isinstance(payload, dict) else None
        if isinstance(payload, dict) and "end" in payload:
            entry["manifest_end"] = payload.get("end")
        if isinstance(payload, dict) and "common_coverage_end" in payload:
            # end is the newest bar of any ticker; this is the oldest last bar.
            entry["manifest_common_coverage_end"] = payload.get("common_coverage_end")
    elif spec["kind"] in ("parquet", "csv", "jsonl_gzip"):
        frame = _load_frame(path, spec["kind"])
        if frame is None:
            entry["status"] = "unreadable"
            entry["action"] = "file present but could not be parsed"
            return entry
        entry["row_count"] = int(len(frame))
        entry["columns"] = list(map(str, frame.columns))[:60]
        entry["n_columns"] = int(frame.shape[1])
        tcol = spec.get("ticker_col")
        if tcol and tcol in frame.columns:
            entry["ticker_count"] = int(frame[tcol].dropna().astype(str).nunique())
        coverage = _frame_coverage(frame, spec)
        entry["observed_coverage"] = coverage
        # Retain legacy keys for readers, while naming the actual column/role.
        if coverage["state"] == "OBSERVED_ROWS_ONLY":
            entry["available_from_min"] = coverage["start"]
            entry["available_from_max"] = coverage["end"]
        if "valid_date_rows" in coverage:
            entry["available_from_nonnull_ratio"] = round(coverage["valid_date_rows"] / max(len(frame), 1), 4)
        if entry.get("row_count", 0) == 0:
            entry["status"] = "empty"
            entry["action"] = f"EMPTY — {spec['owner_workflow']} ran but produced no rows"
            return entry
    elif spec["kind"] != "dir":
        raise ValueError("unsupported_dataset_kind")

    entry["status"] = "ok"
    return entry


def inspect_dataset(spec: dict[str, Any]) -> dict[str, Any]:
    entry: dict[str, Any] = {
        key: spec[key] for key in ("name", "layer", "path", "kind", "owner_workflow", "cadence_days")
    }
    entry.update(exists=None, status="missing", freshness_basis="FILESYSTEM_MTIME_ONLY",
                 data_currentness_verified=False)
    try:
        return _inspect_dataset(spec, entry)
    except (OSError, ValueError, TypeError, KeyError, zipfile.BadZipFile) as exc:
        # Isolate a broken feed. Never convert it to a healthy empty/default feed,
        # and never erase other datasets' independently inspected coverage.
        entry.update(status="unreadable", error_type=type(exc).__name__,
                     action="UNREADABLE — verify retained bytes with the owning Reader before requesting collection")
        return entry


def build_catalog() -> dict[str, Any]:
    datasets = [inspect_dataset(s) for s in DATASETS]
    missing = [d["name"] for d in datasets if d["status"] == "missing"]
    empty = [d["name"] for d in datasets if d["status"] == "empty"]
    unreadable = [d["name"] for d in datasets if d["status"] == "unreadable"]
    stale = [d["name"] for d in datasets if d.get("freshness") == "STALE"]
    clock_issues = [d["name"] for d in datasets if d.get("clock_issue")]
    by_layer: dict[str, list[str]] = {}
    for d in datasets:
        by_layer.setdefault(d["layer"], []).append(d["name"])
    health = "ok"
    if missing or empty or unreadable or stale or clock_issues:
        health = "DEGRADED"
    return {
        "generated_utc": now_utc().isoformat(),
        "scope": "LOCAL_WORKFLOW_OUTPUT_DIAGNOSTIC",
        "research_access_index": "docs/research_data_access.json",
        "data_currentness_verified": False,
        "source_admission": False,
        "pit_verified": False,
        "health": health,
        "n_datasets": len(datasets),
        "missing": missing,
        "empty": empty,
        "unreadable": unreadable,
        "stale": stale,
        "clock_issues": clock_issues,
        "layers": by_layer,
        "datasets": datasets,
    }


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", default="data/catalog.json")
    p.add_argument("--print-summary", action="store_true")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    catalog = build_catalog()
    out = repo_path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(catalog, indent=2, default=str) + "\n", encoding="utf-8")
    print(f"[data-catalog] health={catalog['health']}  datasets={catalog['n_datasets']}  "
          f"missing={len(catalog['missing'])}  empty={len(catalog['empty'])}  stale={len(catalog['stale'])}")
    for d in catalog["datasets"]:
        flag = d["status"] if d["status"] != "ok" else d.get("freshness", "")
        if flag and flag not in ("ok", "fresh"):
            print(f"  {flag:10s} {d['layer']:18s} {d['name']:28s} <- {d['owner_workflow']}")
    print(f"[data-catalog] wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
