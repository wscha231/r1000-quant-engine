#!/usr/bin/env python3
"""Read-only hold diagnostics for the existing long-history finalizer."""
from __future__ import annotations

from datetime import timedelta
import json
import os
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.long_history_lake import PREFIX, RcloneTransport, digest, encoded, exclusive, hybrid_clock, require, utc_now


ALFRED_KEYS = ("alfred/UNRATE", "alfred/PAYEMS", "alfred/CPIAUCSL")
HELD = ("BLOCKED", "STALE_RETAINED")


def read_pinned(transport, folder, sha):
    require(isinstance(sha,str) and re.fullmatch("[0-9a-f]{64}",sha), "alfred_hold_pin")
    raw = transport.read(f"{PREFIX}/{folder}/{sha}")
    require(digest(raw) == sha, "alfred_hold_remote_hash")
    return json.loads(raw)


def read_catalog(transport, sha, commit):
    catalog = read_pinned(transport, "catalogs", sha)
    require(catalog["generation"] == commit["generation"]
            and catalog["run_id"] == commit["run_id"]
            and catalog["eligible_for_selector"] is False, "alfred_hold_catalog_identity")
    return catalog


def failure_clock(entry, now):
    checked_at = hybrid_clock(entry["checked_at"])
    require(checked_at <= now, "alfred_hold_future_clock")
    return checked_at


def hold_for_finalization(transport, commit_sha, catalog_sha, source_sha, now):
    commit = read_pinned(transport, "commits", commit_sha)
    require(commit["catalog"] == catalog_sha, "finalization_catalog_mismatch")
    catalog = read_catalog(transport, catalog_sha, commit)
    require(catalog["code_sha"] == source_sha, "finalization_source_code_mismatch")
    if catalog["config"].get("hybrid_refresh") is not None:
        return None
    affected = {key: catalog["datasets"][key] for key in ALFRED_KEYS
                if key in catalog["datasets"] and catalog["datasets"][key]["status"] in HELD}
    if not affected:
        return None

    # Confirm the pinned generation is still the frontier before reporting a hold.
    names = transport.names(f"{PREFIX}/commits")
    require(commit_sha in names and len(names) == len(set(names)) == commit["generation"],
            "alfred_hold_head_changed")
    first = {key: failure_clock(entry, now) for key, entry in affected.items()}
    remaining = set(affected)
    ancestor = commit
    while remaining and ancestor["parent"] is not None:
        parent = read_pinned(transport, "commits", ancestor["parent"])
        require(parent["generation"] == ancestor["generation"] - 1, "alfred_hold_commit_chain")
        previous = read_catalog(transport, parent["catalog"], parent)
        for key in sorted(remaining):
            entry = previous["datasets"].get(key)
            if entry is None or entry["status"] not in HELD:
                remaining.remove(key)
            else:
                first[key] = min(first[key], failure_clock(entry, now))
        ancestor = parent
    started = min(first.values())
    expiry = started + timedelta(hours=48)
    return dict(
        schema="long-history-alfred-hold-v1",
        status="VERIFICATION_PENDING" if now < expiry else "VERIFICATION_EXPIRED",
        commit_sha256=commit_sha,
        catalog_sha256=catalog_sha,
        first_failure_at=started.isoformat(),
        expires_at=expiry.isoformat(),
        affected={key: dict(status=entry["status"], reason=entry.get("last_failure"),
                            original_retrieved_at=entry.get("retrieved_at"))
                  for key, entry in affected.items()},
        study_ready=False,
        eligible_for_selector=False,
    )


def main():
    hold = hold_for_finalization(RcloneTransport(os.environ["MACRO_RESEARCH_REMOTE"]),
        os.environ["FINALIZE_COMMIT"], os.environ["FINALIZE_CATALOG"], os.environ["SOURCE_HEAD"],
        hybrid_clock(utc_now()))
    if hold is None:
        return
    directory = Path(os.environ["RUNNER_TEMP"]) / "history-reports"
    exclusive(directory / "alfred-study-hold.json", encoded(hold))
    raise SystemExit("LONG_HISTORY_BLOCKED:finalization_study_not_complete")


if __name__ == "__main__":
    main()
