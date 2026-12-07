"""Verify coverage, lifecycle and original-run invariants without external calls."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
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

    def renewal_fixture(self):
        runtime = close.managed
        original = dict(self.control, schema=runtime.SCHEMA, repository=runtime.REPO,
            task_key="R1000-FIXTURE-OLD-MANAGED-GRANT", policy_sha256="f" * 64,
            private_root_folder_id="private-fixture-root", private_data_folder_id="private-fixture-data",
            evidence_folder_id="private-fixture-evidence", journal_folder_id="private-fixture-old-journal",
            owner_sha256="1" * 64, credential_binding="2" * 64, source_history_sha256="3" * 64,
            rights_ref=ref(981, b"rights"), private_noncommercial=True,
            supplier_rights_verified=True, source_admission=False, max_active_seconds_per_run=300,
            opening_usage=dict.fromkeys(runtime.TOTAL_KEYS, 10),
            approval_reference=runtime.managed.A0 + "#issuecomment-19")
        reserve = dict(original["per_run_allowance"], active_seconds=runtime.JOB_RESERVATION_SECONDS, dispatches=1)
        original["cumulative_ceiling"] = {key: original["opening_usage"][key] + reserve[key]
                                         for key in runtime.TOTAL_KEYS}
        run = dict(self.original, status="completed", conclusion="success", run_attempt=1,
                   event="schedule", head_branch="master")
        history = dict(total_count=1, workflow_runs=[run])
        proof = [{key: run[key] for key in
                  ("id", "run_attempt", "head_sha", "status", "conclusion", "created_at", "updated_at")}]
        child = deepcopy(original)
        child.update(task_key="R1000-FIXTURE-EXPLICIT-SINGLE-SLOT-RENEWAL",
            not_before="2026-12-04T00:00:00Z", expires_at="2026-12-04T12:00:00Z",
            journal_folder_id="private-fixture-new-journal", approval_reference=runtime.managed.A0 + "#issuecomment-20",
            opening_usage=deepcopy(original["cumulative_ceiling"]),
            reviewed_close_continuation=dict(artifact_id=920, artifact_sha256=METER,
                target_session="2026-12-03", target_lifecycle=ref(982, b"new lifecycle"),
                parent_control=ref(983, close.encoded(original)), parent_reservation=ref(984, b"reserved"),
                parent_checkpoint=ref(985, b"complete")))
        child["cumulative_ceiling"] = {key: child["opening_usage"][key] + reserve[key]
                                      for key in runtime.TOTAL_KEYS}
        child["opening_evidence_ref"] = ref(986, close.encoded(child["opening_usage"]))
        child["opening_evidence_sha256"] = child["opening_evidence_ref"]["sha256"]
        child["bootstrap_ref"] = ref(987, b"bootstrap")
        child["deployment"] = dict(pull_request=1, merge_sha=HEAD, reviewed_head=HEAD)
        child["code_pins"] = dict.fromkeys(runtime.required_code_pins(child), "4" * 64)
        child["budget_renewal"] = dict(schema="a1-managed-single-slot-budget-renewal-v1",
            parent_control_sha256=runtime.sha({k: v for k, v in original.items() if k != "approval_reference"}),
            parent_checkpoint_sha256=child["reviewed_close_continuation"]["parent_checkpoint"]["sha256"],
            parent_reservations_sha256=runtime.sha(proof),
            carried_opening_usage=deepcopy(child["opening_usage"]), additional_allowance=reserve)
        now = datetime(2026, 12, 4, 1, tzinfo=timezone.utc)
        record = dict(control_sha256=runtime.sha({k: v for k, v in child.items() if k != "approval_reference"}),
            rights_sha256=child["rights_ref"]["sha256"], opening_evidence_sha256=child["opening_evidence_sha256"],
            expires_at=child["expires_at"], private_retention_reviewed=True,
            historical_sip_reviewed=True, standing_budget_approved=True,
            budget_renewal_sha256=runtime.sha(child["budget_renewal"]))
        comment = dict(id=20, author_association="OWNER", user={"type": "User"},
            issue_url=f"https://api.github.com/{close.REPO}/issues/448",
            created_at="2026-12-04T00:01:00Z", updated_at="2026-12-04T00:01:00Z",
            body=runtime.TAG + close.encoded(record).decode())
        query = close.urlencode(dict(created=">=" + original["not_before"], per_page=100))
        history_path = f"{close.REPO}/actions/workflows/{runtime.WORKFLOW}/runs?{query}"
        objects = {history_path: history, f"{close.REPO}/issues/comments/20": comment}
        return SimpleNamespace(original=original, child=child, history=history, comment=comment,
            record=record, now=now, objects=objects, run=run,
            validate=lambda: runtime.validate_control(child, INVENTORY, "f" * 64, now),
            account=lambda: close.continuation_accounting(child, original, objects.__getitem__, 900, now=now))

    def renewal_complete_fixture(self):
        """Real parent/meter/grant/lifecycle verifiers; only transport is in memory."""
        f = self.renewal_fixture()
        runtime, original, child = close.managed, f.original, f.child
        parents, checked = {}, []

        def put(number, value, folder=None):
            raw = close.encoded(value)
            item = ref(number, raw)
            self.files[item["file_id"]] = raw
            parents[item["file_id"]] = folder or original["evidence_folder_id"]
            return item

        names = {ticker: dict(row, venue=venue)
                 for (ticker, row), venue in zip(self.audit["lifecycle"].items(), ("NYSE", "Nasdaq"))}
        previous = dict(schema="a1-managed-close-continuation-lifecycle-v1", session=DAY,
            lifecycle=names, observed_at="2026-12-02T22:00:00Z", expires_at="2026-12-03T16:00:00Z")
        previous_ref = put(1000, previous)
        original["reviewed_close_continuation"] = dict(artifact_id=899, target_session=DAY,
            target_lifecycle=previous_ref, request=ref(999, b"request"), completion=ref(998, b"completion"))
        original["opening_evidence_sha256"] = close.digest(close.encoded(original["opening_usage"]))
        parent_hash = runtime.sha({k: v for k, v in original.items() if k != "approval_reference"})
        reserve = dict(self.reserve, control_sha256=parent_hash)
        reserve_ref = put(1001, reserve, original["journal_folder_id"])
        terminal = deepcopy(self.terminal)
        terminal.update(control_sha256=parent_hash, parent_sha256=reserve_ref["sha256"],
            state="COMPLETE", reason=None, held={},
            reviewed_close_continuation=dict(target_session=DAY, nontrading=names,
                target_lifecycle_sha256=previous_ref["sha256"]))
        groups = []
        for item in terminal["receipts"]:
            receipt = close.decode(self.read(item["objects"][-1]))
            item["capture_membership_hint"] = dict(symbols=receipt["symbols"], collected=receipt["symbols"],
                no_bars=[], start=DAY, end="2026-12-03", capture_receipt_sha256=item["objects"][-1]["sha256"])
            groups.append(dict(provider="alpaca_sip", symbols=receipt["symbols"], receipt=item["objects"][-1]))
        terminal_ref = put(1002, terminal, original["journal_folder_id"])
        target = dict(previous, session="2026-12-03", observed_at="2026-12-03T22:00:00Z",
            expires_at="2026-12-04T14:00:00Z", lifecycle={k: dict(v, session="2026-12-03") for k, v in names.items()})
        spec = child["reviewed_close_continuation"]
        spec.update(parent_control=put(1003, original), parent_reservation=reserve_ref,
                    parent_checkpoint=terminal_ref, target_lifecycle=put(1004, target))
        meter = dict(self.meter, status="COMPLETE", managed_control_sha256=parent_hash,
                     managed_checkpoint_sha256=terminal_ref["sha256"])
        outcome = dict(status="REFRESH_CHECKPOINT_VERIFIED", session=DAY, rows=1212,
            checkpoint_sha256=terminal_ref["sha256"],
            session_coverage=dict(execution_scoped=608, current=606, held=0, pending=0, official_nontrading=2))
        with io.BytesIO() as stream:
            with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as zipped:
                zipped.writestr("managed_meter.json", close.encoded(meter))
                zipped.writestr("managed_result.json", close.encoded(outcome))
            archive = stream.getvalue()
        spec["artifact_sha256"] = close.digest(archive)
        f.run.update(repository=dict(full_name=runtime.REPO), head_repository=dict(full_name=runtime.REPO),
                     path=".github/workflows/free_data_daily_update.yml")
        old_record = dict(control_sha256=parent_hash, rights_sha256=original["rights_ref"]["sha256"],
            opening_evidence_sha256=original["opening_evidence_sha256"], expires_at=original["expires_at"],
            private_retention_reviewed=True, historical_sip_reviewed=True, standing_budget_approved=True)
        old_comment = dict(f.comment, id=19, created_at="2026-12-03T00:00:10Z", updated_at="2026-12-03T00:00:10Z",
                           body=runtime.TAG + close.encoded(old_record).decode())
        f.objects.update({f"{close.REPO}/actions/runs/900": f.run,
            f"{close.REPO}/actions/runs/900/jobs?per_page=100": dict(total_count=1, jobs=[
                dict(name=runtime.JOB, status="completed", conclusion="success")]),
            f"{close.REPO}/actions/runs/900/artifacts?per_page=100": dict(total_count=1, artifacts=[
                dict(id=920, name="a1-managed-ohlcv-900", expired=False, size_in_bytes=len(archive),
                     digest="sha256:" + close.digest(archive))]),
            f"{close.REPO}/issues/comments/19": old_comment})
        child["budget_renewal"].update(parent_control_sha256=parent_hash,
                                      parent_checkpoint_sha256=terminal_ref["sha256"])
        f.record.update(control_sha256=runtime.sha({k: v for k, v in child.items() if k != "approval_reference"}),
                        budget_renewal_sha256=runtime.sha(child["budget_renewal"]))
        f.comment["body"] = runtime.TAG + close.encoded(f.record).decode()

        def check(fid, parent=None, folder=False):
            checked.append(fid)
            if fid == original["journal_folder_id"] and parent == original["private_root_folder_id"]:
                return
            close.require(parents.get(fid) == parent, "FIXTURE_PRIVATE_PARENT")

        drive = SimpleNamespace(root_id=original["private_root_folder_id"], check=check,
                                read=lambda fid, limit: self.files[fid])
        f.verify = lambda: close.reviewed_continuation(drive, f.objects.__getitem__, child, {"groups": groups},
            "2026-12-03", lambda: f.now, lambda aid: archive if aid == 920 else None)
        f.checked = checked
        return f

    def test_explicit_single_slot_renewal_preserves_parent_and_full_reservations(self):
        f = self.renewal_fixture()
        before = deepcopy(f.original)
        f.validate()
        f.account()
        self.assertEqual(f.original, before)
        for key in close.managed.TOTAL_KEYS:
            self.assertEqual(f.child["opening_usage"][key], f.original["cumulative_ceiling"][key])
            self.assertEqual(f.child["cumulative_ceiling"][key] - f.child["opening_usage"][key],
                             f.child["budget_renewal"]["additional_allowance"][key])

    def test_renewal_through_native_complete_parent_owner_meter_and_lifecycle(self):
        f = self.renewal_complete_fixture()
        f.validate()
        result = f.verify()
        self.assertEqual((result["baseline_session"], result["target_session"]), (DAY, "2026-12-03"))
        self.assertEqual(set(result["nontrading"]), {"AES", "TECH"})
        f.record.pop("budget_renewal_sha256")
        f.comment["body"] = close.managed.TAG + close.encoded(f.record).decode()
        f.checked.clear()
        with self.assertRaisesRegex(close.Refused, "^MANAGED_OWNER_SCOPE$"):
            f.verify()
        self.assertNotIn(f.child["reviewed_close_continuation"]["target_lifecycle"]["file_id"], f.checked)

    def test_missing_renewal_owner_digest_stops_runtime_before_private_transport(self):
        f = self.renewal_fixture()
        f.record.pop("budget_renewal_sha256")
        f.comment["body"] = close.managed.TAG + close.encoded(f.record).decode()
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            args = SimpleNamespace(policy=root / "policy.json", inventory=root / "inventory.json",
                                   output=root / "result.json", meter=root / "meter.json")
            runtime = close.managed
            with (patch.object(runtime.managed, "load", side_effect=[
                      ({"automatic_capture_enabled": True}, "f" * 64), ({}, INVENTORY)]),
                  patch.object(runtime.managed, "inventory_rows"),
                  patch.object(runtime.managed, "policy_rows"),
                  patch.object(runtime.managed, "transition"),
                  patch.object(runtime, "deployed_source", return_value=close.utc("2026-12-04T00:00:00Z")),
                  patch.object(runtime.campaign, "RuntimeMeter") as meter,
                  patch.dict("os.environ", {"A1_MANAGED_OHLCV_CONTROL": close.encoded(f.child).decode()}, clear=True)):
                with self.assertRaisesRegex(close.Refused, "^MANAGED_OWNER_SCOPE$"):
                    runtime.run(args, gh=f.objects.__getitem__, clock=lambda: f.now,
                                drive_factory=lambda *a, **kw: self.fail("private transport reached"))
                meter.assert_not_called()
                self.assertFalse(args.output.exists())
                self.assertFalse(args.meter.exists())

    def test_completed_renewal_does_not_fund_a_second_child_from_the_same_parent(self):
        f = self.renewal_complete_fixture()
        f.verify()
        first_child = dict(f.run, id=901, created_at="2026-12-04T00:10:00Z", updated_at="2026-12-04T00:20:00Z")
        f.history["workflow_runs"].append(first_child)
        f.history["total_count"] = 2
        f.child.update(not_before="2026-12-04T00:30:00Z", approval_reference=close.managed.managed.A0 + "#issuecomment-21")
        fields = ("id", "run_attempt", "head_sha", "status", "conclusion", "created_at", "updated_at")
        f.child["budget_renewal"]["parent_reservations_sha256"] = close.managed.sha([
            {k: run[k] for k in fields} for run in f.history["workflow_runs"]])
        f.record.update(control_sha256=close.managed.sha({k: v for k, v in f.child.items() if k != "approval_reference"}),
                        budget_renewal_sha256=close.managed.sha(f.child["budget_renewal"]))
        f.objects[f"{close.REPO}/issues/comments/21"] = dict(f.comment, id=21,
            created_at="2026-12-04T00:31:00Z", updated_at="2026-12-04T00:31:00Z",
            body=close.managed.TAG + close.encoded(f.record).decode())
        with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_ACCOUNTING$"):
            f.verify()

    def test_renewal_needs_explicit_hash_in_a_new_immutable_owner_grant(self):
        for change, reason in (
            ("missing_renewal", "MANAGED_OWNER_SCOPE"), ("different_renewal", "MANAGED_OWNER_SCOPE"),
            ("edited", "MANAGED_IMMUTABLE_OWNER_GRANT"), ("nonowner", "MANAGED_IMMUTABLE_OWNER_GRANT"),
            ("bot", "MANAGED_IMMUTABLE_OWNER_GRANT"), ("future", "MANAGED_OWNER_CLOCK"),
            ("prior_reference", "MANAGED_BUDGET_RENEWAL_ACCOUNTING"),
        ):
            with self.subTest(change=change):
                f = self.renewal_fixture()
                if change == "missing_renewal":
                    f.record.pop("budget_renewal_sha256")
                elif change == "different_renewal":
                    f.record["budget_renewal_sha256"] = "0" * 64
                elif change == "edited":
                    f.comment["updated_at"] = "2026-12-04T00:02:00Z"
                elif change == "nonowner":
                    f.comment["author_association"] = "MEMBER"
                elif change == "bot":
                    f.comment["user"]["type"] = "Bot"
                elif change == "future":
                    f.comment["created_at"] = f.comment["updated_at"] = "2026-12-04T02:00:00Z"
                else:
                    f.child["approval_reference"] = f.original["approval_reference"]
                f.comment["body"] = close.managed.TAG + close.encoded(f.record).decode()
                with self.assertRaisesRegex(close.Refused, "^" + reason + "$"):
                    f.account()

    def test_absent_renewal_keeps_original_no_increase_and_no_refund_contract(self):
        f = self.renewal_fixture()
        f.child.pop("budget_renewal")
        with self.assertRaisesRegex(close.Refused, "^MANAGED_REVIEWED_CLOSE_ACCOUNTING$"):
            f.account()
        f.child["cumulative_ceiling"] = deepcopy(f.original["cumulative_ceiling"])
        f.account()
        with self.assertRaisesRegex(close.Refused, "^MANAGED_CUMULATIVE_RESERVATION$"):
            f.validate()

    def test_renewal_binds_exact_parent_history_and_terminal(self):
        for key in ("parent_control_sha256", "parent_checkpoint_sha256", "parent_reservations_sha256"):
            with self.subTest(key=key):
                f = self.renewal_fixture()
                f.child["budget_renewal"][key] = "0" * 64
                with self.assertRaises(close.Refused):
                    f.account()

    def test_renewal_cannot_refund_expand_per_run_or_add_more_slots(self):
        for change in ("refund", "per_run", "seconds", "slots", "window", "max_runs", "extra_field", "bool_slot", "float_slot"):
            with self.subTest(change=change):
                f = self.renewal_fixture()
                value = f.child["budget_renewal"]
                if change == "refund":
                    f.child["opening_usage"]["provider_gets"] -= 1
                    value["carried_opening_usage"]["provider_gets"] -= 1
                    f.child["cumulative_ceiling"]["provider_gets"] -= 1
                elif change == "per_run":
                    f.child["per_run_allowance"]["provider_gets"] += 1
                    value["additional_allowance"]["provider_gets"] += 1
                    f.child["cumulative_ceiling"]["provider_gets"] += 1
                elif change in {"seconds", "slots"}:
                    value["additional_allowance"]["active_seconds" if change == "seconds" else "dispatches"] += 1
                elif change == "window":
                    f.child["expires_at"] = "2026-12-05T00:00:01Z"
                elif change == "max_runs":
                    f.child["max_runs"] = 2
                elif change == "extra_field":
                    value["approved"] = True
                elif change == "bool_slot":
                    value["additional_allowance"]["dispatches"] = True
                else:
                    value["additional_allowance"]["dispatches"] = 1.0
                with self.assertRaises(close.Refused):
                    f.account()

    def test_renewal_refuses_added_rerun_active_or_partial_history(self):
        for change in ("added", "rerun", "active", "missing_page", "late_finish"):
            with self.subTest(change=change):
                f = self.renewal_fixture()
                run = f.history["workflow_runs"][0]
                if change == "added":
                    f.history["workflow_runs"].append(dict(run, id=901, created_at="2026-12-03T01:00:00Z"))
                    f.history["total_count"] = 2
                elif change == "rerun":
                    run["run_attempt"] = 2
                elif change == "active":
                    run["status"] = "in_progress"
                elif change == "missing_page":
                    f.history["total_count"] = 2
                else:
                    run["updated_at"] = "2026-12-04T00:00:01Z"
                    fields = ("id", "run_attempt", "head_sha", "status", "conclusion", "created_at", "updated_at")
                    f.child["budget_renewal"]["parent_reservations_sha256"] = close.managed.sha([
                        {k: run[k] for k in fields}])
                with self.assertRaises(close.Refused):
                    f.account()

    def test_renewal_requires_exhausted_parent_and_same_worker_limit(self):
        for change in ("unused_slot", "unused_ceiling", "longer_worker"):
            with self.subTest(change=change):
                f = self.renewal_fixture()
                if change == "unused_slot":
                    f.original["max_runs"] = 2
                elif change == "unused_ceiling":
                    f.original["cumulative_ceiling"]["drive_requests"] += 1
                else:
                    f.child["max_active_seconds_per_run"] += 1
                f.child["budget_renewal"]["parent_control_sha256"] = close.managed.sha({
                    k: v for k, v in f.original.items() if k != "approval_reference"})
                with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_ACCOUNTING$"):
                    f.account()

    def test_renewal_never_opens_a_legacy_reconciliation_or_stale_market_window(self):
        f = self.renewal_fixture()
        gate = close.managed.capture_market_gate(f.child, close.utc("2026-12-05T23:00:00Z"))
        self.assertFalse(gate["ready"])
        self.assertEqual(gate["status"], "SKIP_STALE_SESSION")
        spec = f.child["reviewed_close_continuation"]
        for key in ("parent_control", "parent_reservation", "parent_checkpoint", "artifact_sha256"):
            spec.pop(key)
        spec.update(request=ref(990, b"request"), completion=ref(991, b"completion"))
        with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_SCOPE$"):
            close.managed.budget_renewal(f.child)


class ArchiveRecoveryTests(unittest.TestCase):
    def fixture(self, now='2026-12-06T02:00:00Z', session='2026-12-04', complete=False):
        host = ManagedCloseTests()
        host.setUp()
        f = host.renewal_complete_fixture() if complete else host.renewal_fixture()
        f.host = host
        f.now = close.managed.campaign.utc(now)
        f.child['not_before'] = (f.now - timedelta(minutes=10)).isoformat()
        f.child['expires_at'] = (f.now + timedelta(hours=2)).isoformat()
        f.child['historical_recovery'] = {
            'schema': 'a1-managed-adjacent-archive-recovery-v1', 'session': session}
        f.child['reviewed_close_continuation']['target_session'] = session
        stamp = (f.now - timedelta(minutes=5)).isoformat()
        f.comment.update(created_at=stamp, updated_at=stamp)
        f.validate = lambda: close.managed.validate_control(f.child, INVENTORY, 'f' * 64, f.now)
        self.rebind(f)
        return f

    @staticmethod
    def rebind(f):
        f.record.update(
            control_sha256=close.managed.sha({k: v for k, v in f.child.items() if k != 'approval_reference'}),
            expires_at=f.child['expires_at'],
            historical_recovery_sha256=close.managed.sha(f.child['historical_recovery']))
        f.comment['body'] = close.managed.TAG + close.encoded(f.record).decode()

    def test_real_weekend_calendar_and_native_budget_grant(self):
        f = self.fixture()
        h = f.validate()
        self.assertEqual(close.managed.owner_grant(f.child, h, f.objects.__getitem__, f.now),
                         close.managed.campaign.utc(f.comment['created_at']))
        g = close.managed.capture_market_gate(f.child, f.now)
        self.assertEqual(g['session_date'], '2026-12-04')
        self.assertTrue(g['ready'])
        self.assertTrue(g['archive_recovery_only'])
        self.assertEqual(g['historical_recovery_sha256'], close.managed.sha(f.child['historical_recovery']))
        ordinary = deepcopy(f.child)
        ordinary.pop('historical_recovery')
        before = close.managed.capture_market_gate(ordinary, f.now)
        self.assertFalse(before['ready'])
        self.assertEqual(before['status'], 'SKIP_STALE_SESSION')

    def test_owner_must_explicitly_name_archive_profile(self):
        for change in ('missing', 'wrong'):
            with self.subTest(change=change):
                f = self.fixture()
                if change == 'missing':
                    f.record.pop('historical_recovery_sha256')
                else:
                    f.record['historical_recovery_sha256'] = '0' * 64
                f.comment['body'] = close.managed.TAG + close.encoded(f.record).decode()
                with self.assertRaisesRegex(close.managed.Refused, 'MANAGED_OWNER_SCOPE'):
                    close.managed.owner_grant(f.child, f.validate(), f.objects.__getitem__, f.now)

    def test_normal_18h_boundary_is_unchanged(self):
        f = self.fixture(now='2026-12-05T15:00:00Z')
        with self.assertRaisesRegex(close.managed.Refused, 'MANAGED_ARCHIVE_RECOVERY_CALENDAR'):
            close.managed.capture_market_gate(f.child, f.now)
        g = close.managed.capture_market_gate(f.child, f.now + timedelta(seconds=1))
        self.assertTrue(g['ready'])
        self.assertGreater(g['close_age_minutes'], 18 * 60)

    def test_actual_early_close_and_holiday_72h_boundary(self):
        f = self.fixture(now='2026-12-27T18:00:00Z', session='2026-12-24')
        # Christmas Eve is an NYSE early close, Christmas is closed, then weekend.
        g = close.managed.capture_market_gate(f.child, f.now)
        self.assertEqual(g['market_close_utc'], '2026-12-24T18:00:00+00:00')
        self.assertEqual(g['close_age_minutes'], 72 * 60)
        with self.assertRaisesRegex(close.managed.Refused, 'MANAGED_ARCHIVE_RECOVERY_CLOCK'):
            close.managed.capture_market_gate(f.child, f.now + timedelta(seconds=1))

    def test_new_latest_close_refuses_old_archive(self):
        f = self.fixture(now='2026-12-07T21:00:00Z')
        with self.assertRaisesRegex(close.managed.Refused, 'MANAGED_ARCHIVE_RECOVERY_CALENDAR'):
            close.managed.capture_market_gate(f.child, f.now)

    def test_archival_profile_never_replaces_fresh_normal_route(self):
        f = self.fixture(now='2026-12-05T01:00:00Z')
        with self.assertRaisesRegex(close.managed.Refused, 'MANAGED_ARCHIVE_RECOVERY_CALENDAR'):
            close.managed.capture_market_gate(f.child, f.now)

    def test_archive_rechecks_window_and_rejects_unapproved_profile_shape(self):
        for change, reason in (
            ('expired', 'MANAGED_ARCHIVE_RECOVERY_WINDOW'),
            ('not_open', 'MANAGED_ARCHIVE_RECOVERY_WINDOW'),
            ('unknown_field', 'MANAGED_ARCHIVE_RECOVERY_PROFILE'),
            ('wrong_session', 'MANAGED_ARCHIVE_RECOVERY_SCOPE'),
            ('missing_renewal', 'MANAGED_ARCHIVE_RECOVERY_SCOPE'),
        ):
            with self.subTest(change=change):
                f = self.fixture()
                if change == 'expired':
                    f.child['expires_at'] = f.now.isoformat()
                elif change == 'not_open':
                    f.child['not_before'] = (f.now + timedelta(seconds=1)).isoformat()
                elif change == 'unknown_field':
                    f.child['historical_recovery']['force'] = True
                elif change == 'wrong_session':
                    f.child['historical_recovery']['session'] = '2026-12-03'
                else:
                    f.child.pop('budget_renewal')
                with self.assertRaisesRegex(close.Refused, '^' + reason + '$'):
                    close.managed.capture_market_gate(f.child, f.now)

    def test_bad_budget_and_conflicting_profiles_fail_native_validation(self):
        for change in ('budget', 'cadence', 'second_slot', 'grant_over_24h'):
            with self.subTest(change=change):
                f = self.fixture()
                if change == 'budget':
                    f.child['budget_renewal']['additional_allowance']['provider_gets'] += 1
                elif change == 'cadence':
                    f.child['cadence'] = {}
                elif change == 'second_slot':
                    f.child['max_runs'] = 2
                else:
                    f.child['expires_at'] = (f.now + timedelta(days=2)).isoformat()
                with self.assertRaises((ValueError, close.managed.Refused)):
                    f.validate()

    def test_scheduled_execute_refuses_before_private_read(self):
        f = self.fixture()
        class ForbiddenDrive:
            def __getattr__(self, name):
                raise AssertionError('private read before manual event validation: ' + name)
        with self.assertRaisesRegex(close.managed.Refused, 'MANAGED_ARCHIVE_RECOVERY_MANUAL_ONLY'):
            close.managed.execute(f.child, f.validate(), {}, {}, [], ForbiddenDrive(), None,
                      {'event': 'schedule'}, '', '', lambda: f.now,
                      market_preflight=close.managed.capture_market_gate(f.child, f.now))

    def test_ordinary_no_capture_replay_cannot_accept_archive_ready_marker(self):
        f = self.fixture()
        run = dict(id=1000, run_attempt=1, head_sha=HEAD,
                   created_at=(f.now - timedelta(minutes=1)).isoformat(),
                   updated_at=(f.now + timedelta(minutes=1)).isoformat())
        h = f.validate()
        ordinary = close.managed.managed.cadence_market_gate(now_utc=f.now)
        marker = dict(schema='a1-managed-no-capture-v1', status='SKIP_MARKET_WINDOW',
            managed_control_sha256=h, run_id=run['id'], run_attempt=1, source_sha=HEAD,
            phase='BEFORE_CREDENTIALS', provider_requests=0, drive_requests=0,
            collection_enabled=False, observed_at_utc=f.now.isoformat(), market_gate=ordinary)
        self.assertEqual(close.managed.verify_final_meter(marker, run, None, h, f.child['per_run_allowance']),
                         {'no_capture_verified': True})
        marker['market_gate'] = close.managed.capture_market_gate(f.child, f.now)
        with self.assertRaisesRegex(close.managed.Refused, 'MANAGED_NO_CAPTURE_CALENDAR'):
            close.managed.verify_final_meter(marker, run, None, h, f.child['per_run_allowance'])

    def test_native_complete_parent_lineage_retains_lifecycle_expiry(self):
        # Dec3 is stale just before the Dec4 close; native source target stays Dec3.
        f = self.fixture(now='2026-12-04T18:00:00Z', session='2026-12-03', complete=True)
        self.assertTrue(close.managed.capture_market_gate(f.child, f.now)['ready'])
        # The original fixture's target lifecycle evidence expires at 14:00.
        # An archive profile cannot revive it, even with a new OWNER digest.
        with self.assertRaisesRegex(close.managed.Refused, 'EXPIRED|EXPIRY|LIFECYCLE'):
            f.verify()

    def exercise_execute(self, mode):
        import importlib.util
        import tempfile
        spec = importlib.util.spec_from_file_location(
            'archive_memory_drive', Path(__file__).with_name('alpaca_sip_managed_refresh_smoke.py'))
        component = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(component)
        at = '2026-12-07T20:59:58Z' if mode == 'rollover' else '2026-12-06T02:00:00Z'
        f = self.fixture(now=at)
        quota = dict(provider_gets=1000, drive_requests=6000,
                     drive_bytes=512 * 1024**2, storage_bytes=8 * 1024**2)
        f.child['per_run_allowance'] = quota
        reserve = dict(quota, active_seconds=close.managed.JOB_RESERVATION_SECONDS, dispatches=1)
        f.child['budget_renewal']['additional_allowance'] = reserve
        f.child['cumulative_ceiling'] = {k: f.child['opening_usage'][k] + reserve[k] for k in close.managed.TOTAL_KEYS}
        f.record['budget_renewal_sha256'] = close.managed.sha(f.child['budget_renewal'])
        self.rebind(f)
        h = f.validate()
        clock = [f.now]
        eligible = set(f.child['execution_tickers']) - {'AES', 'TECH'}
        retained_receipts = [{'retained_test_receipt_sha256': '6' * 64}]
        gate = close.managed.capture_market_gate(f.child, f.now)
        proof = dict(nontrading={'AES': {}, 'TECH': {}}, target_session='2026-12-04',
                     expires_at=f.child['expires_at'])
        with tempfile.TemporaryDirectory() as directory:
            meter = close.managed.campaign.RuntimeMeter(quota, Path(directory) / 'meter.json',
                (f.now + timedelta(hours=1)).isoformat(),
                dict(run_id=1000, run_attempt=1, source_sha=HEAD,
                     managed_control_sha256=h, parent_checkpoint_sha256=None, examined_before=0),
                clock=lambda: clock[0])
            drive = component.MemoryDrive(meter)

            def collect(*args, **kwargs):
                meter.debit({'provider_gets': 7})
                if mode == 'rollover':
                    clock[0] = close.managed.campaign.utc('2026-12-07T21:00:00Z')
                elif mode == 'regression':
                    clock[0] = f.now - timedelta(seconds=1)
                return dict.fromkeys(eligible, '2026-12-04'), {}, [], retained_receipts, 1212

            def execute():
                return close.managed.execute(f.child, h,
                    dict(active_tickers=f.child['execution_tickers'], watch_tickers=[]), {},
                    [dict(id=1000, head_sha=HEAD)], drive, meter,
                    dict(event='workflow_dispatch', run_id=1000, head=HEAD),
                    'fixture-key', 'fixture-secret', lambda: clock[0], market_preflight=gate)

            with patch.object(close, 'reviewed_continuation', return_value=proof), \
                    patch.object(close.managed, 'collect_groups', side_effect=collect):
                if mode == 'ok':
                    result = execute()
                    self.assertTrue(result['historical_recovery']['archive_recovery_only'])
                    self.assertEqual(result['historical_recovery']['completion_market_gate']['session_date'],
                                     '2026-12-04')
                    self.assertTrue(all(result[k] is False for k in
                                        ('source_admission', 'pit_verified', 'economic_authority')))
                else:
                    reason = 'MANAGED_ARCHIVE_RECOVERY_CALENDAR' if mode == 'rollover' else 'MANAGED_MARKET_CLOCK_REGRESSION'
                    with self.assertRaisesRegex(close.managed.Refused, reason):
                        execute()
            states = {row['state']: row for _, row in close.managed.journal_rows(drive, f.child)}
            expected = 'COMPLETE' if mode == 'ok' else 'BLOCKED'
            self.assertEqual(set(states), {'RESERVED', expected})
            terminal = states[expected]
            self.assertEqual(terminal['receipts'], retained_receipts)
            self.assertEqual(terminal['coverage_updates'], dict.fromkeys(eligible, '2026-12-04'))
            self.assertEqual(terminal['rows'], 1212)
            self.assertEqual(meter.used['provider_gets'], 7)
            if mode != 'ok':
                self.assertNotIn('managed_checkpoint_sha256', meter.identity)

    def test_collection_crossing_new_close_preserves_blocked_originals_and_cost(self):
        self.exercise_execute('rollover')

    def test_both_completion_clocks_cannot_regress_before_capture(self):
        self.exercise_execute('regression')

    def test_successful_archive_is_visible_without_source_pit_economic_authority(self):
        self.exercise_execute('ok')

    def test_full_parent_reader_accepts_only_separately_rebound_valid_lifecycle(self):
        f = self.fixture(now='2026-12-04T18:00:00Z', session='2026-12-03', complete=True)
        spec = f.child['reviewed_close_continuation']
        ref = spec['target_lifecycle']
        witness = close.decode(f.host.files[ref['file_id']])
        witness['expires_at'] = (f.now + timedelta(hours=3)).isoformat()
        raw = close.encoded(witness)
        f.host.files[ref['file_id']] = raw
        spec['target_lifecycle'] = dict(ref, bytes=len(raw), sha256=close.digest(raw))
        self.rebind(f)
        f.validate()
        self.assertTrue(close.managed.capture_market_gate(f.child, f.now)['ready'])
        result = f.verify()
        self.assertEqual((result['baseline_session'], result['target_session']),
                         ('2026-12-02', '2026-12-03'))
        self.assertEqual(set(result['nontrading']), {'AES', 'TECH'})


    def test_independent_readers_refuse_scheduled_archive_source_before_private_reads(self):
        from tools import a4_a1_price_monitor as monitor
        f = self.fixture(complete=True)
        with self.assertRaisesRegex(close.Refused, "MANAGED_ARCHIVE_RECOVERY_MANUAL_ONLY"):
            close.complete_parent(f.objects.__getitem__, f.child, {}, {"run_id": 900}, {}, None)
        with self.assertRaisesRegex(close.Refused, "MANAGED_ARCHIVE_RECOVERY_MANUAL_ONLY"):
            monitor.verify_reviewed_current(None, f.child, {"event": "schedule"}, {}, None,
                                           f.now, f.validate())

    def test_scheduled_hosted_run_refuses_before_metadata_or_credentials(self):
        import tempfile
        f = self.fixture()
        runtime = close.managed
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            args = SimpleNamespace(policy=root / "policy.json", inventory=root / "inventory.json",
                                   output=root / "result.json", meter=root / "meter.json")
            with (patch.object(runtime.managed, "load", side_effect=[
                      ({"automatic_capture_enabled": True}, "f" * 64), ({}, INVENTORY)]),
                  patch.object(runtime.managed, "inventory_rows"),
                  patch.object(runtime.managed, "policy_rows"),
                  patch.object(runtime.managed, "transition"),
                  patch.object(runtime, "deployed_source") as deployed,
                  patch.object(runtime.campaign, "RuntimeMeter") as meter,
                  patch.dict("os.environ", {"A1_MANAGED_OHLCV_CONTROL": close.encoded(f.child).decode(),
                                             "GITHUB_EVENT_NAME": "schedule"}, clear=True)):
                with self.assertRaisesRegex(close.Refused, "MANAGED_ARCHIVE_RECOVERY_MANUAL_ONLY"):
                    runtime.run(args, gh=lambda path: self.fail("GitHub transport reached"),
                                clock=lambda: f.now,
                                drive_factory=lambda *a, **kw: self.fail("private transport reached"))
                deployed.assert_not_called()
                meter.assert_not_called()
                self.assertFalse(args.output.exists())
                self.assertFalse(args.meter.exists())


if __name__ == "__main__":
    unittest.main()
