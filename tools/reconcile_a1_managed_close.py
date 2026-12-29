"""Accept a reviewed regular-session closure from retained managed A1 evidence."""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
import gzip
import io
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import urlencode
import zipfile

from tools import alpaca_sip_managed_refresh as managed
from tools.alpaca_sip_campaign import METRIC, gh_json, utc
from tools.alpaca_sip_private_backfill_v1 import persist_object, verify_archived_group
from tools.run_daily_market_session_gate import evaluate_market_session
from tools.twelve_private_capture import OwnerDrive, Refused, decode, digest, encoded, require


REPO = "repos/" + managed.REPO
WORKFLOW = ".github/workflows/a1_session_reconciliation.yml"
REQUEST = "a1-managed-close-reconciliation-request-v1"
REASON = "MANAGED_RETAINED_QQQ_INCOMPLETE"
TAG = "A1_MANAGED_CLOSE_RECONCILIATION_V1 "
ID = re.compile(r"[A-Za-z0-9_-]{10,100}")
SHA256 = re.compile(r"[0-9a-f]{64}")
GIT_SHA = re.compile(r"[0-9a-f]{40}")
# This historical producer has a schedule-only refusal before credentials and RuntimeMeter.
SCHEDULE_REFUSAL_HEAD = "31bd5caf38f78ac2421f89e39ebcb3b8e26acc7b"
# These historical producers prove the window gate and the isolated lifecycle job.
WINDOW_REFUSAL_HEAD = "4c2de76f7790199be2844c93507e8f9167a399f4"
LIFECYCLE_ONLY_HEAD = "6196d90bdd0576ad629a9cca78d6c350986b0edb"
LIFECYCLE_JOB = "US listing and corporate action reference"
# Each continuation is limited to its reviewed parent and ordered hosted refusals.
UNMETERED_DEBIT_ORIGINS = {
    "2026-12-08": dict(
        parent_run_id=48466047758,
        parent_control_sha256="abc120b0420de963bbd8d1ba217fab328a06d549123f11b3e3fd2fe07a713439",
        parent_reservation_sha256="9aabff63a3d311c7da01adafa32850527f78a2b6956efac91f04e7faea0f69ca",
        parent_checkpoint_sha256="d9048c98de3076c582fd800df02486166075c45c45de04f3959a316463148984",
        head_sha="f349a2f1d529993aea358b5fccb81956170e9686",
        refusals=(
            ("f349a2f1d529993aea358b5fccb81956170e9686", dict(
                run_id=48570554401, job_id=149237102743, artifact_id=16418786026,
                artifact_sha256="5b901545ef6991a273c1cff31bb15b9315d4ddf60b2ef92d7cd607265c2cadd8",
            )),
        ),
    ),
    "2026-12-10": dict(
        parent_run_id=48783988268,
        parent_control_sha256="22f593d4e5e84248583fe4acda11ddb69a1913814040b6bfe8fb8593c69a7ef5",
        parent_reservation_sha256="5ee5e7869fe3a97984f0718431b8ec46a433a38a25e36f655fac3427ef4af700",
        parent_checkpoint_sha256="afc20d7cc72a68777d90b71b28581efdd3e2ba5c2c209f9fc548fb0350cd7dfa",
        head_sha="97e5ec9b0af31c7005e234eac0b18676b55a3a08",
        history_sha256="c3749567cee7d8d89476d7208d3d4ac7c6e62090b82f4615d60579e43655b45c",
        # Each protected producer must match one complete reviewed combination.
        repeatable_producer_blobs=(
            {
                ".github/workflows/free_data_daily_update.yml": "f6f55e0eada372f9acbe1c6b49f376593ab0e541",
                "tools/alpaca_sip_managed_refresh.py": "acf3cee0e25db0cf33d4f3381b1c9952fb1928ab",
                "tools/alpaca_sip_campaign.py": "96f5036ba94166ebf6f33024c348ca0f3231a2a4",
            },
            {
                ".github/workflows/free_data_daily_update.yml": "f6f55e0eada372f9acbe1c6b49f376593ab0e541",
                "tools/alpaca_sip_managed_refresh.py": "5401bdd7bea8da282c14c9a7310e186981f26f32",
                "tools/alpaca_sip_campaign.py": "1e7c48e94b954c4d9fd0c273519144a60b7c2e75",
            },
        ),
        refusals=(
            ("97e5ec9b0af31c7005e234eac0b18676b55a3a08", dict(
                run_id=48814093482, job_id=150084997337, artifact_id=16538046189,
                artifact_sha256="691746649910215c8bd4b7bbe42ecfef7ff7889e6c83233bba4b5fb03c4837e8",
            )),
            ("cb33f32d19db93a18b45e81a28924c4c8a0b42d9", dict(
                run_id=48988412679, job_id=150677132627, artifact_id=16622024746,
                artifact_sha256="c793be2268fc1692efd0a5425f0ffd83e4e34e1aa6e23d3316d5e19165476193",
            )),
            ("cbf174cd954c056f40a229e27da6a06dcd8e4bc2", dict(
                run_id=49630566741, job_id=152850207845, artifact_id=16922279961,
                artifact_sha256="a1069e23b69e2825e3a945291ea79e72037571dbfd57b3925a8f94b23ce28acc",
            )),
            ("7d0b1ff1f81ca01b7067442244b77cb8e5d29988", dict(
                run_id=49789720407, job_id=153393889864, artifact_id=16994198766,
                artifact_sha256="fdffba35b56edf5bba93da3837e1d7e86989b227db789c49e59915ae363e0d98",
            )),
        ),
    ),
}
# The December 8 transport failure has its own immutable origin and archive.
# The earlier Drive-create recovery keeps its existing proof and partition.
DEC08_RECOVERY_ORIGIN = dict(
    run_id=48731058985,
    job_id=149800234566,
    session="2026-12-08",
    source_sha="9b7a92039397a9c970a5fb67c924bad55229849a",
    control_sha256="af4d09b817fd4d4d201c97270c3bf1e40757d6b88c471b349f9e11dd71c3da64",
    reservation_sha256="cad4d1f056f8615f52eb9dd6aa383005a8a71874f004a48724c97f293dfdf384",
    checkpoint_sha256="cc0dfe85d8d110ad13d516d9cb831fa67c3b0729064392a2f6b747f2c84cfc6b",
    artifact_id=16495244771,
    artifact_sha256="11bb71f5cb5bba3df9c265d691292a176391e915a2ae5df8f0cdacd55387d52d",
    meter_sha256="8d86f62197f364ba5de7660a6d53914cc3e1a3d0185cdead41b7b1c7b8f0d131",
)
DEC08_RECOVERY_MANIFEST_SHA = "9e760827c901662f66a6cdaf5d9fb96f580f55c8979f57bfbd285a965c6fb526"
DEC08_RECOVERY_RETAINED_PRICES = 192
RUN_ACCOUNTING_FIELDS = ("id", "run_attempt", "head_sha", "status", "conclusion", "created_at", "updated_at")
REQUEST_FIELDS = {
    "schema", "original_control", "original_owner_comment", "original_artifact_id",
    "original_artifact_sha256", "reservation", "terminal", "lifecycle_audit",
    "session", "expires_at",
}


def confirm_head(gh, receiving_id, head):
    branch = gh(f"{REPO}/branches/master")
    receiving = gh(f"{REPO}/actions/runs/{receiving_id}")
    require(
        branch.get("protected") is True and branch["commit"]["sha"] == head
        and receiving.get("id") == receiving_id and receiving.get("head_sha") == head
        and receiving.get("head_branch") == "master" and receiving.get("event") == "workflow_dispatch"
        and receiving.get("run_attempt") == 1 and receiving.get("status") == "in_progress"
        and receiving.get("path") == WORKFLOW and receiving["repository"]["full_name"] == managed.REPO,
        "A1_CLOSE_RECEIVING_RUN",
    )


def owner_review(gh, comment_id, request, request_sha, head, now):
    comment = gh(f"{REPO}/issues/comments/{comment_id}")
    expected = {
        "request_sha256": request_sha, "head_sha": head, "session": request["session"],
        "expires_at": request["expires_at"], "regular_session_suspensions_reviewed": True,
        "private_archival_reuse_reviewed": True,
    }
    marks = [row[len(TAG):] for row in comment.get("body", "").splitlines() if row.startswith(TAG)]
    stop = utc(request["expires_at"])
    require(
        comment.get("id") == comment_id and comment.get("author_association") == "OWNER"
        and comment.get("issue_url") == f"https://api.github.com/{REPO}/issues/448"
        and comment.get("user", {}).get("type") == "User"
        and comment.get("created_at") == comment.get("updated_at")
        and stop - timedelta(days=1) <= utc(comment["created_at"]) <= now < stop
        and len(marks) == 1 and decode(marks[0].encode()) == expected,
        "A1_CLOSE_OWNER_REVIEW",
    )


def original_meter(gh, run, request, read_artifact):
    require(
        run.get("status") == "completed" and run.get("conclusion") == "failure"
        and run.get("run_attempt") == 1 and run.get("event") in {"schedule", "workflow_dispatch"}
        and run.get("head_branch") == "master" and run.get("path") == ".github/workflows/free_data_daily_update.yml"
        and run["repository"]["full_name"] == managed.REPO,
        "A1_CLOSE_ORIGINAL_RUN",
    )
    result, meter = managed_run_artifact(
        gh, run, request["original_artifact_id"], request["original_artifact_sha256"], read_artifact)
    require(result.get("reason") == REASON and result.get("status") == "BLOCKED", "A1_CLOSE_ORIGINAL_REASON")
    return meter


def managed_run_archive(gh, run, artifact_id, artifact_sha, read_artifact, *, exclusive_name=None):
    manifest = gh(f"{REPO}/actions/runs/{run['id']}/artifacts?per_page=100")
    artifacts = manifest["artifacts"]
    name = exclusive_name or f"a1-managed-ohlcv-{run['id']}"
    matches = [item for item in artifacts if item.get("name") == name]
    require(manifest["total_count"] == len(artifacts) <= 100 and len(matches) == 1
            and (exclusive_name is None or len(artifacts) == 1), "A1_CLOSE_ORIGINAL_ARTIFACT")
    item = matches[0]
    require(item["id"] == artifact_id and item.get("expired") is False
            and 0 < item["size_in_bytes"] <= 150_000
            and item.get("digest") == "sha256:" + artifact_sha, "A1_CLOSE_ORIGINAL_ARTIFACT")
    raw = read_artifact(item["id"])
    require(len(raw) == item["size_in_bytes"] and digest(raw) == artifact_sha, "A1_CLOSE_METER_HASH")
    return item, raw


