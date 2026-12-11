"""Read a pinned A1 snapshot for the existing A4 scheduled workflow."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
from zipfile import BadZipFile

import pandas as pd
import pandas_market_calendars as mcal

from tools import alpaca_sip_private_backfill_v1 as capture
from tools import build_run287_chameleon_macro_inputs as native
from tools import run287_etf_rotation as rotation
from tools import run_run287_daily_research_monitor as monitor
from tools.twelve_private_capture import OwnerDrive, decode, digest, encoded, require

BASIS = "ALPACA_SIP_SPLIT_ADJUSTED_USD"
BENCHMARKS = ("SPY", "QQQ")
BREADTH_BUNDLE = "a4-a1-breadth-bundle-v1"
PRICE_BUNDLE = "a4-a1-price-bundle-v1"
COHORT_SIZE = 606
HISTORY = 252
MAX_BUNDLE = 8_000_000
BREADTH = ("pct_above_ma50", "pct_above_ma200", "new_high_minus_new_low",
           "adv_decl_dollar_volume_ratio")
SHA = re.compile(r"[0-9a-f]{64}")
HEAD = re.compile(r"[0-9a-f]{40}")
DRIVE_ID = re.compile(r"[A-Za-z0-9_-]{10,100}")
REPOSITORY = "wscha231/r1000-quant-engine"
CURRENT_CONTROL = "a4-a1-current-price-control-v1"
MAX_CONTROL = 65_536
MAX_MANAGED_ARCHIVE = 150_000
CURRENT_INPUTS = ("a1_price_control_file_id", "a1_price_control_sha256", "expected_price_head")


def timestamp(value):
    require(isinstance(value, str), "A4_A1_CONTROL_CLOCK")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(parsed.utcoffset() is not None, "A4_A1_CONTROL_CLOCK")
    return parsed.astimezone(timezone.utc)


def manual_inputs(env, head):
    """Optional one-run pins come from the real event, never shell expansion."""
    if env.get("GITHUB_EVENT_NAME") != "workflow_dispatch":
        return None
    path = Path(env.get("GITHUB_EVENT_PATH", ""))
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX_CONTROL,
            "A4_A1_EVENT")
    event = decode(path.read_bytes())
    inputs = event.get("inputs") if isinstance(event, dict) else None
    require(isinstance(inputs, dict), "A4_A1_EVENT")
    if not any(inputs.get(name) for name in CURRENT_INPUTS):
        return None  # The existing pinned scheduled/manual consumer is unchanged.
    require(env.get("GITHUB_ACTIONS") == "true"
            and env.get("GITHUB_REPOSITORY") == REPOSITORY
            and env.get("GITHUB_REF") == "refs/heads/master"
            and env.get("GITHUB_RUN_ATTEMPT") == "1"
            and re.fullmatch(r"[1-9][0-9]*", env.get("GITHUB_RUN_ID", ""))
            and inputs.get("a1_price_check_only") in (True, "true")
            and inputs.get("ohlc_capture_only", False) in (False, "false", ""), "A4_A1_EVENT")
    require(isinstance(head, str) and HEAD.fullmatch(head)
            and head == env.get("GITHUB_SHA") == inputs.get("expected_price_head"), "A4_A1_HEAD")
    require(isinstance(inputs.get("a1_price_control_file_id"), str)
            and DRIVE_ID.fullmatch(inputs["a1_price_control_file_id"])
            and isinstance(inputs.get("a1_price_control_sha256"), str)
            and SHA.fullmatch(inputs["a1_price_control_sha256"]), "A4_A1_EVENT")
    return {name: inputs[name] for name in CURRENT_INPUTS}


def verify_current_observations(control, client, head, run_id, cutoff):
    """Source and receiver are different real runs and may use different heads."""
    source = client.json("/actions/runs/" + str(control["source_run_id"]))
    receiving = client.json("/actions/runs/" + str(run_id))
    branch = client.json("/branches/master")
    require(branch.get("protected") is True and branch.get("commit", {}).get("sha") == head,
            "A4_A1_HEAD")
    require(source.get("id") == control["source_run_id"]
            and source.get("head_sha") == control["source_head_sha"]
            and source.get("head_branch") == "master" and source.get("run_attempt") == 1
            and source.get("path") == ".github/workflows/free_data_daily_update.yml"
            and source.get("event") in ("workflow_dispatch", "schedule")
            and source.get("status") == "completed" and source.get("conclusion") == "success"
            and source.get("repository", {}).get("full_name") == REPOSITORY
            and source.get("head_repository", {}).get("full_name") == REPOSITORY
            and receiving.get("id") == int(run_id) and receiving.get("id") != source["id"]
            and receiving.get("run_attempt") == 1 and receiving.get("head_sha") == head
            and receiving.get("head_branch") == "master"
            and receiving.get("repository", {}).get("full_name") == REPOSITORY
            and receiving.get("head_repository", {}).get("full_name") == REPOSITORY
            and receiving.get("path") == ".github/workflows/daily_crisis_monitor.yml"
            and receiving.get("event") == "workflow_dispatch"
            and receiving.get("status") == "in_progress", "A4_A1_RUN_BINDING")
    require(timestamp(source["created_at"]) <= timestamp(source["updated_at"])
            <= timestamp(control["created_at"]) <= timestamp(receiving["created_at"]) <= cutoff,
            "A4_A1_RUN_CLOCK")
    return source


def verify_reviewed_current(drive, source_control, source_run, control, client, cutoff,
                            source_control_sha, *, recovery_terminal=None):
    """Re-use Source's independently reviewed continuation; never trust a reported count."""
    if recovery_terminal is None and "reviewed_close_continuation" not in source_control:
        return None
    from tools import alpaca_sip_managed_refresh as managed
    from tools import reconcile_a1_managed_close as reconciliation

    prefix = "repos/" + REPOSITORY

    def gh(path):
        require(path.startswith(prefix + "/"), "A4_A1_REVIEW_REPOSITORY")
        return client.json(path[len(prefix):])

    source_done = timestamp(source_run["updated_at"])
    require(source_done <= cutoff, "A4_A1_REVIEW_CLOCK")
    drive.check(source_control["evidence_folder_id"], drive.root_id)
    managed.owner_grant(source_control, source_control_sha, gh, source_done)
    bootstrap = managed.rights_and_bootstrap(source_control, drive)
    def read_managed_artifact(artifact_id):
        require(type(artifact_id) is int and artifact_id > 0, "A4_A1_REVIEW_ARTIFACT_ID")
        with tempfile.TemporaryDirectory(prefix="a4-a1-recovery-proof-") as temp:
            archive = Path(temp) / "source.zip"
            archive_digest = client.archive(artifact_id, archive, MAX_MANAGED_ARCHIVE)
            require(archive.stat().st_size <= MAX_MANAGED_ARCHIVE, "A4_A1_SOURCE_ARTIFACT")
            raw = archive.read_bytes()
            require(archive_digest == "sha256:" + digest(raw), "A4_A1_REVIEW_ARTIFACT_HASH")
            return raw

    if recovery_terminal is not None:
        verify = getattr(reconciliation, "verify_same_session_recovery_receipt", None)
        require(callable(verify), "A4_A1_RECOVERY_VERIFIER_REQUIRED")
        verified = verify(drive, gh, source_control, bootstrap, recovery_terminal,
                          read_artifact=read_managed_artifact)
        require(verified == recovery_terminal["same_session_recovery"], "A4_A1_RECOVERY_BINDING")
        review = recovery_terminal.get("reviewed_close_continuation")
        require(isinstance(review, dict), "A4_A1_REVIEW_BINDING")
        require(cutoff < timestamp(review["expires_at"]), "A4_A1_REVIEW_EXPIRED")
        return review

    spec = source_control["reviewed_close_continuation"]
    reconciliation.continuation_spec(spec)
    # The Source parser recognizes the exact legacy or managed-parent format.
    managed_parent = "parent_control" in spec
    parent_id = spec["artifact_id"]
    parent_sha = spec["artifact_sha256"] if managed_parent else None
    parent_verified = False

    def read_artifact(artifact_id):
        nonlocal parent_verified
        if managed_parent:
            require(parent_verified or artifact_id == parent_id, "A4_A1_REVIEW_ARTIFACT_ID")
            # Source validates each nested artifact before reading it.
            raw = read_managed_artifact(artifact_id)
            if artifact_id == parent_id:
                require(digest(raw) == parent_sha, "A4_A1_REVIEW_ARTIFACT_HASH")
                parent_verified = True
            return raw
        with tempfile.TemporaryDirectory(prefix="a4-a1-review-proof-") as temp:
            archive = Path(temp) / "completion.zip"
            client.archive(artifact_id, archive, MAX_CONTROL)
            return archive.read_bytes()

    review = reconciliation.reviewed_continuation(
        drive, gh, source_control, bootstrap, control["source_session"],
        lambda: source_done, read_artifact=read_artifact)
    require(cutoff < timestamp(review["expires_at"]), "A4_A1_REVIEW_EXPIRED")
    return review


