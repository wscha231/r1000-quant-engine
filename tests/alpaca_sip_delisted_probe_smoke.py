"""Offline coverage for the exact S0 workflow, using a synthetic provider and Drive."""
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from tools import alpaca_sip_delisted_probe as probe
from tools.twelve_private_capture import Refused, digest, encoded


MASTER = "a" * 40
SHA = "b" * 64
WINDOW = ("2026-12-11T01:00:00Z", "2026-12-11T03:00:00Z")
FOLDER = "fixture-data-folder"


def subjects():
    return {
        symbol: dict(exchange=exchange, first=probe.START, last=last, cusip=f"TEST{i:05d}",
                     identity_refs=[{}], binding_ref=None)
        for i, (symbol, (exchange, last)) in enumerate(probe.SUBJECTS.items(), 1)
    }


def control():
    return dict(schema=probe.SCHEMA, expected_master=MASTER, not_before_utc=WINDOW[0], expires_at_utc=WINDOW[1],
                code_pins={p: digest((probe.campaign.ROOT / p).read_bytes()) for p in probe.PINS},
                subjects=subjects(), owner_sha256=SHA, data_folder_id=FOLDER, rights_ref={},
                orders=[dict(sha256=sha) for sha in probe.REVIEWED_ORDERS])


class FakeDrive:
    token = "fixture-drive-token"

    def __init__(self):
        self.objects = {}

    def request(self, url, **_):
        query = parse_qs(urlsplit(url).query)["q"][0]
        parts = query.split("'")
        name, folder = parts[1], parts[3]
        return encoded(dict(files=[dict(id=key, name=name, parents=[folder], size=str(len(raw)))
                                  for key, (parent, stored_name, raw) in self.objects.items()
                                  if (parent, stored_name) == (folder, name)]))

    def check(self, file_id, parent, **_):
        if self.objects[file_id][0] != parent:
            raise AssertionError("wrong parent")

    def read(self, file_id, size):
        raw = self.objects[file_id][2]
        if len(raw) > size:
            raise AssertionError("wrong read size")
        return raw

    def write(self, folder, raw, suffix):
        file_id = "fixture-object-" + str(len(self.objects))
        sha = digest(raw)
        self.objects[file_id] = (folder, sha + suffix, raw)
        return dict(file_id=file_id, sha256=sha, bytes=len(raw))


class FakeMeter:
    def __init__(self, fixtures, sessions, *, paginate=None, no_terminal=None, forbidden_assets=()):
        self.identity = dict(price_gets=0, auth_sha256=SHA, run_id=41)
        self.fixtures, self.sessions = fixtures, sessions
        self.rows, self.requests, self.states = 0, [], {}
        self.paginate, self.no_terminal = paginate, no_terminal
        self.forbidden_assets = forbidden_assets

    def save(self):
        pass

    def perform(self, url, **_):
        endpoint = urlsplit(url)
        self.requests.append(url)
        if endpoint.path.startswith("/v2/assets/"):
            cusip = endpoint.path.split("/")[-1]
            if (cusip,) != self.asset_symbols:
                raise AssertionError("unbound asset path")
            symbol, row = next((s, r) for s, r in self.fixtures.items() if r["cusip"] == cusip)
            if symbol in self.forbidden_assets:
                raise Refused("PERMISSION")  # RuntimeMeter's HTTP 403 refusal.
            return encoded(dict(id=f"00000000-0000-0000-0000-{int(cusip[4:]):012d}",
                                exchange=row["exchange"], symbol=symbol, cusip=cusip, status="inactive",
                                name="Synthetic company", **{"class": "us_equity"}))
        query = parse_qs(endpoint.query)
        symbol = query["symbols"][0]
        last = self.fixtures[symbol]["last"]
        return encoded(dict(next_page_token="excess-page" if symbol == self.paginate else None,
                            bars={symbol: [dict(t=day + "T05:00:00Z", o=2, h=3, l=1, c=2, v=100)
                                           for day in sorted(self.sessions) if day <= last
                                           and (symbol != self.no_terminal or day != last)]}))