def managed_run_artifact(gh, run, artifact_id, artifact_sha, read_artifact, *, meter_sha256=None):
    _, raw = managed_run_archive(gh, run, artifact_id, artifact_sha, read_artifact)
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = archive.infolist()
            require(len(entries) == 2 and {x.filename for x in entries} == {"managed_meter.json", "managed_result.json"}
                    and all(0 < x.file_size < 65_536 for x in entries), "A1_CLOSE_METER_ARCHIVE")
            meter = archive.read("managed_meter.json")
            require(meter_sha256 is None or digest(meter) == meter_sha256, "A1_CLOSE_METER_HASH")
            return decode(archive.read("managed_result.json")), decode(meter)
    except zipfile.BadZipFile:
        raise Refused("A1_CLOSE_METER_ARCHIVE") from None


def verify_origin(control, request, reserve, terminal, meter, run):
    session = request["session"]
    scope = managed.execution_scope(control)
    require(scope is not None and {"SPY", "QQQ"} <= scope and len(scope) == 608, "A1_CLOSE_SCOPE")
    floor = managed.retained_qqq_start(control, scope)
    require(floor is not None and session >= floor, "A1_CLOSE_SCOPE")
    binding = {
        "schema": "a1-managed-run-checkpoint-v1", "run_id": run["id"],
        "source_sha": run["head_sha"], "control_sha256": managed.sha({
            key: value for key, value in control.items() if key != "approval_reference"
        }),
    }
    require(all(all(record.get(key) == value for key, value in binding.items()) for record in (reserve, terminal))
            and reserve["slot"] == terminal["slot"] and reserve["state"] == "RESERVED"
            and reserve["reserved_allowance"] == control["per_run_allowance"]
            and terminal["parent_sha256"] == request["reservation"]["sha256"]
            and terminal["state"] == "BLOCKED" and terminal["reason"] == REASON and terminal["session"] == session
            and not terminal.get("reused"), "A1_CLOSE_JOURNAL")
    require(utc(run["created_at"]) <= utc(reserve["created_at"]) <= utc(terminal["completed_at"])
            <= utc(run["updated_at"]), "A1_CLOSE_ORIGINAL_CLOCK")
    require(meter["schema"] == "a1-sip-campaign-meter-v1" and meter["status"] == "BLOCKED"
            and meter["finalized"] is True and meter.get("run_attempt") == 1
            and all(meter.get(name) == binding[value] for name, value in (
                ("run_id", "run_id"), ("source_sha", "source_sha"), ("managed_control_sha256", "control_sha256")))
            and meter["transfer_definition"] == METRIC and meter["allowance"] == control["per_run_allowance"]
            and set(meter["usage"]) == set(managed.KEYS)
            and all(meter.get(flag) is False for flag in ("source_admission", "pit_verified", "economic_authority")),
            "A1_CLOSE_FINAL_METER")
    for key, value in meter["usage"].items():
        managed.integer(value, 0, meter["allowance"][key], "A1_CLOSE_METER_LIMIT")
    return scope


def verify_lifecycle(audit, request, terminal, scope, meter):
    names = audit["lifecycle"]
    coverage = terminal["coverage_updates"]
    session = request["session"]
    require(
        audit.get("schema") == "a1-close-coverage-lifecycle-audit-v1"
        and audit.get("status") == "RESEARCH_RECONCILED_PENDING_PRODUCTION_ADMISSION"
        and audit.get("source_checkpoint_sha256") == request["terminal"]["sha256"]
        and audit.get("source_reservation_sha256") == request["reservation"]["sha256"]
        and audit.get("meter_artifact_sha256") == request["original_artifact_sha256"]
        and audit.get("meter_usage") == meter["usage"]
        and audit.get("source_run_id") == terminal["run_id"] and audit.get("source_head_sha") == terminal["source_sha"]
        and audit.get("session") == session and isinstance(names, dict) and 1 <= len(names) <= 20
        and set(names) == set(terminal["held"]) == scope - set(coverage)
        and set(coverage) <= scope and {"SPY", "QQQ"} <= set(coverage)
        and set(terminal["held"].values()) == {"INACTIVE_OR_UNSUPPORTED_ASSET"}
        and coverage == dict.fromkeys(coverage, session),
        "A1_CLOSE_UNEXPLAINED_MEMBER",
    )
    verify_suspension_evidence(names, session)
    return names


def verify_suspension_evidence(names, session):
    for disposition in names.values():
        links = disposition.get("evidence", [])
        cik = disposition.get("issuer_cik")
        require(disposition.get("state") == "OFFICIAL_SUSPENSION_BEFORE_REGULAR_OPEN"
                and disposition.get("session") == session and "closing_bar" in disposition
                and disposition["closing_bar"] is None and isinstance(cik, str)
                and re.fullmatch(r"[0-9]{10}", cik) and 1 <= len(links) <= 5
                and any(isinstance(link, str) and re.fullmatch(
                    r"https://www\.sec\.gov/Archives/edgar/data/" + str(int(cik))
                    + r"/[0-9]{18}/[A-Za-z0-9_.-]+\.htm", link) for link in links),
                "A1_CLOSE_SUSPENSION_EVIDENCE")


def verify_close_group(refs, read, control, source_sha, session, end, allowed_starts):
    raw, normalized, receipt_raw = [read(ref) for ref in refs]
    receipt = decode(receipt_raw)
    names = set(receipt["symbols"])
    require(names and receipt["raw_object"] == refs[0] and receipt["normalized_object"] == refs[1]
            and receipt["source_sha"] == source_sha and receipt["seed_sha256"] == control["inventory_sha256"]
            and receipt["start"] in allowed_starts and receipt["end"] == end
            and not receipt["no_bars"] and names == set(receipt["collected"]), "A1_CLOSE_GROUP_SCOPE")
    verify_archived_group(raw, normalized, receipt)
    # The archive verifier proved each normalized row against the original response.
    with gzip.GzipFile(fileobj=io.BytesIO(normalized)) as stream:
        body = stream.read(2_000_001)
    require(len(body) <= 2_000_000, "A1_CLOSE_NORMALIZED_SIZE")
    records = [decode(line) for line in body.splitlines()]
    require(len(records) == len(names) * 2
            and {(row["ticker"], row["date"], row["adjustment"]) for row in records}
            == {(ticker, session, basis) for ticker in names for basis in ("raw", "split")},
            "A1_CLOSE_PRICE_GRID")
    return receipt


def replay_groups(terminal, control, read, *, baseline_session=None):
    groups = terminal["receipts"]
    require(1 <= len(groups) <= 608, "A1_CLOSE_GROUP_COUNT")
    session = terminal["session"]
    end = (date.fromisoformat(session) + timedelta(days=1)).isoformat()
    expected = managed.expected_sessions(session, end)
    require(expected == {session}, "A1_CLOSE_SESSION")
    allowed_starts = {session}
    if baseline_session is not None:
        require(baseline_session < session and managed.expected_sessions(baseline_session, end)
                == {baseline_session, session}, "A1_CLOSE_ADJACENT_BASELINE")
        # The provider request starts on the calendar day after the previous close.
        allowed_starts.add((date.fromisoformat(baseline_session) + timedelta(days=1)).isoformat())
    seen, rows, bytes_read = set(), 0, 0
    for group in groups:
        refs = group["objects"]
        require(len(refs) == 3, "A1_CLOSE_GROUP_REFS")
        bytes_read += sum(managed.reference(ref, 2_000_000)["bytes"] for ref in refs)
        require(bytes_read <= 32_000_000, "A1_CLOSE_ARCHIVE_BUDGET")
        receipt = verify_close_group(refs, read, control, terminal["source_sha"], session, end, allowed_starts)
        names = set(receipt["symbols"])
        require(not (seen & names) and names <= set(terminal["coverage_updates"]), "A1_CLOSE_GROUP_SCOPE")
        seen.update(names)
        rows += len(names) * 2
    require(seen == set(terminal["coverage_updates"]) and rows == terminal["rows"], "A1_CLOSE_PRICE_COVERAGE")
    return rows


def reconcile(request, control, reserve, terminal, meter, run, audit, read):
    scope = verify_origin(control, request, reserve, terminal, meter, run)
    lifecycle = verify_lifecycle(audit, request, terminal, scope, meter)
    rows = replay_groups(terminal, control, read)
    return {
        "schema": "a1-managed-close-completion-v1", "status": "COMPLETE_RESEARCH_ONLY",
        "session": request["session"], "original_run_id": run["id"], "original_head_sha": run["head_sha"],
        "original_state": terminal["state"], "original_checkpoint_sha256": request["terminal"]["sha256"],
        "original_reservation_sha256": request["reservation"]["sha256"],
        "original_usage": meter["usage"], "original_reserved_allowance": reserve["reserved_allowance"],
        "lifecycle_audit_sha256": request["lifecycle_audit"]["sha256"],
        "original_meter_artifact_sha256": request["original_artifact_sha256"],
        "roster_count": len(scope), "observed_close_count": len(terminal["coverage_updates"]),
        "official_nontrading_count": len(lifecycle), "rows": rows,
        "official_nontrading_symbols": sorted(lifecycle), "original_groups": len(terminal["receipts"]),
        "provider_requests": 0, "source_admission": False, "pit_verified": False, "economic_authority": False,
    }


def fetch_artifact(artifact_id):
    with tempfile.TemporaryFile() as stream:
        completed = subprocess.run(
            ["gh", "api", f"{REPO}/actions/artifacts/{artifact_id}/zip"],
            stdout=stream, stderr=subprocess.DEVNULL, timeout=45, check=False,
        )
        require(completed.returncode == 0, "A1_CLOSE_METER_DOWNLOAD")
        stream.seek(0)
        return stream.read(150_001)


COMPLETE_PARENT_REFS = ("parent_control", "parent_reservation", "parent_checkpoint")


