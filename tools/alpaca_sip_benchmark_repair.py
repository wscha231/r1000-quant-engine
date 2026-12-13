"""One protected, private SPY/QQQ archive supplement for the 2026-12-09 cutoff."""
from __future__ import annotations

import argparse
from datetime import timedelta, timezone
import gzip
import io
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import parse_qs, urlencode, urlsplit
import zipfile

from tools import alpaca_sip_managed_refresh as runtime
from tools.twelve_private_capture import OwnerDrive, Refused, decode, digest, encoded, require

cap, campaign, managed = runtime.capture, runtime.campaign, runtime.managed
WORKFLOW = "a1_benchmark_price_repair.yml"
WORKFLOW_PATH = ".github/workflows/" + WORKFLOW
RUN_NAME = "A1 SIP SPY-QQQ December 2026 archive supplement"
TASK = "R1000-A1-SPY-QQQ-ARCHIVE-20261209"
DECISION_SESSION = "2026-12-09"
SCHEMA = "a1-benchmark-price-repair-v1"
WINDOWS = (
    ("SPY", "2025-09-30", "2025-11-15", "2026-10-13", 34),
    ("QQQ", "2025-12-09", "2026-10-17", "2026-12-09", 215),
)
SYMBOLS = sorted(w[0] for w in WINDOWS)
BASES = ("raw", "split")
CAPS = dict(runtime.BENCHMARK_GAP_CAPS, provider_gets=6)
EXTRA_PINS = (WORKFLOW_PATH, "tools/alpaca_sip_benchmark_repair.py")
FOLDERS = {
    "private_data_folder_id": "a1-benchmark-repair-20261209-data",
    "journal_folder_id": "a1-benchmark-repair-20261209-journal",
}
NON_ADMISSION = dict(source_admission=False, pit_verified=False, economic_authority=False,
                     historical_identity_verified=False, commercial_use_authorized=False)
TOTAL_CELLS = sum(w[4] for w in WINDOWS)
PAGE_LIMIT = 512 * 1024  # More than one full fixture response; no pagination is authorized.


def window_rows():
    return [dict(symbol=t, start=first, end_exclusive=end, asof=asof, sessions=count)
            for t, first, end, asof, count in WINDOWS]


