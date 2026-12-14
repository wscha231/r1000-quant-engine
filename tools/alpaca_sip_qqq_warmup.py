"""One private, manual SIP replay for the 49 QQQ warmup sessions."""
from __future__ import annotations

import argparse
from datetime import timedelta
import io
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlencode
import zipfile

from tools import alpaca_sip_benchmark_repair as archive
from tools import alpaca_sip_managed_refresh as runtime
from tools.twelve_private_capture import OwnerDrive, Refused, decode, digest, encoded, require

cap, campaign, managed = runtime.capture, runtime.campaign, runtime.managed
WORKFLOW = "a1_qqq_warmup_repair.yml"
WORKFLOW_PATH = ".github/workflows/" + WORKFLOW
RUN_NAME = "A1 SIP QQQ 49-session warmup archive"
TASK = "R1000-A1-QQQ-WARMUP-20261209"
SCHEMA = "a1-qqq-warmup-repair-v1"
WINDOW = ("QQQ", "2025-09-30", "2025-12-09", "2026-12-09", 49)
TICKERS = ["QQQ"]
BASES = ("raw", "split")
CAPS = dict(runtime.BENCHMARK_GAP_CAPS, provider_gets=3)
RESERVATION = dict(CAPS, active_seconds=runtime.JOB_RESERVATION_SECONDS, dispatches=1)
EXTRA_PINS = (WORKFLOW_PATH, "tools/alpaca_sip_qqq_warmup.py", "tools/alpaca_sip_benchmark_repair.py")
CONTROL_ENV = "A1_MANAGED_QQQ_WARMUP_CONTROL"
INPUT_ENV = "QQQ_WARMUP_EXPECTED_SHA"
FOLDERS = {"private_data_folder_id": "a1-qqq-warmup-20261209-data",
           "journal_folder_id": "a1-qqq-warmup-20261209-journal"}
NON_ADMISSION = dict(archive.NON_ADMISSION)
PRIOR_RUN = 49202647586
PRIOR_HEAD = "f5f9d13a6f6e58971dd6360cf568f30eded2592f"
PRIOR_CHECKPOINT = "d9a7456c2e41713d1c09d9b76921fb5cea3bd3e33440e4b649ffd7f8ac856711"
ROWS = 2 * WINDOW[-1]
PACK_LIMIT = 2 * archive.PAGE_LIMIT + 2 * runtime.MAX_STATE
CONTROL_FIELDS = {
    "schema", "repository", "task_key", "inventory_sha256", "policy_sha256", "not_before",
    "expires_at", "max_runs", "max_symbols_per_run", "max_active_seconds_per_run",
    "authorized_tickers", "execution_tickers", "backfill_tickers", "private_noncommercial",
    "supplier_rights_verified", "source_admission", "private_root_folder_id", "private_data_folder_id",
    "journal_folder_id", "evidence_folder_id", "credential_binding", "owner_sha256", "rights_ref",
    "opening_evidence_ref", "opening_evidence_sha256", "bootstrap_ref", "source_history_sha256",
    "opening_usage", "per_run_allowance", "cumulative_ceiling", "deployment", "code_pins", "qqq_warmup",
}


def scope():
    ticker, first, end, asof, count = WINDOW
    return dict(symbol=ticker, start=first, end_exclusive=end, asof=asof, sessions=count)


def control_digest(control):
    return runtime.sha({k: v for k, v in control.items() if k != "approval_reference"})