def continuation_spec(spec):
    legacy_refs = ("request", "completion", "target_lifecycle")
    common = {"artifact_id", "target_session", "target_lifecycle"}
    legacy = common | {"request", "completion"}
    complete = common | {*COMPLETE_PARENT_REFS, "artifact_sha256"}
    require(isinstance(spec, dict) and set(spec) in (legacy, complete), "MANAGED_REVIEWED_CLOSE_SCOPE")
    managed.integer(spec["artifact_id"], 1, 2**53 - 1, "MANAGED_REVIEWED_CLOSE_ARTIFACT")
    target = spec["target_session"]
    require(isinstance(target, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", target),
            "MANAGED_REVIEWED_CLOSE_SESSION")
    try:
        date.fromisoformat(target)
    except ValueError:
        raise Refused("MANAGED_REVIEWED_CLOSE_SESSION") from None
    if "parent_control" in spec:
        require(isinstance(spec["artifact_sha256"], str) and SHA256.fullmatch(spec["artifact_sha256"]),
                "MANAGED_REVIEWED_CLOSE_ARTIFACT")
        for key in (*COMPLETE_PARENT_REFS, "target_lifecycle"):
            managed.reference(spec[key], managed.MAX_STATE if key == "parent_checkpoint" else 65_536)
    else:
        for key in legacy_refs:
            managed.reference(spec[key], 65_536)
    return target


def same_session_spec(control):
    if "same_session_recovery" not in control:
        return None
    spec = control["same_session_recovery"]
    refs = {"failed_control", "failed_reservation", "failed_checkpoint", "retained_manifest"}
    hashes = {"failed_artifact_sha256", "failed_meter_sha256"}
    require(isinstance(spec, dict) and set(spec) == {"schema", "failed_artifact_id", *refs, *hashes}
            and spec["schema"] == "a1-managed-same-session-recovery-v1"
            and "budget_renewal" in control, "MANAGED_SAME_SESSION_SCOPE")
    continuation = control.get("reviewed_close_continuation")
    continuation_spec(continuation)
    require("parent_control" in continuation, "MANAGED_SAME_SESSION_SCOPE")
    for key in refs:
        managed.reference(spec[key], managed.MAX_STATE if key == "retained_manifest" else 65_536)
    for key in hashes:
        require(isinstance(spec[key], str) and SHA256.fullmatch(spec[key]), "MANAGED_SAME_SESSION_SCOPE")
    managed.integer(spec["failed_artifact_id"], 1, 2**53 - 1, "MANAGED_SAME_SESSION_SCOPE")
    return spec


def hosted_completion(gh, spec, evidence, read_artifact):
    aid = spec["artifact_id"]
    meta = gh(f"{REPO}/actions/artifacts/{aid}")
    rid = managed.integer(meta["workflow_run"]["id"], 1, 2**53 - 1, "MANAGED_REVIEWED_CLOSE_ARTIFACT")
    run = gh(f"{REPO}/actions/runs/{rid}")
    require(meta["id"] == aid and meta.get("expired") is False
            and 0 < meta["size_in_bytes"] <= 65_536
            and meta["name"] == f"a1-close-reconciliation-{rid}-1"
            and run["id"] == rid and run["repository"]["full_name"] == managed.REPO
            and run["head_repository"]["full_name"] == managed.REPO
            and run["head_branch"] == "master" and run["path"] == WORKFLOW
            and run["event"] == "workflow_dispatch" and run["run_attempt"] == 1
            and run["status"] == "completed" and run["conclusion"] == "success"
            and run["head_sha"] == meta["workflow_run"]["head_sha"] == evidence["code_sha"],
            "MANAGED_REVIEWED_CLOSE_ARTIFACT")
    raw = read_artifact(aid)
    require(len(raw) == meta["size_in_bytes"] and meta["digest"] == "sha256:" + digest(raw),
            "MANAGED_REVIEWED_CLOSE_ARTIFACT")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = archive.infolist()
            require(len(entries) == 1 and entries[0].filename == "receipt.json"
                    and 0 < entries[0].file_size <= 65_536, "MANAGED_REVIEWED_CLOSE_ARTIFACT")
            receipt = decode(archive.read(entries[0]))
    except zipfile.BadZipFile:
        raise Refused("MANAGED_REVIEWED_CLOSE_ARTIFACT") from None
    require(receipt == dict(evidence, completion_sha256=spec["completion"]["sha256"],
                            receiving_run_id=rid, private_readback_verified=True),
            "MANAGED_REVIEWED_CLOSE_READBACK")
    return utc(run["updated_at"])


def renewal_hosted_jobs(gh, run, event, reason):
    hosted = gh(f"{REPO}/actions/runs/{run['id']}")
    require(all(hosted.get(key) == run.get(key) for key in RUN_ACCOUNTING_FIELDS)
            and hosted.get("event") == run.get("event") == event
            and hosted.get("head_branch") == "master"
            and hosted.get("path") == f".github/workflows/{managed.WORKFLOW}"
            and hosted.get("repository", {}).get("full_name") == managed.REPO
            and hosted.get("head_repository", {}).get("full_name") == managed.REPO, reason)
    jobs = gh(f"{REPO}/actions/runs/{run['id']}/jobs?per_page=100")
    require(jobs["total_count"] == len(jobs["jobs"]) <= 100, reason)
    return hosted, jobs["jobs"]


def renewal_job_matches(job, run, conclusion):
    return (job.get("run_id") == run["id"] and job.get("run_attempt") == 1
            and job.get("head_sha") == run["head_sha"] and job.get("status") == "completed"
            and job.get("conclusion") == conclusion)


def verify_renewal_steps(job, expected, reason):
    previous = 0
    for name, conclusion in expected:
        steps = [step for step in job.get("steps", []) if step.get("name") == name]
        require(len(steps) == 1 and steps[0].get("status") == "completed"
                and steps[0].get("conclusion") == conclusion, reason)
        previous = managed.integer(steps[0].get("number"), previous + 1, 100, reason)


def renewal_archive_member(gh, run, hosted, job, proof, read_artifact, *, member, reason, exclusive_archive=None):
    require(all(isinstance(job.get(key), str) for key in ("started_at", "completed_at")), reason)
    started, finished = utc(job["started_at"]), utc(job["completed_at"])
    require(utc(run["created_at"]) <= started <= finished <= utc(run["updated_at"]), reason)
    item, raw = managed_run_archive(gh, run, proof["artifact_id"], proof["artifact_sha256"], read_artifact,
                                    exclusive_name=exclusive_archive)
    origin = item.get("workflow_run", {})
    require(origin.get("id") == run["id"] and origin.get("head_sha") == run["head_sha"]
            and origin.get("head_branch") == "master"
            and type(origin.get("repository_id")) is int and origin["repository_id"] > 0
            and origin["repository_id"] == hosted["repository"].get("id") == origin.get("head_repository_id")
            and origin["repository_id"] == hosted["head_repository"].get("id")
            and isinstance(item.get("created_at"), str) and started <= utc(item["created_at"]) <= finished, reason)
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = archive.infolist()
            require(len(entries) == 1 and entries[0].filename == member and 0 < entries[0].file_size <= 1024, reason)
            return decode(archive.read(entries[0]))
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError):
        raise Refused(reason) from None


def verify_scheduled_refusal(gh, run, proof, read_artifact, *, rejection="MANAGED_SAME_SESSION_NEW_SLOT"):
    reason = "MANAGED_BUDGET_RENEWAL_REFUSAL"
    hosted, jobs = renewal_hosted_jobs(gh, run, "schedule", reason)
    matches = [job for job in jobs if job.get("name") == managed.JOB]
    require(len(matches) == 1, reason)
    job = matches[0]
    require(job.get("id") == proof["job_id"] and renewal_job_matches(job, run, "failure"), reason)
    verify_renewal_steps(job, (
        ("Run actions/checkout@v4", "success"),
        ("Verify standing rights, cumulative reservation and missing intervals", "failure"),
        ("Publish safe maintenance result and final meter", "success"),
    ), reason)
    result = renewal_archive_member(gh, run, hosted, job, proof, read_artifact,
                                    member="managed_result.json", reason=reason)
    denied = ("collection_enabled", "source_admission", "pit_verified", "economic_authority")
    require(isinstance(result, dict) and set(result) == {"status", "reason", *denied}
            and result["status"] == "BLOCKED" and result["reason"] == rejection
            and all(result[key] is False for key in denied), reason)


def verify_lifecycle_only_skip(gh, run, proof, read_artifact):
    reason = "MANAGED_BUDGET_RENEWAL_LIFECYCLE_SKIP"
    hosted, jobs = renewal_hosted_jobs(gh, run, "workflow_dispatch", reason)
    by_name = {job.get("name"): job for job in jobs}
    require(len(jobs) == 3 and set(by_name) == {LIFECYCLE_JOB, managed.JOB, "daily_update"}
            and len({job.get("id") for job in jobs}) == 3, reason)
    for name in (managed.JOB, "daily_update"):
        skipped = by_name[name]
        require(renewal_job_matches(skipped, run, "skipped") and skipped.get("steps") == [], reason)
    job = by_name[LIFECYCLE_JOB]
    require(job.get("id") == proof["job_id"] and renewal_job_matches(job, run, "success"), reason)
    verify_renewal_steps(job, (
        ("Run actions/checkout@v4", "success"),
        ("Resolve the previous NYSE close", "success"),
        ("Set up private Drive transport", "skipped"),
        ("Capture and verify private lifecycle changes", "skipped"),
        ("Retain session and aggregate receipt", "success"),
    ), reason)
    gate = renewal_archive_member(gh, run, hosted, job, proof, read_artifact, member="lifecycle_gate.json",
                                  reason=reason, exclusive_archive=f"us-lifecycle-status-{run['id']}-1")
    require(isinstance(gate, dict) and gate.get("status") == "SKIP_STALE_SESSION"
            and gate.get("ready") is False and isinstance(gate.get("checked_at_utc"), str), reason)
    observed = utc(gate["checked_at_utc"])
    require(utc(job["started_at"]) <= observed <= utc(job["completed_at"])
            and gate == evaluate_market_session(now_utc=observed), reason)


