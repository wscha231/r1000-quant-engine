"""Offline tests of the existing daily Paper receipt. No credentials or market calls."""
import contextlib
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import clean_v2_paper_monitor as watch

DAY = "2026-12-24"
NOW = datetime(2026, 12, 25, 2, tzinfo=timezone.utc)


def snapshot(d):
    return {a: {"session": d, "held": ["X"]} for a in watch.ACCOUNTS}


def feed(through=DAY, **extra):
    events = {"1": dict(source_symbol="X", action_type="spin_offs", ex_date="2026-12-28"),
              "2": dict(acquiree_symbol="X", action_type="stock_and_cash_mergers", effective_date=DAY),
              "3": dict(old_symbol="Z", new_symbol="X", action_type="name_changes"),
              "4": dict(symbol="OTHER", action_type="forward_splits")}
    rows = {k: dict(**r, id=k, process_date=through, asof_return_eligible=False) for k, r in events.items()}
    data = dict(source="alpaca_actions", use="retrospective_reference_only", records=rows,
                through=through, retrieved_at=NOW.isoformat())
    data["from"] = "2026-12-17"
    data.update(extra)
    raw = json.dumps(data).encode()
    sha = hashlib.sha256(raw).hexdigest()
    name = f"2026-12-17_{through}_123-1_{sha}_" + "a" * 32 + ".json"
    files = {name: raw, name + ".ok": ("alpaca_actions/" + name).encode()}

    def read(cmd, *args):
        if cmd == "lsjson":
            return json.dumps([dict(Name=k, Size=len(v)) for k, v in files.items()]).encode()
        if cmd != "cat":
            raise AssertionError(cmd)
        return files[args[-1].rsplit("/", 1)[1]]
    return files, read


