#!/usr/bin/env python3
"""Prepare isolated SEC financial inputs using the existing collectors/readers.

Default operation is offline. --download explicitly uses the existing SEC
downloaders inside a temporary bundle, never an operating cache or Drive.
Preparation receipts are evidence, not owner grants or transaction markers.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from r1000_config import EngineConfig, SEC_COMPANYFACTS_MEMBER_RE
from tools import refresh_companyfacts_bulk as bulk
from tools.research_data_access import clock

SCHEMA = "sec-financial-preparation-v1"
CF_OBJECT = "ds.us.sec.companyfacts-bulk"
CF_PATH = "data_raw/free/sec/companyfacts.zip"
FSDS_URL = "https://www.sec.gov/files/dera/data/financial-statement-data-sets/"
SUB_COLUMNS = {"adsh", "cik", "period", "fy", "fp", "accepted", "form", "name"}
NUM_COLUMNS = {"adsh", "tag", "ddate", "qtrs", "uom", "value"}


class PreparationError(ValueError):
    """Only adapter-owned reason codes are safe for the public CLI summary."""


def require(ok, reason):
    if not ok:
        raise PreparationError(reason)


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def regular_path(path, *, exists=True):
    path = Path(path).absolute()
    require(not any(p.is_symlink() for p in (path, *path.parents)), "symlink_path")
    if exists:
        require(path.is_file(), "regular_file_required")
    return path.resolve()


def archive_identity(path):
    path = regular_path(path)
    return {"bytes": path.stat().st_size, "sha256": sha(path)}


def inspect_companyfacts(path):
    before = archive_identity(path)
    require(before["bytes"] >= bulk.MIN_VALID_BYTES, "companyfacts_size_floor")
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        require(len(names) >= 1000 and len(set(names)) == len(names), "companyfacts_member_count_or_duplicates")
        require(archive.testzip() is None, "companyfacts_crc")
        mapping = {}
        for name in names:
            match = SEC_COMPANYFACTS_MEMBER_RE.search(name.replace("\\", "/"))
            if match:
                cik = match.group(1).zfill(10)
                require(cik not in mapping, "companyfacts_duplicate_cik")
                mapping[cik] = name
        require(len(mapping) >= 1000, "companyfacts_cik_member_count")
    require(archive_identity(path) == before, "archive_changed_during_validation")
    return {**before, "zip_crc_valid": True, "member_count": len(names), "cik_member_count": len(mapping)}


def freshness(identity, receipt, now, *, object_id, source_url, max_age_days=None):
    """A filesystem mtime or today's validation never supplies collection time."""
    if receipt is None:
        return {"status": "DUE_UNVERIFIED", "downloaded_at": None, "age_seconds": None}
    require(isinstance(receipt, dict), "source_receipt_object_required")
    require(receipt.get("schema") == "sec-financial-source-receipt-v1" and
            receipt.get("object_id") == object_id and receipt.get("source_url") == source_url,
            "source_receipt_identity")
    require(all(receipt.get(key) == identity[key] for key in ("bytes", "sha256")), "source_receipt_hash")
    downloaded, validated = clock(receipt.get("downloaded_at")), clock(receipt.get("validated_at"))
    require(downloaded <= validated <= now, "source_receipt_clock")
    age = (now - downloaded).total_seconds()
    status = "SKIP_VERIFIED_ARCHIVE" if max_age_days is None else (
        "SKIP_FRESH" if age < max_age_days * 86400 else "DUE")
    return {"status": status, "downloaded_at": receipt["downloaded_at"], "age_seconds": age}


def engine_config():
    # Credentials are neither needed nor inherited/serialized for this path.
    return EngineConfig(fred_api_key="", alpha_vantage_api_key="")


def validate_ciks(ciks):
    require(isinstance(ciks, list) and ciks and len(ciks) == len(set(ciks)) and
            all(isinstance(c, str) and re.fullmatch(r"[0-9]{10}", c) and int(c) > 0 for c in ciks),
            "explicit_unique_ciks_required")