def validate_unmetered_debit(renewal, spec):
    origin = UNMETERED_DEBIT_ORIGINS.get(spec["target_session"])
    reason = "MANAGED_BUDGET_RENEWAL_UNMETERED_DEBIT"
    require(origin is not None, reason)
    expected = [proof for _, proof in origin["refusals"]]
    debit = renewal["post_parent_unmetered_debit"]
    if "repeatable_producer_blobs" in origin:
        require(isinstance(debit, list) and len(debit) < 100
                and debit[:len(expected)] == expected, reason)
    else:
        require(debit == (expected[0] if len(expected) == 1 else expected), reason)
    require(renewal["parent_control_sha256"] == origin["parent_control_sha256"]
            and spec["parent_reservation"]["sha256"] == origin["parent_reservation_sha256"]
            and spec["parent_checkpoint"]["sha256"] == origin["parent_checkpoint_sha256"], reason)
    return debit if isinstance(debit, list) else [debit]


def renewal_history_sha256(runs):
    rows = [{key: run.get(key) for key in RUN_ACCOUNTING_FIELDS}
            for run in sorted(runs, key=lambda run: run["id"])]
    return managed.sha(rows)


def verify_unmetered_debit_history(chronological, original, parent_run_id, origin, *, additional=()):
    reason = "MANAGED_BUDGET_RENEWAL_ACCOUNTING"
    refusals = origin["refusals"]
    fixed_count = len(refusals)
    proofs = [proof for _, proof in refusals] + list(additional)
    require((not additional or "repeatable_producer_blobs" in origin)
            and len(chronological) == 1 + len(proofs) and original["max_runs"] == 1
            and parent_run_id == origin["parent_run_id"]
            and all(isinstance(run.get(k), str) for run in chronological for k in ("created_at", "updated_at")),
            reason)
    parent = chronological[0]
    parent_expires = utc(original["expires_at"])
    require(parent["id"] == parent_run_id and parent["event"] == "workflow_dispatch"
            and parent["conclusion"] == "success" and parent["head_sha"] == origin["head_sha"]
            and utc(original["not_before"]) <= utc(parent["created_at"]) <= utc(parent["updated_at"])
            < parent_expires, reason)
    previous_end = parent_expires
    verified = []
    for index, (run, proof) in enumerate(zip(chronological[1:], proofs, strict=True)):
        require(run["id"] == proof["run_id"] and run["event"] == "schedule"
                and run["conclusion"] == "failure"
                and (index >= fixed_count or run["head_sha"] == refusals[index][0])
                and previous_end <= utc(run["created_at"]) <= utc(run["updated_at"]), reason)
        previous_end = utc(run["updated_at"])
        verified.append((run, proof))
    if "history_sha256" in origin:
        require(renewal_history_sha256(chronological[:1 + fixed_count]) == origin["history_sha256"], reason)
    return verified


def verify_repeated_refusal_producers(gh, verified, blobs):
    reason = "MANAGED_BUDGET_RENEWAL_REFUSAL_PRODUCER"
    branch = gh(f"{REPO}/branches/master")
    current = branch.get("commit", {}).get("sha")
    require(branch.get("protected") is True
            and isinstance(current, str) and GIT_SHA.fullmatch(current), reason)
    heads = [run.get("head_sha") for run, _ in verified]
    require(all(isinstance(head, str) and GIT_SHA.fullmatch(head) for head in heads), reason)
    for head in sorted(set(heads)):
        compare = gh(f"{REPO}/compare/{head}...{current}?per_page=1")
        require(compare.get("status") in {"identical", "ahead"}
                and compare.get("merge_base_commit", {}).get("sha") == head, reason)
        producer = {}
        for path in blobs[0]:
            item = gh(f"{REPO}/contents/{path}?ref={head}")
            require(item.get("type") == "file" and item.get("path") == path, reason)
            producer[path] = item.get("sha")
        require(producer in blobs, reason)


def continuation_accounting(control, original, gh, parent_run_id, *, now=None, read_artifact=None):
    allowance = original["per_run_allowance"]
    reserve = dict(allowance, active_seconds=managed.JOB_RESERVATION_SECONDS, dispatches=1)
    query = urlencode(dict(created=">=" + original["not_before"], per_page=100))
    history = gh(f"{REPO}/actions/workflows/{managed.WORKFLOW}/runs?{query}")
    runs = history["workflow_runs"]
    renewal = managed.budget_renewal(control)
    refusal = renewal.get("post_parent_refusal") if renewal is not None else None
    followups = renewal.get("post_parent_followups") if renewal is not None else None
    debit = renewal.get("post_parent_unmetered_debit") if renewal is not None else None
    if refusal is not None or debit is not None:
        require(all(isinstance(run.get("created_at"), str) for run in runs), "MANAGED_REVIEWED_CLOSE_ACCOUNTING")
    prior = [run for run in runs if utc(run["created_at"]) < utc(control["not_before"])]
    require(history["total_count"] == len(runs) <= 100
            and len({run["id"] for run in runs}) == len(runs)
            and any(run["id"] == parent_run_id for run in prior)
            and all(run["status"] == "completed" and run["run_attempt"] == 1
                    and run["head_branch"] == "master" and run["event"] in {"schedule", "workflow_dispatch"}
                    for run in prior), "MANAGED_REVIEWED_CLOSE_ACCOUNTING")
    if renewal is None:
        require(all(control["opening_usage"][key] >= original["opening_usage"][key] + len(prior) * reserve[key]
                    and control["cumulative_ceiling"][key] <= original["cumulative_ceiling"][key]
                    for key in managed.TOTAL_KEYS)
                and all(control["per_run_allowance"][key] <= allowance[key] for key in managed.KEYS),
                "MANAGED_REVIEWED_CLOSE_ACCOUNTING")
        return
    # An exhausted parent cannot donate a slot. A distinct immutable OWNER
    # grant must name this exact one-slot increase and every carried reservation.
    chronological = sorted(prior, key=lambda run: (run["created_at"], run["id"]))
    reserved_count = len(prior)
    unmetered_runs = []
    repeated_refusals = []
    if debit is not None:
        require(read_artifact is not None, "MANAGED_BUDGET_RENEWAL_ACCOUNTING")
        target = control["reviewed_close_continuation"]["target_session"]
        origin = UNMETERED_DEBIT_ORIGINS[target]
        fixed_count = len(origin["refusals"])
        proofs = debit if isinstance(debit, list) else [debit]
        unmetered_runs = verify_unmetered_debit_history(
            chronological, original, parent_run_id, origin, additional=proofs[fixed_count:])
        repeated_refusals = unmetered_runs[fixed_count:]
        reserved_count = 1
    elif refusal is None:
        require(chronological[-1]["id"] == parent_run_id, "MANAGED_BUDGET_RENEWAL_ACCOUNTING")
    else:
        require(read_artifact is not None and original["max_runs"] == 1 and "same_session_recovery" in original
                and len(chronological) == (4 if followups is not None else 2), "MANAGED_BUDGET_RENEWAL_ACCOUNTING")
        parent, refused = chronological[:2]
        require(parent["id"] == parent_run_id and parent["event"] == "workflow_dispatch"
                and parent["conclusion"] == "success" and refused["id"] == refusal["run_id"]
                and refused["event"] == "schedule" and refused["conclusion"] == "failure"
                and parent["head_sha"] == refused["head_sha"] == SCHEDULE_REFUSAL_HEAD
                and all(isinstance(run.get(key), str) for run in chronological
                        for key in ("created_at", "updated_at"))
                and utc(original["not_before"]) <= utc(parent["created_at"]) <= utc(parent["updated_at"])
                <= utc(refused["created_at"]) <= utc(refused["updated_at"]) < utc(original["expires_at"]),
                "MANAGED_BUDGET_RENEWAL_ACCOUNTING")
        if followups is not None:
            window, lifecycle = chronological[2:]
            require(window["id"] == followups["window_refusal"]["run_id"] and window["event"] == "schedule"
                    and window["conclusion"] == "failure" and window["head_sha"] == WINDOW_REFUSAL_HEAD
                    and lifecycle["id"] == followups["lifecycle_only"]["run_id"]
                    and lifecycle["event"] == "workflow_dispatch" and lifecycle["conclusion"] == "success"
                    and lifecycle["head_sha"] == LIFECYCLE_ONLY_HEAD
                    and utc(original["expires_at"]) <= utc(window["created_at"]) <= utc(window["updated_at"])
                    <= utc(lifecycle["created_at"]) <= utc(lifecycle["updated_at"]),
                    "MANAGED_BUDGET_RENEWAL_ACCOUNTING")
        reserved_count = 1
    parent_carried = {key: original["opening_usage"][key] + reserved_count * reserve[key]
                      for key in managed.TOTAL_KEYS}
    carried = {key: amount + len(unmetered_runs) * reserve[key] for key, amount in parent_carried.items()}
    parent_sha = managed.sha({key: value for key, value in original.items() if key != "approval_reference"})
    require(now is not None and reserved_count == original["max_runs"]
            and renewal["parent_control_sha256"] == parent_sha
            and renewal["parent_reservations_sha256"] == renewal_history_sha256(prior)
            and parent_carried == original["cumulative_ceiling"] and carried == control["opening_usage"]
            and control["per_run_allowance"] == allowance
            and control["max_active_seconds_per_run"] <= original["max_active_seconds_per_run"]
            and control.get("approval_reference") != original.get("approval_reference")
            and all(utc(run["updated_at"]) <= utc(control["not_before"]) for run in prior),
            "MANAGED_BUDGET_RENEWAL_ACCOUNTING")
    managed.owner_grant(control, managed.sha({key: value for key, value in control.items()
                                            if key != "approval_reference"}), gh, now)
    if refusal is not None:
        verify_scheduled_refusal(gh, refused, refusal, read_artifact)
    if followups is not None:
        verify_scheduled_refusal(gh, window, followups["window_refusal"], read_artifact, rejection="MANAGED_WINDOW")
        verify_lifecycle_only_skip(gh, lifecycle, followups["lifecycle_only"], read_artifact)
    if repeated_refusals:
        verify_repeated_refusal_producers(gh, repeated_refusals, origin["repeatable_producer_blobs"])
    for run, debit_proof in unmetered_runs:
        verify_scheduled_refusal(gh, run, debit_proof, read_artifact, rejection="MANAGED_WINDOW")


