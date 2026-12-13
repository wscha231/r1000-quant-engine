"""Smoke tests for the isolated ALFRED diagnostic. No data calls."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import a4_alfred_replay as replay


def version(day, vintage, value, series="WALCL"):
    available = datetime.fromisoformat(vintage).replace(
        tzinfo=ZoneInfo("America/New_York")) + timedelta(days=1)
    return dict(series=series, observation_date=day, vintage_date=vintage,
                available_at=available.astimezone(timezone.utc).isoformat(),
                realtime_end="2025-06-30", value=value,
                evidence="alfred_date_archive", published_at=None)


def calendar(*days):
    return pd.DataFrame({"decision_date": list(days),
                         "decision_time_utc": [d + "T20:15:00Z" for d in days]})


POLICY = "NEXT_BUSINESS_DAY_END_UTC"


class DatedLegs(unittest.TestCase):
    def test_late_first_version_then_revision(self):
        days = calendar("2025-04-04", "2025-04-07", "2025-04-08", "2025-04-11")
        first = version("2025-04-02", "2025-04-04", 12)
        later = version("2025-04-02", "2025-04-07", 14)
        earlier = replay._legs(days, "WALCL", [first], "2025-06-30", POLICY)
        revised = replay._legs(days, "WALCL", [later, first], "2025-06-30", POLICY)
        self.assertEqual(earlier[:2], revised[:2])
        self.assertEqual([x["value"] for x in revised], [None, 12, 14, None])
        self.assertEqual(revised[-1]["period"], "2025-04-09")

    def test_monthly_policy_and_missing_revision(self):
        days = calendar("2025-05-05", "2025-05-06", "2025-05-07")
        rows = [version("2025-03-01", "2025-04-04", 11, "PAYEMS"),
                version("2025-03-01", "2025-05-06", None, "PAYEMS")]
        legs = replay._legs(days, "PAYEMS", rows, "2025-06-30",
                            "OBSERVATION_MONTH_END_PLUS_35_DAYS_END_UTC")
        self.assertEqual([x["value"] for x in legs], [None, 11, None])

    def test_lookback_frozen_and_zero_baseline(self):
        contract = replay.native.load_contract(replay.native.DEFAULT_CONTRACT)
        days = replay.native.build_calendar(pd.Timestamp("2025-05-05"), contract).tail(21)
        rows = [version("2025-04-02", "2025-04-03", 100),
                version("2025-04-02", "2025-04-25", 400),
                version("2025-04-30", "2025-05-01", 90)]
        result = list(replay._series_rows(days, "WALCL", rows, "2025-06-30", POLICY))
        self.assertIsNone(result[0]["diagnostic_value"])
        self.assertEqual(result[0]["session"], "2025-04-04")
        self.assertEqual(result[-1]["prior"]["value"], 100)
        self.assertAlmostEqual(result[-1]["diagnostic_value"], 0.1)
        self.assertIsNone(replay._component("ICSA", {"value": 12}, {"value": 0}))
        self.assertEqual(replay._component("UNRATE", {"value": 6}, {"value": 4}), 2)
        self.assertEqual(replay._component("PAYEMS", {"value": 15}, {"value": 10}), -0.5)
        self.assertEqual(replay._component("NFCI", {"value": 0}, None), 0)

    def test_real_reader_requires_all_post_warmup_sessions(self):
        contract = replay.native.load_contract(replay.native.DEFAULT_CONTRACT)
        days = replay.native.build_calendar(pd.Timestamp("2025-05-05"), contract).tail(67).copy()
        days["nyse_session_ordinal"] = range(len(days))
        dates = pd.date_range("2025-02-01", "2025-05-01", freq="W-FRI")
        archive = [version(str(d.date()), str(d.date()), 10, "NFCI") for d in dates]
        rows = list(replay._series_rows(days, "NFCI", archive, "2025-06-30", POLICY))
        args = ("2025-05-05", "a"*64)
        info = replay._readiness(days, rows, *args)
        self.assertEqual(info["evaluated_sessions"], 4)
        self.assertEqual(info["validated_metric_rows"], 4)
        self.assertEqual(info["ready_components"], [])
        self.assertEqual(info["axes_meeting_count_in_subset"], [])
        with self.assertRaisesRegex(ValueError, "alfred_incomplete_session_span"):
            replay._readiness(days, rows[:-2] + rows[-1:], *args)
        self.assertEqual(replay._readiness(days, rows[:-1], *args)["status"],
                         "NO_CURRENT_COMPONENTS")

    def test_archive_contract(self):
        days = calendar("2025-04-04")
        row = version("2025-04-02", "2025-04-03", 100)
        for rows, through in (([row, row], "2025-06-30"),
                              ([dict(row, available_at="2025-04-03T12:00:00Z")], "2025-06-30"),
                              ([dict(row, series="ICSA")], "2025-06-30"),
                              ([row], "2025-04-01")):
            with self.assertRaises(ValueError):
                replay._legs(days, "WALCL", rows, through, POLICY)

    def test_receipt_mismatch_precedes_record_access(self):
        pins = dict(commit_sha256="a"*64, catalog_sha256="b"*64,
                    execution_receipt_sha256="c"*64)
        lake = SimpleNamespace(parent=pins["commit_sha256"], pending={}, catalog={}, before={},
                               verified_execution=lambda: dict(pins, study_recomputed_from_drive=True))
        for field in pins:
            with self.assertRaises(ValueError):
                replay.replay(lake, "2025-05-02", **{**pins, field: "d"*64})


if __name__ == "__main__":
    unittest.main()
