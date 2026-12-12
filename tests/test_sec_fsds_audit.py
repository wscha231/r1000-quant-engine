"""No network or cache writes. Exercise the actual strict SEC reader."""
from datetime import datetime, timezone
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from research.sec_fsds_audit import audit
from tools.prepare_sec_financial_caches import PreparationError, inspect_fsds, sha


class TestArchive(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.file = Path(holder.name) / "2025q2.zip"

    def make(self, *, period="20250331", orphan=False, duplicate=False, bad_number=False,
             early="2025-03-31 18:03:42.0", posted="20250401", truncated=False, quoted=False):
        forms = [("10-Q", period, "2025-05-01 14:05:36.0", "20250501"),
                 ("10-K/A", "20241231", early, posted),
                 ("486BPOS", "", "2025-05-02 19:23:45.0", "20250502")]
        sub = "adsh\tcik\tperiod\tfy\tfp\taccepted\tform\tname\tfiled\n"
        num = "adsh\ttag\tddate\tqtrs\tuom\tvalue\n"
        for i, (form, p, stamp, filed) in enumerate(forms):
            key = f"0000000001-25-{i:06d}"
            sub += f"{key}\t1\t{p}\t2025\tQ1\t{stamp}\t{form}\tIssuer\t{filed}\n"
            if orphan and not i:
                key = "0000000001-25-999999"
            value = "inf" if bad_number and not i else "4"
            tag = '"Total\tAssets"' if quoted else "Assets"
            tail = "" if truncated and not i else "\t" + value
            num += f"{key}\t{tag}\t20250331\t0\tUSD{tail}\n"
        if duplicate:
            sub += sub.splitlines(keepends=True)[-1]
        with zipfile.ZipFile(self.file, "w") as z:
            z.writestr("sub.txt", sub)
            z.writestr("num.txt", num)
        return sha(self.file)

    def test_partition_preserves_clocks_and_strict_gate(self):
        digest = self.make()
        with self.assertRaises(PreparationError):
            inspect_fsds(self.file, 2025, 2, datetime.now(timezone.utc))
        result = audit(self.file, digest)
        self.assertEqual(result["all_filings"], 3)
        self.assertEqual(result["all_numeric"], 3)
        self.assertEqual(result["excluded"]["outside_forms_missing_period"], 1)
        self.assertEqual(result["outside_numeric"], 1)
        self.assertEqual([(x["acceptance_quarter"], x["filings"], x["numeric_rows"])
                          for x in result["partitions"]], [("2025q1", 1, 1), ("2025q2", 1, 1)])
        self.assertFalse(any(result[k] for k in ("training_allowed", "production_activation_allowed",
                                                  "canonical_cache_updated", "historical_pit_certified")))
        self.assertEqual(sha(self.file), digest)
        self.assertEqual(list(self.file.parent.iterdir()), [self.file])
        self.assertEqual(audit(self.file, digest), result)

    def test_bad_source_rejected(self):
        self.make()
        with self.assertRaisesRegex(PreparationError, "source_identity"):
            audit(self.file, "a" * 64)

    def test_truncated_row_is_not_an_empty_field(self):
        digest = self.make(truncated=True)
        with self.assertRaisesRegex(PreparationError, "table_row_shape"):
            audit(self.file, digest)

    def test_quoted_tabs_and_newlines_are_one_field(self):
        import io
        from research.sec_fsds_audit import _records
        raw = b'one\t"embedded\ttab\nand a ""quote"""\r\n'
        self.assertEqual(list(_records(io.BytesIO(raw))),
                         [(["one", 'embedded\ttab\nand a "quote"'], raw)])
        self.assertEqual(audit(self.file, self.make(quoted=True))["all_numeric"], 3)

    def test_reader_uses_checked_image_if_path_changes(self):
        self.make(orphan=True)
        replacement = self.file.read_bytes()
        digest = self.make()
        original = self.file.read_bytes()
        opener = zipfile.ZipFile
        observed = []

        def open_archive(source, *args, **kwargs):
            if observed:
                return opener(source, *args, **kwargs)
            observed.append(True)
            self.file.write_bytes(replacement)
            try:
                return opener(source, *args, **kwargs)
            finally:
                self.file.write_bytes(original)

        with patch("research.sec_fsds_audit.zipfile.ZipFile", side_effect=open_archive):
            result = audit(self.file, digest)
        self.assertEqual(observed, [True])
        self.assertEqual(result["all_numeric"], 3)
        self.assertEqual(sha(self.file), digest)

    def test_scope_is_not_an_error_bypass(self):
        for opts in (dict(period=""), dict(period="20250230"), dict(duplicate=True),
                     dict(early="2025-03-31"), dict(early="2024-12-31 18:03:42.0"),
                     dict(orphan=True), dict(bad_number=True), dict(posted="20250331")):
            with self.subTest(**opts):
                digest = self.make(**opts)
                with self.assertRaises(ValueError):
                    audit(self.file, digest)

    def test_inverted_clocks_are_flagged(self):
        result = audit(self.file, self.make(early="2025-04-02 12:00:00.0"))
        self.assertEqual(result["accepted_after_filed_date"], 1)
        self.assertFalse(result["training_allowed"])


if __name__ == "__main__":
    unittest.main()