class DelistedProbeTests(unittest.TestCase):
    def test_control_pins_scope_and_duplicates(self):
        grant = probe.grant_body(SHA, MASTER, *WINDOW)
        value = control()
        self.assertEqual(probe.validate_control(value, grant), value)
        value["subjects"]["PX"]["last"] = "2024-09-30"
        with self.assertRaisesRegex(Refused, "S0_SUBJECT"):
            probe.validate_control(value, grant)
        value = control()
        value["subjects"]["PX"]["cusip"] = value["subjects"]["CELG"]["cusip"]
        with self.assertRaisesRegex(Refused, "S0_ID_COLLISION"):
            probe.validate_control(value, grant)
        value["code_pins"][probe.PINS[0]] = SHA
        with self.assertRaisesRegex(Refused, "S0_PINS"):
            probe.validate_control(value, grant)

    def test_public_carrier_has_no_private_fields(self):
        carrier = dict(schema=probe.SCHEMA, control_sha256=SHA, approval_reference="fixture")
        inputs = dict(campaign_nonce=probe.NONCE, private_research_authorized=True,
                      noncommercial_terms_acknowledged=True, campaign_control=json.dumps(carrier))
        self.assertEqual(probe.event_control(dict(inputs=inputs)), carrier)
        with self.assertRaisesRegex(Refused, "S0_EVENT"):
            probe.event_control(dict(inputs=dict(inputs, private_root_folder_id=FOLDER)))
        carrier["asset_id"] = "synthetic"
        with self.assertRaisesRegex(Refused, "S0_EVENT"):
            probe.event_control(dict(inputs=dict(inputs, campaign_control=json.dumps(carrier))))

    def test_fixed_slot_refuses_duplicate_or_rerun(self):
        run = dict(id=41, head_sha=MASTER, head_branch="master", status="in_progress", event="workflow_dispatch",
                   run_attempt=1, display_title="a1-sip " + probe.NONCE)
        with patch.object(probe.campaign, "campaign_run_pages", return_value=[run]):
            self.assertIs(probe.history(MASTER, 41), run)
        with patch.object(probe.campaign, "campaign_run_pages", return_value=[run, dict(run, id=42)]):
            with self.assertRaisesRegex(Refused, "S0_SLOT_USED_OR_UNKNOWN"):
                probe.history(MASTER, 41)
        with patch.object(probe.campaign, "campaign_run_pages", return_value=[dict(run, run_attempt=2)]):
            with self.assertRaisesRegex(Refused, "S0_RUN"):
                probe.history(MASTER, 41)

    def test_preflight_owner_record_must_be_exact(self):
        carrier = dict(control_sha256=SHA, approval_reference="fixture")
        run = dict(created_at="2026-12-11T01:10:00Z", run_started_at="2026-12-11T01:12:00Z")
        grant = probe.grant_body(SHA, MASTER, *WINDOW)
        with patch.object(probe.capture, "_fixed_spy_owner_record", return_value=dict(grant, dispatches=True)):
            with self.assertRaisesRegex(Refused, "S0_OWNER"):
                probe.authority(carrier, MASTER, run)
        with patch.object(probe.capture, "_fixed_spy_owner_record", return_value=grant) as owner:
            real_utc = probe.campaign.utc
            with patch.object(probe.campaign, "utc", side_effect=lambda v=None: real_utc(v or run["run_started_at"])):
                with patch.object(probe, "verify_tip", return_value=None):
                    self.assertEqual(probe.authority(carrier, MASTER, run)[0], grant)
            self.assertEqual(owner.call_args.kwargs["window"], (WINDOW[0], run["created_at"]))

    def collection_fixture(self, *, unbound=(), **faults):
        value = control()
        sessions = {probe.START, *(row["last"] for row in value["subjects"].values())}
        refs = {symbol: f"00000000-0000-0000-0000-{i:012d}"
                for i, symbol in enumerate(value["subjects"], 1) if symbol not in unbound}
        return FakeDrive(), value, FakeMeter(value["subjects"], sessions, **faults), refs

    def collect_fixture(self, drive, value, meter, refs):
        original_request = probe.capture.request_pages
        with patch.object(probe.capture, "request_pages",
                          side_effect=lambda *a, **kw: original_request(*a, pause=lambda _: None, **kw)):
            return probe.collect(drive, value, meter, "test-key", "test-secret", meter.sessions, refs)

    def receipt_statuses(self, drive, meter):
        name = meter.checkpoint_sha + ".json"
        summaries = [json.loads(raw) for _, stored_name, raw in drive.objects.values() if stored_name == name]
        self.assertEqual(len(summaries), 1)
        return {row["symbol"]: row["status"] for row in summaries[0]["subjects"]}

    def test_inactive_identity_and_exact_terminals(self):
        for faults, expected in (
                ({}, (True, 24, 16, 8)),
                (dict(paginate="PX", no_terminal="AGN"), (True, 23, 15, 6)),
                (dict(paginate="PX", no_terminal="AGN", unbound=("TWX",)), (False, 20, 13, 5))):
            with self.subTest(faults=faults):
                drive, value, meter, refs = self.collection_fixture(**faults)
                passed = self.collect_fixture(drive, value, meter, refs)
                self.assertEqual(meter.examined, 8)
                self.assertEqual(len(self.receipt_statuses(drive, meter)), 8)
                self.assertNotIn("page_token", " ".join(meter.requests))
                self.assertEqual((passed, len(meter.requests), meter.identity["price_gets"],
                                  meter.states["VALID_COLLECTED"]), expected)

    def test_six_bound_subjects_pass_without_calls_for_unbound_subjects(self):
        unbound = ("CELG", "ESRX")
        drive, value, meter, refs = self.collection_fixture(unbound=unbound, forbidden_assets=unbound)
        passed = self.collect_fixture(drive, value, meter, refs)
        self.assertTrue(passed)
        self.assertEqual((len(meter.requests), meter.identity["price_gets"], meter.states["VALID_COLLECTED"]), (18, 12, 6))
        statuses = self.receipt_statuses(drive, meter)
        self.assertEqual({s for s, status in statuses.items() if status == "S0_IDENTITY_UNBOUND"}, set(unbound))
        for url in meter.requests:
            endpoint = urlsplit(url)
            self.assertNotIn(endpoint.path, {"/v2/assets/" + value["subjects"][s]["cusip"] for s in unbound})
            self.assertFalse(set(parse_qs(endpoint.query).get("symbols", ())) & set(unbound))

    def test_bound_subject_permission_failure_stops_collection(self):
        drive, value, meter, refs = self.collection_fixture(unbound=("CELG", "ESRX"), forbidden_assets=("MON",))
        with self.assertRaisesRegex(Refused, "^PERMISSION$"):
            self.collect_fixture(drive, value, meter, refs)
        self.assertEqual(len(meter.requests), 1)
        self.assertEqual(meter.identity["price_gets"], 0)

    def test_bound_subject_asset_id_mismatch_quarantines_and_fails_threshold(self):
        drive, value, meter, refs = self.collection_fixture(unbound=("CELG", "ESRX"))
        refs["MON"] = "00000000-0000-0000-0000-000000000099"
        self.assertFalse(self.collect_fixture(drive, value, meter, refs))
        self.assertEqual(self.receipt_statuses(drive, meter)["MON"], "S0_IDENTITY")
        self.assertEqual((len(meter.requests), meter.identity["price_gets"], meter.states["VALID_COLLECTED"]), (16, 10, 5))
        self.assertFalse(any(parse_qs(urlsplit(url).query).get("symbols") == ["MON"] for url in meter.requests))

    def test_claim_and_independent_budget_counters(self):
        drive = FakeDrive()
        name = digest(probe.CLAIM) + ".json"
        self.assertEqual(probe.drive_items(drive, FOLDER, name), [])
        drive.write(FOLDER, probe.CLAIM, ".json")
        self.assertEqual(len(probe.drive_items(drive, FOLDER, name)), 1)
        for counter, cap in probe.LIMITS.items():
            with self.subTest(counter=counter), tempfile.TemporaryDirectory() as root:
                meter = probe.campaign.RuntimeMeter(probe.LIMITS, Path(root) / "meter.json", WINDOW[1],
                    dict(parent_checkpoint_sha256=None, examined_before=0), clock=lambda: probe.campaign.utc(WINDOW[0]))
                meter.debit({counter: cap})
                with self.assertRaisesRegex(Refused, "CAMPAIGN_BUDGET_" + counter.upper()):
                    meter.debit({counter: 1})

    def test_reused_symbol_and_price_seventeenth_get_fail(self):
        row = subjects()["PX"]
        wrong = dict(id="00000000-0000-0000-0000-000000000001", symbol="PX", cusip="DIFFERENT", exchange="NYSE",
                     status="active", name="Other issuer", **{"class": "us_equity"})
        with self.assertRaisesRegex(Refused, "S0_IDENTITY"):
            probe.historical_asset(encoded(wrong), "PX", row)
        meter = FakeMeter({}, set())
        meter.identity["price_gets"] = probe.PRICE_GETS
        get = probe.guarded_prices(meter, "PX", row["last"], (), {})
        with self.assertRaisesRegex(Refused, "S0_PRICE_BUDGET"):
            probe.capture.request_pages(["PX"], "raw", probe.START, "2018-10-31", "k", "s", get=get, pause=lambda _: None)
        self.assertEqual(meter.requests, [])

    def test_historical_binding_refuses_ticker_fallback_and_mutated_source(self):
        drive = FakeDrive()
        value = control()

        def retain(raw):
            return drive.write(FOLDER, raw, ".json")

        official = retain(b"fixture exchange evidence")
        provider = retain(b"fixture dated provider evidence")
        value["orders"] = [official, official]
        value["rights_ref"] = retain(encoded(dict(
            schema="a1-reviewed-account-rights-v1", provider="alpaca", purpose="PRIVATE_NONCOMMERCIAL_RESEARCH",
            historical_sip_allowed=True, private_retention_allowed=True, supplier_expiry=None,
            source_documents=[official], credential_binding=digest(b"fixture-key\0fixture-secret"))))
        for row in value["subjects"].values():
            row["identity_refs"] = [official]
        row = value["subjects"]["PX"]
        asset = "00000000-0000-0000-0000-000000000001"
        binding = dict(schema="a1-sip-historical-asset-binding-v1", provider="alpaca", symbol="PX",
                       exchange=row["exchange"], cusip=row["cusip"], first=row["first"], last=row["last"],
                       asset_id=asset, symbol_fallback_excluded=True, provider_evidence=provider)
        row["binding_ref"] = retain(encoded(binding))
        self.assertEqual(probe.check_rights_and_evidence(drive, FOLDER, value, "fixture-key", "fixture-secret"),
                         {"PX": asset})
        row["binding_ref"] = retain(encoded(dict(binding, symbol_fallback_excluded=False)))
        with self.assertRaisesRegex(Refused, "S0_HISTORICAL_BINDING"):
            probe.check_rights_and_evidence(drive, FOLDER, value, "fixture-key", "fixture-secret")
        row["binding_ref"] = retain(encoded(dict(binding, provider_evidence=dict(provider, sha256=SHA))))
        with self.assertRaisesRegex(Refused, "RESUME_OBJECT_HASH"):
            probe.check_rights_and_evidence(drive, FOLDER, value, "fixture-key", "fixture-secret")


if __name__ == "__main__":
    unittest.main()