def validate_control(control, inventory_sha, policy_sha, now):
    require(isinstance(control, dict) and set(control) - {"approval_reference"} == CONTROL_FIELDS
            and control["task_key"] == TASK and control["authorized_tickers"] == TICKERS
            and control["execution_tickers"] == TICKERS and control["backfill_tickers"] == []
            and control["max_symbols_per_run"] == control["max_runs"] == 1,
            "QQQ_WARMUP_CONTROL")
    spec = control["qqq_warmup"]
    require(isinstance(spec, dict) and set(spec) == {
        "schema", "window", "expected_id", "prior_checkpoint_ref", "prior_journal_folder_id",
        "prior_data_folder_id", "additional_cost_usd"}
        and spec["schema"] == SCHEMA and spec["window"] == scope()
        and type(spec["additional_cost_usd"]) is int and spec["additional_cost_usd"] == 0,
        "QQQ_WARMUP_SCOPE")
    runtime.reference(spec["prior_checkpoint_ref"], runtime.MAX_STATE)
    require(spec["prior_checkpoint_ref"]["sha256"] == PRIOR_CHECKPOINT
            and isinstance(spec["expected_id"], str)
            and re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", spec["expected_id"]),
            "QQQ_WARMUP_PRIOR_ID")
    folders = [spec[k] for k in ("prior_journal_folder_id", "prior_data_folder_id")]
    require(all(isinstance(f, str) and re.fullmatch(r"[A-Za-z0-9_-]{10,100}", f) for f in folders)
            and len(set(folders + [control[k] for k in (*FOLDERS, "evidence_folder_id",
                                                       "private_root_folder_id")])) == 6, "QQQ_WARMUP_FOLDERS")
    pins = control["code_pins"]
    require(isinstance(pins, dict) and set(pins) == set(runtime.PIN_PATHS + EXTRA_PINS)
            and all(isinstance(h, str) and managed.SHA.fullmatch(h) for h in pins.values()), "QQQ_WARMUP_PINS")
    common = dict(control, code_pins={path: pins[path] for path in runtime.PIN_PATHS})
    runtime.validate_control(common, inventory_sha, policy_sha, now)
    # Account for the original 249 request and its later recovery even if a
    # final meter for the original failed capture is unavailable.
    require(control["per_run_allowance"] == CAPS
            and all(control["opening_usage"][k] >= 2 * v for k, v in archive.full_reservation().items())
            and all(control["cumulative_ceiling"][k] == control["opening_usage"][k] + v
                    for k, v in RESERVATION.items()), "QQQ_WARMUP_BUDGET")
    return common


def in_progress_slot(ctx, gh, approval, now):
    reply = gh(f"repos/{runtime.REPO}/actions/workflows/{WORKFLOW}/runs?per_page=100")
    rows = reply.get("workflow_runs")
    require(type(reply.get("total_count")) is int and isinstance(rows, list)
            and reply["total_count"] == len(rows) == 1, "QQQ_WARMUP_ALREADY_ATTEMPTED")
    row = rows[0]
    require(isinstance(row, dict) and row.get("id") == ctx["run_id"]
            and row.get("run_attempt") == 1 and row.get("status") == "in_progress"
            and row.get("display_title") == RUN_NAME and row.get("event") == "workflow_dispatch"
            and row.get("head_branch") == "master" and row.get("head_sha") == ctx["head"]
            and approval <= archive.receipt_time(row.get("created_at")) <= now, "QQQ_WARMUP_RUN_BINDING")


def check_other_writers(gh, now):
    # The completed predecessor is archival provenance, never an execution grant.
    prior = gh(f"repos/{runtime.REPO}/actions/workflows/{archive.WORKFLOW}/runs?per_page=100")
    rows = prior.get("workflow_runs")
    require(isinstance(rows, list) and prior.get("total_count") == len(rows) == 2
            and all(isinstance(r, dict) and r.get("run_attempt") == 1 and r.get("status") == "completed"
                    and r.get("event") == "workflow_dispatch" and r.get("head_branch") == "master" for r in rows)
            and {(r.get("id"), r.get("head_sha"), r.get("conclusion")) for r in rows}
            == {(archive.FAILED_RUN, archive.FAILED_HEAD, "failure"), (PRIOR_RUN, PRIOR_HEAD, "success")},
            "QQQ_WARMUP_PRIOR_HISTORY")
    query = urlencode(dict(created=">=" + (now - timedelta(days=2)).isoformat(), per_page=100))
    daily = gh(f"repos/{runtime.REPO}/actions/workflows/{runtime.WORKFLOW}/runs?" + query)
    rows = daily.get("workflow_runs")
    require(isinstance(rows, list) and type(daily.get("total_count")) is int
            and daily["total_count"] == len(rows) <= 100
            and all(isinstance(r, dict) and r.get("status") == "completed" for r in rows),
            "QQQ_WARMUP_DAILY_ACTIVE")


