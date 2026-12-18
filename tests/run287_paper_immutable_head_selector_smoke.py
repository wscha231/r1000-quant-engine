#!/usr/bin/env python3
"""Focused smoke coverage for immutable Run287 paper-head selection."""
from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent

import sys

sys.path.insert(0, str(ROOT))

from tools.run287_paper_ledger_integrity import (  # noqa: E402
    PaperLedgerIntegrityError,
    _linear_immutable_paper_head_chain,
    install_unique_verified_immutable_paper_head,
    reconcile_immutable_paper_head_cache,
    select_verified_immutable_paper_head,
    verify_integrity_manifest,
    write_integrity_manifest,
)
from tools.run_daily_simulated_fill_ledger import run as run_paper_ledger  # noqa: E402
from tests.run287_paper_ledger_transaction_smoke import (  # noqa: E402
    ledger_args,
    prepare,
)


def _write_synthetic_head(
    heads: Path,
    work: Path,
    *,
    as_of_date: str,
    value: str,
    previous_snapshot_hash: str = "",
) -> tuple[Path, dict]:
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    (work / "genesis_identity.json").write_text('{"genesis":"one"}\n', encoding="utf-8")
    (work / "state.json").write_text(value + "\n", encoding="utf-8")
    manifest = write_integrity_manifest(
        work,
        as_of_date=as_of_date,
        previous_snapshot_hash=previous_snapshot_hash,
    )
    target = heads / manifest["snapshot_hash"]
    shutil.copytree(work, target)
    return target, manifest


def _expect_blocked(fragment: str, callback: object) -> None:
    try:
        callback()  # type: ignore[operator]
    except PaperLedgerIntegrityError as exc:
        assert exc.status in {"BLOCKED_INTEGRITY", "BLOCKED_CONTINUITY"}
        assert fragment in str(exc), str(exc)
    else:
        raise AssertionError(f"expected blocked integrity error containing {fragment!r}")


def test_selects_terminal_ignores_uncommitted_and_installs() -> None:
    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        heads = root / "heads"
        heads.mkdir()
        dates = ["2026-04-08", "2026-04-09", "2026-04-10"]
        prepare(root, dates)
        run_paper_ledger(
            ledger_args(root, dates[0], suppress_new_orders=True)
        )
        first_manifest = verify_integrity_manifest(root / "paper", require=True)
        first = heads / first_manifest["snapshot_hash"]
        shutil.copytree(root / "paper", first)
        run_paper_ledger(
            ledger_args(root, dates[1], suppress_new_orders=True)
        )
        second_manifest = verify_integrity_manifest(root / "paper", require=True)
        second = heads / second_manifest["snapshot_hash"]
        shutil.copytree(root / "paper", second)
        # The protocol writes the marker last, so a partial upload is ignored.
        (heads / "partial-upload").mkdir()
        selection = select_verified_immutable_paper_head(heads)
        assert selection["terminal_snapshot_hash"] == second_manifest["snapshot_hash"]
        assert selection["selected_head_dir"] == str(second.resolve())
        installed = install_unique_verified_immutable_paper_head(heads, root / "installed")
        assert installed["install_status"] == "INSTALLED_VERIFIED_SNAPSHOT"
        assert verify_integrity_manifest(root / "installed")["snapshot_hash"] == second_manifest["snapshot_hash"]
        assert first.is_dir()
        cache = root / "head_cache"
        reconciled = reconcile_immutable_paper_head_cache(
            cache,
            merge_heads_roots=[heads],
            expected_terminal_hash=second_manifest["snapshot_hash"],
        )
        assert (
            reconciled["cache_status"]
            == "RECONCILED_IMMUTABLE_PAPER_HEAD_CACHE"
        )
        assert reconciled["immutable_head_count"] == 2
        assert reconciled["heads_root"] == str(cache.resolve())
        assert reconciled["selected_head_dir"].startswith(
            str(cache.resolve())
        )
        assert (
            select_verified_immutable_paper_head(cache)[
                "selected_snapshot_hash"
            ]
            == second_manifest["snapshot_hash"]
        )
        run_paper_ledger(
            ledger_args(
                root,
                dates[2],
                suppress_new_orders=True,
            )
        )
        third_manifest = verify_integrity_manifest(
            root / "paper",
            require=True,
        )
        reconciled = reconcile_immutable_paper_head_cache(
            cache,
            add_head_sources=[root / "paper"],
            expected_terminal_hash=third_manifest["snapshot_hash"],
        )
        assert reconciled["immutable_head_count"] == 3