def current_partition(tickers, review, session):
    require(isinstance(tickers, list) and all(isinstance(t, str) for t in tickers),
            "A4_A1_REVIEW_ROSTER")
    roster = set(tickers)
    require(len(tickers) == len(roster) == COHORT_SIZE + len(BENCHMARKS)
            and set(BENCHMARKS) <= roster, "A4_A1_REVIEW_ROSTER")
    if review is None:
        return roster, set()
    require(isinstance(review, dict) and review.get("target_session") == session
            and isinstance(review.get("nontrading"), dict), "A4_A1_REVIEW_BINDING")
    nontrading = set(review["nontrading"])
    require(len(nontrading) == 2 and nontrading <= roster - set(BENCHMARKS)
            and all(isinstance(review["nontrading"][t], dict)
                    and review["nontrading"][t].get("session") == session
                    and review["nontrading"][t].get("closing_bar", False) is None
                    for t in nontrading)
            and all(isinstance(review.get(k), str) and SHA.fullmatch(review[k])
                    for k in ("completion_sha256", "target_lifecycle_sha256")),
            "A4_A1_REVIEW_ROSTER")
    return roster - nontrading, nontrading


def verify_reviewed_group_values(drive, original, source, bundle, current, observed):
    """Re-use the bounded Source archive verifier and bind the projected close row."""
    import gzip
    import io
    from tools import alpaca_sip_managed_refresh as managed
    from tools import reconcile_a1_managed_close as reconciliation

    folder = original["private_data_folder_id"]
    drive.check(folder, drive.root_id)
    groups = source["receipts"]
    recovered = "same_session_recovery" in original
    require(isinstance(groups, list) and 1 <= len(groups) <= len(observed)
            and (recovered or source.get("reused") == []) and type(source.get("rows")) is int
            and source["rows"] == 2 * len(observed), "A4_A1_REVIEW_GROUPS")
    refs = []
    for group in groups:
        require(isinstance(group, dict) and isinstance(group.get("objects"), list)
                and len(group["objects"]) == 3
                and (recovered or timestamp(current["source_run_created_at"])
                     <= timestamp(group["collection_started_at"])
                     <= timestamp(group["collection_finished_at"]) <= timestamp(source["completed_at"])),
                "A4_A1_REVIEW_GROUP_CLOCK")
        refs.append(group["objects"][1])
    pins = {ref["sha256"] for ref in refs}
    require(len(pins) == len(refs), "A4_A1_REVIEW_GROUPS")
    normalized = {}

    def read(ref):
        raw = managed.private_bytes(drive, folder, ref, 2_000_000)
        if ref["sha256"] in pins:
            normalized[ref["sha256"]] = raw
        return raw

    if recovered:
        # The Source verifier replayed both origins, including their independent
        # producer clocks. Read the pinned normalization for the price projection.
        require(current.get("recovery_terminal") == source, "A4_A1_RECOVERY_BINDING")
        require(sum(managed.reference(ref, 2_000_000)["bytes"] for ref in refs) <= 32_000_000,
                "A4_A1_REVIEW_GROUP_SIZE")
        for ref in refs:
            read(ref)
    else:
        baseline = current["source_review"]["baseline_session"]
        require(reconciliation.replay_groups(source, original, read, baseline_session=baseline) == 2 * len(observed)
                and set(normalized) == pins, "A4_A1_REVIEW_GROUPS")
    values = {}
    for ref in refs:
        with gzip.GzipFile(fileobj=io.BytesIO(normalized[ref["sha256"]])) as stream:
            body = stream.read(2_000_001)
        require(len(body) <= 2_000_000, "A4_A1_REVIEW_GROUP_SIZE")
        for line in body.splitlines():
            row = decode(line)
            key = (row["ticker"], row["adjustment"])
            require(row["date"] == source["session"] and row["currency"] == "USD"
                    and key not in values, "A4_A1_REVIEW_GROUP_GRID")
            values[key] = row
    require(set(values) == {(ticker, basis) for ticker in observed for basis in ("raw", "split")},
            "A4_A1_REVIEW_GROUP_GRID")
    require(all(bundle["prices"][ticker][field][-1] == float(values[ticker, basis][name])
                for ticker in observed for field, basis, name in
                (("close", "split", "close"), ("raw_close", "raw", "close"), ("volume", "raw", "volume"))),
            "A4_A1_REVIEW_GROUP_PRICE_MISMATCH")


