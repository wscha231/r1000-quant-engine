#!/usr/bin/env python3
"""Detect the next missing NYSE paper session before expensive daily work.

Consume only a previously verified immutable-head selection receipt.  This
preflight never repairs paper state, chooses securities, approves a target,
executes orders, fetches prices, or grants catch-up authority.  A missing or
unverifiable remote head fails closed rather than accepting a cache date.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import stat
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

SCHEMA = "run287-paper-gap-preflight-v1"
SELECTION_SCHEMA = "run287-paper-immutable-head-selection-v1"
SELECTION_STATUS = "VERIFIED_LINEAR_IMMUTABLE_PAPER_HEAD_SELECTED"
SELECTION_KEYS = frozenset({
    "schema_version", "status", "heads_root", "immutable_head_count",
    "root_snapshot_hash", "terminal_snapshot_hash", "selected_snapshot_hash",
    "selected_head_dir", "selected_as_of_date", "chain_snapshot_hashes",
})
SHA256 = re.compile(r"[0-9a-f]{64}\Z")


def canonical_date(raw: object) -> date:
    if not isinstance(raw, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        raise ValueError("date_not_canonical")
    result = date.fromisoformat(raw)
    if result.isoformat() != raw:
        raise ValueError("date_not_canonical")
    return result


def verified_frontier(selection: object, remote_head: str) -> tuple[date, str, int]:
    """Validate the receipt structure; byte/lineage verification is upstream."""
    if not isinstance(selection, dict) or set(selection) != SELECTION_KEYS:
        raise ValueError("selection_schema_fields")
    if (selection["schema_version"] != SELECTION_SCHEMA
            or selection["status"] != SELECTION_STATUS):
        raise ValueError("selection_not_verified")
    count = selection["immutable_head_count"]
    chain = selection["chain_snapshot_hashes"]
    if (type(count) is not int or count <= 0 or not isinstance(chain, list)
            or len(chain) != count or any(not isinstance(h, str) or not SHA256.fullmatch(h) for h in chain)
            or len(set(chain)) != count):
        raise ValueError("head_chain_invalid")
    if (selection["root_snapshot_hash"] != chain[0]
            or selection["terminal_snapshot_hash"] != chain[-1]
            or selection["selected_snapshot_hash"] != chain[-1]
            or not isinstance(remote_head, str)
            or not SHA256.fullmatch(remote_head)
            or remote_head != chain[-1]):
        raise ValueError("remote_head_mismatch")
    if (not isinstance(selection["heads_root"], str)
            or not (selection["heads_root"].startswith("/")
                    or Path(selection["heads_root"]).is_absolute())
            or not isinstance(selection["selected_head_dir"], str)
            or selection["selected_head_dir"] != str(Path(selection["heads_root"]) / chain[-1])):
        raise ValueError("head_receipt_paths_invalid")
    return canonical_date(selection["selected_as_of_date"]), chain[-1], count


def assess(
    *,
    selection: object,
    remote_head: str,
    requested_session: str,
    completed_sessions: Iterable[str],
    durable_ready: bool,
) -> dict[str, Any]:
    if durable_ready is not True:
        raise ValueError("remote_readback_not_verified")
    prior, head, count = verified_frontier(selection, remote_head)
    requested = canonical_date(requested_session)
    sessions = [canonical_date(value) for value in completed_sessions]
    if sessions != sorted(set(sessions)):
        raise ValueError("NYSE_calendar_not_strictly_ordered")
    if requested < prior:
        status, missing, next_session = "BLOCKED_REQUEST_BEFORE_PAPER", [], None
    elif requested == prior:
        status, missing, next_session = "ALREADY_AT_REQUESTED_SESSION", [], None
    else:
        if not sessions or sessions[-1] != requested:
            raise ValueError("requested_session_not_completed_NYSE")
        if sessions[0] <= prior or any(s <= prior or s > requested for s in sessions):
            raise ValueError("NYSE_grid_outside_gap")
        missing = [s.isoformat() for s in sessions]
        next_session = missing[0]
        status = "READY_EXACT_SUCCESSOR" if len(missing) == 1 else "BLOCKED_SESSION_GAP"
    return {
        "schema_version": SCHEMA,
        "status": status,
        "paper_as_of": prior.isoformat(),
        "requested_session": requested.isoformat(),
        "next_missing_session": next_session,
        "missing_nyse_session_count": len(missing),
        "immutable_head_count": count,
        "verified_remote_terminal_sha256": head,
        "read_only": True,
        "paper_ledger_mutated": False,
        "actual_broker_consulted": False,
        "target_mutated": False,
        "trade_authorization_granted": False,
        "catchup_evidence_admitted": False,
        "owner_scope_attestation_verified": False,
    }


def nyse_sessions(prior_date: date, requested: date) -> list[str]:
    """Use the existing exchange calendar; weekends-only arithmetic is unsafe."""
    if requested <= prior_date:
        return []
    import pandas_market_calendars as mcal
    schedule = mcal.get_calendar("NYSE").schedule(
        start_date=(prior_date + timedelta(days=1)).isoformat(),
        end_date=requested.isoformat(),
    )
    return [day.strftime("%Y-%m-%d") for day in schedule.index]


def _check_epoch_paths(root: Path) -> None:
    """Reject aliases before the selector follows any archive entry."""
    def reject_alias(path: Path) -> None:
        attributes = path.lstat()
        if (stat.S_ISLNK(attributes.st_mode)
                or getattr(attributes, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError("epoch_path_redirect")

    if not root.is_absolute() or ".." in root.parts:
        raise ValueError("epoch_path_redirect")
    for parent in root.parents:
        reject_alias(parent)
    stack = [root]
    while stack:
        current = stack.pop()
        reject_alias(current)
        if current.is_dir():
            stack.extend(current.iterdir())


def _check_epoch_genesis(root: Path, start: date) -> None:
    """A rehashed continuation can have an empty parent but an old seed."""
    day = start.isoformat()
    identity = json.loads((root / "genesis_identity.json").read_bytes())
    if (identity.get("schema_version") != "run287-paper-genesis-identity-v1"
            or identity.get("seed_dates") != [day]
            or set(identity.get("portfolios", {})) != {"main", "concentrated"}):
        raise ValueError("epoch_genesis_identity_mismatch")
    for name in ("main", "concentrated"):
        raw = (root / "bootstrap" / (name + "_account.json")).read_bytes()
        account = json.loads(raw)
        if (identity["portfolios"][name]["bootstrap_account_sha256"] != hashlib.sha256(raw).hexdigest()
                or account.get("portfolio_kind") != name
                or account.get("as_of_date") != day or account.get("seed_as_of_date") != day):
            raise ValueError("epoch_genesis_account_mismatch")
        with (root / name / "equity_curve.csv").open(encoding="utf-8-sig", newline="") as stream:
            if [row["date"] for row in csv.DictReader(stream)] != [day]:
                raise ValueError("epoch_genesis_curve_mismatch")


def assess_epoch2(
    *,
    manifest: bytes,
    accepted_digest: str,
    frozen_terminal: str,
    restored_archive: Path,
    remote_head: str,
    durable_ready: bool,
    execution_approved_at: datetime,
    checked_at: datetime,
    requested_session: str,
) -> dict[str, Any]:
    """Check a restored epoch, never create one or authorize migration.

    The caller must obtain the digest, frozen terminal, execution approval clock
    and remote head independently from accepted evidence. Local bytes cannot
    establish those facts. This function has no effect on the legacy CLI.
    """
    import pandas_market_calendars as mcal
    from tools import run287_paper_ledger_integrity as integrity

    if durable_ready is not True:
        raise ValueError("remote_readback_not_verified")
    if (not isinstance(manifest, bytes) or not manifest or len(manifest) > 4096
            or hashlib.sha256(manifest).hexdigest() != accepted_digest):
        raise ValueError("epoch_manifest_digest")

    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("duplicate_epoch_field")
        return obj

    m = json.loads(manifest.decode("utf-8"), object_pairs_hook=unique)
    if not isinstance(m, dict) or set(m) != {
        "epoch", "genesis_session", "root_snapshot_hash", "frozen_terminal",
        "heads_root", "risk_heads_root", "epoch1_status", "schema_version",
        "execution_approved_at_utc",
    }:
        raise ValueError("epoch_manifest_fields")
    start = canonical_date(m["genesis_session"])
    requested = canonical_date(requested_session)
    if (m["schema_version"] != "run287-paper-epoch-boundary-v1"
            or m["epoch"] != "run287_paper_epoch2_" + start.strftime("%Y%m%d")
            or m["epoch1_status"] != "FROZEN_UNTRUSTED"
            or m["heads_root"] != "run287_daily_simulated_fill_ledger_epoch2_heads"
            or m["risk_heads_root"] != "run287_risk_outcome_epoch2_heads"
            or not isinstance(frozen_terminal, str) or not SHA256.fullmatch(frozen_terminal)
            or m["frozen_terminal"] != frozen_terminal
            or not isinstance(m["root_snapshot_hash"], str)
            or not SHA256.fullmatch(m["root_snapshot_hash"])):
        raise ValueError("epoch_binding_invalid")
    if requested < start or frozen_terminal in (m["root_snapshot_hash"], remote_head):
        raise ValueError("BLOCKED_OLD_EPOCH_REFERENCE")
    if any(not isinstance(t, datetime) or t.utcoffset() is None
           for t in (execution_approved_at, checked_at)):
        raise ValueError("epoch_clock_invalid")
    approval = execution_approved_at.astimezone(timezone.utc)
    check = checked_at.astimezone(timezone.utc)
    if m["execution_approved_at_utc"] != approval.isoformat():
        raise ValueError("epoch_approval_mismatch")
    if approval >= check or not approval.date() <= start <= requested <= check.date():
        raise ValueError("epoch_clock_invalid")
    schedule = mcal.get_calendar("NYSE").schedule(
        start_date=approval.date(), end_date=check.date()
    )
    completed = schedule.loc[(schedule.market_close > approval) & (schedule.market_close <= check)]
    days = [d.date() for d in completed.index]
    if not days or days[0] != start or requested not in days:
        raise ValueError("epoch_session_not_completed_or_wrong_genesis")

    heads = restored_archive / m["heads_root"]
    if not heads.is_dir() or not remote_head:
        raise ValueError("BLOCKED_EPOCH2_NOT_INITIALIZED")
    _check_epoch_paths(heads)
    selected = integrity.select_verified_immutable_paper_head(heads)
    prior, _, _ = verified_frontier(selected, remote_head)
    chain = selected["chain_snapshot_hashes"]
    if selected["root_snapshot_hash"] != m["root_snapshot_hash"] or frozen_terminal in chain:
        raise ValueError("BLOCKED_OLD_EPOCH_REFERENCE")
    # A later terminal can hide an earlier skipped session. Multiple verified
    # same-session extensions must not advance the calendar twice.
    observed: list[date] = []
    for snapshot in chain:
        verified = integrity.verify_integrity_manifest(heads / snapshot, require=True)
        if verified["snapshot_hash"] != snapshot:
            raise ValueError("epoch_head_changed")
        day = canonical_date(verified["as_of_date"])
        if not observed or day != observed[-1]:
            observed.append(day)
    if observed != days[:len(observed)] or observed[-1] != prior:
        raise ValueError("epoch_chain_calendar_mismatch")
    _check_epoch_genesis(heads / chain[0], start)
    result = assess(
        selection=selected, remote_head=remote_head, requested_session=requested_session,
        completed_sessions=[d.isoformat() for d in days if prior < d <= requested],
        durable_ready=durable_ready,
    )
    return {**result, "epoch": m["epoch"], "epoch_boundary_sha256": accepted_digest}


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, prefix=".paper_gap_", delete=False,
    ) as temp:
        name = temp.name
        json.dump(payload, temp, indent=2, sort_keys=True)
        temp.write("\n")
    os.replace(name, path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--requested-session", required=True)
    parser.add_argument("--remote-terminal-sha256", default="")
    parser.add_argument("--durable-ready", choices=("yes", "no"), default="no")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        selection = json.loads(args.selection.read_text(encoding="utf-8"))
        prior, _, _ = verified_frontier(selection, args.remote_terminal_sha256)
        requested = canonical_date(args.requested_session)
        result = assess(
            selection=selection,
            remote_head=args.remote_terminal_sha256,
            requested_session=args.requested_session,
            completed_sessions=nyse_sessions(prior, requested),
            durable_ready=args.durable_ready == "yes",
        )
    except (ValueError, TypeError, OSError, json.JSONDecodeError, ImportError):
        result = {
            "schema_version": SCHEMA,
            "status": "BLOCKED_UNVERIFIED_PAPER_FRONTIER_OR_CALENDAR",
            "paper_as_of": None,
            "requested_session": args.requested_session,
            "next_missing_session": None,
            "missing_nyse_session_count": None,
            "read_only": True,
            "paper_ledger_mutated": False,
            "target_mutated": False,
            "trade_authorization_granted": False,
        }
    write_json(args.output, result)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] in {
        "READY_EXACT_SUCCESSOR", "ALREADY_AT_REQUESTED_SESSION"
    } else 2


if __name__ == "__main__":
    raise SystemExit(main())
