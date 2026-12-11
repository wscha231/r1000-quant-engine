"""Exercise collection boundaries and Drive readback without external writes."""
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import us_lifecycle_refresh as m


class LifecycleTest(unittest.TestCase):
    end = date(2026, 12, 8)
    close = datetime(2026, 12, 8, 21, tzinfo=timezone.utc)

    def test_sec_observed_original_filings_and_amendments(self):
        fixtures = Path(__file__).parent / "fixtures/us_lifecycle_efts"
        expected = json.loads((fixtures / "expected_accessions.json").read_text())
        for key, first, last in [("2018_01", date(2018, 1, 1), date(2018, 1, 31)),
                                 ("2017_12_22", date(2017, 12, 22), date(2017, 12, 22))]:
            observed = json.loads((fixtures / ("root_forms_" + key + ".json")).read_text())
            wrong = json.loads((fixtures / "current_2018_01.json").read_text())
            def response(url, params, headers):
                self.assertEqual(params["startdt"], first.isoformat())
                self.assertEqual(params["enddt"], last.isoformat())
                # Both are actual SEC responses. The old request receives a
                # valid HTTP-200/zero-hits page rather than raising an error.
                return observed if params["forms"] == "25,25-NSE" else wrong
            with self.subTest(window=key), patch.dict(m.os.environ, {"SEC_USER_AGENT": "test"}):
                with patch.object(m, "get", side_effect=response):
                    rows = dict(m.sec(first, last, self.close))
                self.assertEqual(set(rows), set(expected[key]))
                if key == "2017_12_22":
                    self.assertEqual(rows["0001354457-17-000264"]["form"], "25-NSE/A")

    def test_sec_checkpoint_recollects_old_query_without_deleting_it(self):
        raw = b'{"records":{}}'
        digest = hashlib.sha256(raw).hexdigest()
        md5 = hashlib.md5(raw).hexdigest()
        old = f"2018-01-01_2018-01-31_1-1_{digest}_{md5}.json"
        current = old.replace("_1-1_", "_2-1_" + m.SEC_QUERY_CONTRACT + "_")
        def listing(names, source):
            objects = {}
            for name in names:
                objects[name] = raw
                objects[name + ".ok"] = (source + "/" + name).encode()
            return json.dumps([{"Name": n, "Hashes": {"md5": hashlib.md5(v).hexdigest()}}
                               for n, v in objects.items()]).encode()
        for latest in (False, True):
            with patch.object(m, "remote", side_effect=[b"", listing([old], "sec_form25")]) as transport:
                done = m.committed_dates("root/sec_form25", verify_latest=latest)
                self.assertEqual(done, set())
                self.assertEqual(transport.call_count, 2)
                self.assertEqual(m.next_historical_month(done), (date(2018, 1, 1), date(2018, 1, 31)))
        with patch.object(m, "remote", side_effect=[b"", listing([old, current], "sec_form25")]):
            self.assertEqual(m.committed_dates("root/sec_form25"), {date(2018, 1, 31)})
        with patch.object(m, "remote", side_effect=[b"", listing([old, current], "sec_form25"), raw]):
            self.assertEqual(m.committed_dates("root/sec_form25", verify_latest=True), {date(2018, 1, 31)})
        with patch.object(m, "remote", side_effect=[b"", listing([old], "alpaca_actions")]):
            self.assertEqual(m.committed_dates("root/alpaca_actions"), {date(2018, 1, 31)})

    def test_sec_archive_binds_query_contract_and_marker(self):
        with TemporaryDirectory() as tmp, patch.object(m, "sec", return_value=[]):
            def transport(op, *args):
                self.assertIn(op, {"copyto", "cat"})
                if op == "copyto":
                    self.assertIn("--immutable", args)
                    return b""
                return (Path(tmp) / args[-1].split("/")[-1]).read_bytes()
            with patch.object(m, "remote", side_effect=transport):
                m.archive("sec_form25", self.end, self.end, self.close, "remote", "1-1", Path(tmp))
            payload_path = next(Path(tmp).glob("*.json"))
            payload = json.loads(payload_path.read_text())
            self.assertEqual(payload["query_contract"], m.SEC_QUERY_CONTRACT)
            self.assertEqual(payload["request_forms"], ["25", "25-NSE"])
            self.assertIn("_" + m.SEC_QUERY_CONTRACT + "_", payload_path.name)
            self.assertEqual(Path(str(payload_path) + ".ok").read_text(), "sec_form25/" + payload_path.name)

    def test_priced_calendar_excludes_future_and_withdrawals(self):
        rows = [{"dealID": str(i), "pricedDate": d, "dealStatus": status}
                for i, (d, status) in enumerate([("12/08/2026", "Priced"), ("12/09/2026", "Priced"),
                                                 ("12/08/2026", "Withdrawn")])]
        with patch.object(m, "get", return_value={"data": {"priced": {"rows": rows}}}):
            self.assertEqual([k for k, _ in m.nasdaq(self.end, self.end, self.close)], ["0"])

    def test_same_session_sec_after_close_is_deferred(self):
        hit = {"_id": "0001354457-26-001154:primary_doc.xml", "_source": {
            "form": "25-NSE", "file_date": str(self.end), "ciks": ["0002112446"]}}
        results = [{"hits": {"total": {"value": 1, "relation": "eq"}, "hits": [hit]}},
                   "Accepted</div><div>2026-12-08 17:01:41</div>"]
        with patch.dict(m.os.environ, {"SEC_USER_AGENT": "test"}), patch.object(m, "get", side_effect=results):
            self.assertEqual(list(m.sec(self.end, self.end, self.close)), [])

    def test_unchanged_records_count_once_and_drive_mismatch_blocks_marker(self):
        row = {"id": "a", "process_date": "2026-12-08"}
        with TemporaryDirectory() as tmp, patch.object(m, "alpaca", return_value=[("a", row), ("a", row)]):
            with patch.object(m, "remote", side_effect=[b"", b"bad"]) as transport:
                with self.assertRaisesRegex(ValueError, "readback"):
                    m.archive("alpaca_actions", self.end, self.end, self.close, "remote", "1-1", Path(tmp))
                self.assertEqual(transport.call_count, 2)
            with patch.object(m, "remote", side_effect=lambda op, *args: (
                    (Path(tmp) / args[-1].split("/")[-1]).read_bytes() if op == "cat" else b"")):
                out = m.archive("alpaca_actions", self.end, self.end, self.close, "remote", "1-2", Path(tmp))
                self.assertEqual(out["rows"], 1)

    def test_repeated_alpaca_token_fails(self):
        page = {"corporate_actions": {}, "next_page_token": "repeated"}
        with patch.dict(m.os.environ, {"ALPACA_API_KEY": "test", "ALPACA_API_SECRET": "test"}):
            with patch.object(m, "get", return_value=page), self.assertRaisesRegex(ValueError, "repeated"):
                list(m.alpaca(self.end, self.end, self.close))

    def test_complete_baseline_and_partial_edge_months(self):
        done = set()
        windows = []
        while (window := m.next_historical_month(done)) is not None:
            windows.append(window)
            done.add(window[1])
        self.assertEqual(len(windows), 121)
        self.assertEqual(windows[0][0], date(2018, 1, 1))
        self.assertEqual(min(windows)[0], date(2016, 12, 9))
        self.assertEqual(max(windows)[1], self.end)

    def test_resume_ignores_broken_newest_capture(self):
        import hashlib
        import json
        digest = hashlib.sha256(b"old").hexdigest()
        md5 = hashlib.md5(b"old").hexdigest()
        old = f"2026-12-01_2026-12-07_1-1_{digest}_{md5}.json"
        new = old.replace("12-07", "12-08")
        items = {old: b"old", old + ".ok": ("nasdaq_ipo/" + old).encode(),
                 new: b"old", new + ".ok": b"broken"}
        listing = json.dumps([{"Name": n, "Hashes": {"md5": hashlib.md5(v).hexdigest()}}
                              for n, v in items.items()]).encode()
        with patch.object(m, "remote", side_effect=[b"", listing, b"old"]):
            self.assertEqual(m.committed_dates("root/nasdaq_ipo", verify_latest=True), {date(2026, 12, 7)})

    def test_failed_provider_does_not_stop_healthy_history(self):
        gate = dict(ready=True, calendar="NYSE", session_date=str(self.end),
                    latest_completed_session_date=str(self.end), market_close_utc=self.close.isoformat())
        def capture(source, *args):
            if source == "alpaca_actions":
                raise ConnectionError()
            return {"rows": 1}
        with TemporaryDirectory() as tmp, patch.object(m, "committed_dates", return_value=set()):
            with patch.object(m, "archive", side_effect=capture):
                receipt = m.run(gate, "remote", Path(tmp), "1-1")
        self.assertIn("error", receipt["alpaca_actions"])
        self.assertIn("sec_form25_historical", receipt)
        self.assertIn("nasdaq_ipo_historical", receipt)


if __name__ == "__main__":
    unittest.main()