def verify_source_completion(client, run, control, source_control_sha, nontrading_count=0, *,
                             recovery_binding=None):
    """Read the hosted managed job proof for the exact independently pinned checkpoint."""
    jobs = monitor.forward_a1_jobs(client, run, {"managed_refresh": "Managed A1 private OHLCV refresh"})
    listing = client.json(f"/actions/runs/{run['id']}/artifacts?per_page=100")
    artifacts = listing["artifacts"]
    require(isinstance(artifacts, list) and listing["total_count"] == len(artifacts) <= 100,
            "A4_A1_SOURCE_ARTIFACT")
    matches = [a for a in artifacts if a.get("name") == f"a1-managed-ohlcv-{run['id']}"]
    require(len(matches) == 1, "A4_A1_SOURCE_ARTIFACT")
    artifact = matches[0]
    with tempfile.TemporaryDirectory(prefix="a4-a1-managed-proof-") as temp:
        archive = Path(temp) / "managed.zip"
        try:
            monitor.verified_artifact(client, run, artifact, MAX_MANAGED_ARCHIVE,
                                      timestamp(control["created_at"]), True, archive)
            require(archive.stat().st_size == artifact["size_in_bytes"], "A4_A1_SOURCE_ARTIFACT")
            data, _ = monitor.read_members(archive, {"result": "managed_result.json",
                                                    "meter": "managed_meter.json"}, MAX_CONTROL)
        except (BadZipFile, ValueError):
            raise ValueError("A4_A1_SOURCE_ARTIFACT") from None
    managed = monitor.forward_a1_context(dict(run=run, jobs=jobs, data=data,
        artifact_hash_verified=True), control["source_session"])["managed_generation"]
    coverage = data.get("result", {}).get("session_coverage", {})
    result = data["result"]
    require(("same_session_recovery" not in result if recovery_binding is None
             else result.get("same_session_recovery") == recovery_binding), "A4_A1_RECOVERY_BINDING")
    required_count = COHORT_SIZE + len(BENCHMARKS)
    require(type(nontrading_count) is int and nontrading_count in (0, 2)
            and type(coverage.get("official_nontrading", 0)) is int
            and coverage.get("official_nontrading", 0) == nontrading_count,
            "A4_A1_SOURCE_INCOMPLETE")
    require(managed["status"] == "MANAGED_CHECKPOINT_REPORTED_FOR_SESSION"
            and managed["checkpoint_sha256"] == control["checkpoint"]["sha256"]
            and data["meter"].get("managed_control_sha256") == source_control_sha
            and all(type(coverage.get(k)) is int and coverage[k] == expected
                    for k, expected in (("execution_scoped", required_count), ("current", required_count - nontrading_count),
                                        ("held", 0), ("pending", 0))), "A4_A1_SOURCE_INCOMPLETE")
    return artifact


def read_current_control(drive, scope, inputs, cutoff):
    require(drive.root_id == scope["root_folder"]
            and digest(drive.owner.encode()) == scope["owner_sha256"], "A4_A1_OWNER")
    drive.check(scope["analysis_folder"], drive.root_id)
    drive.check(inputs["a1_price_control_file_id"], scope["analysis_folder"], folder=False)
    raw = drive.read(inputs["a1_price_control_file_id"], MAX_CONTROL)
    require(0 < len(raw) <= MAX_CONTROL and digest(raw) == inputs["a1_price_control_sha256"],
            "A4_A1_CONTROL_HASH")
    control = decode(raw)
    keys = {"schema", "purpose", "created_at", "expires_at", "source_control", "bundle",
            "checkpoint", "source_run_id", "source_head_sha", "source_session"}
    require(isinstance(control, dict) and set(control) == keys
            and control["schema"] == CURRENT_CONTROL and control["purpose"] == "PRIVATE_RESEARCH_ONLY"
            and type(control["source_run_id"]) is int and control["source_run_id"] > 0
            and isinstance(control["source_head_sha"], str) and HEAD.fullmatch(control["source_head_sha"])
            and isinstance(control["source_session"], str)
            and re.fullmatch(r"\d{4}-\d{2}-\d{2}", control["source_session"]), "A4_A1_CONTROL")
    created, expiry = timestamp(control["created_at"]), timestamp(control["expires_at"])
    require(created <= cutoff < expiry and 0 < (expiry-created).total_seconds() <= 3600,
            "A4_A1_CONTROL_CLOCK")
    original = read_ref(drive, scope["analysis_folder"], control["source_control"], MAX_CONTROL)
    source_control = decode(original)
    require(isinstance(source_control, dict)
            and source_control.get("schema") == "a1-managed-sip-maintenance-v1"
            and source_control.get("repository") == REPOSITORY
            and source_control.get("private_root_folder_id") == drive.root_id
            and source_control.get("owner_sha256") == scope["owner_sha256"]
            and source_control.get("private_noncommercial") is True
            and source_control.get("supplier_rights_verified") is True
            and isinstance(source_control.get("rights_ref"), dict)
            and isinstance(source_control["rights_ref"].get("sha256"), str)
            and SHA.fullmatch(source_control["rights_ref"]["sha256"])
            and source_control.get("source_admission") is False, "A4_A1_SOURCE_CONTROL")
    tickers = source_control.get("execution_tickers")
    require(isinstance(tickers, list) and all(isinstance(t, str) for t in tickers)
            and tickers == sorted(set(tickers)) and len(tickers) == COHORT_SIZE + len(BENCHMARKS)
            and set(BENCHMARKS) <= set(tickers), "A4_A1_SOURCE_CONTROL")
    journal = source_control.get("journal_folder_id")
    require(isinstance(journal, str) and DRIVE_ID.fullmatch(journal)
            and journal != scope["analysis_folder"], "A4_A1_SOURCE_CONTROL")
    require(timestamp(source_control["not_before"]) <= created
            and cutoff < timestamp(source_control["expires_at"]), "A4_A1_CONTROL_CLOCK")
    drive.check(journal, drive.root_id)
    # Select only the journal bound by the original completed Source control.
    # Root, owner and output folder remain those of the existing A4 scope.
    selected = dict(scope, source_journal=journal, bundle=control["bundle"], checkpoint=control["checkpoint"])
    # Manual controls pin their own complete source, independent of scheduled recovery.
    selected.pop("reconciled_close", None)
    return selected, control, source_control


