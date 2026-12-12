"""Offline integrity checks for the M0 draft. No private storage or network required."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.measure_learning_coverage import bulk_inventory, check_vintages


def normalized_sha(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def read_catalog(root=ROOT):
    name = "data_system/catalog.json"
    path = root / name
    if path.is_symlink():
        raise ValueError("Refuse a linked catalog")
    if path.is_file():
        return json.loads(path.read_bytes())
    # CI intentionally excludes data_system. Never mask a normal deletion.
    flag = subprocess.check_output(["git", "ls-files", "-t", "--", name], cwd=root)
    if flag.strip() != b"S data_system/catalog.json" or path.parent.is_symlink():
        raise FileNotFoundError(name)
    enabled = subprocess.run(["git", "config", "--bool", "--get", "core.sparseCheckout"],
                             cwd=root, capture_output=True)
    if enabled.returncode != 0 or enabled.stdout.strip() != b"true":
        raise FileNotFoundError(name)
    included = subprocess.check_output(["git", "sparse-checkout", "check-rules", "-z"],
                                       cwd=root, input=name.encode() + b"\0")
    if included:
        raise FileNotFoundError(name)
    if subprocess.run(["git", "diff", "--cached", "--quiet", "HEAD", "--", name],
                      cwd=root).returncode != 0:
        raise ValueError("Omitted catalog differs from HEAD")
    return json.loads(subprocess.check_output(["git", "show", "HEAD:" + name], cwd=root))


class LearningCatalogTest(unittest.TestCase):
    def test_skip_flag_alone_does_not_authorize_fallback(self):
        flag = b"S data_system/catalog.json\n"
        for enabled, included, staged, expected in (
            (False, b"", 0, FileNotFoundError),
            (True, b"data_system/catalog.json\0", 0, FileNotFoundError),
            (True, b"", 1, ValueError),
            (True, b"", 0, None),
        ):
            with self.subTest(enabled=enabled, included=included, staged=staged), \
                    tempfile.TemporaryDirectory() as directory, \
                    patch.object(subprocess, "check_output", side_effect=[flag, included, b"{}"]), \
                    patch.object(subprocess, "run", side_effect=[
                        subprocess.CompletedProcess([], 0, b"true" if enabled else b"false"),
                        subprocess.CompletedProcess([], staged)]):
                if expected:
                    with self.assertRaises(expected):
                        read_catalog(Path(directory))
                else:
                    self.assertEqual(read_catalog(Path(directory)), {})

    def test_unrecognized_inventory(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "changed"
            path.write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "Unrecognized prior"):
                bulk_inventory(None, path)
            with self.assertRaisesRegex(ValueError, "generation changed"):
                bulk_inventory(path)

    def test_reject_mixed_or_unavailable_filings(self):
        row = ("2019-09-30", "original", "NPORT-P", "2019-11-25T15:32:52-05:00")
        check_vintages([row, row])
        for other in [
            (row[0], "other", *row[2:]),
            (row[0], row[1], "NPORT-P/A", row[3]),
            (*row[:3], "2019-11-25T15:33:00-05:00"),
            (*row[:3], "2019-11-25T15:32:52"),
            (*row[:3], "2026-12-10T14:35:01+00:00"),
            (*row[:3], "2019-08-31T00:00:00+00:00"),
        ]:
            with self.subTest(other=other), self.assertRaises(ValueError):
                check_vintages([row, other])

    def test_evidence(self):
        catalog = read_catalog()
        self.assertEqual(catalog["schema"], "r1000-data-system-catalog-v2")
        path = ROOT / catalog["coverage_evidence"]
        self.assertEqual(path, ROOT / "docs/learning_coverage_20261210.json")
        report = json.loads(path.read_bytes())
        for obj in (catalog, report):
            self.assertIs(obj["eligible_for_training"], False)
            self.assertEqual(obj["purpose"], "INVENTORY_ONLY")
        self.assertEqual(report["script_sha256"], normalized_sha(ROOT / "tools/measure_learning_coverage.py"))
        for digest in report["input_sha256"].values():
            self.assertRegex(digest, r"^[a-f0-9]{64}$")
        groups = {
            "datasets": "sec_iwb_nport_membership openfigi_cusip_candidates cusip_ticker_map sec_company_profile yahoo_prices_private fred_macro",
            "existing_system_datasets": "sec_companyfacts_bulk sec_fsds_quarterly sec_form4_insider sec_13f etf_nport_holdings_multi earnings_estimates a4_primary_macro alfred_long_history alpaca_sip_managed_ohlcv legacy_price_cache",
            "wanted_next": "sec_8k_earnings_dates sec_companyfacts_pit_panel finra_short_interest cftc_cot delisted_prices pit_estimates",
            "learning_requirements": " ".join(f"D{i}" for i in range(1, 15)),
        }
        for group, required in groups.items():
            self.assertCountEqual([e["id"] for e in catalog[group]], required.split())
            for e in catalog[group]:
                self.assertTrue(e["layer"] and set(e["layer"]) <= {f"L{i}" for i in range(7)})
                self.assertTrue(e["pit_rule"] and e["coverage_gate"])
                self.assertIn(e["status"], {"BLOCKED", "PARTIAL"})
                self.assertIn("history_from", e)
                self.assertEqual(e["coverage_evidence_sha256"], normalized_sha(path))
                if e["coverage_measured"] is None:
                    self.assertEqual(e["status"], "BLOCKED")
                elif group == "learning_requirements":
                    self.assertIn(e["coverage_measured"], report)
                if group != "learning_requirements":
                    self.assertIn(e["requirement"], groups["learning_requirements"].split())

    def test_joint_equity_coverage(self):
        from research.learning_panel_checks import joint_coverage
        base = {"common": 96, "no_quote": 2, "no_id": 2}
        result = joint_coverage(base, {"common", "no_quote"}, {"common", "no_id"})
        with self.assertRaises(ValueError):
            joint_coverage(base, {"common": False}, set(base))
        self.assertEqual(result["identity_fraction"], .98)
        self.assertEqual(result["price_fraction"], .98)
        self.assertEqual(joint_coverage(base, iter(base), iter(["common", "no_id"]))["fraction"], .98)
        self.assertFalse(result["passes"])
        self.assertEqual(result["fraction"], .96)
        self.assertTrue(joint_coverage(base, set(base), {"common", "no_id"})["passes"])

    def test_high_water_and_maturity(self):
        from research.learning_panel_checks import peak_loss63
        import pandas_market_calendars as mcal
        sessions = mcal.get_calendar("NYSE").schedule("2026-01-02", "2026-05-01")
        days = [d.isoformat() for d in sessions.market_close[:64]]
        wrong = [days[0], "2026-01-03T21:00:00+00:00", *days[2:]]
        with self.assertRaises(ValueError):
            peak_loss63(wrong, {}, cutoff=days[-1])
        with self.assertRaises(ValueError):
            peak_loss63(days[:1] + days[2:] + [sessions.market_close.iloc[64].isoformat()],
                        {}, cutoff=days[-1])
        marks = {d: (100, d) for d in days}
        marks[days[1]] = (125, days[1])
        self.assertFalse(peak_loss63(days, marks, cutoff=days[-1]))
        marks[days[1]] = (126, days[1])
        self.assertTrue(peak_loss63(days, marks, cutoff=days[-1]))
        self.assertIsNone(peak_loss63(days, marks, cutoff=days[-2]))
        del marks[days[-3]]
        self.assertIsNone(peak_loss63(days, marks, cutoff=days[-1]))

    def test_quarters(self):
        r = json.loads((ROOT / "docs/learning_coverage_20261210.json").read_bytes())
        early = r["legacy_rows_candidate_pct_quote_proxy_pct"]
        late = r["nport_rows_legacy_map_pct"]
        paired = r["nport_session_compatible_n_pct"]
        self.assertEqual((len(early), len(late)), (14, 29))
        self.assertEqual(sum(row[0] for row in early.values()), 13900)
        self.assertEqual(sum(row[2] is None for row in early.values()), 12)
        self.assertNotIn("2019-06-30", set(early) | set(late))
        self.assertEqual(set(late), set(paired))
        for day, (session, n, pct) in paired.items():
            self.assertLessEqual(session, day)
            self.assertTrue(0 <= n <= late[day][0])
            self.assertTrue(0 <= pct <= late[day][1] <= 100)
        self.assertEqual(r["gap_overlap"], 179)
        self.assertEqual(sum(r["gap_status"].values()), 243)
        self.assertEqual(r["gap_union"], 463)
        self.assertEqual(r["lake"][2], 0)
        self.assertEqual(r["13f"]["required_period_parsed_manager_count"], 5)
        self.assertEqual(r["13f"]["selected_manager_count"], 34)


if __name__ == "__main__":
    unittest.main()
