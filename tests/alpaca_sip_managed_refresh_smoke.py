"""Synthetic component isolation; no credentials, provider or Drive transport."""
from contextlib import ExitStack
from copy import deepcopy
from datetime import date, datetime, timedelta
from functools import lru_cache, partial
import gzip
import io
import json
from pathlib import Path
import re
import socket
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import alpaca_sip_managed_refresh as runtime
from tools import alpaca_sip_benchmark_repair as repair
from tools import alpaca_sip_qqq_warmup as warmup


cap = runtime.capture
FULL = ["2026-10-21", "2026-10-22", "2026-10-23"]
HELD = "BASELINE_COVERAGE_OR_LIFECYCLE_REVIEW_REQUIRED"


def bar(day):
    return dict(t=day + "T04:00:00Z", o=10, h=11, l=9, c=10.5, v=100)


def asset(symbol):
    return dict(symbol=symbol, id="00000000-0000-0000-0000-000000000001",
                exchange="NASDAQ", status="active", **{"class": "us_equity"})


class Reply:
    status = 200

    def __init__(self, body):
        self.body = body
        self.fp = SimpleNamespace(raw=SimpleNamespace(_sock=SimpleNamespace(settimeout=lambda _: None)))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read1(self, n):
        result, self.body = self.body[:n], self.body[n:]
        return result


class Opener:
    def __init__(self):
        self.urls = []
        self.asset_ids = {}

    def open(self, request, **_):
        self.urls.append(request.full_url)
        url = urlsplit(request.full_url)
        if "/assets/" in url.path:
            record = asset(url.path.rsplit("/", 1)[1])
            record["id"] = self.asset_ids.get(record["symbol"], record["id"])
            return Reply(runtime.encoded(record))
        query = parse_qs(url.query)
        end = (date.fromisoformat(query["end"][0][:10]) + timedelta(days=1)).isoformat()
        days = sorted(runtime.expected_sessions(query["start"][0][:10], end))
        return Reply(runtime.encoded(dict(bars={t: [bar(d) for d in days]
            for t in query["symbols"][0].split(",")}, next_page_token=None)))


class MemoryDrive:
    root_id, owner, token, free = "fixture-root-123", "fixture-owner", "fixture-token", 2 * 1024**3

    def __init__(self, meter):
        self.meter = meter
        self.objects, self.parents, self.names, self.checked = {}, {}, {}, []

    def seed(self, folder, body, ext=".json"):
        fid = "fixture-object-" + str(len(self.objects) + 1).zfill(6)
        self.objects[fid], self.parents[fid], self.names[fid] = body, folder, runtime.digest(body) + ext
        return dict(file_id=fid, sha256=runtime.digest(body), bytes=len(body))

    def cost(self):
        self.meter.debit(dict(drive_requests=1, drive_bytes=100))

    def check(self, fid, parent=None, folder=False):
        self.cost()
        if fid in {"fixture-data-123", "fixture-journal-123", "fixture-evidence-123"} and parent == self.root_id:
            return
        self.checked.append(fid)
        runtime.require(fid in self.objects and self.parents[fid] == parent, "FIXTURE_OWNER")

    def read(self, fid, limit=16_000_000):
        self.cost()
        body = self.objects[fid]
        runtime.require(len(body) <= limit, "FIXTURE_LIMIT")
        return body

    def request(self, url, **_):
        self.cost()
        query = parse_qs(urlsplit(url).query)["q"][0]
        parent = re.search(r"'([^']+)' in parents", query).group(1)
        name = re.search(r"name = '([^']+)'", query)
        return runtime.encoded(dict(files=[dict(id=fid, name=self.names[fid], size=str(len(body)))
            for fid, body in self.objects.items() if self.parents[fid] == parent
            and (name is None or self.names[fid] == name.group(1))]))

    def write(self, folder, body, ext):
        self.cost()
        self.meter.reserve_storage(len(body))
        return self.seed(folder, body, ext)