def consume_current(drive, scope, inputs, client, *, cutoff, run_id, attempt, code_sha, clock=None,
                    progress=None):
    require(attempt == "1" and code_sha == inputs["expected_price_head"], "A4_A1_HEAD")
    selected, control, original = read_current_control(drive, scope, inputs, cutoff)
    require(rotation.session_window(cutoff)[0][-1] == control["source_session"], "A4_A1_NOT_CURRENT")
    source_run = verify_current_observations(control, client, code_sha, run_id, cutoff)
    require(timestamp(original["not_before"]) <= timestamp(source_run["created_at"]),
            "A4_A1_RUN_CLOCK")
    # The Source approval excludes only its GitHub comment locator. The
    # independent Drive reference above still checks the entire original file.
    source_control_sha = digest(encoded({k: v for k, v in original.items() if k != "approval_reference"}))
    recovery_terminal = None
    if "same_session_recovery" in original:
        recovery_terminal = decode(read_ref(drive, selected["source_journal"], control["checkpoint"], 1_000_000))
        require(isinstance(recovery_terminal, dict) and recovery_terminal.get("state") == "COMPLETE"
                and recovery_terminal.get("session") == control["source_session"]
                and recovery_terminal.get("run_id") == source_run["id"]
                and recovery_terminal.get("source_sha") == source_run["head_sha"]
                and recovery_terminal.get("control_sha256") == source_control_sha,
                "A4_A1_RECOVERY_BINDING")
        recovery_binding = recovery_terminal.get("same_session_recovery")
        require(isinstance(recovery_binding, dict) and recovery_binding, "A4_A1_RECOVERY_BINDING")
        terminal_review = recovery_terminal.get("reviewed_close_continuation")
        require(isinstance(terminal_review, dict), "A4_A1_REVIEW_BINDING")
        _, nontrading = current_partition(original["execution_tickers"], terminal_review,
                                          control["source_session"])
        artifact = verify_source_completion(client, source_run, control, source_control_sha, len(nontrading),
                                            recovery_binding=recovery_binding)
    review = verify_reviewed_current(drive, original, source_run, control, client, cutoff, source_control_sha,
                                     recovery_terminal=recovery_terminal)
    if recovery_terminal is None:
        _, nontrading = current_partition(original["execution_tickers"], review, control["source_session"])
        artifact = verify_source_completion(client, source_run, control, source_control_sha, len(nontrading))
    clock = clock or (lambda: datetime.now(timezone.utc))

    def before_publish():
        now = clock()
        reread = read_current_control(drive, scope, inputs, now)
        require(reread == (selected, control, original), "A4_A1_CONTROL_HASH")
        checked = verify_current_observations(control, client, code_sha, run_id, now)
        require(all(checked[k] == source_run[k] for k in ("created_at", "updated_at")),
                "A4_A1_RUN_CLOCK")
        now = clock()
        require(cutoff <= now < min(timestamp(control["expires_at"]), timestamp(original["expires_at"])),
                "A4_A1_CONTROL_CLOCK")
        require(rotation.session_window(now)[0][-1] == control["source_session"], "A4_A1_NOT_CURRENT")
        if recovery_terminal is not None:
            checked_artifact = verify_source_completion(client, checked, control, source_control_sha, len(nontrading),
                                                        recovery_binding=recovery_binding)
            require(checked_artifact == artifact, "A4_A1_RECOVERY_BINDING")
        if review is not None:
            require(verify_reviewed_current(drive, original, checked, control, client, now,
                                            source_control_sha, recovery_terminal=recovery_terminal) == review,
                    "A4_A1_REVIEW_CHANGED")
            now = clock()
            require(cutoff <= now < min(timestamp(control["expires_at"]), timestamp(original["expires_at"]),
                                        timestamp(review["expires_at"]))
                    and rotation.session_window(now)[0][-1] == control["source_session"],
                    "A4_A1_REVIEW_CLOCK")

    current = dict(source_run_id=control["source_run_id"], source_head_sha=control["source_head_sha"],
        source_session=control["source_session"], source_control_sha256=source_control_sha,
        source_tickers=original["execution_tickers"], control_sha256=inputs["a1_price_control_sha256"],
        control_created_at=control["created_at"], source_run_created_at=source_run["created_at"],
        source_run_updated_at=source_run["updated_at"], source_rights_sha256=original["rights_ref"]["sha256"],
        source_control_file_sha256=control["source_control"]["sha256"],
        source_managed_artifact_sha256=artifact["digest"].removeprefix("sha256:"),
        source_managed_artifact_created_at=artifact["created_at"], source_run_attempt=source_run["run_attempt"])
    if review is not None:
        current.update(source_review=review, source_original=original)
    if recovery_terminal is not None:
        current["recovery_terminal"] = recovery_terminal
    return run(drive, selected, control["bundle"]["sha256"], cutoff=cutoff, run_id=run_id,
               attempt=attempt, code_sha=code_sha, verify_lag=True, current=current,
               before_publish=before_publish, progress=progress)