def companyfacts_binding(path, ciks, scratch):
    import r1000_pipeline as engine
    validate_ciks(ciks)
    cfg = engine_config()
    cfg.sec_companyfacts_bulk_path = str(path.resolve())
    cfg.use_sec_companyfacts_bulk_local = True
    paths = {"base": scratch, "data_raw": scratch / "data_raw", "cache_sec_actual": scratch / "cache_sec_actual"}
    paths["cache_sec_actual"].mkdir(parents=True)
    candidates = engine.companyfacts_bulk_store_candidates(cfg, paths)
    require(candidates[0].resolve() == path.resolve(), "engine_first_candidate_mismatch")
    # This isolated generation has never been an engine cache-key. A stale
    # memoized member map must not be reused after a caller replaces bytes.
    engine._COMPANYFACTS_BULK_MEMBER_MAP_CACHE.pop(str(path.resolve()), None)
    mapping = engine.companyfacts_bulk_member_map(path)
    missing = sorted(set(ciks) - set(mapping))
    require(not missing, "requested_ciks_missing_from_bound_archive")
    with zipfile.ZipFile(path) as archive:
        for cik in ciks:
            payload = engine.load_local_companyfacts_bulk_payload(paths, path, mapping, cik, zf=archive)
            identity = str(payload.get("cik", ""))
            require(identity.isdigit() and identity.zfill(10) == cik and
                    isinstance(payload.get("facts"), dict) and bool(payload["facts"]),
                    "requested_companyfacts_payload_invalid")
    return {"requested_cik_count": len(ciks), "bound_cik_count": len(ciks), "unbound_ciks": [],
            "consumer": "companyfacts_bulk_store_candidates/load_local_companyfacts_bulk_payload",
            "status": "OFFLINE_BOUND_ARCHIVE_READ_VERIFIED", "fallback_used": False,
            "financial_feature_coverage_verified": False, "runtime_consumer_ack": "NOT_VERIFIED"}


def inspect_fsds(path, year, quarter, now):
    import pandas as pd
    import r1000_pipeline as engine
    before = archive_identity(path)
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)) and {"sub.txt", "num.txt"}.issubset(names), "fsds_members")
        require(archive.testzip() is None, "fsds_crc")
        sub, num = engine.read_fsds_tables(path)
    require(SUB_COLUMNS.issubset(sub.columns) and NUM_COLUMNS.issubset(num.columns), "fsds_schema")
    require(not sub.empty and not num.empty, "fsds_empty")
    ciks = pd.to_numeric(sub["cik"], errors="coerce")
    require(ciks.map(lambda x: pd.notna(x) and math.isfinite(x) and 0 < x <= 9999999999 and
                     float(x).is_integer()).all(), "fsds_invalid_cik")
    require(sub["adsh"].is_unique and sub["adsh"].astype(str).str.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}").all(),
            "fsds_accession_identity")
    require(set(num["adsh"]).issubset(set(sub["adsh"])), "fsds_orphan_numeric_rows")
    raw_accepted = sub["accepted"].astype("string")
    require(raw_accepted.str.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?",
                                     na=False).all(), "fsds_accepted_precision")
    accepted = pd.to_datetime(raw_accepted, format="ISO8601", errors="coerce")
    period, ddate = engine._parse_fsds_report_dates(sub["period"]), engine._parse_fsds_report_dates(num["ddate"])
    require(accepted.notna().all() and period.notna().all() and ddate.notna().all(), "fsds_invalid_dates")
    require(accepted.dt.date.max() <= now.date(), "fsds_future_acceptance")
    require(accepted.dt.year.eq(year).all() and accepted.dt.quarter.eq(quarter).all(), "fsds_filing_quarter_mismatch")
    prepared_sub, prepared_num = engine.prep_sub(sub), engine.prep_num(num)
    require(not prepared_sub.empty, "fsds_no_engine_filings")
    require(prepared_sub["cik"].astype("string").str.fullmatch(r"[0-9]{10}", na=False).all(), "fsds_engine_cik_invalid")
    values, quarters = prepared_num["value"], prepared_num["qtrs"]
    present = num["value"].astype("string").str.strip().notna() & num["value"].astype("string").str.strip().ne("")
    finite_values = values.map(lambda x: pd.notna(x) and math.isfinite(x))
    valid_quarters = quarters.map(lambda x: pd.notna(x) and math.isfinite(x) and x >= 0 and float(x).is_integer())
    require((~present | finite_values).all() and valid_quarters.all(), "fsds_invalid_numeric_rows")
    usable = finite_values & prepared_num["adsh"].isin(prepared_sub["adsh"])
    require(usable.any(), "fsds_no_engine_numeric_rows")
    expected = accepted.loc[prepared_sub.index]
    require((prepared_sub["accepted"] == expected).all(), "fsds_engine_acceptance_precision_changed")
    require(archive_identity(path) == before, "archive_changed_during_validation")
    return {**before, "zip_crc_valid": True, "sub_rows": len(sub), "num_rows": len(num),
            "engine_sub_rows": len(prepared_sub), "engine_num_rows": len(prepared_num),
            "engine_valid_numeric_rows": int(usable.sum()), "missing_numeric_values": int((~present).sum()),
            "accepted_parseable_count": len(accepted), "accepted_invalid_count": 0,
            "accepted_min": accepted.min().isoformat(), "accepted_max": accepted.max().isoformat(),
            "accepted_timezone_semantics": "original SEC naive clock; no UTC conversion or first-publication claim",
            "period_min": period.min().date().isoformat(), "period_max": period.max().date().isoformat(),
            "ddate_min": ddate.min().date().isoformat(), "ddate_max": ddate.max().date().isoformat(),
            "consumer": "read_fsds_tables/prep_sub/prep_num", "runtime_consumer_ack": "NOT_VERIFIED"}


