"""Verify coverage, lifecycle and original-run invariants without external calls."""
from collections import Counter
from contextlib import nullcontext
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from functools import cache, partial
import gzip
import io
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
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
        self.set_up_roster()

    def set_up_roster(self, first_prefix="S"):
        self.scope = sorted({"AES", "TECH", "SPY", "QQQ",
                             *(f"{first_prefix}{i:03d}" for i in range(520)), *(f"T{i:03d}" for i in range(84))})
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

    def renewal_fixture(self, *, rights_ref=None):
        runtime = close.managed
        original = dict(self.control, schema=runtime.SCHEMA, repository=runtime.REPO,
            task_key="R1000-FIXTURE-OLD-MANAGED-GRANT", policy_sha256="f" * 64,
            private_root_folder_id="private-fixture-root", private_data_folder_id="private-fixture-data",
            evidence_folder_id="private-fixture-evidence", journal_folder_id="private-fixture-old-journal",
            owner_sha256=close.digest(b"fixture-owner"), credential_binding="2" * 64, source_history_sha256="3" * 64,
            rights_ref=rights_ref or ref(981, b"rights"), private_noncommercial=True,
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

    def renewal_complete_fixture(self, completed_session=DAY, target_session="2026-12-03", *, rights_ref=None):
        """Real parent/meter/grant/lifecycle verifiers; only transport is in memory."""
        f = self.renewal_fixture(rights_ref=rights_ref)
        runtime, original, child = close.managed, f.original, f.child
        parents, checked = {}, []

        def put(number, value, folder=None):
            raw = close.encoded(value)
            item = ref(number, raw)
            self.files[item["file_id"]] = raw
            parents[item["file_id"]] = folder or original["evidence_folder_id"]
            return item

        names = {ticker: dict(row, venue=venue, session=completed_session)
                 for (ticker, row), venue in zip(self.audit["lifecycle"].items(), ("NYSE", "Nasdaq"))}
        previous = dict(schema="a1-managed-close-continuation-lifecycle-v1", session=completed_session,
            lifecycle=names, observed_at="2026-12-02T22:00:00Z", expires_at="2026-12-03T16:00:00Z")
        previous_ref = put(1000, previous)
        original["reviewed_close_continuation"] = dict(artifact_id=899, target_session=completed_session,
            target_lifecycle=previous_ref, request=ref(999, b"request"), completion=ref(998, b"completion"))
        original["opening_evidence_sha256"] = close.digest(close.encoded(original["opening_usage"]))
        parent_hash = runtime.sha({k: v for k, v in original.items() if k != "approval_reference"})
        reserve = dict(self.reserve, control_sha256=parent_hash)
        reserve_ref = put(1001, reserve, original["journal_folder_id"])
        terminal = deepcopy(self.terminal)
        terminal.update(control_sha256=parent_hash, parent_sha256=reserve_ref["sha256"], session=completed_session,
            coverage_updates=dict.fromkeys(self.covered, completed_session),
            state="COMPLETE", reason=None, held={},
            reviewed_close_continuation=dict(target_session=completed_session, nontrading=names,
                target_lifecycle_sha256=previous_ref["sha256"]))
        groups = []
        for item in terminal["receipts"]:
            receipt = close.decode(self.read(item["objects"][-1]))
            item["capture_membership_hint"] = dict(symbols=receipt["symbols"], collected=receipt["symbols"],
                no_bars=[], start=completed_session, end=target_session,
                capture_receipt_sha256=item["objects"][-1]["sha256"])
            groups.append(dict(provider="alpaca_sip", symbols=receipt["symbols"], receipt=item["objects"][-1]))
        terminal_ref = put(1002, terminal, original["journal_folder_id"])
        target = dict(previous, session=target_session, observed_at="2026-12-03T22:00:00Z",
            expires_at="2026-12-05T14:00:00Z", lifecycle={k: dict(v, session=target_session) for k, v in names.items()})
        spec = child["reviewed_close_continuation"]
        spec.update(target_session=target_session, parent_control=put(1003, original), parent_reservation=reserve_ref,
                    parent_checkpoint=terminal_ref, target_lifecycle=put(1004, target))
        meter = dict(self.meter, status="COMPLETE", managed_control_sha256=parent_hash,
                     managed_checkpoint_sha256=terminal_ref["sha256"])
        outcome = dict(status="REFRESH_CHECKPOINT_VERIFIED", session=completed_session, rows=1212,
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
            target_session, lambda: f.now, lambda aid: archive if aid == 920 else None)
        f.checked = checked
        f.archives = {920: archive}
        f.drive = drive
        f.proof_folders = parents
        f.put = put
        f.bootstrap = {"groups": groups}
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

    def unmetered_debit_fixture(self, target_session, *, repeat=0, producer_versions=()):
        runtime = close.managed
        f = self.renewal_fixture()
        original, child = f.original, f.child
        renewal, spec = child["budget_renewal"], child["reviewed_close_continuation"]
        original.update(not_before="2026-12-10T03:28:00Z", expires_at="2026-12-10T05:30:00Z")
        child.update(not_before="2026-12-11T03:30:00Z", expires_at="2026-12-11T05:30:00Z")
        spec["target_session"] = target_session
        origin = close.UNMETERED_DEBIT_ORIGINS[target_session]
        parent = f.run
        parent.update(id=origin["parent_run_id"], event="workflow_dispatch",
                      head_sha=origin["head_sha"], created_at="2026-12-10T03:39:40Z",
                      updated_at="2026-12-10T04:15:22Z")
        f.refusals, f.archives, debit_origins = [], {}, []
        payload = dict(status="BLOCKED", reason="MANAGED_WINDOW", collection_enabled=False,
                       source_admission=False, pit_verified=False, economic_authority=False)
        additional = tuple(
            (f"{index + 1:040x}", dict(run_id=60000000000 + index, job_id=160000000000 + index,
                                     artifact_id=18000000000 + index))
            for index in range(repeat)
        )
        for ordinal, (head, archived) in enumerate((*origin["refusals"], *additional), start=1):
            debit = dict(archived)
            rid, aid = debit["run_id"], debit["artifact_id"]
            failed = dict(parent, id=rid, head_sha=head, event="schedule", conclusion="failure",
                          created_at=f"2026-12-10T{13 + ordinal:02}:39:57Z",
                          updated_at=f"2026-12-10T{13 + ordinal:02}:50:37Z",
                          path=".github/workflows/free_data_daily_update.yml",
                          repository=dict(full_name=runtime.REPO, id=1),
                          head_repository=dict(full_name=runtime.REPO, id=1))
            job = dict(id=debit["job_id"], name=runtime.JOB, run_id=rid, run_attempt=1, head_sha=head,
                       status="completed", conclusion="failure", started_at=failed["created_at"],
                       completed_at=failed["updated_at"], steps=[
                           dict(number=i, name=name, status="completed", conclusion=conclusion)
                           for i, name, conclusion in (
                               (2, "Run actions/checkout@v4", "success"),
                               (5, "Verify standing rights, cumulative reservation and missing intervals", "failure"),
                               (6, "Publish safe maintenance result and final meter", "success"))])
            with io.BytesIO() as stream:
                with zipfile.ZipFile(stream, "w") as zipped:
                    member = zipfile.ZipInfo("managed_result.json", (2026, 12, 10, ordinal, 0, 0))
                    zipped.writestr(member, close.encoded(payload))
                raw = stream.getvalue()
            debit["artifact_sha256"] = close.digest(raw)
            item = dict(id=aid, name=f"a1-managed-ohlcv-{rid}", expired=False, created_at=failed["updated_at"],
                        digest="sha256:" + close.digest(raw), size_in_bytes=len(raw), workflow_run=dict(
                            id=rid, head_sha=head, head_branch="master", repository_id=1, head_repository_id=1))
            f.objects.update({f"{close.REPO}/actions/runs/{rid}": failed,
                              f"{close.REPO}/actions/runs/{rid}/jobs?per_page=100": dict(total_count=1, jobs=[job]),
                              f"{close.REPO}/actions/runs/{rid}/artifacts?per_page=100": dict(
                                  total_count=1, artifacts=[item])})
            f.refusals.append(failed)
            f.archives[aid] = raw
            debit_origins.append((head, debit))
        f.history.update(total_count=1 + len(f.refusals), workflow_runs=[*reversed(f.refusals), parent])
        query = close.urlencode(dict(created=">=" + original["not_before"], per_page=100))
        f.objects[f"{close.REPO}/actions/workflows/{runtime.WORKFLOW}/runs?{query}"] = f.history
        f.debits = [dict(proof) for _, proof in debit_origins]
        renewal.update(parent_control_sha256=runtime.sha({k: v for k, v in original.items() if k != "approval_reference"}),
                       post_parent_unmetered_debit=f.debits[0] if len(f.debits) == 1 else list(f.debits))
        f.debit_origins = {target_session: dict(
            origin, refusals=tuple(debit_origins[:len(origin["refusals"])]),
            parent_control_sha256=renewal["parent_control_sha256"],
            parent_checkpoint_sha256=spec["parent_checkpoint"]["sha256"],
            parent_reservation_sha256=spec["parent_reservation"]["sha256"],
        )}
        f.comment.update(created_at="2026-12-11T03:31:00Z", updated_at="2026-12-11T03:31:00Z")

        def sign_fixture(debit_count=len(f.debits)):
            reserve = renewal["additional_allowance"]
            opening = {k: original["cumulative_ceiling"][k] + debit_count * reserve[k] for k in runtime.TOTAL_KEYS}
            child.update(opening_usage=opening, cumulative_ceiling={k: n + reserve[k] for k, n in opening.items()})
            renewal.update(carried_opening_usage=deepcopy(opening), parent_reservations_sha256=runtime.sha([
                {k: run.get(k) for k in close.RUN_ACCOUNTING_FIELDS}
                for run in sorted(f.history["workflow_runs"], key=lambda run: run["id"])]))
            f.record.update(control_sha256=runtime.sha({k: v for k, v in child.items() if k != "approval_reference"}),
                            expires_at=child["expires_at"], budget_renewal_sha256=runtime.sha(renewal))
            f.comment["body"] = runtime.TAG + close.encoded(f.record).decode()

        def account():
            return close.continuation_accounting(child, original, f.objects.__getitem__, parent["id"],
                                                now=close.utc("2026-12-11T04:00:00Z"),
                                                read_artifact=f.archives.__getitem__)

        f.sign_fixture, f.account = sign_fixture, account
        sign_fixture()
        if "history_sha256" in origin:
            f.debit_origins[target_session]["history_sha256"] = close.renewal_history_sha256(
                [parent, *f.refusals[:len(origin["refusals"])]])
        if additional:
            f.objects[f"{close.REPO}/branches/master"] = dict(protected=True, commit=dict(sha=HEAD))
            for index, (head, _) in enumerate(additional):
                f.objects[f"{close.REPO}/compare/{head}...{HEAD}?per_page=1"] = dict(
                    status="ahead", merge_base_commit=dict(sha=head))
                version = producer_versions[index] if producer_versions else 0
                for path, sha in origin["repeatable_producer_blobs"][version].items():
                    f.objects[f"{close.REPO}/contents/{path}?ref={head}"] = dict(
                        type="file", path=path, sha=sha)
        return f

    def test_unmetered_full_debit_preserves_parent_and_only_adds_one_child_slot(self):
        for session in ("2026-12-08", "2026-12-10"):
            f = self.unmetered_debit_fixture(session)
            parent = deepcopy(f.original)
            renewal = f.child["budget_renewal"]
            with self.subTest(session=session), patch.dict(close.UNMETERED_DEBIT_ORIGINS, f.debit_origins):
                f.account()
                self.assertEqual(f.original, parent)
                for key, amount in renewal["additional_allowance"].items():
                    self.assertEqual(f.child["opening_usage"][key] - parent["cumulative_ceiling"][key],
                                     len(f.debits) * amount)
                    self.assertEqual(f.child["cumulative_ceiling"][key] - f.child["opening_usage"][key], amount)
                for charged in (len(f.debits) - 1, len(f.debits) + 1):
                    with self.subTest(charged=charged):
                        f.sign_fixture(debit_count=charged)
                        with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_ACCOUNTING$"):
                            f.account()

    def test_unmetered_debit_rejects_missing_duplicate_and_second_child(self):
        for session in ("2026-12-08", "2026-12-10"):
            f = self.unmetered_debit_fixture(session)
            runs = [f.run, *f.refusals]
            first, last = f.refusals[0], f.refusals[-1]
            second_child = dict(f.run, id=last["id"] + 1, created_at="2026-12-11T02:30:00Z",
                                updated_at="2026-12-11T03:00:00Z")
            for history, reason in (
                (runs[:-1], "MANAGED_BUDGET_RENEWAL_ACCOUNTING"),
                ([*runs, last], "MANAGED_REVIEWED_CLOSE_ACCOUNTING"),
                ([*runs, second_child], "MANAGED_BUDGET_RENEWAL_ACCOUNTING"),
                ([*runs[:-1], dict(last, id=second_child["id"])], "MANAGED_BUDGET_RENEWAL_ACCOUNTING"),
                ([*runs[:-1], dict(last, head_sha="0" * 40)], "MANAGED_BUDGET_RENEWAL_ACCOUNTING"),
                ([*runs[:-1], dict(last, run_attempt=2)], "MANAGED_REVIEWED_CLOSE_ACCOUNTING"),
                ([f.run, dict(first, created_at="2026-12-10T05:00:00Z"), *runs[2:]],
                 "MANAGED_BUDGET_RENEWAL_ACCOUNTING"),
            ):
                with self.subTest(session=session, reason=reason, runs=len(history)):
                    with patch.dict(close.UNMETERED_DEBIT_ORIGINS, f.debit_origins):
                        f.history.update(workflow_runs=history, total_count=len(history))
                        f.sign_fixture()
                        with self.assertRaisesRegex(close.Refused, f"^{reason}$"):
                            f.account()

    def test_unmetered_debit_binds_target_artifact_and_owner(self):
        for session, other_session in (("2026-12-08", "2026-12-10"), ("2026-12-10", "2026-12-08")):
            f = self.unmetered_debit_fixture(session)
            renewal, spec = f.child["budget_renewal"], f.child["reviewed_close_continuation"]
            proof = f.debits[-1]
            with self.subTest(session=session), patch.dict(close.UNMETERED_DEBIT_ORIGINS, f.debit_origins):
                with patch.dict(spec, target_session=other_session):
                    with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_UNMETERED_DEBIT$"):
                        f.account()
                for ref_key in ("parent_reservation", "parent_checkpoint"):
                    with patch.dict(spec[ref_key], sha256="f" * 64):
                        with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_UNMETERED_DEBIT$"):
                            f.account()
                for debit in f.debits:
                    with patch.dict(debit, job_id=debit["job_id"] + 1):
                        with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_UNMETERED_DEBIT$"):
                            f.account()
                    with patch.dict(f.archives, {debit["artifact_id"]: b"modified artifact"}):
                        with self.assertRaisesRegex(close.Refused, "^A1_CLOSE_METER_HASH$"):
                            f.account()
                with patch.dict(renewal, post_parent_refusal=proof):
                    with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_REFUSAL$"):
                        f.account()
                with patch.dict(f.record):
                    f.record.pop("budget_renewal_sha256")
                    f.comment["body"] = close.managed.TAG + close.encoded(f.record).decode()
                    with self.assertRaisesRegex(close.Refused, "^MANAGED_OWNER_SCOPE$"):
                        f.account()

    def test_dec10_worker_checks_event_and_start_before_credentials(self):
        runtime = close.managed
        cases = (
            ("2026-12-10", "schedule", -1, False, False, "MANAGED_RENEWAL_MANUAL_ONLY"),
            ("2026-12-10", "workflow_dispatch", 0, False, False, "MANAGED_RENEWAL_START_WINDOW"),
            ("2026-12-10", "workflow_dispatch", 1, False, False, "MANAGED_RENEWAL_START_WINDOW"),
            ("2026-12-10", "workflow_dispatch", 5399, False, False, "MANAGED_RENEWAL_START_WINDOW"),
            ("2026-12-10", "workflow_dispatch", 5400, False, False, "MANAGED_WINDOW"),
            ("2026-12-10", "workflow_dispatch", -1, True, False, "MANAGED_RENEWAL_START_WINDOW"),
            ("2026-12-10", "workflow_dispatch", -1, False, True, "MANAGED_HISTORY_INCOMPLETE_OR_BUDGET"),
            ("2026-12-10", "workflow_dispatch", -1, False, False, None),
            ("2026-12-08", "schedule", 1, False, False, None),
        )
        for session, event, offset, delayed, extra_run, reason in cases:
            with self.subTest(session=session, event=event, offset=offset, delayed=delayed, extra_run=extra_run):
                f = self.unmetered_debit_fixture(session)
                cutoff = close.utc(f.child["expires_at"]) - timedelta(seconds=runtime.JOB_RESERVATION_SECONDS)
                now = cutoff + timedelta(seconds=offset)
                f.child["credential_binding"] = runtime.digest(b"test-key\0test-secret")
                f.sign_fixture()
                context = dict(run_id=980, head=HEAD, event=event, attempt=1)
                child_run = dict(id=context["run_id"], event=event, run_attempt=1, head_branch="master",
                                 status="in_progress", created_at=now.isoformat())
                runs = [child_run, dict(child_run, id=979, event="schedule")] if extra_run else [child_run]
                drive = SimpleNamespace(owner="fixture-owner", free=2 * 1024**3, root_id="fixture-root",
                                        check=lambda *args: None)
                clock = lambda: now

                def finish_metadata(*_):
                    nonlocal now
                    if delayed:
                        now = cutoff

                def hosted(path):
                    if path.startswith(f"{close.REPO}/actions/workflows/{runtime.WORKFLOW}/runs?"):
                        return dict(total_count=len(runs), workflow_runs=runs)
                    return f.objects[path]

                with (tempfile.TemporaryDirectory() as directory,
                      patch.dict(close.UNMETERED_DEBIT_ORIGINS, f.debit_origins),
                      patch.dict("os.environ", {"A1_MANAGED_OHLCV_CONTROL": close.encoded(f.child).decode(),
                                                "ALPACA_API_KEY": "test-key", "ALPACA_API_SECRET": "test-secret"},
                                 clear=True),
                      patch.object(runtime.os, "getenv", wraps=runtime.os.getenv) as getenv,
                      patch.object(runtime.managed, "load", side_effect=[
                          ({"automatic_capture_enabled": True}, "f" * 64), ({}, INVENTORY)]),
                      patch.object(runtime.managed, "inventory_rows"),
                      patch.object(runtime.managed, "policy_rows"),
                      patch.object(runtime.managed, "transition"),
                      patch.object(runtime, "context_from_env", return_value=context),
                      patch.object(runtime, "deployed_source", return_value=close.utc(f.child["not_before"])),
                      patch.object(runtime, "source_history_fence", side_effect=finish_metadata),
                      patch.object(runtime.campaign, "RuntimeMeter") as meter,
                      patch.object(runtime, "rights_and_bootstrap"),
                      patch.object(runtime, "execute", return_value={"status": "COMPLETE"}) as execute):
                    root = Path(directory)
                    args = SimpleNamespace(policy=root / "policy.json", inventory=root / "inventory.json",
                                           output=root / "result.json", meter=root / "meter.json")
                    if reason is not None:
                        with self.assertRaisesRegex(close.Refused, f"^{reason}$"):
                            runtime.run(args, gh=hosted, drive_factory=lambda *a, **kw: self.fail("Drive access"),
                                        clock=clock)
                        self.assertFalse(getenv.called)
                        meter.assert_not_called()
                        execute.assert_not_called()
                    else:
                        self.assertEqual(runtime.run(args, gh=hosted, drive_factory=lambda *a, **kw: drive,
                                                     clock=clock)["status"], "COMPLETE")
                        execute.assert_called_once()

    def test_dec10_worker_rechecks_after_parent_read_before_reservation(self):
        runtime = close.managed
        f = self.unmetered_debit_fixture("2026-12-10")
        child = f.child
        cutoff = close.utc(child["expires_at"]) - timedelta(seconds=runtime.JOB_RESERVATION_SECONDS)
        early = cutoff - timedelta(seconds=1)
        gate = dict(ready=True, session_date="2026-12-10", checked_at_utc=early.isoformat())
        context = dict(run_id=980, head=HEAD, event="workflow_dispatch")
        policy = dict(active_tickers=set(child["execution_tickers"]) - {"QQQ"}, watch_tickers=[])

        class ReservationReached(Exception):
            pass

        for reservation_time in (early, cutoff, cutoff + timedelta(seconds=1)):
            with self.subTest(reservation_time=reservation_time):
                now = early

                def verify_parent(*args, **kwargs):
                    nonlocal now
                    now = reservation_time
                    return {"nontrading": {"AES": {}, "TECH": {}}}

                with (patch.object(runtime, "journal_rows", return_value=[]),
                      patch.object(close, "reviewed_continuation", side_effect=verify_parent),
                      patch.object(runtime.capture, "persist_object", side_effect=ReservationReached) as persist):
                    meter = SimpleNamespace(guard_drive_create=lambda _: nullcontext())
                    args = (child, "a" * 64, policy, {}, [{"id": context["run_id"]}],
                            object(), meter, context, "test-key", "test-secret")
                    if reservation_time < cutoff:
                        with self.assertRaises(ReservationReached):
                            runtime.execute(*args, clock=lambda: now, market_preflight=gate)
                        self.assertEqual(close.decode(persist.call_args.args[2])["created_at"], early.isoformat())
                    else:
                        with self.assertRaisesRegex(close.Refused, "^MANAGED_RENEWAL_START_WINDOW$"):
                            runtime.execute(*args, clock=lambda: now, market_preflight=gate)
                        persist.assert_not_called()

    def test_dec10_guards_real_drive_post_and_reservation_readback(self):
        runtime = close.managed
        child = self.unmetered_debit_fixture("2026-12-10").child
        child["per_run_allowance"] = dict(provider_gets=10, drive_requests=60,
                                          drive_bytes=40_000_000, storage_bytes=100_000)
        cutoff = close.utc(child["expires_at"]) - timedelta(seconds=runtime.JOB_RESERVATION_SECONDS)
        early = cutoff - timedelta(seconds=1)
        day = "2026-12-10"
        folder = child["journal_folder_id"]
        context = dict(run_id=980, head=HEAD, event="workflow_dispatch")
        policy = dict(active_tickers=set(child["execution_tickers"]) - {"QQQ"}, watch_tickers=[])
        gate = dict(ready=True, session_date=day, checked_at_utc=early.isoformat())
        reviewed = dict(nontrading={"AES": {}, "TECH": {}}, expires_at=child["expires_at"])
        prices = dict.fromkeys(set(child["execution_tickers"]) - reviewed["nontrading"].keys(), day)
        base = dict(schema="a1-managed-run-checkpoint-v1", control_sha256="a" * 64,
                    run_id=context["run_id"], slot=1, source_sha=context["head"])
        reservation = runtime.encoded(dict(base, state="RESERVED", parent_sha256=None,
                       reserved_allowance=child["per_run_allowance"], created_at=early.isoformat()))

        class Reply(io.BytesIO):
            status = 200
            fp = SimpleNamespace(raw=SimpleNamespace(_sock=SimpleNamespace(settimeout=lambda _: None)))

        for delay, reuse, expected in (
                ("lookup", False, []), ("folder", False, []),
                ("readback", False, ["RESERVED", "BLOCKED"]),
                ("readback", True, ["BLOCKED"]),
                (None, False, ["RESERVED", "COMPLETE"]), (None, True, ["COMPLETE"])):
            with self.subTest(delay=delay, reuse=reuse):
                now = early
                existing = {"fixture-file-1": reservation} if reuse else {}
                posted = []
                drive = runtime.OwnerDrive.__new__(runtime.OwnerDrive)
                drive.root_id, drive.owner = "fixture-root-id", "fixture-owner"
                drive.token, drive.free = "fixture-oauth-token", 2 * 1024**3
                drive.token_expiry = datetime.now(timezone.utc) + timedelta(hours=1)

                def open_request(request, **unused):
                    nonlocal now
                    url = urlsplit(request.full_url)
                    self.assertEqual(url.netloc, "www.googleapis.com")
                    if request.get_method() == "POST":
                        self.assertEqual(url.path, "/upload/drive/v3/files")
                        raw = request.data.split(b"application/octet-stream\r\n\r\n", 1)[1].rsplit(b"\r\n--r1000-", 1)[0]
                        posted.append(close.decode(raw))
                        file_id = f"fixture-file-{len(existing) + 1}"
                        existing[file_id] = raw
                        return Reply(runtime.encoded({"id": file_id}))
                    query = parse_qs(url.query)
                    if url.path == "/drive/v3/files":
                        names = [{"id": file_id, "name": runtime.digest(raw) + ".json"}
                                 for file_id, raw in existing.items()]
                        requested = query["q"][0].split("'")[1]
                        if delay == "lookup":
                            now = cutoff
                        return Reply(runtime.encoded({"files": [row for row in names if row["name"] == requested]}))
                    file_id = url.path.rsplit("/", 1)[-1]
                    if query.get("alt") == ["media"]:
                        raw = existing[file_id]
                        if delay == "readback" and close.decode(raw)["state"] == "RESERVED":
                            now = cutoff
                        return Reply(raw)
                    if delay == "folder" and file_id == folder:
                        now = cutoff
                    return Reply(runtime.encoded(dict(id=file_id, trashed=False, shared=False,
                        parents=[drive.root_id if file_id == folder else folder],
                        mimeType="application/vnd.google-apps.folder" if file_id == folder else "application/json",
                        permissions=[dict(type="user", role="owner", id=drive.owner)])))

                with (tempfile.TemporaryDirectory() as directory,
                      patch.object(runtime, "journal_rows", return_value=[]),
                      patch.object(close, "reviewed_continuation", return_value=reviewed),
                      patch.object(runtime, "collect_groups", return_value=(prices, {}, [], [], len(prices) * 2))
                      as collect):
                    meter = runtime.campaign.RuntimeMeter(child["per_run_allowance"], Path(directory) / "meter.json",
                        child["expires_at"], {"parent_checkpoint_sha256": None, "examined_before": 0},
                        clock=lambda: now, opener=SimpleNamespace(open=open_request))
                    drive.meter = meter
                    args = (child, "a" * 64, policy, {}, [{"id": context["run_id"]}],
                            drive, meter, context, "test-key", "test-secret")
                    if delay is not None:
                        with self.assertRaisesRegex(close.Refused, "^MANAGED_RENEWAL_START_WINDOW$"):
                            runtime.execute(*args, clock=lambda: now, market_preflight=gate)
                        collect.assert_not_called()
                        self.assertIsNone(meter.last_transport_failure)
                    else:
                        self.assertEqual(runtime.execute(*args, clock=lambda: now,
                                                        market_preflight=gate)["status"], "REFRESH_CHECKPOINT_VERIFIED")
                        collect.assert_called_once()
                    self.assertEqual([row["state"] for row in posted], expected)
                    if expected and expected[-1] == "BLOCKED":
                        self.assertEqual(posted[-1]["reason"], "MANAGED_RENEWAL_START_WINDOW")
                        self.assertEqual(posted[-1]["parent_sha256"], runtime.digest(reservation))
                    self.assertIsNone(meter.drive_create_check)

    def test_unmetered_four_refusals_cannot_be_omitted_reordered_or_mixed(self):
        f = self.unmetered_debit_fixture("2026-12-10")
        first, second, third, fourth = f.debits
        renewal = f.child["budget_renewal"]
        invalid_proofs = (
            first,
            [first, second],
            [first, second, third],
            [first, second, fourth],
            [first, third, second, fourth],
            [first, second, fourth, third],
            [first, second, second, fourth],
            [first, second, third, third],
            [first, second, dict(third, artifact_id=second["artifact_id"]), fourth],
            [first, second, third, dict(fourth, artifact_id=third["artifact_id"])],
        )
        with patch.dict(close.UNMETERED_DEBIT_ORIGINS, f.debit_origins):
            for invalid in invalid_proofs:
                with self.subTest(invalid=invalid), patch.dict(renewal, post_parent_unmetered_debit=invalid):
                    with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_UNMETERED_DEBIT$"):
                        f.account()
            for prior, current in zip(f.debits, f.debits[1:]):
                with self.subTest(proof=current), patch.dict(
                        f.archives, {current["artifact_id"]: f.archives[prior["artifact_id"]]}):
                    with self.assertRaisesRegex(close.Refused, "^A1_CLOSE_METER_HASH$"):
                        f.account()

            for index in (2, 3):
                run = f.refusals[index]
                prior = f.refusals[index - 1]
                premature = dict(run, created_at="2026-12-10T14:55:00Z",
                                 updated_at="2026-12-10T15:00:00Z")
                overlapping = dict(run, created_at=prior["created_at"])
                for misplaced in (premature, overlapping):
                    with self.subTest(index=index, created_at=misplaced["created_at"]):
                        runs = list(f.refusals)
                        runs[index] = misplaced
                        f.history.update(workflow_runs=[f.run, *runs], total_count=1 + len(runs))
                        f.sign_fixture()
                        with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_ACCOUNTING$"):
                            f.account()

    def test_unmetered_pinned_history_rejects_changed_clock_after_resigning(self):
        session = "2026-12-10"
        f = self.unmetered_debit_fixture(session)
        origin = f.debit_origins[session]
        last = f.refusals[-1]
        with patch.dict(close.UNMETERED_DEBIT_ORIGINS, f.debit_origins):
            f.account()
            with patch.dict(last, updated_at="2026-12-10T17:51:37Z"):
                f.sign_fixture()
                self.assertNotEqual(f.child["budget_renewal"]["parent_reservations_sha256"],
                                    origin["history_sha256"])
                with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_ACCOUNTING$"):
                    f.account()

    def test_dec10_repeated_refusals_require_each_full_debit_and_fresh_grant(self):
        for count in (1, 2):
            f = self.unmetered_debit_fixture("2026-12-10", repeat=count)
            prior_ceiling = deepcopy(f.original["cumulative_ceiling"])
            renewal = f.child["budget_renewal"]
            reserve = renewal["additional_allowance"]
            with self.subTest(count=count), patch.dict(close.UNMETERED_DEBIT_ORIGINS, f.debit_origins):
                f.account()
                for key, value in reserve.items():
                    self.assertEqual(f.child["opening_usage"][key], prior_ceiling[key] + len(f.debits) * value)
                    self.assertEqual(f.child["cumulative_ceiling"][key], f.child["opening_usage"][key] + value)
                self.assertEqual(f.original["cumulative_ceiling"], prior_ceiling)

                f.sign_fixture(len(f.debits) - 1)
                with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_ACCOUNTING$"):
                    f.account()
                f.sign_fixture()
                with patch.dict(renewal, post_parent_unmetered_debit=list(f.debits)):
                    renewal["post_parent_unmetered_debit"][-1] = dict(f.debits[-1], artifact_sha256="0" * 64)
                    with self.assertRaisesRegex(close.Refused, "^MANAGED_OWNER_SCOPE$"):
                        f.account()
                    f.sign_fixture()
                    with self.assertRaisesRegex(close.Refused, "^A1_CLOSE_ORIGINAL_ARTIFACT$"):
                        f.account()

    def test_dec10_repeated_refusals_reject_invalid_census_or_cross_run_proof(self):
        f = self.unmetered_debit_fixture("2026-12-10", repeat=2, producer_versions=(0, 1))
        renewal = f.child["budget_renewal"]
        sixth, seventh = f.refusals[-2:]
        good_runs = list(f.history["workflow_runs"])
        with patch.dict(close.UNMETERED_DEBIT_ORIGINS, f.debit_origins):
            for invalid in (f.debits[:-1], [*f.debits[:-2], f.debits[-1], f.debits[-2]]):
                with self.subTest(invalid=invalid), patch.dict(renewal, post_parent_unmetered_debit=invalid):
                    f.sign_fixture()
                    with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_ACCOUNTING$"):
                        f.account()
            with patch.dict(renewal, post_parent_unmetered_debit=[*f.debits[:-1], f.debits[-2]]):
                f.sign_fixture()
                with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_REFUSAL$"):
                    f.account()
            for changed in (dict(status="in_progress"), dict(run_attempt=2), dict(event="workflow_dispatch"),
                            dict(conclusion="success"), dict(created_at=sixth["created_at"])):
                new = dict(seventh, **changed)
                with self.subTest(changed=changed), patch.dict(f.history,
                        workflow_runs=[new if r["id"] == seventh["id"] else r for r in good_runs]):
                    f.sign_fixture()
                    with self.assertRaisesRegex(close.Refused,
                            "^MANAGED_(REVIEWED_CLOSE|BUDGET_RENEWAL)_ACCOUNTING$"):
                        f.account()
            with patch.dict(f.history, total_count=len(good_runs) + 1):
                with self.assertRaisesRegex(close.Refused, "^MANAGED_REVIEWED_CLOSE_ACCOUNTING$"):
                    f.account()

            f.sign_fixture()
            hosted = f"{close.REPO}/actions/runs/{seventh['id']}"
            with patch.dict(f.objects, {hosted: sixth}):
                with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_REFUSAL$"):
                    f.account()
            with patch.dict(f.archives, {f.debits[-1]["artifact_id"]: f.archives[f.debits[-2]["artifact_id"]]}):
                with self.assertRaisesRegex(close.Refused, "^A1_CLOSE_METER_HASH$"):
                    f.account()

    def test_dec10_repeated_refusals_require_protected_ancestry_and_reviewed_producer(self):
        f = self.unmetered_debit_fixture("2026-12-10", repeat=2, producer_versions=(0, 1))
        head = f.refusals[-1]["head_sha"]
        branch = f"{close.REPO}/branches/master"
        compare = f"{close.REPO}/compare/{head}...{HEAD}?per_page=1"
        with patch.dict(close.UNMETERED_DEBIT_ORIGINS, f.debit_origins):
            f.account()
            for endpoint, replacement in (
                (branch, dict(protected=False, commit=dict(sha=HEAD))),
                (compare, dict(status="diverged", merge_base_commit=dict(sha=head))),
                (compare, dict(status="ahead", merge_base_commit=dict(sha=HEAD))),
            ):
                with self.subTest(endpoint=endpoint), patch.dict(f.objects, {endpoint: replacement}):
                    with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_REFUSAL_PRODUCER$"):
                        f.account()
            for path in f.debit_origins["2026-12-10"]["repeatable_producer_blobs"][1]:
                endpoint = f"{close.REPO}/contents/{path}?ref={head}"
                with self.subTest(path=path), patch.dict(f.objects[endpoint], sha="0" * 40):
                    with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_REFUSAL_PRODUCER$"):
                        f.account()

    def test_dec10_repeated_refusals_reject_crossed_producer_tuples(self):
        f = self.unmetered_debit_fixture("2026-12-10", repeat=2, producer_versions=(0, 1))
        old, new = f.debit_origins["2026-12-10"]["repeatable_producer_blobs"]
        with patch.dict(close.UNMETERED_DEBIT_ORIGINS, f.debit_origins):
            f.account()
            for run, own, other in ((f.refusals[-2], old, new), (f.refusals[-1], new, old)):
                for path in own:
                    if own[path] == other[path]:
                        continue
                    endpoint = f"{close.REPO}/contents/{path}?ref={run['head_sha']}"
                    with self.subTest(run=run["id"], path=path), patch.dict(f.objects[endpoint], sha=other[path]):
                        with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_REFUSAL_PRODUCER$"):
                            f.account()

    def test_dec10_new_producer_still_requires_window_refusal(self):
        f = self.unmetered_debit_fixture("2026-12-10", repeat=1, producer_versions=(1,))
        run, proof = f.refusals[-1], f.debits[-1]
        endpoint = f"{close.REPO}/actions/runs/{run['id']}/artifacts?per_page=100"
        artifact = f.objects[endpoint]["artifacts"][0]
        with patch.dict(close.UNMETERED_DEBIT_ORIGINS, f.debit_origins):
            f.account()
            with io.BytesIO() as stream:
                with zipfile.ZipFile(stream, "w") as archive:
                    archive.writestr(zipfile.ZipInfo("managed_result.json"), close.encoded(dict(
                        status="BLOCKED", reason="MANAGED_OWNER_GRANT", collection_enabled=False,
                        source_admission=False, pit_verified=False, economic_authority=False)))
                changed = stream.getvalue()
            digest = close.digest(changed)
            with (patch.dict(proof, artifact_sha256=digest),
                  patch.dict(artifact, digest="sha256:" + digest, size_in_bytes=len(changed)),
                  patch.dict(f.archives, {proof["artifact_id"]: changed})):
                f.sign_fixture()
                with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_REFUSAL$"):
                    f.account()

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

    def same_session_fixture(self, *, duplicate_asset_id=False, network_recovery=False):
        runtime = close.managed
        if network_recovery:
            self.set_up_roster(first_prefix="A")
            self.control["per_run_allowance"]["drive_requests"] = 6000
        self.control["per_run_allowance"]["provider_gets"] = 1000
        baseline_session, session = "2026-12-03", "2026-12-04"
        document = {"fixture": "rights and opening review"}
        document_ref = ref(980, close.encoded(document))
        rights = dict(schema="a1-reviewed-account-rights-v1", credential_binding="2" * 64, provider="alpaca",
                      purpose="PRIVATE_NONCOMMERCIAL_RESEARCH", historical_sip_allowed=True,
                      private_retention_allowed=True, source_documents=[document_ref])
        f = self.renewal_complete_fixture(baseline_session, session, rights_ref=ref(981, close.encoded(rights)))
        f.put(980, document)
        f.put(981, rights)
        failed = f.child
        day = failed["reviewed_close_continuation"]["target_session"]
        failed.update(not_before="2026-12-05T00:00:00Z", expires_at="2026-12-05T12:00:00Z")
        now = "2026-12-05T08:00:00Z"
        f.now = close.utc(now)
        before_failure = "2026-12-05T02:10:00Z"
        blocked_at = "2026-12-05T02:40:00Z"
        asset_ids = {ticker: f"12345678-abcd-4321-1234-{index:012}" for index, ticker in enumerate(self.covered)}
        if duplicate_asset_id:
            asset_ids[self.covered[1]] = asset_ids[self.covered[0]]
        archive_metadata = {}
        f.requests = []

        def persist(drive, folder, raw, suffix):
            item = ref(len(f.proof_folders) + 10000, raw)
            self.files[item["file_id"]] = raw
            f.proof_folders[item["file_id"]] = folder
            archive_metadata[item["file_id"]] = dict(
                id=item["file_id"], name=item["sha256"] + suffix, size=str(item["bytes"]), parents=[folder],
                createdTime="2026-12-05T02:31:00Z")
            return item

        def asset_evidence(names, clock):
            records = []
            for name in names:
                raw = close.encoded(dict(symbol=name, id=asset_ids[name], exchange="NYSE",
                                        status="active", **{"class": "us_equity"}))
                records.append(dict(symbol=name, url="https://paper-api.alpaca.markets/v2/assets/" + name,
                                    collected_at_utc=clock, response_utf8=raw.decode(), sha256=close.digest(raw),
                                    http_status=200))
            return records

        def provider(url, **unused):
            query = parse_qs(urlsplit(url).query)
            names = query["symbols"][0].split(",")
            f.requests.append((query["start"][0][:10], query["adjustment"][0], set(names)))
            return close.encoded(dict(bars={name: [dict(t=query["start"][0], o=1, h=2, l=1, c=2, v=20)]
                                             for name in names}, next_page_token=None))

        def archive_groups(names, session, end, source_sha, config, clock):
            groups = []
            with (patch.object(runtime.capture, "persist_object", persist),
                  patch.object(runtime.capture, "request_pages", partial(runtime.capture.request_pages, pause=lambda _: None))):
                for index in range(0, len(names), 4):
                    group = names[index:index + 4]
                    refs, _, _, _ = runtime.capture.capture_one_group(
                        f.drive, config["private_data_folder_id"], group, session, end,
                        "fixture-key", "fixture-secret", INVENTORY, source_sha, get=provider,
                        scope=dict(task_key=config["task_key"], namespace="managed-refresh-v1", input_sha256=INVENTORY),
                        asset_evidence=asset_evidence(group, clock))
                    groups.append(refs)
            return groups

        # The COMPLETE chain binds exact membership locators. Give those locators realistic
        # provider originals and asset IDs so the recovery independently replays the baseline.
        baseline = archive_groups(self.covered, baseline_session, day, HEAD, f.original, "2026-12-03T00:01:00Z")
        old_parent_ref = failed["reviewed_close_continuation"]["parent_checkpoint"]
        old_parent = close.decode(self.files[old_parent_ref["file_id"]])
        for index, (group, refs) in enumerate(zip(old_parent["receipts"], baseline)):
            group.update(objects=refs)
            group["capture_membership_hint"]["capture_receipt_sha256"] = refs[-1]["sha256"]
            f.bootstrap["groups"][index]["receipt"] = refs[-1]
        new_parent_ref = f.put(1010, old_parent, f.original["journal_folder_id"])
        failed["reviewed_close_continuation"]["parent_checkpoint"] = new_parent_ref
        with zipfile.ZipFile(io.BytesIO(f.archives[920])) as zipped:
            old_meter = close.decode(zipped.read("managed_meter.json"))
            outcome = close.decode(zipped.read("managed_result.json"))
        old_meter["managed_checkpoint_sha256"] = outcome["checkpoint_sha256"] = new_parent_ref["sha256"]

        def artifact(run_id, artifact_id, meter, result):
            stream = io.BytesIO()
            with zipfile.ZipFile(stream, "w") as zipped:
                # ZipInfo has a fixed date: the same content must give the same SHA when a test builds it again later.
                for name, payload in (("managed_meter.json", meter), ("managed_result.json", result)):
                    zipped.writestr(zipfile.ZipInfo(name), close.encoded(payload), zipfile.ZIP_DEFLATED)
            body = stream.getvalue()
            sha = close.digest(body)
            f.archives[artifact_id] = body
            f.objects[f"{close.REPO}/actions/runs/{run_id}/artifacts?per_page=100"] = dict(total_count=1, artifacts=[
                dict(id=artifact_id, name=f"a1-managed-ohlcv-{run_id}", expired=False,
                     size_in_bytes=len(body), digest="sha256:" + sha)])
            return sha

        failed["reviewed_close_continuation"]["artifact_sha256"] = artifact(900, 920, old_meter, outcome)
        failed["budget_renewal"]["parent_checkpoint_sha256"] = new_parent_ref["sha256"]

        def grant(control, comment_id, created):
            record = dict(f.record, control_sha256=runtime.sha({k: v for k, v in control.items()
                if k != "approval_reference"}), expires_at=control["expires_at"],
                opening_evidence_sha256=control["opening_evidence_sha256"],
                budget_renewal_sha256=runtime.sha(control["budget_renewal"]))
            if "same_session_recovery" in control:
                record["same_session_recovery_sha256"] = runtime.sha(control["same_session_recovery"])
            comment = dict(f.comment, id=comment_id, created_at=created, updated_at=created,
                           body=runtime.TAG + close.encoded(record).decode())
            f.objects[f"{close.REPO}/issues/comments/{comment_id}"] = comment
            return record["control_sha256"]

        failed_sha = grant(failed, 20, "2026-12-05T00:01:00Z")
        blocked_run = dict(f.run, id=901, event="workflow_dispatch", conclusion="failure", head_sha="b" * 40,
                           created_at=before_failure, updated_at="2026-12-05T02:45:00Z")
        binding = dict(schema="a1-managed-run-checkpoint-v1", run_id=901, source_sha=blocked_run["head_sha"],
                       control_sha256=failed_sha, slot=1)
        reserved = dict(binding, state="RESERVED", parent_sha256=None, reserved_allowance=failed["per_run_allowance"],
                        created_at="2026-12-05T02:30:00Z")
        reserve_ref = f.put(1011, reserved, failed["journal_folder_id"])
        failed_close = close.reviewed_continuation(f.drive, f.objects.__getitem__, failed, f.bootstrap,
                                                    day, lambda: f.now, f.archives.__getitem__)
        block_ref = f.put(1012, dict(binding, parent_sha256=reserve_ref["sha256"], state="BLOCKED",
            coverage_updates={}, held={}, receipts=[], reason="MANAGED_INTERRUPTED",
            completed_at=blocked_at, reviewed_close_continuation=failed_close), failed["journal_folder_id"])
        meter = dict(self.meter, status="BLOCKED", reason="MANAGED_RUN_BLOCKED", run_id=901,
                     checkpoint_sha256=None,
                     source_sha=blocked_run["head_sha"], managed_control_sha256=failed_sha,
                     managed_worker_started_at=before_failure, managed_worker_deadline="2026-12-05T03:10:00Z",
                     last_transport_failure=dict(http_status=500, method="POST", phase="HEADER_OPEN",
                                                 request_category="DRIVE_CREATE"))
        meter["usage"]["provider_gets"] = 792
        blocked_result = dict(status="BLOCKED", reason="HTTP_ERROR", collection_enabled=False)
        retained = 524
        if network_recovery:
            meter["last_transport_failure"] = dict(
                http_status=None, method="GET", phase="HEADER_OPEN", request_category="DRIVE_MEDIA",
                request_ordinal=2272)
            meter["usage"].update(provider_gets=294, drive_requests=1983)
            blocked_result["reason"] = "NETWORK"
            retained = close.DEC08_RECOVERY_RETAINED_PRICES
        failed_artifact_sha = artifact(901, 921, meter, blocked_result)
        end = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
        old_refs = archive_groups(self.covered[:retained], day, end, blocked_run["head_sha"],
                                  failed, "2026-12-05T02:30:30Z")
        f.manifest = dict(schema="a1-managed-same-session-retained-groups-v1", session=day,
                          run_id=901, groups=old_refs)
        child = deepcopy(failed)
        child.update(task_key="R1000-FIXTURE-SAME-SESSION-RECOVERY", not_before="2026-12-05T07:00:00Z",
                     journal_folder_id="private-fixture-same-session", approval_reference=runtime.managed.A0 +
                     "#issuecomment-21", opening_usage=deepcopy(failed["cumulative_ceiling"]))
        child["same_session_recovery"] = dict(schema="a1-managed-same-session-recovery-v1",
            failed_control=f.put(1013, failed), failed_reservation=reserve_ref, failed_checkpoint=block_ref,
            failed_artifact_id=921, failed_artifact_sha256=failed_artifact_sha,
            failed_meter_sha256=close.digest(close.encoded(meter)), retained_manifest=f.put(1014, f.manifest))
        fields = ("id", "run_attempt", "head_sha", "status", "conclusion", "created_at", "updated_at")
        child["budget_renewal"].update(parent_control_sha256=failed_sha, parent_checkpoint_sha256=block_ref["sha256"],
            parent_reservations_sha256=runtime.sha([{k: blocked_run[k] for k in fields}]),
            carried_opening_usage=deepcopy(child["opening_usage"]))
        child["cumulative_ceiling"] = {k: v + child["budget_renewal"]["additional_allowance"][k]
                                       for k, v in child["opening_usage"].items()}
        child["opening_evidence_ref"] = f.put(1020, dict(schema="a1-managed-opening-accounting-v1",
            original_campaigns_unchanged=True, unresolved_costs_reserved=True, source_documents=[document_ref],
            **{key: child[key] for key in ("opening_usage", "credential_binding", "source_history_sha256")}))
        child["opening_evidence_sha256"] = child["opening_evidence_ref"]["sha256"]
        f.bootstrap.update(schema="a1-managed-reuse-bootstrap-v1",
                           **{key: child[key] for key in ("opening_usage", "opening_evidence_sha256", "inventory_sha256")})
        child["bootstrap_ref"] = f.put(1021, f.bootstrap)
        f.child_sha = grant(child, 21, "2026-12-05T07:01:00Z")
        current_run = dict(blocked_run, id=902, conclusion=None, status="in_progress", head_sha="c" * 40,
                           created_at="2026-12-05T07:59:00Z", updated_at=now)
        for run, started in ((blocked_run, before_failure), (current_run, now)):
            f.objects[f"{close.REPO}/actions/runs/{run['id']}"] = run
            f.objects[f"{close.REPO}/actions/runs/{run['id']}/jobs?per_page=100"] = dict(total_count=2, jobs=[
                dict(name=runtime.JOB, id=run["id"] + 100, status=run["status"], conclusion=run["conclusion"],
                     started_at=started, completed_at=run["updated_at"]),
                dict(name="daily_update", conclusion="skipped")])
        f.history.update(total_count=3, workflow_runs=[f.run, blocked_run, current_run])
        query = close.urlencode(dict(created=">=" + failed["not_before"], per_page=100))
        f.carry_history = dict(total_count=2, workflow_runs=[blocked_run, current_run])
        f.objects[f"{close.REPO}/actions/workflows/{runtime.WORKFLOW}/runs?{query}"] = f.carry_history

        def check(fid, parent=None, folder=True):
            if fid in (child["journal_folder_id"], failed["journal_folder_id"], f.original["journal_folder_id"]):
                close.require(parent == f.drive.root_id, "FIXTURE_PRIVATE_PARENT")
            else:
                close.require(f.proof_folders.get(fid) == parent, "FIXTURE_PRIVATE_PARENT")

        def list_journal(url, **unused):
            query = parse_qs(urlsplit(url).query)["q"][0]
            return close.encoded(dict(files=[dict(id=fid, name=close.digest(self.files[fid]) + ".json",
                size=str(len(self.files[fid]))) for fid, folder in f.proof_folders.items()
                if folder in (child["journal_folder_id"], failed["journal_folder_id"]) and folder in query]))

        f.drive.check = check
        f.drive.owner = "fixture-owner"
        for key in ("evidence_folder_id", "private_data_folder_id"):
            f.proof_folders[child[key]] = f.drive.root_id
        f.drive.get = lambda path, _: archive_metadata[path.split("/")[-1]]
        f.drive.request = list_journal
        f.gh = f.objects.__getitem__
        f.prepare = lambda: close.prepare_same_session_recovery(f.drive, f.gh, child, f.bootstrap, day,
                                                               lambda: f.now, f.archives.__getitem__)
        f.regenerate_manifest = lambda: (child["same_session_recovery"].update(retained_manifest=f.put(1015, f.manifest)),
                                         grant(child, 21, "2026-12-05T07:01:00Z"))
        f.asset_evidence, f.provider, f.persist = asset_evidence, provider, persist
        f.artifact, f.grant = artifact, grant
        f.rebind_meter = lambda: child["same_session_recovery"].update(
            failed_artifact_sha256=artifact(901, 921, meter, blocked_result),
            failed_meter_sha256=close.digest(close.encoded(meter)))
        f.failed_meter = meter
        if network_recovery:
            f.network_profile = dict(
                run_id=901, job_id=1001, session=day, source_sha=blocked_run["head_sha"],
                control_sha256=failed_sha, reservation_sha256=reserve_ref["sha256"],
                checkpoint_sha256=block_ref["sha256"], artifact_id=921, artifact_sha256=failed_artifact_sha,
                meter_sha256=close.digest(close.encoded(meter)))
            f.network_manifest_sha = child["same_session_recovery"]["retained_manifest"]["sha256"]
        f.current_run, f.child, f.failed, f.day = current_run, child, failed, day
        f.requests.clear()
        return f

    def execute_recovery_fixture(self, f):
        runtime = close.managed
        gate = dict(ready=True, session_date=f.day, checked_at_utc=f.now.isoformat())
        context = dict(run_id=902, head=f.current_run["head_sha"], event="workflow_dispatch")
        meter = SimpleNamespace(perform=f.provider, used={}, identity={}, save=lambda: None)
        with (patch.object(runtime, "expected_sessions", cache(runtime.expected_sessions)),
              patch.object(runtime, "capture_market_gate", return_value=gate),
              patch.object(runtime, "provider_endpoint_gate", return_value=gate),
              patch.object(runtime.capture, "persist_object", f.persist),
              patch.object(runtime.capture, "precheck_assets",
                           side_effect=lambda names, *args: f.asset_evidence(names, f.now.isoformat())) as precheck,
              patch.object(runtime.capture, "request_pages", partial(runtime.capture.request_pages, pause=lambda _: None)),
              patch.dict(runtime.os.environ, {"GITHUB_SHA": context["head"]})):
            with patch.object(close, "prepare_same_session_recovery", wraps=partial(
                    close.prepare_same_session_recovery, read_artifact=f.archives.__getitem__)):
                result = runtime.execute(f.child, f.child_sha, dict(active_tickers=self.scope, watch_tickers=[]),
                    f.bootstrap, [f.current_run], f.drive, meter, context, "fixture-key", "fixture-secret",
                    clock=lambda: f.now, market_preflight=gate, gh=f.gh)
            terminal = dict(runtime.journal_rows(f.drive, f.child))[result["checkpoint_sha256"]]
        f.current_run.update(status="completed", conclusion="success")
        job = f.objects[f"{close.REPO}/actions/runs/902/jobs?per_page=100"]["jobs"][0]
        job.update(status="completed", conclusion="success")
        f.result, f.terminal, f.precheck_calls = result, terminal, precheck.call_count

    def test_dec08_network_recovery_requests_only_the_missing_prices(self):
        runtime = close.managed
        f = self.same_session_fixture(network_recovery=True)
        with patch.multiple(close, DEC08_RECOVERY_ORIGIN=f.network_profile,
                            DEC08_RECOVERY_MANIFEST_SHA=f.network_manifest_sha):
            self.execute_recovery_fixture(f)
            with patch.object(runtime, "expected_sessions", cache(runtime.expected_sessions)):
                readback = close.verify_same_session_recovery_receipt(
                    f.drive, f.gh, f.child, f.bootstrap, f.terminal, f.archives.__getitem__)
        self.assertEqual(f.result["rows"], 1212)
        self.assertEqual(readback["retained_prices"], 192)
        self.assertEqual(readback["fresh_prices"], 414)
        self.assertEqual(readback["retained_groups"], 48)
        self.assertEqual(f.result["session_coverage"]["pending"], 0)
        self.assertEqual(f.precheck_calls, 104)
        for basis in ("raw", "split"):
            captured = [symbol for day, kind, symbols in f.requests if day == f.day and kind == basis
                        for symbol in symbols]
            self.assertEqual(sorted(captured), self.covered[192:])
            self.assertTrue({"SPY", "QQQ"} <= set(captured))
        self.assertEqual(f.terminal["reused"], self.covered[:192])
        self.assertEqual(f.terminal["coverage_updates"]["SPY"], f.day)
        self.assertEqual(f.terminal["coverage_updates"]["QQQ"], f.day)

    def test_dec08_network_recovery_rejects_changed_origin_or_manifest(self):
        f = self.same_session_fixture(network_recovery=True)
        with patch.multiple(close, DEC08_RECOVERY_ORIGIN=f.network_profile,
                            DEC08_RECOVERY_MANIFEST_SHA=f.network_manifest_sha):
            for changed in ("artifact", "transport", "duplicate", "missing"):
                with self.subTest(changed=changed):
                    if changed in {"artifact", "transport"}:
                        field = f.child["same_session_recovery"]
                        original = dict(field)
                        if changed == "artifact":
                            field["failed_artifact_sha256"] = "1" * 64
                            expected = "A1_CLOSE_ORIGINAL_ARTIFACT"
                        else:
                            f.failed_meter["last_transport_failure"].pop("http_status")
                            f.rebind_meter()
                            expected = "MANAGED_SAME_SESSION_DEC08_ORIGIN"
                        with self.assertRaisesRegex(close.Refused, expected):
                            f.prepare()
                        field.update(original)
                        if changed == "transport":
                            f.failed_meter["last_transport_failure"]["http_status"] = None
                            f.rebind_meter()
                    else:
                        original = list(f.manifest["groups"])
                        if changed == "duplicate":
                            f.manifest["groups"][-1] = f.manifest["groups"][0]
                        else:
                            f.manifest["groups"].pop()
                        f.regenerate_manifest()
                        with self.assertRaisesRegex(close.Refused, "MANAGED_SAME_SESSION_DEC08_MANIFEST"):
                            f.prepare()
                        f.manifest["groups"] = original
                        f.regenerate_manifest()
        self.assertEqual(f.requests, [])

    def test_same_session_execution_and_a4_readback(self):
        runtime = close.managed
        f = self.same_session_fixture()
        self.execute_recovery_fixture(f)
        result, terminal = f.result, f.terminal
        self.assertEqual(result["rows"], 1212)
        self.assertEqual(result["reused"], 524)
        self.assertEqual(result["valid_updated"], 82)
        self.assertEqual(result["session_coverage"]["current"], 606)
        self.assertEqual(result["session_coverage"]["official_nontrading"], 2)
        self.assertEqual(result["session_coverage"]["pending"], 0)
        self.assertEqual(f.precheck_calls, 21)
        self.assertEqual(len(f.requests), 42)
        for basis in ("raw", "split"):
            captured = [name for day, kind, names in f.requests if day == f.day and kind == basis for name in names]
            self.assertEqual(sorted(captured), self.covered[524:])
        self.assertEqual(terminal["coverage_updates"]["SPY"], f.day)
        self.assertEqual(terminal["coverage_updates"]["QQQ"], f.day)
        self.assertIsNone(terminal["receipts"][0]["collection_finished_at"])
        self.assertEqual(terminal["receipts"][131]["collection_finished_at"], f.now.isoformat())
        with patch.object(runtime, "expected_sessions", cache(runtime.expected_sessions)):
            proof = close.verify_same_session_recovery_receipt(f.drive, f.gh, f.child, f.bootstrap, terminal,
                                                               f.archives.__getitem__)
            self.assertEqual(proof["failed_run"]["source_sha"], "b" * 40)
            self.assertEqual(proof["recovery_run"]["source_sha"], "c" * 40)
            terminal["receipts"][131]["collection_started_at"] = "2026-12-05T07:00:00Z"
            with self.assertRaisesRegex(close.Refused, "MANAGED_SAME_SESSION_FRESH_CLOCK"):
                close.verify_same_session_recovery_receipt(f.drive, f.gh, f.child, f.bootstrap, terminal,
                                                           f.archives.__getitem__)

    def dec07_continuation_fixture(self, *, duplicate_asset_id=False):
        runtime = close.managed
        f = self.same_session_fixture(duplicate_asset_id=duplicate_asset_id)
        self.execute_recovery_fixture(f)
        prior, next_day = f.child, "2026-12-07"
        refs = {close.digest(self.files[fid]): dict(file_id=fid, sha256=close.digest(self.files[fid]),
                                                  bytes=len(self.files[fid]))
                for fid, folder in f.proof_folders.items() if folder == prior["journal_folder_id"]}
        checkpoint_ref = refs[f.result["checkpoint_sha256"]]
        reservation_ref = refs[f.terminal["parent_sha256"]]
        meter = dict(self.meter, status="COMPLETE", run_id=902, source_sha=f.current_run["head_sha"],
                     managed_control_sha256=f.child_sha, managed_checkpoint_sha256=checkpoint_ref["sha256"])
        artifact_sha = f.artifact(902, 922, meter, f.result)
        lifecycle = close.decode(self.files[prior["reviewed_close_continuation"]["target_lifecycle"]["file_id"]])
        witness = dict(lifecycle, session=next_day, observed_at="2026-12-07T21:10:00Z",
                       expires_at="2026-12-08T14:00:00Z",
                       lifecycle={key: dict(value, session=next_day) for key, value in lifecycle["lifecycle"].items()})
        child = deepcopy(prior)
        child.pop("same_session_recovery")
        child.update(journal_folder_id="private-fixture-dec07", not_before="2026-12-08T00:00:00Z",
                     expires_at="2026-12-08T12:00:00Z", opening_usage=deepcopy(prior["cumulative_ceiling"]),
                     approval_reference=runtime.managed.A0 + "#issuecomment-22",
                     reviewed_close_continuation=dict(artifact_id=922, artifact_sha256=artifact_sha,
                         parent_control=f.put(1018, prior), parent_reservation=reservation_ref,
                         parent_checkpoint=checkpoint_ref, target_session=next_day,
                         target_lifecycle=f.put(1019, witness)))
        fields = ("id", "run_attempt", "head_sha", "status", "conclusion", "created_at", "updated_at")
        child["budget_renewal"].update(parent_control_sha256=f.child_sha, parent_checkpoint_sha256=checkpoint_ref["sha256"],
            parent_reservations_sha256=runtime.sha([{k: f.current_run[k] for k in fields}]),
            carried_opening_usage=deepcopy(child["opening_usage"]))
        child["cumulative_ceiling"] = {k: v + child["budget_renewal"]["additional_allowance"][k]
                                       for k, v in child["opening_usage"].items()}
        f.grant(child, 22, "2026-12-08T00:01:00Z")
        query = close.urlencode(dict(created=">=" + prior["not_before"], per_page=100))
        f.objects[f"{close.REPO}/actions/workflows/{runtime.WORKFLOW}/runs?{query}"] = dict(
            total_count=1, workflow_runs=[f.current_run])
        next_bootstrap = {"groups": [
            dict(provider="alpaca_sip", symbols=group["capture_membership_hint"]["symbols"], receipt=group["objects"][-1])
            for group in f.terminal["receipts"]]}

        def verify_parent(*, verified_baseline=None):
            return close.reviewed_continuation(f.drive, f.gh, child, next_bootstrap, next_day,
                lambda: close.utc("2026-12-08T01:00:00Z"), f.archives.__getitem__, verified_baseline=verified_baseline)

        f.next_control, f.next_bootstrap, f.verify_parent = child, next_bootstrap, verify_parent
        f.next_history = f.objects[f"{close.REPO}/actions/workflows/{runtime.WORKFLOW}/runs?{query}"]
        return f

    def test_dec07_parent_requires_mixed_dec04_replay_and_its_own_lifecycle(self):
        runtime = close.managed
        f = self.dec07_continuation_fixture()
        prior, child = f.child, f.next_control
        with patch.object(runtime, "expected_sessions", cache(runtime.expected_sessions)):
            self.assertEqual(f.verify_parent()["baseline_session"], "2026-12-04")
            self.assertEqual(f.verify_parent()["target_session"], "2026-12-07")
            raw_id = f.terminal["receipts"][0]["objects"][0]["file_id"]
            retained = self.files[raw_id]
            self.files[raw_id] = b"changed after completion"
            baseline = {}
            with self.assertRaisesRegex(close.Refused, "MANAGED_OBJECT_HASH"):
                f.verify_parent(verified_baseline=baseline)
            self.assertEqual(baseline, {})
            self.files[raw_id] = retained
            with patch.dict(f.next_bootstrap, groups=[]):
                with self.assertRaisesRegex(close.Refused, "^MANAGED_REVIEWED_CLOSE_BOOTSTRAP$"):
                    f.verify_parent(verified_baseline=baseline)
            self.assertEqual(baseline, {})
            child["reviewed_close_continuation"]["target_lifecycle"] = prior["reviewed_close_continuation"]["target_lifecycle"]
            f.grant(child, 22, "2026-12-08T00:01:00Z")
            with self.assertRaisesRegex(close.Refused, "MANAGED_REVIEWED_CLOSE_MEMBER"):
                f.verify_parent(verified_baseline=baseline)
            self.assertEqual(baseline, {})

    def test_dec07_collection_reads_each_verified_parent_object_once_and_rechecks_fresh_prices(self):
        self.check_dec07_collection()

    def test_dec07_collection_reuses_parent_after_accounting_for_the_scheduled_refusal(self):
        self.check_dec07_collection(with_refusal=True)

    def check_dec07_collection(self, *, with_refusal=False):
        runtime = close.managed
        f = self.dec07_continuation_fixture()
        child, day = f.next_control, "2026-12-07"
        if with_refusal:
            self.add_scheduled_refusal(f)
            history = sorted(f.next_history["workflow_runs"], key=lambda run: run["id"])
            child["budget_renewal"]["parent_reservations_sha256"] = runtime.sha([
                {key: run[key] for key in close.RUN_ACCOUNTING_FIELDS} for run in history])
            f.grant(child, 22, "2026-12-08T00:01:00Z")
        now = close.utc("2026-12-08T01:00:00Z")
        context = dict(run_id=906, head="d" * 40, event="workflow_dispatch")
        gate = dict(ready=True, session_date=day, checked_at_utc=now.isoformat())
        parent_ids = {ref["file_id"] for group in f.terminal["receipts"] for ref in group["objects"]}
        reads, checks, checked_symbols = Counter(), Counter(), []
        current_requests = []
        old_read, old_check = f.drive.read, f.drive.check

        def read(fid, *length):
            reads[fid] += 1
            return old_read(fid, *length)

        def check(fid, parent=None, folder=True):
            checks[fid] += 1
            return old_check(fid, parent, folder=folder)

        def precheck(names, *_):
            checked_symbols.extend(names)
            return f.asset_evidence(names, now.isoformat())

        def provider(url, **unused):
            query = parse_qs(urlsplit(url).query)
            names = query["symbols"][0].split(",")
            exclusive_end = (date.fromisoformat(query["end"][0][:10]) + timedelta(days=1)).isoformat()
            self.assertEqual(runtime.expected_sessions(query["start"][0][:10], exclusive_end), {day})
            current_requests.append((query["adjustment"][0], names))
            return close.encoded(dict(bars={name: [dict(t=day + "T00:00:00Z", o=1, h=2, l=1, c=2, v=20)]
                                           for name in names}, next_page_token=None))

        f.drive.read, f.drive.check = read, check
        journals = runtime.journal_rows
        meter = SimpleNamespace(perform=provider, used={}, identity={}, save=lambda: None)
        keys = {key: value for key, value in child.items() if key != "approval_reference"}
        with (patch.object(close, "SCHEDULE_REFUSAL_HEAD", f.current_run["head_sha"]),
              patch.object(runtime, "expected_sessions", cache(runtime.expected_sessions)),
              patch.object(runtime, "capture_market_gate", return_value=gate),
              patch.object(runtime, "provider_endpoint_gate", return_value=gate),
              patch.object(runtime, "journal_rows", side_effect=lambda drive, control:
                           [] if control is child else journals(drive, control)),
              patch.object(runtime.capture, "persist_object", f.persist),
              patch.object(runtime.capture, "precheck_assets", side_effect=precheck),
              patch.object(runtime.capture, "request_pages", partial(runtime.capture.request_pages, pause=lambda _: None)),
              patch.object(close, "reviewed_continuation", wraps=partial(close.reviewed_continuation,
                           read_artifact=f.archives.__getitem__)),
              patch.dict(runtime.os.environ, {"GITHUB_SHA": context["head"]})):
            result = runtime.execute(child, runtime.sha(keys), dict(active_tickers=self.scope, watch_tickers=[]),
                f.next_bootstrap, [{"id": context["run_id"]}], f.drive, meter, context, "fixture-key", "fixture-secret",
                clock=lambda: now, market_preflight=gate, gh=f.gh)
        self.assertEqual(len(parent_ids), 456)
        self.assertTrue(all(reads[fid] == checks[fid] == 1 for fid in parent_ids))
        self.assertEqual(sorted(checked_symbols), self.covered)
        self.assertEqual(len(current_requests), 304)
        for basis in ("raw", "split"):
            self.assertEqual(sorted(name for actual, names in current_requests if actual == basis for name in names),
                             self.covered)
        completed = [close.decode(self.files[fid]) for fid, folder in f.proof_folders.items()
                     if folder == child["journal_folder_id"] and close.digest(self.files[fid]) == result["checkpoint_sha256"]]
        self.assertEqual(len(completed), 1)
        new_ids = {ref["file_id"] for group in completed[0]["receipts"] for ref in group["objects"]}
        self.assertEqual(len(new_ids), 456)
        self.assertFalse(parent_ids & new_ids)
        self.assertTrue(all(reads[fid] == checks[fid] == 1 for fid in new_ids))
        self.assertEqual(meter.identity["managed_checkpoint_sha256"], result["checkpoint_sha256"])
        self.assertEqual(result["rows"], 1212)

        ticker = "SPY"
        current = f.asset_evidence([ticker], now.isoformat())[0]
        asset = close.decode(current["response_utf8"].encode())
        verified_id = asset["id"]
        asset["id"] = "87654321-abcd-4321-1234-000000000000"
        raw = close.encoded(asset)
        current.update(response_utf8=raw.decode(), sha256=close.digest(raw))
        with patch.object(runtime.capture, "precheck_assets", return_value=[current]) as precheck_asset:
            updates, held, reused, receipts, rows = runtime.collect_groups(
                f.drive, meter, child, {"groups": []}, {ticker}, {}, {}, day, "fixture-key", "fixture-secret",
                clock=lambda: now, verified_baseline=({ticker: "2026-12-04"}, {ticker: verified_id}))
        precheck_asset.assert_called_once()
        self.assertEqual(held, {ticker: "PROVIDER_SECURITY_ID_CHANGED"})
        self.assertEqual((updates, reused, receipts, rows), ({}, [], [], 0))
        self.assertEqual(len(current_requests), 304)

    def test_dec07_duplicate_parent_asset_id_cannot_supply_the_capture_baseline(self):
        runtime = close.managed
        with patch.object(runtime, "expected_sessions", cache(runtime.expected_sessions)):
            f = self.dec07_continuation_fixture(duplicate_asset_id=True)
            baseline = {}
            with self.assertRaisesRegex(close.Refused, "^MANAGED_COMPLETE_PARENT_ASSET_ID$"):
                f.verify_parent(verified_baseline=baseline)
            self.assertEqual(baseline, {})

    def add_scheduled_refusal(self, f):
        runtime = close.managed
        failed = dict(f.current_run, id=903, event="schedule", conclusion="failure",
            created_at="2026-12-05T09:00:00Z", updated_at="2026-12-05T09:03:00Z",
            repository=dict(full_name=runtime.REPO, id=1), head_repository=dict(full_name=runtime.REPO, id=1))
        f.next_history.update(total_count=2, workflow_runs=[failed, f.current_run])
        job = dict(id=904, name=runtime.JOB, run_id=failed["id"], run_attempt=1, head_sha=failed["head_sha"],
            status="completed", conclusion="failure", started_at=failed["created_at"],
            completed_at="2026-12-05T09:02:00Z", steps=[
                dict(number=i, name=name, status="completed", conclusion=conclusion)
                for i, name, conclusion in (
                    (2, "Run actions/checkout@v4", "success"),
                    (5, "Verify standing rights, cumulative reservation and missing intervals", "failure"),
                    (6, "Publish safe maintenance result and final meter", "success"))])
        f.objects[f"{close.REPO}/actions/runs/903"] = failed
        f.objects[f"{close.REPO}/actions/runs/903/jobs?per_page=100"] = dict(total_count=1, jobs=[job])
        item = dict(id=923, name="a1-managed-ohlcv-903", expired=False, created_at="2026-12-05T09:01:00Z",
            workflow_run=dict(id=903, head_sha=failed["head_sha"], head_branch="master",
                              repository_id=1, head_repository_id=1))
        f.objects[f"{close.REPO}/actions/runs/903/artifacts?per_page=100"] = dict(total_count=1, artifacts=[item])
        value = f.next_control["budget_renewal"]
        value["post_parent_refusal"] = dict(run_id=903, job_id=904, artifact_id=923)
        result = dict(status="BLOCKED", reason="MANAGED_SAME_SESSION_NEW_SLOT", collection_enabled=False,
                      source_admission=False, pit_verified=False, economic_authority=False)

        def bind_artifact(*, add_meter=False):
            with io.BytesIO() as stream:
                with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as zipped:
                    zipped.writestr("managed_result.json", close.encoded(result))
                    if add_meter:
                        zipped.writestr("managed_meter.json", close.encoded(self.meter))
                raw = stream.getvalue()
            f.archives[923] = raw
            sha = close.digest(raw)
            item.update(size_in_bytes=len(raw), digest="sha256:" + sha)
            value["post_parent_refusal"]["artifact_sha256"] = sha

        f.rebind_refusal = bind_artifact
        f.refusal_run, f.refusal_job, f.refusal_item, f.refusal_result = failed, job, item, result
        bind_artifact()

    def test_scheduled_refusal_retains_both_runs_and_the_full_parent_reservation(self):
        runtime = close.managed
        with patch.object(runtime, "expected_sessions", cache(runtime.expected_sessions)):
            f = self.dec07_continuation_fixture()
            self.add_scheduled_refusal(f)
            child = f.next_control
            value = child["budget_renewal"]

            def grant():
                f.grant(child, 22, "2026-12-08T00:01:00Z")

            def bind_history():
                value["parent_reservations_sha256"] = runtime.sha([
                    {key: run.get(key) for key in close.RUN_ACCOUNTING_FIELDS}
                    for run in sorted(f.next_history["workflow_runs"], key=lambda run: run["id"])])

            with patch.object(close, "SCHEDULE_REFUSAL_HEAD", f.current_run["head_sha"]):
                grant()
                with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_ACCOUNTING$"):
                    f.verify_parent()  # Hash covers only the success; the registered failure is missing.
                bind_history()
                grant()
                accepted = f.verify_parent()
                self.assertEqual((accepted["baseline_session"], accepted["target_session"]),
                                 ("2026-12-04", "2026-12-07"))
                self.assertEqual(child["opening_usage"], f.child["cumulative_ceiling"])
                self.assertEqual(child["cumulative_ceiling"], {
                    key: child["opening_usage"][key] + value["additional_allowance"][key]
                    for key in runtime.TOTAL_KEYS})

                for change, subject, field, substitute, refusal in (
                    ("active", f.refusal_run, "status", "in_progress", "MANAGED_REVIEWED_CLOSE_ACCOUNTING"),
                    ("rerun", f.refusal_run, "run_attempt", 2, "MANAGED_REVIEWED_CLOSE_ACCOUNTING"),
                    ("incomplete", f.next_history, "total_count", 3, "MANAGED_REVIEWED_CLOSE_ACCOUNTING"),
                    ("unclassified clock", f.refusal_run, "created_at", None, "MANAGED_REVIEWED_CLOSE_ACCOUNTING"),
                    ("interleaved", f.refusal_run, "created_at", "2026-12-05T07:59:30Z",
                     "MANAGED_BUDGET_RENEWAL_ACCOUNTING"),
                    ("late", f.refusal_run, "updated_at", f.child["expires_at"],
                     "MANAGED_BUDGET_RENEWAL_ACCOUNTING"),
                    ("other producer", f.refusal_run, "head_sha", "d" * 40, "MANAGED_BUDGET_RENEWAL_ACCOUNTING"),
                    ("wrong job", f.refusal_job, "id", 905, "MANAGED_BUDGET_RENEWAL_REFUSAL"),
                    ("missing steps", f.refusal_job, "steps", [], "MANAGED_BUDGET_RENEWAL_REFUSAL"),
                    ("artifact missing", f.refusal_item, "expired", True, "A1_CLOSE_ORIGINAL_ARTIFACT"),
                    ("artifact altered", f.archives, 923, b"other bytes", "A1_CLOSE_METER_HASH"),
                    ("other artifact producer", f.refusal_item["workflow_run"], "id", 908,
                     "MANAGED_BUDGET_RENEWAL_REFUSAL"),
                ):
                    with self.subTest(change=change), patch.dict(subject, {field: substitute}):
                        bind_history()
                        grant()
                        with self.assertRaisesRegex(close.Refused, f"^{refusal}$"):
                            f.verify_parent()

                for change, refusal in (
                    ("generic_failure", "MANAGED_BUDGET_RENEWAL_REFUSAL"),
                    ("unexpected_meter", "MANAGED_BUDGET_RENEWAL_REFUSAL"),
                    ("missing_proof", "MANAGED_BUDGET_RENEWAL_ACCOUNTING"),
                    ("wrong_grant", "MANAGED_OWNER_SCOPE"),
                    ("new_reservation", "MANAGED_JOURNAL_PAGE"),
                ):
                    with self.subTest(change=change), patch.dict(value):
                        if change == "generic_failure":
                            with patch.dict(f.refusal_result, reason="HTTP_ERROR"):
                                f.rebind_refusal()
                        else:
                            f.rebind_refusal(add_meter=change == "unexpected_meter")
                        bind_history()
                        grant()
                        if change == "missing_proof":
                            value.pop("post_parent_refusal")
                            grant()
                        elif change == "wrong_grant":
                            value["post_parent_refusal"] = dict(value["post_parent_refusal"], artifact_id=924)
                        elif change == "new_reservation":
                            f.put(1050, dict(f.terminal, run_id=903, state="RESERVED"), f.child["journal_folder_id"])
                        with self.assertRaisesRegex(close.Refused, f"^{refusal}$"):
                            f.verify_parent()

    def test_renewal_binds_window_refusal_and_isolated_lifecycle_skip_to_all_four_runs(self):
        runtime = close.managed
        with patch.object(runtime, "expected_sessions", cache(runtime.expected_sessions)):
            f = self.dec07_continuation_fixture()
            self.add_scheduled_refusal(f)
            child, renewal = f.next_control, f.next_control["budget_renewal"]

            def add_run(rid, head, event, conclusion, start, end, jobs):
                run = dict(f.refusal_run, id=rid, head_sha=head, event=event, conclusion=conclusion,
                           created_at=start, updated_at=end)
                for job in jobs:
                    job.update(run_id=rid, head_sha=head, started_at=start, completed_at=end,
                               status="completed", run_attempt=1)
                f.next_history["workflow_runs"].append(run)
                f.next_history["total_count"] += 1
                f.objects[f"{close.REPO}/actions/runs/{rid}"] = run
                f.objects[f"{close.REPO}/actions/runs/{rid}/jobs?per_page=100"] = dict(
                    total_count=len(jobs), jobs=jobs)
                return run

            def archive(run, job, aid, artifact_name, member, payload):
                with io.BytesIO() as stream:
                    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as bundle:
                        bundle.writestr(member, close.encoded(payload))
                    raw = stream.getvalue()
                rid = run["id"]
                checksum = close.digest(raw)
                item = dict(id=aid, name=artifact_name, expired=False, created_at=run["updated_at"],
                            digest="sha256:" + checksum, size_in_bytes=len(raw), workflow_run=dict(
                                id=rid, head_sha=run["head_sha"], head_branch="master",
                                repository_id=1, head_repository_id=1))
                f.objects[f"{close.REPO}/actions/runs/{rid}/artifacts?per_page=100"] = dict(
                    total_count=1, artifacts=[item])
                f.archives[aid] = raw
                return dict(run_id=rid, job_id=job["id"], artifact_id=aid, artifact_sha256=checksum)

            window_job = dict(f.refusal_job, id=914)
            window = add_run(913, close.WINDOW_REFUSAL_HEAD, "schedule", "failure",
                             "2026-12-06T16:15:00Z", "2026-12-06T16:21:00Z", [window_job])
            lifecycle_job = dict(id=916, name=close.LIFECYCLE_JOB, conclusion="success", steps=[
                dict(number=i, name=name, status="completed", conclusion=conclusion)
                for i, (name, conclusion) in enumerate((
                    ("Run actions/checkout@v4", "success"), ("Resolve the previous NYSE close", "success"),
                    ("Set up private Drive transport", "skipped"),
                    ("Capture and verify private lifecycle changes", "skipped"),
                    ("Retain session and aggregate receipt", "success")), 1)])
            managed_skip = dict(id=917, name=runtime.JOB, conclusion="skipped", steps=[])
            daily_skip = dict(id=918, name="daily_update", conclusion="skipped", steps=[])
            lifecycle = add_run(915, close.LIFECYCLE_ONLY_HEAD, "workflow_dispatch", "success",
                                "2026-12-07T16:15:00Z", "2026-12-07T16:21:00Z",
                                [lifecycle_job, managed_skip, daily_skip])
            gate = close.evaluate_market_session(now_utc="2026-12-07T16:20:00Z")
            followups = dict(window_refusal=archive(window, window_job, 933, "a1-managed-ohlcv-913",
                             "managed_result.json", dict(f.refusal_result, reason="MANAGED_WINDOW")),
                             lifecycle_only=archive(lifecycle, lifecycle_job, 934, "us-lifecycle-status-915-1",
                                                    "lifecycle_gate.json", gate))
            renewal["post_parent_followups"] = followups
            renewal["parent_reservations_sha256"] = runtime.sha([
                {key: run[key] for key in close.RUN_ACCOUNTING_FIELDS}
                for run in sorted(f.next_history["workflow_runs"], key=lambda run: run["id"])])
            now = close.utc("2026-12-08T01:00:00Z")

            def replay():
                f.grant(child, 22, "2026-12-08T00:01:00Z")
                return close.continuation_accounting(child, f.child, f.gh, f.current_run["id"], now=now,
                                                     read_artifact=f.archives.__getitem__)

            with patch.object(close, "SCHEDULE_REFUSAL_HEAD", f.current_run["head_sha"]):
                replay()
                self.assertEqual(f.verify_parent()["target_session"], "2026-12-07")
                self.assertEqual(child["opening_usage"], f.child["cumulative_ceiling"])
                for data, change, reason in (
                    (f.next_history, {"total_count": 5}, "MANAGED_REVIEWED_CLOSE_ACCOUNTING"),
                    (window, {"run_attempt": 2}, "MANAGED_REVIEWED_CLOSE_ACCOUNTING"),
                    (lifecycle, {"id": window["id"]}, "MANAGED_REVIEWED_CLOSE_ACCOUNTING"),
                    (window, {"head_sha": "e" * 40}, "MANAGED_BUDGET_RENEWAL_ACCOUNTING"),
                    (renewal, {"parent_reservations_sha256": "0" * 64}, "MANAGED_BUDGET_RENEWAL_ACCOUNTING"),
                    (followups, {"lifecycle_only": followups["window_refusal"]}, "MANAGED_BUDGET_RENEWAL_REFUSAL"),
                    (f.archives, {933: b"changed window artifact"}, "A1_CLOSE_METER_HASH"),
                    (f.archives, {934: b"changed lifecycle artifact"}, "A1_CLOSE_METER_HASH"),
                    (managed_skip, {"conclusion": "success"}, "MANAGED_BUDGET_RENEWAL_LIFECYCLE_SKIP"),
                    (daily_skip, {"steps": lifecycle_job["steps"]}, "MANAGED_BUDGET_RENEWAL_LIFECYCLE_SKIP"),
                ):
                    with self.subTest(change=change), patch.dict(data, change):
                        with self.assertRaisesRegex(close.Refused, f"^{reason}$"):
                            replay()
                with patch.dict(followups):
                    del followups["lifecycle_only"]
                    with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_REFUSAL$"):
                        replay()
                with patch.dict(followups):
                    followups["lifecycle_only"] = archive(lifecycle, lifecycle_job, 934, "us-lifecycle-status-915-1",
                                                          "lifecycle_gate.json", dict(gate, session_date="2026-12-07"))
                    with self.assertRaisesRegex(close.Refused, "^MANAGED_BUDGET_RENEWAL_LIFECYCLE_SKIP$"):
                        replay()

    def test_real_a4_consumer_reads_source_recovery_and_rejects_mutated_archive(self):
        from tools import a4_a1_price_monitor as prices

        runtime = close.managed
        f = self.same_session_fixture()
        self.execute_recovery_fixture(f)
        cutoff = close.utc("2026-12-05T08:30:00Z")
        published = []
        analysis_folder = "private-fixture-a4-analysis"
        f.proof_folders[analysis_folder] = f.drive.root_id
        source = f.current_run
        source["repository"]["id"] = source["head_repository"]["id"] = 333
        head = "d" * 40
        f.objects[f"{close.REPO}/branches/master"] = dict(protected=True, commit=dict(sha=head))
        f.objects[f"{close.REPO}/actions/runs/903"] = dict(source, id=903, head_sha=head, status="in_progress",
            path=".github/workflows/daily_crisis_monitor.yml", created_at="2026-12-05T08:25:00Z")
        jobs = f.objects[f"{close.REPO}/actions/runs/902/jobs?per_page=100"]["jobs"]
        f.objects[f"{close.REPO}/actions/runs/902/attempts/1/jobs?per_page=100"] = dict(
            total_count=len(jobs), jobs=[dict(job, run_id=902, run_attempt=1, head_sha=source["head_sha"]) for job in jobs])
        checkpoint_sha = f.result["checkpoint_sha256"]
        checkpoint_id = next(fid for fid, parent in f.proof_folders.items() if parent == f.child["journal_folder_id"]
                             and close.digest(self.files[fid]) == checkpoint_sha)
        checkpoint_ref = dict(file_id=checkpoint_id, bytes=len(self.files[checkpoint_id]), sha256=checkpoint_sha)
        meter = dict(self.meter, status="COMPLETE", run_id=902, source_sha=source["head_sha"],
                     managed_control_sha256=f.child_sha, managed_checkpoint_sha256=checkpoint_sha)
        result = dict(f.result, source_admission=False, pit_verified=False, economic_authority=False)
        f.artifact(902, 922, meter, result)
        metadata = f.objects[f"{close.REPO}/actions/runs/902/artifacts?per_page=100"]["artifacts"][0]
        metadata.update(created_at=source["updated_at"], workflow_run=dict(id=902, head_sha=source["head_sha"],
            head_branch="master", repository_id=333, head_repository_id=333))

        def archive(artifact_id, path, cap):
            raw = f.archives[artifact_id]
            self.assertLessEqual(len(raw), cap)
            path.write_bytes(raw)
            return "sha256:" + close.digest(raw)

        client = SimpleNamespace(json=lambda path: f.gh(close.REPO + path), archive=archive)
        dates = prices.mcal.get_calendar("NYSE").schedule(start_date="2025-10-01", end_date=f.day).tail(prices.HISTORY)
        sessions = list(dates.index.strftime("%Y-%m-%d"))
        projection = {}
        for index, name in enumerate(self.scope):
            last_close, last_volume = (2, 20) if name in self.covered else (None, None)
            history = [1 + 2 * (index % 2) + offset / 1000 for offset in range(prices.HISTORY - 1)]
            projection[name] = dict(close=history + [last_close], raw_close=history + [last_close],
                                    volume=[1000] * (prices.HISTORY - 1) + [last_volume])
        bundle = dict(schema=prices.PRICE_BUNDLE, price_basis=prices.BASIS, sessions=sessions, prices=projection,
                      a1_run_id=902, a1_checkpoint_sha256=checkpoint_sha, readback_sha256=checkpoint_sha)
        control = dict(schema=prices.CURRENT_CONTROL, purpose="PRIVATE_RESEARCH_ONLY", source_run_id=902,
                       source_session=f.day, source_head_sha=source["head_sha"], checkpoint=checkpoint_ref,
                       created_at="2026-12-05T08:15:00Z", expires_at="2026-12-05T09:00:00Z",
                       source_control=f.put(1022, f.child, analysis_folder),
                       bundle=f.put(1023, bundle, analysis_folder))
        pinned = f.put(1024, control, analysis_folder)
        inputs = dict(a1_price_control_file_id=pinned["file_id"], a1_price_control_sha256=pinned["sha256"],
                      expected_price_head=head)
        scope = dict(root_folder=f.drive.root_id, analysis_folder=analysis_folder, owner_sha256=f.child["owner_sha256"])

        def persist(drive, folder, raw, suffix):
            self.assertIs(drive, f.drive)
            self.assertEqual((folder, suffix), (analysis_folder, ".json"))
            published.append(close.digest(raw))
            return f.put(1025, close.decode(raw), folder)

        def consume():
            return prices.consume_current(f.drive, scope, inputs, client, cutoff=cutoff, run_id="903",
                                          attempt="1", code_sha=head, clock=lambda: cutoff)

        with (patch.object(runtime, "expected_sessions", cache(runtime.expected_sessions)),
              patch.object(prices.capture, "persist_object", persist)):
            receipt = consume()
            self.assertEqual(receipt["status"], "PRIVATE_REPORT_READBACK_VERIFIED")
            self.assertEqual(receipt["source_same_session_recovery_sha256"], runtime.sha(f.terminal["same_session_recovery"]))
            self.assertEqual(receipt["benchmark"]["common_session"], f.day)
            self.assertFalse(receipt["native_risk_admitted"])
            self.assertEqual(published, [receipt["report_sha256"]])
            raw_id = f.terminal["receipts"][0]["objects"][0]["file_id"]
            self.files[raw_id] = b"tampered after Source COMPLETE"
            with self.assertRaisesRegex(close.Refused, "MANAGED_OBJECT_HASH"):
                consume()
            self.assertEqual(len(published), 1)

    def test_same_session_refuses_missing_duplicate_tampered_originals_and_reservation_refund(self):
        for case, reason in (("missing", "MANAGED_SAME_SESSION_MANIFEST"),
                             ("duplicate", "MANAGED_SAME_SESSION_DUPLICATE_OBJECT"),
                             ("tampered", "MANAGED_OBJECT_HASH"),
                             ("refund", "MANAGED_BUDGET_RENEWAL_ACCOUNTING"),
                             ("extra_attempt", "MANAGED_REVIEWED_CLOSE_ACCOUNTING")):
            with self.subTest(case=case):
                f = self.same_session_fixture()
                if case == "missing":
                    f.manifest["groups"].pop()
                    f.regenerate_manifest()
                elif case == "duplicate":
                    f.manifest["groups"][1] = f.manifest["groups"][0]
                    f.regenerate_manifest()
                elif case == "tampered":
                    fid = f.manifest["groups"][-1][0]["file_id"]
                    self.files[fid] = b"tampered"
                elif case == "refund":
                    f.child["opening_usage"]["provider_gets"] -= 208
                    f.child["cumulative_ceiling"]["provider_gets"] -= 208
                    f.child["budget_renewal"]["carried_opening_usage"]["provider_gets"] -= 208
                else:
                    f.carry_history["workflow_runs"].insert(0, dict(f.current_run, id=903,
                        status="completed", run_attempt=2, created_at="2026-12-05T03:00:00Z"))
                    f.carry_history["total_count"] += 1
                with (patch.object(close.managed, "expected_sessions", cache(close.managed.expected_sessions)),
                      self.assertRaisesRegex(close.Refused, reason)):
                    f.prepare()
                self.assertEqual(f.requests, [])

    def test_blocked_meter_must_have_null_checkpoint_and_no_managed_completion(self):
        f = self.same_session_fixture()
        meter = f.failed_meter
        for patch_fields in ({"checkpoint_sha256": TERMINAL}, {"managed_checkpoint_sha256": TERMINAL}, {}):
            with self.subTest(patch_fields=patch_fields):
                meter.pop("checkpoint_sha256", None)
                meter.pop("managed_checkpoint_sha256", None)
                meter.update(patch_fields)
                f.rebind_meter()
                with self.assertRaisesRegex(close.Refused, "^MANAGED_SAME_SESSION_FAILED_METER$"):
                    f.prepare()
        self.assertEqual(f.requests, [])


if __name__ == "__main__":
    unittest.main()
