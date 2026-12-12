"""Immutable commit/catalog batch tests. No network or publication."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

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

    def catalog_names_once(self):
        return self.names(PREFIX + "/catalogs")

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
    @patch("tools.long_history_lake.time.sleep")
    def test_visibility_and_throttling_share_one_budget(self, sleep):
        with tempfile.TemporaryDirectory() as tmp:
            for final_visible in (False, True):
                t = StagedTransport()
                t.catalog_names_once = RcloneTransport.catalog_names_once.__get__(t)
                copies = t.call
                attempts = []
                def respond(op, path, *args):
                    if op != "lsjson":
                        return copies(op, path, *args)
                    self.assertEqual(path, PREFIX + "/catalogs")
                    attempts.append(path)
                    if len(attempts) <= 6:
                        raise ValueError("research_transport_failed:lsjson:exit_1:RATE_LIMIT")
                    if len(attempts) == 7 and not final_visible:
                        return b"[]"
                    return json.dumps([{"Name": k} for k in t.files["catalogs"]]).encode()
                with patch.object(t, "call", side_effect=respond):
                    if final_visible:
                        self.assertEqual(Lake(t, tmp).parent, t.expected)
                    else:
                        with self.assertRaisesRegex(ValueError, "catalog_inventory"):
                            Lake(t, tmp)
                self.assertEqual(len(attempts), 7)
                self.assertEqual(sleep.call_count, 6)
                sleep.reset_mock()

    @patch("tools.long_history_lake.time.sleep")
    def test_delayed_inventory_and_bounded_absence(self, sleep):
        with tempfile.TemporaryDirectory() as tmp:
            t = StagedTransport()
            commits, catalogs = sorted(t.files["commits"]), sorted(t.files["catalogs"])
            with patch.object(t, "names", side_effect=[commits, catalogs[1:], catalogs]):
                self.assertEqual(Lake(t, tmp).parent, t.expected)
            sleep.assert_called_once_with(1)
            sleep.reset_mock()
            with patch.object(t, "names", side_effect=[commits] + [catalogs[1:]] * 7):
                with self.assertRaisesRegex(ValueError, "catalog_inventory"):
                    Lake(t, tmp)
            self.assertEqual(sleep.call_count, 6)
            sleep.reset_mock()
            with patch.object(t, "names", side_effect=[commits, catalogs * 2]):
                with self.assertRaisesRegex(ValueError, "catalog_inventory"):
                    Lake(t, tmp)
            sleep.assert_not_called()

    @patch("tools.long_history_lake.time.sleep")
    def test_metadata_only_transport_retries(self, sleep):
        with tempfile.TemporaryDirectory() as tmp:
            t = StagedTransport()
            call = t.call
            for reason in ("NOT_FOUND", "RATE_LIMIT"):
                attempts = []
                def transient(*args):
                    attempts.append(args[2])
                    if len(attempts) == 1:
                        raise ValueError("research_transport_failed:copy:exit_1:" + reason)
                    return call(*args)
                with patch.object(t, "call", side_effect=transient):
                    self.assertEqual(Lake(t, tmp).parent, t.expected)
                self.assertEqual(len(set(attempts)), 5)
                self.assertFalse(any(path.exists() for path in attempts))
            self.assertEqual(sleep.call_count, 2)
            sleep.reset_mock()
            with patch.object(t, "call", side_effect=ValueError("research_transport_failed:copy:exit_1:PERMISSION")):
                with self.assertRaisesRegex(ValueError, "PERMISSION"):
                    Lake(t, tmp)
            sleep.assert_not_called()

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
