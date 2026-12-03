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
import zipfile

from tools import alpaca_sip_managed_refresh as managed
from tools.alpaca_sip_campaign import METRIC, gh_json, utc
from tools.alpaca_sip_private_backfill_v1 import persist_object, verify_archived_group
from tools.twelve_private_capture import OwnerDrive, Refused, decode, digest, encoded, require


REPO = "repos/" + managed.REPO
WORKFLOW = ".github/workflows/a1_session_reconciliation.yml"
REQUEST = "a1-managed-close-reconciliation-request-v1"
REASON = "MANAGED_RETAINED_QQQ_INCOMPLETE"
TAG = "A1_MANAGED_CLOSE_RECONCILIATION_V1 "
ID = re.compile(r"[A-Za-z0-9_-]{10,100}")
SHA256 = re.compile(r"[0-9a-f]{64}")
GIT_SHA = re.compile(r"[0-9a-f]{40}")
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
    manifest = gh(f"{REPO}/actions/runs/{run['id']}/artifacts?per_page=100")
    artifacts = manifest["artifacts"]
    matches = [item for item in artifacts if item.get("name") == f"a1-managed-ohlcv-{run['id']}"]
    require(manifest["total_count"] == len(artifacts) <= 100 and len(matches) == 1, "A1_CLOSE_ORIGINAL_ARTIFACT")
    item = matches[0]
    require(item["id"] == request["original_artifact_id"] and item.get("expired") is False
            and 0 < item["size_in_bytes"] <= 150_000
            and item.get("digest") == "sha256:" + request["original_artifact_sha256"], "A1_CLOSE_ORIGINAL_ARTIFACT")
    raw = read_artifact(item["id"])
    require(0 < len(raw) <= 150_000 and digest(raw) == request["original_artifact_sha256"], "A1_CLOSE_METER_HASH")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        entries = archive.infolist()
        require(len(entries) == 2 and {x.filename for x in entries} == {"managed_meter.json", "managed_result.json"}
                and all(0 < x.file_size < 65_536 for x in entries), "A1_CLOSE_METER_ARCHIVE")
        result = decode(archive.read("managed_result.json"))
        require(result.get("reason") == REASON and result.get("status") == "BLOCKED", "A1_CLOSE_ORIGINAL_REASON")
        return decode(archive.read("managed_meter.json"))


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
    return names


def replay_groups(terminal, control, read):
    groups = terminal["receipts"]
    require(1 <= len(groups) <= 608, "A1_CLOSE_GROUP_COUNT")
    session = terminal["session"]
    end = (date.fromisoformat(session) + timedelta(days=1)).isoformat()
    expected = managed.expected_sessions(session, end)
    require(expected == {session}, "A1_CLOSE_SESSION")
    seen, rows, bytes_read = set(), 0, 0
    for group in groups:
        refs = group["objects"]
        require(len(refs) == 3, "A1_CLOSE_GROUP_REFS")
        bytes_read += sum(managed.reference(ref, 2_000_000)["bytes"] for ref in refs)
        require(bytes_read <= 32_000_000, "A1_CLOSE_ARCHIVE_BUDGET")
        raw, normalized, receipt_raw = [read(ref) for ref in refs]
        receipt = decode(receipt_raw)
        names = set(receipt["symbols"])
        require(names and not (seen & names) and names <= set(terminal["coverage_updates"])
                and receipt["raw_object"] == refs[0] and receipt["normalized_object"] == refs[1]
                and receipt["source_sha"] == terminal["source_sha"] and receipt["seed_sha256"] == control["inventory_sha256"]
                and receipt["start"] == session and receipt["end"] == end and not receipt["no_bars"]
                and names == set(receipt["collected"]), "A1_CLOSE_GROUP_SCOPE")
        verify_archived_group(raw, normalized, receipt)
        # The existing archive verifier proves each normalized row against the original response.
        with gzip.GzipFile(fileobj=io.BytesIO(normalized)) as stream:
            body = stream.read(2_000_001)
        require(len(body) <= 2_000_000, "A1_CLOSE_NORMALIZED_SIZE")
        records = [decode(line) for line in body.splitlines()]
        require(len(records) == len(names) * 2
                and {(row["ticker"], row["date"], row["adjustment"]) for row in records}
                == {(ticker, session, basis) for ticker in names for basis in ("raw", "split")},
                "A1_CLOSE_PRICE_GRID")
        seen.update(names)
        rows += len(records)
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