class TestDailyReceipt(unittest.TestCase):
    def test_successful_save_without_new_session_is_late(self):
        st = snapshot("2026-12-23")
        result = watch.compare(st, st, DAY, DAY, None)
        self.assertEqual(result["reasons"], ["NO_PROGRESS"])
        self.assertEqual(watch.receipt_status("success", result), "session_behind")
        for label in ("failure", "computed_not_saved", "ledger_saved_store_not_saved"):
            self.assertEqual(watch.receipt_status(label, result), label)

    def test_partial_and_mixed_progress(self):
        after = snapshot(DAY)
        after["main"]["session"] = "2026-12-23"
        r = watch.compare(snapshot("2026-12-22"), after, DAY, DAY, None)
        self.assertIn("PARTIAL_PROGRESS", r["reasons"])
        self.assertFalse(r["current"])
        after.pop("conc_x80")
        self.assertIn("MISSING_ACCOUNT", watch.compare({}, after, DAY, DAY, None)["reasons"])

    def test_spy_and_coverage_are_separate(self):
        st = snapshot("2026-12-23")
        r = watch.compare(st, st, DAY, "2026-12-23", dict(stored_spy="2026-12-23"))
        self.assertEqual(watch.receipt_status("nothing_new", r), "session_behind")
        self.assertIn("SPY_PROBE_BEHIND", r["reasons"])
        self.assertIn("STORED_SPY_BEHIND", r["reasons"])
        for count in (94, 95):
            r = watch.compare(st, st, DAY, DAY, dict(stored_spy=DAY, rows={DAY: [count, 100]}))
            self.assertEqual("COVERAGE_BELOW_95" in r["reasons"], count < 95)

    def test_no_new_and_conflict(self):
        st = snapshot(DAY)
        self.assertEqual(watch.receipt_status("nothing_new", watch.compare(st, st, DAY, DAY, None)),
                         "nothing_new")
        self.assertEqual(watch.receipt_status("success", None), "monitor_unavailable")
        r = watch.compare(st, snapshot("2026-12-23"), DAY, DAY, None)
        self.assertEqual(watch.receipt_status("success", r), "session_conflict")

    def test_verified_action_rows_are_only_candidates(self):
        _, read = feed()
        r = watch.action_watch(read, NOW, {"X"}, DAY, DAY)
        self.assertEqual(r["usage"], "review_only")
        self.assertEqual(len(r["candidates"]), 3)
        self.assertEqual(r["candidates"][0]["event_date"], "2026-12-28")
        self.assertIsNone(r["candidates"][2]["event_date"])

    def test_invalid_binding_never_means_empty(self):
        for bad in ("marker", "hash", "absent", "future"):
            files, read = feed(retrieved_at="2026-12-26T06:00:00Z" if bad == "future" else NOW.isoformat())
            name = next(iter(files))
            if bad == "marker":
                files[name + ".ok"] = b"z" * len(files[name + ".ok"])
            elif bad == "hash":
                files[name] = files[name][:-1] + b"!"
            elif bad == "absent":
                files.pop(name + ".ok")
            with self.assertRaises(ValueError):
                watch.lifecycle(read, NOW)

    def test_lagged_window(self):
        _, read = feed("2026-12-23")
        r = watch.action_watch(read, NOW, {"OTHER"}, "2026-12-01", DAY)
        self.assertEqual(r["gaps"], ["FEED_BEHIND", "WINDOW_GAP"])

    def test_price_channel_survives_missing_actions_and_no_symbols_in_log(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            st = snapshot("2026-12-23")
            for a in st:
                st[a]["held"] = ["PRIVATE"]
                (root / a).mkdir()
                (root / a / "state.json").write_text(json.dumps(
                    dict(account=a, shares={"PRIVATE": 1}, last_session=DAY)))
            (root / "paper_open.json").write_text(json.dumps(dict(accounts=st, target=DAY)))
            f = pd.DataFrame({"Stock Splits": [0, 2, 4], "Dividends": [1, 0, 1]},
                             index=pd.to_datetime(["2026-12-23", DAY, "2026-12-28"]))
            with patch.object(pd, "read_parquet", return_value=f):
                r = watch.observe(root, root, NOW, DAY, lambda *_: b"[]", root)
            self.assertIsNone(r["actions"]["candidates"])
            self.assertEqual(len(r["prices"]["candidates"]), 2)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                watch.annotate({"status": "success"}, r)
            self.assertIn("ACTION_REVIEW", output.getvalue())
            self.assertNotIn("PRIVATE", output.getvalue())

    def test_rollback_to_target_cannot_be_current(self):
        r = watch.compare(snapshot("2026-12-28"), snapshot(DAY), DAY, DAY, None)
        self.assertFalse(r["current"])
        for original in ("success", "nothing_new"):
            self.assertEqual(watch.receipt_status(original, r), "session_conflict")
        self.assertEqual(watch.receipt_status("computed_not_saved", r), "computed_not_saved")

    def test_missing_interior_session_and_holiday(self):
        with tempfile.TemporaryDirectory() as d:
            f = pd.DataFrame({"Stock Splits": [0, 0, 2], "Dividends": [0, 0, 0]},
                             index=pd.to_datetime(["2026-12-21", "2026-12-23", DAY]))
            with patch.object(pd, "read_parquet", return_value=f):
                r = watch.price_events(Path(d), {"X"}, "2026-12-21", DAY)
            self.assertEqual((r["status"], r["incomplete"]), ("PARTIAL", 1))
            self.assertEqual(len(r["candidates"]), 1)
            f.index = pd.to_datetime(["2026-12-23", DAY, "2026-12-28"])
            with patch.object(pd, "read_parquet", return_value=f):
                r = watch.price_events(Path(d), {"X"}, DAY, "2026-12-28")
            self.assertEqual((r["status"], r["incomplete"]), ("OBSERVED", 0))

    def test_unrestored_prices_are_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            r = watch.compare(snapshot(DAY), snapshot(DAY), DAY, DAY, None)
            r["actions"] = {"gaps": [], "candidates": []}
            r["prices"] = watch.price_events(Path(d) / "absent", {"X"}, DAY, DAY)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                watch.annotate({"status": "nothing_new"}, r)
            self.assertIn("price_events=unknown", output.getvalue())
            self.assertNotIn("price_events=0", output.getvalue())

    def test_daily_wiring(self):
        w = (ROOT / ".github/workflows/clean_v2_paper_daily.yml").read_text()
        self.assertLess(w.index("monitor.py open"), w.index("Advance the paper accounts"))
        self.assertLess(w.index("monitor.py close"), w.index('rclone copyto "$RUNNER_TEMP/LAST_RUN.json"'))
        self.assertIn("CLEAN_V2_COVERAGE", w)


if __name__ == "__main__":
    unittest.main()
