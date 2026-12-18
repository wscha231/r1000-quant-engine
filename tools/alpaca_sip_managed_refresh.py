"""Standing, finite A1 refresh adapter for the existing private SIP primitives.

No new bar downloader, cron, financial ledger, or Source/PIT admission. A real
post-deployment OWNER contract and reviewed account evidence are mandatory.
Absent evidence returns WAIT_OWNER_EVIDENCE before credentials or remote I/O.
"""
from __future__ import annotations

import argparse
from contextlib import nullcontext
from datetime import date, timedelta
import gzip
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import urlencode
import zipfile

from tools import alpaca_sip_campaign as campaign
from tools import alpaca_sip_private_backfill_v1 as capture
from tools import prepare_a1_managed_ohlcv as managed
from tools.twelve_private_capture import OwnerDrive, Refused, decode, digest, encoded, require

REPO = "wscha231/r1000-quant-engine"
WORKFLOW = "free_data_daily_update.yml"
TAG = "A1_MANAGED_SIP_EXECUTION_V1 "
SCHEMA = "a1-managed-sip-maintenance-v1"
KEYS = tuple(campaign.LIMITS)
TOTAL_KEYS = KEYS + ("active_seconds", "dispatches")
PIN_PATHS = ("tools/alpaca_sip_managed_refresh.py", "tools/prepare_a1_managed_ohlcv.py",
             "tools/alpaca_sip_campaign.py", "tools/alpaca_sip_private_backfill_v1.py",
             "tools/twelve_private_capture.py", "tools/configure_macro_research_drive.py",
             "tools/macro_history_sources.py", "tools/run_daily_market_session_gate.py",
             ".github/workflows/free_data_daily_update.yml", "requirements_github.txt")
RECONCILIATION_PIN = "tools/reconcile_a1_managed_close.py"
ROOT = Path(__file__).resolve().parents[1]
MAX_STATE = 2_000_000
JOB = "Managed A1 private OHLCV refresh"
JOB_RESERVATION_SECONDS = 5400  # job timeout, including setup/final artifact
PROVIDER_END_DELAY_MINUTES = 15  # conservative historical SIP, no real-time assumption
MONITOR_BENCHMARK_SESSIONS = 22  # current and prior 20-session relative strength
BENCHMARK_GAP_TASK = "R1000-A1-SPY-QQQ-GAP-20261126"
BENCHMARK_GAP_RUN = "A1 SIP SPY-QQQ November 2026 gap recovery"
BENCHMARK_GAP_TICKERS = {"QQQ", "SPY"}
BENCHMARK_GAP_PARENT = "2026-11-17"
BENCHMARK_GAP_SESSIONS = ("2026-11-18", "2026-11-19", "2026-11-20", "2026-11-23", "2026-11-24")
BENCHMARK_GAP_END = "2026-11-25"  # exclusive
STANDING_SUSPENSIONS = {"AES": ("NYSE", "0000874761"), "TECH": ("Nasdaq", "0000842023")}
BENCHMARK_GAP_CAPS = dict(provider_gets=4, drive_requests=256,
                          drive_bytes=32 * 1024**2, storage_bytes=2 * 1024**2)


class MetadataReader:
    """Bound every GitHub metadata read to this run's original wall deadline."""

    def __init__(self, reader, deadline, clock):
        self.reader, self.deadline, self.clock, self.calls = reader, deadline, clock, 0

    def __call__(self, path):
        require(self.clock() + timedelta(seconds=45) < self.deadline
                and self.calls < 170, "MANAGED_METADATA_BUDGET")
        self.calls += 1
        value = self.reader(path)
        require(self.clock() < self.deadline, "MANAGED_METADATA_BUDGET")
        return value


def sha(value):
    return digest(encoded(value))


def integer(value, lower, upper, reason):
    require(type(value) is int and lower <= value <= upper, reason)
    return value


def reference(value, maximum=16_000_000):
    require(isinstance(value, dict) and set(value) == {"file_id", "sha256", "bytes"}
            and isinstance(value["file_id"], str)
            and re.fullmatch(r"[A-Za-z0-9_-]{10,100}", value["file_id"])
            and isinstance(value["sha256"], str) and managed.SHA.fullmatch(value["sha256"]),
            "MANAGED_REFERENCE")
    integer(value["bytes"], 1, maximum, "MANAGED_REFERENCE_SIZE")
    return value


def private_bytes(drive, folder, ref, maximum=16_000_000):
    reference(ref, maximum)
    drive.check(ref["file_id"], folder, folder=False)
    raw = drive.read(ref["file_id"], ref["bytes"])
    require(len(raw) == ref["bytes"] and digest(raw) == ref["sha256"], "MANAGED_OBJECT_HASH")
    return raw


def execution_scope(control):
    """An absent subset preserves the full policy; a present subset is exact."""
    if "execution_tickers" not in control:
        return None
    value = control["execution_tickers"]
    require(isinstance(value, list) and value
            and len(value) <= control["max_symbols_per_run"], "MANAGED_EXECUTION_SCOPE")
    names = managed.symbols(value)
    require(names <= set(control["authorized_tickers"]), "MANAGED_EXECUTION_SCOPE")
    return names


def retained_qqq_start(control, scope):
    """Allow one retained benchmark only inside a finite, exact execution scope."""
    if "retained_qqq_from_session" not in control:
        return None
    value = control["retained_qqq_from_session"]
    require(isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value),
            "MANAGED_RETAINED_QQQ_WINDOW")
    try:
        start = date.fromisoformat(value)
    except ValueError:
        raise Refused("MANAGED_RETAINED_QQQ_WINDOW") from None
    require(start >= date(2026, 11, 25), "MANAGED_RETAINED_QQQ_WINDOW")
    window = campaign.utc(control["expires_at"]) - campaign.utc(control["not_before"])
    require(timedelta(0) < window <= timedelta(days=14) and 1 <= control["max_runs"] <= 10,
            "MANAGED_RETAINED_QQQ_LIMIT")
    require(scope is not None and len(scope) == control["max_symbols_per_run"] == 608
            and {"SPY", "QQQ"} <= scope and control["backfill_tickers"] == []
            and not control.get("include_previous_close", False)
            and "first_capture_identity" not in control and "cadence" not in control,
            "MANAGED_RETAINED_QQQ_SCOPE")
    caps = dict(provider_gets=1000, drive_requests=6000,
                drive_bytes=512 * 1024**2, storage_bytes=8 * 1024**2)
    require(all(control["per_run_allowance"][key] <= ceiling for key, ceiling in caps.items()),
            "MANAGED_RETAINED_QQQ_LIMIT")
    return value


def required_code_pins(control):
    if {"reviewed_close_continuation", "standing_lifecycle_refs"} & control.keys():
        return (*PIN_PATHS, RECONCILIATION_PIN)
    return PIN_PATHS