def preflight(args, gh, clock):
    archive.require_enabled()
    ctx = runtime.context_from_env()
    require(ctx["event"] == "workflow_dispatch" and ctx["attempt"] == 1
            and ctx["repository"] == runtime.REPO and ctx["ref"] == "refs/heads/master"
            and ctx["run_id"] > 0 and os.environ.get("GITHUB_WORKFLOW_REF")
            == f"{runtime.REPO}/{WORKFLOW_PATH}@refs/heads/master", "QQQ_WARMUP_WORKER")
    raw = os.environ.get(CONTROL_ENV, "").encode()
    require(0 < len(raw) <= 16384, "QQQ_WARMUP_CONTROL_REQUIRED")
    started = clock()
    policy, policy_sha = managed.load(args.policy)
    _, inventory_sha = managed.load(args.inventory)
    require(policy.get("automatic_capture_enabled") is True, "QQQ_WARMUP_POLICY")
    control = decode(raw)
    common = validate_control(control, inventory_sha, policy_sha, started)
    sha = control_digest(control)
    require(sha == os.environ.get(INPUT_ENV), "QQQ_WARMUP_DISPATCH_SHA")
    deadline = archive.worker_deadline(control, started)
    metadata = runtime.MetadataReader(gh, deadline, clock)
    for path in EXTRA_PINS:
        data = campaign.bounded_bytes(runtime.ROOT / path, 600_000)
        require(digest(data.replace(b"\r\n", b"\n")) == control["code_pins"][path], "QQQ_WARMUP_CODE_DRIFT")
    deployed = runtime.deployed_source(common, metadata, ctx)
    approval = runtime.owner_grant(control, sha, metadata, started)
    require(approval >= deployed, "MANAGED_GRANT_PREDATES_DEPLOYMENT")
    in_progress_slot(ctx, metadata, approval, started)
    runtime.source_history_fence(control, metadata)
    check_other_writers(metadata, started)
    observed = clock()
    require(started <= observed < deadline and runtime.provider_endpoint_gate(WINDOW[3], observed)["ready"],
            "QQQ_WARMUP_UNSETTLED")
    return ctx, control, sha, started, observed, deadline, metadata, approval


def verify_prior_identity(drive, control):
    spec = control["qqq_warmup"]
    for k in ("prior_journal_folder_id", "prior_data_folder_id"):
        drive.check(spec[k], drive.root_id)
    previous = decode(runtime.private_bytes(drive, spec["prior_journal_folder_id"],
                                           spec["prior_checkpoint_ref"], runtime.MAX_STATE))
    require(isinstance(previous, dict) and previous.get("schema") == archive.SCHEMA
            and previous.get("state") == "COMPLETE" and previous.get("run_id") == PRIOR_RUN
            and previous.get("run_attempt") == 1 and previous.get("source_sha") == PRIOR_HEAD
            and previous.get("session") == WINDOW[3] and previous.get("rows") == 498,
            "QQQ_WARMUP_PRIOR_CHECKPOINT")
    pack = runtime.private_bytes(drive, spec["prior_data_folder_id"], previous["groups"]["QQQ"]["raw"], PACK_LIMIT)
    with zipfile.ZipFile(io.BytesIO(pack)) as z:
        manifests = [info for info in z.infolist() if info.filename == "capture.json"]
        require(len(manifests) == 1 and manifests[0].file_size <= runtime.MAX_STATE, "QQQ_WARMUP_PRIOR_MANIFEST")
        manifest = decode(z.read(manifests[0]))
    require(isinstance(manifest, dict) and manifest.get("schema") == archive.SCHEMA
            and manifest.get("ticker") == "QQQ" and manifest.get("source") == cap.SOURCE
            and manifest.get("source_sha") == PRIOR_HEAD
            and manifest.get("control_sha256") == previous.get("control_sha256"), "QQQ_WARMUP_PRIOR_MANIFEST")
    archive.verify_assets(manifest.get("assets"), {"QQQ": spec["expected_id"]}, TICKERS)


