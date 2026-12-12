"""Immutable commit/catalog batch tests. No network or publication."""
import json
from pathlib import Path
import tempfile
import unittest

from tools.long_history_lake import Lake, HybridTransport, RcloneTransport, PREFIX, SCHEMA, digest


class StagedTransport(RcloneTransport):
    def __init__(self):
        self.files = {"commits": {}, "catalogs": {}}
        self.calls = []
        self.failure = ""
        parent = None
        for n in range(1, 6):
            cat = dict(schema=SCHEMA, generation=n, datasets={}, locations={}, eligible_for_selector=False)
            commit = dict(schema="long-history-commit-v1", generation=n, parent=parent,
                          catalog=self.put("catalogs", cat))
            parent = self.put("commits", commit)
        self.expected = parent

    def put(self, folder, item):
        raw = json.dumps(item).encode()
        self.files[folder][digest(raw)] = raw
        return digest(raw)

    def names(self, prefix):
        return sorted(self.files[prefix.split("/")[-1]])

    def path(self, suffix):
        return suffix

    def call(self, op, source, stage, option, manifest, *flags):
        self.calls.append((op, source, stage))
        if op != "copy" or option != "--files-from-raw" or not source.startswith(PREFIX + "/"):
            raise AssertionError("unexpected transport")
        names = manifest.read_text().splitlines()
        if not 1 <= len(names) <= 4:
            raise AssertionError("group size")
        folder = source.split("/")[-1]
        for key in names:
            (stage / key).write_bytes(self.files[folder][key])
        if folder == "catalogs":
            if self.failure == "partial":
                (stage / names[-1]).unlink()
            if self.failure == "extra":
                (stage / "extra").write_bytes(b"unexpected")
            if self.failure == "corrupt":
                (stage / names[0]).write_bytes(b"{}")
            if self.failure == "cancel":
                raise KeyboardInterrupt()


class TestChainBatch(unittest.TestCase):
    def test_fresh_and_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            transport = StagedTransport()
            lake = Lake(transport, Path(tmp))
            self.assertEqual(lake.parent, transport.expected)
            self.assertEqual(len(transport.calls), 4)
            self.assertEqual(lake.restore_catalog(), (lake.parent, lake.catalog))
            self.assertEqual(len(transport.calls), 8)
            for mode in ("partial", "extra", "corrupt", "cancel"):
                transport.failure = mode
                with self.assertRaises(KeyboardInterrupt if mode == "cancel" else ValueError):
                    lake.restore_catalog()
            self.assertFalse(any(p.exists() for _, _, p in transport.calls))

    def test_no_hybrid_or_other_scope(self):
        self.assertIsNone(HybridTransport.read_chain_batch)
        with self.assertRaises(ValueError):
            StagedTransport().read_chain_batch("executions", ["a" * 64])