def complete_parent_groups(terminal, observed):
    day = terminal["session"]
    end = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
    groups, found, validated_starts = [], set(), set()
    for entry in terminal["receipts"]:
        hint, refs = entry["capture_membership_hint"], entry["objects"]
        names = hint["symbols"]
        require(isinstance(names, list) and 1 <= len(names) <= managed.capture.GROUP_SIZE
                and len(names) == len(set(names)) and not (found & set(names))
                and names == hint["collected"] and not hint["no_bars"]
                and len(refs) == 3 and hint["capture_receipt_sha256"] == refs[-1]["sha256"]
                and hint["end"] == end, "MANAGED_COMPLETE_PARENT_GRID")
        start = hint["start"]
        if start not in validated_starts:
            require(managed.expected_sessions(start, end) == {day}, "MANAGED_COMPLETE_PARENT_GRID")
            validated_starts.add(start)
        groups.append({"provider": "alpaca_sip", "symbols": names, "receipt": refs[-1]})
        found.update(names)
    require(found == observed, "MANAGED_COMPLETE_PARENT_GRID")
    return groups


def complete_parent(gh, original, reservation, terminal, spec, read_artifact, *, drive=None, verified_baseline=None):
    run_id = managed.integer(terminal.get("run_id"), 1, 2**53 - 1, "MANAGED_COMPLETE_PARENT_RUN")
    run = gh(f"{REPO}/actions/runs/{run_id}")
    require(run.get("id") == run_id and run.get("status") == "completed" and run.get("conclusion") == "success"
            and run.get("run_attempt") == 1 and run.get("event") in {"schedule", "workflow_dispatch"}
            and run.get("head_branch") == "master" and run.get("path") == ".github/workflows/free_data_daily_update.yml"
            and run["repository"]["full_name"] == managed.REPO and run["head_repository"]["full_name"] == managed.REPO,
            "MANAGED_COMPLETE_PARENT_RUN")
    jobs = gh(f"{REPO}/actions/runs/{run_id}/jobs?per_page=100")
    matches = [job for job in jobs["jobs"] if job.get("name") == managed.JOB]
    require(jobs["total_count"] == len(jobs["jobs"]) <= 100 and len(matches) == 1
            and matches[0].get("status") == "completed" and matches[0].get("conclusion") == "success",
            "MANAGED_COMPLETE_PARENT_JOB")
    digest_control = managed.sha({key: value for key, value in original.items() if key != "approval_reference"})
    started, finished = utc(run["created_at"]), utc(run["updated_at"])
    managed.owner_grant(original, digest_control, gh, started)
    identity = {"schema": "a1-managed-run-checkpoint-v1", "run_id": run_id,
                "source_sha": run["head_sha"], "control_sha256": digest_control}
    require(all(all(record.get(k) == v for k, v in identity.items()) for record in (reservation, terminal))
            and reservation["state"] == "RESERVED" and terminal["state"] == "COMPLETE"
            and terminal.get("reason") is None and terminal["slot"] == reservation["slot"]
            and terminal["parent_sha256"] == spec["parent_reservation"]["sha256"]
            and reservation["reserved_allowance"] == original["per_run_allowance"]
            and utc(original["not_before"]) <= started <= utc(reservation["created_at"])
                <= utc(terminal["completed_at"]) <= finished
            and utc(terminal["completed_at"]) < utc(original["expires_at"]), "MANAGED_COMPLETE_PARENT_JOURNAL")
    result, meter = managed_run_artifact(gh, run, spec["artifact_id"], spec["artifact_sha256"], read_artifact)
    checkpoint = spec["parent_checkpoint"]["sha256"]
    managed.verify_final_meter(meter, run, checkpoint, digest_control, original["per_run_allowance"])
    scope = managed.execution_scope(original)
    observed = set(terminal["coverage_updates"])
    absent = scope - observed
    count = len(observed)
    coverage = result.get("session_coverage", {})
    recovery = same_session_spec(original)
    if recovery is not None:
        require(drive is not None and result.get("same_session_recovery") == terminal.get("same_session_recovery"),
                "MANAGED_COMPLETE_PARENT_COVERAGE")
        bootstrap = managed.rights_and_bootstrap(original, drive)
        verify_same_session_recovery_receipt(drive, gh, original, bootstrap, terminal, read_artifact,
                                             verified_baseline=verified_baseline)
    require(len(scope) == 608 and {"SPY", "QQQ"} <= observed <= scope and len(absent) in (0, 2)
            and terminal["coverage_updates"] == dict.fromkeys(observed, terminal["session"])
            and not terminal["held"] and (recovery is not None or not terminal["reused"])
            and terminal["rows"] == 2 * count
            and result.get("status") == "REFRESH_CHECKPOINT_VERIFIED" and result.get("session") == terminal["session"]
            and result.get("checkpoint_sha256") == checkpoint and result.get("rows") == terminal["rows"]
            and all(coverage.get(k) == v for k, v in (("execution_scoped", 608), ("current", count),
                                                     ("held", 0), ("pending", 0)))
            and coverage.get("official_nontrading", 0) == len(absent), "MANAGED_COMPLETE_PARENT_COVERAGE")
    return complete_parent_groups(terminal, observed), absent, finished


def reviewed_complete_continuation(drive, gh, control, bootstrap, session, clock, read_artifact, *,
                                   verified_baseline=None):
    spec = control["reviewed_close_continuation"]
    folder = control["evidence_folder_id"]
    original = decode(managed.private_bytes(drive, folder, spec["parent_control"], 65_536))
    scope = managed.execution_scope(control)
    require(original.get("schema") == managed.SCHEMA and original.get("repository") == managed.REPO
            and scope == managed.execution_scope(original)
            and all(control[key] == original[key] for key in (
                "credential_binding", "owner_sha256", "private_root_folder_id", "private_data_folder_id",
                "evidence_folder_id", "inventory_sha256", "rights_ref", "private_noncommercial",
                "supplier_rights_verified", "source_admission")), "MANAGED_REVIEWED_CLOSE_SCOPE")
    journal = original["journal_folder_id"]
    require(journal != control["journal_folder_id"], "MANAGED_COMPLETE_PARENT_JOURNAL")
    drive.check(journal, drive.root_id)
    reserve = decode(managed.private_bytes(drive, journal, spec["parent_reservation"], 65_536))
    terminal = decode(managed.private_bytes(drive, journal, spec["parent_checkpoint"], managed.MAX_STATE))
    day = terminal["session"]
    end = (date.fromisoformat(session) + timedelta(days=1)).isoformat()
    require(day < session and managed.expected_sessions(day, end) == {day, session}, "MANAGED_REVIEWED_CLOSE_SESSION")
    parent_baseline = {} if verified_baseline is not None else None
    parent_reader = {"drive": drive, "verified_baseline": parent_baseline} if "same_session_recovery" in original else {}
    groups, absent, available = complete_parent(gh, original, reserve, terminal, spec, read_artifact, **parent_reader)
    accounting_reader = None
    renewal = managed.budget_renewal(control) or {}
    if "post_parent_refusal" in renewal or "post_parent_unmetered_debit" in renewal:
        require(dict(managed.journal_rows(drive, original)) == {
            spec["parent_reservation"]["sha256"]: reserve, spec["parent_checkpoint"]["sha256"]: terminal,
        }, "MANAGED_BUDGET_RENEWAL_REFUSAL_JOURNAL")
        accounting_reader = read_artifact
    continuation_accounting(control, original, gh, terminal["run_id"], now=clock(), read_artifact=accounting_reader)
    require(bootstrap["groups"] == groups, "MANAGED_REVIEWED_CLOSE_BOOTSTRAP")
    # Same suspended securities can continue only with a separate official witness for each date.
    # A changed partition needs its own admission path.
    earlier_spec = original.get("reviewed_close_continuation", {})
    earlier = terminal.get("reviewed_close_continuation", {})
    require(len(absent) == 2 and earlier_spec.get("target_session") == day,
            "MANAGED_COMPLETE_PARENT_NONTRADING")
    earlier_ref = earlier_spec["target_lifecycle"]
    earlier_witness = decode(managed.private_bytes(drive, folder, earlier_ref, 65_536))
    prior = earlier_witness.get("lifecycle", {})
    require(earlier_witness.get("schema") == "a1-managed-close-continuation-lifecycle-v1"
            and earlier_witness.get("session") == earlier.get("target_session") == day
            and earlier_ref["sha256"] == earlier.get("target_lifecycle_sha256")
            and isinstance(prior, dict) and set(prior) == absent and earlier.get("nontrading") == prior
            and utc(earlier_witness["observed_at"]) <= utc(terminal["completed_at"])
                < utc(original["expires_at"]) <= utc(earlier_witness["expires_at"]),
            "MANAGED_COMPLETE_PARENT_NONTRADING")
    verify_suspension_evidence(prior, day)
    result = complete_target_lifecycle(drive, control, day, session, prior, available, clock)
    if verified_baseline is not None and parent_baseline:
        verified_baseline.update(parent_baseline)
    return result


def complete_target_lifecycle(drive, control, day, session, prior, available, clock):
    spec = control["reviewed_close_continuation"]
    folder = control["evidence_folder_id"]
    target = decode(managed.private_bytes(drive, folder, spec["target_lifecycle"], 65_536))
    names = target.get("lifecycle", {})
    require(target.get("schema") == "a1-managed-close-continuation-lifecycle-v1"
            and target.get("session") == session and isinstance(names, dict) and set(names) == set(prior),
            "MANAGED_REVIEWED_CLOSE_MEMBER")
    verify_suspension_evidence(names, session)
    require(all(names[ticker]["issuer_cik"] == prior[ticker]["issuer_cik"]
                and names[ticker].get("venue") in {"NYSE", "Nasdaq"}
                and names[ticker]["venue"] == prior[ticker].get("venue") for ticker in prior),
            "MANAGED_REVIEWED_CLOSE_MEMBER")
    expiry = utc(target["expires_at"])
    require(available <= utc(control["not_before"])
            and utc(target["observed_at"]) <= clock() < utc(control["expires_at"]) <= expiry,
            "MANAGED_REVIEWED_CLOSE_EXPIRY")
    return dict(baseline_session=day, target_session=session, completion_sha256=spec["parent_checkpoint"]["sha256"],
                target_lifecycle_sha256=spec["target_lifecycle"]["sha256"], expires_at=expiry.isoformat(),
                nontrading=names)