class ComponentHoldTests(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(ExitStack())
        # Refuse default transports or child collectors if a fixture regresses.
        stack.enter_context(patch.object(socket, "create_connection", side_effect=AssertionError("network")))
        stack.enter_context(patch.object(runtime.subprocess, "run", side_effect=AssertionError("child")))
        stack.enter_context(patch.object(cap.time, "sleep", return_value=None))
        stack.enter_context(patch.dict("os.environ", {
            "GITHUB_SHA": "2" * 40, "ALPACA_API_KEY": "fixture-key",
            "ALPACA_API_SECRET": "fixture-secret"}, clear=True))
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.now = runtime.campaign.utc("2026-10-24T00:30:00Z")
        allowance = dict(provider_gets=20, drive_requests=200, drive_bytes=100_000_000, storage_bytes=2_000_000)
        identity = dict(run_id=1, run_attempt=1, source_sha="2" * 40,
                        parent_checkpoint_sha256=None, examined_before=0)
        self.opener = Opener()
        self.meter = runtime.campaign.RuntimeMeter(allowance, self.root / "meter.json",
            (self.now + timedelta(seconds=300)).isoformat(), identity,
            clock=lambda: self.now, opener=self.opener)
        self.drive = MemoryDrive(self.meter)
        self.control = dict(task_key="R1000-SYNTHETIC-COMPONENT-HOLD-ONLY", max_symbols_per_run=4,
            private_root_folder_id=self.drive.root_id, private_data_folder_id="fixture-data-123",
            journal_folder_id="fixture-journal-123", evidence_folder_id="fixture-evidence-123",
            authorized_tickers=["AAPL", "MSFT"], backfill_tickers=[], max_runs=2,
            per_run_allowance=allowance, inventory_sha256="a" * 64,
            owner_sha256=runtime.digest(self.drive.owner.encode()),
            credential_binding=runtime.digest(b"fixture-key\0fixture-secret"),
            expires_at=(self.now + timedelta(seconds=300)).isoformat(), max_active_seconds_per_run=300)
        self.identities = {t: self.drive.seed(self.control["evidence_folder_id"], runtime.encoded(asset(t)))
                           for t in self.control["authorized_tickers"]}

    def baseline(self, dates, *, split=None, start="2026-10-21", end="2026-10-24",
                 scope=None, evidence=None):
        """Construct original response pages and matching normalized bytes."""
        names, members, pages, normalized = sorted(dates), {}, [], []
        for basis, grid in (("raw", dates), ("split", split if split is not None else dates)):
            payload = runtime.encoded(dict(bars={t: [bar(d) for d in grid[t]] for t in names},
                                           next_page_token=None, adjustment=basis))
            h = runtime.digest(payload)
            members[h + ".json"] = payload
            pages.append(dict(symbols=names, adjustment=basis, page=0, bytes=len(payload),
                              sha256=h, member=h + ".json"))
        for t in names:
            for basis, grid in (("raw", dates), ("split", split if split is not None else dates)):
                normalized.extend(cap.normalize([bar(d) for d in grid[t]], t, basis, start, end))
        meta = dict(schema=cap.SCHEMA, source=cap.SOURCE, symbols=names,
            collected=[t for t in names if dates[t]], no_bars=[t for t in names if not dates[t]],
            start=start, end=end, asof=cap.mapping_asof(end), seed_sha256="a" * 64,
            source_sha="2" * 40, pages=pages, raw_adjustments=["raw", "split"],
            historical_identity_verified=False, pit_verified=False,
            source_admission=False, commercial_use_authorized=False)
        if scope is not None or evidence is not None:
            meta.update(cohort_scope=scope, asset_precheck=evidence)
        members["capture.json"] = runtime.encoded(meta)
        folder = self.control["private_data_folder_id"]
        raw = self.drive.seed(folder, cap.zip_bytes(members), ".zip")
        norm = self.drive.seed(folder, gzip.compress(b"".join(runtime.encoded(r) for r in normalized), mtime=0), ".jsonl.gz")
        receipt = dict(meta, pages=len(pages), rows=len(normalized), raw_object=raw, normalized_object=norm)
        ref = self.drive.seed(folder, runtime.encoded(receipt))
        return dict(provider="alpaca_sip", symbols=names, receipt=ref)

    def scoped_baseline(self, dates, **kwargs):
        evidence = []
        for ticker in sorted(dates):
            raw = runtime.encoded(asset(ticker))
            evidence.append(dict(symbol=ticker,
                url="https://paper-api.alpaca.markets/v2/assets/" + ticker,
                collected_at_utc="2026-10-24T00:00:00Z", http_status=200,
                response_utf8=raw.decode(), sha256=runtime.digest(raw)))
        scope = dict(task_key="R1000-SYNTHETIC-ARCHIVED-ASSET-ONLY",
                     namespace="fixture-managed-source", input_sha256="a" * 64)
        return self.baseline(dates, scope=kwargs.pop("scope", scope),
                             evidence=kwargs.pop("evidence", evidence), **kwargs)

    def collect(self, groups, tracked=("AAPL", "MSFT"), prior=None, held=None,
                session="2026-10-23"):
        return runtime.collect_groups(self.drive, self.meter, self.control,
            dict(groups=groups, asset_identity_refs=self.identities), set(tracked), prior or {}, held or {},
            session, "fixture-key", "fixture-secret", lambda: self.now)

    def execute(self, groups, tracked=("AAPL", "MSFT")):
        gate = runtime.managed.evaluate_market_session(now_utc=self.now, min_close_age_minutes=120)
        return runtime.execute(self.control, "b" * 64,
            dict(active_tickers=list(tracked[:1]), watch_tickers=list(tracked[1:])),
            dict(groups=groups, asset_identity_refs=self.identities), [dict(id=1, head_sha="2" * 40)],
            self.drive, self.meter, dict(run_id=1, head="2" * 40), "fixture-key", "fixture-secret",
            lambda: self.now, market_preflight=gate)

    def test_strict_bootstrap_still_refuses_incomplete_partition(self):
        group = self.baseline(dict(AAPL=FULL, MSFT=FULL[1:]))
        with self.assertRaisesRegex(runtime.IncompleteBootstrapCoverage, "^MANAGED_BOOTSTRAP_INCOMPLETE_GRID$") as caught:
            runtime.bootstrap_coverage(self.drive, self.control, dict(groups=[group]), {"AAPL", "MSFT"})
        self.assertEqual(caught.exception.coverage, {"AAPL": FULL[-1]})
        self.assertEqual(caught.exception.held, {"MSFT": HELD})

    def benchmark_window(self):
        end = "2026-10-24"
        sessions = sorted(runtime.expected_sessions("2026-09-01", end))[-22:]
        sdk = asset("QQQ")
        sdk["asset_class"] = sdk.pop("class")
        observed = "2026-10-24T00:20:00Z"
        ref = self.drive.seed(self.control["evidence_folder_id"], runtime.encoded(sdk))
        self.control.update(not_before=observed, max_runs=1, max_symbols_per_run=2,
                            authorized_tickers=["AAPL", "QQQ"], execution_tickers=["AAPL", "QQQ"],
                            backfill_tickers=["QQQ"], first_capture_identity={
                                "schema": "a1-managed-first-capture-identity-v1",
                                "expires_at": self.control["expires_at"],
                                "assets": {"QQQ": dict(sdk, sdk_ref=ref, observed_at=observed)},
                                "benchmark_window": {"start": sessions[0], "end": end},
                            })
        return sessions

    def test_transient_benchmark_has_exact_window_and_uses_existing_tail(self):
        sessions = self.benchmark_window()
        baseline = self.baseline({"AAPL": FULL[:1]}, end=FULL[1])
        observed = self.now

        class FixedDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return observed.astimezone(tz)

        with patch.object(cap, "datetime", FixedDateTime):
            self.control["authorized_tickers"].append("MSFT")
            self.control["authorized_tickers"].sort()
            result = self.execute([baseline], tracked=("AAPL", "MSFT"))
        self.assertEqual(result["session"], sessions[-1])
        self.assertEqual(result["session_coverage"], dict(policy_tracked=2, execution_scoped=2,
            current=2, held=0, pending=0, outside_scope=1, all_tracked_same_session=False))
        terminal = next(r for sha, r in runtime.journal_rows(self.drive, self.control)
                        if sha == result["checkpoint_sha256"])
        self.assertEqual(terminal["coverage_updates"], {"AAPL": sessions[-1], "QQQ": sessions[-1]})
        self.assertEqual(terminal["rows"], 2 * (22 + 2))
        self.assertEqual([row["symbol"] for row in terminal["first_capture_identity_evidence"]], ["QQQ", "QQQ"])
        queries = [parse_qs(urlsplit(url).query) for url in self.opener.urls if "/bars?" in url]
        self.assertEqual(len(queries), 4)
        for query in queries:
            ticker = query["symbols"][0]
            self.assertEqual(query["start"][0][:10], sessions[0] if ticker == "QQQ" else FULL[1])
            self.assertEqual(query["end"][0][:10], sessions[-1])

    def retained_qqq_control(self):
        stocks = [f"T{i:03}" for i in range(606)]
        scope = sorted([*stocks, "QQQ", "SPY"])
        self.control.update(
            not_before="2026-11-26T00:15:00Z", expires_at="2026-12-10T00:15:00Z",
            max_runs=10, max_symbols_per_run=608, authorized_tickers=scope,
            execution_tickers=scope, retained_qqq_from_session="2026-11-25",
        )
        return [*stocks, "SPY"], scope

    def test_retained_qqq_scope_cannot_backfill_or_expand_the_grant(self):
        _, scope = self.retained_qqq_control()
        self.assertEqual(runtime.retained_qqq_start(self.control, set(scope)), "2026-11-25")
        cases = [
            ({"backfill_tickers": ["QQQ"]}, "SCOPE"),
            ({"include_previous_close": True}, "SCOPE"),
            ({"first_capture_identity": {}}, "SCOPE"),
            ({"cadence": {}}, "SCOPE"),
            ({"max_symbols_per_run": 609}, "SCOPE"),
            ({"max_runs": 11}, "LIMIT"),
            ({"expires_at": "2026-12-10T00:15:01Z"}, "LIMIT"),
            ({"per_run_allowance": {**self.control["per_run_allowance"], "provider_gets": 1001}}, "LIMIT"),
            ({"retained_qqq_from_session": "2026-11-24"}, "WINDOW"),
            ({"retained_qqq_from_session": "2026-11-99"}, "WINDOW"),
        ]
        for change, reason in cases:
            with self.subTest(change=change), self.assertRaisesRegex(
                runtime.Refused, f"^MANAGED_RETAINED_QQQ_{reason}$"
            ):
                runtime.retained_qqq_start(dict(self.control, **change), set(scope))

    def test_retained_qqq_requires_existing_grid_and_requests_only_new_sessions(self):
        # Use the fixture calendar with a narrow test scope at the collector boundary.
        self.control["retained_qqq_from_session"] = FULL[2]
        group = self.scoped_baseline({"AAPL": FULL[:2], "QQQ": FULL[:2]}, end=FULL[2])
        updated, held, reused, _, rows = self.collect([group], tracked=("AAPL", "QQQ"))
        self.assertEqual(updated, {"AAPL": FULL[2], "QQQ": FULL[2]})
        self.assertEqual((held, reused, rows), ({}, [], 4))
        queries = [parse_qs(urlsplit(url).query) for url in self.opener.urls if "/bars?" in url]
        self.assertEqual({query["adjustment"][0] for query in queries}, {"raw", "split"})
        self.assertTrue(all(query["start"][0][:10] == query["end"][0][:10] == FULL[2] for query in queries))
        before = len(self.opener.urls)
        for groups, reason in (
            ([self.scoped_baseline({"AAPL": FULL[:2]}, end=FULL[2])], "BASELINE"),
            ([self.scoped_baseline({"AAPL": FULL[:1], "QQQ": FULL[:1]}, end=FULL[1])], "GAP_BEFORE_SCOPE"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(
                runtime.Refused, f"^MANAGED_RETAINED_QQQ_{reason}$"
            ):
                self.collect(groups, tracked=("AAPL", "QQQ"))
        self.assertEqual(len(self.opener.urls), before)

    def test_retained_qqq_partial_session_cannot_publish_complete(self):
        roster, scope = self.retained_qqq_control()
        session = self.control["retained_qqq_from_session"]
        gate = dict(ready=True, session_date=session, checked_at_utc=self.now.isoformat())
        updates = dict.fromkeys(set(scope) - {"QQQ"}, session)
        with patch.object(runtime.managed, "cadence_market_gate", return_value=gate), \
                patch.object(runtime, "provider_endpoint_gate", return_value={"ready": True}), \
                patch.object(runtime, "collect_groups", return_value=(updates, {"QQQ": "NO_DATA"}, [], [], 0)):
            with self.assertRaisesRegex(runtime.Refused, "^MANAGED_RETAINED_QQQ_INCOMPLETE$"):
                runtime.execute(
                    self.control, "b" * 64, dict(active_tickers=roster, watch_tickers=[]), {},
                    [dict(id=1, head_sha="2" * 40)], self.drive, self.meter,
                    dict(run_id=1, head="2" * 40), "fixture-key", "fixture-secret",
                    lambda: self.now, market_preflight=gate,
                )
        states = {row["state"]: row for _, row in runtime.journal_rows(self.drive, self.control)}
        self.assertEqual(set(states), {"RESERVED", "BLOCKED"})
        self.assertEqual(states["BLOCKED"]["reason"], "MANAGED_RETAINED_QQQ_INCOMPLETE")
        self.assertEqual(states["BLOCKED"]["held"], {"QQQ": "NO_DATA"})

    def standing_fixture(self):
        self.now = runtime.campaign.utc("2026-12-11T00:30:00Z")
        self.meter.deadline = self.now + timedelta(minutes=5)
        self.meter.allowance.update(provider_gets=1000, drive_requests=6000,
                                    drive_bytes=512 * 1024**2, storage_bytes=8 * 1024**2)
        roster = ["AES", "TECH", "SPY", *(f"T{i:03}" for i in range(604))]
        scope = sorted([*roster, "QQQ"])
        self.control.update(
            not_before="2026-12-10T00:00:00Z", expires_at="2026-12-18T00:00:00Z",
            max_runs=10, max_symbols_per_run=608, authorized_tickers=scope,
            execution_tickers=scope, retained_qqq_from_session="2026-12-10",
            per_run_allowance=self.meter.allowance.copy(),
        )
        self.identities = {}
        witnesses = {}
        for session in ("2026-12-10", "2026-12-11", "2026-12-14", "2026-12-15", "2026-12-16"):
            witnesses[session] = dict(schema="a1-managed-standing-lifecycle-v1", session=session,
                observed_at="2026-12-10T20:00:00Z", expires_at="2026-12-17T12:00:00Z", lifecycle={})
        for ordinal, (symbol, venue, cik) in enumerate(
                (("AES", "NYSE", "0000874761"), ("TECH", "Nasdaq", "0000842023")), 2):
            record = dict(asset(symbol), exchange=venue.upper(), status="inactive",
                          id=f"00000000-0000-0000-0000-{ordinal:012}")
            self.identities[symbol] = self.seed_standing(record)
            for session, witness in witnesses.items():
                witness["lifecycle"][symbol] = dict(session=session, asof=session, closing_bar=None,
                    issuer_cik=cik, venue=venue, provider_security_id=record["id"],
                    identity_sha256=self.identities[symbol]["sha256"],
                    state="OFFICIAL_SUSPENSION_BEFORE_REGULAR_OPEN",
                    evidence=[f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{'1' * 18}/fixture.htm"])
        self.control["standing_lifecycle_refs"] = {day: self.seed_standing(w) for day, w in witnesses.items()}
        return roster, scope, witnesses

    def seed_standing(self, payload):
        return self.drive.seed(self.control["evidence_folder_id"], runtime.encoded(payload))

    def execute_standing(self, roster, groups=(), *, event="schedule", run_id=1, history=None):
        return runtime.execute(
            self.control, runtime.sha(self.control), dict(active_tickers=roster, watch_tickers=[]),
            dict(groups=list(groups), asset_identity_refs=self.identities),
            history if history is not None else [dict(id=run_id, head_sha="2" * 40)],
            self.drive, self.meter, dict(event=event, run_id=run_id, head="2" * 40),
            "fixture-key", "fixture-secret", lambda: self.now,
            meter_verifier=lambda *_: None,
            market_preflight=runtime.capture_market_gate(self.control, self.now),
        )

    def test_standing_608_source_from_origins_and_two_official_nontrades(self):
        roster, scope, _ = self.standing_fixture()
        session, previous = "2026-12-10", "2026-12-09"
        priced = [ticker for ticker in scope if ticker not in ("AES", "TECH")]
        groups = [self.scoped_baseline(dict.fromkeys(priced[i:i + cap.GROUP_SIZE], [previous]),
                    start=previous, end=session) for i in range(0, len(priced), cap.GROUP_SIZE)]
        # The protected code has no dated proof input: all 608 require a price baseline.
        refs = self.control.pop("standing_lifecycle_refs")
        fake_pages = partial(cap.request_pages, pause=lambda _: None)
        with patch.object(runtime, "expected_sessions", lru_cache()(runtime.expected_sessions)), \
                patch.object(cap, "request_pages", side_effect=fake_pages):
            with self.assertRaisesRegex(runtime.Refused, "^MANAGED_RETAINED_QQQ_BASELINE$"):
                self.execute_standing(roster, groups)
            self.assertFalse(self.opener.urls)
            # A separately empty synthetic journal represents a new, independently approved control.
            self.control["journal_folder_id"] = "fixture-new-journal-123"
            self.control["standing_lifecycle_refs"] = refs
            self.meter.used.update(dict.fromkeys(self.meter.used, 0))
            result = self.execute_standing(roster, groups)
        coverage = result["session_coverage"]
        self.assertEqual((coverage["execution_scoped"], coverage["current"], coverage["official_nontrading"],
                          coverage["pending"], result["rows"], result["reused"]), (608, 606, 2, 0, 1212, 0))
        self.assertIs(result["source_admission"], False)
        rows = runtime.journal_rows(self.drive, self.control)
        complete = next(value for _, value in rows if value["state"] == "COMPLETE")
        self.assertEqual(set(complete["coverage_updates"]), set(priced))
        self.assertEqual(len(complete["receipts"]), 152)
        self.assertEqual(set(complete["standing_lifecycle"]["nontrading"]), {"AES", "TECH"})
        self.assertEqual(complete["standing_lifecycle"]["target_lifecycle_sha256"], refs[session]["sha256"])
        self.assertNotIn("reviewed_close_continuation", complete)
        self.assertEqual(sum("/assets/" in url for url in self.opener.urls), 606)
        self.assertEqual(sum("/bars?" in url for url in self.opener.urls), 304)
        self.assertFalse(any("AES" in url or "TECH" in url for url in self.opener.urls))
        for url in (url for url in self.opener.urls if "/bars?" in url):
            query = parse_qs(urlsplit(url).query)
            self.assertEqual((query["start"][0][:10], query["end"][0][:10], query["asof"][0]),
                             (session, session, session))
        before = len(self.opener.urls)
        history = [dict(id=i, head_sha="2" * 40) for i in (1, 2)]
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_RETAINED_QQQ_SESSION_REPLAY$"):
            self.execute_standing(roster, groups, run_id=2, history=history)
        self.assertEqual(len(self.opener.urls), before)
        self.assertEqual(runtime.journal_rows(self.drive, self.control), rows)

    def test_standing_five_dates_and_missing_or_cross_session_proof(self):
        roster, scope, witnesses = self.standing_fixture()
        refs = runtime.standing_lifecycle_refs(self.control, set(scope), "2026-12-10")
        bootstrap = dict(asset_identity_refs=self.identities)
        for session, ref in refs.items():
            now = runtime.campaign.utc((date.fromisoformat(session) + timedelta(days=1)).isoformat()
                                       + "T00:30:00Z")
            self.assertIn(now.weekday(), range(1, 6))  # The existing 00:30 UTC Tue-Sat cron.
            gate = runtime.capture_market_gate(self.control, now)
            self.assertEqual((gate["ready"], gate["session_date"]), (True, session))
            self.assertTrue(runtime.provider_endpoint_gate(session, now)["ready"])
            proof = runtime.load_standing_lifecycle(self.drive, self.control, bootstrap, refs, session,
                                                    lambda: now)
            self.assertEqual(proof["target_lifecycle_sha256"], ref["sha256"])
            self.assertEqual(proof["nontrading"], witnesses[session]["lifecycle"])
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_STANDING_LIFECYCLE_EVENT$"):
            self.execute_standing(roster, event="workflow_dispatch")
        ref = refs.pop("2026-12-10")
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_STANDING_LIFECYCLE_MISSING$"):
            self.execute_standing(roster)
        refs["2026-12-10"] = refs["2026-12-11"]
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_STANDING_LIFECYCLE_REPLAY$"):
            self.execute_standing(roster)
        refs.pop("2026-12-11")
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_STANDING_LIFECYCLE_SESSION$"):
            self.execute_standing(roster)
        refs["2026-12-10"] = ref
        self.control["reviewed_close_continuation"] = {}
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_STANDING_LIFECYCLE_SCOPE$"):
            runtime.standing_lifecycle_refs(self.control, set(scope), "2026-12-10")
        self.assertFalse(self.opener.urls)
        self.assertFalse(runtime.journal_rows(self.drive, self.control))

    def test_standing_control_pins_grant_and_unchanged_per_run_caps(self):
        self.standing_fixture()
        ref = next(iter(self.control["standing_lifecycle_refs"].values()))
        self.control.update(
            schema=runtime.SCHEMA, repository=runtime.REPO, policy_sha256="3" * 64,
            private_noncommercial=True, supplier_rights_verified=True, source_admission=False,
            rights_ref=ref, bootstrap_ref=ref, opening_evidence_ref=ref,
            opening_evidence_sha256=ref["sha256"], source_history_sha256="4" * 64, deployment={},
            opening_usage=dict.fromkeys(runtime.TOTAL_KEYS, 0),
            cumulative_ceiling=dict({k: 10 * v for k, v in self.control["per_run_allowance"].items()},
                                    active_seconds=54_000, dispatches=10),
            code_pins=dict.fromkeys(runtime.required_code_pins(self.control), "5" * 64),
        )
        def validate():
            return runtime.validate_control(self.control, "a" * 64, "3" * 64, self.now)
        signed_digest = validate()
        self.assertIn(runtime.RECONCILIATION_PIN, self.control["code_pins"])
        self.control["standing_lifecycle_refs"].pop("2026-12-16")
        self.assertNotEqual(validate(), signed_digest)
        self.control["max_runs"] = 11
        with self.assertRaises(runtime.Refused):
            validate()
        self.control["max_runs"] = 10
        self.control["per_run_allowance"]["provider_gets"] += 1
        self.control["cumulative_ceiling"]["provider_gets"] += 10
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_RETAINED_QQQ_LIMIT$"):
            validate()

    def test_standing_modified_missing_and_duplicate_identity_and_clocks(self):
        roster, _, witnesses = self.standing_fixture()
        day = "2026-12-10"
        cases = [
            ("IDENTITY", "AES", "provider_security_id", witnesses[day]["lifecycle"]["TECH"]["provider_security_id"]),
            ("IDENTITY", "AES", "issuer_cik", "0000876661"),
            ("IDENTITY", "AES", "asof", "2026-12-09"),
            ("IDENTITY", "AES", "identity_sha256", "9" * 64),
            ("CLOCK", None, "observed_at", "2026-12-11T00:31:00Z"),
            ("CLOCK", None, "expires_at", "2026-12-11T00:30:00Z"),
            ("CLOCK", None, "observed_at", None),
        ]
        refs = self.control["standing_lifecycle_refs"]
        for code, symbol, field, value in cases:
            with self.subTest(field=field, value=value):
                data = deepcopy(witnesses[day])
                target = data if symbol is None else data["lifecycle"][symbol]
                target[field] = value
                if field == "issuer_cik":
                    # A self-consistent URL for the wrong issuer passes URL validation.
                    target["evidence"] = [
                        url.replace("/874761/", "/876661/") for url in target["evidence"]
                    ]
                refs[day] = self.seed_standing(data)
                with self.assertRaisesRegex(runtime.Refused, "^MANAGED_STANDING_LIFECYCLE_" + code + "$"):
                    self.execute_standing(roster)
        refs[day] = dict(self.seed_standing(witnesses[day]), sha256="f" * 64)
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_OBJECT_HASH$"):
            self.execute_standing(roster)
        duplicate = runtime.encoded(witnesses[day]).replace(b'"AES":', b'"AES":{},"AES":')
        refs[day] = self.drive.seed(self.control["evidence_folder_id"], duplicate)
        with self.assertRaisesRegex(runtime.Refused, "^INVALID_JSON$"):
            self.execute_standing(roster)
        refs[day] = self.seed_standing(witnesses[day])
        self.identities.pop("AES")
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_STANDING_LIFECYCLE_IDENTITY$"):
            self.execute_standing(roster)
        self.assertFalse(self.opener.urls)
        self.assertFalse(runtime.journal_rows(self.drive, self.control))

    def test_standing_rejects_coverage_replay_gap_and_delayed_get(self):
        self.standing_fixture()
        session = "2026-12-10"
        refs = self.control["standing_lifecycle_refs"]
        proof = runtime.load_standing_lifecycle(self.drive, self.control,
                    dict(asset_identity_refs=self.identities), refs, session, lambda: self.now)
        for last in (session, "2026-12-08"):
            with self.subTest(last=last), self.assertRaisesRegex(
                    runtime.Refused, "^MANAGED_STANDING_LIFECYCLE_ADJACENCY$"):
                runtime.collect_groups(self.drive, self.meter, self.control, dict(groups=[]),
                    {"SPY"}, {"SPY": last}, {}, session, "fixture-key", "fixture-secret",
                    lambda: self.now, standing_close=proof)
        proof["expires_at"] = self.now.isoformat()
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_STANDING_LIFECYCLE_CLOCK$"):
            runtime.collect_groups(self.drive, self.meter, self.control, dict(groups=[]),
                {"SPY"}, {}, {}, session, "fixture-key", "fixture-secret", lambda: self.now,
                standing_close=proof,
                verified_baseline=({"SPY": "2026-12-09"}, {"SPY": asset("SPY")["id"]}))
        self.assertFalse(self.opener.urls)

    def test_standing_expiry_during_meter_save_stops_provider_transport(self):
        _, _, witnesses = self.standing_fixture()
        session = "2026-12-10"
        expiry = self.now + timedelta(seconds=1)
        witness = witnesses[session]
        witness["expires_at"] = expiry.isoformat()
        refs = self.control["standing_lifecycle_refs"]
        refs[session] = self.seed_standing(witness)
        bootstrap = dict(groups=[], asset_identity_refs=self.identities)
        proof = runtime.load_standing_lifecycle(self.drive, self.control, bootstrap, refs, session,
                                                lambda: self.now)
        save = self.meter.save

        def delayed_accounting():
            save()
            if self.meter.used["provider_gets"]:
                self.now = expiry

        with patch.object(self.meter, "save", side_effect=delayed_accounting), \
                self.assertRaisesRegex(runtime.Refused, "^MANAGED_STANDING_LIFECYCLE_CLOCK$"):
            runtime.collect_groups(self.drive, self.meter, self.control, bootstrap,
                {"SPY"}, {}, {}, session, "fixture-key", "fixture-secret", lambda: self.now,
                standing_close=proof,
                verified_baseline=({"SPY": "2026-12-09"}, {"SPY": asset("SPY")["id"]}))
        self.assertEqual(self.now, expiry)
        self.assertEqual(self.meter.used["provider_gets"], 1)  # Conservative pre-send debit.
        self.assertIsNone(self.meter.last_transport_failure)
        self.assertFalse(self.opener.urls)

    def test_standing_expiry_after_complete_lookup_stops_drive_transport(self):
        roster, scope, witnesses = self.standing_fixture()
        session = "2026-12-10"
        expiry = self.now + timedelta(seconds=1)
        witness = witnesses[session]
        witness["expires_at"] = expiry.isoformat()
        self.control["standing_lifecycle_refs"][session] = self.seed_standing(witness)
        origin_persist, lookup, write = cap.persist_object, self.drive.request, self.drive.write

        def slow_lookup(url, **kwargs):
            payload = lookup(url, **kwargs)
            self.now = expiry
            return payload

        def persist(drive, folder, raw, extension):
            if folder == self.control["journal_folder_id"] and runtime.decode(raw)["state"] == "COMPLETE":
                with patch.object(self.drive, "request", side_effect=slow_lookup):
                    return origin_persist(drive, folder, raw, extension)
            return origin_persist(drive, folder, raw, extension)

        def transport(folder, raw, extension):
            if runtime.decode(raw)["state"] == "COMPLETE":
                self.meter.perform("https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart",
                                   method="POST", body=raw)
            return write(folder, raw, extension)

        coverage = dict.fromkeys(set(scope) - {"AES", "TECH"}, session)
        with patch.object(cap, "persist_object", side_effect=persist), \
                patch.object(self.drive, "write", side_effect=transport), \
                patch.object(runtime, "collect_groups", return_value=(coverage, {}, [], [], 1212)), \
                self.assertRaisesRegex(runtime.Refused, "^MANAGED_STANDING_LIFECYCLE_CLOCK$"):
            self.execute_standing(roster)
        rows = {row["state"]: row for _, row in runtime.journal_rows(self.drive, self.control)}
        self.assertEqual(self.now, expiry)
        self.assertFalse(self.opener.urls)
        self.assertEqual(set(rows), {"RESERVED", "BLOCKED"})
        self.assertEqual(rows["BLOCKED"]["reason"], "MANAGED_STANDING_LIFECYCLE_CLOCK")
        self.assertNotIn("managed_checkpoint_sha256", self.meter.identity)
        self.assertIsNone(self.meter.drive_create_check)

    def test_standing_incomplete_grid_cannot_publish(self):
        roster, scope, _ = self.standing_fixture()
        session = "2026-12-10"
        updates = dict.fromkeys(set(scope) - {"AES", "TECH", "QQQ"}, session)
        with patch.object(runtime, "collect_groups", return_value=(updates, {"QQQ": "NO_DATA"}, [], [], 1210)):
            with self.assertRaisesRegex(runtime.Refused, "^MANAGED_RETAINED_QQQ_INCOMPLETE$"):
                self.execute_standing(roster)
        rows = runtime.journal_rows(self.drive, self.control)
        self.assertEqual({row["state"] for _, row in rows}, {"RESERVED", "BLOCKED"})
        self.assertFalse(self.opener.urls)

    def test_reviewed_close_keeps_full_roster_and_two_nontrading_members(self):
        from tools import reconcile_a1_managed_close as close

        roster, scope = self.retained_qqq_control()
        session = "2026-12-03"
        self.now = runtime.campaign.utc("2026-12-05T00:30:00Z")
        self.meter.deadline = self.now + timedelta(minutes=5)
        self.control["reviewed_close_continuation"] = {"target_session": session}
        nontrading = {"T000": {"closing_bar": None}, "T001": {"closing_bar": None}}
        eligible = set(scope) - nontrading.keys()
        gate = runtime.capture_market_gate(self.control, self.now)
        self.assertEqual((gate["session_date"], gate["latest_completed_session"]), (session, "2026-12-04"))
        proof = dict(nontrading=nontrading, expires_at=(self.now + timedelta(hours=1)).isoformat())
        with patch.object(close, "reviewed_continuation", return_value=proof) as verify, \
                patch.object(runtime, "collect_groups",
                             return_value=(dict.fromkeys(eligible, session), {}, [], [], 1212)) as collect:
            result = runtime.execute(
                self.control, "b" * 64, dict(active_tickers=roster, watch_tickers=[]), {},
                [dict(id=1, head_sha="2" * 40)], self.drive, self.meter,
                dict(run_id=1, head="2" * 40), "fixture-key", "fixture-secret",
                lambda: self.now, market_preflight=gate,
            )
        self.assertEqual(collect.call_args.args[4], eligible)
        self.assertEqual((verify.call_args.args[4], collect.call_args.args[7], result["session"]),
                         (session, session, session))
        coverage = result["session_coverage"]
        self.assertEqual((coverage["execution_scoped"], coverage["current"], coverage["official_nontrading"],
                          coverage["pending"], result["rows"]), (608, 606, 2, 0, 1212))
        terminal = next(row for _, row in runtime.journal_rows(self.drive, self.control)
                        if row["state"] == "COMPLETE")
        self.assertEqual(terminal["reviewed_close_continuation"], proof)
        self.assertEqual(set(terminal["coverage_updates"]), eligible)

    def test_reviewed_close_refuses_future_target_before_provider(self):
        control = {"reviewed_close_continuation": {"target_session": "2026-12-04"}}
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_REVIEWED_CLOSE_UNSETTLED$"):
            runtime.capture_market_gate(control, runtime.campaign.utc("2026-12-04T00:30:00Z"))

    def test_reviewed_close_does_not_complete_with_delayed_qqq(self):
        from tools import reconcile_a1_managed_close as close

        roster, scope = self.retained_qqq_control()
        session = "2026-12-03"
        self.now = runtime.campaign.utc("2026-12-05T00:30:00Z")
        self.meter.deadline = self.now + timedelta(minutes=5)
        self.control["reviewed_close_continuation"] = {"target_session": session}
        gate = runtime.capture_market_gate(self.control, self.now)
        proof = dict(nontrading={"T000": {}, "T001": {}},
                     expires_at=(self.now + timedelta(hours=1)).isoformat())
        updates = dict.fromkeys(set(scope) - {"T000", "T001", "QQQ"}, session)
        with patch.object(close, "reviewed_continuation", return_value=proof), \
                patch.object(runtime, "collect_groups",
                             return_value=(updates, {"QQQ": "NO_PRICE"}, [], [], 1210)), \
                self.assertRaisesRegex(runtime.Refused, "^MANAGED_RETAINED_QQQ_INCOMPLETE$"):
            runtime.execute(
                self.control, "b" * 64, dict(active_tickers=roster, watch_tickers=[]), {},
                [dict(id=1, head_sha="2" * 40)], self.drive, self.meter,
                dict(run_id=1, head="2" * 40), "fixture-key", "fixture-secret",
                lambda: self.now, market_preflight=gate,
            )
        self.assertEqual({row["state"] for _, row in runtime.journal_rows(self.drive, self.control)},
                         {"RESERVED", "BLOCKED"})

    def test_retained_qqq_same_session_cannot_collect_or_write_twice(self):
        roster, scope = self.retained_qqq_control()
        session = self.control["retained_qqq_from_session"]
        gate = dict(ready=True, session_date=session, checked_at_utc=self.now.isoformat())
        existing = dict(id=1, head_sha="2" * 40)
        policy = dict(active_tickers=roster, watch_tickers=[])
        updates = dict.fromkeys(scope, session)
        with patch.object(runtime.managed, "cadence_market_gate", return_value=gate), \
                patch.object(runtime, "provider_endpoint_gate", return_value={"ready": True}), \
                patch.object(runtime, "collect_groups", return_value=(updates, {}, scope, [], 0)) as collect:
            result = runtime.execute(
                self.control, "b" * 64, policy, {}, [existing], self.drive, self.meter,
                dict(run_id=1, head="2" * 40), "fixture-key", "fixture-secret",
                lambda: self.now, market_preflight=gate,
            )
            self.assertEqual(result["session_coverage"]["current"], 608)
            baseline = runtime.journal_rows(self.drive, self.control)
            with self.assertRaisesRegex(runtime.Refused, "^MANAGED_RETAINED_QQQ_SESSION_REPLAY$"):
                runtime.execute(
                    self.control, "b" * 64, policy, {}, [existing, dict(id=2, head_sha="2" * 40)],
                    self.drive, self.meter, dict(run_id=2, head="2" * 40), "fixture-key", "fixture-secret",
                    lambda: self.now, meter_verifier=lambda *_: None, market_preflight=gate,
                )
            self.assertEqual(collect.call_count, 1)
            self.assertEqual(runtime.journal_rows(self.drive, self.control), baseline)

    def benchmark_gap_control(self):
        self.now = runtime.campaign.utc("2026-11-26T12:00:00Z")
        self.control.update(task_key=runtime.BENCHMARK_GAP_TASK, benchmark_gap_recovery=True,
            not_before="2026-11-26T11:00:00Z", expires_at="2026-11-27T11:00:00Z",
            max_runs=1, max_symbols_per_run=2, authorized_tickers=["QQQ", "SPY"],
            execution_tickers=["QQQ", "SPY"], per_run_allowance=dict(runtime.BENCHMARK_GAP_CAPS),
            bootstrap_ref={"sha256": "a" * 64})
        self.meter = runtime.campaign.RuntimeMeter(self.control["per_run_allowance"],
            self.root / "gap-meter.json", (self.now + timedelta(minutes=5)).isoformat(),
            dict(run_id=1, run_attempt=1, source_sha="2" * 40, managed_control_sha256="b" * 64,
                 parent_checkpoint_sha256=None, examined_before=0),
            clock=lambda: self.now, opener=self.opener)
        self.drive.meter = self.meter
        self.identities = {}

    def test_benchmark_gap_scope_calendar_and_single_named_attempt(self):
        self.benchmark_gap_control()
        scope = runtime.execution_scope(self.control)
        self.assertTrue(runtime.benchmark_gap_recovery(self.control, scope))
        self.assertEqual(runtime.benchmark_gap_market_gate(self.now)["session_date"], "2026-11-24")
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_BENCHMARK_GAP_UNSETTLED$"):
            runtime.benchmark_gap_market_gate(runtime.campaign.utc("2026-11-25T00:14:58Z"))
        for change in ({"max_runs": 2}, {"backfill_tickers": ["SPY"]},
                       {"retained_qqq_from_session": "2026-11-25"}, {"include_previous_close": True},
                       {"authorized_tickers": ["AAPL", "QQQ", "SPY"]}):
            with self.subTest(change=change), self.assertRaisesRegex(runtime.Refused, "^MANAGED_BENCHMARK_GAP_SCOPE$"):
                runtime.benchmark_gap_recovery(dict(self.control, **change), scope)
        current = dict(id=1, head_sha="2" * 40, status="in_progress", event="workflow_dispatch",
                       head_branch="master", run_attempt=1, created_at="2026-11-26T12:00:00Z",
                       display_title=runtime.BENCHMARK_GAP_RUN)
        ctx = dict(run_id=1, head="2" * 40)
        self.assertEqual(runtime.benchmark_gap_history(self.control,
            lambda _: dict(workflow_runs=[current], total_count=1), ctx), [current])
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_BENCHMARK_GAP_ALREADY_ATTEMPTED$"):
            runtime.benchmark_gap_history(self.control, lambda _: dict(
                workflow_runs=[current, dict(current, id=2, status="completed")], total_count=2), ctx)
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_BENCHMARK_GAP_HISTORY$"):
            runtime.benchmark_gap_history(self.control,
                lambda _: dict(workflow_runs=[current], total_count=2), ctx)

    def test_benchmark_gap_archives_exact_window_and_hands_off_one_group(self):
        self.benchmark_gap_control()
        before = [self.scoped_baseline({t: ["2026-11-17"]}, start="2026-11-17", end="2026-11-18")
                  for t in ("SPY", "QQQ")]
        old_bootstrap = dict(groups=before, asset_identity_refs={})
        gate = runtime.benchmark_gap_market_gate(self.now)
        run = dict(id=1, head_sha="2" * 40)
        result = runtime.execute(self.control, "b" * 64, dict(active_tickers=["AAPL", "SPY"], watch_tickers=[]),
            old_bootstrap, [run], self.drive, self.meter, dict(run_id=1, head="2" * 40),
            "fixture-key", "fixture-secret", lambda: self.now, market_preflight=gate)
        self.assertEqual((result["session"], result["rows"], result["held"]), ("2026-11-24", 20, 0))
        self.meter.finish("COMPLETE")
        meter = runtime.decode(self.meter.journal.read_bytes())

        def verify_final(producer, checkpoint):
            return runtime.verify_final_meter(meter, producer, checkpoint, "b" * 64, runtime.BENCHMARK_GAP_CAPS)

        rows = runtime.journal_rows(self.drive, self.control)
        parent, coverage, held = runtime.restore_journal(rows, [run, dict(id=2)], "b" * 64, verify_final)
        self.assertEqual((parent, coverage, held),
            (result["checkpoint_sha256"], {"QQQ": "2026-11-24", "SPY": "2026-11-24"}, {}))
        terminal = next(row for sha256, row in rows if sha256 == parent)
        self.assertEqual(terminal["archival_benchmark_gap"], dict(
            sessions=list(runtime.BENCHMARK_GAP_SESSIONS), baseline_session="2026-11-17", bootstrap_sha256="a" * 64))
        self.assertEqual(len(self.opener.urls), 4)
        queries = [parse_qs(urlsplit(url).query) for url in self.opener.urls if "/bars?" in url]
        self.assertEqual({q["adjustment"][0] for q in queries}, {"raw", "split"})
        self.assertTrue(all(q["symbols"] == ["QQQ,SPY"] and q["feed"] == ["sip"]
                            and q["start"] == ["2026-11-18T00:00:00Z"]
                            and q["end"] == ["2026-11-24T23:59:59Z"] for q in queries))

        # The recovery run proves the chain separately. The new 608 bootstrap
        # uses its latest verified receipt once, while original past groups remain in Drive.
        recovered = dict(provider="alpaca_sip", symbols=["QQQ", "SPY"],
                         receipt=terminal["receipts"][0]["objects"][-1])
        self.control.pop("benchmark_gap_recovery")
        self.retained_qqq_control()
        benchmark = {"QQQ", "SPY"}
        retained = runtime.bootstrap_coverage(self.drive, self.control, dict(groups=[recovered]), benchmark)
        self.assertEqual(retained, coverage)
        self.assertEqual(runtime.missing_windows(benchmark, retained, "2026-11-25", set()),
            ({("2026-11-25", "2026-11-26"): ["QQQ", "SPY"]}, [], {}))
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_BOOTSTRAP_DUPLICATE$"):
            runtime.bootstrap_coverage(self.drive, self.control, dict(groups=before + [recovered]), benchmark)
        self.meter = runtime.campaign.RuntimeMeter(self.control["per_run_allowance"],
            self.root / "tail-meter.json", (self.now + timedelta(minutes=5)).isoformat(),
            dict(run_id=2, run_attempt=1, source_sha="2" * 40, managed_control_sha256="c" * 64,
                 parent_checkpoint_sha256=None, examined_before=0),
            clock=lambda: self.now, opener=self.opener)
        self.drive.meter = self.meter
        tail, held, _, _, count = self.collect([recovered], tracked=("QQQ", "SPY"), session="2026-11-25")
        self.assertEqual((tail, held, count), ({"QQQ": "2026-11-25", "SPY": "2026-11-25"}, {}, 4))
        tail_queries = [parse_qs(urlsplit(url).query) for url in self.opener.urls[4:] if "/bars?" in url]
        self.assertEqual(len(tail_queries), 2)
        self.assertTrue(all(q["start"] == ["2026-11-25T00:00:00Z"]
                            and q["end"] == ["2026-11-25T23:59:59Z"] for q in tail_queries))

    def test_benchmark_gap_requires_the_prior_close_before_any_provider_call(self):
        self.benchmark_gap_control()
        older = self.scoped_baseline({"QQQ": ["2026-11-16"], "SPY": ["2026-11-16"]},
                                    start="2026-11-16", end="2026-11-17")
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_BENCHMARK_GAP_BASELINE$"):
            self.collect([older], tracked=("QQQ", "SPY"), session="2026-11-24")
        self.assertEqual(self.opener.urls, [])

    def test_benchmark_gap_manual_workflow_separates_the_controls(self):
        workflow = (runtime.ROOT / ".github/workflows/free_data_daily_update.yml").read_text(encoding="utf-8")
        self.assertIn(runtime.BENCHMARK_GAP_RUN, workflow)
        self.assertIn("inputs.managed_benchmark_gap && !inputs.managed_refresh", workflow)
        self.assertIn("(!inputs.managed_refresh && !inputs.managed_benchmark_gap)", workflow)
        self.assertIn("inputs.managed_benchmark_gap && secrets.A1_MANAGED_BENCHMARK_GAP_CONTROL || ''", workflow)
        self.assertIn("!inputs.managed_benchmark_gap && secrets.A1_MANAGED_OHLCV_CONTROL || ''", workflow)

    def test_transient_benchmark_refuses_oversized_ranges_before_provider(self):
        self.benchmark_window()
        window = self.control["first_capture_identity"]["benchmark_window"]
        start = window["start"]
        window["start"] = "2026-09-01"
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_BENCHMARK_WINDOW$"):
            self.execute([], tracked=("AAPL",))
        window["start"] = start
        baseline = self.baseline({"AAPL": ["2026-10-20"]}, start="2026-10-20", end=FULL[0])
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_INCREMENTAL_WINDOW$"):
            self.execute([baseline], tracked=("AAPL",))
        self.assertFalse(self.opener.urls)

    def test_new_locator_matches_actual_readback_receipt_and_preserves_exact_object_refs(self):
        group = self.baseline(dict(AAPL=FULL[:2], MSFT=FULL[:2]), end=FULL[-1])
        result = self.execute([group])
        rows = runtime.journal_rows(self.drive, self.control)
        terminal = next(r for h, r in rows if h == result["checkpoint_sha256"])
        self.assertEqual(len(terminal["receipts"]), 1)
        entry = terminal["receipts"][0]
        self.assertEqual(len(entry["objects"]), 3)
        self.assertTrue(all(set(r) == {"file_id", "sha256", "bytes"} for r in entry["objects"]))
        ref = entry["objects"][-1]
        original = self.drive.objects[ref["file_id"]]
        self.assertEqual((runtime.digest(original), len(original)), (ref["sha256"], ref["bytes"]))
        receipt = runtime.decode(original)
        self.assertEqual(entry["capture_membership_hint"], dict(
            schema="a1-managed-capture-membership-hint-v1", capture_receipt_sha256=ref["sha256"],
            **{k: receipt[k] for k in ("symbols", "start", "end", "collected", "no_bars")}))
        self.assertEqual(entry["capture_membership_hint"]["symbols"], ["AAPL", "MSFT"])
        self.assertIsNone(entry["public_available_at"])
        for key in ("historical_identity_verified", "corporate_action_chain_verified", "source_admission", "pit_verified"):
            self.assertIs(entry[key], False)
        self.assertEqual(self.meter.used["provider_gets"], 4)

    def test_unverified_new_capture_cannot_publish_a_locator_or_complete_checkpoint(self):
        group = self.baseline(dict(AAPL=FULL[:2]), end=FULL[-1])
        verify = cap.verify_archived_group
        def refuse_new(raw, normalized, receipt):
            if receipt["start"] == FULL[-1]:
                raise runtime.Refused("FIXTURE_NEW_ARCHIVE_NOT_VERIFIED")
            return verify(raw, normalized, receipt)
        with patch.object(cap, "verify_archived_group", side_effect=refuse_new):
            with self.assertRaisesRegex(runtime.Refused, "FIXTURE_NEW_ARCHIVE_NOT_VERIFIED"):
                self.execute([group], tracked=("AAPL",))
        rows = runtime.journal_rows(self.drive, self.control)
        self.assertTrue(rows)
        self.assertFalse(any(r["state"] == "COMPLETE" or r.get("receipts") for _, r in rows))

    def test_legacy_checkpoint_without_locator_restores_without_rewriting_original_bytes(self):
        group = self.baseline(dict(AAPL=FULL[:2]), end=FULL[-1])
        self.execute([group], tracked=("AAPL",))
        rows = runtime.journal_rows(self.drive, self.control)
        reserved = next(pair for pair in rows if pair[1]["state"] == "RESERVED")
        terminal = next(r for _, r in rows if r["state"] == "COMPLETE")
        # Construct separate hash-consistent legacy fixture; never rewrite a journal.
        legacy = json.loads(runtime.encoded(terminal))
        for entry in legacy["receipts"]:
            del entry["capture_membership_hint"]
        legacy_sha = runtime.sha(legacy); before = dict(self.drive.objects); checked = []
        restored = runtime.restore_journal([reserved, (legacy_sha, legacy)],
            [dict(id=1, head_sha="2" * 40), dict(id=2, head_sha="2" * 40)], "b" * 64,
            lambda run, checkpoint: checked.append(checkpoint))
        self.assertEqual(restored, (legacy_sha, {"AAPL": FULL[-1]}, {}))
        self.assertEqual(checked, [legacy_sha]);self.assertEqual(self.drive.objects, before)

    def test_mixed_reuse_and_prefix_hold_no_identity_or_provider_for_held(self):
        result = self.execute([self.baseline(dict(AAPL=FULL, MSFT=FULL[1:]))])
        self.assertEqual((result["valid_updated"], result["reused"], result["held"], result["rows"]), (0, 1, 1, 0))
        self.assertEqual(result["session_coverage"], dict(policy_tracked=2, execution_scoped=2,
            current=1, held=1, pending=0, outside_scope=0, all_tracked_same_session=False))
        self.assertFalse(any(result[k] for k in ("source_admission", "pit_verified", "economic_authority")))
        self.assertEqual(self.opener.urls, [])
        self.assertNotIn(self.identities["MSFT"]["file_id"], self.drive.checked)
        terminal = next(row for _, row in runtime.journal_rows(self.drive, self.control) if row["state"] == "COMPLETE")
        self.assertEqual(terminal["coverage_updates"], {"AAPL": FULL[-1]})
        self.assertEqual(terminal["held"], {"MSFT": HELD})
        self.assertEqual(terminal["reused"], ["AAPL"])
        self.assertNotIn("session_coverage", terminal)

    def test_execution_subset_keeps_excluded_spy_outside_scope(self):
        self.control["authorized_tickers"].append("SPY")
        self.control["execution_tickers"] = ["AAPL", "MSFT"]
        result = self.execute([self.baseline(dict(AAPL=FULL, MSFT=FULL))],
                              tracked=("AAPL", "MSFT", "SPY"))
        self.assertEqual(result["session_coverage"], dict(policy_tracked=3, execution_scoped=2,
            current=2, held=0, pending=0, outside_scope=1, all_tracked_same_session=False))
        self.assertEqual(self.opener.urls, [])

    def test_bounded_batch_counts_same_session_prior_and_leaves_stale_spy_pending(self):
        self.control["authorized_tickers"].append("SPY")
        self.control["max_symbols_per_run"] = 1
        prior = {"MSFT": FULL[-1], "SPY": FULL[-2]}
        with patch.object(runtime, "restore_journal", return_value=("c" * 64, prior, {})):
            result = self.execute([self.baseline(dict(AAPL=FULL[:2]), end=FULL[-1])],
                                  tracked=("AAPL", "MSFT", "SPY"))
        self.assertEqual(result["valid_updated"], 1)
        self.assertEqual(result["session_coverage"], dict(policy_tracked=3, execution_scoped=3,
            current=2, held=0, pending=1, outside_scope=0, all_tracked_same_session=False))
        self.assertEqual(len(self.opener.urls), 3)

    def test_full_same_session_reuse_reports_all_tracked(self):
        result = self.execute([self.baseline(dict(AAPL=FULL, MSFT=FULL))])
        self.assertEqual(result["reused"], 2)
        self.assertEqual(result["session_coverage"], dict(policy_tracked=2, execution_scoped=2,
            current=2, held=0, pending=0, outside_scope=0, all_tracked_same_session=True))
        self.assertEqual(self.opener.urls, [])

    def test_verified_embedded_identity_updates_without_standalone_copy(self):
        self.identities = {}
        group = self.scoped_baseline(dict(AAPL=FULL[:2]), end=FULL[-1])
        values = self.collect([group], tracked=("AAPL",))
        self.assertEqual(values[:3], ({"AAPL": FULL[-1]}, {}, []))
        self.assertEqual(self.meter.used["provider_gets"], 3)
        self.assertIn("/assets/AAPL", self.opener.urls[0])
        self.assertTrue(all("start=2026-10-23" in url for url in self.opener.urls[1:]))
        self.assertTrue(all(r["public_available_at"] is None and not r["pit_verified"]
                            and not r["historical_identity_verified"] for r in values[3]))

    def test_embedded_matching_standalone_is_still_read_and_validated(self):
        group = self.scoped_baseline(dict(AAPL=FULL[:2]), end=FULL[-1])
        values = self.collect([group], tracked=("AAPL",))
        self.assertEqual(values[0], {"AAPL": FULL[-1]})
        self.assertIn(self.identities["AAPL"]["file_id"], self.drive.checked)
        self.assertEqual(self.meter.used["provider_gets"], 3)

    def test_embedded_conflicting_standalone_refuses_before_provider(self):
        group = self.scoped_baseline(dict(AAPL=FULL[:2]), end=FULL[-1])
        record = dict(asset("AAPL"), id="00000000-0000-0000-0000-000000000002")
        self.identities["AAPL"] = self.drive.seed(self.control["evidence_folder_id"], runtime.encoded(record))
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_IDENTITY_CONFLICT$"):
            self.collect([group], tracked=("AAPL",))
        self.assertEqual(self.opener.urls, [])

    def test_embedded_does_not_bypass_explicit_none_or_bad_standalone(self):
        group = self.scoped_baseline(dict(AAPL=FULL), end="2026-10-24")
        self.identities = {"AAPL": None}
        values = self.collect([group], tracked=("AAPL",))
        self.assertEqual(values[:3], ({}, {"AAPL": "MISSING_STABLE_PROVIDER_IDENTITY_PROOF"}, []))
        good = self.drive.seed(self.control["evidence_folder_id"], runtime.encoded(asset("AAPL")))
        for ref in ({}, dict(good, sha256="0" * 64)):
            with self.subTest(ref=ref):
                self.identities = {"AAPL": ref}
                with self.assertRaises(runtime.Refused):
                    self.collect([group], tracked=("AAPL",))
        self.assertEqual(self.opener.urls, [])

    def test_legacy_embedded_fields_are_not_identity_proof(self):
        scoped = self.scoped_baseline(dict(AAPL=FULL))
        receipt = runtime.decode(self.drive.objects[scoped["receipt"]["file_id"]])
        group = self.baseline(dict(AAPL=FULL), evidence=receipt["asset_precheck"])
        self.identities = {}
        self.assertEqual(self.collect([group], tracked=("AAPL",))[:3],
                         ({}, {"AAPL": "MISSING_STABLE_PROVIDER_IDENTITY_PROOF"}, []))
        # The legacy standalone fallback still supports an actual missing interval.
        self.identities = {"AAPL": self.drive.seed(self.control["evidence_folder_id"], runtime.encoded(asset("AAPL")))}
        legacy = self.baseline(dict(AAPL=FULL[:2]), end=FULL[-1])
        self.assertEqual(self.collect([legacy], tracked=("AAPL",))[0], {"AAPL": FULL[-1]})
        self.assertEqual(self.meter.used["provider_gets"], 3)

    def test_invalid_embedded_evidence_or_cohort_never_reaches_provider(self):
        self.identities = {}
        for case in ("hash", "clock", "symbol", "url", "http", "inactive", "scope", "manifest"):
            with self.subTest(case=case):
                original = self.scoped_baseline(dict(AAPL=FULL))
                receipt = runtime.decode(self.drive.objects[original["receipt"]["file_id"]])
                evidence, scope = receipt["asset_precheck"], receipt["cohort_scope"]
                row = evidence[0]
                if case == "hash":
                    row["sha256"] = "0" * 64
                elif case == "clock":
                    row["collected_at_utc"] = "unknown"
                elif case == "symbol":
                    row["symbol"] = "MSFT"
                elif case == "url":
                    row["url"] += "?unverified"
                elif case == "http":
                    row["http_status"] = 403
                elif case == "inactive":
                    raw = runtime.encoded(dict(asset("AAPL"), status="inactive"))
                    row.update(response_utf8=raw.decode(), sha256=runtime.digest(raw))
                elif case == "scope":
                    scope = {}
                group = self.baseline(dict(AAPL=FULL), scope=scope, evidence=evidence)
                if case == "manifest":
                    def mutate(members):
                        meta = runtime.decode(members["capture.json"])
                        meta["asset_precheck"][0]["sha256"] = "0" * 64
                        members["capture.json"] = runtime.encoded(meta)
                    self.repack(group, mutate)
                with self.assertRaises(runtime.Refused) as caught:
                    self.collect([group], tracked=("AAPL",))
                self.assertNotIsInstance(caught.exception, runtime.IncompleteBootstrapCoverage)
        self.assertEqual(self.opener.urls, [])

    def test_embedded_complete_partition_keeps_prefix_held(self):
        self.identities = {}
        group = self.scoped_baseline(dict(AAPL=FULL[:2], MSFT=FULL[1:2]), end=FULL[-1])
        identities = {}
        with self.assertRaises(runtime.IncompleteBootstrapCoverage) as caught:
            runtime.bootstrap_coverage(self.drive, self.control, dict(groups=[group]),
                                       {"AAPL", "MSFT"}, asset_identities=identities)
        self.assertEqual(identities, {"AAPL": asset("AAPL")["id"]})
        self.assertEqual(caught.exception.held, {"MSFT": HELD})
        values = self.collect([group])
        self.assertEqual(values[:3], ({"AAPL": FULL[-1]}, {"MSFT": HELD}, []))
        self.assertEqual(self.meter.used["provider_gets"], 3)
        self.assertTrue(all("MSFT" not in url for url in self.opener.urls))

    def test_late_corrupt_archive_leaves_identity_sink_unpublished(self):
        self.identities = {}
        first = self.scoped_baseline(dict(AAPL=FULL))
        second = self.scoped_baseline(dict(MSFT=FULL))
        receipt = runtime.decode(self.drive.objects[second["receipt"]["file_id"]])
        receipt["raw_object"]["sha256"] = "0" * 64
        second["receipt"] = self.drive.seed(self.control["private_data_folder_id"], runtime.encoded(receipt))
        identities = {}
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_OBJECT_HASH$"):
            runtime.bootstrap_coverage(self.drive, self.control, dict(groups=[first, second]),
                                       {"AAPL", "MSFT"}, asset_identities=identities)
        self.assertEqual(identities, {})
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_OBJECT_HASH$"):
            self.collect([first, second])
        self.assertEqual(self.opener.urls, [])

    def test_embedded_identity_still_requires_matching_fresh_provider_id(self):
        self.identities = {}
        group = self.scoped_baseline(dict(AAPL=FULL[:2]), end=FULL[-1])
        self.opener.asset_ids["AAPL"] = "00000000-0000-0000-0000-000000000002"
        values = self.collect([group], tracked=("AAPL",))
        self.assertEqual(values[:3], ({}, {"AAPL": "PROVIDER_SECURITY_ID_CHANGED"}, []))
        self.assertEqual(self.meter.used["provider_gets"], 1)
        self.assertEqual(len(self.opener.urls), 1)

    def test_restored_coverage_cannot_replace_archive_identity_validation(self):
        self.identities = {}
        group = self.scoped_baseline(dict(AAPL=FULL))
        group["receipt"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_OBJECT_HASH$"):
            self.collect([group], tracked=("AAPL",), prior={"AAPL": FULL[-1]})
        self.assertEqual(self.opener.urls, [])

    def test_identity_only_targets_do_not_gain_new_coverage_or_holds(self):
        group = self.scoped_baseline(dict(AAPL=FULL, MSFT=FULL[1:]))
        identities = {}
        coverage = runtime.bootstrap_coverage(self.drive, self.control, dict(groups=[group]),
            {"AAPL"}, asset_identities=identities, identity_targets={"AAPL", "MSFT"})
        self.assertEqual(coverage, {"AAPL": FULL[-1]})
        self.assertEqual(set(identities), {"AAPL", "MSFT"})
        self.assertEqual(self.opener.urls, [])

    def test_same_control_two_complete_sessions_then_current_reuse(self):
        self.identities = {}
        self.control.update(max_runs=3, expires_at="2026-10-28T00:30:00Z")
        group = self.scoped_baseline(dict(AAPL=FULL[:2]), end=FULL[-1])
        bootstrap = dict(groups=[group], asset_identity_refs={})
        history, meters, results = [], {}, []

        def verify_meter(run, checkpoint):
            return runtime.verify_final_meter(meters[run["id"]], run, checkpoint,
                "b" * 64, self.control["per_run_allowance"])

        for run_id, observed in enumerate(("2026-10-24T00:30:00Z",
                "2026-10-27T00:30:00Z", "2026-10-27T00:31:00Z"), 1):
            self.now = runtime.campaign.utc(observed)
            if run_id > 1:
                self.meter = runtime.campaign.RuntimeMeter(self.control["per_run_allowance"],
                    self.root / ("meter" + str(run_id) + ".json"),
                    (self.now + timedelta(seconds=300)).isoformat(),
                    dict(run_id=run_id, run_attempt=1, source_sha="2" * 40,
                         parent_checkpoint_sha256=None, examined_before=0),
                    clock=lambda: self.now, opener=self.opener)
                self.drive.meter = self.meter
            self.meter.identity["managed_control_sha256"] = "b" * 64
            history.append(dict(id=run_id, head_sha="2" * 40))
            gate = runtime.managed.evaluate_market_session(now_utc=self.now, min_close_age_minutes=120)
            result = runtime.execute(self.control, "b" * 64,
                dict(active_tickers=["AAPL"], watch_tickers=[]), bootstrap, history,
                self.drive, self.meter, dict(run_id=run_id, head="2" * 40),
                "fixture-key", "fixture-secret", lambda: self.now,
                meter_verifier=verify_meter, market_preflight=gate)
            self.meter.finish("COMPLETE")
            meters[run_id] = json.loads(self.meter.journal.read_text(encoding="utf-8"))
            self.assertEqual(verify_meter(history[-1], result["checkpoint_sha256"])["provider_gets"],
                             3 if run_id < 3 else 0)
            self.assertTrue(result["session_coverage"]["all_tracked_same_session"])
            results.append(result)
        self.assertEqual([r["session"] for r in results], ["2026-10-23", "2026-10-26", "2026-10-26"])
        self.assertEqual([r["valid_updated"] for r in results], [1, 1, 0])
        self.assertEqual([r["reused"] for r in results], [0, 0, 1])
        rows = runtime.journal_rows(self.drive, self.control)
        self.assertEqual(sum(r["state"] == "COMPLETE" for _, r in rows), 3)
        _, coverage, held = runtime.restore_journal(rows, history + [dict(id=4)], "b" * 64, verify_meter)
        self.assertEqual((coverage, held), ({"AAPL": "2026-10-26"}, {}))
        self.assertEqual(len(self.opener.urls), 6)

    def test_internal_hole_held_even_when_explicit_backfill_lists_it(self):
        self.control["backfill_tickers"] = ["MSFT"]
        values = self.collect([self.baseline(dict(AAPL=FULL, MSFT=FULL[::2]))])
        self.assertEqual(values[:3], ({"AAPL": FULL[-1]}, {"MSFT": HELD}, ["AAPL"]))
        self.assertEqual(self.opener.urls, [])

    def test_complete_sibling_updates_while_prefix_held_is_not_backfilled(self):
        self.control["backfill_tickers"] = ["MSFT"]
        group = self.baseline(dict(AAPL=FULL[:2], MSFT=FULL[1:2]), end="2026-10-23")
        result = self.execute([group])
        self.assertEqual((result["valid_updated"], result["reused"], result["held"], result["rows"]), (1, 0, 1, 2))
        self.assertEqual(self.meter.used["provider_gets"], 3)
        self.assertEqual(len(self.opener.urls), 3)
        self.assertTrue(all("MSFT" not in u for u in self.opener.urls))
        self.assertNotIn(self.identities["MSFT"]["file_id"], self.drive.checked)

    def test_absent_bootstrap_requires_explicit_backfill(self):
        values = self.collect([], tracked=("AAPL",))
        self.assertEqual(values[:3], ({}, {"AAPL": "MISSING_VERIFIED_ALPACA_COVERAGE"}, []))
        self.assertEqual(self.opener.urls, [])
        self.control["backfill_tickers"] = ["AAPL"]
        values = self.collect([], tracked=("AAPL",))
        self.assertEqual(values[0], {"AAPL": FULL[-1]})
        self.assertEqual(values[1:3], ({}, []))
        self.assertEqual(self.meter.used["provider_gets"], 3)
        self.assertTrue(any("start=" + cap.MIN_START in url for url in self.opener.urls))

    def test_prior_held_stays_visible_and_is_not_retried(self):
        values = self.collect([], prior={"AAPL": FULL[-1], "MSFT": FULL[-1]}, held={"MSFT": "PRIOR_REVIEW"})
        self.assertEqual(values[:3], ({"AAPL": FULL[-1]}, {"MSFT": "PRIOR_REVIEW"}, ["AAPL"]))
        self.assertEqual(self.opener.urls, [])
        self.assertNotIn(self.identities["MSFT"]["file_id"], self.drive.checked)
        prior = {"AAPL": "PRIOR_REVIEW", "MSFT": "PRIOR_REVIEW"}
        self.assertEqual(self.collect([], held=prior)[:3], ({}, prior, []))
        self.assertEqual(self.opener.urls, [])

    def test_all_held_real_run_blocks_journal_meter_and_caller(self):
        group = self.baseline(dict(AAPL=FULL[1:], MSFT=FULL[1:]))
        self.assert_all_held_run([group], {"AAPL": HELD, "MSFT": HELD})

    def test_no_coverage_or_backfill_is_not_a_successful_empty_run(self):
        self.assert_all_held_run([], {t: "MISSING_VERIFIED_ALPACA_COVERAGE" for t in ("AAPL", "MSFT")})

    def assert_all_held_run(self, groups, expected_held):
        policy = dict(automatic_capture_enabled=True, active_tickers=["AAPL"], watch_tickers=["MSFT"])
        args = SimpleNamespace(policy=self.root / "policy.json", inventory=self.root / "inventory.json",
                               output=self.root / "result.json", meter=self.root / "meter.json")
        with ExitStack() as stack:
            for name, value in (("validate_control", "b" * 64), ("deployed_source", self.now),
                    ("owner_grant", self.now), ("source_history_fence", []),
                    ("run_history", [dict(id=1, head_sha="2" * 40)]),
                    ("context_from_env", dict(run_id=1, attempt=1, head="2" * 40)),
                    ("rights_and_bootstrap", dict(groups=groups, asset_identity_refs=self.identities)),
                    ("final_meter_reader", None)):
                stack.enter_context(patch.object(runtime, name, return_value=value))
            stack.enter_context(patch.object(runtime.managed, "load", side_effect=[(policy, "c" * 64), ({}, "a" * 64)]))
            for name in ("inventory_rows", "policy_rows", "transition"):
                stack.enter_context(patch.object(runtime.managed, name))
            stack.enter_context(patch.object(runtime.campaign, "RuntimeMeter", return_value=self.meter))
            stack.enter_context(patch.dict("os.environ", {"A1_MANAGED_OHLCV_CONTROL": json.dumps(self.control)}))
            with self.assertRaisesRegex(runtime.Refused, "^MANAGED_ALL_COMPONENTS_HELD$"):
                runtime.run(args, gh=lambda _: self.fail("metadata"),
                            drive_factory=lambda *a, **k: self.drive, clock=lambda: self.now)
        self.assertEqual(self.opener.urls, [])
        rows = runtime.journal_rows(self.drive, self.control)
        self.assertEqual({r["state"] for _, r in rows}, {"RESERVED", "BLOCKED"})
        terminal = next(r for _, r in rows if r["state"] == "BLOCKED")
        self.assertEqual(terminal["reason"], "MANAGED_ALL_COMPONENTS_HELD")
        self.assertEqual(terminal["held"], expected_held)
        self.assertEqual((terminal["coverage_updates"], terminal["reused"], terminal["receipts"], terminal["rows"]), ({}, [], [], 0))
        meter = json.loads(args.meter.read_text(encoding="utf-8"))
        self.assertEqual((meter["status"], meter["finalized"], meter["usage"]["provider_gets"]), ("BLOCKED", True, 0))
        self.assertEqual(meter["reason"], "MANAGED_RUN_BLOCKED")
        self.assertTrue(all(meter[k] is False for k in ("source_admission", "pit_verified", "economic_authority")))
        with self.assertRaisesRegex(runtime.Refused, "MANAGED_PRIOR_FAILURE_REQUIRES_RECONCILIATION"):
            runtime.restore_journal(rows, [dict(id=1, head_sha="2" * 40), dict(id=2)], "b" * 64)

    def repack(self, group, mutate):
        receipt = runtime.decode(self.drive.objects[group["receipt"]["file_id"]])
        with zipfile.ZipFile(io.BytesIO(self.drive.objects[receipt["raw_object"]["file_id"]])) as archive:
            members = {n: archive.read(n) for n in archive.namelist()}
        mutate(members)
        receipt["raw_object"] = self.drive.seed(self.control["private_data_folder_id"], cap.zip_bytes(members), ".zip")
        group["receipt"] = self.drive.seed(self.control["private_data_folder_id"], runtime.encoded(receipt))

    def test_integrity_failures_after_a_held_group_remain_global(self):
        for case in ("receipt_hash", "raw_hash", "norm_hash", "raw_bytes", "norm_bytes", "schema", "malformed", "norm_row", "basis"):
            with self.subTest(case=case):
                held = self.baseline(dict(MSFT=FULL[1:]))
                good = self.baseline(dict(AAPL=FULL), split=dict(AAPL=FULL[:2]) if case == "basis" else None)
                receipt = runtime.decode(self.drive.objects[good["receipt"]["file_id"]])
                if case == "receipt_hash":
                    good["receipt"]["sha256"] = "0" * 64
                elif case in ("raw_hash", "norm_hash", "raw_bytes", "norm_bytes", "norm_row"):
                    key = "raw_object" if case.startswith("raw") else "normalized_object"
                    if case.endswith("hash"):
                        receipt[key]["sha256"] = "0" * 64
                    elif case.endswith("bytes"):
                        receipt[key]["bytes"] += 1
                    else:
                        receipt[key] = self.drive.seed(self.control["private_data_folder_id"], gzip.compress(b'{}\n', mtime=0), ".jsonl.gz")
                    good["receipt"] = self.drive.seed(self.control["private_data_folder_id"], runtime.encoded(receipt))
                elif case in ("schema", "malformed"):
                    def mutate(members):
                        meta = runtime.decode(members["capture.json"])
                        if case == "schema":
                            meta["schema"] = "invalid"
                        else:
                            page = meta["pages"][0]
                            body = runtime.decode(members.pop(page["member"]))
                            body["bars"]["AAPL"][0]["c"] = None
                            raw = runtime.encoded(body)
                            h = runtime.digest(raw)
                            page.update(member=h + ".json", sha256=h, bytes=len(raw))
                            members[page["member"]] = raw
                        members["capture.json"] = runtime.encoded(meta)
                    self.repack(good, mutate)
                reason = {"schema": "RESUME_ARCHIVE", "malformed": "BAR_VALUE",
                          "norm_row": "RESUME_NORMALIZED_MISMATCH", "basis": "RESUME_BASIS_GRID"}.get(
                              case, "MANAGED_OBJECT_HASH")
                with self.assertRaisesRegex(runtime.Refused, "^" + reason + "$") as caught:
                    self.collect([held, good])
                self.assertNotIsInstance(caught.exception, runtime.IncompleteBootstrapCoverage)
                self.assertEqual(self.opener.urls, [])

    def test_unexpected_exchange_holiday_is_not_a_recoverable_gap(self):
        group = self.baseline(dict(AAPL=["2026-11-25", "2026-11-26", "2026-11-27"]),
                              start="2026-11-25", end="2026-11-28")
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_BOOTSTRAP_UNEXPECTED_SESSION$") as caught:
            self.collect([group], tracked=("AAPL",))
        self.assertNotIsInstance(caught.exception, runtime.IncompleteBootstrapCoverage)
        self.assertEqual(self.opener.urls, [])


class TieredCadenceTests(unittest.TestCase):
    """Synthetic role/control evidence, never actual holdings or market rights."""

    def setUp(self):
        self.enterContext(patch.object(socket, "create_connection", side_effect=AssertionError("network")))
        self.enterContext(patch.object(socket.socket, "connect", side_effect=AssertionError("network")))
        self.now = runtime.campaign.utc("2026-10-24T00:30:00Z")
        self.monitor = (runtime.ROOT / runtime.managed.MONITOR_CONTRACT).read_bytes()
        self.monitor_sha = runtime.digest(self.monitor)
        self.helper_path = runtime.ROOT / runtime.managed.MONITOR_HELPER
        self.helper_raw = self.helper_path.read_bytes()
        self.helper_sha = runtime.digest(self.helper_raw.replace(b"\r\n", b"\n"))
        from tools import run287_etf_rotation as helper
        self.etf_sha = runtime.digest(runtime.managed.encode(sorted(helper.universe(
            helper.policy(json.loads(self.monitor))[0]))))
        self.proof = b'{"fixture_only":"independent Source review; not actual portfolio evidence"}'
        self.proof_sha = runtime.digest(self.proof)
        self.proofs = {self.proof_sha: self.proof}

    def evidence(self):
        return dict(scope="RESEARCH_ONLY", source_sha256=self.proof_sha,
            source_reference="https://github.com/wscha231/r1000-quant-engine/issues/448#issuecomment-12345678",
            as_of="2026-10-23T20:00:00Z", available_at="2026-10-23T20:01:00Z",
            expires_at="2026-11-01T00:00:00Z")

    def packet(self):
        return dict(schema="a1-managed-priority-roster-v1", usage="RESEARCH_ONLY",
            as_of="2026-10-23T20:00:00Z", available_at="2026-10-23T20:01:00Z",
            expires_at="2026-11-01T00:00:00Z",
            source_reference=runtime.managed.A0 + "#issuecomment-12345678",
            holdings=dict(status="UNKNOWN", portfolio_mode="ACTUAL", tickers=None),
            roles=[dict(self.evidence(), ticker="AAPL", role="PRIORITY")])

    def parse(self, packet=None, *, binding=None, expected=None, monitor_sha=None, limit=60):
        raw = runtime.encoded(self.packet() if packet is None else packet)
        return runtime.managed.priority_roster(raw,
            expected_sha256=runtime.digest(raw) if expected is None else expected,
            monitor_raw=self.monitor, monitor_sha256=self.monitor_sha if monitor_sha is None else monitor_sha,
            monitor_helper_sha256=self.helper_sha, etf_universe_sha256=self.etf_sha,
            proof_objects=self.proofs, max_priority_candidates=limit, holdings_binding=binding,
            now_utc=self.now)

    def holding(self, *, status="VERIFIED", mode="ACTUAL", kind="ACTUAL_ACCEPTED", names=None):
        value = dict(self.evidence(), status=status, portfolio_mode=mode, portfolio_kind=kind,
                     tickers=["AAPL"] if names is None else names, scope=mode,
                     positions_sha256=self.proof_sha)
        keys = ("portfolio_mode", "portfolio_kind", "status", "positions_sha256", "tickers", "as_of",
                "available_at", "expires_at", "source_reference")
        return value, {k: value[k] for k in keys}

    def cadence(self, *, extra=None):
        ref = dict(file_id="fixture-proof-123", sha256=self.proof_sha, bytes=len(self.proof))
        return dict(schema=runtime.managed.CADENCE_SCHEMA, roster_ref=ref, source_refs=[ref],
                    monitor_contract_sha256=self.monitor_sha, max_priority_candidates=60,
                    monitor_helper_sha256=self.helper_sha, etf_universe_sha256=self.etf_sha,
                    holdings_binding=None, weekly_catchup=extra)

    def test_unknown_holdings_preserves_independent_etfs_and_candidate(self):
        roster = self.parse()
        self.assertEqual(roster["etf_count"], 42)
        self.assertEqual(len(roster["daily"]), 43)
        self.assertEqual(roster["daily"]["SPY"], ["ETF"])
        self.assertEqual(roster["daily"]["AAPL"], ["PRIORITY"])
        self.assertEqual((roster["holdings_status"], roster["holdings_completeness"],
                          roster["overall_status"]), ("UNKNOWN", "UNKNOWN", "PARTIAL_HOLDINGS"))

    def test_helper_drift_refuses_before_import_or_provider(self):
        original_open = Path.open
        def changed(path, *args, **kwargs):
            if path.resolve() == self.helper_path.resolve():
                return io.BytesIO(self.helper_raw + b"\n# changed policy code\n")
            return original_open(path, *args, **kwargs)
        with patch.object(Path, "open", changed), self.assertRaisesRegex(ValueError, "CADENCE_HELPER_CODE_CHANGED"):
            self.parse()

    def test_imported_helper_replacement_cannot_add_or_swap_same_count_basket(self):
        from tools import run287_etf_rotation as helper
        original = helper.universe
        for swap in (False, True):
            def substituted(config):
                result = original(config)
                if swap:
                    result.pop("SPY")
                result["AAPL"] = dict(kind="THEME", group="changed", label="unreviewed")
                return result
            with self.subTest(swap=swap), patch.object(helper, "universe", substituted), \
                    self.assertRaisesRegex(ValueError, "CADENCE_HELPER_EXECUTION_CHANGED"):
                self.parse()

    def test_monitor_and_external_same_count_basket_pins_both_refuse_drift(self):
        monitor = json.loads(self.monitor)
        rotation = monitor["etf_rotation"]
        used = set(rotation["watch_reference"].values())
        group = next(g for g in rotation["themes"].values() if set(g) - used)
        old = next(t for t in group if t not in used)
        group["AAPL"] = group.pop(old)
        changed = runtime.encoded(monitor)
        with self.assertRaisesRegex(ValueError, "CADENCE_MONITOR_HASH"):
            runtime.managed.priority_roster(runtime.encoded(self.packet()),
                expected_sha256=runtime.digest(runtime.encoded(self.packet())), monitor_raw=changed,
                monitor_sha256=self.monitor_sha, monitor_helper_sha256=self.helper_sha,
                etf_universe_sha256=self.etf_sha, proof_objects=self.proofs,
                max_priority_candidates=60, holdings_binding=None, now_utc=self.now)
        with self.assertRaisesRegex(ValueError, "CADENCE_ETF_UNIVERSE_CHANGED"):
            runtime.managed.priority_roster(runtime.encoded(self.packet()),
                expected_sha256=runtime.digest(runtime.encoded(self.packet())), monitor_raw=changed,
                monitor_sha256=runtime.digest(changed), monitor_helper_sha256=self.helper_sha,
                etf_universe_sha256=self.etf_sha, proof_objects=self.proofs,
                max_priority_candidates=60, holdings_binding=None, now_utc=self.now)

    def test_helper_git_lf_binding_preserves_observed_windows_crlf_hash(self):
        canonical = self.helper_raw.replace(b"\r\n", b"\n")
        crlf = canonical.replace(b"\n", b"\r\n")
        original_open = Path.open
        def windows_file(path, *args, **kwargs):
            if path.resolve() == self.helper_path.resolve():
                return io.BytesIO(crlf)
            return original_open(path, *args, **kwargs)
        with patch.object(Path, "open", windows_file):
            roster = self.parse()
        self.assertEqual(roster["etf_helper_binding"], dict(expected_GitLF_sha256=self.helper_sha,
            observed_file_sha256=runtime.digest(crlf), normalization="CRLF_TO_LF_EXACT_MATCH"))
        self.assertNotEqual(runtime.digest(crlf), self.helper_sha)

    def test_wrong_helper_origin_and_legacy_no_cadence_compatibility(self):
        from tools import run287_etf_rotation as helper
        with patch.object(helper, "__file__", "other/helper.py"), \
                self.assertRaisesRegex(ValueError, "CADENCE_HELPER_BINDING"):
            self.parse()
        with patch.object(runtime.managed, "verified_etf_helper", side_effect=AssertionError("legacy helper I/O")):
            self.assertEqual(runtime.select_candidates({"AAPL", "MSFT"}, {}, {}, FULL[-1], 1), ["AAPL"])
            self.assertTrue(runtime.managed.cadence_market_gate(now_utc=self.now)["ready"])

    def test_unknown_is_not_an_empty_portfolio(self):
        value = self.packet(); value["holdings"]["tickers"] = []
        with self.assertRaisesRegex(ValueError, "CADENCE_UNKNOWN_NOT_EMPTY"):
            self.parse(value)

    def test_actual_holdings_requires_external_original_positions_binding(self):
        value = self.packet(); value["holdings"], binding = self.holding()
        with self.assertRaisesRegex(ValueError, "CADENCE_HOLDINGS_EXTERNAL_BINDING"):
            self.parse(value)
        roster = self.parse(value, binding=binding)
        self.assertEqual(set(roster["daily"]["AAPL"]), {"HOLDING", "PRIORITY"})
        self.assertEqual(roster["holdings_completeness"], "VERIFIED")
        changed = deepcopy(value); changed["holdings"]["positions_sha256"] = "e" * 64
        with self.assertRaisesRegex(ValueError, "CADENCE_HOLDINGS_EXTERNAL_BINDING"):
            self.parse(changed, binding=binding)
        changed = deepcopy(value); changed["holdings"]["tickers"] = ["AAPM"]
        with self.assertRaisesRegex(ValueError, "CADENCE_HOLDINGS_EXTERNAL_BINDING"):
            self.parse(changed, binding=binding)

    def test_model_empty_and_csv_path_do_not_authenticate_actual_empty(self):
        value = self.packet()
        value["holdings"], binding = self.holding(status="NO_POSITIONS", kind="RESEARCH_MODEL", names=[])
        with self.assertRaisesRegex(ValueError, "CADENCE_HOLDINGS_KIND"):
            self.parse(value, binding=binding)
        value["holdings"] = dict(status="VERIFIED", portfolio_mode="ACTUAL", tickers=[], csv="old-paper.csv")
        with self.assertRaisesRegex(ValueError, "CADENCE_HOLDINGS_EXTERNAL_BINDING"):
            self.parse(value)

    def test_explicit_research_no_positions_and_notconfigured_keep_their_meaning(self):
        for status in ("NO_POSITIONS", "NOT_CONFIGURED"):
            with self.subTest(status=status):
                value = self.packet()
                value["holdings"], binding = self.holding(status=status, mode="RESEARCH_ONLY",
                    kind="RESEARCH_" + status, names=[])
                roster = self.parse(value, binding=binding)
                self.assertEqual(roster["holdings_status"], status)
                self.assertIn("SPY", roster["daily"])
                if status == "NOT_CONFIGURED":
                    self.assertEqual(roster["overall_status"], "PARTIAL_HOLDINGS")

    def test_external_hashes_and_roster_schema_cannot_self_authorize(self):
        for kwargs, reason in ((dict(expected="f" * 64), "CADENCE_ROSTER_HASH"),
                               (dict(monitor_sha="f" * 64), "CADENCE_MONITOR_HASH")):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                self.parse(**kwargs)
        value = self.packet(); value["owner_approved"] = True
        with self.assertRaisesRegex(ValueError, "CADENCE_ROSTER_SCHEMA"):
            self.parse(value)

    def test_sources_clocks_duplicates_v0_and_candidate_cap(self):
        cases = []
        value = self.packet(); value["roles"][0]["source_sha256"] = "f" * 64
        cases.append((value, "CADENCE_ROLE_SOURCE"))
        value = self.packet(); value["roles"][0]["scope"] = "ACTUAL"
        cases.append((value, "CADENCE_CANDIDATE_RESEARCH_SCOPE"))
        value = self.packet(); value["available_at"] = "2026-10-25T00:00:00Z"
        cases.append((value, "CADENCE_ROSTER_STALE_OR_FUTURE"))
        value = self.packet(); value["expires_at"] = "2026-10-23T00:00:00Z"
        cases.append((value, "CADENCE_ROSTER_STALE_OR_FUTURE"))
        value = self.packet(); value["roles"] *= 2
        cases.append((value, "CADENCE_ROLE_DUPLICATE"))
        value = self.packet(); value["roles"][0].update(role="OPPORTUNITY", verification="V0", event_id="event-fixture-1")
        cases.append((value, "CADENCE_EVENT_UNVERIFIED"))
        for value, reason in cases:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                self.parse(value)
        with self.assertRaisesRegex(ValueError, "CADENCE_CANDIDATE_BOUND"):
            self.parse(limit=0)

    def test_stale_role_is_preserved_without_becoming_daily(self):
        value = self.packet(); value["roles"][0]["expires_at"] = "2026-10-23T23:59:00Z"
        roster = self.parse(value)
        self.assertNotIn("AAPL", roster["daily"])
        self.assertEqual(roster["stale_roles"]["AAPL"], ["STALE_PRIORITY_EVIDENCE"])
        self.assertIn("SPY", roster["daily"])

    def test_verified_opportunity_has_one_event_and_never_creates_sixty_candidates(self):
        value = self.packet(); value["roles"][0].update(role="OPPORTUNITY", verification="V2", event_id="event-fixture-1")
        roster = self.parse(value)
        self.assertEqual(roster["daily"]["AAPL"], ["OPPORTUNITY"])
        self.assertEqual(len(roster["daily"]), 43)
        value["roles"].append(dict(value["roles"][0], ticker="MSFT"))
        with self.assertRaisesRegex(ValueError, "CADENCE_EVENT_UNVERIFIED"):
            self.parse(value)

    def test_role_rank_precedes_age_and_duplicate_role_uses_highest_priority(self):
        value = self.packet(); value["holdings"], binding = self.holding(names=["SPY"])
        value["roles"].append(dict(self.evidence(), ticker="MSFT", role="OPPORTUNITY",
                                   event_id="event-fixture-2", verification="V1"))
        roster = self.parse(value, binding=binding)
        schedule = runtime.managed.tier_schedule(roster, {"SPY", "QQQ", "AAPL", "MSFT", "ZZZ"}, "2026-10-23")
        coverage = {"SPY": "2026-10-22", "QQQ": "2020-01-02", "AAPL": "2019-01-02"}
        self.assertEqual(runtime.select_candidates(set(coverage) | {"MSFT", "ZZZ"}, coverage, {},
            "2026-10-23", 5, schedule), ["SPY", "QQQ", "AAPL", "MSFT", "ZZZ"])
        coverage["SPY"] = "2026-10-23"
        self.assertEqual(runtime.select_candidates(set(coverage) | {"MSFT", "ZZZ"}, coverage, {},
            "2026-10-23", 1, schedule), ["QQQ"])

    def test_weekday_watch_not_due_and_weekly_pending_is_not_removed(self):
        roster = self.parse()
        schedule = runtime.managed.tier_schedule(roster, {"AAPL", "MSFT"}, "2026-10-21")
        self.assertFalse(schedule["weekly_due"])
        self.assertEqual(schedule["weekly_target_session"], "2026-10-16")
        self.assertEqual(runtime.select_candidates({"AAPL", "MSFT"}, {}, {}, "2026-10-21", 2, schedule), ["AAPL"])
        progress = runtime.managed.tier_progress(schedule, {"AAPL", "MSFT"}, {}, {}, "2026-10-21")
        self.assertEqual(progress["pending_weekly"], ["MSFT"])
        self.assertEqual(progress["holdings_completeness"], "UNKNOWN")

    def test_ordinary_saturday_earlyclose_and_dst_use_actual_session_closes(self):
        for now, close in (("2026-10-24T00:30:00Z", "2026-10-23T20:00:00Z"),
                           ("2026-11-07T00:30:00Z", "2026-11-06T21:00:00Z"),
                           ("2026-11-28T00:30:00Z", "2026-11-27T18:00:00Z")):
            with self.subTest(now=now):
                gate = runtime.managed.cadence_market_gate(now_utc=now, cadence=self.cadence())
                self.assertTrue(gate["ready"])
                self.assertEqual(runtime.campaign.utc(gate["market_close_utc"]), runtime.campaign.utc(close))

    def friday_holiday(self):
        return dict(mode="WEEKLY_CATCHUP", week_start="2026-03-30", session="2026-04-02",
                    not_before="2026-04-03T00:30:00Z", expires_at="2026-04-06T00:00:00Z")

    def test_friday_holiday_requires_explicit_week_and_preserves_old_session(self):
        now = "2026-04-04T00:30:00Z"
        self.assertFalse(runtime.managed.cadence_market_gate(now_utc=now)["ready"])
        cadence = self.cadence(extra=self.friday_holiday())
        runtime.managed.cadence_contract(cadence, not_before="2026-04-01T00:00:00Z",
                                         expires_at="2026-04-06T00:00:00Z")
        for at in (now, "2026-04-05T00:30:00Z"):
            gate = runtime.managed.cadence_market_gate(now_utc=at, cadence=cadence)
            self.assertTrue(gate["ready"])
            self.assertEqual(gate["session_date"], "2026-04-02")
            self.assertTrue(gate["catchup_mode"])
            self.assertFalse(gate["forced"])
        self.assertFalse(runtime.managed.cadence_market_gate(now_utc="2026-04-06T00:30:00Z", cadence=cadence)["ready"])

    def test_weekly_wrong_week_non_session_or_unbounded_expiry_refuses(self):
        for key, bad, reason in (("session", "2026-04-03", "CADENCE_WEEK_END_SESSION"),
                                 ("week_start", "2026-03-23", "CADENCE_WEEK_END_SESSION"),
                                 ("expires_at", "2026-04-07T00:00:00Z", "CADENCE_WEEKLY_WINDOW")):
            extra = self.friday_holiday(); extra[key] = bad
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, reason):
                runtime.managed.cadence_contract(self.cadence(extra=extra),
                    not_before="2026-04-01T00:00:00Z", expires_at="2026-04-08T00:00:00Z")

    def test_journal_roster_swap_and_new_control_cannot_reset_prior_usage(self):
        base = dict(schema="a1-managed-run-checkpoint-v1", control_sha256="b" * 64,
                    cadence_binding_sha256="c" * 64, run_id=1, slot=1, source_sha="2" * 40)
        rows = [("a" * 64, dict(base, state="RESERVED", parent_sha256=None)),
                ("d" * 64, dict(base, state="COMPLETE", parent_sha256="a" * 64,
                    coverage_updates={"AAPL": "2026-10-23"}, held={}))]
        history = [dict(id=1, head_sha="2" * 40), dict(id=2)]
        result = runtime.restore_journal(rows, history, "b" * 64, lambda *_: {}, cadence_binding="c" * 64)
        self.assertEqual(result[1], {"AAPL": "2026-10-23"})
        with self.assertRaisesRegex(runtime.Refused, "CADENCE_JOURNAL_BINDING_CHANGED"):
            runtime.restore_journal(rows, history, "b" * 64, lambda *_: {}, cadence_binding="e" * 64)
        with self.assertRaisesRegex(runtime.Refused, "MANAGED_STATE_CHAIN"):
            runtime.restore_journal(rows, history, "e" * 64, lambda *_: {}, cadence_binding="c" * 64)

    def fixture(self):
        f = ComponentHoldTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        return f

    def test_collector_preserves_role_order_across_different_missing_windows(self):
        f = self.fixture()
        groups = [f.baseline({t: days}, end=(date.fromisoformat(max(days)) + timedelta(days=1)).isoformat())
                  for t, days in dict(AAPL=FULL[:1], MSFT=FULL[:2]).items()]
        schedule = dict(daily=["MSFT"], role_rank={"MSFT": 0}, weekly_due=True)
        result = runtime.collect_groups(f.drive, f.meter, f.control,
            dict(groups=groups, asset_identity_refs=f.identities), {"AAPL", "MSFT"},
            {"AAPL": FULL[0], "MSFT": FULL[1]}, {}, FULL[-1], "fixture-key", "fixture-secret",
            lambda: f.now, scheduling=schedule)
        queries = [parse_qs(urlsplit(url).query) for url in f.opener.urls if "/bars" in url]
        self.assertEqual([q["symbols"][0] for q in queries], ["MSFT", "MSFT", "AAPL", "AAPL"])
        self.assertEqual(result[0], {"AAPL": FULL[-1], "MSFT": FULL[-1]})

    def role_fixture(self):
        f = self.fixture()
        f.control["authorized_tickers"] = ["AAPL", "MSFT", "SPY"]
        f.identities["SPY"] = f.drive.seed(f.control["evidence_folder_id"], runtime.encoded(asset("SPY")))
        schedule = dict(daily=["MSFT", "SPY"], role_rank={"MSFT": 0, "SPY": 1}, weekly_due=True)
        return f, schedule

    def collect_roles(self, f, schedule, dates):
        groups = [f.baseline({t: days}, end=(date.fromisoformat(max(days)) + timedelta(days=1)).isoformat())
                  for t, days in dates.items()]
        prior = {t: max(days) for t, days in dates.items()}
        return runtime.collect_groups(f.drive, f.meter, f.control,
            dict(groups=groups, asset_identity_refs=f.identities), set(dates), prior, {}, FULL[-1],
            "fixture-key", "fixture-secret", lambda: f.now, scheduling=schedule)

    def test_same_window_mixed_roles_preserve_actual_provider_order(self):
        f, schedule = self.role_fixture()
        self.collect_roles(f, schedule, dict(AAPL=FULL[:2], MSFT=FULL[:2], SPY=FULL[:2]))
        queries = [parse_qs(urlsplit(url).query) for url in f.opener.urls if "/bars" in url]
        self.assertEqual([q["symbols"][0] for q in queries],
                         ["MSFT", "MSFT", "SPY", "SPY", "AAPL", "AAPL"])

    def test_holding_window_cannot_pull_watch_ahead_of_another_etf_window(self):
        f, schedule = self.role_fixture()
        self.collect_roles(f, schedule, dict(AAPL=FULL[:1], MSFT=FULL[:1], SPY=FULL[:2]))
        queries = [parse_qs(urlsplit(url).query) for url in f.opener.urls if "/bars" in url]
        self.assertEqual([q["symbols"][0] for q in queries],
                         ["MSFT", "MSFT", "SPY", "SPY", "AAPL", "AAPL"])

    def test_mid_group_budget_stop_never_starts_lower_role_or_refunds_completed_io(self):
        f, schedule = self.role_fixture()
        f.meter.allowance["provider_gets"] = 3
        with self.assertRaises(runtime.Refused):
            self.collect_roles(f, schedule, dict(AAPL=FULL[:1], MSFT=FULL[:1], SPY=FULL[:2]))
        queries = [parse_qs(urlsplit(url).query) for url in f.opener.urls if "/bars" in url]
        self.assertEqual([q["symbols"][0] for q in queries], ["MSFT", "MSFT"])
        self.assertEqual(f.meter.used["provider_gets"], 3)
        self.assertFalse(any("/assets/SPY" in u or "/assets/AAPL" in u for u in f.opener.urls))

    def install_roster(self, f):
        value = self.packet(); value["roles"][0]["ticker"] = "MSFT"
        cadence = self.cadence()
        cadence["roster_ref"] = f.drive.seed(f.control["evidence_folder_id"], runtime.encoded(value))
        cadence["source_refs"] = [f.drive.seed(f.control["evidence_folder_id"], self.proof)]
        f.control["cadence"] = cadence
        return cadence

    def test_bounded_execution_keeps_daily_first_weekly_pending_and_outside_names_uncaptured(self):
        f = self.fixture(); self.install_roster(f); f.control["max_symbols_per_run"] = 1
        group = f.baseline(dict(AAPL=FULL[:2], MSFT=FULL[:2]), end="2026-10-23")
        result = f.execute([group])
        self.assertEqual(result["valid_updated"], 1)
        self.assertEqual(result["tier_progress"]["pending_weekly"], ["AAPL"])
        self.assertIn("SPY", result["tier_progress"]["outside_scope"])
        self.assertEqual(result["overall_status"], "PARTIAL_HOLDINGS")
        self.assertFalse(any("SPY" in url or "AAPL" in url for url in f.opener.urls))
        rows = runtime.journal_rows(f.drive, f.control)
        binding = runtime.sha(f.control["cadence"])
        _, coverage, held = runtime.restore_journal(rows,
            [dict(id=1, head_sha="2" * 40), dict(id=2)], "b" * 64, lambda *_: {}, cadence_binding=binding)
        roster = runtime.load_cadence_roster(f.control, f.drive, f.now)
        schedule = runtime.managed.tier_schedule(roster, {"AAPL", "MSFT"}, FULL[-1])
        self.assertEqual(runtime.select_candidates({"AAPL", "MSFT"}, coverage, held,
            FULL[-1], 1, schedule), ["AAPL"])
        self.assertLess(len(runtime.encoded(result)), 65536)

    def test_empty_provider_response_is_held_without_deleting_original_bytes(self):
        f = self.fixture()
        group = f.baseline(dict(AAPL=FULL[:2]), end="2026-10-23")
        originals = set(f.drive.objects)
        original_open = f.opener.open
        def empty_bars(request, **kwargs):
            if "/bars" in request.full_url:
                f.opener.urls.append(request.full_url)
                return Reply(runtime.encoded(dict(bars={}, next_page_token=None)))
            return original_open(request, **kwargs)
        schedule = dict(daily=["AAPL"], role_rank={"AAPL": 0}, weekly_due=False)
        with patch.object(f.opener, "open", side_effect=empty_bars):
            updates, held, _, _, _ = runtime.collect_groups(f.drive, f.meter, f.control,
                dict(groups=[group], asset_identity_refs=f.identities), {"AAPL"}, {}, {},
                FULL[-1], "fixture-key", "fixture-secret", lambda: f.now, scheduling=schedule)
        self.assertEqual(updates, {})
        self.assertEqual(held["AAPL"], "VERIFIED_NO_DATA_FOR_REQUESTED_WINDOW")
        self.assertTrue(originals <= set(f.drive.objects))

    def test_budget_failure_keeps_meter_cost_and_source_history(self):
        f = self.fixture(); group = f.baseline(dict(AAPL=FULL[:2]), end="2026-10-23")
        before = set(f.drive.objects)
        f.meter.used["provider_gets"] = f.meter.allowance["provider_gets"]
        used = dict(f.meter.used)
        with self.assertRaises(runtime.Refused):
            runtime.collect_groups(f.drive, f.meter, f.control,
                dict(groups=[group], asset_identity_refs=f.identities), {"AAPL"}, {}, {},
                FULL[-1], "fixture-key", "fixture-secret", lambda: f.now,
                scheduling=dict(daily=["AAPL"], role_rank={"AAPL": 0}, weekly_due=False))
        self.assertGreaterEqual(f.meter.used["provider_gets"], used["provider_gets"])
        self.assertTrue(before <= set(f.drive.objects))



class BenchmarkRepairTests(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(ExitStack())
        stack.enter_context(patch.object(socket, "create_connection", side_effect=AssertionError("network")))
        stack.enter_context(patch.object(runtime.subprocess, "run", side_effect=AssertionError("child")))
        stack.enter_context(patch.object(cap.time, "sleep", return_value=None))
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.now = runtime.campaign.utc("2026-12-13T10:00:00Z")
        self.repo = runtime.ROOT
        self.args = SimpleNamespace(
            policy=self.repo / "data_static/a1_ohlcv_managed_v1.json",
            inventory=self.repo / "data_static/a1_ohlcv_inventory_v1.json",
            meter=self.root / "repair_meter.json", output=self.root / "repair_result.json",
            authorize_only=False,
        )
        self.ids = dict(SPY=asset("SPY")["id"], QQQ="00000000-0000-0000-0000-000000000002")
        self.opener = Opener()
        self.opener.asset_ids = self.ids.copy()
        self.capture_drive_access = []
        self.drive = MemoryDrive(None)
        self.data, self.journal, self.evidence = "fixture-data-123", "fixture-journal-123", "fixture-evidence-123"
        names = dict(zip((self.data, self.journal), repair.FOLDERS.values()))
        self.drive.get = lambda path, query: dict(id=path.split("/")[-1], name=names[path.split("/")[-1]])
        self.key, self.secret = "fixture-key", "fixture-secret"
        credential = runtime.digest((self.key + "\0" + self.secret).encode())
        pins = {path: runtime.digest((self.repo / path).read_bytes().replace(b"\r\n", b"\n"))
                for path in runtime.PIN_PATHS + repair.EXTRA_PINS}
        self.inventory_sha, self.policy_sha = (runtime.managed.load(path)[1] for path in
                                               (self.args.inventory, self.args.policy))
        source_history = runtime.sha([])
        usage = dict.fromkeys(runtime.TOTAL_KEYS, 0)
        raw_proof = self.drive.seed(self.evidence, b'{"fixture_reviewed":true}\n')
        rights = dict(schema="a1-reviewed-account-rights-v1", credential_binding=credential,
                      purpose="PRIVATE_NONCOMMERCIAL_RESEARCH", provider="alpaca", historical_sip_allowed=True,
                      private_retention_allowed=True, source_documents=[raw_proof])
        opening = dict(schema="a1-managed-opening-accounting-v1", opening_usage=usage,
                       credential_binding=credential, source_history_sha256=source_history,
                       original_campaigns_unchanged=True, unresolved_costs_reserved=True, source_documents=[raw_proof])
        opening_ref = self.drive.seed(self.evidence, runtime.encoded(opening))
        bootstrap = dict(schema="a1-managed-reuse-bootstrap-v1", inventory_sha256=self.inventory_sha,
                         opening_usage=usage, opening_evidence_sha256=opening_ref["sha256"], groups=[])
        self.control = dict(
            schema=runtime.SCHEMA, repository=runtime.REPO, task_key=repair.TASK,
            inventory_sha256=self.inventory_sha, policy_sha256=self.policy_sha,
            not_before="2026-12-13T09:54:00Z", expires_at="2026-12-13T12:00:00Z",
            max_runs=1, max_symbols_per_run=2, max_active_seconds_per_run=4800,
            authorized_tickers=repair.SYMBOLS, execution_tickers=repair.SYMBOLS, backfill_tickers=[],
            private_noncommercial=True, supplier_rights_verified=True, source_admission=False,
            private_root_folder_id=self.drive.root_id, private_data_folder_id=self.data,
            journal_folder_id=self.journal, evidence_folder_id=self.evidence,
            credential_binding=credential, owner_sha256=runtime.digest(self.drive.owner.encode()),
            rights_ref=self.drive.seed(self.evidence, runtime.encoded(rights)),
            opening_evidence_ref=opening_ref, opening_evidence_sha256=opening_ref["sha256"],
            bootstrap_ref=self.drive.seed(self.evidence, runtime.encoded(bootstrap)),
            source_history_sha256=source_history, opening_usage=usage, per_run_allowance=dict(repair.CAPS),
            cumulative_ceiling=dict(repair.CAPS, active_seconds=runtime.JOB_RESERVATION_SECONDS, dispatches=1),
            deployment=dict(pull_request=888, reviewed_head="4" * 40, merge_sha="5" * 40), code_pins=pins,
            approval_reference=runtime.managed.A0 + "#issuecomment-100",
            benchmark_price_repair=dict(schema=repair.SCHEMA, decision_session=repair.DECISION_SESSION,
                                        windows=repair.window_rows(), evidence_ref=raw_proof,
                                        expected_ids=self.ids, additional_cost_usd=0),
        )
        self.latest = dict(id=123, status="in_progress", display_title=repair.RUN_NAME,
                           event="workflow_dispatch", head_branch="master", head_sha="2" * 40,
                           run_attempt=1, created_at="2026-12-13T09:59:00Z")
        self.history, self.scheduled = [self.latest], []
        self.failed_metadata = {}
        self.failed_archives = {}
        self.failure_downloads = []
        self.association = "OWNER"
        self.approval_time = "2026-12-13T09:57:00Z"
        self.approved_override = None
        self.env = stack.enter_context(patch.dict("os.environ", dict(
            ALPACA_API_KEY=self.key, ALPACA_API_SECRET=self.secret, GITHUB_REPOSITORY=runtime.REPO,
            GITHUB_REF="refs/heads/master", GITHUB_WORKFLOW_REF=f"{runtime.REPO}/{repair.WORKFLOW_PATH}@refs/heads/master",
            GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_RUN_ATTEMPT="1", GITHUB_RUN_ID="123",
            GITHUB_SHA="2" * 40, A1_MANAGED_OHLCV_ENABLED="true",
        ), clear=True))

    def github(self, path):
        path = path.split("?")[0]
        if path in self.failed_metadata:
            return self.failed_metadata[path]
        if path.endswith("/pulls/888"):
            return dict(merged=True, base=dict(ref="master"), head=dict(sha="4" * 40),
                        merge_commit_sha="5" * 40, merged_at="2026-12-13T09:50:00Z")
        if path.endswith("/branches/master"):
            return dict(protected=True, commit=dict(sha="2" * 40))
        if "/compare/" in path:
            return dict(status="ahead", merge_base_commit=dict(sha="5" * 40))
        if path.endswith("/issues/comments/100"):
            grant = dict(control_sha256=self.approved_override or self.control_sha,
                         rights_sha256=self.control["rights_ref"]["sha256"],
                         opening_evidence_sha256=self.control["opening_evidence_sha256"],
                         expires_at=self.control["expires_at"], private_retention_reviewed=True,
                         historical_sip_reviewed=True, standing_budget_approved=True)
            return dict(id=100, author_association=self.association, user=dict(type="User"),
                        issue_url=f"https://api.github.com/repos/{runtime.REPO}/issues/448",
                        created_at=self.approval_time, updated_at=self.approval_time,
                        body=runtime.TAG + runtime.encoded(grant).decode())
        for workflow, rows in ((repair.WORKFLOW, self.history), (runtime.WORKFLOW, self.scheduled),
                               (runtime.campaign.WORKFLOW, [])):
            if path.endswith(f"/actions/workflows/{workflow}/runs"):
                return dict(workflow_runs=rows, total_count=len(rows))
        self.fail("unrecognized metadata route")

    def drive_factory(self, folder, temp, *, meter):
        self.assertEqual(folder, self.drive.root_id)
        self.capture_drive_access.append(folder)
        self.drive.meter = meter
        return self.drive

    def launch(self):
        from os import environ
        self.control_sha = runtime.sha({k: v for k, v in self.control.items() if k != "approval_reference"})
        with patch.dict(environ, dict(A1_MANAGED_BENCHMARK_REPAIR_CONTROL=runtime.encoded(self.control).decode(),
                                     BENCHMARK_REPAIR_EXPECTED_SHA=self.control_sha)):
            return repair.run(
                self.args, gh=self.github, drive_factory=self.drive_factory, clock=lambda: self.now,
                meter_factory=lambda *a, **kw: runtime.campaign.RuntimeMeter(*a, **kw, opener=self.opener),
                read_artifact=self.artifact)

    def artifact(self, artifact_id):
        self.failure_downloads.append(artifact_id)
        return self.failed_archives[artifact_id]

    def recovery_fixture(self):
        prior = deepcopy(self.control)
        del prior["approval_reference"]
        prior.update(not_before="2026-12-13T08:30:00Z", expires_at="2026-12-13T09:45:00Z")
        prior["deployment"]["merge_sha"] = repair.FAILED_HEAD
        prior["opening_usage"] = dict.fromkeys(runtime.TOTAL_KEYS, 3)
        prior["cumulative_ceiling"] = {
            k: prior["opening_usage"][k] + amount for k, amount in repair.full_reservation().items()
        }
        prior_ref = self.drive.seed(self.evidence, runtime.encoded(prior))
        self.enterContext(patch.object(repair, "FAILED_CONTROL_SHA", prior_ref["sha256"]))
        self.control["benchmark_repair_recovery"] = dict(
            schema=repair.RECOVERY_SCHEMA, failed_run=repair.FAILED_RUN, failed_attempt=1,
            failed_head=repair.FAILED_HEAD, failed_control_ref=prior_ref)
        pin = runtime.RECONCILIATION_PIN
        self.control["code_pins"][pin] = runtime.digest((self.repo / pin).read_bytes().replace(b"\r\n", b"\n"))
        self.control["opening_usage"] = prior["cumulative_ceiling"].copy()
        self.control["cumulative_ceiling"] = {
            k: self.control["opening_usage"][k] + allowance for k, allowance in repair.full_reservation().items()
        }
        opening = runtime.decode(self.drive.objects[self.control["opening_evidence_ref"]["file_id"]])
        opening["opening_usage"] = self.control["opening_usage"]
        opening_ref = self.drive.seed(self.evidence, runtime.encoded(opening))
        self.control.update(opening_evidence_ref=opening_ref, opening_evidence_sha256=opening_ref["sha256"])
        bootstrap = runtime.decode(self.drive.objects[self.control["bootstrap_ref"]["file_id"]])
        bootstrap.update(opening_usage=self.control["opening_usage"], opening_evidence_sha256=opening_ref["sha256"])
        self.control["bootstrap_ref"] = self.drive.seed(self.evidence, runtime.encoded(bootstrap))

        run = dict(id=repair.FAILED_RUN, run_attempt=1, head_sha=repair.FAILED_HEAD, head_branch="master",
                   path=repair.WORKFLOW_PATH, display_title=repair.RUN_NAME, event="workflow_dispatch",
                   status="completed", conclusion="failure", created_at="2026-12-13T09:00:00Z",
                   updated_at="2026-12-13T09:35:00Z")
        self.history = [self.latest, run]
        repo = f"repos/{runtime.REPO}"
        api = f"{repo}/actions/runs/{repair.FAILED_RUN}"
        self.failed_metadata[api] = dict(run, repository=dict(id=7, full_name=runtime.REPO),
                                         head_repository=dict(id=7, full_name=runtime.REPO))
        jobs, files = [], []
        proofs = deepcopy(repair.FAILED_JOB_ARTIFACTS)
        self.enterContext(patch.object(repair, "FAILED_JOB_ARTIFACTS", proofs))
        for name, proof in proofs.items():
            failed = name == "capture"
            started, done, uploaded = (("20", "34", "33") if failed else ("01", "19", "18"))
            at = f"2026-12-13T09:{uploaded}:00Z"
            jobs.append(dict(
                name=name, id=proof["job_id"], run_id=repair.FAILED_RUN, run_attempt=1, head_sha=repair.FAILED_HEAD,
                status="completed", conclusion=proof["conclusion"], started_at=f"2026-12-13T09:{started}:00Z",
                completed_at=f"2026-12-13T09:{done}:00Z",
                steps=[dict(name=proof["step"], number=5, status="completed", conclusion=proof["conclusion"]),
                       dict(name=proof["publish"], number=6, status="completed", conclusion="success")]))
            result = dict(status="BENCHMARK_REPAIR_PREFLIGHT_VERIFIED", provider_requests=0,
                          drive_requests=0, **repair.NON_ADMISSION)
            if failed:
                result.update(status="BLOCKED", reason="BENCHMARK_REPAIR_INTERNAL")
            stream = io.BytesIO()
            with zipfile.ZipFile(stream, "w") as archive:
                archive.writestr(proof["member"], runtime.encoded(result))
            raw = stream.getvalue()
            self.failed_archives[proof["artifact_id"]] = raw
            proof["sha256"] = runtime.digest(raw)
            files.append(dict(id=proof["artifact_id"], name=proof["name"], expired=False, size_in_bytes=len(raw),
                              digest="sha256:" + proof["sha256"], created_at=at, workflow_run=dict(
                                  id=repair.FAILED_RUN, head_sha=repair.FAILED_HEAD, head_branch="master",
                                  repository_id=7, head_repository_id=7)))
        self.failed_metadata[api + "/attempts/1/jobs"] = dict(total_count=2, jobs=jobs)
        self.failed_metadata[api + "/artifacts"] = dict(total_count=2, artifacts=files)
        grant_id = int(repair.FAILED_GRANT.rsplit("-", 1)[1])
        grant = dict(control_sha256=prior_ref["sha256"], rights_sha256=prior["rights_ref"]["sha256"],
                     opening_evidence_sha256=prior["opening_evidence_sha256"], expires_at=prior["expires_at"],
                     private_retention_reviewed=True, historical_sip_reviewed=True, standing_budget_approved=True)
        self.old_grant = dict(id=grant_id, author_association="OWNER", user=dict(type="User"),
                              issue_url=f"https://api.github.com/repos/{runtime.REPO}/issues/448",
                              created_at="2026-12-13T08:55:00Z", updated_at="2026-12-13T08:55:00Z",
                              body=runtime.TAG + runtime.encoded(grant).decode())
        self.failed_metadata[f"{repo}/issues/comments/{grant_id}"] = self.old_grant
        return prior, run, jobs, files

    def test_archive_supplement_recovery_binds_failed_slot_and_new_approval(self):
        prior, _, _, _ = self.recovery_fixture()
        self.args.authorize_only = True
        self.assertEqual(self.launch()["status"], "BENCHMARK_REPAIR_PREFLIGHT_VERIFIED")
        self.assert_no_capture()
        self.args.authorize_only = False
        result = self.launch()
        self.assertEqual(result["status"], "BENCHMARK_REPAIR_CHECKPOINT_VERIFIED")
        self.assertEqual((result["rows"], result["measured_usage"]["provider_gets"]), (498, 6))
        for key, debit in repair.full_reservation().items():
            self.assertEqual(self.control["opening_usage"][key], prior["opening_usage"][key] + debit)
            self.assertEqual(self.control["cumulative_ceiling"][key], prior["opening_usage"][key] + 2 * debit)
        self.assertEqual(len(self.failure_downloads), 4)
        meter, terminal = self.metered_terminal(result)
        rows = repair.read_complete(self.drive, self.control, self.control_sha, terminal, meter,
                                    result["final_meter_sha256"], clock=lambda: self.now)
        self.assertEqual(len(rows), 249)

    def test_archive_supplement_recovery_refuses_other_or_extra_run(self):
        _, old, _, _ = self.recovery_fixture()
        for history, reason in (
                ([self.latest], "BENCHMARK_REPAIR_ALREADY_ATTEMPTED"),
                ([self.latest, dict(old, id=456)], "BENCHMARK_REPAIR_ALREADY_ATTEMPTED"),
                ([self.latest, old, dict(self.latest, id=456)], "BENCHMARK_REPAIR_ALREADY_ATTEMPTED"),
                ([self.latest, dict(old, run_attempt=2)], "BENCHMARK_REPAIR_FAILURE_ORIGIN"),
                ([self.latest, dict(old, conclusion="success")], "BENCHMARK_REPAIR_FAILURE_ORIGIN"),
                ([self.latest, dict(old, head_sha="a" * 40)], "BENCHMARK_REPAIR_FAILURE_ORIGIN")):
            with self.subTest(history=history):
                self.history = history
                with self.assertRaisesRegex(runtime.Refused, "^" + reason + "$"):
                    self.launch()
                self.assert_no_capture()
        self.assertEqual(self.failure_downloads, [])

    def test_archive_supplement_recovery_rejects_artifact_substitution_or_tampering(self):
        _, _, jobs, files = self.recovery_fixture()
        with patch.dict(jobs[1], id=123):
            with self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_FAILURE_ORIGIN$"):
                self.launch()
        with patch.dict(files[1]["workflow_run"], id=123):
            with self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_FAILURE_ARTIFACT$"):
                self.launch()
        artifact_id = files[1]["id"]
        raw = self.failed_archives[artifact_id]
        with patch.dict(self.failed_archives, {artifact_id: raw[:-1] + bytes([raw[-1] ^ 1])}):
            with self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_FAILURE_ARTIFACT$"):
                self.launch()
        self.assert_no_capture()

    def test_archive_supplement_recovery_refuses_missing_or_double_debit(self):
        self.recovery_fixture()
        correct_opening = self.control["opening_usage"]["provider_gets"]
        correct_ceiling = self.control["cumulative_ceiling"]["provider_gets"]
        initial_objects = set(self.drive.objects)
        for error in (-6, 6):
            with self.subTest(error=error):
                self.control["opening_usage"]["provider_gets"] = correct_opening + error
                self.control["cumulative_ceiling"]["provider_gets"] = correct_ceiling + error
                with self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_RECOVERY_ACCOUNTING$"):
                    self.launch()
                self.assertEqual(self.opener.urls, [])
                self.assertEqual(set(self.drive.objects), initial_objects)

    def test_archive_supplement_recovery_refuses_original_grant_edit_and_new_grant_mismatch(self):
        self.recovery_fixture()
        initial_objects = set(self.drive.objects)
        self.approved_override = "0" * 64
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_OWNER_SCOPE$"):
            self.launch()
        self.assert_no_capture()
        self.approved_override = None
        with patch.dict(self.old_grant, updated_at="2026-12-13T08:57:00Z"):
            with self.assertRaisesRegex(runtime.Refused, "^MANAGED_IMMUTABLE_OWNER_GRANT$"):
                self.launch()
        self.assertEqual(self.opener.urls, [])
        self.assertEqual(set(self.drive.objects), initial_objects)

    def assert_no_capture(self):
        self.assertEqual(self.opener.urls, [])
        self.assertEqual(self.capture_drive_access, [])
        self.assertFalse(self.args.meter.exists())

    def test_archive_supplement_recovery_refuses_another_account(self):
        self.recovery_fixture()
        env = {"ALPACA_API_KEY": "different-fixture-key"}
        self.control["credential_binding"] = runtime.digest((env["ALPACA_API_KEY"] + "\0" + self.secret).encode())
        initial_objects = set(self.drive.objects)
        with patch.dict("os.environ", env):
            with self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_RECOVERY_ACCOUNTING$"):
                self.launch()
        self.assertEqual(self.opener.urls, [])
        self.assertEqual(set(self.drive.objects), initial_objects)

    def test_archive_supplement_recovery_refuses_rebound_history_and_folders(self):
        prior, failed, _, _ = self.recovery_fixture()
        for field in ("source_history_sha256", "private_data_folder_id", "journal_folder_id"):
            changed = dict(self.control, **{field: "a" * 64})
            with self.subTest(field=field), self.assertRaisesRegex(
                    runtime.Refused, "^BENCHMARK_REPAIR_RECOVERY_ACCOUNTING$"):
                repair.verify_recovery_accounting(changed, failed, prior, self.github, self.now)
        self.assert_no_capture()

    def test_archive_supplement_requires_literal_enable_in_both_jobs(self):
        from os import environ

        for authorize_only in (True, False):
            self.args.authorize_only = authorize_only
            for value in (None, "", "false", "TRUE"):
                with self.subTest(authorize_only=authorize_only, value=value), patch.dict(environ):
                    if value is None:
                        del environ["A1_MANAGED_OHLCV_ENABLED"]
                    else:
                        environ["A1_MANAGED_OHLCV_ENABLED"] = value
                    with patch.object(self, "github", side_effect=AssertionError("metadata")), \
                            self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_DISABLED$"):
                        self.launch()
                    self.assert_no_capture()

    def test_archive_supplement_disabled_after_authorization_refuses_capture(self):
        self.args.authorize_only = True
        self.assertEqual(self.launch()["status"], "BENCHMARK_REPAIR_PREFLIGHT_VERIFIED")
        self.assert_no_capture()

        self.args.authorize_only = False
        with patch.dict("os.environ", {"A1_MANAGED_OHLCV_ENABLED": "false"}), \
                self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_DISABLED$"):
            self.launch()
        self.assert_no_capture()

    def test_archive_supplement_disabled_after_capture_preflight_refuses_transport(self):
        from os import environ

        preflight = repair.preflight

        def disable_after_preflight(*args):
            approved = preflight(*args)
            environ["A1_MANAGED_OHLCV_ENABLED"] = "false"
            return approved

        with patch.object(repair, "preflight", side_effect=disable_after_preflight), \
                self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_DISABLED$"):
            self.launch()
        self.assert_no_capture()

    def test_archive_supplement_unapproved_stale_or_wrong_route_stops_before_io(self):
        for change, reason in (("missing", "MANAGED_OWNER_GRANT"), ("digest", "MANAGED_OWNER_SCOPE"),
                               ("rerun", "BENCHMARK_REPAIR_WORKER"), ("schedule", "BENCHMARK_REPAIR_WORKER")):
            with self.subTest(change=change):
                if change == "missing":
                    approval_ref = self.control.pop("approval_reference")
                elif change == "digest":
                    self.approved_override = "a" * 64
                env = {"GITHUB_RUN_ATTEMPT": "2"} if change == "rerun" else {}
                if change == "schedule":
                    env = {"GITHUB_EVENT_NAME": "schedule"}
                with patch.dict("os.environ", env), self.assertRaisesRegex(runtime.Refused, "^" + reason + "$"):
                    self.launch()
                if change == "missing":
                    self.control["approval_reference"] = approval_ref
                self.approved_override = None
                self.assert_no_capture()

    def test_archive_supplement_duplicate_or_active_schedule_stops_before_io(self):
        self.history = [self.latest, dict(self.latest, id=122)]
        with self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_ALREADY_ATTEMPTED$"):
            self.launch()
        self.assert_no_capture()
        self.history = [self.latest]
        self.scheduled = [dict(id=999, status="queued")]
        with self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_SCHEDULE_ACTIVE$"):
            self.launch()
        self.assert_no_capture()
        self.scheduled = []
        self.args.authorize_only = True
        self.assertEqual(self.launch()["status"], "BENCHMARK_REPAIR_PREFLIGHT_VERIFIED")
        self.assert_no_capture()

    def test_archive_supplement_creates_meter_parent_in_fresh_worker(self):
        output_dir = self.root / "outputs" / "a1_benchmark_repair"
        self.args.output = output_dir / "repair_result.json"
        self.args.meter = output_dir / "repair_meter.json"
        self.assertFalse(output_dir.exists())

        self.args.authorize_only = True
        self.assertEqual(self.launch()["status"], "BENCHMARK_REPAIR_PREFLIGHT_VERIFIED")
        self.assertFalse(output_dir.exists())
        self.args.authorize_only = False

        result = self.launch()
        self.assertEqual(result["status"], "BENCHMARK_REPAIR_CHECKPOINT_VERIFIED")
        self.assertEqual(result["rows"], 498)
        meter, _ = self.metered_terminal(result)
        final = runtime.decode(meter)
        self.assertEqual((final["status"], final["finalized"], final["usage"]["provider_gets"]),
                         ("COMPLETE", True, 6))

    def test_archive_supplement_exact_admission_and_no_legacy_six_get_route(self):
        self.control["per_run_allowance"]["provider_gets"] = 4
        with self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_BUDGET$"):
            self.launch()
        self.assert_no_capture()
        self.control["per_run_allowance"]["provider_gets"] = 6
        with self.assertRaisesRegex(runtime.Refused, "^MANAGED_DEPLOYMENT$"):
            runtime.validate_control(self.control, self.inventory_sha, self.policy_sha, self.now)
        self.assertEqual(runtime.BENCHMARK_GAP_CAPS["provider_gets"], 4)

    def metered_terminal(self, result):
        meter_bytes = self.args.meter.read_bytes()
        self.assertEqual(result["final_meter_sha256"], runtime.digest(meter_bytes))
        sha = result["checkpoint_sha256"]
        fid = next(fid for fid, name in self.drive.names.items() if name == sha + ".json")
        return meter_bytes, dict(file_id=fid, sha256=sha, bytes=len(self.drive.objects[fid]))

    def test_archive_supplement_scope_wire_custody_and_final_meter(self):
        def fake_open(request, **kwargs):
            url = urlsplit(request.full_url)
            if "/assets/" in url.path:
                return original_open(request, **kwargs)
            self.opener.urls.append(request.full_url)
            q = parse_qs(url.query)
            end = (date.fromisoformat(q["end"][0][:10]) + timedelta(days=1)).isoformat()
            rows = [bar(day) for day in sorted(runtime.expected_sessions(q["start"][0][:10], end))]
            if q["adjustment"] == ["split"]:
                for row in rows:
                    for key in ("o", "h", "l", "c"):
                        row[key] /= 2
                    row["v"] *= 2
            return Reply(runtime.encoded(dict(bars={q["symbols"][0]: rows}, next_page_token=None)))

        original_open = self.opener.open
        with patch.object(self.opener, "open", side_effect=fake_open):
            result = self.launch()
        self.assertEqual(result["status"], "BENCHMARK_REPAIR_CHECKPOINT_VERIFIED")
        self.assertTrue(result["readback_verified"])
        self.assertEqual(result["rows"], 498)
        self.assertEqual(result["sessions_by_symbol"], {"SPY": 34, "QQQ": 215})
        self.assertEqual([urlsplit(url).path.rsplit("/", 1)[-1] for url in self.opener.urls[:2]], ["QQQ", "SPY"])
        prices = [parse_qs(urlsplit(url).query) for url in self.opener.urls[2:]]
        self.assertEqual([(q["symbols"][0], q["adjustment"][0], q["end"][0], q["asof"][0]) for q in prices], [
            (ticker, basis, end + "T23:59:59Z", asof)
            for ticker, end, asof in (("SPY", "2025-11-14", "2026-10-13"), ("QQQ", "2026-10-16", "2026-12-09"))
            for basis in ("raw", "split")])
        self.assertEqual(set(self.drive.parents.values()), {self.evidence, self.journal, self.data})
        meter_bytes, ref = self.metered_terminal(result)
        meter = runtime.decode(meter_bytes)
        meter_sha = result["final_meter_sha256"]
        self.assertEqual(meter["usage"]["provider_gets"], 6)
        self.assertEqual(meter["allowance"], repair.CAPS)
        self.assertTrue(meter["finalized"])
        self.drive.meter = runtime.campaign.RuntimeMeter(
            repair.CAPS, self.root / "reader_meter.json", (self.now + timedelta(minutes=5)).isoformat(),
            dict(parent_checkpoint_sha256=None, examined_before=0), clock=lambda: self.now, opener=self.opener,
        )
        rows = repair.read_complete(self.drive, self.control, self.control_sha, ref, meter_bytes, meter_sha,
                                        clock=lambda: self.now)
        self.assertEqual(set(rows), {(day, ticker) for ticker, first, end, _, _ in repair.WINDOWS
                                     for day in runtime.expected_sessions(first, end)})
        cell = rows[("2025-09-30", "SPY")]
        self.assertEqual([(cell[b]["close"], cell[b]["volume"]) for b in ("raw", "split")],
                         [("10.5", "100"), ("5.25", "200")])
        with self.assertRaisesRegex(runtime.Refused, "BENCHMARK_REPAIR_METER_HASH"):
            repair.read_complete(self.drive, self.control, self.control_sha, ref, meter_bytes, "a" * 64)
        for changed, reason in ((dict(meter, finalized=False), "METER"),
                                (dict(meter, usage=dict(meter["usage"], provider_gets=7)), "USAGE")):
            forged = runtime.encoded(changed)
            with self.subTest(reason=reason), self.assertRaisesRegex(runtime.Refused, "BENCHMARK_REPAIR_FINAL_" + reason):
                repair.read_complete(self.drive, self.control, self.control_sha, ref, forged, runtime.digest(forged))

        terminal = runtime.decode(self.drive.objects[ref["file_id"]])
        raw_id = terminal["groups"]["SPY"]["raw"]["file_id"]
        with zipfile.ZipFile(io.BytesIO(self.drive.objects[raw_id])) as archive:
            members = {name: archive.read(name) for name in archive.namelist()}
        manifest = runtime.decode(members["capture.json"])
        manifest["pages"]["raw"]["request"]["asof"] = "2025-11-14"
        members["capture.json"] = runtime.encoded(manifest)
        altered = deepcopy(terminal["groups"])
        altered["SPY"]["raw"] = self.drive.seed(self.data, cap.zip_bytes(members), ".zip")
        with self.assertRaisesRegex(runtime.Refused, "BENCHMARK_REPAIR_ARCHIVE_REQUEST"):
            repair.read_groups(self.drive, self.data, altered, self.control_sha, self.latest["head_sha"], self.ids,
                               reserved_at=self.now, observed_through=self.now)
        self.drive.objects[raw_id] = b"tampered"
        with self.assertRaisesRegex(runtime.Refused, "MANAGED_OBJECT_HASH"):
            repair.read_complete(self.drive, self.control, self.control_sha, ref, meter_bytes, meter_sha,
                                        clock=lambda: self.now)
        self.assertEqual(self.args.meter.read_bytes(), meter_bytes)

    def assert_blocked_meter(self, code, gets):
        meter = runtime.decode(self.args.meter.read_bytes())
        self.assertEqual((meter["status"], meter["reason"], meter["usage"]["provider_gets"]), ("BLOCKED", code, gets))
        self.assertTrue(meter["finalized"])
        self.assertIsNone(meter["checkpoint_sha256"])
        self.assertNotIn("benchmark_repair_finalized_at_utc", meter)

    def test_archive_supplement_clock_regression_refuses_identity_and_price_during_capture(self):
        for ordinal in (1, 3, 4):
            with self.subTest(ordinal=ordinal):
                self.now = runtime.campaign.utc("2026-12-13T10:00:00Z")
                self.opener.urls.clear()
                for fid in list(self.drive.objects):
                    if self.drive.parents[fid] in (self.data, self.journal):
                        del self.drive.objects[fid], self.drive.parents[fid], self.drive.names[fid]
                original_open = self.opener.open

                def drift(request, **kwargs):
                    reply = original_open(request, **kwargs)
                    if len(self.opener.urls) == ordinal:
                        self.now = runtime.campaign.utc("2026-12-13T09:00:00Z")
                    else:
                        self.now += timedelta(seconds=1)
                    return reply

                with patch.object(self.opener, "open", side_effect=drift):
                    with self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_CLOCK_ORDER$"):
                        self.launch()
                self.assert_blocked_meter("BENCHMARK_REPAIR_CLOCK_ORDER", ordinal)

    def test_archive_supplement_clock_rejects_future_price_in_producer_readback(self):
        request_basis = repair.request_basis

        def future_price(window, basis, *args):
            page, raw = request_basis(window, basis, *args)
            if (window[0], basis) == ("QQQ", "split"):
                page["received_at_utc"] = "2026-12-13T10:30:00Z"
            return page, raw

        with patch.object(repair, "request_basis", side_effect=future_price):
            with self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_CLOCK_ORDER$"):
                self.launch()
        self.assert_blocked_meter("BENCHMARK_REPAIR_CLOCK_ORDER", 6)

    def test_archive_supplement_window_is_anchored_to_worker_start(self):
        self.control["not_before"] = "2026-12-13T02:50:00Z"
        self.now = runtime.campaign.utc("2026-12-13T02:59:55Z")
        with self.assertRaisesRegex(runtime.Refused, "BENCHMARK_REPAIR_SCHEDULE_FENCE"):
            self.launch()
        self.assert_no_capture()
        opening = self.now + timedelta(seconds=5)
        self.assertGreater(repair.worker_deadline(self.control, opening), opening)
        wide = dict(self.control, expires_at="2026-12-14T00:00:00Z")
        with self.assertRaisesRegex(runtime.Refused, "BENCHMARK_REPAIR_SCHEDULE_FENCE"):
            repair.worker_deadline(wide, opening.replace(hour=22, minute=29))

    def test_archive_supplement_clock_rollback_after_schedule_stops_before_transport(self):
        preflight = repair.preflight

        def rewind(*args):
            result = preflight(*args)
            self.now -= timedelta(seconds=5)
            return result

        with patch.object(repair, "preflight", side_effect=rewind):
            with self.assertRaisesRegex(runtime.Refused, "BENCHMARK_REPAIR_CLOCK_ORDER"):
                self.launch()
        self.assert_no_capture()

    def test_archive_supplement_reader_checks_schedule_and_worker_day(self):
        self.control["not_before"] = "2026-12-13T02:50:00Z"
        meter_bytes, ref = self.metered_terminal(self.launch())
        self.set_archive_reader_meter()
        for field, value, reason in (
            ("managed_worker_started_at", "2026-12-13T02:59:55Z", "SCHEDULE_FENCE"),
            ("benchmark_schedule_checked_at", "2026-12-13T10:00:05Z", "CLOCK_ORDER"),
        ):
            changed = runtime.decode(meter_bytes)
            changed[field] = value
            body = runtime.encoded(changed)
            with self.subTest(field=field), self.assertRaisesRegex(runtime.Refused, "BENCHMARK_REPAIR_" + reason):
                repair.read_complete(self.drive, self.control, self.control_sha, ref, body,
                                     runtime.digest(body), clock=lambda: self.now)

    def test_archive_supplement_clock_rejects_early_reservation_before_provider(self):
        private_bytes = runtime.private_bytes
        evidence_ref = self.control["benchmark_price_repair"]["evidence_ref"]

        def rewind_before_reservation(drive, folder, ref, *args):
            body = private_bytes(drive, folder, ref, *args)
            if ref == evidence_ref:
                self.now = runtime.campaign.utc("2026-12-13T09:00:00Z")
            return body

        with patch.object(runtime, "private_bytes", side_effect=rewind_before_reservation):
            with self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_CLOCK_ORDER$"):
                self.launch()
        self.assert_blocked_meter("BENCHMARK_REPAIR_CLOCK_ORDER", 0)
        self.assertNotIn(self.journal, self.drive.parents.values())

    def test_archive_supplement_clock_rejects_completion_before_receipts(self):
        read_groups = repair.read_groups

        def rewind_after_verify(*args, **kwargs):
            verified = read_groups(*args, **kwargs)
            self.now -= timedelta(seconds=1)
            return verified

        with patch.object(repair, "read_groups", side_effect=rewind_after_verify):
            with self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_CLOCK_ORDER$"):
                self.launch()
        self.assert_blocked_meter("BENCHMARK_REPAIR_CLOCK_ORDER", 6)
        self.assertEqual([folder for folder in self.drive.parents.values()].count(self.journal), 1)

    def test_archive_supplement_clock_rejects_finalization_at_control_expiry(self):
        self.control["expires_at"] = "2026-12-13T10:05:00Z"
        private_bytes = runtime.private_bytes

        def expire_after_terminal(drive, folder, ref, *args):
            body = private_bytes(drive, folder, ref, *args)
            if folder == self.journal and runtime.decode(body)["state"] == "COMPLETE":
                self.now = runtime.campaign.utc(self.control["expires_at"])
            return body

        with patch.object(runtime, "private_bytes", side_effect=expire_after_terminal):
            with self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_CLOCK_ORDER$"):
                self.launch()
        self.assert_blocked_meter("BENCHMARK_REPAIR_CLOCK_ORDER", 6)

    def test_archive_supplement_refuses_missing_price_grid(self):
        original_open = self.opener.open

        def short_page(request, **kwargs):
            reply = original_open(request, **kwargs)
            if "/stocks/bars" in request.full_url:
                payload = runtime.decode(reply.body)
                payload["bars"]["SPY"].pop()
                return Reply(runtime.encoded(payload))
            return reply

        with patch.object(self.opener, "open", side_effect=short_page):
            with self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_GRID$"):
                self.launch()
        self.assert_blocked_meter("BENCHMARK_REPAIR_GRID", 3)

    def set_archive_reader_meter(self):
        self.drive.meter = runtime.campaign.RuntimeMeter(
            repair.CAPS, self.root / "reader_meter.json", (self.now + timedelta(hours=1)).isoformat(),
            dict(parent_checkpoint_sha256=None, examined_before=0), clock=lambda: self.now, opener=self.opener,
        )

    def test_archive_supplement_clock_reader_rejects_rehashed_archive_and_envelope_changes(self):
        original_open = self.opener.open

        def next_receipt(request, **kwargs):
            reply = original_open(request, **kwargs)
            self.now += timedelta(seconds=1)
            return reply

        with patch.object(self.opener, "open", side_effect=next_receipt):
            result = self.launch()
        meter_bytes, ref = self.metered_terminal(result)
        meter = runtime.decode(meter_bytes)
        terminal = runtime.decode(self.drive.objects[ref["file_id"]])
        reservation = runtime.decode(self.drive.objects[terminal["reservation"]["file_id"]])
        self.set_archive_reader_meter()
        # The stored receipt times remain valid after the right to run has expired.
        after_expiry = lambda: runtime.campaign.utc("2026-12-13T12:01:00Z")
        rows = repair.read_complete(self.drive, self.control, self.control_sha, ref, meter_bytes,
                                    result["final_meter_sha256"], clock=after_expiry)
        self.assertEqual(len(rows), 249)
        self.assertEqual(reservation["started_at"], "2026-12-13T10:00:00+00:00")
        self.assertEqual(terminal["completed_at"], "2026-12-13T10:00:06+00:00")
        self.assertEqual(meter["benchmark_repair_finalized_at_utc"], terminal["completed_at"])

        cases = (
            ("asset", "SPY", "collected_at_utc", "2026-12-13T09:00:00Z", "CLOCK_ORDER"),
            ("asset", "SPY", "collected_at_utc", "2026-12-13T10:00:04Z", "CLOCK_ORDER"),
            ("asset", "SPY", "collected_at_utc", None, "ASSET_EVIDENCE"),
            ("raw", "SPY", "received_at_utc", "2026-12-13T09:00:00Z", "CLOCK_ORDER"),
            ("raw", "QQQ", "received_at_utc", "2026-12-13T10:00:03Z", "CLOCK_ORDER"),
            ("split", "QQQ", "received_at_utc", "2026-12-13T10:00:07Z", "CLOCK_ORDER"),
            ("raw", "SPY", "received_at_utc", None, "CLOCK"),
            ("reservation", None, "started_at", "2026-12-13T09:00:00Z", "CLOCK_ORDER"),
            ("reservation", None, "started_at", None, "CLOCK"),
            ("terminal", None, "completed_at", "2026-12-13T12:00:00Z", "CLOCK_ORDER"),
            ("terminal", None, "completed_at", None, "CLOCK"),
            ("meter", None, "managed_worker_deadline", "2026-12-13T12:00:00Z", "CLOCK_DEADLINE"),
            ("meter", None, "benchmark_repair_finalized_at_utc", "2026-12-13T10:05:00Z", "CLOCK_ORDER"),
            ("meter", None, "benchmark_repair_finalized_at_utc", None, "CLOCK"),
        )
        for location, ticker, field, value, reason in cases:
            with self.subTest(location=location, ticker=ticker, field=field, value=value):
                final = deepcopy(terminal)
                proof = deepcopy(meter)
                if location == "meter":
                    target = proof
                elif location == "terminal":
                    target = final
                elif location == "reservation":
                    target = deepcopy(reservation)
                else:
                    group = final["groups"][ticker]
                    raw = self.drive.objects[group["raw"]["file_id"]]
                    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                        members = {name: archive.read(name) for name in archive.namelist()}
                    manifest = runtime.decode(members["capture.json"])
                    target = manifest["assets"][0] if location == "asset" else manifest["pages"][location]

                if value is None:
                    del target[field]
                else:
                    target[field] = value

                if location == "reservation":
                    final["reservation"] = self.drive.seed(self.journal, runtime.encoded(target))
                    proof["benchmark_repair_reserved_sha256"] = final["reservation"]["sha256"]
                elif ticker is not None:
                    members["capture.json"] = runtime.encoded(manifest)
                    group["raw"] = self.drive.seed(self.data, cap.zip_bytes(members), ".zip")
                changed_ref = self.drive.seed(self.journal, runtime.encoded(final))
                proof["checkpoint_sha256"] = changed_ref["sha256"]
                changed_meter = runtime.encoded(proof)
                self.set_archive_reader_meter()
                code = "EXTERNAL_ASSET_EVIDENCE" if reason == "ASSET_EVIDENCE" else "BENCHMARK_REPAIR_" + reason
                with self.assertRaisesRegex(runtime.Refused, "^" + code + "$"):
                    repair.read_complete(self.drive, self.control, self.control_sha, changed_ref, changed_meter,
                                         runtime.digest(changed_meter), clock=lambda: self.now)
        changed_control = dict(self.control, expires_at="2026-12-13T13:00:00Z")
        with self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_CONTROL_HASH$"):
            repair.read_complete(self.drive, changed_control, self.control_sha, ref, meter_bytes,
                                 result["final_meter_sha256"], clock=after_expiry)

    def test_archive_supplement_existing_reservation_or_wrong_id_blocks_and_meters(self):
        self.drive.seed(self.journal, b"existing reservation")
        with self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_FOLDER_USED$"):
            self.launch()
        self.assertEqual(self.opener.urls, [])
        blocked = runtime.decode(self.args.meter.read_bytes())
        self.assertEqual((blocked["status"], blocked["usage"]["provider_gets"]), ("BLOCKED", 0))
        reserved = next(fid for fid, folder in self.drive.parents.items() if folder == self.journal)
        del self.drive.objects[reserved], self.drive.parents[reserved], self.drive.names[reserved]
        self.opener.asset_ids["SPY"] = self.ids["QQQ"]
        with self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_IDS$"):
            self.launch()
        blocked = runtime.decode(self.args.meter.read_bytes())
        self.assertEqual((blocked["status"], blocked["usage"]["provider_gets"]), ("BLOCKED", 2))
        self.assertTrue(blocked["finalized"])
        self.assertIsNone(blocked["checkpoint_sha256"])
        self.assertEqual([folder for folder in self.drive.parents.values()].count(self.journal), 1)

    def test_archive_supplement_unexpected_pagination_consumes_only_three_gets(self):
        original_open = self.opener.open

        def paginate(request, **kwargs):
            if "/assets/" in request.full_url:
                return original_open(request, **kwargs)
            self.opener.urls.append(request.full_url)
            return Reply(b'{"bars":{},"next_page_token":"next"}')

        with patch.object(self.opener, "open", side_effect=paginate):
            with self.assertRaisesRegex(runtime.Refused, "^BENCHMARK_REPAIR_PAGINATION$"):
                self.launch()
        blocked = runtime.decode(self.args.meter.read_bytes())
        self.assertEqual((blocked["status"], blocked["usage"]["provider_gets"]), ("BLOCKED", 3))
        self.assertIsNone(blocked["checkpoint_sha256"])

    def test_archive_supplement_workflow_has_only_the_dedicated_manual_route(self):
        import yaml
        workflow = yaml.load((self.repo / repair.WORKFLOW_PATH).read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        self.assertEqual(set(workflow["on"]), {"workflow_dispatch"})
        self.assertEqual(set(workflow["jobs"]), {"authorize", "capture"})
        authorize, capture = (workflow["jobs"][name] for name in ("authorize", "capture"))
        self.assertNotIn("concurrency", authorize)
        for job in (authorize, capture):
            self.assertIn("vars.A1_MANAGED_OHLCV_ENABLED == 'true'", job["if"])
            worker = next(step for step in job["steps"]
                          if "tools.alpaca_sip_benchmark_repair" in step.get("run", ""))
            self.assertEqual(worker["env"]["A1_MANAGED_OHLCV_ENABLED"],
                             "${{ vars.A1_MANAGED_OHLCV_ENABLED }}")
        self.assertTrue(all("ALPACA_API_KEY" not in step.get("env", {}) and "MACRO_DRIVE_CONFIG" not in step.get("env", {})
                            for step in authorize["steps"]))
        self.assertEqual(capture["needs"], "authorize")
        self.assertEqual(capture["concurrency"],
                         dict(group="a1-private-research-single-writer", queue="max", **{"cancel-in-progress": "false"}))
        self.assertEqual(set(workflow["permissions"].values()), {"read"})
        self.assertEqual(set(repair.FOLDERS.values()), {
            "a1-benchmark-repair-20261209-data", "a1-benchmark-repair-20261209-journal"})


class QQQWarmupTests(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(ExitStack())
        stack.enter_context(patch.object(socket, "create_connection", side_effect=AssertionError("network")))
        stack.enter_context(patch.object(runtime.subprocess, "run", side_effect=AssertionError("child")))
        stack.enter_context(patch.object(cap.time, "sleep", return_value=None))
        self.temp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.now = runtime.campaign.utc("2026-12-14T10:00:00Z")
        self.args = SimpleNamespace(
            policy=runtime.ROOT / "data_static/a1_ohlcv_managed_v1.json",
            inventory=runtime.ROOT / "data_static/a1_ohlcv_inventory_v1.json",
            meter=self.temp / "new" / "meter.json", output=self.temp / "new" / "result.json", authorize_only=False,
        )
        self.drive = MemoryDrive(None)
        self.data, self.journal, self.evidence = "fixture-data-123", "fixture-journal-123", "fixture-evidence-123"
        self.prior_data, self.prior_journal = "fixture-prior-data-123", "fixture-prior-journal-123"
        normal_check = self.drive.check

        def check(fid, parent=None, folder=False):
            if fid in {self.prior_data, self.prior_journal} and parent == self.drive.root_id:
                self.drive.cost()
                return
            normal_check(fid, parent, folder)

        self.drive.check = check
        names = dict(zip((self.data, self.journal), warmup.FOLDERS.values()))
        self.drive.get = lambda path, query: dict(id=path.split("/")[-1], name=names[path.split("/")[-1]])
        self.drive_access = []
        self.opener = Opener()
        self.inventory_sha, self.policy_sha = (runtime.managed.load(p)[1] for p in
                                               (self.args.inventory, self.args.policy))
        credential = runtime.digest(b"fixture-key\0fixture-secret")
        history = runtime.sha([])
        usage = {k: 2 * v for k, v in repair.full_reservation().items()}
        source = self.drive.seed(self.evidence, b'{"fixture_reviewed":true}\n')
        rights = self.drive.seed(self.evidence, runtime.encoded(dict(
            schema="a1-reviewed-account-rights-v1", credential_binding=credential,
            purpose="PRIVATE_NONCOMMERCIAL_RESEARCH", provider="alpaca", historical_sip_allowed=True,
            private_retention_allowed=True, source_documents=[source])))
        opening = self.drive.seed(self.evidence, runtime.encoded(dict(
            schema="a1-managed-opening-accounting-v1", opening_usage=usage, credential_binding=credential,
            source_history_sha256=history, original_campaigns_unchanged=True, unresolved_costs_reserved=True,
            source_documents=[source])))
        bootstrap = self.drive.seed(self.evidence, runtime.encoded(dict(
            schema="a1-managed-reuse-bootstrap-v1", inventory_sha256=self.inventory_sha, opening_usage=usage,
            opening_evidence_sha256=opening["sha256"], groups=[])))
        asset_raw = runtime.encoded(asset("QQQ"))
        prior_control = "a" * 64
        manifest = dict(schema=repair.SCHEMA, ticker="QQQ", source=cap.SOURCE, source_sha=warmup.PRIOR_HEAD,
                        control_sha256=prior_control, assets=[dict(
                            symbol="QQQ", url="https://paper-api.alpaca.markets/v2/assets/QQQ",
                            collected_at_utc="2026-12-14T03:10:00Z", http_status=200,
                            response_utf8=asset_raw.decode(), sha256=runtime.digest(asset_raw))])
        prior_pack = self.drive.seed(self.prior_data, cap.zip_bytes({"capture.json": runtime.encoded(manifest)}), ".zip")
        prior_ref = self.drive.seed(self.prior_journal, runtime.encoded(dict(
            schema=repair.SCHEMA, session="2026-12-09", rows=498, state="COMPLETE", run_id=warmup.PRIOR_RUN,
            run_attempt=1, source_sha=warmup.PRIOR_HEAD, control_sha256=prior_control,
            groups={"QQQ": dict(raw=prior_pack)})))
        stack.enter_context(patch.object(warmup, "PRIOR_CHECKPOINT", prior_ref["sha256"]))
        self.control = dict(
            schema=runtime.SCHEMA, repository=runtime.REPO, task_key=warmup.TASK,
            not_before="2026-12-14T09:54:00Z", expires_at="2026-12-14T12:00:00Z",
            inventory_sha256=self.inventory_sha, policy_sha256=self.policy_sha, max_runs=1, max_symbols_per_run=1,
            max_active_seconds_per_run=4800, authorized_tickers=["QQQ"], execution_tickers=["QQQ"], backfill_tickers=[],
            private_noncommercial=True, supplier_rights_verified=True, source_admission=False,
            private_root_folder_id=self.drive.root_id, private_data_folder_id=self.data,
            journal_folder_id=self.journal, evidence_folder_id=self.evidence, rights_ref=rights,
            credential_binding=credential, owner_sha256=runtime.digest(self.drive.owner.encode()),
            bootstrap_ref=bootstrap, opening_evidence_ref=opening, opening_evidence_sha256=opening["sha256"],
            source_history_sha256=history, opening_usage=usage, per_run_allowance=dict(warmup.CAPS),
            cumulative_ceiling={k: usage[k] + v for k, v in warmup.RESERVATION.items()},
            approval_reference=runtime.managed.A0 + "#issuecomment-100",
            deployment=dict(pull_request=888, reviewed_head="4" * 40, merge_sha="5" * 40),
            code_pins={p: runtime.digest((runtime.ROOT / p).read_bytes().replace(b"\r\n", b"\n"))
                       for p in runtime.PIN_PATHS + warmup.EXTRA_PINS},
            qqq_warmup=dict(schema=warmup.SCHEMA, window=warmup.scope(), expected_id=asset("QQQ")["id"],
                            prior_checkpoint_ref=prior_ref, prior_journal_folder_id=self.prior_journal,
                            prior_data_folder_id=self.prior_data, additional_cost_usd=0),
        )
        self.active = dict(id=123, display_title=warmup.RUN_NAME, event="workflow_dispatch",
                           head_branch="master", head_sha="2" * 40, status="in_progress",
                           run_attempt=1, created_at="2026-12-14T09:59:00Z")
        self.attempts, self.daily, self.prior = [self.active], [], [
            dict(id=rid, head_sha=head, conclusion=result, event="workflow_dispatch",
                 head_branch="master", run_attempt=1, status="completed")
            for rid, head, result in ((repair.FAILED_RUN, repair.FAILED_HEAD, "failure"),
                                      (warmup.PRIOR_RUN, warmup.PRIOR_HEAD, "success"))
        ]
        self.approved_override = None
        self.env = stack.enter_context(patch.dict("os.environ", dict(
            ALPACA_API_KEY="fixture-key", ALPACA_API_SECRET="fixture-secret", GITHUB_REPOSITORY=runtime.REPO,
            GITHUB_REF="refs/heads/master", GITHUB_WORKFLOW_REF=f"{runtime.REPO}/{warmup.WORKFLOW_PATH}@refs/heads/master",
            GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_RUN_ATTEMPT="1", GITHUB_RUN_ID="123",
            GITHUB_SHA=self.active["head_sha"], A1_MANAGED_OHLCV_ENABLED="true"), clear=True))

    def github(self, path):
        path = path.split("?")[0]
        if path.endswith("/pulls/888"):
            return dict(merged=True, base=dict(ref="master"), head=dict(sha="4" * 40),
                        merge_commit_sha="5" * 40, merged_at="2026-12-14T09:50:00Z")
        if path.endswith("/branches/master"):
            return dict(protected=True, commit=dict(sha="2" * 40))
        if "/compare/" in path:
            return dict(status="ahead", merge_base_commit=dict(sha="5" * 40))
        if path.endswith("/issues/comments/100"):
            grant = dict(control_sha256=self.approved_override or self.sha,
                         rights_sha256=self.control["rights_ref"]["sha256"],
                         opening_evidence_sha256=self.control["opening_evidence_sha256"],
                         expires_at=self.control["expires_at"], private_retention_reviewed=True,
                         historical_sip_reviewed=True, standing_budget_approved=True)
            stamp = "2026-12-14T09:57:00Z"
            return dict(id=100, author_association="OWNER", user=dict(type="User"),
                        issue_url=f"https://api.github.com/repos/{runtime.REPO}/issues/448",
                        created_at=stamp, updated_at=stamp, body=runtime.TAG + runtime.encoded(grant).decode())
        for workflow, rows in ((warmup.WORKFLOW, self.attempts), (repair.WORKFLOW, self.prior),
                               (runtime.WORKFLOW, self.daily), (runtime.campaign.WORKFLOW, [])):
            if path.endswith(f"/actions/workflows/{workflow}/runs"):
                return dict(workflow_runs=rows, total_count=len(rows))
        self.fail("unrecognized metadata route")

    def drive_factory(self, folder, temp, *, meter):
        self.assertEqual(folder, self.drive.root_id)
        self.drive_access.append(folder)
        self.drive.meter = meter
        return self.drive

    def launch(self):
        self.sha = warmup.control_digest(self.control)
        with patch.dict("os.environ", {warmup.CONTROL_ENV: runtime.encoded(self.control).decode(),
                                       warmup.INPUT_ENV: self.sha}):
            return warmup.run(
                self.args, gh=self.github, drive_factory=self.drive_factory, clock=lambda: self.now,
                meter_factory=lambda *a, **kw: runtime.campaign.RuntimeMeter(*a, **kw, opener=self.opener))

    def by_hash(self, sha):
        fid, = [f for f, b in self.drive.objects.items() if runtime.digest(b) == sha]
        return dict(file_id=fid, bytes=len(self.drive.objects[fid]), sha256=sha)

    def test_exact_grid_meter_and_independent_readback(self):
        self.args.authorize_only = True
        self.assertEqual(self.launch()["status"], "QQQ_WARMUP_PREFLIGHT_VERIFIED")
        self.assertEqual((self.opener.urls, self.drive_access), ([], []))
        self.args.authorize_only = False
        result = self.launch()
        self.assertEqual(result["rows"], 98)
        self.assertEqual(result["measured_usage"]["provider_gets"], 3)
        self.assertTrue(result["readback_verified"])
        current, *prices = list(map(urlsplit, self.opener.urls))
        self.assertEqual((current.netloc, current.path), ("paper-api.alpaca.markets", "/v2/assets/QQQ"))
        for request, basis in zip(prices, warmup.BASES):
            self.assertEqual(parse_qs(request.query), {k: [v] for k, v in
                                                       repair.wire_query(warmup.WINDOW, basis).items()})
            self.assertEqual(parse_qs(request.query)["asof"], ["2026-12-09"])
            self.assertEqual(parse_qs(request.query)["end"], ["2025-12-08T23:59:59Z"])
        # A reader uses a separate, independently metered read-only Drive session.
        self.drive.meter = runtime.campaign.RuntimeMeter(warmup.CAPS, self.temp / "reader.json",
            (self.now + timedelta(seconds=120)).isoformat(), dict(parent_checkpoint_sha256=None, examined_before=0),
            clock=lambda: self.now, opener=self.opener)
        ref = self.by_hash(result["checkpoint_sha256"])
        meter = self.args.meter.read_bytes()
        rows = warmup.read_complete(self.drive, self.control, self.sha, ref, meter, result["final_meter_sha256"],
                                    clock=lambda: self.now)
        days = {r["date"] for r in rows}
        self.assertEqual((len(rows), len(days), min(days), max(days)), (98, 49, "2025-09-30", "2025-12-08"))
        self.assertNotIn("2025-11-27", days)
        self.assertIn("2025-11-28", days)
        self.assertEqual({(r["date"], r["adjustment"]) for r in rows}, {(d, b) for d in days for b in warmup.BASES})
        self.assertFalse(result["source_admission"])
        with self.assertRaisesRegex(runtime.Refused, "QQQ_WARMUP_METER_HASH"):
            warmup.read_complete(self.drive, self.control, self.sha, ref, meter + b" ", result["final_meter_sha256"])

    def test_exact_scope_and_new_owner_grant(self):
        for field, value in (("symbol", "SPY"), ("asof", "2025-12-08"), ("end_exclusive", "2025-12-10"),
                             ("start", "2025-10-01"), ("sessions", 50)):
            with self.subTest(field=field), patch.dict(self.control["qqq_warmup"]["window"], {field: value}):
                with self.assertRaisesRegex(runtime.Refused, "QQQ_WARMUP_SCOPE"):
                    self.launch()
        self.approved_override = "0d069cfb3f66a309655cf07bae7acc9f45b4b3c91e705d9ed3564c28a116502a"
        with self.assertRaisesRegex(runtime.Refused, "MANAGED_OWNER_SCOPE"):
            self.launch()
        self.assertEqual((self.opener.urls, self.drive_access), ([], []))

    def test_revocation_route_and_lifetime_attempt_fence(self):
        from os import environ
        for value in ("", "false"):
            with patch.dict(environ, {"A1_MANAGED_OHLCV_ENABLED": value}):
                with self.assertRaisesRegex(runtime.Refused, "DISABLED"):
                    self.launch()
        for field, value in (("GITHUB_RUN_ATTEMPT", "2"), ("GITHUB_EVENT_NAME", "schedule"),
                             ("GITHUB_WORKFLOW_REF", f"{runtime.REPO}/{repair.WORKFLOW_PATH}@refs/heads/master")):
            with patch.dict(environ, {field: value}):
                with self.assertRaisesRegex(runtime.Refused, "QQQ_WARMUP_WORKER"):
                    self.launch()
        self.attempts.append(dict(self.active, id=124, head_branch="other"))
        with self.assertRaisesRegex(runtime.Refused, "QQQ_WARMUP_ALREADY_ATTEMPTED"):
            self.launch()
        self.assertEqual((self.opener.urls, self.drive_access), ([], []))

    def test_carry_both_reservations_and_reject_active_writers(self):
        with patch.dict(self.control["opening_usage"], {"dispatches": 1}):
            with self.assertRaisesRegex(runtime.Refused, "QQQ_WARMUP_BUDGET"):
                self.launch()
        self.daily.append(dict(status="queued"))
        with self.assertRaisesRegex(runtime.Refused, "QQQ_WARMUP_DAILY_ACTIVE"):
            self.launch()
        self.daily.clear()
        self.prior[0]["run_attempt"] = 2
        with self.assertRaisesRegex(runtime.Refused, "QQQ_WARMUP_PRIOR_HISTORY"):
            self.launch()
        self.assertEqual((self.opener.urls, self.drive_access), ([], []))

    def test_prior_archive_hash_and_current_identity_are_required(self):
        ref = self.control["qqq_warmup"]["prior_checkpoint_ref"]
        prior = self.drive.objects[ref["file_id"]]
        self.drive.objects[ref["file_id"]] = b" " * len(prior)
        with self.assertRaisesRegex(runtime.Refused, "MANAGED_OBJECT_HASH"):
            self.launch()
        self.assertEqual(self.opener.urls, [])
        self.args.meter.unlink()
        self.drive.objects[ref["file_id"]] = prior
        self.opener.asset_ids["QQQ"] = "00000000-0000-0000-0000-000000000003"
        with self.assertRaisesRegex(runtime.Refused, "BENCHMARK_REPAIR_IDS"):
            self.launch()
        self.assertEqual(len(self.opener.urls), 1)
        meter = runtime.decode(self.args.meter.read_bytes())
        self.assertEqual((meter["status"], meter["usage"]["provider_gets"]), ("BLOCKED", 1))

    def test_provider_pagination_stops_before_split(self):
        real_open = self.opener.open

        def paginated(request, **kwargs):
            reply = real_open(request, **kwargs)
            if "/bars?" in request.full_url:
                body = runtime.decode(reply.body)
                body["next_page_token"] = "unexpected"
                reply.body = runtime.encoded(body)
            return reply

        self.opener.open = paginated
        with self.assertRaisesRegex(runtime.Refused, "BENCHMARK_REPAIR_PAGINATION"):
            self.launch()
        self.assertEqual(len(self.opener.urls), 2)
        self.assertEqual(runtime.decode(self.args.meter.read_bytes())["usage"]["provider_gets"], 2)

    def test_reader_rejects_rehashed_grid_and_clock_changes(self):
        result = self.launch()
        raw = self.drive.objects[self.by_hash(result["pack_sha256"])["file_id"]]
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            members = {name: z.read(name) for name in z.namelist()}
        original = runtime.decode(members["capture.json"])
        packet = {k: original[k] for k in ("schema", "run_id", "run_attempt", "source_sha", "control_sha256", "window")}
        for mutation, reason in (("clock", "QQQ_WARMUP_CLOCK_ORDER"), ("asof", "QQQ_WARMUP_PAGE"),
                                 ("missing_day", "BENCHMARK_REPAIR_GRID")):
            with self.subTest(mutation=mutation):
                manifest, pack = deepcopy(original), dict(members)
                page = manifest["pages"]["raw"]
                if mutation == "clock":
                    page["received_at_utc"] = "2026-12-14T09:59:59Z"
                elif mutation == "asof":
                    page["request"]["asof"] = "2025-12-08"
                else:
                    old = page["sha256"] + ".json"
                    body = runtime.decode(pack[old])
                    body["bars"]["QQQ"].pop()
                    changed = runtime.encoded(body)
                    page.update(sha256=runtime.digest(changed), bytes=len(changed))
                    pack[page["sha256"] + ".json"] = changed
                    if manifest["pages"]["split"]["sha256"] + ".json" != old:
                        del pack[old]
                pack["capture.json"] = runtime.encoded(manifest)
                with self.assertRaisesRegex(runtime.Refused, reason):
                    warmup.read_pack(cap.zip_bytes(pack), self.control, packet, self.now, self.now)

    def test_workflow_is_manual_and_only_capture_has_credentials(self):
        import yaml
        workflow = yaml.safe_load((runtime.ROOT / warmup.WORKFLOW_PATH).read_text(encoding="utf-8"))
        self.assertEqual(set(workflow[True]), {"workflow_dispatch"})
        jobs = workflow["jobs"]
        self.assertEqual(set(jobs), {"authorize", "capture"})
        self.assertEqual(jobs["capture"]["needs"], "authorize")
        self.assertEqual(jobs["capture"]["concurrency"]["group"], "a1-private-research-single-writer")
        for name, job in jobs.items():
            self.assertIn("vars.A1_MANAGED_OHLCV_ENABLED == 'true'", job["if"])
            worker = next(step for step in job["steps"] if "tools.alpaca_sip_qqq_warmup" in step.get("run", ""))
            self.assertIn(warmup.CONTROL_ENV, worker["env"])
            self.assertNotIn("A1_MANAGED_BENCHMARK_REPAIR_CONTROL", worker["env"])
            self.assertEqual("ALPACA_API_KEY" in worker["env"], name == "capture")
            self.assertEqual("MACRO_DRIVE_CONFIG" in worker["env"], name == "capture")



def load_tests(loader, standard_tests, pattern):
    # Keep the protected program inventory fixed while exercising both A1 extensions.
    import importlib.util
    path = Path(__file__).with_name("alpaca_sip_campaign_smoke.py")
    spec = importlib.util.spec_from_file_location("a1_bridge_registered", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    standard_tests.addTests(loader.loadTestsFromTestCase(module.TwoSessionBridgeTests))
    path = Path(__file__).with_name("a1_managed_close_reconciliation_smoke.py")
    spec = importlib.util.spec_from_file_location("a1_close_reconciliation_registered", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    standard_tests.addTests(loader.loadTestsFromTestCase(module.ManagedCloseTests))
    return standard_tests


if __name__ == "__main__":
    unittest.main()
