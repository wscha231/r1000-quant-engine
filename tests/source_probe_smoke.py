"""Offline checks of the vendor probe (no network). Run: python tests/source_probe_smoke.py"""
import contextlib
import io
import os
import sys
import unittest
import unittest.mock
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "data_system" / "collectors"))
import source_probe as sp  # noqa: E402

DAY = date(2026, 12, 25)
ENV = {k: f"SECRET{i}" for i, k in enumerate(sp.KEYS.values())}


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
            asked[a.vendor] += 1
            self.assertEqual(key, ENV[sp.KEYS[a.vendor]])
            return {"FMP": 429, "Finnhub": 401}.get(a.vendor, 403), None
        got = sp.run(ENV, DAY, get=get, sleep=lambda s: None)
        self.assertEqual((asked["FMP"], asked["Finnhub"], asked["EODHD"], asked["Twelve Data"]), (1, 1, 3, 3))
        self.assertEqual(len(got), len(sp.asks(DAY)))
        self.assertEqual({r["result"] for r in sp.run({}, DAY, get=None)}, {"NO_KEY"})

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
                unittest.mock.patch.dict(os.environ, ENV | {"GITHUB_STEP_SUMMARY": ""}), contextlib.redirect_stdout(text), \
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