def managed_recovery_run(gh, run_id, source_sha, outcome):
    run = gh(f"{REPO}/actions/runs/{run_id}")
    status = "in_progress" if outcome == "in_progress" else "completed"
    conclusion = None if status == "in_progress" else outcome
    require(run.get("id") == run_id and run.get("status") == status
            and run.get("conclusion") == conclusion and run.get("run_attempt") == 1
            and run.get("event") == "workflow_dispatch"
            and run.get("head_branch") == "master" and run.get("path") == ".github/workflows/free_data_daily_update.yml"
            and run.get("head_sha") == source_sha and GIT_SHA.fullmatch(source_sha)
            and run["repository"]["full_name"] == run["head_repository"]["full_name"] == managed.REPO,
            "MANAGED_SAME_SESSION_RUN")
    jobs = gh(f"{REPO}/actions/runs/{run_id}/jobs?per_page=100")
    matches = [job for job in jobs["jobs"] if job.get("name") == managed.JOB]
    legacy = [job for job in jobs["jobs"] if job.get("name") == "daily_update"]
    require(jobs["total_count"] == len(jobs["jobs"]) <= 100 and len(matches) == len(legacy) == 1
            and matches[0].get("status") == status and matches[0].get("conclusion") == conclusion
            and legacy[0].get("conclusion") == "skipped", "MANAGED_SAME_SESSION_JOB")
    job = matches[0]
    require(utc(run["created_at"]) <= utc(job["started_at"]), "MANAGED_SAME_SESSION_CLOCK")
    if status == "completed":
        require(utc(job["started_at"]) <= utc(job["completed_at"]) <= utc(run["updated_at"]),
                "MANAGED_SAME_SESSION_CLOCK")
    return run, dict(run_id=run_id, run_attempt=1, source_sha=source_sha,
                     job_id=managed.integer(job.get("id"), 1, 2**53 - 1, "MANAGED_SAME_SESSION_JOB"),
                     run_created_at=run["created_at"], job_started_at=job["started_at"])


def verify_failed_recovery_origin(drive, gh, control, spec, failed, read_artifact):
    journal = failed["journal_folder_id"]
    drive.check(journal, drive.root_id)
    reserve = decode(managed.private_bytes(drive, journal, spec["failed_reservation"], 65_536))
    terminal = decode(managed.private_bytes(drive, journal, spec["failed_checkpoint"], 65_536))
    require(dict(managed.journal_rows(drive, failed)) == {
        spec["failed_reservation"]["sha256"]: reserve, spec["failed_checkpoint"]["sha256"]: terminal,
    }, "MANAGED_SAME_SESSION_FAILED_JOURNAL")
    run_id = managed.integer(terminal.get("run_id"), 1, 2**53 - 1, "MANAGED_SAME_SESSION_RUN")
    run, origin = managed_recovery_run(gh, run_id, terminal["source_sha"], "failure")
    result, meter = managed_run_artifact(gh, run, spec["failed_artifact_id"],
                                         spec["failed_artifact_sha256"], read_artifact,
                                         meter_sha256=spec["failed_meter_sha256"])
    dec08 = run_id == DEC08_RECOVERY_ORIGIN["run_id"]
    expected_reason = "NETWORK" if dec08 else "HTTP_ERROR"
    require(result.get("status") == "BLOCKED" and result.get("reason") == expected_reason
            and result.get("collection_enabled") is False, "MANAGED_SAME_SESSION_FAILED_RESULT")
    control_sha = managed.sha({key: value for key, value in failed.items() if key != "approval_reference"})
    if dec08:
        origin_binding = dict(
            run_id=run_id, job_id=origin["job_id"],
            session=failed["reviewed_close_continuation"]["target_session"],
            source_sha=origin["source_sha"], control_sha256=control_sha,
            reservation_sha256=spec["failed_reservation"]["sha256"],
            checkpoint_sha256=spec["failed_checkpoint"]["sha256"],
            artifact_id=spec["failed_artifact_id"], artifact_sha256=spec["failed_artifact_sha256"],
            meter_sha256=spec["failed_meter_sha256"],
        )
        require(origin_binding == DEC08_RECOVERY_ORIGIN, "MANAGED_SAME_SESSION_DEC08_ORIGIN")
    identity = dict(run_id=run_id, source_sha=origin["source_sha"], control_sha256=control_sha,
                    schema="a1-managed-run-checkpoint-v1", slot=1)
    require(all(all(record.get(k) == v for k, v in identity.items()) for record in (reserve, terminal))
            and reserve["state"] == "RESERVED" and reserve["parent_sha256"] is None
            and reserve["reserved_allowance"] == failed["per_run_allowance"]
            and terminal["state"] == "BLOCKED" and terminal["reason"] == "MANAGED_INTERRUPTED"
            and terminal["parent_sha256"] == spec["failed_reservation"]["sha256"]
            and terminal.get("session") is None and terminal["receipts"] == []
            and terminal["coverage_updates"] == terminal["held"] == {}, "MANAGED_SAME_SESSION_FAILED_JOURNAL")
    started = utc(meter["managed_worker_started_at"])
    finished = utc(terminal["completed_at"])
    require(utc(failed["not_before"]) <= utc(origin["run_created_at"]) <= utc(origin["job_started_at"])
            <= started <= utc(reserve["created_at"]) <= finished < utc(meter["managed_worker_deadline"])
            <= utc(failed["expires_at"]) and finished <= utc(run["updated_at"]) <= utc(control["not_before"]),
            "MANAGED_SAME_SESSION_CLOCK")
    failure = meter.get("last_transport_failure", {})
    expected_failure = dict(http_status=500, method="POST", phase="HEADER_OPEN", request_category="DRIVE_CREATE")
    expected_gets = 792
    if dec08:
        expected_failure = dict(http_status=None, method="GET", phase="HEADER_OPEN",
                                request_category="DRIVE_MEDIA", request_ordinal=2272)
        expected_gets = 294
    require(meter.get("schema") == "a1-sip-campaign-meter-v1" and meter.get("status") == "BLOCKED"
            and meter.get("reason") == "MANAGED_RUN_BLOCKED" and meter.get("finalized") is True
            and meter.get("run_attempt") == 1 and meter.get("run_id") == run_id
            and meter.get("source_sha") == origin["source_sha"] and meter.get("managed_control_sha256") == control_sha
            and "checkpoint_sha256" in meter and meter["checkpoint_sha256"] is None
            and "managed_checkpoint_sha256" not in meter and meter.get("transfer_definition") == METRIC
            and meter.get("allowance") == failed["per_run_allowance"] and set(meter["usage"]) == set(managed.KEYS)
            and all(meter.get(flag) is False for flag in ("source_admission", "pit_verified", "economic_authority"))
            and all(key in failure and failure[key] == value for key, value in expected_failure.items())
            and meter["usage"]["provider_gets"] == expected_gets, "MANAGED_SAME_SESSION_FAILED_METER")
    for key in managed.KEYS:
        managed.integer(meter["usage"][key], 0, meter["allowance"][key], "MANAGED_SAME_SESSION_FAILED_METER")
    managed.owner_grant(failed, control_sha, gh, started)
    origin.update(control_sha256=control_sha, worker_started_at=meter["managed_worker_started_at"],
                  blocked_at=terminal["completed_at"], run_updated_at=run["updated_at"],
                  reservation_sha256=spec["failed_reservation"]["sha256"],
                  checkpoint_sha256=spec["failed_checkpoint"]["sha256"],
                  artifact_sha256=spec["failed_artifact_sha256"], meter_sha256=spec["failed_meter_sha256"])
    return origin, terminal


def replay_recovery_group(drive, control, refs, origin, reviewed_close, identities, seen_objects):
    require(isinstance(refs, list) and len(refs) == 3, "MANAGED_SAME_SESSION_GROUP_REFS")
    for ref in refs:
        file_id = managed.reference(ref, 65_536)["file_id"]
        require(file_id not in seen_objects, "MANAGED_SAME_SESSION_DUPLICATE_OBJECT")
        seen_objects.add(file_id)
    folder = control["private_data_folder_id"]
    session = reviewed_close["target_session"]
    start = (date.fromisoformat(reviewed_close["baseline_session"]) + timedelta(days=1)).isoformat()
    end = (date.fromisoformat(session) + timedelta(days=1)).isoformat()
    receipt = verify_close_group(refs, lambda ref: managed.private_bytes(drive, folder, ref, 65_536),
                                 control, origin["source_sha"], session, end, {start})
    require(receipt.get("cohort_scope") == dict(task_key=control["task_key"], namespace="managed-refresh-v1",
                                               input_sha256=control["inventory_sha256"])
            and receipt.get("pages") == 2, "MANAGED_SAME_SESSION_CAPTURE")
    evidence = receipt["asset_precheck"]
    require(all(managed.capture.asset_record(item["response_utf8"].encode(), item["symbol"])["id"]
                == identities.get(item["symbol"]) for item in evidence), "MANAGED_SAME_SESSION_ASSET_ID")
    clocks = sorted(utc(item["collected_at_utc"]) for item in evidence)
    hint = dict(schema="a1-managed-capture-membership-hint-v1", capture_receipt_sha256=refs[-1]["sha256"],
                **{key: receipt[key] for key in ("symbols", "start", "end", "collected", "no_bars")})
    return hint, clocks


def retained_same_session_groups(drive, control, failed, spec, origin, reviewed_close, retained, identities):
    ref = spec["retained_manifest"]
    if origin["run_id"] == DEC08_RECOVERY_ORIGIN["run_id"]:
        require(ref["sha256"] == DEC08_RECOVERY_MANIFEST_SHA, "MANAGED_SAME_SESSION_DEC08_MANIFEST")
    manifest = decode(managed.private_bytes(drive, control["evidence_folder_id"], ref, managed.MAX_STATE))
    require(set(manifest) == {"schema", "run_id", "session", "groups"}
            and manifest["schema"] == "a1-managed-same-session-retained-groups-v1"
            and manifest["session"] == reviewed_close["target_session"] and manifest["run_id"] == origin["run_id"]
            and isinstance(manifest["groups"], list)
            and len(manifest["groups"]) * managed.capture.GROUP_SIZE == len(retained),
            "MANAGED_SAME_SESSION_MANIFEST")
    groups, seen = [], set()
    for offset, refs in enumerate(manifest["groups"]):
        hint, clocks = replay_recovery_group(drive, failed, refs, origin, reviewed_close, identities, seen)
        begin = offset * managed.capture.GROUP_SIZE
        require(hint["symbols"] == retained[begin:begin + managed.capture.GROUP_SIZE],
                "MANAGED_SAME_SESSION_RETAINED_GRID")
        raw = refs[0]
        info = drive.get("files/" + raw["file_id"], {"fields": "id,name,size,parents,createdTime"})
        require(info.get("id") == raw["file_id"] and info.get("name") == raw["sha256"] + ".zip"
                and info.get("parents") == [control["private_data_folder_id"]]
                and info.get("size") == str(raw["bytes"]), "MANAGED_SAME_SESSION_ARCHIVE_METADATA")
        archived_by = utc(info.get("createdTime"))
        require(utc(origin["worker_started_at"]) <= clocks[0] <= clocks[-1] <= archived_by
                <= utc(origin["blocked_at"]), "MANAGED_SAME_SESSION_ARCHIVE_CLOCK")
        groups.append(dict(objects=refs, capture_membership_hint=hint, public_available_at=None,
                           collection_started_at=None, collection_finished_at=None,
                           asset_precheck_first_started_at_utc=clocks[0].isoformat(),
                           asset_precheck_last_started_at_utc=clocks[-1].isoformat(),
                           raw_archived_by_utc=archived_by.isoformat(),
                           historical_identity_verified=False, corporate_action_chain_verified=False,
                           source_admission=False, pit_verified=False))
    return groups, seen


