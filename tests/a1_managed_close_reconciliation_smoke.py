"""Verify coverage, lifecycle and original-run invariants without external calls."""
from copy import deepcopy
from datetime import datetime, timezone
import gzip
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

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


if __name__ == "__main__":
    unittest.main()
