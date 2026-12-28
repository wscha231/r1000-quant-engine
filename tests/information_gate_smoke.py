#!/usr/bin/env python3
"""New information must add to the present score, not repeat it, and must have been stored before its signal."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT), str(ROOT / "research" / "qqq_core")]
import information_gate as info  # noqa: E402
import selection_gate_smoke as made_up  # noqa: E402

NOW = pd.Timestamp("2023-01-01", tz="UTC")
SOURCES = {k: {"first_collected": "2019-01-01", "horizon_sessions": 21, "min_dates": 20, "not_before": "2022-12-01"} for k in ("one", "two", "three")}


class Information(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = Path(tempfile.mkdtemp())
        made_up.market(cls.root / "m")
        w = info.gate.World(cls.root / "m", {**info.gate.RULES, **made_up.FAST})
        rng, rows = np.random.default_rng(5), []
        for i, pool in w.pools.items():
            if (i - w.pool_days[0]) % made_up.STEP or i + 22 >= len(w.days):
                continue
            later = pd.Series(w.filled[i + 22, [w.col[c] for c in pool.index]] / w.filled[i + 1, [w.col[c] for c in pool.index]] - 1, pool.index)
            base = later + rng.normal(0, 0.10, len(later))
            for c in pool.index:
                rows.append((w.days[i].date().isoformat(), pool.key[c], base[c], base[c] * 3 + rng.normal(0, 1e-3), later[c] + rng.normal(0, 0.10), f"{w.days[i - 1].date() if i else '2019-01-31'}T20:00:00Z"))
        cls.rows = pd.DataFrame(rows, columns=["date", "key", "base", "same", "fresh", "collected_at"])

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.root)

    def run_with(self, new: str, now: pd.Timestamp = NOW, source: str = "one", **columns) -> dict:
        self.rows.assign(new=self.rows[new], **columns)[["date", "key", "base", "new", "collected_at"]].to_csv(self.root / "m" / "signals.csv", index=False)
        with patch.object(info, "SHUFFLES", 200):
            return info.evaluate(source, self.root / "m", now, SOURCES, made_up.FAST, min_names=30)

    def test_fresh_information_passes_and_a_copy_of_the_score_does_not(self) -> None:
        a, b = self.run_with("fresh"), self.run_with("same")
        self.assertEqual((a["status"], b["status"]), ("PASS", "FAIL"), (a, b))
        self.assertAlmostEqual(a["level"], 0.05 / 3)                      # three sources share one allowance
        self.assertGreater(a["mean_rank_correlation"], 5 * abs(b["mean_rank_correlation"]))

    def test_nothing_is_read_before_the_date(self) -> None:
        with patch.object(info.gate, "World", side_effect=AssertionError("read too early")):
            self.assertEqual(self.run_with("fresh", pd.Timestamp("2022-11-30", tz="UTC"))["status"], "WAITING")

    def test_values_stored_later_are_not_history(self) -> None:
        got = self.run_with("fresh", collected_at="2022-12-15T00:00:00Z")
        self.assertEqual(got["status"], "BLOCKED")
        self.assertIn("stored after", got["why"])

    def test_values_from_before_the_collection(self) -> None:
        self.assertIn("before the collection", self.run_with("fresh", collected_at="2018-06-01T00:00:00Z")["why"])

    def test_unregistered_source(self) -> None:
        self.assertEqual(self.run_with("fresh", source="four")["why"], "the source is not registered")

    def test_a_missing_later_price_stays_missing(self) -> None:
        w = info.gate.World(self.root / "m", {**info.gate.RULES, **made_up.FAST})
        codes = w.pools[0].index[:3]
        w.P[22, w.col[codes[1]]] = np.nan
        self.assertEqual(list(info.outcome(w, 0, codes, 21).isna()), [False, True, False])

    def test_the_committed_list(self) -> None:
        for name, s in json.loads(info.SOURCES.read_text(encoding="utf-8"))["sources"].items():
            self.assertTrue((ROOT / s["collector"]).is_file(), name)
            self.assertGreater(s["not_before"], s["first_collected"])
            self.assertEqual(info.evaluate(name, self.root / "none", pd.Timestamp("2026-12-28", tz="UTC"))["status"], "WAITING")


if __name__ == "__main__":
    unittest.main()
