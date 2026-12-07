"""Bounded SEC metadata tests, using synthetic retained JSON and no providers."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import run_sec_submissions_collector as collector
from tools import prepare_sec_event_index as adapter


def filing(*, accepted="2026-12-05T21:37:19.123Z", form="8-K", item="2.02", accession="0000000001-26-000001"):
    return {"form": [form], "accessionNumber": [accession], "primaryDocument": ["report.htm"],
            "acceptanceDateTime": [accepted], "filingDate": ["2026-12-05"], "reportDate": ["2026-12-04"], "items": [item]}


class SECEventPreparationTests(unittest.TestCase):
    def test_strict_clock_and_exact_item_tokens_across_both_shapes(self):
        for nested in (True, False):
            for raw, exact in (("2026-12-05T21:37:19.123Z", True), ("2026-12-05T16:37:19.123-05:00", True),
                               ("2026-12-05", False), ("2026-12-05T21:37:19", False),
                               ("2026-12-05T21:37:19-00:00", False), ("2026-12-05T21:37:19+00:99", False)):
                flat = filing(accepted=raw)
                payload = {"filings": {"recent": flat}} if nested else flat
                row = collector.filings_from_submissions("ONE", "1", payload).iloc[0]
                self.assertEqual(row["acceptance_clock_status"] == "EXACT_AWARE", exact)
                self.assertEqual(bool(row["item_2_02_reported_results"]), exact)
                self.assertEqual(row["acceptance_original"], raw)
                if exact:
                    self.assertEqual(row["sec_acceptance_at_exact"], "2026-12-05T21:37:19.123000+00:00")
                self.assertFalse(row["earnings_announcement_time_verified"])
                self.assertFalse(row["fiscal_period_verified"])
        for form, item, expected in (("8-K/A", "9.01; 2.02", True), ("8-K", "12.02", False),
                                     ("8-K", "2.020", False), ("6-K", "2.02", False), ("13F-HR", "2.02", False)):
            row = collector.filings_from_submissions("ONE", "1", filing(form=form, item=item)).iloc[0]
            self.assertEqual(bool(row["item_2_02_reported_results"]), expected)

    def test_absent_null_empty_items_and_malformed_arrays(self):
        for status, flat in (("ABSENT", {k:v for k,v in filing(form="13F-HR").items() if k != "items"}),
                             ("NULL", filing(item=None)), ("EMPTY", filing(item=" "))):
            row = collector.filings_from_submissions("ONE", "1", flat).iloc[0]
            self.assertEqual(row["items_status"], status)
            self.assertFalse(row["item_2_02_reported_results"])
        for values in ([], "2.02", [4], ["2.02", "9.01"]):
            with self.subTest(values=values), self.assertRaisesRegex(ValueError, "items"):
                collector.filings_from_submissions("ONE", "1", {"filings": {"recent": dict(filing(), items=values)}})
        empty = collector.filings_from_submissions("ONE", "1", {})
        self.assertEqual(list(empty.columns), collector.FILING_COLUMNS)

    def fixture(self, root):
        raw = root / "raw"; (raw / "submissions").mkdir(parents=True)
        current = raw / "submissions/CIK0000000001.json"
        names = [f"CIK0000000001-submissions-{n:03d}.json" for n in (1, 2)]
        current.write_text(json.dumps({"cik": 1, "filings": {"recent": filing(), "files": [{"name": name} for name in names]}}))
        for index, name in enumerate(names):
            (raw / "submissions" / name).write_text(json.dumps(filing(accepted="2026-11-05T21:30:00Z",
                                                                   accession=f"0000000001-26-00000{index + 2}")))
        args = dict(raw_dir=raw, output_dir=root / "out", ciks=["ONE:1"], history_start="2026-01-01",
                    history_end="2026-12-05", decision_time_utc="2026-12-06T01:00:00Z", max_ciks=1,
                    max_submission_files=1, include_older_submissions=True)
        return args, current, names

    def test_real_retained_json_bounded_readback_no_http_and_no_freshness_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); args, current, names = self.fixture(root)
            inventory = {p.name: p.read_bytes() for p in args["raw_dir"].rglob("*.json")}
            with patch.object(collector, "sec_get_json", side_effect=AssertionError("offline")) as fetch, \
                 patch.object(collector.requests, "get", side_effect=AssertionError("offline")) as http:
                result = adapter.prepare(**args)
            fetch.assert_not_called(); http.assert_not_called()
            self.assertEqual(result["selected_event_rows"], 2)
            self.assertEqual(result["item_2_02_metadata_rows"], 2)
            self.assertEqual(result["archive_scope"][0]["excluded_by_bound_or_mode"], 1)
            self.assertFalse(result["full_historical_coverage_verified"])
            self.assertFalse(result["current_eligible"])
            self.assertEqual(result["runtime_consumer_ack"], "NOT_VERIFIED")
            self.assertTrue(all(c["checked_at"] is None and c["status"] == "CACHED_NOT_CHECKED" for c in result["source_checks"]))
            self.assertEqual(inventory, {p.name: p.read_bytes() for p in args["raw_dir"].rglob("*.json")})
            summary = json.loads((args["output_dir"] / "sec_filings_index_summary.json").read_bytes())
            self.assertIsNone(summary["last_successful_source_check"])
            self.assertFalse(summary["source_coverage"]["complete"])
            rows = pd.read_parquet(args["output_dir"] / "sec_filings_index.parquet")
            self.assertEqual(len(rows), 2)
            self.assertEqual(set(rows["items_status"]), {"PRESENT"})
            (args["output_dir"] / "sec_filings_index.csv").write_text("changed")
            with self.assertRaisesRegex(ValueError, "prepared_hash"):
                adapter.verify_output(args["output_dir"])

    def test_missing_corrupt_or_identity_conflicting_cache_never_fetches_or_publishes(self):
        for mode in ("missing", "corrupt", "identity", "bad_archive_name"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp); args, current, names = self.fixture(root)
                if mode == "missing": (args["raw_dir"] / "submissions" / names[0]).unlink()
                if mode == "corrupt": current.write_text("{")
                if mode == "identity":
                    payload=json.loads(current.read_bytes());payload["cik"]=2;current.write_text(json.dumps(payload))
                if mode == "bad_archive_name":
                    payload=json.loads(current.read_bytes());payload["filings"]["files"][0]["name"]="../foreign.json";current.write_text(json.dumps(payload))
                with patch.object(collector, "sec_get_json") as fetch, self.assertRaises(ValueError):
                    adapter.prepare(**args)
                fetch.assert_not_called()
                self.assertFalse(args["output_dir"].exists())

    def test_duplicate_accession_conflict_refuses_identical_duplicate_dedupes(self):
        for conflict in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp); args, current, names=self.fixture(root)
                archive = filing(item="9.01" if conflict else "2.02")
                (args["raw_dir"] / "submissions" / names[0]).write_text(json.dumps(archive))
                if conflict:
                    with self.assertRaisesRegex(ValueError, "conflicting_cached_accession"):
                        adapter.prepare(**args)
                    self.assertFalse(args["output_dir"].exists())
                else:
                    self.assertEqual(adapter.prepare(**args)["selected_event_rows"], 1)

    def test_other_form_cannot_hide_an_event_accession_conflict(self):
        for recent_form, archive_form in (("8-K", "10-Q"), ("10-Q", "8-K")):
            with self.subTest(recent_form=recent_form), tempfile.TemporaryDirectory() as tmp:
                args, current, names = self.fixture(Path(tmp))
                payload = json.loads(current.read_bytes())
                payload["filings"]["recent"] = filing(form=recent_form)
                current.write_text(json.dumps(payload))
                archive = args["raw_dir"] / "submissions" / names[0]
                archive.write_text(json.dumps(filing(form=archive_form)))
                with self.assertRaisesRegex(ValueError, "conflicting_cached_accession"):
                    adapter.prepare(**args)
                self.assertFalse(args["output_dir"].exists())

        with tempfile.TemporaryDirectory() as tmp:
            args, _, names = self.fixture(Path(tmp))
            archive = args["raw_dir"] / "submissions" / names[0]
            archive.write_text(json.dumps(filing(form="10-Q", accession="0000000001-26-000002")))
            result = adapter.prepare(**args)
            self.assertEqual(result["input_event_rows"], 1)
            self.assertEqual(result["selected_event_rows"], 1)

    def test_scope_and_paths_refuse_before_any_output_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); args, current, names=self.fixture(root)
            for changes in ({"max_ciks": 0}, {"max_submission_files": 0}, {"ciks": []}, {"ciks": ["ONE:1", "TWO:2"]},
                            {"ciks": ["bad"]}, {"history_end": "2099-01-01"}, {"output_dir": ROOT / "data_pit/sec"},
                            {"output_dir": args["raw_dir"] / "out"}):
                with self.subTest(changes=changes), patch.object(collector, "atomic_json") as write, self.assertRaises(ValueError):
                    adapter.prepare(**{**args, **changes})
                write.assert_not_called()
            linked = root / "linked"; linked.symlink_to(args["raw_dir"], target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "symlink_path"):
                adapter.prepare(**{**args, "raw_dir": linked})

    def test_source_mutation_during_write_refuses_final_publication(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); args, current, names=self.fixture(root)
            original = collector.write_outputs
            def mutate(*pos, **kw):
                result=original(*pos, **kw); current.write_text("{}");return result
            with patch.object(collector, "write_outputs", side_effect=mutate), self.assertRaisesRegex(ValueError, "cached_source_changed"):
                adapter.prepare(**args)
            self.assertFalse(args["output_dir"].exists())


def run_smoke():
    result=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(SECEventPreparationTests))
    if not result.wasSuccessful():
        raise AssertionError("SEC cached event preparation regression failed")


if __name__ == "__main__":
    run_smoke()