def validate_asset_ids(ids):
    require(isinstance(ids, dict) and set(ids) == set(SYMBOLS)
            and all(isinstance(v, str) and re.fullmatch(
                r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", v) for v in ids.values())
            and len({v.lower() for v in ids.values()}) == len(SYMBOLS), "BENCHMARK_REPAIR_IDS")


def validate_control(control, inventory_sha, policy_sha, now):
    require(isinstance(control, dict) and control.get("task_key") == TASK
            and control.get("authorized_tickers") == SYMBOLS and control.get("execution_tickers") == SYMBOLS
            and control.get("backfill_tickers") == [] and control.get("max_symbols_per_run") == len(SYMBOLS)
            and control.get("max_runs") == 1 and control.get("include_previous_close", False) is False
            and not {"benchmark_gap_recovery", "first_capture_identity", "retained_qqq_from_session",
                     "cadence", "reviewed_close_continuation", "same_session_recovery", "budget_renewal"}
                    .intersection(control), "BENCHMARK_REPAIR_CONTROL")
    spec = control.get("benchmark_price_repair")
    require(isinstance(spec, dict) and set(spec) ==
            {"schema", "decision_session", "windows", "evidence_ref", "expected_ids", "additional_cost_usd"}
            and spec["schema"] == SCHEMA and spec["decision_session"] == DECISION_SESSION
            and spec["windows"] == window_rows() and type(spec["additional_cost_usd"]) is int
            and spec["additional_cost_usd"] == 0, "BENCHMARK_REPAIR_SCOPE")
    runtime.reference(spec["evidence_ref"], runtime.MAX_STATE)
    validate_asset_ids(spec["expected_ids"])
    pins = control.get("code_pins")
    require(isinstance(pins, dict) and set(pins) == set(runtime.PIN_PATHS + EXTRA_PINS)
            and all(isinstance(h, str) and managed.SHA.fullmatch(h) for h in pins.values()),
            "BENCHMARK_REPAIR_PINS")
    # The common validator covers rights, immutable inputs, limits, and clocks.
    # The owner grant below binds the full control, including the two new pins.
    common = dict(control, code_pins={path: pins[path] for path in runtime.PIN_PATHS})
    runtime.validate_control(common, inventory_sha, policy_sha, now)
    require(control["per_run_allowance"] == CAPS
            and all(control["cumulative_ceiling"][k] == control["opening_usage"][k] + amount
                    for k, amount in dict(CAPS, active_seconds=runtime.JOB_RESERVATION_SECONDS, dispatches=1).items()),
            "BENCHMARK_REPAIR_BUDGET")
    return common, runtime.sha({k: v for k, v in control.items() if k != "approval_reference"})


def require_enabled():
    require(os.environ.get("A1_MANAGED_OHLCV_ENABLED") == "true", "BENCHMARK_REPAIR_DISABLED")


def receipt_time(value):
    require(isinstance(value, str) and cap.valid_clock(value), "BENCHMARK_REPAIR_CLOCK")
    return campaign.utc(value)


def worker_deadline(control, started):
    expires_at = receipt_time(control.get("expires_at"))
    require(receipt_time(control.get("not_before")) <= started < expires_at, "BENCHMARK_REPAIR_CLOCK_ORDER")
    deadline = min(expires_at, started + timedelta(seconds=control["max_active_seconds_per_run"]))
    # Both preflight and the independent reader use the worker's UTC day.
    midnight = started.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    require(midnight + timedelta(hours=3) <= started < deadline
            <= midnight + timedelta(hours=22, minutes=30), "BENCHMARK_REPAIR_SCHEDULE_FENCE")
    return deadline


def preflight(args, gh, clock):
    require_enabled()
    ctx = runtime.context_from_env()
    require(ctx["event"] == "workflow_dispatch" and ctx["attempt"] == 1
            and ctx["repository"] == runtime.REPO and ctx["ref"] == "refs/heads/master"
            and ctx["run_id"] > 0 and os.environ.get("GITHUB_WORKFLOW_REF") ==
            f"{runtime.REPO}/{WORKFLOW_PATH}@refs/heads/master", "BENCHMARK_REPAIR_WORKER")
    raw = os.environ.get("A1_MANAGED_BENCHMARK_REPAIR_CONTROL", "").encode()
    require(0 < len(raw) <= 16384, "BENCHMARK_REPAIR_CONTROL_REQUIRED")
    now = clock()
    policy, policy_sha = managed.load(args.policy)
    _, inventory_sha = managed.load(args.inventory)
    require(policy.get("automatic_capture_enabled") is True, "BENCHMARK_REPAIR_POLICY")
    control = decode(raw)
    common, control_sha = validate_control(control, inventory_sha, policy_sha, now)
    require(control_sha == os.environ.get("BENCHMARK_REPAIR_EXPECTED_SHA"), "BENCHMARK_REPAIR_DISPATCH_SHA")
    deadline = worker_deadline(control, now)
    gh = runtime.MetadataReader(gh, deadline, clock)
    for path in EXTRA_PINS:
        require(digest(campaign.bounded_bytes(runtime.ROOT / path, 600_000).replace(b"\r\n", b"\n"))
                == control["code_pins"][path], "BENCHMARK_REPAIR_CODE_DRIFT")
    deployed = runtime.deployed_source(common, gh, ctx)
    approval = runtime.owner_grant(control, control_sha, gh, now)
    require(approval >= deployed, "MANAGED_GRANT_PREDATES_DEPLOYMENT")

    # Scope-wide one-shot fence. A new control, journal or run attempt cannot reset it.
    query = urlencode(dict(branch="master", per_page=100))
    reply = gh(f"repos/{runtime.REPO}/actions/workflows/{WORKFLOW}/runs?" + query)
    rows = reply.get("workflow_runs")
    require(type(reply.get("total_count")) is int and isinstance(rows, list)
            and reply["total_count"] == len(rows) == 1, "BENCHMARK_REPAIR_ALREADY_ATTEMPTED")
    row = rows[0]
    require(isinstance(row, dict) and row.get("id") == ctx["run_id"] and row.get("status") == "in_progress"
            and row.get("display_title") == RUN_NAME and row.get("event") == "workflow_dispatch"
            and row.get("head_branch") == "master" and row.get("head_sha") == ctx["head"]
            and row.get("run_attempt") == 1
            and approval <= campaign.utc(row.get("created_at")) <= now, "BENCHMARK_REPAIR_RUN_BINDING")
    runtime.source_history_fence(control, gh)
    checked = clock()
    require(now <= checked < deadline, "BENCHMARK_REPAIR_CLOCK_ORDER")
    midnight = now.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    scheduled = gh(f"repos/{runtime.REPO}/actions/workflows/{runtime.WORKFLOW}/runs?"
                   + urlencode(dict(event="schedule", created=">=" + (midnight - timedelta(days=2)).isoformat(),
                                    per_page=100)))
    active = scheduled.get("workflow_runs")
    require(isinstance(active, list) and type(scheduled.get("total_count")) is int
            and scheduled["total_count"] == len(active) <= 100
            and all(isinstance(r, dict) and r.get("status") == "completed" for r in active),
            "BENCHMARK_REPAIR_SCHEDULE_ACTIVE")
    observed = clock()
    require(checked <= observed < deadline, "BENCHMARK_REPAIR_CLOCK_ORDER")
    require(all(runtime.provider_endpoint_gate(cap.mapping_asof(end), observed)["ready"]
                for _, _, end, _, _ in WINDOWS), "BENCHMARK_REPAIR_UNSETTLED")
    return ctx, control, control_sha, now, deadline, observed


def wire_query(window, basis, *, legacy=False):
    ticker, first, end, asof, _ = window
    last_day = cap.mapping_asof(end)
    return dict(symbols=ticker, timeframe="1Day", start=first + "T00:00:00Z",
                end=last_day + "T23:59:59Z", adjustment=basis, feed="sip", limit="10000",
                sort="asc", asof=last_day if legacy else asof)


def request_basis(window, basis, timed_get, key, secret):
    expected = wire_query(window, basis, legacy=True)
    actual = wire_query(window, basis)
    evidence = {}

    def scoped_get(url, **kwargs):
        request = urlsplit(url)
        require(not evidence and url.split("?")[0] == cap.URL
                and parse_qs(request.query) == {k: [v] for k, v in expected.items()},
                "BENCHMARK_REPAIR_WIRE_QUERY")
        kwargs["limit"] = PAGE_LIMIT
        raw, received_at = timed_get(cap.URL + "?" + urlencode(actual), **kwargs)
        payload = cap.credential_safe_json(raw, (key, secret))
        require(isinstance(payload, dict) and "next_page_token" in payload
                and payload["next_page_token"] is None, "BENCHMARK_REPAIR_PAGINATION")
        evidence.update(request=actual, received_at_utc=received_at.isoformat(), sha256=digest(raw), bytes=len(raw))
        return raw

    ticker, first, end, _, _ = window
    members, _, _ = cap.request_pages([ticker], basis, first, end, key, secret, get=scoped_get)
    require(len(members) == 1, "BENCHMARK_REPAIR_PAGE")
    return evidence, next(iter(members.values()))


def verify_assets(evidence, ids, names):
    cap.verify_asset_evidence(evidence, names)
    require(all(cap.asset_supported(row)
                and cap.asset_record(row["response_utf8"].encode(), row["symbol"])["id"].lower()
                == ids[row["symbol"]].lower() for row in evidence), "BENCHMARK_REPAIR_IDS")


def normalized_rows(window, basis, raw, sessions):
    ticker, first, end, _, _ = window
    payload = decode(raw)
    require(isinstance(payload, dict) and "next_page_token" in payload and payload["next_page_token"] is None
            and isinstance(payload.get("bars"), dict) and set(payload["bars"]) == {ticker},
            "BENCHMARK_REPAIR_BARS")
    rows = cap.normalize(payload["bars"][ticker], ticker, basis, first, end)
    require({row["date"] for row in rows} == sessions, "BENCHMARK_REPAIR_GRID")
    return rows


def archive_groups(drive, folder, meter, control_sha, producer_sha, ids, key, secret, clock,
                   *, reserved_at, deadline):
    last_received = reserved_at

    def timed_get(url, **kwargs):
        nonlocal last_received
        requested = clock()
        require(last_received <= requested < deadline, "BENCHMARK_REPAIR_CLOCK_ORDER")
        raw = meter.perform(url, **kwargs)
        received = clock()
        require(requested <= received < deadline, "BENCHMARK_REPAIR_CLOCK_ORDER")
        last_received = received
        return raw, received

    asset_receipts = {}

    def get_asset(url, **kwargs):
        raw, received = timed_get(url, **kwargs)
        asset_receipts[url] = received.isoformat()
        return raw

    all_assets = cap.precheck_assets(SYMBOLS, key, secret, get_asset)
    verify_assets(all_assets, ids, SYMBOLS)
    for row in all_assets:
        # The shared collector samples before dispatch. Bind this archive to actual body receipt.
        row["collected_at_utc"] = asset_receipts[row["url"]]
    groups = {}
    for window in WINDOWS:
        ticker, first, end, _, count = window
        days = runtime.expected_sessions(first, end)
        require(len(days) == count, "BENCHMARK_REPAIR_CALENDAR")
        pages, members, rows = {}, {}, []
        for basis in BASES:
            page, raw = request_basis(window, basis, timed_get, key, secret)
            pages[basis], members[page["sha256"] + ".json"] = page, raw
            rows.extend(normalized_rows(window, basis, raw, days))
        manifest = dict(schema=SCHEMA, source=cap.SOURCE, ticker=ticker, control_sha256=control_sha,
                        source_sha=producer_sha, pages=pages,
                        assets=[row for row in all_assets if row["symbol"] == ticker], **NON_ADMISSION)
        members["capture.json"] = encoded(manifest)
        groups[ticker] = dict(
            raw=cap.persist_object(drive, folder, cap.zip_bytes(members), ".zip"),
            normalized=cap.persist_object(drive, folder, gzip.compress(b"".join(map(encoded, rows)), mtime=0),
                                          ".jsonl.gz"),
        )
    return groups


def read_groups(drive, folder, groups, control_sha, producer_sha, ids, *, reserved_at, observed_through):
    """Verify both private packs, and return the original RAW/SPLIT observations by (date, ticker)."""
    validate_asset_ids(ids)
    require(isinstance(groups, dict) and set(groups) == set(SYMBOLS), "BENCHMARK_REPAIR_GROUPS")
    output, asset_times, price_times = {}, {}, []
    for window in WINDOWS:
        ticker, first, end, _, count = window
        refs = groups[ticker]
        require(isinstance(refs, dict) and set(refs) == {"raw", "normalized"}, "BENCHMARK_REPAIR_REFERENCES")
        pack = runtime.private_bytes(drive, folder, refs["raw"], 2 * PAGE_LIMIT + runtime.MAX_STATE)
        normalized = runtime.private_bytes(drive, folder, refs["normalized"], PAGE_LIMIT)
        days = runtime.expected_sessions(first, end)
        require(len(days) == count, "BENCHMARK_REPAIR_CALENDAR")
        restored = []
        with zipfile.ZipFile(io.BytesIO(pack)) as archive:
            infos = archive.infolist()
            members = {item.filename for item in infos}
            require(len(members) == len(infos) <= 3 and "capture.json" in members
                    and all(item.file_size <= PAGE_LIMIT for item in infos), "BENCHMARK_REPAIR_ARCHIVE")
            manifest = decode(archive.read("capture.json"))
            require(isinstance(manifest, dict) and manifest.get("schema") == SCHEMA
                    and manifest.get("source") == cap.SOURCE and manifest.get("ticker") == ticker
                    and manifest.get("control_sha256") == control_sha and manifest.get("source_sha") == producer_sha
                    and all(manifest.get(k) is False for k in NON_ADMISSION), "BENCHMARK_REPAIR_MANIFEST")
            verify_assets(manifest.get("assets"), ids, [ticker])
            asset_times[ticker] = receipt_time(manifest["assets"][0].get("collected_at_utc"))
            pages = manifest.get("pages")
            require(isinstance(pages, dict) and set(pages) == set(BASES), "BENCHMARK_REPAIR_PAGES")
            expected_members = {"capture.json"}
            for basis in BASES:
                page = pages[basis]
                require(isinstance(page, dict) and page.get("request") == wire_query(window, basis)
                        and isinstance(page.get("sha256"), str) and managed.SHA.fullmatch(page["sha256"])
                        and type(page.get("bytes")) is int, "BENCHMARK_REPAIR_ARCHIVE_REQUEST")
                price_times.append(receipt_time(page.get("received_at_utc")))
                member = page["sha256"] + ".json"
                require(member in members, "BENCHMARK_REPAIR_PAGE_MISSING")
                raw = archive.read(member)
                require(len(raw) == page["bytes"] and digest(raw) == page["sha256"], "BENCHMARK_REPAIR_PAGE_HASH")
                expected_members.add(member)
                restored.extend(normalized_rows(window, basis, raw, days))
            require(members == expected_members, "BENCHMARK_REPAIR_ARCHIVE")
        with gzip.GzipFile(fileobj=io.BytesIO(normalized)) as stream:
            require(stream.read(PAGE_LIMIT + 1) == b"".join(map(encoded, restored)), "BENCHMARK_REPAIR_NORMALIZED")
        for row in restored:
            output.setdefault((row["date"], ticker), {})[row["adjustment"]] = row
    clocks = [reserved_at, *(asset_times[ticker] for ticker in SYMBOLS), *price_times, observed_through]
    require(all(earlier <= later for earlier, later in zip(clocks, clocks[1:])), "BENCHMARK_REPAIR_CLOCK_ORDER")
    return output


def require_private_empty_folders(drive, control):
    for field, name in FOLDERS.items():
        folder = control[field]
        drive.check(folder, drive.root_id)
        info = drive.get("files/" + folder, {"fields": "id,name"})
        require(info.get("id") == folder and info.get("name") == name, "BENCHMARK_REPAIR_FOLDER_SCOPE")
        query = urlencode(dict(q=f"'{folder}' in parents and trashed=false",
                               fields="nextPageToken,files(id)", pageSize=2))
        current = decode(drive.request("https://www.googleapis.com/drive/v3/files?" + query, limit=65536))
        require(isinstance(current, dict) and current.get("nextPageToken") is None
                and current.get("files") == [], "BENCHMARK_REPAIR_FOLDER_USED")


def read_complete(drive, control, control_sha, terminal_ref, meter_bytes, meter_sha, *, clock=campaign.utc):
    """Use the meter digest from the accepted workflow artifact and reverify private custody."""
    require(isinstance(control, dict)
            and runtime.sha({k: v for k, v in control.items() if k != "approval_reference"}) == control_sha,
            "BENCHMARK_REPAIR_CONTROL_HASH")
    require(isinstance(meter_bytes, bytes) and 0 < len(meter_bytes) <= runtime.MAX_STATE
            and digest(meter_bytes) == meter_sha, "BENCHMARK_REPAIR_METER_HASH")
    final_meter = decode(meter_bytes)
    journal = control["journal_folder_id"]
    terminal = decode(runtime.private_bytes(drive, journal, terminal_ref, runtime.MAX_STATE))
    require(isinstance(final_meter, dict) and isinstance(terminal, dict)
            and terminal.get("schema") == SCHEMA and terminal.get("state") == "COMPLETE"
            and terminal.get("session") == DECISION_SESSION and terminal.get("rows") == 2 * TOTAL_CELLS
            and terminal.get("control_sha256") == control_sha
            and final_meter.get("schema") == "a1-sip-campaign-meter-v1"
            and final_meter.get("benchmark_repair") == SCHEMA
            and final_meter.get("managed_control_sha256") == control_sha
            and final_meter.get("status") == "COMPLETE" and final_meter.get("finalized") is True
            and final_meter.get("reason") is None and final_meter.get("allowance") == CAPS
            and final_meter.get("checkpoint_sha256") == terminal_ref["sha256"]
            and final_meter.get("rows_verified") == terminal["rows"]
            and type(terminal.get("run_id")) is int and terminal["run_id"] > 0
            and terminal.get("run_attempt") == 1
            and isinstance(terminal.get("source_sha"), str) and re.fullmatch(r"[0-9a-f]{40}", terminal["source_sha"])
            and all(terminal.get(k) == final_meter.get(k) for k in ("run_id", "run_attempt", "source_sha"))
            and all(terminal.get(k) is False for k in NON_ADMISSION)
            and all(final_meter.get(k) is False for k in ("source_admission", "pit_verified", "economic_authority")),
            "BENCHMARK_REPAIR_FINAL_METER")
    usage, before = final_meter.get("usage"), terminal.get("usage_before_terminal")
    require(isinstance(usage, dict) and isinstance(before, dict) and set(usage) == set(before) == set(CAPS)
            and all(type(usage[k]) is int and type(before[k]) is int and 0 <= before[k] <= usage[k] <= CAPS[k]
                    for k in CAPS)
            and usage["provider_gets"] == before["provider_gets"] == CAPS["provider_gets"],
            "BENCHMARK_REPAIR_FINAL_USAGE")
    reserved_ref = terminal.get("reservation")
    reserved = decode(runtime.private_bytes(drive, journal, reserved_ref, runtime.MAX_STATE))
    require(isinstance(reserved, dict) and reserved_ref["sha256"] == final_meter.get("benchmark_repair_reserved_sha256")
            and reserved.get("schema") == SCHEMA and reserved.get("state") == "RESERVED"
            and reserved.get("allowance") == CAPS
            and all(reserved.get(k) == terminal.get(k) for k in
                    ("run_id", "run_attempt", "source_sha", "control_sha256", "session")),
            "BENCHMARK_REPAIR_RESERVATION")
    started_at = receipt_time(final_meter.get("managed_worker_started_at"))
    deadline = receipt_time(final_meter.get("managed_worker_deadline"))
    reserved_at = receipt_time(reserved.get("started_at"))
    completed_at = receipt_time(terminal.get("completed_at"))
    finalized_at = receipt_time(final_meter.get("benchmark_repair_finalized_at_utc"))
    require(deadline == worker_deadline(control, started_at), "BENCHMARK_REPAIR_CLOCK_DEADLINE")
    checked = receipt_time(reserved.get("schedule_checked_at"))
    require(checked == receipt_time(final_meter.get("benchmark_schedule_checked_at"))
            and started_at <= checked <= reserved_at <= completed_at <= finalized_at < deadline
            and finalized_at <= clock(),
            "BENCHMARK_REPAIR_CLOCK_ORDER")
    return read_groups(drive, control["private_data_folder_id"], terminal["groups"], control_sha,
                       terminal["source_sha"], control["benchmark_price_repair"]["expected_ids"],
                       reserved_at=reserved_at, observed_through=completed_at)


def run(args, *, gh=campaign.gh_json, drive_factory=OwnerDrive, clock=campaign.utc,
        meter_factory=campaign.RuntimeMeter):
    ctx, control, control_sha, started, deadline, checked = preflight(args, gh, clock)
    require(checked <= clock() < deadline, "BENCHMARK_REPAIR_CLOCK_ORDER")
    if args.authorize_only:
        return dict(status="BENCHMARK_REPAIR_PREFLIGHT_VERIFIED", provider_requests=0, drive_requests=0,
                    **NON_ADMISSION)

    require_enabled()
    key, secret = os.environ.get("ALPACA_API_KEY", ""), os.environ.get("ALPACA_API_SECRET", "")
    require(key and secret and digest((key + "\0" + secret).encode()) == control["credential_binding"],
            "MANAGED_CREDENTIAL_BINDING")
    journal = control["journal_folder_id"]
    folder = control["private_data_folder_id"]
    spec = control["benchmark_price_repair"]
    producer = dict(run_id=ctx["run_id"], run_attempt=ctx["attempt"], source_sha=ctx["head"])
    identity = dict(**producer, managed_control_sha256=control_sha, benchmark_repair=SCHEMA,
                    parent_checkpoint_sha256=None, examined_before=0,
                    benchmark_schedule_checked_at=checked.isoformat(),
                    managed_worker_started_at=started.isoformat(), managed_worker_deadline=deadline.isoformat())
    meter_path = Path(args.meter)
    meter_path.parent.mkdir(parents=True, exist_ok=True)
    meter = meter_factory(CAPS, meter_path, deadline.isoformat(), identity, clock=clock, asset_symbols=SYMBOLS)
    try:
        with meter.process_deadline(), tempfile.TemporaryDirectory(prefix="a1-benchmark-repair-") as temp:
            drive = drive_factory(control["private_root_folder_id"], temp, meter=meter)
            require(digest(drive.owner.encode()) == control["owner_sha256"] and drive.free >= 2 * 1024**3,
                    "MANAGED_OWNER_OR_SPACE")
            drive.check(control["evidence_folder_id"], drive.root_id)
            require_private_empty_folders(drive, control)
            bootstrap = runtime.rights_and_bootstrap(control, drive)
            require(bootstrap["groups"] == [], "BENCHMARK_REPAIR_BOOTSTRAP_SCOPE")
            runtime.private_bytes(drive, control["evidence_folder_id"], spec["evidence_ref"], runtime.MAX_STATE)
            packet = dict(schema=SCHEMA, **producer, control_sha256=control_sha, session=DECISION_SESSION)
            reserved_at = clock()
            require(checked <= reserved_at < deadline, "BENCHMARK_REPAIR_CLOCK_ORDER")
            reservation = dict(packet, state="RESERVED", allowance=CAPS, started_at=reserved_at.isoformat(),
                               schedule_checked_at=checked.isoformat())
            reserved_ref = cap.persist_object(drive, journal, encoded(reservation), ".json")
            require(runtime.private_bytes(drive, journal, reserved_ref) == encoded(reservation),
                    "BENCHMARK_REPAIR_RESERVATION")
            meter.identity["benchmark_repair_reserved_sha256"] = reserved_ref["sha256"]
            meter.save()
            groups = archive_groups(drive, folder, meter, control_sha, ctx["head"], spec["expected_ids"],
                                    key, secret, clock, reserved_at=reserved_at, deadline=deadline)
            verified_at = clock()
            require(reserved_at <= verified_at < deadline, "BENCHMARK_REPAIR_CLOCK_ORDER")
            verified = read_groups(drive, folder, groups, control_sha, ctx["head"], spec["expected_ids"],
                                   reserved_at=reserved_at, observed_through=verified_at)
            require(len(verified) == TOTAL_CELLS and meter.used["provider_gets"] == CAPS["provider_gets"],
                    "BENCHMARK_REPAIR_INCOMPLETE")
            completed_at = clock()
            require(verified_at <= completed_at < deadline, "BENCHMARK_REPAIR_CLOCK_ORDER")
            terminal = dict(packet, state="COMPLETE", groups=groups, reservation=reserved_ref,
                            rows=sum(map(len, verified.values())), completed_at=completed_at.isoformat(),
                            usage_before_terminal=dict(meter.used), **NON_ADMISSION)
            terminal_ref = cap.persist_object(drive, journal, encoded(terminal), ".json")
            require(runtime.private_bytes(drive, journal, terminal_ref) == encoded(terminal),
                    "BENCHMARK_REPAIR_TERMINAL_READBACK")
            finalized_at = clock()
            require(completed_at <= finalized_at < deadline, "BENCHMARK_REPAIR_CLOCK_ORDER")
            meter.identity["benchmark_repair_finalized_at_utc"] = finalized_at.isoformat()
            meter.checkpoint_sha = terminal_ref["sha256"]
            meter.rows = terminal["rows"]
            meter.finish("COMPLETE")
    except BaseException as exc:
        meter.identity.pop("benchmark_repair_finalized_at_utc", None)
        meter.checkpoint_sha = None
        meter.rows = 0
        meter.finish("BLOCKED", safe_reason(exc))
        raise
    return dict(status="BENCHMARK_REPAIR_CHECKPOINT_VERIFIED", **producer, **NON_ADMISSION,
                session=DECISION_SESSION, rows=terminal["rows"], sessions_by_symbol={w[0]: w[4] for w in WINDOWS},
                checkpoint_sha256=terminal_ref["sha256"], reservation_sha256=reserved_ref["sha256"],
                final_meter_sha256=digest(campaign.bounded_bytes(Path(args.meter), runtime.MAX_STATE)),
                measured_usage=dict(meter.used), reserved_usage=CAPS, additional_cost_usd_authorized=0,
                platform_total_cost_verified=False, readback_verified=True)


def safe_reason(exc):
    reason = str(exc)
    return reason if isinstance(exc, Refused) and re.fullmatch(r"[A-Z_]{1,80}", reason) else "BENCHMARK_REPAIR_INTERNAL"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("policy", "inventory", "output", "meter"):
        p.add_argument("--" + name, required=True, type=Path)
    p.add_argument("--authorize-only", action="store_true")
    args = p.parse_args()
    for path, other in ((args.meter, args.output), (args.output, args.meter)):
        managed.protect_output(path, [args.policy, args.inventory, other])
    require(not args.meter.exists() and not args.output.exists(), "BENCHMARK_REPAIR_EXISTING_OUTPUT")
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