def read_ref(drive, parent, ref, limit):
    require(isinstance(ref, dict) and set(ref) == {"file_id", "sha256", "bytes"}
            and isinstance(ref["sha256"], str) and SHA.fullmatch(ref["sha256"])
            and type(ref["bytes"]) is int and 0 < ref["bytes"] <= limit, "A4_A1_REFERENCE")
    drive.check(ref["file_id"], parent, folder=False)
    raw = drive.read(ref["file_id"], ref["bytes"])
    require(len(raw) == ref["bytes"] and digest(raw) == ref["sha256"], "A4_A1_HASH")
    return raw


def frames(bundle):
    schema = bundle.get("schema")
    require(schema in (PRICE_BUNDLE, BREADTH_BUNDLE) and bundle.get("price_basis") == BASIS,
            "A4_A1_BASIS")
    benchmarks = set(BENCHMARKS) if schema == PRICE_BUNDLE else set()
    days, prices = bundle["sessions"], bundle["prices"]
    require(isinstance(days, list) and len(days) == HISTORY and days == sorted(set(days))
            and isinstance(prices, dict) and set(BENCHMARKS).intersection(prices) == benchmarks
            and len(prices) == COHORT_SIZE + len(benchmarks), "A4_A1_COHORT_OR_SESSIONS")
    for ticker, columns in prices.items():
        require(re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,14}", ticker)
                and set(columns) == {"close", "raw_close", "volume"}, "A4_A1_COLUMNS")
        for key, vals in columns.items():
            require(isinstance(vals, list) and len(vals) == HISTORY, "A4_A1_BAR_COUNT")
            require(all(v is None or (type(v) in (float, int) and math.isfinite(v)
                and (v >= 0 if key == "volume" else v > 0)) for v in vals), "A4_A1_BAR")
            if schema == BREADTH_BUNDLE:
                require(vals[-1] is not None, "A4_A1_BREADTH_LATEST_MISSING")
    index = pd.DatetimeIndex(days)
    require(list(index.strftime("%Y-%m-%d")) == days, "A4_A1_DATE_FORMAT")
    return {key: pd.DataFrame({s: cols[key] for s, cols in prices.items()}, index=index, dtype=float)
            for key in ("close", "raw_close", "volume")}


def benchmark_report(close, calendar):
    expected = calendar[-1]
    positions = {day: pos for pos, day in enumerate(calendar)}
    latest = {ticker: close[ticker].last_valid_index() for ticker in BENCHMARKS}
    lag = {ticker: None if day is None else positions[expected] - positions[day]
           for ticker, day in latest.items()}
    lagging = [ticker for ticker, day in latest.items()
               if day is not None and all(other is not None for other in latest.values())
               and day < max(latest.values())]
    common_dates = close.dropna().index
    common = common_dates[-1] if len(common_dates) else None
    status = ("NO_COMMON_SESSION" if common is None else "ONE_SIDE_DELAYED" if lagging
              else "CURRENT_COMMON_SESSION" if common == expected else "DELAYED_COMMON_SESSION")
    rs = {str(period): None for period in rotation.WINDOWS}
    window = ()
    if common is not None:
        end = positions[common] + 1
        window = tuple(d.date().isoformat() for d in calendar[max(0, end - rotation.POINTS):end])
        matched = {ticker: rotation.exact_closes(zip(close.index.strftime("%Y-%m-%d"), close[ticker]),
                    window[-(max(rotation.WINDOWS) + 1):])[0] for ticker in BENCHMARKS}
        if all(v is not None and len(v) > max(rotation.WINDOWS) for v in matched.values()):
            rs = rotation.relative(matched["QQQ"], matched["SPY"])
    show = lambda day: None if day is None else day.date().isoformat()
    return dict(status=status, expected_session=show(expected), common_session=show(common),
                latest_session_by_symbol={k: show(v) for k, v in latest.items()},
                lag_sessions=lag, lagging_symbols=lagging, relative_strength_qqq_vs_spy=rs,
                relative_strength_window_status="COMPLETE" if all(v is not None for v in rs.values()) else "WINDOW_GAP",
                common_sessions_in_window=len(set(window) & set(common_dates.strftime("%Y-%m-%d"))))