def write_verified(drive, folder, raw, suffix, maximum):
    require(0 < len(raw) <= maximum, "QQQ_WARMUP_OBJECT_SIZE")
    ref = cap.persist_object(drive, folder, raw, suffix)
    require(runtime.private_bytes(drive, folder, ref, maximum) == raw, "QQQ_WARMUP_READBACK")
    return ref


def sessions():
    days = runtime.expected_sessions(WINDOW[1], WINDOW[2])
    require(len(days) == WINDOW[-1] and min(days) == WINDOW[1] and max(days) == "2025-12-08",
            "QQQ_WARMUP_CALENDAR")
    return days


def collect_pack(meter, control, packet, clock, reserved_at, deadline, key, secret):
    last = reserved_at

    def timed_get(url, **kwargs):
        nonlocal last
        archive.require_enabled()
        start = clock()
        require(last <= start < deadline, "QQQ_WARMUP_CLOCK_ORDER")
        raw = meter.perform(url, **kwargs)
        last = clock()
        require(start <= last < deadline, "QQQ_WARMUP_CLOCK_ORDER")
        return raw, last

    def get_asset(url, **kwargs):
        raw, _ = timed_get(url, **kwargs)
        return raw

    ids = {"QQQ": control["qqq_warmup"]["expected_id"]}
    assets = cap.precheck_assets(TICKERS, key, secret, get_asset)
    archive.verify_assets(assets, ids, TICKERS)
    assets[0]["collected_at_utc"] = last.isoformat()
    pages, members = {}, {}
    rows = []
    days = sessions()
    for basis in BASES:
        page, body = archive.request_basis(WINDOW, basis, timed_get, key, secret)
        pages[basis] = page
        members[page["sha256"] + ".json"] = body
        rows.extend(archive.normalized_rows(WINDOW, basis, body, days))
    normalized = encoded(rows)
    normalized_sha = digest(normalized)
    members[normalized_sha + ".json"] = normalized
    members["capture.json"] = encoded(dict(packet, source=cap.SOURCE, pages=pages, assets=assets,
                                          normalized_sha256=normalized_sha,
                                          prior_checkpoint_sha256=PRIOR_CHECKPOINT, **NON_ADMISSION))
    return cap.zip_bytes(members)


def read_pack(raw, control, packet, reserved_at, observed_through):
    expected = {"capture.json"}
    rows = []
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        members = z.infolist()
        names = {i.filename for i in members}
        require(3 <= len(names) == len(members) <= 4 and expected <= names
                and all(0 < i.file_size <= archive.PAGE_LIMIT for i in members), "QQQ_WARMUP_PACK")
        manifest = decode(z.read("capture.json"))
        require(isinstance(manifest, dict) and manifest.get("source") == cap.SOURCE
                and manifest.get("window") == scope() and manifest.get("prior_checkpoint_sha256") == PRIOR_CHECKPOINT
                and all(manifest.get(k) == v for k, v in packet.items())
                and all(manifest.get(k) is False for k in NON_ADMISSION), "QQQ_WARMUP_MANIFEST")
        archive.verify_assets(manifest.get("assets"), {"QQQ": control["qqq_warmup"]["expected_id"]}, TICKERS)
        clocks = [reserved_at, archive.receipt_time(manifest["assets"][0].get("collected_at_utc"))]
        pages, days = manifest.get("pages"), sessions()
        require(isinstance(pages, dict) and set(pages) == set(BASES), "QQQ_WARMUP_PAGES")
        for basis in BASES:
            page = pages[basis]
            require(isinstance(page, dict) and page.get("request") == archive.wire_query(WINDOW, basis)
                    and isinstance(page.get("sha256"), str) and managed.SHA.fullmatch(page["sha256"])
                    and type(page.get("bytes")) is int, "QQQ_WARMUP_PAGE")
            member = page["sha256"] + ".json"
            require(member in names, "QQQ_WARMUP_PAGE")
            body = z.read(member)
            require(len(body) == page["bytes"] and digest(body) == page["sha256"], "QQQ_WARMUP_PAGE")
            expected.add(member)
            clocks.append(archive.receipt_time(page.get("received_at_utc")))
            rows.extend(archive.normalized_rows(WINDOW, basis, body, days))
        clocks.append(observed_through)
        require(all(a <= b for a, b in zip(clocks, clocks[1:])), "QQQ_WARMUP_CLOCK_ORDER")
        normalized = encoded(rows)
        sha = digest(normalized)
        member = sha + ".json"
        require(len(rows) == ROWS and member not in expected and names == expected | {member}
                and manifest.get("normalized_sha256") == sha and z.read(member) == normalized,
                "QQQ_WARMUP_NORMALIZED")
    return rows