def test_orphan_fork_and_multiple_roots_fail_closed() -> None:
    genesis = "f" * 64
    root_hash = "1" * 64
    child_a = "2" * 64
    child_b = "3" * 64
    base = {
        "genesis_identity_sha256": genesis,
        "as_of_date": "2026-07-20",
    }
    orphan = {
        child_a: {
            **base,
            "previous_snapshot_hash": root_hash,
            "ancestor_snapshot_hashes": [root_hash],
        }
    }
    _expect_blocked(
        "parent is missing",
        lambda: _linear_immutable_paper_head_chain(orphan),
    )
    fork = {
        root_hash: {
            **base,
            "previous_snapshot_hash": "",
            "ancestor_snapshot_hashes": [],
        },
        child_a: {
            **base,
            "previous_snapshot_hash": root_hash,
            "ancestor_snapshot_hashes": [root_hash],
        },
        child_b: {
            **base,
            "previous_snapshot_hash": root_hash,
            "ancestor_snapshot_hashes": [root_hash],
        },
    }
    _expect_blocked(
        "fork detected",
        lambda: _linear_immutable_paper_head_chain(fork),
    )
    roots = {
        root_hash: {
            **base,
            "previous_snapshot_hash": "",
            "ancestor_snapshot_hashes": [],
        },
        child_a: {
            **base,
            "previous_snapshot_hash": "",
            "ancestor_snapshot_hashes": [],
        },
    }
    _expect_blocked(
        "root count is invalid",
        lambda: _linear_immutable_paper_head_chain(roots),
    )


def test_hash_valid_non_paper_bundle_is_rejected() -> None:
    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        heads = root / "heads"
        heads.mkdir()
        _write_synthetic_head(
            heads,
            root / "synthetic",
            as_of_date="2026-07-20",
            value=json.dumps({"not": "a paper ledger"}),
        )
        _expect_blocked(
            "complete two-portfolio ledger",
            lambda: select_verified_immutable_paper_head(heads),
        )


def test_cycle_detection_and_large_linear_chain_are_iterative() -> None:
    cycle_nodes = {
        "a" * 64: {"previous_snapshot_hash": "b" * 64, "ancestor_snapshot_hashes": []},
        "b" * 64: {"previous_snapshot_hash": "a" * 64, "ancestor_snapshot_hashes": []},
    }
    _expect_blocked("cycle detected", lambda: _linear_immutable_paper_head_chain(cycle_nodes))

    # Exercise a chain longer than Python's usual recursion limit without
    # building large on-disk snapshot payloads; graph traversal is the unit
    # under test here and must remain iterative.
    count = 1_205
    hashes = [f"{index:064x}" for index in range(count)]
    nodes = {}
    ancestors: list[str] = []
    for index, snapshot_hash in enumerate(hashes):
        nodes[snapshot_hash] = {
            "previous_snapshot_hash": hashes[index - 1] if index else "",
            "ancestor_snapshot_hashes": list(ancestors),
            "genesis_identity_sha256": "c" * 64,
            "as_of_date": "2026-07-20",
        }
        ancestors.insert(0, snapshot_hash)
    root_hash, terminal_hash, chain = _linear_immutable_paper_head_chain(nodes)
    assert root_hash == hashes[0]
    assert terminal_hash == hashes[-1]
    assert chain == hashes