def verify_prepared(output):
    output = Path(output)
    manifest = json.loads(regular_path(output / "preparation.json").read_bytes())
    require(manifest.get("schema") == SCHEMA and manifest.get("status") == "PREPARED_NOT_ACTIVATED" and
            manifest.get("production_activation_allowed") is False and manifest.get("historical_pit_certified") is False and
            manifest.get("canonical_cache_updated") is False and manifest.get("remote_write_performed") is False,
            "preparation_authority")
    kind = manifest.get("kind")
    require(kind in {"companyfacts", "fsds"}, "preparation_kind")
    if kind == "companyfacts":
        archive_relative = CF_PATH
    else:
        year, quarter = manifest.get("requested_year"), manifest.get("requested_quarter")
        require(type(year) is int and year >= 2009 and type(quarter) is int and 1 <= quarter <= 4, "preparation_quarter")
        archive_relative = f"cache_fsds/{year}q{quarter}.zip"
    files = manifest.get("files")
    require(isinstance(files, list) and files and all(isinstance(row, dict) for row in files), "preparation_files_required")
    paths = [row.get("path") for row in files]
    require(all(isinstance(p, str) for p in paths) and len(set(paths)) == len(paths) and
            set(paths) in ({archive_relative}, {archive_relative, "source_receipt.json"}), "preparation_file_scope")
    receipt_expected = (
        manifest.get("source_receipt_identity") is not None
        or manifest.get("download_attempted") is True
    )
    require(receipt_expected == ("source_receipt.json" in paths), "preparation_receipt_scope")
    expected = {"preparation.json"}
    for row in files:
        rel = Path(row["path"])
        require(not rel.is_absolute() and ".." not in rel.parts, "preparation_file_path")
        path = regular_path(output / rel)
        require(archive_identity(path) == {key: row[key] for key in ("bytes", "sha256")}, "preparation_file_hash")
        expected.add(rel.as_posix())
    require(archive_identity(output / archive_relative) == {key: manifest["inspection"][key] for key in ("bytes", "sha256")},
            "preparation_inspection_hash")
    require(not any(p.is_symlink() for p in output.rglob("*")) and
            {p.relative_to(output).as_posix() for p in output.rglob("*") if p.is_file()} == expected,
            "preparation_inventory")
    return manifest