def prepare_same_session_recovery(drive, gh, control, bootstrap, session, clock, read_artifact=fetch_artifact):
    spec = same_session_spec(control)
    continuation = control["reviewed_close_continuation"]
    require(continuation["target_session"] == session, "MANAGED_REVIEWED_CLOSE_SESSION")
    folder = control["evidence_folder_id"]
    failed = decode(managed.private_bytes(drive, folder, spec["failed_control"], 65_536))
    earlier = failed.get("reviewed_close_continuation", {})
    scope = managed.execution_scope(control)
    require(failed.get("schema") == managed.SCHEMA and failed.get("repository") == managed.REPO
            and failed.get("max_runs") == 1 and "same_session_recovery" not in failed
            and managed.budget_renewal(failed) is not None
            and {k: v for k, v in earlier.items() if k != "target_lifecycle"}
                == {k: v for k, v in continuation.items() if k != "target_lifecycle"}
            and scope == managed.execution_scope(failed)
            and control["journal_folder_id"] != failed["journal_folder_id"]
            and all(control[key] == failed[key] for key in (
                "credential_binding", "owner_sha256", "private_root_folder_id", "private_data_folder_id",
                "evidence_folder_id", "inventory_sha256", "rights_ref", "private_noncommercial",
                "supplier_rights_verified", "source_admission")), "MANAGED_SAME_SESSION_SCOPE")
    origin, blocked = verify_failed_recovery_origin(drive, gh, control, spec, failed, read_artifact)
    worker_start = utc(origin["worker_started_at"])
    # Re-evaluate the failed control against the historical opening and witness.
    # Current consent and expiry are checked independently below.
    failed_close = reviewed_complete_continuation(drive, gh, failed, bootstrap, session,
                                                   lambda: worker_start, read_artifact)
    require(blocked.get("reviewed_close_continuation") == failed_close
            and set(failed_close["nontrading"]) == {"AES", "TECH"}, "MANAGED_SAME_SESSION_FAILED_SCOPE")
    continuation_accounting(control, failed, gh, origin["run_id"], now=clock())
    reviewed_close = complete_target_lifecycle(drive, control, failed_close["baseline_session"], session,
                                               failed_close["nontrading"], utc(origin["run_updated_at"]), clock)
    priced = sorted(scope - reviewed_close["nontrading"].keys())
    dec08 = origin["run_id"] == DEC08_RECOVERY_ORIGIN["run_id"]
    retained_count = DEC08_RECOVERY_RETAINED_PRICES if dec08 else 524
    retained_names = priced[:retained_count]
    missing = set(priced[retained_count:])
    benchmark_side = missing if dec08 else set(retained_names)
    require(len(scope) == 608 and len(priced) == 606 and {"SPY", "QQQ"} <= benchmark_side,
            "MANAGED_SAME_SESSION_ROSTER")
    identities = {}
    baseline = managed.bootstrap_coverage(drive, control, bootstrap, set(priced), asset_identities=identities)
    require(baseline == dict.fromkeys(priced, reviewed_close["baseline_session"])
            and set(identities) == set(priced), "MANAGED_SAME_SESSION_BASELINE")
    retained, objects = retained_same_session_groups(drive, control, failed, spec, origin,
                                                      reviewed_close, retained_names, identities)
    binding = dict(schema=spec["schema"], specification_sha256=managed.sha(spec),
                   retained_manifest_sha256=spec["retained_manifest"]["sha256"], failed_run=origin,
                   official_nontrading=2, retained_prices=len(retained_names), fresh_prices=len(missing),
                   price_rows=1212, retained_groups=len(retained), benchmark_session=session)
    return dict(binding=binding, reviewed_close=reviewed_close, retained=retained, retained_names=retained_names,
                missing=missing, baseline=(baseline, identities), seen_objects=objects)


def verify_fresh_recovery_groups(drive, control, terminal, recovery, groups):
    origin = recovery["binding"]["recovery_run"]
    group_size = managed.capture.GROUP_SIZE
    fresh_groups = (len(recovery["missing"]) + group_size - 1) // group_size
    require(terminal["run_id"] == origin["run_id"] and terminal["source_sha"] == origin["source_sha"]
            and isinstance(groups, list) and len(groups) == fresh_groups, "MANAGED_SAME_SESSION_FRESH_SCOPE")
    seen_objects, seen = set(recovery["seen_objects"]), set()
    for group in groups:
        hint, clocks = replay_recovery_group(drive, control, group["objects"], origin,
                                             recovery["reviewed_close"], recovery["baseline"][1], seen_objects)
        names = set(hint["symbols"])
        require(not (seen & names) and names <= recovery["missing"]
                and group["capture_membership_hint"] == hint and group["public_available_at"] is None
                and all(group.get(key) is False for key in ("historical_identity_verified",
                        "corporate_action_chain_verified", "source_admission", "pit_verified")),
                "MANAGED_SAME_SESSION_FRESH_SCOPE")
        require(utc(origin["job_started_at"]) <= clocks[0] <= clocks[-1]
                <= utc(group["collection_started_at"]) <= utc(group["collection_finished_at"])
                <= utc(terminal["completed_at"]), "MANAGED_SAME_SESSION_FRESH_CLOCK")
        seen.update(names)
    require(seen == recovery["missing"], "MANAGED_SAME_SESSION_FRESH_SCOPE")


def finish_same_session_recovery(drive, control, terminal, recovery):
    day = recovery["reviewed_close"]["target_session"]
    require(terminal["session"] == day and terminal["coverage_updates"] == dict.fromkeys(recovery["missing"], day)
            and terminal["rows"] == 2 * len(recovery["missing"]) and not terminal["held"] and not terminal["reused"]
            and utc(terminal["completed_at"]) < utc(control["expires_at"]), "MANAGED_SAME_SESSION_FRESH_SCOPE")
    verify_fresh_recovery_groups(drive, control, terminal, recovery, terminal["receipts"])
    terminal.update(same_session_recovery=recovery["binding"], reused=recovery["retained_names"], rows=1212,
                    receipts=recovery["retained"] + terminal["receipts"],
                    coverage_updates=dict.fromkeys(recovery["retained_names"] + sorted(recovery["missing"]), day))


def verify_same_session_recovery_receipt(drive, gh, control, bootstrap, terminal, read_artifact=fetch_artifact, *,
                                         verified_baseline=None):
    """Read-only A4 replay after finished-run, checkpoint readback and final-meter binding."""
    day, observed = terminal["session"], utc(terminal["completed_at"])
    require(terminal["state"] == "COMPLETE" and terminal.get("reason") is None
            and terminal["slot"] == 1 and terminal["control_sha256"] == managed.sha(
                {key: value for key, value in control.items() if key != "approval_reference"}),
            "MANAGED_SAME_SESSION_RECEIPT")
    run_id = managed.integer(terminal.get("run_id"), 1, 2**53 - 1, "MANAGED_SAME_SESSION_RUN")
    run, origin = managed_recovery_run(gh, run_id, terminal["source_sha"], "success")
    require(utc(control["not_before"]) <= utc(run["created_at"]) <= observed <= utc(run["updated_at"]),
            "MANAGED_SAME_SESSION_CLOCK")
    recovery = prepare_same_session_recovery(drive, gh, control, bootstrap, day, lambda: observed, read_artifact)
    recovery["binding"]["recovery_run"] = origin
    retained = recovery["retained"]
    require(terminal.get("same_session_recovery") == recovery["binding"]
            and terminal.get("reviewed_close_continuation") == recovery["reviewed_close"]
            and terminal["receipts"][:len(retained)] == retained and terminal["reused"] == recovery["retained_names"]
            and not terminal["held"] and terminal["rows"] == 1212
            and terminal["coverage_updates"] == dict.fromkeys(recovery["retained_names"] + sorted(recovery["missing"]), day),
            "MANAGED_SAME_SESSION_RECEIPT")
    verify_fresh_recovery_groups(drive, control, terminal, recovery, terminal["receipts"][len(retained):])
    if verified_baseline is not None:
        coverage, identities = terminal["coverage_updates"], recovery["baseline"][1]
        # The mixed-close replay matched every archived asset ID to this identity set.
        require(coverage.keys() == identities.keys()
                and len({identity.lower() for identity in identities.values()}) == len(coverage),
                "MANAGED_COMPLETE_PARENT_ASSET_ID")
        verified_baseline.update(coverage=dict(coverage), identities=dict(identities))
    return recovery["binding"]