def test_epoch2_restored_ledger_boundary() -> None:
    import hashlib
    from datetime import datetime
    from tools.run287_paper_gap_preflight import assess_epoch2

    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        heads = root / "run287_daily_simulated_fill_ledger_epoch2_heads"
        days = ["2026-12-11", "2026-12-14", "2026-12-15"]
        prepare(root, days)

        def append(day: str) -> str:
            run_paper_ledger(ledger_args(root, day, suppress_new_orders=True))
            digest = verify_integrity_manifest(root / "paper", require=True)["snapshot_hash"]
            shutil.copytree(root / "paper", heads / digest)
            return digest

        first = append(days[0])
        boundary = {
            "schema_version": "run287-paper-epoch-boundary-v1",
            "epoch": "run287_paper_epoch2_20261211",
            "execution_approved_at_utc": "2026-12-10T21:00:01+00:00",
            "genesis_session": days[0], "root_snapshot_hash": first,
            "frozen_terminal": "b" * 64, "epoch1_status": "FROZEN_UNTRUSTED",
            "heads_root": heads.name, "risk_heads_root": "run287_risk_outcome_epoch2_heads",
        }

        def probe(day: str, **changes):
            buf = changes.pop("manifest", json.dumps(boundary).encode())
            values = dict(
                manifest=buf, accepted_digest=hashlib.sha256(buf).hexdigest(),
                frozen_terminal="b" * 64, restored_archive=root, remote_head=first,
                durable_ready=True, requested_session=day,
                execution_approved_at=datetime.fromisoformat("2026-12-10T21:00:01+00:00"),
                checked_at=datetime.fromisoformat("2026-12-15T21:00:00+00:00"),
            )
            return assess_epoch2(**{**values, **changes})

        def blocked(reason: str, day: str = days[0], **changes):
            try:
                probe(day, **changes)
            except ValueError as exc:
                assert reason in str(exc), str(exc)
            else:
                raise AssertionError(reason)

        assert probe(days[0])["status"] == "ALREADY_AT_REQUESTED_SESSION"
        assert probe(days[1])["status"] == "READY_EXACT_SUCCESSOR"
        gap = probe(days[2])
        assert gap["status"] == "BLOCKED_SESSION_GAP" and gap["missing_nyse_session_count"] == 2
        assert gap["read_only"] and not gap["trade_authorization_granted"]
        blocked("epoch_manifest_digest", accepted_digest="f" * 64)
        blocked("duplicate_epoch_field", manifest=b'{"epoch":"x","epoch":"y"}')
        blocked("remote_head_mismatch", remote_head="c" * 64)
        blocked("remote_readback_not_verified", durable_ready=False)
        blocked("BLOCKED_OLD_EPOCH_REFERENCE", "2026-12-10")
        blocked("BLOCKED_OLD_EPOCH_REFERENCE", remote_head="b" * 64)
        blocked("BLOCKED_EPOCH2_NOT_INITIALIZED", restored_archive=root / "absent")
        blocked("epoch_session_not_completed", "2026-12-12")
        late = "2026-12-11T21:00:00+00:00"
        blocked("epoch_approval_mismatch", execution_approved_at=datetime.fromisoformat(late))
        blocked("epoch_session_not_completed", execution_approved_at=datetime.fromisoformat(late),
                manifest=json.dumps({**boundary, "execution_approved_at_utc": late}).encode())
        blocked("epoch_session_not_completed", checked_at=datetime.fromisoformat(
            "2026-12-11T20:59:59+00:00"))
        blocked("epoch_clock_invalid", checked_at=datetime(2026, 12, 15))
        for field, bad in (("epoch", "run287_paper_epoch2_20261210"), ("heads_root", "../legacy"),
                           ("risk_heads_root", heads.name), ("frozen_terminal", "d" * 64)):
            blocked("epoch_binding_invalid", manifest=json.dumps({**boundary, field: bad}).encode())
        second = append(days[1])
        blocked("BLOCKED_OLD_EPOCH_REFERENCE", remote_head=second,
                manifest=json.dumps({**boundary, "root_snapshot_hash": second}).encode())
        assert probe(days[2], remote_head=second)["status"] == "READY_EXACT_SUCCESSOR"
        wrong_date = {**boundary, "epoch": "run287_paper_epoch2_20261214",
                      "genesis_session": days[1], "execution_approved_at_utc": late}
        blocked("epoch_chain_calendar_mismatch", days[1], remote_head=second,
                execution_approved_at=datetime.fromisoformat(late),
                manifest=json.dumps(wrong_date).encode())
        # A continuation with a freshly hashed root still carries the old
        # bootstrap and history. Even a matching boundary digest cannot admit it.
        replay = root / "continuation"
        rehashed = replay / "paper"
        shutil.copytree(heads / second, rehashed)
        new = write_integrity_manifest(rehashed, as_of_date=days[1])["snapshot_hash"]
        shutil.copytree(rehashed, replay / heads.name / new)
        bad = json.dumps({**wrong_date, "root_snapshot_hash": new,
                          "frozen_terminal": first}).encode()
        blocked("epoch_genesis_identity_mismatch", days[1], restored_archive=replay,
                execution_approved_at=datetime.fromisoformat(late), frozen_terminal=first,
                remote_head=new, manifest=bad)

        alias = root / "alias"
        alias.mkdir()
        link = alias / heads.name
        if sys.platform == "win32":
            import _winapi
            _winapi.CreateJunction(str(heads), str(link))
        else:
            link.symlink_to(heads, target_is_directory=True)
        try:
            blocked("epoch_path_redirect", days[1], restored_archive=alias, remote_head=second)
        finally:
            if sys.platform == "win32":
                link.rmdir()
            else:
                link.unlink()
        (heads / first).rename(root / "unavailable-first")
        _expect_blocked("parent is missing", lambda: probe(days[2], remote_head=second))


def main() -> int:
    test_epoch2_restored_ledger_boundary()
    test_selects_terminal_ignores_uncommitted_and_installs()
    test_orphan_fork_and_multiple_roots_fail_closed()
    test_hash_valid_non_paper_bundle_is_rejected()
    test_cycle_detection_and_large_linear_chain_are_iterative()
    print("run287_paper_immutable_head_selector_smoke: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