def standing_lifecycle_refs(control, scope, retained_start):
    if "standing_lifecycle_refs" not in control:
        return None
    refs = control["standing_lifecycle_refs"]
    require(retained_start is not None and STANDING_SUSPENSIONS.keys() <= scope
            and not ({"reviewed_close_continuation", "same_session_recovery", "budget_renewal",
                      "benchmark_gap_recovery"} & control.keys()), "MANAGED_STANDING_LIFECYCLE_SCOPE")
    require(isinstance(refs, dict) and 1 <= len(refs) <= control["max_runs"],
            "MANAGED_STANDING_LIFECYCLE_REFS")
    last_day = campaign.utc(control["expires_at"]).date().isoformat()
    for session, ref in refs.items():
        require(isinstance(session, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", session),
                "MANAGED_STANDING_LIFECYCLE_SESSION")
        try:
            through = (date.fromisoformat(session) + timedelta(days=1)).isoformat()
        except (ValueError, OverflowError):
            raise Refused("MANAGED_STANDING_LIFECYCLE_SESSION") from None
        require(retained_start <= session <= last_day and expected_sessions(session, through) == {session},
                "MANAGED_STANDING_LIFECYCLE_SESSION")
        reference(ref, 65_536)
    require(all(len({ref[key] for ref in refs.values()}) == len(refs) for key in ("file_id", "sha256")),
            "MANAGED_STANDING_LIFECYCLE_REPLAY")
    return refs


def require_standing_schedule(control, context):
    require("standing_lifecycle_refs" not in control or context.get("event") == "schedule",
            "MANAGED_STANDING_LIFECYCLE_EVENT")


def load_standing_lifecycle(drive, control, bootstrap, refs, session, clock):
    from tools.reconcile_a1_managed_close import verify_suspension_evidence

    require(session in refs, "MANAGED_STANDING_LIFECYCLE_MISSING")
    folder = control["evidence_folder_id"]
    ref = refs[session]
    witness = decode(private_bytes(drive, folder, ref, 65_536))
    require(isinstance(witness, dict)
            and set(witness) == {"schema", "session", "observed_at", "expires_at", "lifecycle"}
            and witness["schema"] == "a1-managed-standing-lifecycle-v1" and witness["session"] == session,
            "MANAGED_STANDING_LIFECYCLE_SESSION")
    names = witness["lifecycle"]
    require(isinstance(names, dict) and names.keys() == STANDING_SUSPENSIONS.keys()
            and all(isinstance(name, dict) and isinstance(name.get("evidence"), list)
                    for name in names.values()), "MANAGED_STANDING_LIFECYCLE_MEMBERS")
    verify_suspension_evidence(names, session)
    identity_refs = bootstrap.get("asset_identity_refs")
    require(isinstance(identity_refs, dict) and STANDING_SUSPENSIONS.keys() <= identity_refs.keys(),
            "MANAGED_STANDING_LIFECYCLE_IDENTITY")
    ids = set()
    for ticker, (venue, cik) in STANDING_SUSPENSIONS.items():
        detail = names[ticker]
        asset_ref = identity_refs[ticker]
        archived = capture.asset_record(private_bytes(drive, folder, asset_ref, 65_536), ticker)
        provider_id = archived["id"].lower()
        require(detail.get("identity_sha256") == asset_ref["sha256"]
                and detail.get("provider_security_id") == provider_id and provider_id not in ids
                and detail.get("asof") == session and detail.get("venue") == venue
                and detail["issuer_cik"] == cik and archived["exchange"] == venue.upper(),
                "MANAGED_STANDING_LIFECYCLE_IDENTITY")
        ids.add(provider_id)
    proof = dict(session=session, target_lifecycle_sha256=ref["sha256"], nontrading=names,
                 observed_at=witness["observed_at"], expires_at=witness["expires_at"])
    require_standing_lifecycle_clock(proof, control, clock())
    return proof


def require_standing_lifecycle_clock(proof, control, now):
    require(isinstance(proof["observed_at"], str) and isinstance(proof["expires_at"], str),
            "MANAGED_STANDING_LIFECYCLE_CLOCK")
    observed = campaign.utc(proof["observed_at"])
    expiry = min(campaign.utc(proof["expires_at"]), campaign.utc(control["expires_at"]))
    require(observed <= now < expiry,
            "MANAGED_STANDING_LIFECYCLE_CLOCK")


def budget_renewal(control):
    """A separate one-slot OWNER proposal, never an inferred budget refund."""
    if "budget_renewal" not in control:
        return None
    value = control["budget_renewal"]
    fields = {"schema", "parent_control_sha256", "parent_checkpoint_sha256",
              "parent_reservations_sha256", "carried_opening_usage", "additional_allowance"}
    require(isinstance(value, dict) and set(value) - {
                "post_parent_refusal", "post_parent_followups", "post_parent_unmetered_debit",
            } == fields
            and value["schema"] == "a1-managed-single-slot-budget-renewal-v1",
            "MANAGED_BUDGET_RENEWAL")
    for key in ("parent_control_sha256", "parent_checkpoint_sha256", "parent_reservations_sha256"):
        require(isinstance(value[key], str) and managed.SHA.fullmatch(value[key]),
                "MANAGED_BUDGET_RENEWAL")
    spec = control.get("reviewed_close_continuation")
    from tools.reconcile_a1_managed_close import (
        continuation_spec, same_session_spec, validate_unmetered_debit,
    )
    continuation_spec(spec)
    require("parent_control" in spec, "MANAGED_BUDGET_RENEWAL_SCOPE")
    recovery = same_session_spec(control)
    proofs = [value["post_parent_refusal"]] if "post_parent_refusal" in value else []
    if "post_parent_followups" in value:
        followups = value["post_parent_followups"]
        require(proofs and isinstance(followups, dict) and set(followups) == {"window_refusal", "lifecycle_only"},
                "MANAGED_BUDGET_RENEWAL_REFUSAL")
        proofs.extend(followups.values())
    if "post_parent_unmetered_debit" in value:
        require(not proofs and recovery is None, "MANAGED_BUDGET_RENEWAL_REFUSAL")
        proofs.extend(validate_unmetered_debit(value, spec))
    for proof in proofs:
        ids = ("run_id", "job_id", "artifact_id")
        require(recovery is None and isinstance(proof, dict) and set(proof) == {*ids, "artifact_sha256"}
                and isinstance(proof["artifact_sha256"], str) and managed.SHA.fullmatch(proof["artifact_sha256"]),
                "MANAGED_BUDGET_RENEWAL_REFUSAL")
        for key in ids:
            integer(proof[key], 1, 2**53 - 1, "MANAGED_BUDGET_RENEWAL_REFUSAL")
    require(all(len({proof[key] for proof in proofs}) == len(proofs) for key in ("run_id", "job_id", "artifact_id")),
            "MANAGED_BUDGET_RENEWAL_REFUSAL")
    parent_checkpoint = spec["parent_checkpoint"] if recovery is None else recovery["failed_checkpoint"]
    require(value["parent_checkpoint_sha256"] == parent_checkpoint["sha256"]
            and type(control.get("max_runs")) is int and control["max_runs"] == 1
            and timedelta(0) < campaign.utc(control["expires_at"]) - campaign.utc(control["not_before"])
                <= timedelta(hours=24), "MANAGED_BUDGET_RENEWAL_SCOPE")
    scope = execution_scope(control)
    require(retained_qqq_start(control, scope) is not None, "MANAGED_BUDGET_RENEWAL_SCOPE")
    for key in ("carried_opening_usage", "additional_allowance"):
        require(isinstance(value[key], dict) and set(value[key]) == set(TOTAL_KEYS)
                and all(type(n) is int and 0 <= n < 2**53 for n in value[key].values()),
                "MANAGED_BUDGET_RENEWAL")
    reserve = dict(control["per_run_allowance"], active_seconds=JOB_RESERVATION_SECONDS, dispatches=1)
    require(value["carried_opening_usage"] == control["opening_usage"]
            and value["additional_allowance"] == reserve
            and all(control["cumulative_ceiling"][key] == control["opening_usage"][key] + reserve[key]
                    for key in TOTAL_KEYS), "MANAGED_BUDGET_RENEWAL_LIMIT")
    return value


def benchmark_gap_recovery(control, scope):
    if "benchmark_gap_recovery" not in control:
        return False
    require(control["benchmark_gap_recovery"] is True and control["task_key"] == BENCHMARK_GAP_TASK
            and scope == BENCHMARK_GAP_TICKERS == set(control["authorized_tickers"])
            and control["max_symbols_per_run"] == 2 and control["max_runs"] == 1
            and control["backfill_tickers"] == [] and not control.get("include_previous_close", False)
            and not {"cadence", "first_capture_identity", "retained_qqq_from_session"} & control.keys(),
            "MANAGED_BENCHMARK_GAP_SCOPE")
    window = campaign.utc(control["expires_at"]) - campaign.utc(control["not_before"])
    allowance = control["per_run_allowance"]
    require(timedelta(0) < window <= timedelta(hours=24)
            and allowance["provider_gets"] == BENCHMARK_GAP_CAPS["provider_gets"]
            and all(0 < allowance[k] <= cap for k, cap in BENCHMARK_GAP_CAPS.items()),
            "MANAGED_BENCHMARK_GAP_LIMIT")
    return True


def benchmark_gap_market_gate(observed):
    from tools.run_daily_market_session_gate import mcal

    schedule = mcal.get_calendar("NYSE").schedule(
        start_date=BENCHMARK_GAP_SESSIONS[0], end_date=BENCHMARK_GAP_SESSIONS[-1])
    require(tuple(schedule.index.strftime("%Y-%m-%d")) == BENCHMARK_GAP_SESSIONS,
            "MANAGED_BENCHMARK_GAP_CALENDAR")
    require(all(campaign.utc(close.isoformat()) + timedelta(minutes=120) <= observed
                for close in schedule.market_close), "MANAGED_BENCHMARK_GAP_UNSETTLED")
    require(provider_endpoint_gate(BENCHMARK_GAP_SESSIONS[-1], observed)["ready"],
            "MANAGED_BENCHMARK_GAP_UNSETTLED")
    return dict(ready=True, session_date=BENCHMARK_GAP_SESSIONS[-1], checked_at_utc=observed.isoformat())


def first_capture_profile(control, now):
    """Optional one-run discovery expectation, never a REST original or right."""
    if "first_capture_identity" not in control:
        return None
    profile = control["first_capture_identity"]
    require(isinstance(profile, dict) and set(profile) in (
                {"schema", "expires_at", "assets"}, {"schema", "expires_at", "assets", "benchmark_window"})
            and profile["schema"] == "a1-managed-first-capture-identity-v1", "MANAGED_FIRST_IDENTITY_PROFILE")
    assets = profile["assets"]
    require(isinstance(assets, dict) and 1 <= len(assets) <= capture.GROUP_SIZE,
            "MANAGED_FIRST_IDENTITY_SCOPE")
    scope = execution_scope(control)
    require(control.get("max_runs") == 1 and type(control.get("max_runs")) is int
            and scope is not None and control.get("max_symbols_per_run") == len(scope)
            and type(control.get("max_symbols_per_run")) is int
            and isinstance(control.get("backfill_tickers"), list)
            and len(control["backfill_tickers"]) == len(assets)
            and set(control["backfill_tickers"]) == set(assets)
            and "cadence" not in control, "MANAGED_FIRST_IDENTITY_SCOPE")
    if "benchmark_window" in profile:
        require(set(assets) == {"QQQ"} and set(assets) <= scope,
                "MANAGED_BENCHMARK_IDENTITY_SCOPE")
    else:
        require(scope == set(assets), "MANAGED_FIRST_IDENTITY_SCOPE")
    start, expiry = campaign.utc(control["not_before"]), campaign.utc(control["expires_at"])
    profile_expiry = campaign.utc(profile["expires_at"])
    ids = set()
    for ticker, expected in assets.items():
        require(isinstance(ticker, str) and capture.SYMBOL.fullmatch(ticker)
                and isinstance(expected, dict) and set(expected) ==
                {"sdk_ref", "observed_at", "symbol", "id", "exchange", "asset_class", "status"},
                "MANAGED_FIRST_IDENTITY_EXPECTATION")
        reference(expected["sdk_ref"], 65536)
        require(expected["symbol"] == ticker and expected["asset_class"] == "us_equity"
                and expected["status"] == "active" and isinstance(expected["exchange"], str)
                and re.fullmatch(r"[A-Z0-9 -]{1,32}", expected["exchange"])
                and isinstance(expected["id"], str) and re.fullmatch(
                    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", expected["id"])
                and expected["id"] not in ids, "MANAGED_FIRST_IDENTITY_EXPECTATION")
        ids.add(expected["id"])
        observed = campaign.utc(expected["observed_at"])
        require(observed <= start <= now < expiry <= profile_expiry <= observed + timedelta(hours=24),
                "MANAGED_FIRST_IDENTITY_WINDOW")
    return assets


def benchmark_sessions(control):
    profile = control.get("first_capture_identity", {})
    if "benchmark_window" not in profile:
        return ()
    window = profile["benchmark_window"]
    require(isinstance(window, dict) and set(window) == {"start", "end"}
            and all(isinstance(day, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", day)
                    for day in window.values()), "MANAGED_BENCHMARK_WINDOW")
    start, end = date.fromisoformat(window["start"]), date.fromisoformat(window["end"])
    require(timedelta(0) < end - start <= timedelta(days=40), "MANAGED_BENCHMARK_WINDOW")
    sessions = sorted(expected_sessions(start.isoformat(), end.isoformat()))
    require(len(sessions) == MONITOR_BENCHMARK_SESSIONS and sessions[0] == start.isoformat()
            and sessions[-1] == (end - timedelta(days=1)).isoformat(), "MANAGED_BENCHMARK_WINDOW")
    return tuple(sessions)


def first_capture_guard(control, meter, clock):
    assets = first_capture_profile(control, clock())
    require(assets is not None and meter.deadline <= campaign.utc(control["expires_at"])
            and clock() < meter.deadline, "MANAGED_FIRST_IDENTITY_DEADLINE")
    meter.remaining_seconds()
    return assets


def retain_identity_original(drive, control, row, sink, phase, started, finished):
    """Expose planned/returned/verified persistence separately, even on failure."""
    record = dict(symbol=row["symbol"], phase=phase, http_status=row["http_status"],
                  request_started_at=started.isoformat(), response_completed_at=finished.isoformat(),
                  supplier_collected_at=row["collected_at_utc"], response_sha256=row["sha256"],
                  persistence_state="NO_RESPONSE_BODY", original_ref=None, readback_verified=False,
                  source_admission=False, pit_verified=False, learning_authority=False)
    sink.append(record)
    if row["response_utf8"] is None:
        return record
    raw = row["response_utf8"].encode("utf-8")
    record.update(persistence_state="WRITE_PLANNED", bytes=len(raw),
                  folder_id=control["evidence_folder_id"], content_addressed_name=digest(raw) + ".json")
    ref = capture.persist_object(drive, control["evidence_folder_id"], raw, ".json")
    record.update(persistence_state="WRITE_REF_RETURNED_UNVERIFIED", original_ref=dict(ref))
    require(private_bytes(drive, control["evidence_folder_id"], ref, 65536) == raw,
            "MANAGED_FIRST_IDENTITY_READBACK")
    record.update(persistence_state="ORIGINAL_READBACK_VERIFIED", readback_verified=True)
    require(started <= campaign.utc(row["collected_at_utc"]) <= finished,
            "MANAGED_FIRST_IDENTITY_RESPONSE_CLOCK")
    return record


def validate_control(control, inventory_sha, policy_sha, now):
    require(isinstance(control, dict) and control.get("schema") == SCHEMA, "MANAGED_CONTROL")
    require(control.get("repository") == REPO
            and control.get("inventory_sha256") == inventory_sha
            and control.get("policy_sha256") == policy_sha, "MANAGED_SCOPE")
    require(isinstance(control.get("task_key"), str)
            and re.fullmatch(r"R1000-[A-Z0-9-]{8,100}", control["task_key"]), "MANAGED_TASK")
    start, expiry = campaign.utc(control.get("not_before")), campaign.utc(control.get("expires_at"))
    require(start <= now < expiry and timedelta(0) < expiry - start <= timedelta(days=31),
            "MANAGED_WINDOW")
    runs = integer(control.get("max_runs"), 1, 40, "MANAGED_RUN_LIMIT")
    integer(control.get("max_symbols_per_run"), 1, managed.MAX_SYMBOLS, "MANAGED_SYMBOL_LIMIT")
    integer(control.get("max_active_seconds_per_run"), 1, 4800, "MANAGED_ACTIVE_LIMIT")
    require(type(control.get("include_previous_close", False)) is bool,
            "MANAGED_ANCHOR_SCOPE")
    require(control.get("private_noncommercial") is True
            and control.get("supplier_rights_verified") is True
            and control.get("source_admission") is False, "WAIT_OWNER_EVIDENCE")
    for key in ("rights_ref", "bootstrap_ref", "opening_evidence_ref"):
        reference(control.get(key), MAX_STATE)
    require(control["opening_evidence_ref"]["sha256"] == control.get("opening_evidence_sha256"),
            "MANAGED_OPENING_EVIDENCE")
    for key in ("owner_sha256", "credential_binding", "opening_evidence_sha256", "source_history_sha256"):
        require(isinstance(control.get(key), str) and managed.SHA.fullmatch(control[key]),
                "MANAGED_IDENTITY_OR_OPENING_PROOF")
    for key in ("private_root_folder_id", "private_data_folder_id", "journal_folder_id", "evidence_folder_id"):
        require(isinstance(control.get(key), str)
                and re.fullmatch(r"[A-Za-z0-9_-]{10,100}", control[key]), "MANAGED_FOLDER")
    require(len({control[k] for k in ("private_root_folder_id", "private_data_folder_id",
                                     "journal_folder_id", "evidence_folder_id")}) == 4, "MANAGED_FOLDER_ALIAS")
    for field in ("opening_usage", "per_run_allowance", "cumulative_ceiling"):
        keys = KEYS if field == "per_run_allowance" else TOTAL_KEYS
        require(isinstance(control.get(field), dict) and set(control[field]) == set(keys), "MANAGED_BUDGET")
        for key in keys:
            integer(control[field][key], 0, 2**53 - 1, "MANAGED_BUDGET")
    for key in KEYS:
        # Fully reserve every slot, including failed bootstrap/final publication.
        # These are explicit caller numbers, never a new inferred grant/refund.
        require(control["per_run_allowance"][key] <= campaign.LIMITS[key]
                and control["opening_usage"][key] + runs * control["per_run_allowance"][key]
                <= control["cumulative_ceiling"][key], "MANAGED_CUMULATIVE_RESERVATION")
    require(control["opening_usage"]["active_seconds"] + runs * JOB_RESERVATION_SECONDS
            <= control["cumulative_ceiling"]["active_seconds"]
            and control["opening_usage"]["dispatches"] + runs
            <= control["cumulative_ceiling"]["dispatches"], "MANAGED_CUMULATIVE_RESERVATION")
    require(isinstance(control.get("backfill_tickers"), list)
            and managed.symbols(control["backfill_tickers"]) <= set(control.get("authorized_tickers", []))
            and managed.symbols(control.get("authorized_tickers")), "MANAGED_TICKER_SCOPE")
    scope = execution_scope(control)
    benchmark_gap_recovery(control, scope)
    retained_start = retained_qqq_start(control, scope)
    standing_lifecycle_refs(control, scope, retained_start)
    if "reviewed_close_continuation" in control:
        require(retained_start is not None and runs == 1, "MANAGED_REVIEWED_CLOSE_SCOPE")
        from tools.reconcile_a1_managed_close import continuation_spec
        target = continuation_spec(control["reviewed_close_continuation"])
        through = (date.fromisoformat(target) + timedelta(days=1)).isoformat()
        require(target >= retained_start and expected_sessions(target, through) == {target},
                "MANAGED_REVIEWED_CLOSE_SESSION")
    first_capture_profile(control, now)
    benchmark_sessions(control)
    if "cadence" in control:
        cadence = managed.cadence_contract(control["cadence"],
            not_before=control["not_before"], expires_at=control["expires_at"])
        reference(cadence["roster_ref"], MAX_STATE)
        pins = []
        for ref in cadence["source_refs"]:
            reference(ref, MAX_STATE)
            pins.append(ref["sha256"])
        require(len(set(pins)) == len(pins)
                and sum(r["bytes"] for r in cadence["source_refs"]) <= 16 * 1024 * 1024,
                "CADENCE_PROOF_BOUND")
    require(isinstance(control.get("deployment"), dict)
            and set(control.get("code_pins", {})) == set(required_code_pins(control))
            and all(isinstance(h, str) and managed.SHA.fullmatch(h)
                    for h in control["code_pins"].values()), "MANAGED_DEPLOYMENT")
    if "same_session_recovery" in control:
        from tools.reconcile_a1_managed_close import same_session_spec
        same_session_spec(control)
    budget_renewal(control)
    # The actual comment ID is returned by GitHub after posting. Excluding only
    # that locator avoids predicting an ID or editing an immutable approval.
    return sha({k: v for k, v in control.items() if k != "approval_reference"})


def owner_grant(control, control_sha, gh, now):
    match = re.fullmatch(re.escape(managed.A0) + r"#issuecomment-([0-9]+)",
                         control.get("approval_reference", ""))
    require(match is not None, "MANAGED_OWNER_GRANT")
    c = gh(f"repos/{REPO}/issues/comments/{match[1]}")
    require(c.get("id") == int(match[1]) and c.get("author_association") == "OWNER"
            and c.get("user", {}).get("type") == "User"
            and c.get("issue_url") == f"https://api.github.com/repos/{REPO}/issues/448"
            and c.get("created_at") == c.get("updated_at"), "MANAGED_IMMUTABLE_OWNER_GRANT")
    created = campaign.utc(c.get("created_at"))
    require(campaign.utc(control["not_before"]) <= created <= now, "MANAGED_OWNER_CLOCK")
    lines = [line[len(TAG):] for line in c.get("body", "").splitlines() if line.startswith(TAG)]
    require(len(lines) == 1 and len(lines[0]) <= 4096, "MANAGED_OWNER_GRANT")
    record = decode(lines[0].encode())
    expected = dict(control_sha256=control_sha,
                    rights_sha256=control["rights_ref"]["sha256"],
                    opening_evidence_sha256=control["opening_evidence_sha256"],
                    expires_at=control["expires_at"],
                    private_retention_reviewed=True, historical_sip_reviewed=True,
                    standing_budget_approved=True)
    renewal = budget_renewal(control)
    if renewal is not None:
        expected["budget_renewal_sha256"] = sha(renewal)
    if "same_session_recovery" in control:
        expected["same_session_recovery_sha256"] = sha(control["same_session_recovery"])
    require(record == expected, "MANAGED_OWNER_SCOPE")
    return created


def deployed_source(control, gh, context, root=ROOT):
    require(context.get("repository") == REPO and context.get("ref") == "refs/heads/master"
            and context.get("event") in {"schedule", "workflow_dispatch"}
            and context.get("attempt") == 1, "MANAGED_WORKER_CONTEXT")
    head = context.get("head")
    require(isinstance(head, str) and re.fullmatch(r"[0-9a-f]{40}", head), "MANAGED_WORKER_HEAD")
    for path in required_code_pins(control):
        require(digest(campaign.bounded_bytes(root / path, 600_000).replace(b"\r\n", b"\n"))
                == control["code_pins"][path], "MANAGED_CODE_DRIFT")
    d = control["deployment"]
    integer(d.get("pull_request"), 1, 10**9, "MANAGED_DEPLOYMENT")
    require(all(isinstance(d.get(k), str) and re.fullmatch(r"[0-9a-f]{40}", d[k])
                for k in ("reviewed_head", "merge_sha")), "MANAGED_DEPLOYMENT")
    pr = gh(f"repos/{REPO}/pulls/{d['pull_request']}")
    require(pr.get("merged") is True and pr.get("base", {}).get("ref") == "master"
            and pr.get("head", {}).get("sha") == d.get("reviewed_head")
            and pr.get("merge_commit_sha") == d.get("merge_sha"), "MANAGED_DEPLOYMENT")
    branch = gh(f"repos/{REPO}/branches/master")
    require(branch.get("protected") is True and branch.get("commit", {}).get("sha") == head,
            "MANAGED_PROTECTED_MASTER")
    compare = gh(f"repos/{REPO}/compare/{d['merge_sha']}...{head}")
    require(compare.get("status") in {"identical", "ahead"}
            and compare.get("merge_base_commit", {}).get("sha") == d["merge_sha"], "MANAGED_SOURCE_ANCESTRY")
    return campaign.utc(pr.get("merged_at"))


def run_history(control, gh, context):
    query = urlencode(dict(created=">=" + control["not_before"], per_page=100))
    payload = gh(f"repos/{REPO}/actions/workflows/{WORKFLOW}/runs?" + query)
    rows = payload.get("workflow_runs")
    require(isinstance(rows, list) and payload.get("total_count") == len(rows) <= control["max_runs"],
            "MANAGED_HISTORY_INCOMPLETE_OR_BUDGET")
    require(all(isinstance(r, dict) and type(r.get("id")) is int and r["id"] > 0
                and r.get("run_attempt") == 1 and r.get("head_branch") == "master"
                and r.get("event") in {"schedule", "workflow_dispatch"}
                and campaign.utc(control["not_before"]) <= campaign.utc(r.get("created_at"))
                    < campaign.utc(control["expires_at"]) for r in rows)
            and len({r["id"] for r in rows}) == len(rows), "MANAGED_HISTORY")
    rows.sort(key=lambda r: (r["created_at"], r["id"]))
    require(rows and rows[-1]["id"] == context["run_id"], "MANAGED_RUN_ORDER")
    require(all(r.get("status") == "completed" for r in rows[:-1]), "MANAGED_PRIOR_RUN_ACTIVE")
    for run in rows[:-1]:
        jobs = gh(f"repos/{REPO}/actions/runs/{run['id']}/jobs?per_page=100")
        require(isinstance(jobs.get("jobs"), list)
                and jobs.get("total_count") == len(jobs["jobs"]) <= 100, "MANAGED_JOBS_INCOMPLETE")
        found = [j for j in jobs["jobs"] if j.get("name") == JOB]
        require(len(found) == 1 and found[0].get("status") == "completed", "MANAGED_JOB_UNCONFIRMED")
        run["managed_skipped"] = found[0].get("conclusion") == "skipped"
    return rows


def benchmark_gap_history(control, gh, context):
    query = urlencode(dict(event="workflow_dispatch", created=">=2026-11-26T00:00:00Z", per_page=100))
    payload = gh(f"repos/{REPO}/actions/workflows/{WORKFLOW}/runs?" + query)
    rows = payload.get("workflow_runs")
    require(isinstance(rows, list) and payload.get("total_count") == len(rows) <= 100,
            "MANAGED_BENCHMARK_GAP_HISTORY")
    matches = [row for row in rows if row.get("display_title") == BENCHMARK_GAP_RUN]
    require(len(matches) == 1, "MANAGED_BENCHMARK_GAP_ALREADY_ATTEMPTED")
    current = matches[0]
    require(current.get("id") == context["run_id"] and current.get("status") == "in_progress"
            and current.get("event") == "workflow_dispatch" and current.get("head_branch") == "master"
            and current.get("head_sha") == context["head"] and current.get("run_attempt") == 1
            and campaign.utc(control["not_before"]) <= campaign.utc(current["created_at"])
                < campaign.utc(control["expires_at"]), "MANAGED_BENCHMARK_GAP_HISTORY")
    return matches


def is_dec10_unmetered_renewal(control):
    continuation = control.get("reviewed_close_continuation", {})
    renewal = control.get("budget_renewal", {})
    return (continuation.get("target_session") == "2026-12-10"
            and "post_parent_unmetered_debit" in renewal)


def require_dec10_renewal_start(control, context, clock):
    if is_dec10_unmetered_renewal(control):
        require(context.get("event") == "workflow_dispatch", "MANAGED_RENEWAL_MANUAL_ONLY")
        latest_start = campaign.utc(control["expires_at"]) - timedelta(seconds=JOB_RESERVATION_SECONDS)
        require(clock() < latest_start, "MANAGED_RENEWAL_START_WINDOW")


def provider_endpoint_gate(session, now):
    """Gate the collector's actual inclusive UTC-day end, not the NYSE close.

    request_pages preserves the entire requested day through 23:59:59Z. A
    completed exchange session alone does not make that endpoint historical.
    Keep the conservative delayed-feed boundary even for a real-time account.
    """
    endpoint = campaign.utc(session + "T23:59:59Z")
    earliest = endpoint + timedelta(minutes=PROVIDER_END_DELAY_MINUTES)
    return dict(schema="a1-managed-provider-endpoint-gate-v1",
                ready=now >= earliest, session_date=session,
                requested_inclusive_end_utc=endpoint.isoformat(),
                earliest_request_at_utc=earliest.isoformat(),
                delay_minutes=PROVIDER_END_DELAY_MINUTES,
                checked_at_utc=now.isoformat())


def capture_market_gate(control, now):
    if control.get("benchmark_gap_recovery") is True:
        return benchmark_gap_market_gate(now)
    gate = managed.cadence_market_gate(now_utc=now, cadence=control.get("cadence"))
    continuation = control.get("reviewed_close_continuation")
    if continuation is None or not gate["ready"]:
        return gate
    latest = gate["session_date"]
    target = continuation["target_session"]
    require(target <= latest, "MANAGED_REVIEWED_CLOSE_UNSETTLED")
    if target == latest:
        return gate
    # The schedule and clock remain current. The OWNER-bound, next NYSE
    # session is still the only date this continuation can request.
    return dict(gate, session_date=target, latest_completed_session=latest)


def verify_final_meter(value, run, checkpoint_sha, control_sha, allowance, *, cadence=None):
    if checkpoint_sha is None:
        require(isinstance(value, dict) and value.get("schema") == "a1-managed-no-capture-v1"
                and value.get("status") in {"SKIP_MARKET_WINDOW", "SKIP_PROVIDER_ENDPOINT_WINDOW"}
                and value.get("managed_control_sha256") == control_sha
                and value.get("run_id") == run["id"] and value.get("run_attempt") == 1
                and value.get("source_sha") == run["head_sha"]
                and value.get("phase") == "BEFORE_CREDENTIALS"
                and value.get("provider_requests") == value.get("drive_requests") == 0
                and value.get("collection_enabled") is False, "MANAGED_NO_CAPTURE_PROOF")
        observed = campaign.utc(value.get("observed_at_utc"))
        require(campaign.utc(run.get("created_at")) <= observed <= campaign.utc(run.get("updated_at")),
                "MANAGED_NO_CAPTURE_CLOCK")
        gate = managed.cadence_market_gate(now_utc=observed, cadence=cadence)
        require(value.get("market_gate") == gate, "MANAGED_NO_CAPTURE_CALENDAR")
        if value["status"] == "SKIP_MARKET_WINDOW":
            require(gate["ready"] is False, "MANAGED_NO_CAPTURE_CALENDAR")
        else:
            endpoint = provider_endpoint_gate(gate["session_date"], observed)
            require(gate["ready"] is True and endpoint["ready"] is False
                    and value.get("provider_endpoint_gate") == endpoint,
                    "MANAGED_NO_CAPTURE_PROVIDER_CLOCK")
        return dict(no_capture_verified=True)
    require(isinstance(value, dict) and value.get("schema") == "a1-sip-campaign-meter-v1"
            and value.get("run_id") == run["id"] and value.get("run_attempt") == 1
            and value.get("source_sha") == run["head_sha"]
            and value.get("managed_control_sha256") == control_sha
            and value.get("managed_checkpoint_sha256") == checkpoint_sha
            and value.get("finalized") is True and value.get("status") == "COMPLETE"
            and value.get("allowance") == allowance
            and value.get("transfer_definition") == campaign.METRIC
            and all(value.get(k) is False for k in
                    ("source_admission", "pit_verified", "economic_authority")), "MANAGED_FINAL_METER")
    require(isinstance(value.get("usage"), dict) and set(value["usage"]) == set(KEYS),
            "MANAGED_FINAL_METER")
    for key in KEYS:
        integer(value["usage"][key], 0, allowance[key], "MANAGED_FINAL_METER")
    return dict(value["usage"])


def source_history_fence(control, gh):
    """Freeze the full bounded original-Source prefix, including old reruns.

    A latest-created ID alone misses an older run's changed attempt/cost. Any
    added/removed/changed run blocks maintenance until explicit reconciliation.
    """
    rows, total = [], None
    for page in range(1, 5):
        payload = gh(f"repos/{REPO}/actions/workflows/{campaign.WORKFLOW}/runs?per_page=100&page={page}")
        if total is None:
            total = integer(payload.get("total_count"), 0, 400, "MANAGED_SOURCE_HISTORY_BOUND")
        batch = payload.get("workflow_runs")
        require(payload.get("total_count") == total and isinstance(batch, list)
                and len(batch) == min(100, total-len(rows)), "MANAGED_SOURCE_HISTORY_INCOMPLETE")
        rows.extend(batch)
        if len(rows) == total:
            break
    require(len(rows) == total and len({r.get("id") for r in rows}) == total
            and all(type(r.get("id")) is int and r["id"] > 0
                    and type(r.get("run_attempt")) is int and r["run_attempt"] > 0
                    and r.get("status") == "completed" for r in rows), "MANAGED_SOURCE_HISTORY_UNRESOLVED")
    fields = ("id", "run_attempt", "head_sha", "status", "conclusion", "created_at", "updated_at")
    proof = [{k: r.get(k) for k in fields} for r in sorted(rows,key=lambda r:r["id"])]
    require(sha(proof) == control["source_history_sha256"], "MANAGED_INTERVENING_SOURCE_ACTIVITY")
    return proof


def final_meter_reader(gh, control, control_sha, deadline, clock):
    def verify(run, checkpoint_sha):
        payload = gh(f"repos/{REPO}/actions/runs/{run['id']}/artifacts?per_page=100")
        items = payload.get("artifacts")
        require(isinstance(items, list) and payload.get("total_count") == len(items) <= 100,
                "MANAGED_ARTIFACT_LIST")
        name = "a1-managed-ohlcv-" + str(run["id"])
        found = [a for a in items if a.get("name") == name]
        require(len(found) == 1 and found[0].get("expired") is False
                and type(found[0].get("size_in_bytes")) is int
                and 0 < found[0]["size_in_bytes"] <= 150_000, "MANAGED_ARTIFACT_MISSING")
        require(clock() + timedelta(seconds=45) < deadline, "MANAGED_METADATA_BUDGET")
        with tempfile.TemporaryFile() as archive:
            # Same fixed-repository download primitive as the existing Source
            # controller. Only small final meter/result files are published.
            artifact_id = integer(found[0].get("id"), 1, 2**53-1, "MANAGED_ARTIFACT_ID")
            result = subprocess.run(["gh", "api", f"repos/{REPO}/actions/artifacts/{artifact_id}/zip"],
                                    stdout=archive,
                                    stderr=subprocess.DEVNULL, timeout=45)
            require(result.returncode == 0 and clock() < deadline, "MANAGED_ARTIFACT_DOWNLOAD")
            archive.seek(0)
            raw = archive.read(150_001)
            require(0 < len(raw) <= 150_000, "MANAGED_ARTIFACT_SIZE")
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                files = z.infolist()
                require(len(files) == 2 and {f.filename for f in files}
                        == {"managed_meter.json", "managed_result.json"}
                        and all(0 < f.file_size <= 65536 for f in files), "MANAGED_ARTIFACT_FILES")
                meter = decode(z.read("managed_meter.json"))
        return verify_final_meter(meter, run, checkpoint_sha, control_sha, control["per_run_allowance"],
                                  cadence=control.get("cadence"))
    return verify


def rights_and_bootstrap(control, drive):
    folder = control["evidence_folder_id"]
    rights = decode(private_bytes(drive, folder, control["rights_ref"], MAX_STATE))
    require(isinstance(rights, dict) and rights.get("schema") == "a1-reviewed-account-rights-v1"
            and rights.get("credential_binding") == control["credential_binding"]
            and rights.get("purpose") == "PRIVATE_NONCOMMERCIAL_RESEARCH"
            and rights.get("provider") == "alpaca"
            and rights.get("historical_sip_allowed") is True
            and rights.get("private_retention_allowed") is True, "WAIT_OWNER_EVIDENCE")
    docs = rights.get("source_documents")
    require(isinstance(docs, list) and 1 <= len(docs) <= 8, "MANAGED_RIGHTS_DOCUMENTS")
    for ref in docs:
        private_bytes(drive, folder, ref)
    opening = decode(private_bytes(drive, folder, control["opening_evidence_ref"], MAX_STATE))
    require(isinstance(opening, dict) and opening.get("schema") == "a1-managed-opening-accounting-v1"
            and opening.get("opening_usage") == control["opening_usage"]
            and opening.get("credential_binding") == control["credential_binding"]
            and opening.get("source_history_sha256") == control["source_history_sha256"]
            and opening.get("original_campaigns_unchanged") is True
            and opening.get("unresolved_costs_reserved") is True
            and isinstance(opening.get("source_documents"), list)
            and 1 <= len(opening["source_documents"]) <= 40, "MANAGED_OPENING_EVIDENCE")
    for ref in opening["source_documents"]:
        private_bytes(drive, folder, ref)
    # Supplier expiry may be absent; do not invent it from execution expiry.
    if rights.get("supplier_expiry") is not None:
        require(campaign.utc(rights["supplier_expiry"]) >= campaign.utc(control["expires_at"]),
                "MANAGED_SUPPLIER_EXPIRY")
    bootstrap_raw = private_bytes(drive, folder, control["bootstrap_ref"], MAX_STATE)
    bootstrap = decode(bootstrap_raw)
    require(bootstrap.get("schema") == "a1-managed-reuse-bootstrap-v1"
            and bootstrap.get("inventory_sha256") == control["inventory_sha256"]
            and bootstrap.get("opening_usage") == control["opening_usage"]
            and bootstrap.get("opening_evidence_sha256") == control["opening_evidence_sha256"]
            and isinstance(bootstrap.get("groups"), list) and len(bootstrap["groups"]) <= 1500,
            "MANAGED_BOOTSTRAP")
    return bootstrap


def journal_rows(drive, control):
    folder = control["journal_folder_id"]
    query = urlencode(dict(q=f"'{folder}' in parents and trashed=false",
                           fields="nextPageToken,files(id,name,size)", pageSize=100))
    payload = decode(drive.request("https://www.googleapis.com/drive/v3/files?" + query,
                                   limit=MAX_STATE))
    files = payload.get("files")
    require(isinstance(files, list) and payload.get("nextPageToken") is None
            and len(files) <= 2 * control["max_runs"], "MANAGED_JOURNAL_PAGE")
    rows = []
    for f in files:
        require(isinstance(f, dict) and isinstance(f.get("name"), str)
                and re.fullmatch(r"[0-9a-f]{64}\.json", f["name"])
                and isinstance(f.get("size"), str) and f["size"].isdigit(), "MANAGED_JOURNAL_OBJECT")
        ref = dict(file_id=f["id"], sha256=f["name"][:64], bytes=int(f["size"]))
        value = decode(private_bytes(drive, folder, ref, MAX_STATE))
        require(value.get("schema") == "a1-managed-run-checkpoint-v1", "MANAGED_JOURNAL_OBJECT")
        rows.append((ref["sha256"], value))
    require(len({h for h, _ in rows}) == len(rows), "MANAGED_DUPLICATE_STATE")
    return rows


def restore_journal(rows, history, control_sha, meter_verifier=None, *, cadence_binding=None):
    parent = None
    coverage, held = {}, {}
    expected_states = 0
    for ordinal, run in enumerate(history[:-1], 1):
        if run.get("managed_skipped") is True:
            require(not any(r.get("slot") == ordinal for _, r in rows), "MANAGED_SKIPPED_STATE_CONFLICT")
            continue
        pair = [(h, r) for h, r in rows if r.get("slot") == ordinal]
        if not pair:
            require(meter_verifier is not None, "MANAGED_UNCONFIRMED_PRIOR_RUN")
            require(meter_verifier(run, None) == dict(no_capture_verified=True),
                    "MANAGED_UNCONFIRMED_PRIOR_RUN")
            continue
        require(len(pair) == 2, "MANAGED_UNCONFIRMED_PRIOR_RUN")
        expected_states += 2
        reserved = [(h, r) for h, r in pair if r.get("state") == "RESERVED"]
        terminal = [(h, r) for h, r in pair if r.get("state") in {"COMPLETE", "BLOCKED"}]
        require(len(reserved) == len(terminal) == 1, "MANAGED_UNCONFIRMED_PRIOR_RUN")
        h0, r0 = reserved[0]
        h1, r1 = terminal[0]
        require(all(r.get("run_id") == run["id"] and r.get("control_sha256") == control_sha
                    and r.get("source_sha") == run.get("head_sha")
                    for r in (r0, r1)) and r0.get("parent_sha256") == parent
                and r1.get("parent_sha256") == h0, "MANAGED_STATE_CHAIN")
        require(all(r.get("cadence_binding_sha256") == cadence_binding for r in (r0, r1)),
                "CADENCE_JOURNAL_BINDING_CHANGED")
        require(r1["state"] == "COMPLETE", "MANAGED_PRIOR_FAILURE_REQUIRES_RECONCILIATION")
        require(meter_verifier is not None, "MANAGED_FINAL_METER_REQUIRED")
        meter_verifier(run, h1)
        require(isinstance(r1.get("coverage_updates"), dict) and isinstance(r1.get("held"), dict),
                "MANAGED_STATE_CONTENT")
        coverage.update(r1["coverage_updates"])
        held.update(r1["held"])
        parent = h1
    require(len(rows) == expected_states,
            "MANAGED_REPLAY_OR_FOREIGN_STATE")
    return parent, coverage, held


class IncompleteBootstrapCoverage(Refused):
    """Strict bootstrap refusal after all selected archives passed integrity.

    The managed component consumer may retain the verified complete partition
    and hold the incomplete partition. Other callers still receive a refusal;
    an archive/hash/schema failure never produces this recoverable result.
    """

    def __init__(self, coverage, held):
        super().__init__("MANAGED_BOOTSTRAP_INCOMPLETE_GRID")
        self.coverage, self.held = dict(coverage), dict(held)


def bootstrap_coverage(drive, control, bootstrap, targets, *, asset_identities=None,
                       identity_targets=None):
    """Validate selected archives; optionally return their original asset IDs.

    Identity-only targets include restored coverage without recertifying its
    grid. The sink is published only after all selected archives pass integrity;
    coverage-held targets contribute no identity. Default callers keep the
    strict coverage-only return/refusal contract.
    """
    found, held = {}, {}
    identity_targets = (set(targets) if identity_targets is None else set(identity_targets))
    if asset_identities is None:
        identity_targets = set()
    archive_targets = set(targets) | identity_targets
    verified_identities = {}
    seen = set()
    for group in bootstrap["groups"]:
        names = group.get("symbols") if isinstance(group, dict) else None
        require(isinstance(names, list) and 1 <= len(names) <= capture.GROUP_SIZE
                and len(set(names)) == len(names)
                and all(isinstance(t, str) and capture.SYMBOL.fullmatch(t) for t in names),
                "MANAGED_BOOTSTRAP_GROUP")
        require(not (seen & set(names)), "MANAGED_BOOTSTRAP_DUPLICATE")
        seen.update(names)
        if not (set(names) & archive_targets):
            continue
        if group.get("provider") != "alpaca_sip":
            continue  # Twelve-only bytes remain preserved; no silent provider conversion.
        receipt = decode(private_bytes(drive, control["private_data_folder_id"], group["receipt"], MAX_STATE))
        require(receipt.get("symbols") == names, "MANAGED_BOOTSTRAP_RECEIPT")
        raw = private_bytes(drive, control["private_data_folder_id"], receipt["raw_object"])
        norm = private_bytes(drive, control["private_data_folder_id"], receipt["normalized_object"])
        capture.verify_archived_group(raw, norm, receipt)
        if receipt.get("cohort_scope") is not None:
            for evidence in receipt["asset_precheck"]:
                ticker = evidence["symbol"]
                if ticker in identity_targets:
                    verified_identities[ticker] = capture.asset_record(
                        evidence["response_utf8"].encode(), ticker)["id"]
        if not (set(names) & targets):
            continue
        with gzip.GzipFile(fileobj=io.BytesIO(norm)) as gz:
            body = gz.read(32_000_001)
        require(len(body) <= 32_000_000, "MANAGED_NORMALIZED_LIMIT")
        dates = {t: {"raw": set(), "split": set()} for t in names}
        for line in body.splitlines():
            row = decode(line)
            dates[row["ticker"]][row["adjustment"]].add(row["date"])
        expected = expected_sessions(receipt["start"], receipt["end"])
        require(expected, "MANAGED_BOOTSTRAP_INCOMPLETE_GRID")
        for t in names:
            require(dates[t]["raw"] == dates[t]["split"], "MANAGED_GRID")
            if t in targets:
                require(dates[t]["raw"] <= expected, "MANAGED_BOOTSTRAP_UNEXPECTED_SESSION")
                if dates[t]["raw"] == expected:
                    found[t] = max(dates[t]["raw"])
                else:
                    held[t] = "BASELINE_COVERAGE_OR_LIFECYCLE_REVIEW_REQUIRED"
    # Finish every selected group's integrity checks before offering either
    # partition. A later corrupt group must still block the whole run.
    if asset_identities is not None:
        asset_identities.update({t: value for t, value in verified_identities.items() if t not in held})
    if held:
        raise IncompleteBootstrapCoverage(found, held)
    return found


def missing_windows(targets, coverage, target_session, backfill, *, include_previous_close=False,
                    backfill_starts=None):
    require(type(include_previous_close) is bool, "MANAGED_ANCHOR_SCOPE")
    windows, reused, held = {}, [], {}
    end = (date.fromisoformat(target_session) + timedelta(days=1)).isoformat()
    for ticker in sorted(targets):
        last = coverage.get(ticker)
        if last is not None:
            require(isinstance(last, str) and date.fromisoformat(last).isoformat() == last
                    and last <= target_session, "MANAGED_COVERAGE_CLOCK")
            if last == target_session:
                reused.append(ticker)
                continue
            start = last if include_previous_close else (date.fromisoformat(last) + timedelta(days=1)).isoformat()
        elif ticker in backfill:
            start = (backfill_starts or {}).get(ticker, capture.MIN_START)
        else:
            held[ticker] = "MISSING_VERIFIED_ALPACA_COVERAGE"
            continue
        windows.setdefault((start, end), []).append(ticker)
    return windows, reused, held


def expected_sessions(start, end):
    from tools.run_daily_market_session_gate import mcal
    return set(mcal.get_calendar("NYSE").schedule(
        start_date=start, end_date=(date.fromisoformat(end) - timedelta(days=1)).isoformat()
    ).index.strftime("%Y-%m-%d"))


def complete_grid(normalized, valid, start, end):
    expected = expected_sessions(start, end)
    with gzip.GzipFile(fileobj=io.BytesIO(normalized)) as gz:
        body = gz.read(32_000_001)
    require(len(body) <= 32_000_000, "MANAGED_NORMALIZED_LIMIT")
    dates = {t: {"raw": set(), "split": set()} for t in valid}
    for line in body.splitlines():
        row = decode(line)
        require(row.get("ticker") in dates and row.get("adjustment") in {"raw", "split"}, "MANAGED_GRID")
        dates[row["ticker"]][row["adjustment"]].add(row["date"])
    return {t for t, grids in dates.items() if expected and grids["raw"] == grids["split"] == expected}


def select_candidates(tracked, coverage, held, session, limit, scheduling=None):
    eligible = set(tracked) - set(held)
    if scheduling is None:
        return sorted(eligible, key=lambda t: (coverage.get(t, ""), t))[:limit]
    for t in set(tracked) & set(coverage):
        managed.coverage_day(coverage[t], session)
    daily = set(scheduling["daily"])
    eligible = {t for t in eligible if coverage.get(t, "") < session
                and (t in daily or scheduling["weekly_due"])}
    return sorted(eligible, key=lambda t: (scheduling["role_rank"].get(t, 4),
                                           coverage.get(t, ""), t))[:limit]


def collect_groups(drive, meter, control, bootstrap, tracked, prior_coverage,
                   prior_held, session, key, secret, clock=campaign.utc, *, scheduling=None,
                   identity_evidence=None, verified_baseline=None, standing_close=None):
    first = first_capture_profile(control, clock())
    if first is not None:
        require(isinstance(identity_evidence, list) and not identity_evidence,
                "MANAGED_FIRST_IDENTITY_EVIDENCE_SINK")
        first_capture_guard(control, meter, clock)
    def standing_send_check():
        require_standing_lifecycle_clock(standing_close, control, clock())

    def guarded_get(*args, **kwargs):
        if standing_close is not None:
            standing_send_check()
            kwargs["provider_send_check"] = standing_send_check
        if first is not None:
            first_capture_guard(control, meter, clock)
        return meter.perform(*args, **kwargs)
    # Oldest covered names first avoids starving the tail after a bounded run.
    candidates = select_candidates(tracked, prior_coverage, prior_held, session,
                                   control["max_symbols_per_run"], scheduling)
    needs = set(candidates) - set(prior_coverage)
    held = {t: prior_held[t] for t in set(tracked) & set(prior_held)}
    identities = {}
    if verified_baseline is None:
        try:
            coverage = bootstrap_coverage(drive, control, bootstrap, needs,
                asset_identities=identities, identity_targets=set(candidates))
        except IncompleteBootstrapCoverage as incomplete:
            coverage = incomplete.coverage
            held.update(incomplete.held)
    else:
        baseline, asset_ids = verified_baseline
        coverage = {ticker: baseline[ticker] for ticker in needs}
        identities = {ticker: asset_ids[ticker] for ticker in candidates}
    coverage.update(prior_coverage)
    candidates = [t for t in candidates if t not in held]
    monitor_sessions = benchmark_sessions(control)
    bounded_start = {"QQQ": monitor_sessions[0]} if monitor_sessions else None
    if monitor_sessions:
        require(monitor_sessions[-1] == session, "MANAGED_BENCHMARK_SESSION_CHANGED")
    windows, reused, missing = missing_windows(candidates, coverage, session, set(control["backfill_tickers"]),
        include_previous_close=control.get("include_previous_close", False), backfill_starts=bounded_start)
    if monitor_sessions:
        tail = set(monitor_sessions[-2:])
        for (start, end), symbols in windows.items():
            if set(symbols) - {"QQQ"}:
                require(expected_sessions(start, end) <= tail, "MANAGED_INCREMENTAL_WINDOW")
    held.update(missing)
    if standing_close is not None:
        require(not held and not reused and len(windows) == 1
                and set(next(iter(windows.values()))) == tracked, "MANAGED_STANDING_LIFECYCLE_ADJACENCY")
        start, end = next(iter(windows))
        require(expected_sessions(start, end) == {session}, "MANAGED_STANDING_LIFECYCLE_ADJACENCY")
    retained_start = control.get("retained_qqq_from_session")
    gap = control.get("benchmark_gap_recovery") is True
    if gap:
        require(not held and coverage == dict.fromkeys(BENCHMARK_GAP_TICKERS, BENCHMARK_GAP_PARENT)
                and windows == {(BENCHMARK_GAP_SESSIONS[0], BENCHMARK_GAP_END): sorted(BENCHMARK_GAP_TICKERS)},
                "MANAGED_BENCHMARK_GAP_BASELINE")
    if retained_start is not None:
        require(not held and tracked <= set(coverage), "MANAGED_RETAINED_QQQ_BASELINE")
        for start, end in windows:
            require(all(day >= retained_start for day in expected_sessions(start, end)),
                    "MANAGED_RETAINED_QQQ_GAP_BEFORE_SCOPE")
    identity_refs = bootstrap.get("asset_identity_refs", {})
    require(isinstance(identity_refs, dict), "MANAGED_IDENTITY_MAP")
    initial = []
    if first is not None:
        # A discovery profile cannot erase a prior prefix, hold, identity or
        # even an unverified archive membership to pretend this is a first run.
        archive_names = {t for group in bootstrap["groups"] for t in group["symbols"]}
        for t in set(first) & set(candidates):
            if t in coverage or t in prior_held or t in identities or t in identity_refs or t in archive_names:
                held[t] = "FIRST_CAPTURE_REQUIRES_EMPTY_PRIOR_STATE"
    for t in candidates:
        if t in held:
            continue
        ref = identity_refs.get(t)
        if ref is None:
            if t in identity_refs or t not in identities:
                if first is not None and t in first:
                    initial.append(t)
                else:
                    held[t] = "MISSING_STABLE_PROVIDER_IDENTITY_PROOF"
            continue
        original = private_bytes(drive, control["evidence_folder_id"], ref, 65536)
        standalone_id = capture.asset_record(original, t)["id"]
        require(t not in identities or identities[t] == standalone_id, "MANAGED_IDENTITY_CONFLICT")
        identities[t] = standalone_id
    if gap:
        require(not held, "MANAGED_BENCHMARK_GAP_BASELINE")
    if retained_start is not None:
        require(not held, "MANAGED_RETAINED_QQQ_BASELINE")
    if standing_close is not None:
        suspended_ids = {row["provider_security_id"] for row in standing_close["nontrading"].values()}
        require(not (suspended_ids & {identity.lower() for identity in identities.values()}),
                "MANAGED_STANDING_LIFECYCLE_IDENTITY")
    if initial:
        # Verify every bound SDK original before any provider request. This
        # normalized shape is intentionally distinct from REST's `class`.
        for t in initial:
            first_capture_guard(control, meter, clock)
            sdk = decode(private_bytes(drive, control["evidence_folder_id"], first[t]["sdk_ref"], 65536))
            require(isinstance(sdk, dict) and "class" not in sdk
                    and all(sdk.get(k) == first[t][k] for k in
                            ("symbol", "id", "exchange", "asset_class", "status")),
                    "MANAGED_FIRST_IDENTITY_SDK_ORIGINAL")
            first_capture_guard(control, meter, clock)

        for t in initial:
            meter.asset_symbols = (t,)
            started = clock()
            row = capture.precheck_assets([t], key, secret, guarded_get)[0]
            record = retain_identity_original(drive, control, row, identity_evidence,
                                              "FIRST_CAPTURE_BOOTSTRAP", started, clock())
            record.update(expected_sdk_ref=dict(first[t]["sdk_ref"]),
                          expected_sdk_observed_at=first[t]["observed_at"])
            first_capture_guard(control, meter, clock)
            if not capture.asset_supported(row):
                held[t] = "INACTIVE_OR_UNSUPPORTED_ASSET"
                record["identity_match"] = False
                continue
            actual = capture.asset_record(row["response_utf8"].encode(), t)
            matched = actual["id"].lower() == first[t]["id"] and actual["exchange"] == first[t]["exchange"]
            record["identity_match"] = matched
            if not matched:
                held[t] = "FIRST_CAPTURE_PROVIDER_IDENTITY_MISMATCH"
            else:
                identities[t] = actual["id"]
    reused = [t for t in reused if t not in held]
    updates, receipts, rows = {}, [], 0
    rank = {t: i for i, t in enumerate(candidates)}
    if scheduling is None:
        batches = sorted(windows.items())
    else:
        role_windows = {}
        for (start, end), names in windows.items():
            for t in sorted(names, key=rank.__getitem__):
                role_windows.setdefault((scheduling["role_rank"].get(t, 4), start, end), []).append(t)
        batches = [((start, end), names) for (_, start, end), names in sorted(role_windows.items())]
    for (start, end), names in batches:
        names = [t for t in names if t not in held]
        for offset in range(0, len(names), capture.GROUP_SIZE):
            group = names[offset:offset + capture.GROUP_SIZE]
            meter.asset_symbols = tuple(group)  # each existing metered asset scope stays <=4
            recheck_records = {}
            if first is None or not any(t in first for t in group):
                get = guarded_get if standing_close is not None else meter.perform
                evidence = capture.precheck_assets(group, key, secret, get)
            else:
                evidence = []
                for t in group:
                    started = clock()
                    row = capture.precheck_assets([t], key, secret, guarded_get)[0]
                    if t in first:
                        recheck_records[t] = retain_identity_original(drive, control, row, identity_evidence,
                                                                      "CAPTURE_RECHECK", started, clock())
                        first_capture_guard(control, meter, clock)
                    evidence.append(row)
            eligible = []
            for row in evidence:
                t = row["symbol"]
                if not capture.asset_supported(row):
                    held[t] = "INACTIVE_OR_UNSUPPORTED_ASSET"
                elif capture.asset_record(row["response_utf8"].encode(), t)["id"] != identities[t]:
                    held[t] = "PROVIDER_SECURITY_ID_CHANGED"
                elif t in recheck_records and capture.asset_record(row["response_utf8"].encode(), t)["exchange"] != first[t]["exchange"]:
                    held[t] = "PROVIDER_EXCHANGE_CHANGED"
                else:
                    eligible.append(t)
                if t in recheck_records:
                    recheck_records[t].update(identity_match=t in eligible,
                                              hold_reason=held.get(t))
            if not eligible:
                continue
            observed = clock().isoformat()
            objects, valid, no_data, count = capture.capture_one_group(
                drive, control["private_data_folder_id"], eligible, start, end, key, secret,
                control["inventory_sha256"], os.environ.get("GITHUB_SHA", ""),
                get=guarded_get if recheck_records or standing_close is not None else meter.perform,
                scope=dict(task_key=control["task_key"],
                    namespace="managed-refresh-v1", input_sha256=control["inventory_sha256"]),
                asset_evidence=[r for r in evidence if r["symbol"] in eligible])
            receipt = decode(private_bytes(drive, control["private_data_folder_id"], objects[-1], MAX_STATE))
            raw = private_bytes(drive, control["private_data_folder_id"], objects[0])
            normalized = private_bytes(drive, control["private_data_folder_id"], objects[1])
            capture.verify_archived_group(raw, normalized, receipt)
            complete = complete_grid(normalized, valid, start, end)
            for t in valid:
                if t in complete:
                    updates[t] = session
                else:
                    held[t] = "INCOMPLETE_REQUESTED_SESSION"
            held.update({t: "VERIFIED_NO_DATA_FOR_REQUESTED_WINDOW" for t in no_data})
            # Locator only, copied after original archive/receipt readback. Consumers
            # must reverify objects; this hint grants no identity, rights or PIT.
            hint = dict(schema="a1-managed-capture-membership-hint-v1",
                        capture_receipt_sha256=objects[-1]["sha256"],
                        **{k: receipt[k] for k in ("symbols", "start", "end", "collected", "no_bars")})
            receipts.append(dict(objects=objects, collection_started_at=observed,
                                 collection_finished_at=clock().isoformat(), public_available_at=None,
                                 capture_membership_hint=hint,
                                 historical_identity_verified=False, corporate_action_chain_verified=False,
                                 source_admission=False, pit_verified=False))
            rows += count
    updates.update({t: coverage[t] for t in reused})
    return updates, held, reused, receipts, rows


def load_cadence_roster(control, drive, now):
    cadence = control["cadence"]
    raw = private_bytes(drive, control["evidence_folder_id"], cadence["roster_ref"], MAX_STATE)
    proofs = {r["sha256"]: private_bytes(drive, control["evidence_folder_id"], r, MAX_STATE)
              for r in cadence["source_refs"]}
    # This exact existing monitor file is independently pinned in the OWNER control.
    with (ROOT / managed.MONITOR_CONTRACT).open("rb") as handle:
        monitor = handle.read(managed.MAX_BYTES + 1)
    return managed.priority_roster(raw, expected_sha256=cadence["roster_ref"]["sha256"],
        monitor_raw=monitor, monitor_sha256=cadence["monitor_contract_sha256"],
        monitor_helper_sha256=cadence["monitor_helper_sha256"],
        etf_universe_sha256=cadence["etf_universe_sha256"],
        proof_objects=proofs, max_priority_candidates=cadence["max_priority_candidates"],
        holdings_binding=cadence["holdings_binding"], now_utc=now)


def execute(control, control_sha, policy, bootstrap, history, drive, meter, context,
            key, secret, clock=campaign.utc, meter_verifier=None, *, market_preflight,
            gh=campaign.gh_json):
    require_standing_schedule(control, context)
    policy_tracked = set(policy["active_tickers"]) | set(policy["watch_tickers"])
    if control.get("benchmark_gap_recovery") is not True:
        require(policy_tracked <= set(control["authorized_tickers"]), "MANAGED_POLICY_SCOPE_CHANGED")
    subset = execution_scope(control)
    gap = benchmark_gap_recovery(control, subset)
    retained_start = retained_qqq_start(control, subset)
    if subset is not None:
        benchmark = {"QQQ"} if gap or retained_start is not None or benchmark_sessions(control) else set()
        require(subset <= policy_tracked | benchmark, "MANAGED_EXECUTION_SCOPE")
    tracked = policy_tracked if subset is None else subset
    cadence = control.get("cadence")
    roster = load_cadence_roster(control, drive, clock()) if cadence is not None else None
    binding = sha(cadence) if cadence is not None else None
    prior = journal_rows(drive, control)
    parent, coverage, old_held = restore_journal(prior, history, control_sha, meter_verifier,
                                               cadence_binding=binding)
    if subset is not None:
        require(set(coverage) | set(old_held) <= tracked, "MANAGED_EXECUTION_STATE_SCOPE")
    if retained_start is not None:
        target = market_preflight["session_date"]
        require(target >= retained_start, "MANAGED_RETAINED_QQQ_WINDOW")
        if parent is not None:
            previous = next(row for sha256, row in prior if sha256 == parent)
            require(previous["session"] < target, "MANAGED_RETAINED_QQQ_SESSION_REPLAY")
    refs = standing_lifecycle_refs(control, subset, retained_start)
    standing_close = (load_standing_lifecycle(drive, control, bootstrap, refs,
                                            market_preflight["session_date"], clock)
                      if refs is not None else None)
    reviewed_close = None
    recovery = None
    parent_baseline = {}
    collectible = tracked if standing_close is None else tracked - standing_close["nontrading"].keys()
    if "same_session_recovery" in control:
        from tools.reconcile_a1_managed_close import (
            managed_recovery_run, prepare_same_session_recovery,
        )
        require(context.get("event") == "workflow_dispatch" and not prior and len(history) == 1,
                "MANAGED_SAME_SESSION_NEW_SLOT")
        _, review_run = managed_recovery_run(gh, context["run_id"], context["head"], "in_progress")
        recovery = prepare_same_session_recovery(
            drive, gh, control, bootstrap, market_preflight["session_date"], clock)
        recovery["binding"]["recovery_run"] = review_run
        reviewed_close = recovery["reviewed_close"]
        collectible = recovery["missing"]
    elif "reviewed_close_continuation" in control:
        from tools.reconcile_a1_managed_close import reviewed_continuation
        reviewed_close = reviewed_continuation(
            drive, gh, control, bootstrap, market_preflight["session_date"], clock, verified_baseline=parent_baseline)
        collectible = tracked - reviewed_close["nontrading"].keys()
    slot = len(history)
    base = dict(schema="a1-managed-run-checkpoint-v1", control_sha256=control_sha,
                run_id=context["run_id"], slot=slot, source_sha=context["head"])
    if cadence is not None:
        base["cadence_binding_sha256"] = binding
    reserved_at = clock()
    require_dec10_renewal_start(control, context, lambda: reserved_at)
    reserve = dict(base, state="RESERVED", parent_sha256=parent,
                   reserved_allowance=control["per_run_allowance"],
                   created_at=reserved_at.isoformat())
    guarded_reservation = (
        meter.guard_drive_create(lambda: require_dec10_renewal_start(control, context, clock))
        if is_dec10_unmetered_renewal(control) else nullcontext()
    )
    with guarded_reservation:
        reserved = capture.persist_object(drive, control["journal_folder_id"], encoded(reserve), ".json")
    # No provider request occurs until this durable reservation has read back.
    terminal = dict(base, parent_sha256=reserved["sha256"], state="BLOCKED",
                    coverage_updates={}, held={}, receipts=[], reason="MANAGED_INTERRUPTED")
    if gap:
        terminal["archival_benchmark_gap"] = dict(
            sessions=list(BENCHMARK_GAP_SESSIONS), baseline_session=BENCHMARK_GAP_PARENT,
            bootstrap_sha256=control["bootstrap_ref"]["sha256"])
    if reviewed_close is not None:
        terminal["reviewed_close_continuation"] = reviewed_close
    identity_kwargs = {}
    if standing_close is not None:
        terminal["standing_lifecycle"] = standing_close
        identity_kwargs["standing_close"] = standing_close
    if "first_capture_identity" in control:
        terminal["first_capture_identity_evidence"] = []
        identity_kwargs["identity_evidence"] = terminal["first_capture_identity_evidence"]
    try:
        observed = clock()
        require_dec10_renewal_start(control, context, lambda: observed)
        require(observed >= campaign.utc(market_preflight["checked_at_utc"]),
                "MANAGED_MARKET_CLOCK_REGRESSION")
        gate = capture_market_gate(control, observed)
        require(gate["ready"], "MANAGED_MARKET_WINDOW")
        require(market_preflight["ready"] is True
                and gate["session_date"] == market_preflight["session_date"],
                "MANAGED_MARKET_SESSION_CHANGED")
        require(provider_endpoint_gate(gate["session_date"], observed)["ready"],
                "MANAGED_PROVIDER_ENDPOINT_WINDOW")
        if reviewed_close is not None:
            require(observed < campaign.utc(reviewed_close["expires_at"]),
                    "MANAGED_REVIEWED_CLOSE_EXPIRY")
        scheduling = managed.tier_schedule(roster, tracked, gate["session_date"]) if roster is not None else None
        if recovery is not None:
            identity_kwargs["verified_baseline"] = recovery["baseline"]
        elif parent_baseline:
            identity_kwargs["verified_baseline"] = (parent_baseline["coverage"], parent_baseline["identities"])
        if scheduling is None:
            values = collect_groups(drive, meter, control, bootstrap, collectible, coverage, old_held,
                                    gate["session_date"], key, secret, clock, **identity_kwargs)
        else:
            values = collect_groups(drive, meter, control, bootstrap, tracked, coverage, old_held,
                                    gate["session_date"], key, secret, clock, scheduling=scheduling)
        updates, held, reused, receipts, rows = values
        terminal.update(coverage_updates=updates, held=held,
                        reused=reused, receipts=receipts, rows=rows,
                        session=gate["session_date"], completed_at=clock().isoformat())
        if recovery is not None:
            from tools.reconcile_a1_managed_close import finish_same_session_recovery
            finish_same_session_recovery(drive, control, terminal, recovery)
            collectible = tracked - reviewed_close["nontrading"].keys()
        if scheduling is not None:
            terminal["tier_progress"] = managed.tier_progress(
                scheduling, tracked, dict(coverage, **updates), held, gate["session_date"])
        if gap:
            if held or rows != 20 or updates != dict.fromkeys(BENCHMARK_GAP_TICKERS, gate["session_date"]):
                terminal["reason"] = "MANAGED_BENCHMARK_GAP_INCOMPLETE"
                raise Refused(terminal["reason"])
        elif retained_start is not None:
            if (terminal["held"] or terminal["coverage_updates"] != dict.fromkeys(collectible, gate["session_date"])
                    or ((reviewed_close is not None or standing_close is not None)
                        and terminal["rows"] != 2 * len(collectible))
                    or (standing_close is not None and terminal["reused"])):
                terminal["reason"] = "MANAGED_RETAINED_QQQ_INCOMPLETE"
                raise Refused(terminal["reason"])
        elif not updates and (scheduling is None or any(
                (t in scheduling["daily"] or scheduling["weekly_due"])
                and coverage.get(t, "") < gate["session_date"] for t in tracked)):
            terminal["reason"] = "MANAGED_ALL_COMPONENTS_HELD"
            raise Refused(terminal["reason"])
        if standing_close is not None:
            require_standing_lifecycle_clock(standing_close, control, clock())
        terminal.update(state="COMPLETE", reason=None)
    except BaseException as exc:
        if isinstance(exc, Refused) and str(exc) in {
            "MANAGED_RENEWAL_START_WINDOW", "MANAGED_STANDING_LIFECYCLE_CLOCK",
        }:
            terminal["reason"] = str(exc)
        terminal.update(completed_at=clock().isoformat())
        capture.persist_object(drive, control["journal_folder_id"], encoded(terminal), ".json")
        raise
    terminal["meter_usage_before_checkpoint_publication"] = dict(meter.used)
    guarded_completion = (
        meter.guard_drive_create(lambda: require_standing_lifecycle_clock(standing_close, control, clock()))
        if standing_close is not None else nullcontext()
    )
    try:
        with guarded_completion:
            stored = capture.persist_object(drive, control["journal_folder_id"], encoded(terminal), ".json")
    except Refused as exc:
        if standing_close is not None and str(exc) == "MANAGED_STANDING_LIFECYCLE_CLOCK":
            # The transport check refused the COMPLETE POST before it was sent.
            terminal.pop("meter_usage_before_checkpoint_publication")
            terminal.update(state="BLOCKED", reason=str(exc), completed_at=clock().isoformat())
            capture.persist_object(drive, control["journal_folder_id"], encoded(terminal), ".json")
        raise
    meter.identity["managed_checkpoint_sha256"] = stored["sha256"]
    meter.save()
    # An earlier slot can already cover this session even if this batch did not visit it.
    held_in_scope = tracked.intersection(terminal["held"])
    current = {ticker for ticker in tracked - held_in_scope
               if terminal["coverage_updates"].get(ticker, coverage.get(ticker)) == terminal["session"]}
    session_coverage = dict(policy_tracked=len(policy_tracked), execution_scoped=len(tracked),
                            current=len(current), held=len(held_in_scope),
                            pending=len(tracked) - len(current) - len(held_in_scope),
                            outside_scope=len(policy_tracked - tracked),
                            all_tracked_same_session=policy_tracked <= current)
    disposition = reviewed_close if standing_close is None else standing_close
    if disposition is not None:
        nontrading_count = len(disposition["nontrading"])
        session_coverage.update(official_nontrading=nontrading_count,
                                pending=session_coverage["pending"] - nontrading_count)
    result = dict(status="REFRESH_CHECKPOINT_VERIFIED", session=terminal["session"],
                valid_updated=len(terminal["coverage_updates"])-len(terminal["reused"]), held=len(terminal["held"]),
                reused=len(terminal["reused"]), rows=terminal["rows"], checkpoint_sha256=stored["sha256"],
                session_coverage=session_coverage,
                slot=slot, remaining_slots=control["max_runs"] - slot,
                budget_basis="all slots fully reserved; no automatic refund",
                supplier_expiry_inferred=False, source_admission=False, pit_verified=False,
                economic_authority=False)
    if "first_capture_identity" in control:
        result["first_capture_identity_evidence"] = terminal["first_capture_identity_evidence"]
    if scheduling is not None:
        result.update(cadence_binding_sha256=binding, tier_progress=terminal["tier_progress"],
                      holdings_status=roster["holdings_status"],
                      overall_status=roster["overall_status"],
                      etf_helper_binding=roster["etf_helper_binding"],
                      etf_universe_sha256=roster["etf_universe_sha256"],
                      roster_binding_policy="EXACT_OWNER_REBIND_REQUIRED",
                      automatic_roster_updates=False,
                      next_roster_packet="EXISTING_A0_OWNER_REBIND_PROPOSAL",
                      control_changed_action="STOP_PRESERVE_JOURNAL_AND_USAGE")
    if recovery is not None:
        result["same_session_recovery"] = recovery["binding"]
    return result


def context_from_env():
    return dict(repository=os.getenv("GITHUB_REPOSITORY"), ref=os.getenv("GITHUB_REF"),
                head=os.getenv("GITHUB_SHA"), event=os.getenv("GITHUB_EVENT_NAME"),
                attempt=int(os.getenv("GITHUB_RUN_ATTEMPT", "0")),
                run_id=int(os.getenv("GITHUB_RUN_ID", "0")))


def run(args, *, gh=campaign.gh_json, drive_factory=OwnerDrive, clock=campaign.utc):
    for path, other in ((args.meter, args.output), (args.output, args.meter)):
        managed.protect_output(path, [args.policy, args.inventory, other])
    policy, policy_sha = managed.load(args.policy)
    inventory, inventory_sha = managed.load(args.inventory)
    retained = managed.inventory_rows(inventory)
    active = managed.policy_rows(policy, inventory_sha)
    previous = previous_sha = None
    if policy.get("previous_policy_sha256") is not None:
        h = policy["previous_policy_sha256"]
        require(isinstance(h, str) and managed.SHA.fullmatch(h), "MANAGED_PREVIOUS_POLICY")
        previous, previous_sha = managed.load(Path(args.policy).parent / "a1_ohlcv_managed_history" / (h + ".json"))
    managed.transition(policy, previous, previous_sha, retained, active, inventory_sha)
    if policy.get("automatic_capture_enabled") is not True:
        return dict(status="WAIT_OWNER_EVIDENCE", provider_requests=0, dispatches=0,
                    collection_enabled=False, source_admission=False, pit_verified=False)
    gap_requested = os.environ.get("A1_MANAGED_BENCHMARK_GAP", "") == "true"
    control_name = "A1_MANAGED_BENCHMARK_GAP_CONTROL" if gap_requested else "A1_MANAGED_OHLCV_CONTROL"
    raw = os.environ.get(control_name, "")
    require(0 < len(raw.encode()) <= 16384, "MANAGED_CONTROL_REQUIRED")
    control = decode(raw.encode())
    now = clock()
    control_sha = validate_control(control, inventory_sha, policy_sha, now)
    gap = control.get("benchmark_gap_recovery") is True
    require(gap == gap_requested, "MANAGED_BENCHMARK_GAP_ROUTE")
    deadline = min(campaign.utc(control["expires_at"]),
                   now + timedelta(seconds=control["max_active_seconds_per_run"]))
    gh = MetadataReader(gh, deadline, clock)
    ctx = context_from_env()
    require_standing_schedule(control, ctx)
    require_dec10_renewal_start(control, ctx, lambda: now)
    require(not gap or ctx["event"] == "workflow_dispatch", "MANAGED_BENCHMARK_GAP_ROUTE")
    require("same_session_recovery" not in control or ctx["event"] == "workflow_dispatch",
            "MANAGED_SAME_SESSION_NEW_SLOT")
    deployed_at = deployed_source(control, gh, ctx)
    require(owner_grant(control, control_sha, gh, now) >= deployed_at, "MANAGED_GRANT_PREDATES_DEPLOYMENT")
    history = benchmark_gap_history(control, gh, ctx) if gap else run_history(control, gh, ctx)
    source_history_fence(control, gh)
    observed = clock()  # metadata validation must not freeze the provider clock
    require(observed >= now, "MANAGED_MARKET_CLOCK_REGRESSION")
    gate = capture_market_gate(control, observed)
    target_sessions = benchmark_sessions(control)
    if target_sessions:
        require(gate.get("session_date") == target_sessions[-1], "MANAGED_BENCHMARK_SESSION_CHANGED")
    endpoint = provider_endpoint_gate(gate["session_date"], observed) if gate["ready"] else None
    if not gate["ready"] or not endpoint["ready"]:
        marker = dict(schema="a1-managed-no-capture-v1",
                      status="SKIP_MARKET_WINDOW" if not gate["ready"] else "SKIP_PROVIDER_ENDPOINT_WINDOW",
                      managed_control_sha256=control_sha,run_id=ctx["run_id"],run_attempt=ctx["attempt"],
                      source_sha=ctx["head"],observed_at_utc=observed.isoformat(),market_gate=gate,
                      phase="BEFORE_CREDENTIALS",provider_requests=0,drive_requests=0,dispatches=0,
                      collection_enabled=False,source_admission=False,pit_verified=False,
                      economic_authority=False)
        if endpoint is not None:
            marker["provider_endpoint_gate"] = endpoint
        managed.write_report(args.meter, marker, [args.policy,args.inventory,args.output])
        return marker
    require_dec10_renewal_start(control, ctx, clock)
    key, secret = os.getenv("ALPACA_API_KEY", ""), os.getenv("ALPACA_API_SECRET", "")
    require(key and secret and digest((key + "\0" + secret).encode()) == control["credential_binding"],
            "MANAGED_CREDENTIAL_BINDING")
    identity = dict(managed_control_sha256=control_sha, run_id=ctx["run_id"],
                    run_attempt=ctx["attempt"], source_sha=ctx["head"],
                    parent_checkpoint_sha256=None, examined_before=0,
                    managed_worker_started_at=now.isoformat(),
                    managed_worker_deadline=deadline.isoformat())
    journal = Path(args.meter)
    journal.parent.mkdir(parents=True, exist_ok=True)
    meter = campaign.RuntimeMeter(control["per_run_allowance"], journal,
                                   deadline.isoformat(), identity, clock=clock)
    try:
        with meter.process_deadline(), tempfile.TemporaryDirectory(prefix="a1-managed-") as temp:
            drive = drive_factory(control["private_root_folder_id"], temp, meter=meter)
            require(digest(drive.owner.encode()) == control["owner_sha256"] and drive.free >= 2 * 1024**3,
                    "MANAGED_OWNER_OR_SPACE")
            for field in ("private_data_folder_id", "journal_folder_id", "evidence_folder_id"):
                drive.check(control[field], drive.root_id)
            bootstrap = rights_and_bootstrap(control, drive)
            result = execute(control, control_sha, policy, bootstrap, history, drive, meter, ctx,
                             key, secret, clock, final_meter_reader(gh, control, control_sha, deadline, clock),
                             market_preflight=gate, gh=gh)
        meter.finish("COMPLETE")
        result.update(provider_requests=meter.used["provider_gets"],
                      measured_usage=dict(meter.used), reserved_usage=control["per_run_allowance"],
                      github_metadata_requests=gh.calls, platform_total_cost_verified=False,
                      collection_enabled=True, dispatches=0)
        return result
    except BaseException:
        meter.finish("BLOCKED", "MANAGED_RUN_BLOCKED")
        raise


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--policy", required=True)
    p.add_argument("--inventory", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--meter", required=True)
    args = p.parse_args()
    result, code = {}, 0
    try:
        result = run(args)
    except Exception as exc:
        reason = str(exc)
        result = dict(status="BLOCKED", reason=reason if re.fullmatch(r"[A-Z_]{1,100}", reason)
                      else "MANAGED_INTERNAL", collection_enabled=False, source_admission=False,
                      pit_verified=False, economic_authority=False)
        code = 2
    managed.write_report(args.output, result, [args.policy, args.inventory, args.meter])
    print(json.dumps(result, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