def read_reconciled_report(drive, scope, bundle, source, cutoff, verify_lag):
    """Consume an owner-pinned research projection and the accepted A1 reconciliation."""
    from io import BytesIO
    from zipfile import BadZipFile, ZipFile
    from tools import reconcile_a1_managed_close as reconciliation

    spec = scope["reconciled_close"]
    folder = spec["evidence_folder"]
    drive.check(folder, drive.root_id)
    evidence = decode(read_ref(drive, folder, spec["completion"], MAX_CONTROL))
    audit = decode(read_ref(drive, folder, spec["lifecycle"], MAX_CONTROL))
    cp_hash = scope["checkpoint"]["sha256"]
    final_hash = spec["completion"]["sha256"]
    aid = spec["artifact_id"]
    require(type(aid) is int and aid > 0, "A4_A1_COMPLETION_ARTIFACT")
    meta = reconciliation.gh_json(f"{reconciliation.REPO}/actions/artifacts/{aid}")
    origin = meta["workflow_run"]
    rid = origin["id"]
    require(type(rid) is int and rid > 0, "A4_A1_COMPLETION_ARTIFACT")
    run_meta = reconciliation.gh_json(f"{reconciliation.REPO}/actions/runs/{rid}")
    require(meta["id"] == aid and meta["expired"] is False
            and 0 < meta["size_in_bytes"] <= MAX_CONTROL
            and meta["name"] == f"a1-close-reconciliation-{rid}-1"
            and run_meta["id"] == rid and run_meta["head_branch"] == "master"
            and run_meta["repository"]["full_name"] == REPOSITORY
            and run_meta["head_repository"]["full_name"] == REPOSITORY
            and run_meta["path"] == reconciliation.WORKFLOW and run_meta["event"] == "workflow_dispatch"
            and run_meta["run_attempt"] == 1 and run_meta["status"] == "completed"
            and run_meta["conclusion"] == "success" and origin["head_sha"] == run_meta["head_sha"] == evidence["code_sha"],
            "A4_A1_COMPLETION_RUN")
    archive = reconciliation.fetch_artifact(aid)
    require(len(archive) == meta["size_in_bytes"] and meta["digest"] == "sha256:" + digest(archive),
            "A4_A1_COMPLETION_ARTIFACT")
    try:
        with ZipFile(BytesIO(archive)) as z:
            require(z.namelist() == ["receipt.json"] and z.infolist()[0].file_size <= MAX_CONTROL,
                    "A4_A1_COMPLETION_ARTIFACT")
            hosted = decode(z.read("receipt.json"))
    except BadZipFile:
        raise ValueError("A4_A1_COMPLETION_ARTIFACT") from None
    require(hosted == dict(evidence, completion_sha256=final_hash, receiving_run_id=rid,
                           private_readback_verified=True), "A4_A1_COMPLETION_READBACK")
    day = source["session"]
    require(evidence["schema"] == "a1-managed-close-completion-v1"
            and evidence["status"] == "COMPLETE_RESEARCH_ONLY"
            and all(evidence[k] is False for k in ("source_admission", "pit_verified", "economic_authority"))
            and evidence["original_state"] == source["state"] == "BLOCKED"
            and source["schema"] == "a1-managed-run-checkpoint-v1"
            and evidence["session"] == day and evidence["original_head_sha"] == source["source_sha"]
            and evidence["original_run_id"] == source["run_id"]
            and evidence["original_checkpoint_sha256"] == cp_hash
            and evidence["original_reservation_sha256"] == source["parent_sha256"]
            and evidence["lifecycle_audit_sha256"] == spec["lifecycle"]["sha256"]
            and bundle["schema"] == "r1000-private-reconciled-price-replay-input-v1"
            and bundle["source_close_completion_sha256"] == final_hash
            and bundle["original_state"] == "BLOCKED" and bundle["source_admission"] is False
            and bundle["historical_pit_certified"] is False,
            "A4_A1_COMPLETION_BINDING")
    require(cutoff.utcoffset() is not None and
            timestamp(source["completed_at"]) <= timestamp(bundle["observed_as_of"]) <= cutoff
            and timestamp(source["completed_at"]) <= timestamp(meta["created_at"]) <= timestamp(run_meta["updated_at"]) <= cutoff,
            "A4_A1_COMPLETION_CLOCK")
    roster = set(bundle["prices"])
    held = set(reconciliation.verify_lifecycle(
        audit, {"session": day, "terminal": scope["checkpoint"],
                "reservation": {"sha256": source["parent_sha256"]},
                "original_artifact_sha256": evidence["original_meter_artifact_sha256"]},
        source, roster, {"usage": evidence["original_usage"]}))
    observed = set(source["coverage_updates"])
    require(sorted(held) == evidence["official_nontrading_symbols"]
            and len(roster) == evidence["roster_count"] == COHORT_SIZE + len(BENCHMARKS)
            and len(held) == evidence["official_nontrading_count"]
            and len(observed) == evidence["observed_close_count"]
            and 2 * len(observed) == evidence["rows"] == source["rows"]
            and len(source["receipts"]) == evidence["original_groups"]
            and isinstance(bundle["sessions"], list) and len(bundle["sessions"]) == HISTORY
            and bundle["sessions"][-1] == day, "A4_A1_COMPLETION_COVERAGE")
    projection = dict(bundle, schema=PRICE_BUNDLE, a1_checkpoint_sha256=cp_hash, readback_sha256=final_hash)
    data = frames(projection)
    require(all(set(frame.columns[frame.iloc[-1].notna()]) == observed for frame in data.values()),
            "A4_A1_COMPLETION_CLOSE_GRID")
    report = price_report(projection, source, cutoff, data, verify_lag)
    report.update(reconciliation_sha256=final_hash, reconciliation_run_id=rid,
                  source_state=source["state"], official_nontrading_count=len(held),
                  native_risk_admitted=False, historical_pit_certified=False, economic_authority=False)
    return report


def evaluate(bundle, source, cutoff, *, verify_lag=False, nontrading=()):
    require(cutoff.utcoffset() is not None, "A4_A1_CUTOFF")
    data = frames(bundle)
    close = data["close"]
    source_day = close.index[-1]
    cutoff = cutoff.astimezone(timezone.utc)
    held = set(nontrading)
    observed = set(close.columns) - held
    if held:
        require(held <= set(close.columns) - set(BENCHMARKS)
                and all(set(frame.columns[frame.iloc[-1].notna()]) == observed for frame in data.values()),
                "A4_A1_CURRENT_CLOSE_GRID")
    available = datetime.fromisoformat(source["completed_at"].replace("Z", "+00:00"))
    require(available.utcoffset() is not None and available <= cutoff and source["state"] == "COMPLETE"
            and source["session"] == source_day.date().isoformat()
            and source["run_id"] == bundle["a1_run_id"]
            and source["coverage_updates"] == dict.fromkeys(observed, source["session"]),
            "A4_A1_CHECKPOINT_SCOPE")
    return price_report(bundle, source, cutoff, data, verify_lag)


