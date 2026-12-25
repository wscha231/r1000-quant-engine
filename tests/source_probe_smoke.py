"""Offline checks of the vendor probe (no network). Run: python tests/source_probe_smoke.py"""
import contextlib
import io
import os
import sys
import unittest
import unittest.mock
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "data_system" / "collectors"))
import source_probe as sp  # noqa: E402

DAY = date(2026, 12, 25)
NOW = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)
ENV = {k: f"SECRET{i}" for i, k in enumerate(sp.KEYS.values())}
SEEN = {"FMP_QUOTA_VERIFIED_AT_UTC": "2026-12-25T11:50:00Z"}


def usage(used, limit=20, day="2026-12-25"):
    return 200, {"apiRequests": used, "dailyRateLimit": limit, "apiRequestsDate": day}


def ask(vendor, what):
    return next(a for a in sp.asks(DAY) if a.vendor == vendor and what in a.what)


class Probe(unittest.TestCase):
    def test_answers_are_judged(self):
        a = ask("FMP", "market value")
        rows = [{"date": "2026-12-24", "marketCap": 5}, {"date": "2025-12-22", "marketCap": 4}, {"date": "2020-01-01", "marketCap": None}]
        self.assertEqual(sp.judge(a, 200, rows), {"result": "OK", "rows": 2, "first": "2025-12-22", "last": "2026-12-24"})
        for code, data, want in ((200, [], "EMPTY"), (200, [{"date": "2026-12-24"}], "FIELDS_MISSING"), (200, None, "EMPTY"),
                                 (402, None, "PLAN"), (403, None, "PLAN"), (401, None, "KEY_REJECTED"), (429, None, "RATE_LIMIT"),
                                 (0, None, "NO_ANSWER"), (500, None, "HTTP_500"), (200, {"Error Message": "text"}, "FIELDS_MISSING")):
            self.assertEqual(sp.judge(a, code, data)["result"], want)

    def test_nested_answers(self):
        trends = {"trends": [[{"date": "2027-03-31", "epsTrendCurrent": "1", "epsTrend90daysAgo": "1"}]]}
        self.assertEqual(sp.judge(ask("EODHD", "estimates"), 200, trends)["result"], "OK")
        self.assertEqual(sp.judge(ask("Twelve Data", "fund size"), 200, {"etf": {"summary": {"net_assets": 1, "nav": 2}}})["result"], "OK")
        self.assertEqual(sp.judge(ask("Twelve Data", "fund size"), 200, {"status": "error", "code": 403, "message": "x"})["result"], "PLAN")

    def test_a_refused_key_or_limit_stops_that_vendor_only(self):
        asked = Counter()

        def get(a, key):
            self.assertEqual(key, ENV[sp.KEYS[a.vendor]])
            if a == sp.EODHD_USAGE:
                return usage(0)
            asked[a.vendor] += 1
            return {"FMP": 429, "Finnhub": 401}.get(a.vendor, 403), None
        got = sp.run(ENV | SEEN, NOW, get=get, sleep=lambda s: None)
        self.assertEqual((asked["FMP"], asked["Finnhub"], asked["EODHD"], asked["Twelve Data"]), (1, 1, 3, 3))
        self.assertEqual(len(got), len(sp.asks(DAY)))
        self.assertEqual({r["result"] for r in sp.run(SEEN, NOW, get=None)}, {"NO_KEY"})

    def test_shared_quota_is_checked_before_asking(self):
        def ask_all(env, left):
            asked, left = Counter(), iter(left)

            def get(a, key):
                if a == sp.EODHD_USAGE:
                    return next(left)
                asked[a.vendor] += 1
                return 403, None
            got = sp.run(env, NOW, get=get, sleep=lambda s: None)
            return asked, {r["vendor"]: r["result"] for r in got}
        # FMP: only right after a person looked at the shared quota
        for stamp in ("", "yesterday", "2026-12-25T11:50:00", "2026-12-25T11:44:00Z", "2026-12-25T12:01:00Z"):
            asked, last = ask_all(ENV | {"FMP_QUOTA_VERIFIED_AT_UTC": stamp}, [usage(0)] * 3)
            self.assertEqual((asked["FMP"], last["FMP"]), (0, "QUOTA_NOT_VERIFIED"), stamp)
        self.assertEqual(ask_all(ENV | SEEN, [usage(0)] * 3)[0]["FMP"], 10)
        # EODHD: only while its own counter leaves room for the dearest request, asked again before each
        self.assertEqual(ask_all(ENV, [usage(0), usage("1"), usage(11)])[0]["EODHD"], 2)
        asked, last = ask_all(ENV, [usage(15)] * 3)
        self.assertEqual((asked["EODHD"], last["EODHD"]), (0, "QUOTA_LOW"))
        for bad in ((403, None), (200, {}), usage(True), usage(0, "many"), usage(0, 0), usage(3, day="2026-12-26"), usage(3, day=None)):
            asked, last = ask_all(ENV, [bad] * 3)
            self.assertEqual((asked["EODHD"], last["EODHD"]), (0, "QUOTA_NOT_VERIFIED"), bad)

    def test_quota_rules_agree_with_the_accepted_probe(self):
        sys.path.insert(0, str(ROOT))
        from tools import probe_earnings_estimate_sources as accepted
        for minutes in (-1, 0, 14, 15, 16):
            stamp = (NOW - timedelta(minutes=minutes)).isoformat()
            self.assertEqual(sp.fresh(stamp, NOW), accepted.fresh_quota_stamp(stamp, NOW))
        for _, data in (usage(0), usage("7"), usage(25), usage(4, day="2026-12-20"), usage(0, day=None), usage(2, day="soon"), usage(-1), usage(1.0)):
            try:
                want = accepted.eodhd_daily_lower_bound(data, NOW, NOW)
            except accepted.ProbeBlocked:
                want = None
            self.assertEqual(sp.eodhd_left(200, data, NOW), want, data)

    def test_field_names_match_the_collectors_here(self):
        row = {"data": [{"period": "2027-12-31", "period_type": "ANNUAL", "avg": 1500.0}]}
        self.assertEqual(sp.judge(ask("Finnhub", "revenue estimates"), 200, row)["result"], "OK")

    def test_no_key_value_or_vendor_text_is_printed(self):
        class Opener:
            def open(self, req, timeout):
                if "finnhub" in req.full_url:
                    raise HTTPError(req.full_url, 500, "vendor text", {}, io.BytesIO(b"vendor text"))
                if "eodhd" in req.full_url:
                    raise OSError(req.full_url)
                r = unittest.mock.MagicMock(status=200)
                r.__enter__.return_value = r
                r.read.return_value = b'[{"date": "2026-12-24", "marketCap": 987654321, "note": "vendor text"}]'
                return r
        text = io.StringIO()
        with unittest.mock.patch.object(sp, "build_opener", return_value=Opener()), unittest.mock.patch.object(sp.time, "sleep"), \
                unittest.mock.patch.dict(os.environ, ENV | {"GITHUB_STEP_SUMMARY": "", "FMP_QUOTA_VERIFIED_AT_UTC": datetime.now(timezone.utc).isoformat()}), contextlib.redirect_stdout(text), \
                contextlib.redirect_stderr(text):
            self.assertEqual(sp.main(), 0)
        for secret in (*ENV.values(), "987654321", "vendor text", "http"):
            self.assertNotIn(secret, text.getvalue())
        self.assertIn("| FMP | CIBR: daily market value, history | OK | 1 | 2026-12-24 | 2026-12-24 |", text.getvalue())

    def test_only_reviewed_code_on_master_sees_the_keys(self):
        text = (ROOT / ".github" / "workflows" / "data_source_probe.yml").read_text(encoding="utf-8")
        self.assertIn("if: github.ref == 'refs/heads/master'", text)
        self.assertNotIn("pull_request", text)
        self.assertEqual({k for k in sp.KEYS.values() if f"secrets.{k} " not in text}, set())


if __name__ == "__main__":
    unittest.main()
