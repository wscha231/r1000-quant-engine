"""Verify coverage, lifecycle and original-run invariants without external calls."""
from copy import deepcopy
from datetime import datetime, timezone
import gzip
import io
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import reconcile_a1_managed_close as close


DAY = "2026-12-02"
HEAD = "a" * 40
TERMINAL = "a" * 64
RESERVATION = "b" * 64
METER = "c" * 64
AUDIT = "d" * 64
INVENTORY = "e" * 64


def ref(number, body):
    return dict(file_id=f"file-credential-free-{number}", bytes=len(body), sha256=close.digest(body))


class ManagedCloseTests(unittest.TestCase):
    def setUp(self):
        self.scope = sorted({"AES", "TECH", "SPY", "QQQ", *(f"S{i:03d}" for i in range(604))})
        self.covered = sorted(set(self.scope) - {"AES", "TECH"})
        quota = {key: 100 for key in close.managed.KEYS}
        self.control = dict(
            authorized_tickers=self.scope, execution_tickers=self.scope, max_symbols_per_run=608,
            max_runs=1, not_before="2026-12-03T00:00:00Z", expires_at="2026-12-03T15:00:00Z",
            backfill_tickers=[], include_previous_close=False, retained_qqq_from_session=DAY,
            inventory_sha256=INVENTORY, per_run_allowance=quota,
        )
        binding = dict(schema="a1-managed-run-checkpoint-v1", run_id=900, source_sha=HEAD,
                       control_sha256=close.managed.sha(self.control), slot=1)
        self.control["approval_reference"] = "verified-remotely-by-hosted-wrapper"
        self.request = dict(session=DAY, terminal={"sha256": TERMINAL}, reservation={"sha256": RESERVATION},
                            lifecycle_audit={"sha256": AUDIT}, original_artifact_sha256=METER)
        self.original = dict(id=900, head_sha=HEAD, created_at="2026-12-03T00:00:20Z",
                             updated_at="2026-12-03T00:10:00Z")
        self.reserve = dict(binding, state="RESERVED", created_at="2026-12-03T00:01:00Z", reserved_allowance=quota)
        self.terminal = dict(
            binding, state="BLOCKED", parent_sha256=RESERVATION, reason=close.REASON,
            session=DAY, completed_at="2026-12-03T00:05:00Z", reused=[], rows=1212,
            coverage_updates=dict.fromkeys(self.covered, DAY),
            held=dict.fromkeys(("AES", "TECH"), "INACTIVE_OR_UNSUPPORTED_ASSET"), receipts=[],
        )
        self.meter = dict(schema="a1-sip-campaign-meter-v1", status="BLOCKED", finalized=True,
                          run_attempt=1, run_id=900, source_sha=HEAD, managed_control_sha256=binding["control_sha256"],
                          transfer_definition=close.METRIC, allowance=quota, usage=dict.fromkeys(quota, 9),
                          source_admission=False, pit_verified=False, economic_authority=False)
        self.audit = dict(
            schema="a1-close-coverage-lifecycle-audit-v1", status="RESEARCH_RECONCILED_PENDING_PRODUCTION_ADMISSION",
            source_checkpoint_sha256=TERMINAL, source_reservation_sha256=RESERVATION,
            meter_artifact_sha256=METER, meter_usage=deepcopy(self.meter["usage"]), source_run_id=900,
            source_head_sha=HEAD, session=DAY, lifecycle={
                ticker: dict(state="OFFICIAL_SUSPENSION_BEFORE_REGULAR_OPEN", session=DAY, closing_bar=None,
                             issuer_cik=cik, evidence=[
                    f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/000114036126046489/issuer_8k.htm"
                ]) for ticker, cik in (("AES", "0000874761"), ("TECH", "0000842023"))
            },
        )
        self.files = {}
        for offset in range(0, len(self.covered), 4):
            names = self.covered[offset:offset + 4]
            raw = f"fixture {offset}".encode()
            rows = b"".join(close.encoded(dict(ticker=name, date=DAY, adjustment=basis)).rstrip() + b"\n"
                            for name in names for basis in ("raw", "split"))
            normalized = gzip.compress(rows)
            first, second = ref(offset, raw), ref(offset + 1, normalized)
            receipt = close.encoded(dict(
                symbols=names, raw_object=first, normalized_object=second, source_sha=HEAD, seed_sha256=INVENTORY,
                start=DAY, end="2026-12-03", no_bars=[], collected=names,
            ))
            third = ref(offset + 2, receipt)
            self.files.update({first["file_id"]: raw, second["file_id"]: normalized, third["file_id"]: receipt})
            self.terminal["receipts"].append({"objects": [first, second, third]})

    def read(self, item):
        value = self.files[item["file_id"]]
        close.require(close.digest(value) == item["sha256"], "MANAGED_OBJECT_HASH")
        return value

    def evaluate(self):
        with patch.object(close, "verify_archived_group") as verify:
            outcome = close.reconcile(self.request, self.control, self.reserve, self.terminal,
                                      self.meter, self.original, self.audit, self.read)
        return outcome, verify.call_count

    def test_verified_no_close_partitions_the_original_roster(self):
        result, calls = self.evaluate()
        self.assertEqual(calls, 152)
        self.assertEqual(result["status"], "COMPLETE_RESEARCH_ONLY")
        self.assertEqual(result["observed_close_count"], 606)
        self.assertEqual(result["official_nontrading_symbols"], ["AES", "TECH"])
        self.assertEqual(result["roster_count"], 608)
        self.assertEqual(result["rows"], 1212)
        self.assertEqual(result["provider_requests"], 0)
        self.assertEqual(result["original_state"], "BLOCKED")
        self.assertEqual(result["original_usage"], self.meter["usage"])
        self.assertFalse(result["source_admission"])

    def test_unknown_held_member_cannot_be_ignored(self):
        del self.audit["lifecycle"]["TECH"]
        with self.assertRaisesRegex(close.Refused, "A1_CLOSE_UNEXPLAINED_MEMBER"):
            self.evaluate()

    def test_reviewed_replay_accepts_calendar_start_after_the_previous_close(self):
        cases = [
            ("2026-12-04", "2026-12-07", "2026-12-05", "2026-12-08"),
            ("2026-11-25", "2026-11-27", "2026-11-26", "2026-11-28"),
        ]
        for baseline, session, start, end in cases:
            with self.subTest(session=session):
                windows, _, _ = close.managed.missing_windows(
                    ["SPY"], {"SPY": baseline}, session, set())
                self.assertEqual(windows, {(start, end): ["SPY"]})
                terminal = dict(session=session, source_sha=HEAD, rows=2,
                                coverage_updates={"SPY": session})
                normalized = gzip.compress(b"".join(
                    close.encoded(dict(ticker="SPY", date=session, adjustment=basis))
                    for basis in ("raw", "split")))
                raw_ref, norm_ref = ref(0, b"raw"), ref(1, normalized)
                receipt = close.encoded(dict(symbols=["SPY"], collected=["SPY"], no_bars=[],
                    raw_object=raw_ref, normalized_object=norm_ref, source_sha=HEAD,
                    seed_sha256=INVENTORY, start=start, end=end))
                receipt_ref = ref(2, receipt)
                terminal["receipts"] = [{"objects": [raw_ref, norm_ref, receipt_ref]}]
                bodies = {item["file_id"]: data for item, data in
                          ((raw_ref, b"raw"), (norm_ref, normalized), (receipt_ref, receipt))}
                read = lambda item: bodies[item["file_id"]]
                with patch.object(close, "verify_archived_group") as verify:
                    self.assertEqual(close.replay_groups(terminal, self.control, read,
                                                         baseline_session=baseline), 2)
                    verify.assert_called_once()
                    with self.assertRaisesRegex(close.Refused, "A1_CLOSE_GROUP_SCOPE"):
                        close.replay_groups(terminal, self.control, read)
                    with self.assertRaisesRegex(close.Refused, "A1_CLOSE_ADJACENT_BASELINE"):
                        close.replay_groups(terminal, self.control, read, baseline_session="2026-11-24")

    def test_price_cannot_be_fabricated_for_suspended_member(self):
        self.audit["lifecycle"]["AES"]["closing_bar"] = 15
        with self.assertRaisesRegex(close.Refused, "A1_CLOSE_SUSPENSION_EVIDENCE"):
            self.evaluate()

    def test_wrong_issuer_refuses(self):
        self.audit["lifecycle"]["AES"]["issuer_cik"] = "0000000233"
        with self.assertRaisesRegex(close.Refused, "A1_CLOSE_SUSPENSION_EVIDENCE"):
            self.evaluate()

    def test_corrupt_archived_object_refuses(self):
        self.files[self.terminal["receipts"][-1]["objects"][0]["file_id"]] = b"tampered"
        with self.assertRaisesRegex(close.Refused, "MANAGED_OBJECT_HASH"):
            self.evaluate()

    def test_original_run_must_be_bound_and_meter_finalized(self):
        self.meter["finalized"] = False
        with self.assertRaisesRegex(close.Refused, "A1_CLOSE_FINAL_METER"):
            self.evaluate()

    def test_hosted_input_distinguishes_git_commit_and_request_digest(self):
        args = SimpleNamespace(evidence_folder="private-test-evidence", request_id="private-test-request",
                               request_sha256=TERMINAL, head=HEAD, owner_comment=19, run_id=901)
        with patch.object(close, "confirm_head", side_effect=close.Refused("STOP_AFTER_VALID_HEAD")) as guard:
            with self.assertRaisesRegex(close.Refused, "STOP_AFTER_VALID_HEAD"):
                close.run(args, None)
            guard.assert_called_once()
        args.head = TERMINAL
        with self.assertRaisesRegex(close.Refused, "A1_CLOSE_INPUT"):
            close.run(args, None)

    def test_stale_or_edited_review_refuses(self):
        stop = "2026-12-03T15:00:00Z"
        request = dict(self.request, expires_at=stop)
        review = dict(request_sha256=TERMINAL, head_sha=HEAD, session=DAY, expires_at=stop,
                      regular_session_suspensions_reviewed=True, private_archival_reuse_reviewed=True)
        comment = {"id": 19, "author_association": "OWNER", "user": {"type": "User"},
                   "issue_url": f"https://api.github.com/{close.REPO}/issues/448",
                   "created_at": "2026-12-03T01:00:00Z", "updated_at": "2026-12-03T01:00:00Z",
                   "body": close.TAG + close.encoded(review).decode()}
        now = datetime(2026, 12, 3, 2, tzinfo=timezone.utc)
        close.owner_review(lambda _: comment, 19, request, TERMINAL, HEAD, now)
        comment["updated_at"] = "2026-12-03T01:30:00Z"
        with self.assertRaisesRegex(close.Refused, "A1_CLOSE_OWNER_REVIEW"):
            close.owner_review(lambda _: comment, 19, request, TERMINAL, HEAD, now)

    def continuation_fixture(self, *, artifact_expired=False, intervening_slot=False):
        def put(number, value):
            body = close.encoded(value)
            locator = ref(number, body)
            self.files[locator["file_id"]] = body
            return locator

        original = {key: value for key, value in self.control.items() if key != "approval_reference"}
        original.update(private_root_folder_id="private-root", private_data_folder_id="private-data",
                        evidence_folder_id="private-evidence", journal_folder_id="previous-journal",
                        owner_sha256="1" * 64, credential_binding="2" * 64,
                        rights_ref=ref(960, b"retained rights"),
                        opening_usage=dict.fromkeys(close.managed.TOTAL_KEYS, 10),
                        cumulative_ceiling=dict.fromkeys(close.managed.TOTAL_KEYS, 10_000))
        self.reserve["control_sha256"] = self.terminal["control_sha256"] = close.managed.sha(original)
        self.meter["managed_control_sha256"] = self.terminal["control_sha256"]
        self.terminal["parent_sha256"] = put(961, self.reserve)["sha256"]
        groups = []
        for item in self.terminal["receipts"]:
            receipt = close.decode(self.read(item["objects"][-1]))
            item["capture_membership_hint"] = {"symbols": receipt["symbols"]}
            groups.append(dict(provider="alpaca_sip", symbols=receipt["symbols"], receipt=item["objects"][-1]))
        self.audit["source_checkpoint_sha256"] = put(962, self.terminal)["sha256"]
        self.audit["source_reservation_sha256"] = self.terminal["parent_sha256"]
        for ticker, venue in (("AES", "NYSE"), ("TECH", "Nasdaq")):
            self.audit["lifecycle"][ticker]["venue"] = venue
        self.request.update(schema=close.REQUEST, expires_at="2026-12-03T15:00:00Z",
                            original_control=put(960, original), original_owner_comment=18,
                            reservation=put(961, self.reserve), terminal=put(962, self.terminal),
                            lifecycle_audit=put(963, self.audit), original_artifact_id=899)
        request_ref = put(964, self.request)
        with patch.object(close, "verify_archived_group"):
            outcome = close.reconcile(self.request, original, self.reserve, self.terminal,
                                      self.meter, self.original, self.audit, self.read)
        outcome.update(request_sha256=request_ref["sha256"], review_comment_id=19, code_sha=HEAD)
        completion_ref = put(965, outcome)
        receipt = dict(outcome, completion_sha256=completion_ref["sha256"], receiving_run_id=901,
                       private_readback_verified=True)
        with io.BytesIO() as stream:
            with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("receipt.json", close.encoded(receipt))
            artifact = stream.getvalue()
        session = "2026-12-03"
        target = dict(schema="a1-managed-close-continuation-lifecycle-v1", session=session,
                      observed_at="2026-12-03T12:00:00Z", expires_at="2026-12-04T14:00:00Z",
                      lifecycle={ticker: dict(entry, session=session)
                                 for ticker, entry in self.audit["lifecycle"].items()})
        debit = dict(original["per_run_allowance"], active_seconds=5400, dispatches=1)
        control = dict(original, not_before="2026-12-04T00:00:00Z", expires_at="2026-12-04T12:00:00Z",
                       opening_usage={key: original["opening_usage"][key] + debit[key] for key in debit})
        control["reviewed_close_continuation"] = dict(artifact_id=902, target_session=session, request=request_ref,
                                                     completion=completion_ref, target_lifecycle=put(966, target))
        meta = dict(id=902, name="a1-close-reconciliation-901-1", expired=artifact_expired,
                    size_in_bytes=len(artifact), digest="sha256:" + close.digest(artifact),
                    workflow_run=dict(id=901, head_sha=HEAD))
        run = dict(id=901, repository=dict(full_name=close.managed.REPO),
                   head_repository=dict(full_name=close.managed.REPO), head_branch="master",
                   head_sha=HEAD, path=close.WORKFLOW, event="workflow_dispatch", run_attempt=1,
                   status="completed", conclusion="success", updated_at="2026-12-03T02:00:00Z")
        review = dict(request_sha256=request_ref["sha256"], head_sha=HEAD, session=DAY,
                      expires_at=self.request["expires_at"], regular_session_suspensions_reviewed=True,
                      private_archival_reuse_reviewed=True)
        comment = dict(id=19, author_association="OWNER", user={"type": "User"},
                       issue_url=f"https://api.github.com/{close.REPO}/issues/448",
                       created_at="2026-12-03T01:00:00Z", updated_at="2026-12-03T01:00:00Z",
                       body=close.TAG + close.encoded(review).decode())
        results = {f"{close.REPO}/actions/artifacts/902": meta,
                   f"{close.REPO}/actions/runs/901": run, f"{close.REPO}/issues/comments/19": comment}
        metadata = [dict(self.original, run_attempt=1, event="workflow_dispatch",
                         head_branch="master", status="completed")]
        if intervening_slot:
            metadata.append(dict(metadata[0], id=905, event="schedule", created_at="2026-12-03T23:50:00Z"))
        query = close.urlencode(dict(created=">=" + original["not_before"], per_page=100))
        history_path = f"{close.REPO}/actions/workflows/{close.managed.WORKFLOW}/runs?{query}"
        results[history_path] = dict(total_count=len(metadata), workflow_runs=metadata)
        drive = SimpleNamespace(root_id=original["private_root_folder_id"], check=lambda *_: None)
        now = lambda: datetime(2026, 12, 4, 1, tzinfo=timezone.utc)

        def verify(target_session=session):
            with patch.object(close.managed, "private_bytes", side_effect=lambda _drive, _folder, locator,
                              _bound=0: self.read(locator)):
                return close.reviewed_continuation(drive, results.__getitem__, control, {"groups": groups},
                                                   target_session, now, lambda _aid: artifact)

        return control, target, put, verify

    def test_reviewed_continuation_reuses_exact_close_and_separate_suspensions(self):
        _, _, _, verify = self.continuation_fixture()
        result = verify()
        self.assertEqual(result["baseline_session"], "2026-12-02")
        self.assertEqual(result["target_session"], "2026-12-03")
        self.assertEqual(set(result["nontrading"]), {"AES", "TECH"})
        self.assertTrue(all(row["closing_bar"] is None for row in result["nontrading"].values()))

    def test_reviewed_continuation_refuses_tampered_object(self):
        control, _, _, verify = self.continuation_fixture()
        locator = control["reviewed_close_continuation"]["target_lifecycle"]
        self.files[locator["file_id"]] += b" "
        with self.assertRaisesRegex(close.Refused, "^MANAGED_OBJECT_HASH$"):
            verify()

    def test_reviewed_continuation_refuses_expired_hosted_artifact(self):
        _, _, _, verify = self.continuation_fixture(artifact_expired=True)
        with self.assertRaisesRegex(close.Refused, "^MANAGED_REVIEWED_CLOSE_ARTIFACT$"):
            verify()

    def test_reviewed_continuation_refuses_other_session(self):
        _, _, _, verify = self.continuation_fixture()
        with self.assertRaisesRegex(close.Refused, "^MANAGED_REVIEWED_CLOSE_SESSION$"):
            verify("2026-12-04")

    def test_reviewed_continuation_refuses_other_member_or_expired_source(self):
        control, target, put, verify = self.continuation_fixture()
        spec = control["reviewed_close_continuation"]
        for change, reason in (
            (dict(target, lifecycle={"MSFT": target["lifecycle"]["AES"], "TECH": target["lifecycle"]["TECH"]}),
             "MANAGED_REVIEWED_CLOSE_MEMBER"),
            (dict(target, expires_at="2026-12-04T00:59:59Z"), "MANAGED_REVIEWED_CLOSE_EXPIRY"),
        ):
            with self.subTest(reason=reason):
                spec["target_lifecycle"] = put(966, change)
                with self.assertRaisesRegex(close.Refused, f"^{reason}$"):
                    verify()

    def test_reviewed_continuation_does_not_refund_intervening_attempt(self):
        _, _, _, verify = self.continuation_fixture(intervening_slot=True)
        with self.assertRaisesRegex(close.Refused, "^MANAGED_REVIEWED_CLOSE_ACCOUNTING$"):
            verify()


    def complete_parent_fixture(self):
        def put(number, value):
            raw = close.encoded(value)
            item = ref(number, raw)
            self.files[item["file_id"]] = raw
            return item

        original = dict(self.control, schema=close.managed.SCHEMA, repository=close.managed.REPO,
                        private_root_folder_id="private-root", private_data_folder_id="private-data",
                        evidence_folder_id="private-evidence", journal_folder_id="old-journal",
                        owner_sha256="1" * 64, credential_binding="2" * 64, rights_ref=ref(901, b"rights"),
                        private_noncommercial=True, supplier_rights_verified=True, source_admission=False)
        day, next_day = DAY, "2026-12-03"
        names = {ticker: dict(row, venue=venue)
                 for (ticker, row), venue in zip(self.audit["lifecycle"].items(), ("NYSE", "Nasdaq"))}
        older = dict(schema="a1-managed-close-continuation-lifecycle-v1", session=day,
                     lifecycle=names, observed_at="2026-12-02T22:00:00Z", expires_at="2026-12-03T16:00:00Z")
        prior_ref = put(910, older)
        original["reviewed_close_continuation"] = dict(target_session=day, target_lifecycle=prior_ref)
        terminal = dict(self.terminal, state="COMPLETE", held={},
                        reviewed_close_continuation=dict(target_session=day, nontrading=names,
                                                         target_lifecycle_sha256=prior_ref["sha256"]))
        current = dict(older, session=next_day, observed_at="2026-12-03T22:00:00Z",
                       expires_at="2026-12-04T14:00:00Z",
                       lifecycle={ticker: dict(row, session=next_day) for ticker, row in names.items()})
        spec = dict(artifact_id=920, artifact_sha256=METER, target_session=next_day,
                    target_lifecycle=put(911, current), parent_control=put(912, original),
                    parent_reservation=put(913, self.reserve), parent_checkpoint=put(914, terminal))
        control = dict(original, not_before="2026-12-04T00:00:00Z", expires_at="2026-12-04T12:00:00Z",
                       journal_folder_id="new-journal", reviewed_close_continuation=spec)
        available = datetime(2026, 12, 3, 2, tzinfo=timezone.utc)
        drive = SimpleNamespace(root_id=original["private_root_folder_id"], check=lambda *_: None)
        groups = [{"sample": True}]

        def verify():
            with (patch.object(close, "complete_parent", return_value=(groups, set(names), available)),
                  patch.object(close, "continuation_accounting") as accounting,
                  patch.object(close.managed, "private_bytes",
                               side_effect=lambda _drive, _folder, item, _cap=0: self.read(item))):
                result = close.reviewed_continuation(drive, None, control, {"groups": groups},
                    spec["target_session"], lambda: datetime(2026, 12, 4, 1, tzinfo=timezone.utc))
                accounting.assert_called_once()
                return result

        return SimpleNamespace(verify=verify, spec=spec, terminal=terminal, current=current, put=put)

    def test_completed_parent_uses_next_witness_and_preserves_reader_fields(self):
        f = self.complete_parent_fixture()
        values = f.verify()
        self.assertEqual(values["baseline_session"], DAY)
        self.assertEqual(values["target_session"], "2026-12-03")
        self.assertEqual(values["completion_sha256"], f.spec["parent_checkpoint"]["sha256"])
        self.assertEqual(set(values["nontrading"]), {"AES", "TECH"})

    def test_completed_parent_refuses_nonadjacent_target(self):
        f = self.complete_parent_fixture()
        f.spec["target_session"] = "2026-12-04"
        with self.assertRaisesRegex(close.Refused, "^MANAGED_REVIEWED_CLOSE_SESSION$"):
            f.verify()

    def test_completed_parent_refuses_tampered_checkpoint(self):
        f = self.complete_parent_fixture()
        self.files[f.spec["parent_checkpoint"]["file_id"]] += b" "
        with self.assertRaisesRegex(close.Refused, "^MANAGED_OBJECT_HASH$"):
            f.verify()

    def test_completed_parent_requires_its_own_unexpired_witness(self):
        f = self.complete_parent_fixture()
        f.current["expires_at"] = "2026-12-04T00:30:00Z"
        f.spec["target_lifecycle"] = f.put(911, f.current)
        with self.assertRaisesRegex(close.Refused, "^MANAGED_REVIEWED_CLOSE_EXPIRY$"):
            f.verify()


if __name__ == "__main__":
    unittest.main()
