"""Synthetic handoff cases; no supplier permission or real-source admission."""
from __future__ import annotations
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import yaml

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'tests'))
from tools import prepare_a4_native_inputs as handoff
from tools import a4_data_center, a4_native_supplier_review as supplier
from tools.macro_history_sources import digest,encoded
from tools.macro_research_checkpoint import LocalTransport
import run287_chameleon_macro_risk_smoke as fixture
from tests.a4_primary_sources_smoke import archive, nyfed, retained_credit_input

NOW='2026-11-12T10:00:00Z'
DAY='2026-11-11'
RELEASE=f'{DAY}T22:00:00Z'


class NativeHandoffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        schedule=fixture.mcal.get_calendar('NYSE').schedule(start_date='2025-06-01',end_date=DAY)
        dates=fixture.pd.DatetimeIndex(schedule.index[-300:])
        calendar=fixture.calendar_fixture(dates).to_csv(index=False).encode()
        lineage=dict(schema_version='run287-chameleon-source-lineage-v1',
            contract_semantic_sha256=handoff.producer.CANONICAL_CONTRACT_SEMANTIC_SHA256,
            requested_as_of=DAY,resolved_as_of=DAY,calendar_sha256=digest(calendar),
            truth_class='FREE_PROXY',historical_ab_allowed=False,sources=[])
        raw_lineage=encoded(lineage)
        tables={name:builder(dates,calendar_hash=digest(calendar))
            for name,builder in [('metrics',fixture.metric_fixture),('context',fixture.context_fixture)]}
        for frame in tables.values():
            frame['truth_class']='FREE_PROXY'
            frame['source_sha256']=digest(raw_lineage)
            frame['source_kind']='SYNTHETIC_FREE_PROXY_FIXTURE'
        cls.bodies=dict(calendar=calendar,source_lineage=raw_lineage,source_audit=b'name,status\nsynthetic,ready\n',
            **{k:v.to_csv(index=False).encode() for k,v in tables.items()})
        cls.manifest=dict(schema_version=handoff.producer.SCHEMA_VERSION,status=handoff.producer.READY_STATUS,
            git_head='a'*40,builder_sha256=digest(Path(handoff.producer.__file__).read_bytes()),
            contract_semantic_sha256=handoff.producer.CANONICAL_CONTRACT_SEMANTIC_SHA256,
            requested_as_of=DAY,resolved_as_of=DAY,truth_class='FREE_PROXY',historical_ab_allowed=False,
            outputs={k:dict(path='/original/linux/archive/'+spec[0],sha256=digest(cls.bodies[k]))
                for k,spec in handoff.FILES.items()},**handoff.producer.SAFETY)

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.source=self.root/'source';self.source.mkdir()
        self.dest=self.root/'prepared';self.packet=copy.deepcopy(self.manifest)
        for key,(name,_,_) in handoff.FILES.items():(self.source/name).write_bytes(self.bodies[key])

    def pin(self):
        raw=encoded(self.packet);(self.source/'manifest.json').write_bytes(raw);return digest(raw)

    def run_prepare(self,**kw):
        return handoff.prepare(self.source,self.pin(),cutoff=NOW,output_dir=kw.pop('output_dir',self.dest),**kw)

    def replace(self,key,body):
        (self.source/handoff.FILES[key][0]).write_bytes(body)
        self.packet['outputs'][key]['sha256']=digest(body)

    def supplier_candidate(self):
        lineage = json.loads(self.bodies["source_lineage"])
        lineage["sources"] = [
            dict(name=name, provider=provider, status="ready", source_sha256=digest(name.encode()))
            for name, (provider, _) in supplier.COMPONENTS.items()
        ]
        body = encoded(lineage)
        self.replace("source_lineage", body)
        for table_name in ("metrics", "context"):
            table = handoff.market.clock.table(self.bodies[table_name])
            table["source_sha256"] = digest(body)
            self.replace(table_name, table.to_csv(index=False).encode())
        review_root = self.root / "supplier_review"
        (review_root / "objects").mkdir(parents=True)
        evidence = b"Synthetic reviewed correspondence"
        evidence_pin = digest(evidence)
        (review_root / "objects" / evidence_pin).write_bytes(evidence)
        candidate = {
            "manifest_sha256": self.pin(), "credit_request_sha256": None,
            "decisions": {authority: dict(decision="APPROVED", scopes=sorted(supplier.SCOPES),
                evidence_sha256=evidence_pin, effective_at="2026-11-10T00:00:00Z",
                expires_at="2026-11-13T00:00:00Z")
                for authority in supplier.AUTHORITIES},
            "publication": {item["name"]: dict(original_sha256=item["source_sha256"], observation_date=DAY,
                available_at=RELEASE, method="PROVIDER_TIMESTAMP", evidence_sha256=evidence_pin)
                for item in lineage["sources"]},
        }
        return review_root, candidate

    def reviewed_prepare(self, review_root, candidates, **kwargs):
        record = dict(schema=supplier.SCHEMA, purpose="PRIVATE_RESEARCH_ONLY",
                      reviewed_at=NOW, candidates=candidates)
        raw = encoded(record)
        (review_root / "review.json").write_bytes(raw)
        return handoff.prepare_with_fallback(self.source, self.pin(), cutoff=NOW, output_dir=self.dest,
            supplier_review_root=review_root, supplier_review_pin=digest(raw), **kwargs)

    def vix_timed_capture_candidate(self, received=RELEASE, *, observation=DAY, close=1, metric_close=None):
        review_root, candidate = self.supplier_candidate()
        original = self.source / handoff.producer.VIX_CAPTURE_ORIGINAL
        original.parent.mkdir(parents=True)
        body = "DATE,CLOSE\n"
        if observation is not None:
            body += f"{observation},{close}\n"
        original.write_bytes(body.encode())
        original_pin = digest(original.read_bytes())
        witness = encoded(dict(schema=handoff.producer.VIX_CAPTURE_SCHEMA, original_sha256=original_pin,
                               observation_date=DAY, body_received_at_utc=received))
        witness_pin = digest(witness)
        (review_root / "objects" / witness_pin).write_bytes(witness)
        lineage = json.loads((self.source / "source_lineage.json").read_bytes())
        lineage[handoff.producer.VIX_CAPTURE_LINEAGE_KEY] = witness_pin
        next(row for row in lineage["sources"] if row["name"] == "vix")["source_sha256"] = original_pin
        changed_lineage = encoded(lineage)
        self.replace("source_lineage", changed_lineage)
        for name in ("metrics", "context"):
            table = handoff.market.clock.table(self.bodies[name])
            table["source_sha256"] = digest(changed_lineage)
            if name == "metrics" and metric_close is not None:
                current_vix = table["decision_date"].eq(DAY) & table["component"].eq("vix_level")
                table.loc[current_vix, "raw_value"] = str(metric_close)
            self.replace(name, table.to_csv(index=False).encode())
        candidate["manifest_sha256"] = self.pin()
        candidate["publication"]["vix"].update(original_sha256=original_pin,
            available_at=received, method="TIMED_CAPTURE", evidence_sha256=witness_pin)
        return review_root, candidate, original

    def test_vix_timed_capture_requires_review_and_rereads_original(self):
        root, candidate, original = self.vix_timed_capture_candidate()
        raw = original.read_bytes()
        with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_REVIEW_MISSING"):
            self.run_prepare()
        self.assertFalse(self.dest.exists())
        original.write_bytes(raw + b"altered")
        with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_VIX_ORIGINAL_HASH"):
            self.reviewed_prepare(root, [candidate])
        self.assertFalse(self.dest.exists())
        original.write_bytes(raw)
        receipt = self.reviewed_prepare(root, [candidate])
        self.assertTrue((self.dest / "request.sha256").is_file())
        self.assertFalse(receipt["supplier_rights_certified"])
        self.assertFalse(receipt["historical_pit_certified"])

    def test_vix_timed_capture_uses_actual_regular_and_early_market_close(self):
        root, base_candidate, original = self.vix_timed_capture_candidate()
        base_lineage = json.loads((self.source / "source_lineage.json").read_bytes())
        review_at = "2026-12-10T00:00:00Z"
        for session, before_close, closing, cutoff in (
            ("2026-12-09", "20:59:59", "21:00:00", "21:15:00"),
            ("2026-11-27", "17:59:59", "18:00:00", "18:15:00"),
        ):
            decision = f"{session}T{cutoff}Z"
            original.write_bytes(f"DATE,CLOSE\n{session},1\n".encode())
            original_pin = digest(original.read_bytes())
            metrics = fixture.pd.DataFrame(dict(decision_date=session, component=component,
                decision_time_utc=decision, source_observation_date=session, available_from=decision)
                for _, component in supplier.COMPONENTS.values())
            for received, expected in ((before_close, False), (closing, True)):
                with self.subTest(session=session, received=received):
                    captured = f"{session}T{received}Z"
                    candidate = copy.deepcopy(base_candidate)
                    lineage = copy.deepcopy(base_lineage)
                    witness = encoded(dict(schema=handoff.producer.VIX_CAPTURE_SCHEMA, original_sha256=original_pin,
                        observation_date=session, body_received_at_utc=captured))
                    pin = digest(witness)
                    (root / "objects" / pin).write_bytes(witness)
                    lineage[handoff.producer.VIX_CAPTURE_LINEAGE_KEY] = pin
                    next(row for row in lineage["sources"] if row["name"] == "vix")["source_sha256"] = original_pin
                    self.replace("source_lineage", encoded(lineage))
                    candidate["manifest_sha256"] = self.pin()
                    for proof in candidate["publication"].values():
                        proof.update(observation_date=session, available_at=decision)
                    candidate["publication"]["vix"].update(original_sha256=original_pin, available_at=captured,
                        evidence_sha256=pin)
                    for grant in candidate["decisions"].values():
                        grant.update(effective_at="2026-11-26T00:00:00Z", expires_at="2026-12-11T00:00:00Z")
                    package = encoded(dict(schema=supplier.SCHEMA, purpose="PRIVATE_RESEARCH_ONLY",
                                           reviewed_at=review_at, candidates=[candidate]))
                    (root / "review.json").write_bytes(package)
                    review = supplier.Review(root, digest(package), review_at, handoff.read_local)
                    args = dict(lineage=lineage, metrics=metrics, credit_request=None, credit=[],
                                session=session, cutoff=review_at)
                    if expected:
                        self.assertEqual(review.require_candidate(candidate["manifest_sha256"], None, **args),
                                         handoff.market.clock.stamp("2026-12-11T00:00:00Z"))
                    else:
                        with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_VIX_CAPTURE_BEFORE_CLOSE"):
                            review.require_candidate(candidate["manifest_sha256"], None, **args)

    def test_vix_timed_capture_rejects_boolean_original_against_numeric_level(self):
        root, candidate, _ = self.vix_timed_capture_candidate(close="True")
        with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_VIX_ORIGINAL_FORMAT"):
            self.reviewed_prepare(root, [candidate])
        self.assertFalse(self.dest.exists())

    def test_vix_timed_capture_accepts_decimal_close(self):
        root, candidate, _ = self.vix_timed_capture_candidate(close="18.260000", metric_close=18.26)
        self.reviewed_prepare(root, [candidate])
        self.assertTrue((self.dest / "request.sha256").is_file())

    def test_vix_timed_capture_rejects_pinned_csv_with_header_only(self):
        root, candidate, _ = self.vix_timed_capture_candidate(observation=None)
        with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_VIX_ORIGINAL_EMPTY"):
            self.reviewed_prepare(root, [candidate])
        self.assertFalse(self.dest.exists())

    def test_vix_timed_capture_rejects_pinned_csv_from_previous_session(self):
        root, candidate, _ = self.vix_timed_capture_candidate(observation="2026-11-10")
        with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_VIX_ORIGINAL_SESSION"):
            self.reviewed_prepare(root, [candidate])
        self.assertFalse(self.dest.exists())

    def test_vix_timed_capture_rejects_pinned_csv_with_different_close(self):
        root, candidate, _ = self.vix_timed_capture_candidate(close=2)
        with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_VIX_ORIGINAL_CLOSE"):
            self.reviewed_prepare(root, [candidate])
        self.assertFalse(self.dest.exists())

    def test_vix_timed_capture_rejects_late_wrong_evidence_and_unapproved_rights(self):
        received = f"{DAY}T22:00:01Z"
        root, candidate, _ = self.vix_timed_capture_candidate(received)
        lineage = json.loads((self.source / "source_lineage.json").read_bytes())
        metrics = handoff.market.clock.table((self.source / "input_metrics.csv").read_bytes())
        proof = candidate["publication"]["vix"]
        witness = root / "objects" / proof["evidence_sha256"]
        body = witness.read_bytes()
        for action, reason in (
            ("late", "RELEASE_LATE"),
            ("changed_proof_time", "VIX_CAPTURE_BINDING"),
            ("wrong_evidence", "VIX_CAPTURE_BINDING"),
            ("cached_reuse", "VIX_CAPTURE_BINDING"),
            ("missing_evidence", "PUBLICATION_REQUIRED"),
            ("tampered_evidence", "EVIDENCE_HASH"),
            ("PENDING", "PENDING"),
            ("DENIED", "DENIED"),
        ):
            with self.subTest(action=action):
                amended = copy.deepcopy(candidate)
                inputs = copy.deepcopy(lineage)
                witness.write_bytes(body)
                if action == "changed_proof_time":
                    amended["publication"]["vix"]["available_at"] = RELEASE
                elif action == "wrong_evidence":
                    amended["publication"]["vix"]["evidence_sha256"] = amended["decisions"]["CBOE"]["evidence_sha256"]
                elif action == "cached_reuse":
                    inputs.pop(handoff.producer.VIX_CAPTURE_LINEAGE_KEY)
                elif action == "missing_evidence":
                    inputs[handoff.producer.VIX_CAPTURE_LINEAGE_KEY] = None
                    amended["publication"].pop("vix")
                elif action == "tampered_evidence":
                    witness.write_bytes(body + b"tampered")
                elif action in ("PENDING", "DENIED"):
                    amended["decisions"]["CBOE"].update(decision=action, scopes=[], effective_at=None, expires_at=None)
                review_json = encoded(dict(schema=supplier.SCHEMA, purpose="PRIVATE_RESEARCH_ONLY",
                                          reviewed_at=NOW, candidates=[amended]))
                (root / "review.json").write_bytes(review_json)
                with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_" + reason):
                    review = supplier.Review(root, digest(review_json), NOW, handoff.read_local)
                    review.require_candidate(amended["manifest_sha256"], None, lineage=inputs, metrics=metrics,
                        credit_request=None, credit=[], session=DAY, cutoff=NOW)
                self.assertFalse(self.dest.exists())

    def test_vix_timed_capture_changed_primary_cannot_select_alternate(self):
        review_root, primary, original = self.vix_timed_capture_candidate(f"{DAY}T22:00:01Z")
        original_body = original.read_bytes()
        alternate = NativeHandoffTests()
        alternate.setUp()
        self.addCleanup(alternate.doCleanups)
        _, approved = alternate.supplier_candidate()
        options = dict(fallback_root=alternate.source, fallback_pin=alternate.pin())

        denied = copy.deepcopy(primary)
        denial = b"Independent synthetic denial of the primary VIX grant"
        denial_pin = digest(denial)
        (review_root / "objects" / denial_pin).write_bytes(denial)
        denied["decisions"]["CBOE"].update(decision="DENIED", scopes=[],
            evidence_sha256=denial_pin, effective_at=None, expires_at=None)

        original.write_bytes(original_body + b"tampered")
        audit = self.source / "source_audit.csv"
        audit_body = audit.read_bytes()
        for label, candidates in (("late", [primary]), ("denied", [denied]),
                                   ("unreviewed", []), ("audit_missing", [primary])):
            with self.subTest(primary_refusal=label):
                if label == "audit_missing":
                    audit.unlink()
                try:
                    with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_VIX_ORIGINAL_HASH"):
                        self.reviewed_prepare(review_root, [*candidates, approved], **options)
                    self.assertFalse(self.dest.exists())
                finally:
                    if label == "audit_missing":
                        audit.write_bytes(audit_body)

        original.write_bytes(original_body)
        receipt = self.reviewed_prepare(review_root, [primary, approved], **options)
        self.assertEqual(receipt["source_manifest_sha256"], alternate.pin())
        self.assertEqual(receipt["primary_unavailable_reason"], "NATIVE_HANDOFF_SUPPLIER_RELEASE_LATE")
        self.assertTrue((self.dest / "request.sha256").is_file())

    def test_vix_timed_capture_checks_preserved_original_without_receipt(self):
        review_root, primary, original = self.vix_timed_capture_candidate()
        original_body = original.read_bytes()
        original_lineage = json.loads((self.source / "source_lineage.json").read_bytes())
        alternate = NativeHandoffTests()
        alternate.setUp()
        self.addCleanup(alternate.doCleanups)
        _, approved = alternate.supplier_candidate()
        options = dict(fallback_root=alternate.source, fallback_pin=alternate.pin())

        for receipt_field in ("omitted", "null"):
            with self.subTest(receipt_field=receipt_field):
                lineage = copy.deepcopy(original_lineage)
                key = handoff.producer.VIX_CAPTURE_LINEAGE_KEY
                if receipt_field == "omitted":
                    lineage.pop(key)
                else:
                    lineage[key] = None
                lineage_body = encoded(lineage)
                self.replace("source_lineage", lineage_body)
                for name in ("metrics", "context"):
                    table = handoff.market.clock.table(self.bodies[name])
                    table["source_sha256"] = digest(lineage_body)
                    self.replace(name, table.to_csv(index=False).encode())
                reviewed = copy.deepcopy(primary)
                reviewed["manifest_sha256"] = self.pin()
                reviewed["publication"].pop("vix")
                self.dest = self.root / ("capture-" + receipt_field)

                original.write_bytes(original_body + b"tampered")
                with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_VIX_ORIGINAL_HASH"):
                    self.reviewed_prepare(review_root, [reviewed, approved], **options)
                self.assertFalse(self.dest.exists())

                original.write_bytes(original_body)
                receipt = self.reviewed_prepare(review_root, [reviewed, approved], **options)
                self.assertEqual(receipt["source_manifest_sha256"], alternate.pin())
                self.assertEqual(receipt["primary_unavailable_reason"], "NATIVE_HANDOFF_SUPPLIER_PUBLICATION_REQUIRED")
                self.assertTrue((self.dest / "request.sha256").is_file())

    def test_vix_timed_capture_requires_original_only_for_selected_capture(self):
        review_root, primary, original = self.vix_timed_capture_candidate()
        original.unlink()
        with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_VIX_ORIGINAL_MISSING"):
            self.reviewed_prepare(review_root, [primary])
        self.assertFalse(self.dest.exists())

    def test_preserved_vix_legacy_proxy_keeps_legacy_availability_contract(self):
        self.supplier_candidate()
        # A legacy non-capture packet can retain a hash-bound Cboe history CSV.
        # Native does not apply the new timed-capture observation rule to this packet.
        raw = b"DATE,CLOSE\n2026-11-10,18\n"
        original = self.source / handoff.producer.VIX_CAPTURE_ORIGINAL
        original.parent.mkdir(parents=True)
        original.write_bytes(raw)
        lineage = json.loads((self.source / "source_lineage.json").read_bytes())
        self.assertNotIn(handoff.producer.VIX_CAPTURE_LINEAGE_KEY, lineage)
        vix, = (row for row in lineage["sources"] if row["name"] == "vix")
        vix["source_sha256"] = digest(raw)
        lineage_body = encoded(lineage)
        self.replace("source_lineage", lineage_body)
        for name in ("metrics", "context"):
            table = handoff.market.clock.table(self.bodies[name])
            table["source_sha256"] = digest(lineage_body)
            self.replace(name, table.to_csv(index=False).encode())
        receipt = self.run_prepare()
        self.assertNotIn("supplier_review_sha256", receipt)
        self.assertTrue((self.dest / "request.sha256").is_file())
        original.unlink()
        self.dest = self.root / "legacy-no-original"
        self.run_prepare()
        self.assertTrue((self.dest / "request.sha256").is_file())

    def test_preserved_vix_cannot_be_ignored_when_its_manifest_or_outputs_are_missing(self):
        pin = self.pin()
        original = self.source / handoff.producer.VIX_CAPTURE_ORIGINAL
        original.parent.mkdir(parents=True)
        original.write_bytes(b"DATE,CLOSE\n2026-11-11,18\n")
        manifest = self.source / "manifest.json"
        saved_manifest = manifest.read_bytes()

        def prepare():
            handoff.prepare(self.source, pin, cutoff=NOW, output_dir=self.dest)

        manifest.unlink()
        with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_LINEAGE"):
            prepare()
        manifest.write_bytes(saved_manifest)
        for name, _, _ in handoff.FILES.values():
            (self.source / name).unlink()
        with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_LINEAGE"):
            prepare()
        original.unlink()
        with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_OUTPUT_UNAVAILABLE"):
            prepare()
        self.assertFalse(self.dest.exists())

    def test_supplier_approval_binds_request_and_replays_through_existing_loader(self):
        root, candidate = self.supplier_candidate()
        receipt = self.reviewed_prepare(root, [candidate])
        digest_review = digest((root / "review.json").read_bytes())
        self.assertEqual(receipt["supplier_review_sha256"], digest_review)
        self.assertTrue(receipt["upstream_rights_review_required"])
        self.assertFalse(receipt["supplier_rights_certified"])
        request = json.loads((self.dest / "request.json").read_bytes())
        self.assertEqual({obj["native_supplier_review_sha256"] for obj in request["inputs"]}, {digest_review})
        report = handoff.market.load_report(self.dest / "request.json", self.dest,
            receipt["request_sha256"], cutoff=NOW)
        self.assertEqual(report["market_assessment"]["status"], "READY_RESEARCH_ONLY")
        self.assertFalse(any(b"Synthetic reviewed correspondence" in p.read_bytes()
                             for p in self.dest.rglob("*") if p.is_file()))

    def test_pending_denied_conditional_expired_and_missing_publication_have_no_marker(self):
        root, candidate = self.supplier_candidate()
        for state in ("PENDING", "DENIED", "CONDITIONAL", "EXPIRED", "NOT_EFFECTIVE", "PUBLICATION_REQUIRED"):
            with self.subTest(state=state):
                current = copy.deepcopy(candidate)
                grant = current["decisions"]["FRED"]
                if state == "EXPIRED":
                    grant["expires_at"] = NOW
                elif state == "NOT_EFFECTIVE":
                    grant["effective_at"] = "2026-11-12T10:00:01Z"
                elif state == "PUBLICATION_REQUIRED":
                    current["publication"].pop("ig_oas")
                else:
                    grant.update(decision=state, scopes=[], effective_at=None, expires_at=None)
                reviewed_at = RELEASE
                record = dict(schema=supplier.SCHEMA, purpose="PRIVATE_RESEARCH_ONLY",
                              reviewed_at=reviewed_at, candidates=[current])
                raw = encoded(record)
                (root / "review.json").write_bytes(raw)
                with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_" + state):
                    handoff.prepare_with_fallback(self.source, self.pin(), cutoff=NOW, output_dir=self.dest,
                        supplier_review_root=root, supplier_review_pin=digest(raw))
                self.assertFalse(self.dest.exists())

    def test_approved_source_cannot_backdate_availability_or_rebind_original(self):
        root, candidate = self.supplier_candidate()
        for change, reason in [({"available_at": f"{DAY}T22:00:01Z"}, "BACKDATED_CLOCK"),
                               ({"original_sha256": "f"*64}, "PUBLICATION_BINDING")]:
            with self.subTest(reason=reason):
                current = copy.deepcopy(candidate)
                current["publication"]["vix"].update(change)
                with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_" + reason):
                    self.reviewed_prepare(root, [current])
                self.assertFalse(self.dest.exists())

    def test_denial_can_use_independent_alternate_but_not_relabel_same_evidence(self):
        root, primary = self.supplier_candidate()
        alternate_root = self.root / "alternate"
        shutil.copytree(self.source, alternate_root)
        alternate_manifest = dict(self.packet, git_head="b"*40)
        alternate_raw = encoded(alternate_manifest)
        (alternate_root / "manifest.json").write_bytes(alternate_raw)
        alternate = copy.deepcopy(primary)
        alternate["manifest_sha256"] = digest(alternate_raw)
        primary["decisions"]["CBOE"].update(decision="DENIED", scopes=[], effective_at=None, expires_at=None)
        kwargs = dict(fallback_root=alternate_root, fallback_pin=alternate["manifest_sha256"])
        with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_CONFLICTING_DECISIONS"):
            self.reviewed_prepare(root, [primary, alternate], **kwargs)
        self.assertFalse(self.dest.exists())
        new_evidence = b"Separate synthetic approval for alternate packet"
        (root / "objects" / digest(new_evidence)).write_bytes(new_evidence)
        alternate["decisions"]["CBOE"]["evidence_sha256"] = digest(new_evidence)
        for corrupt, reason in (
            ({"available_at": f"{DAY}T22:00:01Z"}, "BACKDATED_CLOCK"),
            ({"original_sha256": "f"*64}, "PUBLICATION_BINDING"),
        ):
            conflict = copy.deepcopy(primary)
            conflict["publication"].pop("vix")
            conflict["publication"]["ig_oas"].update(corrupt)
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_" + reason):
                    self.reviewed_prepare(root, [conflict, alternate], **kwargs)
                self.assertFalse(self.dest.exists())
        audit = self.source / "source_audit.csv"
        audit.unlink()
        bad_binding = copy.deepcopy(primary)
        bad_binding["publication"]["ig_oas"]["original_sha256"] = "f"*64
        with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_PUBLICATION_BINDING"):
            self.reviewed_prepare(root, [bad_binding, alternate], **kwargs)
        self.assertFalse(self.dest.exists())
        audit.write_bytes(self.bodies["source_audit"])
        receipt = self.reviewed_prepare(root, [primary, alternate], **kwargs)
        self.assertEqual(receipt["source_manifest_sha256"], alternate["manifest_sha256"])
        self.assertEqual(receipt["primary_unavailable_reason"], "NATIVE_HANDOFF_SUPPLIER_DENIED")

    def test_changed_review_or_evidence_refuses_preparation(self):
        root, candidate = self.supplier_candidate()
        raw = encoded(dict(schema=supplier.SCHEMA, purpose="PRIVATE_RESEARCH_ONLY",
                           reviewed_at=NOW, candidates=[candidate]))
        (root / "review.json").write_bytes(raw)
        for pin, reason in [("f"*64, "REVIEW_HASH"), (digest(raw), "EVIDENCE_HASH")]:
            (root / "objects" / candidate["decisions"]["CBOE"]["evidence_sha256"]).write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_" + reason):
                handoff.prepare_with_fallback(self.source, self.pin(), cutoff=NOW, output_dir=self.dest,
                    supplier_review_root=root, supplier_review_pin=pin)
            self.assertFalse(self.dest.exists())

    def test_supplemental_credit_requires_its_own_publication_proof_and_full_scope(self):
        root, candidate = self.supplier_candidate()
        credit_root = self.root / "credit"
        request, _ = retained_credit_input(credit_root, now=NOW)
        credit_pin = digest((credit_root / "request.json").read_bytes())
        candidate["credit_request_sha256"] = credit_pin
        kwargs = dict(credit_root=credit_root, credit_pin=credit_pin)
        with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_PUBLICATION_REQUIRED"):
            self.reviewed_prepare(root, [candidate], **kwargs)
        self.assertFalse(self.dest.exists())
        for entry in request["inputs"]:
            key = entry.get("source_id")
            if key in supplier.SIDECARS:
                candidate["publication"][key] = dict(candidate["publication"][supplier.SIDECARS[key]],
                    original_sha256=entry["sha256"], observation_date="2026-11-06", available_at=NOW)
        insufficient = copy.deepcopy(candidate)
        insufficient["decisions"]["ICE"]["scopes"].remove("PRIVATE_CLOUD_RETENTION")
        with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_APPROVAL_SCOPE"):
            self.reviewed_prepare(root, [insufficient], **kwargs)
        self.assertFalse(self.dest.exists())
        receipt = self.reviewed_prepare(root, [candidate], **kwargs)
        self.assertEqual(receipt["current_credit_request_sha256"], credit_pin)
        self.assertEqual(len(receipt["current_credit_original_sha256s"]), 2)

    def test_missing_supplemental_credit_keeps_present_review_bindings_enforced(self):
        root, candidate = self.supplier_candidate()
        credit_root = self.root / "credit"
        retained_credit_input(credit_root, now=NOW)
        credit_pin = digest((credit_root / "request.json").read_bytes())
        candidate["credit_request_sha256"] = credit_pin
        candidate["publication"]["fred:BAMLH0A0HYM2"] = dict(candidate["publication"]["hy_oas"],
            original_sha256="f"*64, observation_date="2026-11-06", available_at=NOW)
        (credit_root / "hy.csv").unlink()
        with self.assertRaisesRegex(ValueError, "NATIVE_HANDOFF_SUPPLIER_PUBLICATION_BINDING"):
            self.reviewed_prepare(root, [candidate], credit_root=credit_root, credit_pin=credit_pin)
        self.assertFalse(self.dest.exists())

    def test_preparation_recollection_and_publication_obey_earliest_grant_end(self):
        root, candidate = self.supplier_candidate()
        grant_end = "2026-11-12T10:01:00+00:00"
        candidate["decisions"]["ICE"]["expires_at"] = grant_end
        receipt = self.reviewed_prepare(root, [candidate])
        self.assertEqual(receipt["supplier_expires_at"], grant_end)
        raw = (self.dest / "request.json").read_bytes()
        current = json.loads(raw)
        self.assertEqual(current["expires_at"], grant_end)
        expanded = encoded(dict(current, expires_at="2026-11-12T11:00:00Z"))
        with self.assertRaisesRegex(ValueError, "NATIVE_SUPPLIER_REQUEST_EXPIRY"):
            handoff.market.verify_request(expanded, digest(expanded), NOW, DAY)
        with self.assertRaisesRegex(ValueError, "NATIVE_SUPPLIER_AUTHORIZATION_EXPIRED"):
            handoff.market.verify_request(raw, digest(raw), grant_end, DAY)
        partial = copy.deepcopy(current)
        partial["inputs"][0].pop("native_supplier_expires_at")
        partial_raw = encoded(partial)
        with self.assertRaises(ValueError):
            handoff.market.verify_request(partial_raw, digest(partial_raw), NOW, DAY)

        collector = handoff.collector
        bodies = {feed: nyfed(feed) if feed in {"sofr", "tgcr", "effr"} else archive(feed)
                  for feed in collector.FEED_ORDER}

        def fetch(url, limit):
            return next(bodies[key] for key, spec in collector.source.FEEDS.items() if spec[0] == url)

        permitted = self.root / "permitted"
        archive_transport = LocalTransport(self.root / "index_archive")
        with patch.object(collector.source, "now", return_value=NOW):
            collector.collect(permitted, code_sha="a"*40, fetcher=fetch, existing_input_root=self.dest,
                              transport=archive_transport)
        retained = (permitted / "inputs/request.json").read_bytes()
        self.assertEqual(json.loads(retained)["expires_at"], grant_end)
        index = self.root / "indexed"
        capture_ref = dict(root=str(permitted), execution_sha256=digest((permitted / "execution.json").read_bytes()))
        with patch.object(collector.source, "now", return_value=NOW):
            catalog, index_receipt = a4_data_center.build([capture_ref], cutoff=NOW, output_dir=index,
                transport=archive_transport, code_sha="b"*40)
        indexed = (index / "inputs/request.json").read_bytes()
        indexed_request = json.loads(indexed)
        self.assertEqual(indexed_request["expires_at"], grant_end)
        self.assertEqual(catalog["native_input_state"]["status"], "ORIGINAL_HASHES_VERIFIED")
        self.assertEqual(catalog["current_diagnosis"]["status"], "READY_RESEARCH_ONLY")
        self.assertEqual(len(index_receipt["analysis_publication"]), 2)
        with patch.object(collector.source, "now", return_value=grant_end):
            transport = unittest.mock.Mock()
            with self.assertRaisesRegex(ValueError, "PRIMARY_SUPPLIER_AUTHORIZATION_EXPIRED"):
                collector.publish_analysis(transport, indexed, (index / "market_analysis.json").read_bytes(),
                                           cutoff=indexed_request["available_at"])
            transport.write.assert_not_called()
            index_expired = self.root / "index_expired"
            index_transport = LocalTransport(self.root / "unwritten")
            with self.assertRaisesRegex(ValueError, "DATA_CENTER_PUBLICATION_FAILED"):
                a4_data_center.build([capture_ref], cutoff=NOW, output_dir=index_expired,
                    transport=index_transport, source_transport=archive_transport, code_sha="b"*40)
            self.assertFalse((index_expired / "execution.json").exists())
            self.assertFalse(any(p.is_file() for p in index_transport.root.rglob("*")))
            expired = self.root / "expired"
            collector.collect(expired, code_sha="a"*40, fetcher=fetch, existing_input_root=self.dest)
        inputs = json.loads((expired / "inputs/request.json").read_bytes())["inputs"]
        self.assertTrue(all(spec["kind"] == "macro_primary" for spec in inputs))
        self.assertEqual(json.loads((expired / "market_analysis.json").read_bytes())["status"], "DATA_BLOCKED")

    def test_same_packet_reuses_exact_bytes_and_existing_a4_loader(self):
        first=self.run_prepare();before={str(p):p.read_bytes() for p in self.dest.rglob('*') if p.is_file()}
        self.assertEqual(first,self.run_prepare())
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.dest.rglob('*') if p.is_file()})
        report=handoff.market.load_report(self.dest/'request.json',self.dest,first['request_sha256'],cutoff=NOW)
        self.assertEqual(report['market_assessment']['status'],'READY_RESEARCH_ONLY')
        self.assertEqual(first['native_ready_axes'],10)
        for key in handoff.SAFETY:self.assertEqual(first[key],handoff.SAFETY[key])
        self.assertFalse(first['source_originals_independently_replayed'])
        self.assertTrue(first['upstream_rights_review_required'])

    def test_same_session_alternate_consumed_after_primary_output_missing(self):
        alternate = self.root / 'alternate'
        alternate_pin = self.pin()
        shutil.copytree(self.source, alternate)
        self.packet.update(git_head='b'*40)
        (self.source/'source_audit.csv').unlink()
        receipt = handoff.prepare_with_fallback(self.source, self.pin(), cutoff=NOW, output_dir=self.dest,
            fallback_root=alternate, fallback_pin=alternate_pin)
        self.assertEqual(receipt['primary_unavailable_reason'], 'NATIVE_HANDOFF_OUTPUT_UNAVAILABLE')
        self.assertEqual(receipt['source_manifest_sha256'], alternate_pin)
        report = handoff.market.load_report(self.dest/'request.json', self.dest,
            receipt['request_sha256'], cutoff=NOW)
        self.assertEqual(report['market_assessment']['status'], 'READY_RESEARCH_ONLY')
        self.assertFalse(receipt['supplier_rights_certified'])

    def test_alternate_does_not_hide_bad_pin_or_remove_configured_credit(self):
        alternate = self.root / 'alternate'
        pin = self.pin()
        shutil.copytree(self.source, alternate)
        with self.assertRaisesRegex(ValueError, 'MANIFEST_HASH'):
            handoff.prepare_with_fallback(self.source, 'f'*64, cutoff=NOW, output_dir=self.dest,
                fallback_root=alternate, fallback_pin=pin)
        with self.assertRaisesRegex(ValueError, 'FALLBACK_CREDIT_PAIR'):
            handoff.prepare_with_fallback(self.source, 'f'*64, cutoff=NOW, output_dir=self.dest,
                fallback_root=alternate, fallback_pin=pin, credit_root=self.root/'credit', credit_pin='a'*64)
        self.assertFalse(self.dest.exists())

    def test_stale_primary_cannot_hide_invalid_producer_identity(self):
        alternate = self.root / 'alternate'
        alternate_pin = self.pin()
        shutil.copytree(self.source, alternate)
        self.packet.update(requested_as_of='2026-11-10', resolved_as_of='2026-11-10', builder_sha256='b'*64)
        with self.assertRaisesRegex(ValueError, 'PRODUCER_IDENTITY'):
            handoff.prepare_with_fallback(self.source, self.pin(), cutoff=NOW, output_dir=self.dest,
                fallback_root=alternate, fallback_pin=alternate_pin)
        self.assertFalse(self.dest.exists())

    def test_stale_or_incomplete_primary_cannot_hide_changed_output(self):
        alternate = self.root / 'alternate'
        alternate_pin = self.pin()
        shutil.copytree(self.source, alternate)
        self.packet.update(requested_as_of='2026-11-10', resolved_as_of='2026-11-10')
        (self.source/'input_metrics.csv').unlink()
        (self.source/'input_context.csv').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'OUTPUT_HASH'):
            handoff.prepare_with_fallback(self.source, self.pin(), cutoff=NOW, output_dir=self.dest,
                fallback_root=alternate, fallback_pin=alternate_pin)
        self.assertFalse(self.dest.exists())

    def test_missing_primary_credit_original_uses_complete_alternate(self):
        alternate = self.root / 'alternate'
        primary_pin = self.pin()
        shutil.copytree(self.source, alternate)
        alternate_manifest = dict(self.packet, git_head='b'*40)
        alternate_raw = encoded(alternate_manifest)
        (alternate / 'manifest.json').write_bytes(alternate_raw)
        primary_credit = self.root / 'credit'
        alternate_credit = self.root / 'alternate-credit'
        retained_credit_input(primary_credit, now=NOW)
        shutil.copytree(primary_credit, alternate_credit)
        (primary_credit / 'hy.csv').unlink()
        credit_pin = digest((primary_credit / 'request.json').read_bytes())
        receipt = handoff.prepare_with_fallback(self.source, primary_pin, cutoff=NOW, output_dir=self.dest,
            credit_root=primary_credit, credit_pin=credit_pin, fallback_root=alternate,
            fallback_pin=digest(alternate_raw), fallback_credit_root=alternate_credit, fallback_credit_pin=credit_pin)
        self.assertEqual(receipt['primary_unavailable_reason'], 'NATIVE_HANDOFF_CREDIT_UNAVAILABLE')
        self.assertEqual(len(receipt['current_credit_original_sha256s']), 2)

    def test_alternate_credit_requires_both_registered_originals(self):
        alternate = self.root / 'alternate'
        alternate_pin = self.pin()
        shutil.copytree(self.source, alternate)
        alternate_credit = self.root / 'alternate-credit'
        request, _ = retained_credit_input(alternate_credit, now=NOW)
        request['inputs'] = [spec for spec in request['inputs'] if spec.get('source_id') == 'fred:BAMLH0A0HYM2']
        raw = encoded(request)
        (alternate_credit / 'request.json').write_bytes(raw)
        self.packet.update(git_head='b'*40)
        (self.source/'source_audit.csv').unlink()
        with self.assertRaisesRegex(ValueError, 'FALLBACK_CREDIT_INCOMPLETE'):
            handoff.prepare_with_fallback(self.source, self.pin(), cutoff=NOW, output_dir=self.dest,
                credit_root=self.root/'credit', credit_pin='a'*64, fallback_root=alternate,
                fallback_pin=alternate_pin, fallback_credit_root=alternate_credit, fallback_credit_pin=digest(raw))
        self.assertFalse(self.dest.exists())

    def test_credit_expiry_is_distinguished_from_future_clock(self):
        root = self.root / 'credit'
        retained_credit_input(root, now=NOW)
        raw = (root / 'request.json').read_bytes()
        request = json.loads(raw)
        request.update(available_at='2026-11-11T23:00:00Z', expires_at='2026-11-12T09:00:00Z')
        for spec in request['inputs']:
            spec['collected_at'] = '2026-11-11T22:00:00Z'
        stale = encoded(request)
        with self.assertRaisesRegex(ValueError, 'CREDIT_EXPIRED'):
            handoff.verify_credit_request(stale, digest(stale), NOW, DAY)
        request['inputs'][1]['collected_at'] = '2026-11-12T11:00:00Z'
        expired_with_future_source = encoded(request)
        with self.assertRaisesRegex(ValueError, 'SOURCE_AFTER_REQUEST'):
            handoff.verify_credit_request(expired_with_future_source, digest(expired_with_future_source), NOW, DAY)
        valid_expired = json.loads(stale)
        valid_expired['session'] = '2026-11-13'
        future_session = encoded(valid_expired)
        with self.assertRaisesRegex(ValueError, 'FUTURE_CREDIT_SESSION'):
            handoff.verify_credit_request(future_session, digest(future_session), NOW, DAY)
        request.update(available_at='2026-11-12T11:00:00Z', expires_at='2026-11-12T12:00:00Z')
        future = encoded(request)
        with self.assertRaisesRegex(ValueError, 'REQUEST_CLOCK_OR_EXPIRY'):
            handoff.verify_credit_request(future, digest(future), NOW, DAY)

    def test_manifest_pin_and_changed_member_fail_before_writes(self):
        pin=self.pin()
        with self.assertRaisesRegex(ValueError,'MANIFEST_HASH'):
            handoff.prepare(self.source,'b'*64,cutoff=NOW,output_dir=self.dest)
        (self.source/'input_metrics.csv').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'OUTPUT_HASH'):
            handoff.prepare(self.source,pin,cutoff=NOW,output_dir=self.dest)
        self.assertFalse(self.dest.exists())

    def test_separately_pinned_current_credit_originals_keep_original_specs_and_clocks(self):
        credit_root=self.root/'credit';request,bodies=retained_credit_input(credit_root,now=NOW)
        pin=digest((credit_root/'request.json').read_bytes())
        result=self.run_prepare(current_credit_input_root=credit_root,current_credit_request_sha256=pin)
        prepared=json.loads((self.dest/'request.json').read_bytes())
        selected=[s for s in prepared['inputs'] if handoff.collector.credit_source_input(s)]
        self.assertEqual(len(selected),2);self.assertEqual(result['current_credit_request_sha256'],pin)
        for original in request['inputs'][1:3]:
            spec=next(s for s in selected if s['sha256']==original['sha256'])
            self.assertEqual({k:v for k,v in spec.items() if k!='path'},
                {k:v for k,v in original.items() if k!='path'})
            self.assertEqual((self.dest/spec['path']).read_bytes(),bodies[original['path']])
        report=handoff.market.load_report(self.dest/'request.json',self.dest,result['request_sha256'],cutoff=NOW)
        self.assertEqual(report['status'],'READY_RESEARCH_ONLY')
        self.assertEqual(report['macro_direction_inputs']['hy_oas']['value'],3.2)
        self.assertEqual(result['native_ready_axes'],10)
        self.assertFalse(result['supplier_rights_certified']);self.assertFalse(result['training_allowed'])

    def test_configured_credit_requires_both_arguments_and_independent_request_pin(self):
        credit_root=self.root/'credit';retained_credit_input(credit_root,now=NOW)
        with self.assertRaisesRegex(ValueError,'CREDIT_ARGUMENT_PAIR'):
            self.run_prepare(current_credit_input_root=credit_root)
        raw=(credit_root/'request.json').read_bytes()
        with self.assertRaises(ValueError):
            self.run_prepare(current_credit_input_root=credit_root,current_credit_request_sha256='f'*64)
        self.assertFalse(self.dest.exists());self.assertEqual((credit_root/'request.json').read_bytes(),raw)

    def test_corrupt_or_stale_current_credit_cannot_emit_a_request(self):
        credit_root=self.root/'credit';request,bodies=retained_credit_input(credit_root,now=NOW)
        pin=digest((credit_root/'request.json').read_bytes());(credit_root/'hy.csv').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'CREDIT_ORIGINAL_HASH'):
            self.run_prepare(current_credit_input_root=credit_root,current_credit_request_sha256=pin)
        stale=b'DATE,BAMLH0A0HYM2\n2026-10-01,3.2\n';(credit_root/'hy.csv').write_bytes(stale)
        request['inputs'][1]['sha256']=digest(stale);(credit_root/'request.json').write_bytes(encoded(request))
        with self.assertRaisesRegex(ValueError,'CREDIT_NOT_CURRENT'):
            self.run_prepare(current_credit_input_root=credit_root,
                current_credit_request_sha256=digest((credit_root/'request.json').read_bytes()))
        self.assertFalse(self.dest.exists())

    def test_credit_changed_during_native_replay_is_refused_before_publication(self):
        credit_root=self.root/'credit';retained_credit_input(credit_root,now=NOW)
        pin=digest((credit_root/'request.json').read_bytes());original=handoff.market.native_risk
        def changed(*args,**kwargs):
            result=original(*args,**kwargs);(credit_root/'ig.csv').write_bytes(b'changed');return result
        with patch.object(handoff.market,'native_risk',side_effect=changed),self.assertRaisesRegex(ValueError,'CREDIT_CHANGED'):
            self.run_prepare(current_credit_input_root=credit_root,current_credit_request_sha256=pin)
        self.assertFalse(self.dest.exists())

    def test_old_session_and_unready_producer_never_renew(self):
        for change in [dict(requested_as_of='2026-11-10'),dict(status='BLOCKED'),dict(orders_generated=True),
                       dict(truth_class='PIT_VERIFIED'),dict(builder_sha256='b'*64),dict(ledger_mutated=0)]:
            self.packet=copy.deepcopy(self.manifest);self.packet.update(change)
            with self.subTest(change=change),self.assertRaises(ValueError):self.run_prepare()
        self.assertFalse(self.dest.exists())

    def test_wrong_manifest_shape_is_a_finite_refusal(self):
        for payload in ([], {'outputs':[]}):
            raw=encoded(payload);(self.source/'manifest.json').write_bytes(raw)
            with self.subTest(payload=payload),self.assertRaisesRegex(ValueError,'MANIFEST_SCHEMA'):
                handoff.prepare(self.source,digest(raw),cutoff=NOW,output_dir=self.dest)
        self.assertFalse(self.dest.exists())

    def test_calendar_artifact_hash_and_mapping_remain_mandatory(self):
        raw=self.bodies['calendar'].replace(b'2026-11-11',b'2026-11-10')
        self.replace('calendar',raw)
        with self.assertRaises(ValueError):self.run_prepare()
        self.assertFalse(self.dest.exists())

    def test_future_row_clock_fails_original_native_validator(self):
        frame=handoff.market.clock.table(self.bodies['metrics'])
        frame.loc[frame.index[-1],'available_from']='2026-11-12T10:00:01Z'
        self.replace('metrics',frame.to_csv(index=False).encode())
        with self.assertRaisesRegex(ValueError,'future_available_from'):self.run_prepare()
        with self.assertRaisesRegex(ValueError, 'future_available_from'):
            self.run_prepare(current_credit_input_root=self.root/'missing-credit',
                current_credit_request_sha256='a'*64)
        (self.source/'source_audit.csv').unlink()
        with self.assertRaisesRegex(ValueError, 'future_available_from'):
            self.run_prepare()
        self.assertFalse(self.dest.exists())

    def test_missing_required_credit_does_not_emit_partial_request(self):
        frame=handoff.market.clock.table(self.bodies['metrics'])
        self.replace('metrics',frame[frame.axis!='credit'].to_csv(index=False).encode())
        with self.assertRaisesRegex(ValueError,'TEN_AXIS_NOT_READY'):self.run_prepare()
        credit_root=self.root/'credit';retained_credit_input(credit_root,now=NOW)
        with self.assertRaisesRegex(ValueError,'TEN_AXIS_NOT_READY'):
            self.run_prepare(current_credit_input_root=credit_root,
                current_credit_request_sha256=digest((credit_root/'request.json').read_bytes()))
        self.assertFalse(self.dest.exists())

    def test_source_lineage_and_truth_cannot_be_relabelled(self):
        frame=handoff.market.clock.table(self.bodies['metrics'])
        for column,value in [('source_sha256','c'*64),('truth_class','PIT_VERIFIED')]:
            changed=frame.copy();changed.loc[0,column]=value
            self.replace('metrics',changed.to_csv(index=False).encode())
            with self.subTest(column=column),self.assertRaisesRegex(ValueError,'ROW_LINEAGE_OR_TRUTH'):self.run_prepare()

    def test_source_change_during_native_replay_is_refused(self):
        original=handoff.market.native_risk
        def changed(*args,**kw):
            result=original(*args,**kw)
            (self.source/'source_audit.csv').write_bytes(b'changed')
            return result
        with patch.object(handoff.market,'native_risk',changed),self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):
            self.run_prepare()
        self.assertFalse(self.dest.exists())

    def test_destination_conflict_checked_before_any_object_write(self):
        self.dest.mkdir();(self.dest/'request.json').write_bytes(b'unrelated')
        with self.assertRaisesRegex(ValueError,'DESTINATION_CONFLICT'):self.run_prepare()
        self.assertEqual([p.name for p in self.dest.iterdir()],['request.json'])

    def test_input_output_overlap_refused(self):
        with self.assertRaisesRegex(ValueError,'PATH_OVERLAP'):self.run_prepare(output_dir=self.source/'output')

    def test_interruption_before_receipt_has_no_commit_marker_and_resumes(self):
        original=handoff.exclusive
        def interrupted(path,body):
            if Path(path).name=='native-preparation.json':raise OSError('synthetic interruption')
            return original(path,body)
        with patch.object(handoff,'exclusive',interrupted),self.assertRaises(OSError):self.run_prepare()
        self.assertFalse((self.dest/'request.sha256').exists())
        self.run_prepare()
        self.assertTrue((self.dest/'native-preparation.json').exists())
        self.assertTrue((self.dest/'request.sha256').exists())

    def test_runtime_identity_change_before_publication_refused(self):
        current=handoff.market.implementation_identity(); changed=dict(current,synthetic='a'*64)
        with patch.object(handoff.market,'implementation_identity',side_effect=[current,changed]),\
             self.assertRaisesRegex(ValueError,'CODE_CHANGED'):self.run_prepare()
        self.assertFalse(self.dest.exists())

    def test_hosted_attempt_root_and_native_failure_gate_in_real_shell(self):
        workflow=yaml.safe_load((ROOT/'.github/workflows/daily_crisis_monitor.yml').read_text())
        steps=workflow['jobs']['monitor']['steps']
        step=next(s for s in steps if s.get('id')=='a4_native_prepare')
        self.assertIn('A4_NATIVE_SOURCE_MANIFEST_SHA256',step['if'])
        self.assertTrue(step['continue-on-error'])
        self.assertLess(step['run'].index('A4_NATIVE_INPUT_ROOT='),step['run'].index('python tools/prepare_'))
        collect=next(s for s in steps if s.get('id')=='a4_primary_collect')
        self.assertIn('${A4_NATIVE_INPUT_ROOT:-outputs/market_analysis_inputs}',collect['run'])
        diagnostic=next(s for s in steps if s.get('id')=='daily_crisis')
        self.assertIn('!cancelled()',diagnostic['if'])
        self.assertEqual(diagnostic['env']['NATIVE_OUTCOME'],"${{ steps.a4_native_prepare.outcome }}")
        self.assertIn('--market-analysis-upstream-blocked',diagnostic['run'])
        self.assertIn('${A4_INPUT_ROOT:-${A4_NATIVE_INPUT_ROOT:-outputs/market_analysis_inputs}}',diagnostic['run'])
        bash=str(Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Git/bin/bash.exe') if os.name=='nt' else shutil.which('bash')
        self.assertTrue(bash and Path(bash).is_file())
        baseline=dict(os.environ,RESEARCH_ENABLED='false',PRIMARY_ENABLED='true',FINANCING_ENABLED='false',
            PRIMARY_CONFIG='success',PRIMARY='success',DATA_CENTER='success',NATIVE_PIN='',CREDIT_PIN='',NATIVE='failure')
        cases=[({},True),({'NATIVE_PIN':'a'*64,'NATIVE':'success'},True)]
        cases += [({'NATIVE_PIN':'a'*64,'CREDIT_PIN':'b'*64,'NATIVE':'success'},True),
                  ({'CREDIT_PIN':'b'*64,'NATIVE':'success'},False)]
        cases += [({'NATIVE_PIN':'a'*64,'NATIVE':state},False) for state in ('failure','skipped','cancelled')]
        cases += [({'NATIVE_PIN':'a'*64,'NATIVE':'success','PRIMARY_ENABLED':'false'},False)]
        cases += [({'SUPPLIER_REVIEW_PIN':'c'*64,'NATIVE':'success'},False),
                  ({'SUPPLIER_REVIEW_PIN':'c'*64,'NATIVE_PIN':'a'*64,'NATIVE':'failure'},False),
                  ({'SUPPLIER_REVIEW_PIN':'c'*64,'NATIVE_PIN':'a'*64,'NATIVE':'success'},True)]
        for fields,passed in cases:
            with self.subTest(fields=fields):
                result=subprocess.run([bash,'-c',steps[-1]['run']],env=dict(baseline,**fields),capture_output=True,timeout=10)
                self.assertEqual(result.returncode==0,passed)

    def test_hosted_credit_arguments_are_default_off_and_separately_pinned_in_decoded_shell(self):
        workflow=yaml.safe_load((ROOT/'.github/workflows/daily_crisis_monitor.yml').read_text())
        step=next(s for s in workflow['jobs']['monitor']['steps'] if s.get('id')=='a4_native_prepare')
        bash=str(Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Git/bin/bash.exe') if os.name=='nt' else shutil.which('bash')
        script=step['run'].replace('${{ github.run_id }}','witness').replace('${{ github.run_attempt }}','1')
        script='python() { printf "%s\\n" "$@" > "$ARG_FILE"; }\n'+script
        for i,pin in enumerate(('', 'b'*64)):
            with self.subTest(credit_configured=bool(pin)):
                work=self.root/str(i);work.mkdir();args=work/'args.txt';envfile=work/'environment.txt'
                env=dict(os.environ,NATIVE_MANIFEST_SHA256='a'*64,CURRENT_CREDIT_REQUEST_SHA256=pin,
                    SUPPLIER_REVIEW_SHA256='c'*64 if pin else '',
                    ARG_FILE=args.as_posix(),GITHUB_ENV=envfile.as_posix())
                result=subprocess.run([bash,'-c',script],cwd=work,env=env,capture_output=True,timeout=10)
                self.assertEqual(result.returncode,0,result.stderr.decode(errors='replace'))
                tokens=args.read_text().splitlines()
                if pin:
                    self.assertEqual(tokens[tokens.index('--current-credit-input-root')+1],
                        'outputs/market_analysis_inputs/current_credit')
                    self.assertEqual(tokens[tokens.index('--current-credit-request-sha256')+1],pin)
                    self.assertEqual(tokens[tokens.index('--supplier-review-root')+1],
                        'outputs/market_analysis_inputs/supplier_review')
                    self.assertEqual(tokens[tokens.index('--supplier-review-sha256')+1],'c'*64)
                else:self.assertNotIn('--current-credit-input-root',tokens)
                if not pin:self.assertNotIn('--supplier-review-root',tokens)
                self.assertIn('A4_NATIVE_INPUT_ROOT=outputs/a4_native_preparation/witness-1',envfile.read_text())


if __name__=='__main__':unittest.main()