def prepare(*, kind, output_dir, source=None, source_receipt=None, ciks=None, year=None, quarter=None,
            download=False, now_utc=None):
    require(kind in {"companyfacts", "fsds"}, "preparation_kind")
    now = clock(now_utc) if now_utc else datetime.now(timezone.utc)
    require(now <= datetime.now(timezone.utc), "future_preparation_clock")
    output = regular_path(output_dir, exists=False)
    require(not output.exists(), "output_generation_already_exists")
    require(not output.is_relative_to(ROOT) or output.is_relative_to(ROOT / "outputs/data_refresh_prepare"),
            "active_repository_path_forbidden")
    source = regular_path(source) if source else None
    receipt_path = regular_path(source_receipt) if source_receipt else None
    require(not receipt_path or source, "receipt_without_source")
    require(source is not None or download, "offline_source_required")
    require(not download or (source is None and receipt_path is None and now_utc is None), "download_source_clock_conflict")
    for path in (source, receipt_path):
        require(path is None or not path.is_relative_to(output), "source_output_overlap")
    source_id = archive_identity(source) if source else None
    receipt_id = archive_identity(receipt_path) if receipt_path else None
    receipt = json.loads(receipt_path.read_bytes()) if receipt_path else None
    require(receipt_path is None or isinstance(receipt, dict), "source_receipt_object_required")
    if kind == "companyfacts":
        require(year is None and quarter is None, "companyfacts_quarter_not_applicable")
        validate_ciks(ciks)
        relative, object_id, url = CF_PATH, CF_OBJECT, bulk.SEC_BULK_URL
    else:
        require(ciks is None and type(year) is int and type(quarter) is int and 2009 <= year and 1 <= quarter <= 4,
                "fsds_quarter_required")
        require((year, quarter) <= (now.year, (now.month - 1) // 3 + 1), "future_fsds_quarter")
        relative = f"cache_fsds/{year}q{quarter}.zip"
        object_id, url = f"ds.us.sec.fsds.{year}q{quarter}", FSDS_URL + f"{year}q{quarter}.zip"
        require(source is None or source.name == f"{year}q{quarter}.zip", "fsds_source_quarter_name")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".sec-financial-prepare-", dir=output.parent) as temporary:
        temporary = Path(temporary)
        stage = temporary / "bundle"
        archive_path = stage / relative
        archive_path.parent.mkdir(parents=True)
        if download:
            if kind == "companyfacts":
                bulk.download_with_retry(url, archive_path, bulk.DEFAULT_USER_AGENT)
            else:
                import r1000_pipeline as engine
                downloaded = engine.download_fsds_zip(engine_config(), {"cache_fsds": archive_path.parent}, year, quarter)
                require(downloaded == archive_path, "fsds_download_failed")
            downloaded_at = datetime.now(timezone.utc).isoformat()
        else:
            shutil.copyfile(source, archive_path)
            require(archive_identity(archive_path) == source_id, "source_copy_hash")
            downloaded_at = None
        inspection = inspect_companyfacts(archive_path) if kind == "companyfacts" else inspect_fsds(archive_path, year, quarter, now)
        if download:
            now = datetime.now(timezone.utc)
            receipt = {"schema": "sec-financial-source-receipt-v1", "object_id": object_id, "source_url": url,
                       "downloaded_at": downloaded_at, "validated_at": now.isoformat(),
                       **{key: inspection[key] for key in ("bytes", "sha256")}}
        state = freshness(inspection, receipt, now, object_id=object_id, source_url=url,
                          max_age_days=7 if kind == "companyfacts" else None)
        binding = companyfacts_binding(archive_path, ciks, temporary / "probe") if kind == "companyfacts" else None
        require(archive_identity(archive_path) == {key: inspection[key] for key in ("bytes", "sha256")},
                "prepared_archive_changed_during_probe")
        if source:
            require(archive_identity(source) == source_id, "source_changed_during_preparation")
        if receipt_path:
            require(archive_identity(receipt_path) == receipt_id, "receipt_changed_during_preparation")
        files = [{"path": relative, **archive_identity(archive_path)}]
        if receipt is not None:
            receipt_output = stage / "source_receipt.json"
            receipt_output.write_bytes(encoded(receipt))
            files.append({"path": "source_receipt.json", **archive_identity(receipt_output)})
        binding_config = {"use_sec_companyfacts_bulk_local": True,
                          "sec_companyfacts_bulk_path": str(output / relative)} if kind == "companyfacts" else {
                              "cache_fsds": str(output / "cache_fsds")}
        manifest = {"schema": SCHEMA, "kind": kind, "object_id": object_id, "status": "PREPARED_NOT_ACTIVATED",
                    "source_url": url, "source_identity": source_id, "source_receipt_identity": receipt_id,
                    "validated_at": now.isoformat(), "builder_sha256": sha(__file__), "files": files,
                    "dependency_sha256": {name: sha(ROOT / name) for name in (
                        "r1000_pipeline.py", "r1000_helpers.py", "r1000_config.py",
                        "tools/refresh_companyfacts_bulk.py", "tools/research_data_access.py")},
                    "inspection": inspection, "freshness": state, "binding": binding,
                    "engine_binding_proposal": binding_config, "requested_ciks": ciks,
                    "requested_year": year, "requested_quarter": quarter, "download_attempted": download,
                    "remote_write_performed": False, "canonical_cache_updated": False,
                    "production_activation_allowed": False, "historical_pit_certified": False,
                    "financial_feature_coverage_verified": False, "runtime_consumer_ack": "NOT_VERIFIED",
                    "legacy_direct_download_paths_modified": False}
        (stage / "preparation.json").write_bytes(encoded(manifest))
        verify_prepared(stage)
        stage.rename(output)
    return verify_prepared(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("companyfacts", "fsds"))
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--source")
    parser.add_argument("--source-receipt")
    parser.add_argument("--cik", dest="ciks", action="append")
    parser.add_argument("--year", type=int)
    parser.add_argument("--quarter", type=int)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    try:
        result = prepare(**vars(args))
    except (ValueError, OSError, KeyError, TypeError, RuntimeError, zipfile.BadZipFile) as exc:
        reason = str(exc) if isinstance(exc, PreparationError) else "input_or_transport_validation_failed"
        print(json.dumps({"status": "BLOCKED_SEC_FINANCIAL_PREPARATION", "blocker": reason,
                          "canonical_cache_updated": False}))
        return 2
    print(json.dumps({"status": result["status"], "freshness": result["freshness"]["status"],
                      "canonical_cache_updated": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
