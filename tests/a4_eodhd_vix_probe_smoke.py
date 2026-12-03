"""Offline regressions for the bounded VIX source check and dispatch isolation."""
from datetime import datetime
import json
from pathlib import Path
import unittest

import requests
import yaml

from tools import a4_eodhd_vix_probe as vix


SESSION = "2026-11-27"  # NYSE early close at 18:00 UTC
SECRET = "simulated-token"


class Response:
    def __init__(self, body, status=200):
        self.body = json.dumps(body).encode()
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"credential-bearing example {SECRET}")

    def iter_content(self, chunk_size):
        yield self.body

    def close(self):
        pass


class Transport:
    def __init__(self, response, used="2"):
        self.responses = iter([Response({"apiRequests": used, "dailyRateLimit": "20",
                                        "apiRequestsDate": SESSION}), response])
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response


class VixSourceProbeTests(unittest.TestCase):
    def replay(self, response, *, used="2", at="2026-11-27T18:33:00+00:00", reference="22.34",
               session=SESSION):
        client = Transport(response, used)
        report = vix.probe(session, SECRET, reference, transport=client, now=lambda: datetime.fromisoformat(at))
        self.assertNotIn(SECRET, json.dumps(report))
        return report, client.calls

    def test_eventual_match_is_distinct_from_cutoff(self):
        report, calls = self.replay(Response([{"date": SESSION, "close": 22.34}]))
        self.assertEqual(report["status"], "OBSERVED_AFTER_CUTOFF")
        self.assertEqual(report["decision_cutoff_utc"], "2026-11-27T18:15:00+00:00")
        self.assertTrue(report["reference_close_matches"])
        self.assertFalse(report["received_by_cutoff"])
        self.assertNotIn("22.34", json.dumps(report))
        self.assertFalse(report["source_admission"])
        self.assertEqual([c[0] for c in calls], ["https://eodhd.com/api/user", vix.ENDPOINT])
        self.assertTrue(all(c[1]["allow_redirects"] is False for c in calls))
        self.assertEqual(calls[1][1]["params"]["from"], calls[1][1]["params"]["to"])

    def test_existing_cutoff_does_not_make_earlier_snapshot_final(self):
        report, _ = self.replay(Response([{"date": SESSION, "close": 22.34}]),
                                at="2026-11-27T18:12:00+00:00")
        self.assertEqual(report["status"], "CLOSE_FINALITY_UNVERIFIED")
        self.assertTrue(report["queried_before_vix_close"])

    def test_denial_missing_wrong_session_mismatch_and_transport_are_distinct(self):
        cases = [
            (Response({}, 403), "VIX_ACCESS_DENIED"),
            (Response({}, 429), "PROVIDER_RATE_LIMIT"),
            (Response([], 200), "SESSION_CLOSE_UNAVAILABLE"),
            (Response([{"date": "2026-11-26", "close": 22.34}]), "VIX_SESSION_MISMATCH"),
            (Response([{"date": SESSION, "close": 22.35}]), "REFERENCE_CLOSE_MISMATCH"),
            (requests.ConnectionError(SECRET), "VIX_REQUEST_OR_RESPONSE_FAILED"),
        ]
        for response, status in cases:
            with self.subTest(status=status):
                report, calls = self.replay(response)
                self.assertEqual(report["status"], status)
                self.assertEqual(len(calls), 2)

    def test_no_data_request_when_quota_or_session_fails(self):
        report, calls = self.replay(Response([]), used="20")
        self.assertEqual(report["status"], "EODHD_QUOTA_UNAVAILABLE")
        self.assertEqual(len(calls), 1)
        report, calls = self.replay(Response([]), session="2026-11-26")
        self.assertEqual(report["status"], "RECENT_COMPLETED_XNYS_SESSION_REQUIRED")
        self.assertEqual(calls, [])

    def test_probe_does_not_share_an_execution_with_the_daily_writers(self):
        path = Path(__file__).resolve().parents[1] / ".github/workflows/daily_crisis_monitor.yml"
        workflow = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        jobs = workflow["jobs"]
        probe = jobs["vix_source_probe"]
        self.assertIn("workflow_dispatch", probe["if"])
        self.assertIn('test "$GITHUB_SHA" = "$EXPECTED_HEAD"', probe["steps"][0]["run"])
        self.assertIn('test "$GITHUB_REF" = "refs/heads/$DEFAULT_BRANCH"', probe["steps"][0]["run"])
        self.assertIn('test "$GITHUB_RUN_ATTEMPT" = 1', probe["steps"][0]["run"])
        self.assertEqual(probe["concurrency"]["group"], "earnings-estimates-daily-durable-archive")
        self.assertNotIn("RCLONE", str(probe))
        for name in ("monitor", "ohlc_forward_capture", "a1_price_research"):
            self.assertIn("!inputs.vix_probe_session", jobs[name]["if"])
            self.assertIn("!inputs.vix_probe_reference_close", jobs[name]["if"])
            self.assertIn("!inputs.expected_vix_probe_head", jobs[name]["if"])