def read_complete(drive, control, sha, checkpoint_ref, meter_bytes, meter_sha, *, clock=campaign.utc):
    """Read private originals given the independently accepted run and final meter digest."""
    require(control_digest(control) == sha and isinstance(meter_bytes, bytes)
            and 0 < len(meter_bytes) <= runtime.MAX_STATE and digest(meter_bytes) == meter_sha,
            "QQQ_WARMUP_METER_HASH")
    proof = decode(meter_bytes)
    journal = control["journal_folder_id"]
    final = decode(runtime.private_bytes(drive, journal, checkpoint_ref, runtime.MAX_STATE))
    require(isinstance(proof, dict) and isinstance(final, dict) and final.get("schema") == SCHEMA
            and final.get("state") == "COMPLETE" and final.get("rows") == ROWS
            and final.get("window") == scope() and final.get("control_sha256") == sha
            and proof.get("schema") == "a1-sip-campaign-meter-v1" and proof.get("qqq_warmup") == SCHEMA
            and proof.get("status") == "COMPLETE" and proof.get("finalized") is True and proof.get("reason") is None
            and proof.get("checkpoint_sha256") == checkpoint_ref["sha256"] and proof.get("rows_verified") == ROWS
            and proof.get("managed_control_sha256") == sha and proof.get("allowance") == CAPS
            and type(final.get("run_id")) is int and final["run_id"] > 0 and final.get("run_attempt") == 1
            and isinstance(final.get("source_sha"), str) and re.fullmatch(r"[0-9a-f]{40}", final["source_sha"])
            and all(final.get(k) == proof.get(k) for k in ("run_id", "run_attempt", "source_sha"))
            and all(final.get(k) is False for k in NON_ADMISSION)
            and all(proof.get(k) is False for k in ("source_admission", "pit_verified", "economic_authority")),
            "QQQ_WARMUP_FINAL_METER")
    usage, before = proof.get("usage"), final.get("usage_before_terminal")
    require(isinstance(usage, dict) and isinstance(before, dict) and set(usage) == set(before) == set(CAPS)
            and all(type(usage[k]) is int and type(before[k]) is int and 0 <= before[k] <= usage[k] <= CAPS[k]
                    for k in CAPS) and usage["provider_gets"] == before["provider_gets"] == CAPS["provider_gets"],
            "QQQ_WARMUP_USAGE")
    ref = final.get("reservation")
    reserved = decode(runtime.private_bytes(drive, journal, ref, runtime.MAX_STATE))
    packet = {k: final[k] for k in ("schema", "run_id", "run_attempt", "source_sha", "control_sha256", "window")}
    require(isinstance(reserved, dict) and reserved.get("state") == "RESERVED"
            and reserved.get("allowance") == CAPS and reserved.get("opening_usage") == control["opening_usage"]
            and ref["sha256"] == proof.get("qqq_warmup_reserved_sha256")
            and all(reserved.get(k) == v for k, v in packet.items()), "QQQ_WARMUP_RESERVATION")
    started = archive.receipt_time(proof.get("managed_worker_started_at"))
    checked = archive.receipt_time(reserved.get("checked_at"))
    reserved_at = archive.receipt_time(reserved.get("started_at"))
    completed = archive.receipt_time(final.get("completed_at"))
    finalized = archive.receipt_time(proof.get("qqq_warmup_finalized_at"))
    deadline = archive.receipt_time(proof.get("managed_worker_deadline"))
    require(deadline == archive.worker_deadline(control, started)
            and checked == archive.receipt_time(proof.get("qqq_warmup_checked_at"))
            and started <= checked <= reserved_at <= completed <= finalized < deadline and finalized <= clock(),
            "QQQ_WARMUP_CLOCK_ORDER")
    require(digest(drive.owner.encode()) == control["owner_sha256"], "MANAGED_OWNER_OR_SPACE")
    validate_control(control, control["inventory_sha256"], control["policy_sha256"], started)
    require(runtime.rights_and_bootstrap(control, drive)["groups"] == [], "QQQ_WARMUP_BOOTSTRAP")
    verify_prior_identity(drive, control)
    pack = runtime.private_bytes(drive, control["private_data_folder_id"], final.get("pack"), PACK_LIMIT)
    return read_pack(pack, control, packet, reserved_at, completed)