def reviewed_continuation(drive, gh, control, bootstrap, session, clock, read_artifact=fetch_artifact, *,
                          verified_baseline=None):
    """Rebind a published close and a separately approved next-session suspension witness."""
    spec = control["reviewed_close_continuation"]
    require(continuation_spec(spec) == session, "MANAGED_REVIEWED_CLOSE_SESSION")
    if "parent_control" in spec:
        return reviewed_complete_continuation(drive, gh, control, bootstrap, session, clock, read_artifact,
                                              verified_baseline=verified_baseline)
    folder = control["evidence_folder_id"]
    evidence, request, target = [
        decode(managed.private_bytes(drive, folder, spec[key], 65_536))
        for key in ("completion", "request", "target_lifecycle")
    ]
    day = request["session"]
    end = (date.fromisoformat(session) + timedelta(days=1)).isoformat()
    require(set(request) == REQUEST_FIELDS and request["schema"] == REQUEST
            and evidence["session"] == day < session
            and managed.expected_sessions(day, end) == {day, session}
            and target.get("schema") == "a1-managed-close-continuation-lifecycle-v1"
            and target.get("session") == session, "MANAGED_REVIEWED_CLOSE_SESSION")
    require(evidence["schema"] == "a1-managed-close-completion-v1"
            and evidence["status"] == "COMPLETE_RESEARCH_ONLY"
            and evidence["request_sha256"] == spec["request"]["sha256"]
            and evidence["original_checkpoint_sha256"] == request["terminal"]["sha256"]
            and evidence["original_reservation_sha256"] == request["reservation"]["sha256"]
            and evidence["lifecycle_audit_sha256"] == request["lifecycle_audit"]["sha256"]
            and evidence["original_meter_artifact_sha256"] == request["original_artifact_sha256"]
            and all(evidence[k] is False for k in ("source_admission", "pit_verified", "economic_authority")),
            "MANAGED_REVIEWED_CLOSE_BINDING")
    available = hosted_completion(gh, spec, evidence, read_artifact)
    owner_review(gh, evidence["review_comment_id"], request, spec["request"]["sha256"],
                 evidence["code_sha"], available)
    original = decode(managed.private_bytes(drive, folder, request["original_control"], 65_536))
    scope = managed.execution_scope(control)
    require(scope == managed.execution_scope(original)
            and all(control[key] == original[key] for key in (
                "credential_binding", "owner_sha256", "private_root_folder_id", "private_data_folder_id",
                "evidence_folder_id", "inventory_sha256", "rights_ref")),
            "MANAGED_REVIEWED_CLOSE_SCOPE")
    allowance = evidence["original_reserved_allowance"]
    require(allowance == original["per_run_allowance"], "MANAGED_REVIEWED_CLOSE_ACCOUNTING")
    continuation_accounting(control, original, gh, evidence["original_run_id"])
    drive.check(original["journal_folder_id"], drive.root_id)
    terminal = decode(managed.private_bytes(drive, original["journal_folder_id"], request["terminal"]))
    audit = decode(managed.private_bytes(drive, folder, request["lifecycle_audit"], 65_536))
    require(terminal["state"] == evidence["original_state"] == "BLOCKED"
            and terminal["parent_sha256"] == evidence["original_reservation_sha256"]
            and terminal["control_sha256"] == managed.sha(original)
            and terminal["run_id"] == evidence["original_run_id"]
            and terminal["source_sha"] == evidence["original_head_sha"],
            "MANAGED_REVIEWED_CLOSE_BINDING")
    prior = verify_lifecycle(audit, request, terminal, scope, {"usage": evidence["original_usage"]})
    observed = terminal["coverage_updates"]
    require(len(scope) == evidence["roster_count"] == 608
            and len(observed) == evidence["observed_close_count"] == 606
            and len(prior) == evidence["official_nontrading_count"] == 2
            and sorted(prior) == evidence["official_nontrading_symbols"]
            and terminal["rows"] == evidence["rows"] == 2 * len(observed),
            "MANAGED_REVIEWED_CLOSE_COVERAGE")
    groups = [{"provider": "alpaca_sip", "symbols": group["capture_membership_hint"]["symbols"],
               "receipt": group["objects"][-1]} for group in terminal["receipts"]]
    require(bootstrap["groups"] == groups and len(groups) == evidence["original_groups"],
            "MANAGED_REVIEWED_CLOSE_BOOTSTRAP")
    names = target.get("lifecycle")
    require(isinstance(names, dict) and set(names) == set(prior), "MANAGED_REVIEWED_CLOSE_MEMBER")
    verify_suspension_evidence(names, session)
    require(all(names[ticker]["issuer_cik"] == prior[ticker]["issuer_cik"]
                and names[ticker].get("venue") in {"NYSE", "Nasdaq"}
                and names[ticker]["venue"] == prior[ticker].get("venue") for ticker in names),
            "MANAGED_REVIEWED_CLOSE_MEMBER")
    require(all(isinstance(target.get(key), str) for key in ("observed_at", "expires_at")),
            "MANAGED_REVIEWED_CLOSE_EXPIRY")
    expires = utc(target["expires_at"])
    now = clock()
    require(utc(terminal["completed_at"]) <= available <= utc(control["not_before"])
            and utc(target["observed_at"]) <= now < utc(control["expires_at"]) <= expires,
            "MANAGED_REVIEWED_CLOSE_EXPIRY")
    return dict(baseline_session=day, target_session=session, completion_sha256=spec["completion"]["sha256"],
                target_lifecycle_sha256=spec["target_lifecycle"]["sha256"], expires_at=expires.isoformat(),
                nontrading=names)


def run(args, drive, gh=gh_json, clock=lambda: datetime.now(timezone.utc)):
    require(ID.fullmatch(args.evidence_folder) and ID.fullmatch(args.request_id)
            and SHA256.fullmatch(args.request_sha256) and GIT_SHA.fullmatch(args.head)
            and 0 < args.owner_comment < 2**53 and 0 < args.run_id < 2**53, "A1_CLOSE_INPUT")
    confirm_head(gh, args.run_id, args.head)
    drive.check(args.evidence_folder, drive.root_id)
    drive.check(args.request_id, args.evidence_folder, folder=False)
    raw = drive.read(args.request_id, 65_536)
    require(digest(raw) == args.request_sha256, "A1_CLOSE_REQUEST_HASH")
    request = decode(raw)
    require(isinstance(request, dict) and set(request) == REQUEST_FIELDS and request["schema"] == REQUEST
            and date.fromisoformat(request["session"]).isoformat() == request["session"], "A1_CLOSE_REQUEST")
    owner_review(gh, args.owner_comment, request, args.request_sha256, args.head, clock())
    evidence = args.evidence_folder
    control = decode(managed.private_bytes(drive, evidence, request["original_control"], 65_536))
    require(control["schema"] == managed.SCHEMA and "approval_reference" not in control
            and drive.root_id == control["private_root_folder_id"]
            and evidence == control["evidence_folder_id"] and digest(drive.owner.encode()) == control["owner_sha256"]
            and len({drive.root_id, evidence, control["journal_folder_id"], control["private_data_folder_id"]}) == 4,
            "A1_CLOSE_PRIVATE_SCOPE")
    original_control_sha = managed.sha(control)
    control["approval_reference"] = "https://github.com/" + managed.REPO + "/issues/448#issuecomment-" + str(
        managed.integer(request["original_owner_comment"], 1, 2**53-1, "A1_CLOSE_ORIGINAL_APPROVAL")
    )
    managed.owner_grant(control, original_control_sha, gh, clock())
    rights = decode(managed.private_bytes(drive, evidence, control["rights_ref"]))
    require(rights.get("schema") == "a1-reviewed-account-rights-v1"
            and rights.get("credential_binding") == control["credential_binding"]
            and rights.get("purpose") == "PRIVATE_NONCOMMERCIAL_RESEARCH"
            and rights.get("provider") == "alpaca" and rights.get("historical_sip_allowed") is True
            and rights.get("private_retention_allowed") is True
            and (rights.get("supplier_expiry") is None or clock() < utc(rights["supplier_expiry"]))
            and 1 <= len(rights["source_documents"]) <= 8, "A1_CLOSE_ARCHIVE_RIGHTS")
    for ref in rights["source_documents"]:
        managed.private_bytes(drive, evidence, ref)
    journal, archive = control["journal_folder_id"], control["private_data_folder_id"]
    drive.check(journal, drive.root_id)
    drive.check(archive, drive.root_id)
    reserve = decode(managed.private_bytes(drive, journal, request["reservation"]))
    terminal = decode(managed.private_bytes(drive, journal, request["terminal"]))
    run_id = managed.integer(terminal["run_id"], 1, 2**53-1, "A1_CLOSE_ORIGINAL_ID")
    original = gh(f"{REPO}/actions/runs/{run_id}")
    require(original.get("id") == run_id, "A1_CLOSE_ORIGINAL_ID")
    meter = original_meter(gh, original, request, fetch_artifact)
    audit = decode(managed.private_bytes(drive, evidence, request["lifecycle_audit"], 65_536))
    result = reconcile(request, control, reserve, terminal, meter, original, audit,
                       lambda ref: managed.private_bytes(drive, archive, ref, 2_000_000))
    confirm_head(gh, args.run_id, args.head)
    owner_review(gh, args.owner_comment, request, args.request_sha256, args.head, clock())
    result.update(request_sha256=args.request_sha256, review_comment_id=args.owner_comment, code_sha=args.head)
    body = encoded(result)
    ref = persist_object(drive, evidence, body, ".json")
    require(managed.private_bytes(drive, evidence, ref, 65_536) == body, "A1_CLOSE_READBACK")
    return dict(result, completion_sha256=ref["sha256"], private_readback_verified=True,
                receiving_run_id=args.run_id)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root-id", "evidence-folder", "request-id", "request-sha256", "head"):
        p.add_argument("--" + name, required=True)
    p.add_argument("--owner-comment", type=int, required=True)
    p.add_argument("--run-id", type=int, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    try:
        require(os.environ.get("GITHUB_REPOSITORY") == managed.REPO
                and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
                and os.environ.get("GITHUB_REF") == "refs/heads/master"
                and os.environ.get("GITHUB_RUN_ATTEMPT") == "1"
                and os.environ.get("GITHUB_SHA") == args.head
                and os.environ.get("GITHUB_RUN_ID") == str(args.run_id)
                and ID.fullmatch(args.root_id), "A1_CLOSE_HOST")
        with tempfile.TemporaryDirectory(prefix="a1-close-") as directory:
            report = run(args, OwnerDrive(args.root_id, directory))
    except (OSError, ValueError, Refused, KeyError, TypeError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        reason = str(exc)
        report = {"status": "BLOCKED", "reason": reason if re.fullmatch(r"[A-Z_]{1,100}", reason)
                  else "A1_CLOSE_EVIDENCE_OR_TRANSPORT", "private_readback_verified": False, "provider_requests": 0}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as stream:
        stream.write(encoded(report))
    return 0 if report["status"] == "COMPLETE_RESEARCH_ONLY" else 2


if __name__ == "__main__":
    raise SystemExit(main())
