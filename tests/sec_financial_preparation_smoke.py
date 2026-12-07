"""Isolated SEC preparation against real synthetic ZIPs and engine readers."""
from __future__ import annotations

from datetime import timedelta
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import prepare_sec_financial_caches as prep


def companyfacts(path):
    with zipfile.ZipFile(path, "w") as archive:
        for index in range(1, 1001):
            archive.writestr(f"CIK{index:010d}.json", json.dumps({"cik": index,
                "facts": {"us-gaap": {"Assets": {"units": {"USD": [{"val": 10, "end": "2026-09-30"}]}}}}}))


def fsds_bytes(*, accepted="2026-08-04 16:37:19.123", columns=True, orphan=False, form="10-Q/A", value="10", qtrs="0", cik="1"):
    result = io.BytesIO()
    with zipfile.ZipFile(result, "w") as archive:
        header = "adsh\tcik\tperiod\tfy\tfp\taccepted\tform\tname\n" if columns else "wrong\n"
        archive.writestr("sub.txt", header + f"0000000001-26-000001\t{cik}\t20260630\t2026\tQ2\t{accepted}\t{form}\tSynthetic\n")
        adsh = "0000000001-26-000002" if orphan else "0000000001-26-000001"
        archive.writestr("num.txt", "adsh\ttag\tddate\tqtrs\tuom\tvalue\n" +
                        f"{adsh}\tAssets\t20260630\t{qtrs}\tUSD\t{value}\n")
    return result.getvalue()


class FinancialPreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.now = prep.clock("2026-12-06T01:00:00Z")
        self.source = self.root / "companyfacts.zip"
        companyfacts(self.source)
        self.floor = patch.object(prep.bulk, "MIN_VALID_BYTES", 1024)
        self.floor.start()
        self.addCleanup(self.floor.stop)

    def receipt(self, *, age=1):
        return {"schema": "sec-financial-source-receipt-v1", "object_id": prep.CF_OBJECT,
                "source_url": prep.bulk.SEC_BULK_URL, **prep.archive_identity(self.source),
                "downloaded_at": (self.now - timedelta(days=age)).isoformat(),
                "validated_at": self.now.isoformat()}

    def test_verified_hash_clock_due_and_mtime_is_not_collection(self):
        identity = prep.inspect_companyfacts(self.source)
        check = lambda receipt: prep.freshness(identity, receipt, self.now, object_id=prep.CF_OBJECT,
                                               source_url=prep.bulk.SEC_BULK_URL, max_age_days=7)
        self.assertEqual(check(None)["status"], "DUE_UNVERIFIED")
        self.assertEqual(check(self.receipt(age=6.99))["status"], "SKIP_FRESH")
        self.assertEqual(check(self.receipt(age=7))["status"], "DUE")
        for receipt in (dict(self.receipt(), sha256="0"*64), self.receipt(age=-1),
                        dict(self.receipt(), object_id="other"), dict(self.receipt(), downloaded_at="2026-12-05"), []):
            with self.subTest(receipt=receipt), self.assertRaises(ValueError):
                check(receipt)

    def test_actual_engine_binding_from_nondefault_canonical_path_no_http(self):
        import r1000_pipeline as engine
        before = prep.archive_identity(self.source)
        receipt = self.root / "source_receipt.json"
        receipt.write_bytes(prep.encoded(self.receipt()))
        with patch.object(prep.bulk.urllib.request, "urlopen", side_effect=AssertionError("offline only")) as sec, \
             patch.object(engine, "http_get", side_effect=AssertionError("offline only")) as http:
            result = prep.prepare(kind="companyfacts", output_dir=self.root / "prepared", source=self.source,
                source_receipt=receipt, ciks=["0000000001", "0000001000"], now_utc=self.now.isoformat())
        sec.assert_not_called(); http.assert_not_called()
        self.assertEqual(result["binding"]["bound_cik_count"], 2)
        self.assertFalse(result["binding"]["fallback_used"])
        self.assertEqual(result["freshness"]["status"], "SKIP_FRESH")
        self.assertEqual(result["engine_binding_proposal"]["sec_companyfacts_bulk_path"],
                         str(self.root / "prepared" / prep.CF_PATH))
        self.assertEqual(prep.archive_identity(self.source), before)
        self.assertFalse(result["historical_pit_certified"])
        self.assertFalse(result["canonical_cache_updated"])
        self.assertEqual(result["runtime_consumer_ack"], "NOT_VERIFIED")
        old = (self.root / "prepared/preparation.json").read_bytes()
        with self.assertRaisesRegex(ValueError, "output_generation_already_exists"):
            prep.prepare(kind="companyfacts", output_dir=self.root / "prepared", source=self.source, ciks=["0000000001"])
        self.assertEqual((self.root / "prepared/preparation.json").read_bytes(), old)

    def test_submitted_null_receipt_cannot_be_treated_as_omitted(self):
        receipt = self.root / "null_receipt.json"
        receipt.write_bytes(b"null")
        fsds = self.root / "2026q3.zip"
        fsds.write_bytes(fsds_bytes())

        for kind, args in (
            ("companyfacts", {"source": self.source, "ciks": ["0000000001"]}),
            ("fsds", {"source": fsds, "year": 2026, "quarter": 3}),
        ):
            with self.subTest(kind=kind):
                output = self.root / kind
                params = dict(kind=kind, output_dir=output, now_utc=self.now.isoformat(), **args)
                with self.assertRaisesRegex(ValueError, "source_receipt_object_required"):
                    prep.prepare(**params, source_receipt=receipt)
                self.assertFalse(output.exists())

                result = prep.prepare(**params)
                self.assertEqual(result["freshness"]["status"], "DUE_UNVERIFIED")
                result["source_receipt_identity"] = prep.archive_identity(receipt)
                (output / "preparation.json").write_bytes(prep.encoded(result))
                with self.assertRaisesRegex(ValueError, "preparation_receipt_scope"):
                    prep.verify_prepared(output)

    def test_missing_cik_no_fallback_and_invalid_archive_do_not_publish(self):
        with self.assertRaisesRegex(ValueError, "requested_ciks_missing"):
            prep.prepare(kind="companyfacts", output_dir=self.root / "missing", source=self.source,
                         ciks=["0009999999"], now_utc=self.now.isoformat())
        self.assertFalse((self.root / "missing").exists())
        # Enough total members with duplicate CIK identity must still refuse.
        with zipfile.ZipFile(self.source, "a") as archive:
            archive.writestr("duplicate/CIK0000000001.json", "{}")
        with self.assertRaisesRegex(ValueError, "companyfacts_duplicate_cik"):
            prep.prepare(kind="companyfacts", output_dir=self.root / "invalid", source=self.source, ciks=["0000000001"])
        self.assertFalse((self.root / "invalid").exists())

    def test_companyfacts_existing_downloader_reused_only_inside_new_bundle(self):
        body = self.source.read_bytes()
        with patch.object(prep.bulk.urllib.request, "urlopen", return_value=io.BytesIO(body)) as request, \
             contextlib.redirect_stdout(io.StringIO()):
            result = prep.prepare(kind="companyfacts", output_dir=self.root / "download", download=True, ciks=["0000000001"])
        self.assertEqual(request.call_count, 1)
        self.assertEqual(result["freshness"]["status"], "SKIP_FRESH")
        self.assertTrue(result["download_attempted"])
        self.assertEqual(self.source.read_bytes(), body)
        self.assertEqual(json.loads((self.root / "download/source_receipt.json").read_bytes())["source_url"], prep.bulk.SEC_BULK_URL)
        with patch.object(prep.bulk.urllib.request, "urlopen", side_effect=lambda *a, **k: io.BytesIO(b"short")) as request, \
             patch.object(prep.bulk.time, "sleep"), contextlib.redirect_stdout(io.StringIO()), self.assertRaises(RuntimeError):
            prep.prepare(kind="companyfacts", output_dir=self.root / "failed", download=True, ciks=["0000000001"])
        self.assertEqual(request.call_count, 4)
        self.assertFalse((self.root / "failed").exists())
        self.assertEqual(self.source.read_bytes(), body)

    def test_fsds_actual_readers_preserve_acceptance_and_report_periods(self):
        import r1000_pipeline as engine
        source = self.root / "2026q3.zip"; source.write_bytes(fsds_bytes())
        before = prep.archive_identity(source)
        with patch.object(engine, "http_get", side_effect=AssertionError("offline only")) as http:
            result = prep.prepare(kind="fsds", source=source, output_dir=self.root / "fsds", year=2026, quarter=3,
                                  now_utc=self.now.isoformat())
        http.assert_not_called()
        self.assertEqual(result["inspection"]["accepted_min"], "2026-08-04T16:37:19.123000")
        self.assertEqual(result["inspection"]["period_min"], "2026-06-30")
        self.assertEqual(result["inspection"]["ddate_min"], "2026-06-30")
        self.assertEqual(result["freshness"]["status"], "DUE_UNVERIFIED")
        self.assertIsNone(result["freshness"]["downloaded_at"])
        self.assertEqual(prep.archive_identity(source), before)

    def test_fsds_schema_dates_and_failed_transport_never_publish(self):
        import r1000_pipeline as engine
        source = self.root / "2026q3.zip"
        for index, changes in enumerate(({"accepted": "2026-11-04"}, {"accepted": "invalid"},
                                          {"columns": False}, {"orphan": True}, {"accepted": "2026-11-04 16:00:00"},
                                          {"form": "UNKNOWN"}, {"qtrs": "BAD_QTRS"}, {"value": "BAD_VALUE"},
                                          {"value": "inf"}, {"value": ""}, {"cik": "INVALID_CIK"}, {"cik": "0"})):
            source.write_bytes(fsds_bytes(**changes))
            with self.subTest(changes=changes), self.assertRaises((ValueError, KeyError)):
                prep.prepare(kind="fsds", source=source, output_dir=self.root / f"invalid-{index}", year=2026, quarter=3)
            self.assertFalse((self.root / f"invalid-{index}").exists())
        with patch.object(engine, "http_get", side_effect=OSError("synthetic offline")) as http, \
             self.assertRaisesRegex(ValueError, "fsds_download_failed"):
            prep.prepare(kind="fsds", output_dir=self.root / "failed", year=2026, quarter=3, download=True)
        self.assertEqual(http.call_count, 1)
        self.assertFalse((self.root / "failed").exists())

    def test_empty_or_duplicate_file_manifest_cannot_pass_readback(self):
        source = self.root / "2026q3.zip"; source.write_bytes(fsds_bytes())
        output = self.root / "fsds"
        result = prep.prepare(kind="fsds", source=source, output_dir=output, year=2026, quarter=3)
        for files in ([], [result["files"][0], result["files"][0]]):
            (output / "preparation.json").write_bytes(prep.encoded(dict(result, files=files)))
            with self.assertRaisesRegex(ValueError, "preparation_file"):
                prep.verify_prepared(output)

    def test_fsds_download_and_future_or_implicit_scope_refuse(self):
        import r1000_pipeline as engine
        response = type("Response", (), {"content": fsds_bytes()})()
        with patch.object(engine, "http_get", return_value=response) as http, patch.object(engine.time, "sleep"):
            result = prep.prepare(kind="fsds", output_dir=self.root / "download", year=2026, quarter=3, download=True)
        self.assertEqual(http.call_count, 1)
        self.assertEqual(result["freshness"]["status"], "SKIP_VERIFIED_ARCHIVE")
        for changes in ({"year": 2099}, {"quarter": 0}, {"source": self.source},
                        {"now_utc": "2099-01-01T00:00:00Z"}, {"output_dir": ROOT / "cache_fsds"}):
            args = dict(kind="fsds", output_dir=self.root / "invalid", year=2026, quarter=3, download=True)
            with self.subTest(changes=changes), patch.object(engine, "http_get") as http, self.assertRaises(ValueError):
                prep.prepare(**{**args, **changes})
            http.assert_not_called()

    def test_input_change_mid_prepare_and_symlink_refuse(self):
        original = prep.companyfacts_binding
        def mutate(*args, **kwargs):
            result = original(*args, **kwargs)
            self.source.write_bytes(b"synthetic concurrent replacement")
            return result
        with patch.object(prep, "companyfacts_binding", side_effect=mutate), self.assertRaisesRegex(ValueError, "source_changed"):
            prep.prepare(kind="companyfacts", source=self.source, output_dir=self.root / "changed", ciks=["0000000001"])
        self.assertFalse((self.root / "changed").exists())
        link = self.root / "link.zip"; link.symlink_to(self.source)
        with self.assertRaisesRegex(ValueError, "symlink_path"):
            prep.prepare(kind="companyfacts", source=link, output_dir=self.root / "linked", ciks=["0000000001"])


def run_smoke():
    result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(FinancialPreparationTests))
    if not result.wasSuccessful():
        raise AssertionError("SEC financial preparation regression failed")


if __name__ == "__main__":
    run_smoke()