def price_report(bundle, source, cutoff, data, verify_lag):
    close = data["close"]
    source_day = close.index[-1]
    settled, _ = rotation.session_window(cutoff)
    schedule = mcal.get_calendar("NYSE").schedule(start_date=close.index[0], end_date=settled[-1])
    calendar = pd.DatetimeIndex(schedule.index)
    require(len(calendar) >= HISTORY and calendar[calendar <= source_day].equals(close.index),
            "A4_A1_NYSE_SESSIONS")
    equities = sorted(set(close.columns) - set(BENCHMARKS))
    contract = decode(native.DEFAULT_CONTRACT.read_bytes())
    minimum_symbols = contract["history"]["minimum_breadth_symbols"]
    values, counts = native.compute_universe_components(
        close[equities], data["volume"][equities], minimum_symbols, data["raw_close"][equities])
    values_at_close = {name: None if pd.isna(values[name].iloc[-1]) else float(values[name].iloc[-1])
                       for name in BREADTH}
    breadth = dict(status="CURRENT" if source_day == calendar[-1] else "DELAYED",
                   as_of_session=source["session"], cohort_size=len(equities), values=values_at_close,
                   valid_symbols={name: int(counts[name].iloc[-1]) for name in BREADTH})
    report = dict(schema="a4-a1-price-report-v1", purpose="PRIVATE_RESEARCH_ONLY",
                  a1_run_id=source["run_id"], a1_checkpoint_sha256=bundle["a1_checkpoint_sha256"],
                  verified_source_readback_sha256=bundle["readback_sha256"], cutoff=cutoff.isoformat(),
                  price_basis=BASIS, breadth=breadth)
    if bundle["schema"] == BREADTH_BUNDLE:
        breadth.update(expected_session=calendar[-1].date().isoformat(),
                       lag_sessions=len(calendar) - 1 - calendar.get_loc(source_day),
                       coverage_ready=all(count >= minimum_symbols for count in breadth["valid_symbols"].values()))
        return dict(report, schema="a4-a1-breadth-report-v1", benchmark=None,
                    native_risk_admitted=False, historical_pit_certified=False)
    pair = benchmark_report(close[list(BENCHMARKS)], calendar)
    report["benchmark"] = pair
    if verify_lag:
        require(pair["common_session"] == source["session"]
                and pair["latest_session_by_symbol"] == dict.fromkeys(BENCHMARKS, source["session"]),
                "A4_A1_LAG_FIXTURE_NEEDS_COMMON_CLOSE")
        fixture = close[list(BENCHMARKS)].copy()
        fixture.loc[source_day, "QQQ"] = float("nan")
        observed = benchmark_report(fixture, calendar)
        require(observed["status"] == "ONE_SIDE_DELAYED" and observed["lagging_symbols"] == ["QQQ"]
                and observed["common_session"] == close.index[-2].date().isoformat()
                and observed["lag_sessions"]["QQQ"] == observed["lag_sessions"]["SPY"] + 1
                and all(value is not None for value in observed["relative_strength_qqq_vs_spy"].values()),
                "A4_A1_LAG_VERIFICATION")
        report["isolated_lag_check"] = {k: observed[k] for k in
            ("status", "expected_session", "common_session", "lagging_symbols", "lag_sessions")}
    return report


