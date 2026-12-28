"""Offline checks of the private watch list's prices (no network). Run: python tests/watch_prices_smoke.py"""
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "data_system" / "collectors"))
import alpaca_watch as watch  # noqa: E402

NAMES = ["AAA", "BBB.C"]
KEYS = {"ALPACA_API_KEY": "k", "ALPACA_API_SECRET": "s"}


def at(text):
    return pd.Timestamp(text, tz="America/New_York").tz_convert("UTC")


class Reply:
    def __init__(self, body):
        self.body = body

    def json(self):
        return self.body


class Alpaca:
    """Answers like the vendor: one name a page, bars stamped at midnight New York."""
    def __init__(self, drop=(), action_pages=2, endless=False):
        self.drop, self.action_pages, self.endless, self.asked = drop, action_pages, endless, []

    def __call__(self, session, url, *, params, **_):
        self.asked.append((url, params))
        n = int(params.get("page_token", 0))
        if url == watch.ACTIONS:
            self.last = n + 1 >= self.action_pages
            body = {"corporate_actions": {"cash_dividends": [{"id": str(n), "symbol": "AAA", "rate": 0.5, "ex_date": "2027-01-04",
                                                              "process_date": "2027-02-01"}]}}
        else:
            self.last = n + 1 >= len(NAMES)
            days = pd.bdate_range(params["start"][:10], params["end"][:10])
            body = {"bars": {NAMES[n]: [{"t": at(f"{d:%Y-%m-%d}").strftime("%Y-%m-%dT%H:%M:%SZ"), "o": 1, "h": 2, "l": 1, "c": 1.5 + i, "v": 9,
                                         "vw": 1.4} for i, d in enumerate(days) if (NAMES[n], f"{d:%Y-%m-%d}") not in self.drop]}}
        token = "0" if self.endless else None if self.last else str(n + 1)
        return Reply(body | {"next_page_token": token})


class Watch(unittest.TestCase):
    def setUp(self):
        for p in (unittest.mock.patch.object(watch, "CALENDAR", lambda a, b: pd.Series(0, index=pd.bdate_range(a, b))),
                  unittest.mock.patch.dict(os.environ, KEYS)):
            p.start()
            self.addCleanup(p.stop)
        self.out = Path(tempfile.mkdtemp())

    def run_at(self, now, vendor=None, have="", names=NAMES, last="2027-06-30"):
        d = Path(tempfile.mkdtemp())
        (d / "request.json").write_text(json.dumps({"symbols": names, "first": "2026-12-28", "last": last}))
        (d / "have.txt").write_text(have)
        text = io.StringIO()
        with unittest.mock.patch.object(watch, "get_with_retry", vendor or Alpaca()), contextlib.redirect_stdout(text):
            code = watch.main(["--request", str(d / "request.json"), "--out", str(self.out), "--have", str(d / "have.txt")], now=at(now))
        return code, sorted(f.name for f in self.out.glob("*")), text.getvalue()

    def test_a_session_waits_until_extended_trading_is_over(self):
        self.assertEqual(self.run_at("2026-12-27 12:00")[:2], (0, []))
        self.assertEqual(self.run_at("2026-12-28 18:10")[:2], (0, []))
        self.assertEqual(self.run_at("2026-12-29 00:10")[:2], (0, ["watch_2026-12-28.json"]))

    def test_the_file_holds_every_session_and_all_pages(self):
        vendor = Alpaca()
        code, files, text = self.run_at("2026-12-31 00:10", vendor)
        self.assertEqual((code, files), (0, ["watch_2026-12-30.json"]))
        doc = json.loads((self.out / files[0]).read_text())
        for s in NAMES:
            self.assertEqual([(b["timestamp"], b["close"]) for b in doc["bars"][s]], [("2026-12-28", 1.5), ("2026-12-29", 2.5), ("2026-12-30", 3.5)])
            self.assertNotIn(s, text)
        self.assertEqual([x["id"] for x in doc["announcements"]["cash_dividends"]], ["0", "1"])
        self.assertEqual({k: doc["request"][k] for k in ("feed", "timeframe", "adjustment")}, {"feed": "sip", "timeframe": "1Day", "adjustment": "raw"})
        self.assertEqual({(u, p["start"][:10], p["end"][:10]) for u, p in vendor.asked},
                         {(watch.BARS, "2026-12-28", "2026-12-30"), (watch.ACTIONS, "2026-12-21", "2027-03-30")})

    def test_a_stored_session_is_not_fetched_again_and_the_watch_ends(self):
        vendor = Alpaca()
        self.assertEqual(self.run_at("2026-12-30 23:00", vendor, have="qqq100.jsonl\nwatch/watch_2026-12-30.json")[:2], (0, []))
        self.assertEqual(self.run_at("2027-03-01 23:00", vendor, have="watch/watch_2026-12-31.json", last="2026-12-31")[:2], (0, []))
        self.assertEqual(vendor.asked, [])

    def test_nothing_is_stored_unless_everything_is_there(self):
        for vendor in (Alpaca(drop={("AAA", "2026-12-29")}), Alpaca(endless=True), unittest.mock.Mock(side_effect=RuntimeError("symbols=AAA"))):
            code, files, text = self.run_at("2026-12-30 23:00", vendor)
            self.assertEqual((code, files), (1, []))
            self.assertIn("::error::", text)
            self.assertNotIn("AAA", text)
        with unittest.mock.patch.dict(os.environ, {"ALPACA_API_KEY": ""}):
            self.assertEqual(self.run_at("2026-12-30 23:00")[:2], (1, []))

    def test_a_broken_request_is_refused(self):
        for names in ([], ["AAA", "AAA"], ["AAA&feed=iex"], ["aaa"]):
            self.assertEqual(self.run_at("2026-12-30 23:00", names=names)[:2], (1, []))


class Workflow(unittest.TestCase):
    TEXT = (ROOT / ".github" / "workflows" / "core_paper_daily.yml").read_text(encoding="utf-8")

    def test_it_runs_after_the_accounts_and_cannot_replace_a_file(self):
        steps = {re.match(r"(.*)", s)[1]: s for s in self.TEXT.split("      - name: ")[1:]}
        names, mine = list(steps), "Store prices of the private watch list"
        self.assertIn("continue-on-error: true", steps[mine])
        self.assertLess(names.index("Record the watched account of stocks chosen by reading"), names.index(mine))
        self.assertIn("steps.watch.outcome == 'failure'", steps["Fail if a watched account failed"])
        self.assertIn("python tests/watch_prices_smoke.py", steps["Check the engine on synthetic prices"])
        self.assertEqual(re.findall(r"rclone (?!copyto).*", steps[mine]), ['rclone copy --immutable "$RUNNER_TEMP/watch" "$CORE/watch"'])
        self.assertEqual(re.findall(r'rclone copyto "[^"]*" "([^"]*)"', steps[mine]), ["$RUNNER_TEMP/watch_request.json"])


if __name__ == "__main__":
    unittest.main()