def run(args, *, gh=campaign.gh_json, drive_factory=OwnerDrive, clock=campaign.utc,
        meter_factory=campaign.RuntimeMeter):
    ctx, control, sha, started, checked, deadline, metadata, approval = preflight(args, gh, clock)
    if args.authorize_only:
        return dict(status="QQQ_WARMUP_PREFLIGHT_VERIFIED", provider_requests=0, drive_requests=0, **NON_ADMISSION)
    archive.require_enabled()
    key, secret = os.environ.get("ALPACA_API_KEY", ""), os.environ.get("ALPACA_API_SECRET", "")
    require(key and secret and digest((key + "\0" + secret).encode()) == control["credential_binding"],
            "MANAGED_CREDENTIAL_ACCOUNT_MISMATCH")
    producer = dict(run_id=ctx["run_id"], run_attempt=ctx["attempt"], source_sha=ctx["head"])
    packet = dict(schema=SCHEMA, **producer, control_sha256=sha, window=scope())
    identity = dict(**producer, managed_control_sha256=sha, qqq_warmup=SCHEMA, examined_before=0,
                    parent_checkpoint_sha256=None, managed_worker_started_at=started.isoformat(),
                    managed_worker_deadline=deadline.isoformat(), qqq_warmup_checked_at=checked.isoformat())
    args.meter.parent.mkdir(parents=True, exist_ok=True)
    meter = meter_factory(CAPS, args.meter, deadline.isoformat(), identity, clock=clock, asset_symbols=TICKERS)
    folder, journal = control["private_data_folder_id"], control["journal_folder_id"]
    try:
        with meter.process_deadline(), tempfile.TemporaryDirectory(prefix="a1-qqq-warmup-") as tmp:
            drive = drive_factory(control["private_root_folder_id"], tmp, meter=meter)
            require(digest(drive.owner.encode()) == control["owner_sha256"] and drive.free >= 2 * 1024**3,
                    "MANAGED_OWNER_OR_SPACE")
            drive.check(control["evidence_folder_id"], drive.root_id)
            for field, expected in FOLDERS.items():
                candidate = control[field]
                drive.check(candidate, drive.root_id)
                require(drive.get("files/" + candidate, {"fields": "id,name"}) == dict(id=candidate, name=expected),
                        "QQQ_WARMUP_FOLDER_SCOPE")
                query = urlencode(dict(q=f"'{candidate}' in parents and trashed=false",
                                       fields="nextPageToken,files(id)", pageSize=2))
                current = decode(drive.request("https://www.googleapis.com/drive/v3/files?" + query, limit=65536))
                require(isinstance(current, dict) and current.get("nextPageToken") is None
                        and current.get("files") == [], "QQQ_WARMUP_FOLDER_USED")
            require(runtime.rights_and_bootstrap(control, drive)["groups"] == [], "QQQ_WARMUP_BOOTSTRAP")
            verify_prior_identity(drive, control)
            in_progress_slot(ctx, metadata, approval, clock())
            runtime.source_history_fence(control, metadata)
            check_other_writers(metadata, clock())
            archive.require_enabled()
            reserved_at = clock()
            require(checked <= reserved_at < deadline, "QQQ_WARMUP_CLOCK_ORDER")
            reservation = dict(packet, state="RESERVED", allowance=CAPS, opening_usage=control["opening_usage"],
                               started_at=reserved_at.isoformat(), checked_at=checked.isoformat())
            reserved_ref = write_verified(drive, journal, encoded(reservation), ".json", runtime.MAX_STATE)
            meter.identity["qqq_warmup_reserved_sha256"] = reserved_ref["sha256"]
            meter.save()
            pack = collect_pack(meter, control, packet, clock, reserved_at, deadline, key, secret)
            pack_ref = write_verified(drive, folder, pack, ".zip", PACK_LIMIT)
            completed = clock()
            read_pack(pack, control, packet, reserved_at, completed)
            require(completed < deadline and meter.used["provider_gets"] == CAPS["provider_gets"],
                    "QQQ_WARMUP_INCOMPLETE")
            final = dict(packet, state="COMPLETE", rows=ROWS, pack=pack_ref, reservation=reserved_ref,
                         completed_at=completed.isoformat(), usage_before_terminal=dict(meter.used), **NON_ADMISSION)
            ref = write_verified(drive, journal, encoded(final), ".json", runtime.MAX_STATE)
            finalized = clock()
            require(completed <= finalized < deadline, "QQQ_WARMUP_CLOCK_ORDER")
            meter.identity["qqq_warmup_finalized_at"] = finalized.isoformat()
            meter.checkpoint_sha, meter.rows = ref["sha256"], ROWS
            meter.finish("COMPLETE")
    except BaseException as exc:
        meter.identity.pop("qqq_warmup_finalized_at", None)
        meter.checkpoint_sha, meter.rows = None, 0
        meter.finish("BLOCKED", safe_reason(exc))
        raise
    return dict(status="QQQ_WARMUP_CHECKPOINT_VERIFIED", **producer, **NON_ADMISSION, window=scope(), rows=ROWS,
                checkpoint_sha256=ref["sha256"], reservation_sha256=reserved_ref["sha256"],
                pack_sha256=pack_ref["sha256"], final_meter_sha256=digest(campaign.bounded_bytes(
                    args.meter, runtime.MAX_STATE)), measured_usage=dict(meter.used), reserved_usage=CAPS,
                additional_cost_usd_authorized=0, platform_total_cost_verified=False, readback_verified=True)


def safe_reason(exc):
    reason = str(exc)
    return reason if isinstance(exc, Refused) and re.fullmatch(r"[A-Z_]{1,80}", reason) else "QQQ_WARMUP_INTERNAL"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("policy", "inventory", "output", "meter"):
        parser.add_argument("--" + field, required=True, type=Path)
    parser.add_argument("--authorize-only", action="store_true")
    args = parser.parse_args()
    for path, other in ((args.meter, args.output), (args.output, args.meter)):
        managed.protect_output(path, [args.policy, args.inventory, other])
    require(not args.meter.exists() and not args.output.exists(), "QQQ_WARMUP_EXISTING_OUTPUT")
    try:
        result, code = run(args), 0
    except Exception as exc:
        result, code = dict(status="BLOCKED", reason=safe_reason(exc), **NON_ADMISSION), 2
        if not args.meter.exists():
            result.update(provider_requests=0, drive_requests=0)
    managed.write_report(args.output, result, [args.meter, args.policy, args.inventory])
    print(encoded(result).decode().strip())
    return code


if __name__ == "__main__":
    raise SystemExit(main())