def run(drive, scope, pin, *, cutoff, run_id, attempt, code_sha, verify_lag=False,
        current=None, before_publish=None, progress=None):
    require(SHA.fullmatch(pin) and scope["bundle"]["sha256"] == pin, "A4_A1_BUNDLE_PIN")
    require(digest(drive.owner.encode()) == scope["owner_sha256"], "A4_A1_OWNER")
    require(scope["analysis_folder"] != scope["source_journal"], "A4_A1_FOLDER_SCOPE")
    drive.check(scope["analysis_folder"], drive.root_id)
    drive.check(scope["source_journal"], drive.root_id)
    bundle = decode(read_ref(drive, scope["analysis_folder"], scope["bundle"], MAX_BUNDLE))
    source = decode(read_ref(drive, scope["source_journal"], scope["checkpoint"], 1_000_000))
    review = current.get("source_review") if current is not None else None
    observed, nontrading = set(), set()
    if current is not None:
        observed, nontrading = current_partition(current["source_tickers"], review, current["source_session"])
        require(set(bundle["prices"]) == observed | nontrading
                and (source.get("reviewed_close_continuation") == review if review is not None
                     else "reviewed_close_continuation" not in source), "A4_A1_REVIEW_BINDING")
    if "reconciled_close" in scope:
        require(current is None, "A4_A1_RECONCILED_SCHEDULED_ONLY")
        report = read_reconciled_report(drive, scope, bundle, source, cutoff, verify_lag)
    else:
        require(bundle["a1_checkpoint_sha256"] == scope["checkpoint"]["sha256"], "A4_A1_CHECKPOINT_PIN")
        report = evaluate(bundle, source, cutoff, verify_lag=verify_lag, nontrading=nontrading)
    if current is not None:
        require(before_publish is not None
                and source.get("schema") == "a1-managed-run-checkpoint-v1"
                and source.get("control_sha256") == current["source_control_sha256"]
                and source.get("source_sha") == current["source_head_sha"]
                and source.get("run_id") == current["source_run_id"]
                and source.get("session") == current["source_session"]
                and source.get("held") == {}
                and set(source["coverage_updates"]) == observed
                and (source == current.get("recovery_terminal") if "same_session_recovery" in source
                     else "recovery_terminal" not in current)
                and timestamp(current["source_run_created_at"]) <= timestamp(source["completed_at"])
                <= timestamp(current["source_managed_artifact_created_at"]),
                "A4_A1_RUN_BINDING")
        pair = report.get("benchmark")
        minimum = decode(native.DEFAULT_CONTRACT.read_bytes())["history"]["minimum_breadth_symbols"]
        require(all((values[-1] is None) == (ticker in nontrading)
                    for ticker, bars in bundle["prices"].items() for values in bars.values()),
                "A4_A1_CURRENT_CLOSE_GRID")
        if review is not None:
            verify_reviewed_group_values(drive, current["source_original"], source, bundle, current, observed)
        require(bundle["schema"] == PRICE_BUNDLE and report["breadth"]["status"] == "CURRENT"
                and all(count >= minimum for count in report["breadth"]["valid_symbols"].values())
                and all(value is not None for value in report["breadth"]["values"].values())
                and pair is not None and pair["status"] == "CURRENT_COMMON_SESSION"
                and pair["relative_strength_window_status"] == "COMPLETE", "A4_A1_NOT_CURRENT")
        lineage = {k: current[k] for k in ("source_control_sha256", "source_control_file_sha256",
            "source_managed_artifact_sha256", "source_rights_sha256", "source_run_attempt",
            "source_managed_artifact_created_at", "source_run_updated_at", "control_created_at")}
        lineage["source_checkpoint_completed_at"] = source["completed_at"]
        if review is not None:
            lineage.update(source_reviewed_completion_sha256=review["completion_sha256"],
                           source_reviewed_lifecycle_sha256=review["target_lifecycle_sha256"],
                           source_reviewed_nontrading_count=len(nontrading))
        if "recovery_terminal" in current:
            lineage["source_same_session_recovery_sha256"] = digest(encoded(source["same_session_recovery"]))
        report.update(lineage, current_control_sha256=current["control_sha256"], source_code_sha=current["source_head_sha"],
            source_admission=False, native_risk_admitted=False, historical_pit_certified=False,
            formal_er_approved=False, a5_approved=False, provider_requests=0)
    report.update(bundle_sha256=pin, run_id=run_id, attempt=attempt, code_sha=code_sha)
    raw = encoded(report)
    if before_publish is not None:
        require(decode(read_ref(drive, scope["analysis_folder"], scope["bundle"], MAX_BUNDLE)) == bundle
                and decode(read_ref(drive, scope["source_journal"], scope["checkpoint"], 1_000_000)) == source,
                "A4_A1_HASH")
        before_publish()
    if progress is not None:
        progress("REPORT_WRITE_STARTED", digest(raw))
    ref = capture.persist_object(drive, scope["analysis_folder"], raw, ".json")
    require(read_ref(drive, scope["analysis_folder"], ref, 256_000) == raw, "A4_A1_REPORT_READBACK")
    if progress is not None:
        progress("REPORT_READBACK_VERIFIED", digest(raw))
    receipt = dict(status="PRIVATE_REPORT_READBACK_VERIFIED", run_id=run_id, attempt=attempt,
                code_sha=code_sha, report_sha256=ref["sha256"], bundle_sha256=pin,
                source_checkpoint_sha256=scope["checkpoint"]["sha256"],
                breadth_symbols=report["breadth"]["valid_symbols"], breadth_status=report["breadth"]["status"],
                breadth_session=report["breadth"]["as_of_session"])
    if "reconciliation_sha256" in report:
        receipt.update(reconciliation_sha256=report["reconciliation_sha256"],
                       reconciliation_run_id=report["reconciliation_run_id"],
                       official_nontrading_count=report["official_nontrading_count"],
                       historical_pit_certified=False, native_risk_admitted=False, economic_authority=False)
    if current is not None:
        receipt.update(lineage, current_control_sha256=current["control_sha256"], source_run_id=current["source_run_id"],
            source_code_sha=current["source_head_sha"], current_price_consumer_ack=True,
            source_admission=False, native_risk_admitted=False, historical_pit_certified=False,
            formal_er_approved=False, a5_approved=False, provider_requests=0)
    pair = report["benchmark"]
    if pair is None:
        breadth = report["breadth"]
        return dict(receipt, schema="a4-a1-breadth-receipt-v1", price_basis=report["price_basis"],
                    expected_session=breadth["expected_session"], lag_sessions=breadth["lag_sessions"],
                    coverage_ready=breadth["coverage_ready"], benchmark=None)
    return dict(receipt, benchmark={key: pair[key] for key in (
                    "status", "expected_session", "common_session", "lag_sessions", "lagging_symbols",
                    "common_sessions_in_window", "relative_strength_window_status")},
                relative_strength_horizons=[int(key) for key, value in
                    pair["relative_strength_qqq_vs_spy"].items() if value is not None],
                isolated_lag_check=report.get("isolated_lag_check"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--verify-lag", action="store_true")
    args = parser.parse_args()
    public = dict(status="BLOCKED", phase="STARTED", current_price_consumer_ack=False)

    def progress(phase, sha):
        public.update(phase=phase, report_sha256=sha)
        args.receipt.write_bytes(encoded(public))

    try:
        # Revoke a retained success before any optional manual input is read.
        args.receipt.parent.mkdir(parents=True, exist_ok=True)
        args.receipt.write_bytes(encoded(public))
        inputs = manual_inputs(os.environ, os.environ.get("GITHUB_SHA"))
        if inputs is not None:
            actual_head = subprocess.run(["git", "rev-parse", "HEAD"], check=True,
                capture_output=True, text=True).stdout.strip()
            clean = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"],
                check=True, capture_output=True, text=True).stdout
            require(actual_head == inputs["expected_price_head"] and not clean, "A4_A1_HEAD")
        scope = decode(os.environ["A4_A1_PRICE_SCOPE"].encode())
        with tempfile.TemporaryDirectory(prefix="a4-a1-price-") as temp:
            drive = OwnerDrive(scope["root_folder"], temp)
            kwargs = dict(cutoff=datetime.now(timezone.utc), run_id=os.environ["GITHUB_RUN_ID"],
                          attempt=os.environ["GITHUB_RUN_ATTEMPT"], code_sha=os.environ["GITHUB_SHA"])
            if inputs is None:
                result = run(drive, scope, os.environ["A4_A1_PRICE_BUNDLE_SHA256"],
                             **kwargs, verify_lag=args.verify_lag)
            else:
                result = consume_current(drive, scope, inputs, monitor.GitHub(REPOSITORY, os.environ.get("GH_TOKEN")),
                                         **kwargs, progress=progress)
        args.receipt.write_bytes(encoded(result))
        print(encoded(result).decode().strip())
    except (ValueError, OSError, KeyError, TypeError, OverflowError, subprocess.SubprocessError) as exc:
        reason = str(exc)
        if not re.fullmatch(r"(A4_A1|DRIVE)_[A-Z_]+", reason):
            reason = "A4_A1_PRICE_VERIFICATION_BLOCKED"
        public["reason_code"] = reason
        try:
            args.receipt.write_bytes(encoded(public))
        except OSError:
            pass  # Preserve the earlier phase/hash after an uncertain publication.
        raise SystemExit(reason) from None


if __name__ == "__main__":
    main()
