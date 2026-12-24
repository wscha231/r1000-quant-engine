"""Offline checks of the weekly data vault (no network). Run: python tests/data_vault_smoke.py"""
import gzip
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
import zipfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "data_system"), str(ROOT / "data_system" / "collectors")]
import sec_fails_prices as fails  # noqa: E402
import vault  # noqa: E402
import yahoo_estimates as est  # noqa: E402

TODAY = date(2026, 12, 26)
LISTING = ["estimates/README.md", "estimates/estimates_20261223.jsonl.gz", "estimates/estimates_20261226T1117Z.jsonl.gz",
           "macro/macro_20261226.tar.gz", "prices/private_store_20261226.tar", "sec_fails/cnsfails202611b.zip",
           "archive_20261223/a1_qqq_core.tar.gz.p00"]
SAVED = date(2026, 12, 26)


class Reply:
    def __init__(self, code, body=None):
        self.status_code, self.body = code, body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)

    def json(self):
        return self.body


def yahoo(name, trend=True):
    d = {"price": {"longName": name}, "earningsTrend": {"trend": [{"period": "0q"}] if trend else []}}
    return Reply(200, {"quoteSummary": {"result": [d]}})


class Vault(unittest.TestCase):
    def test_all_fresh(self):
        self.assertEqual(vault.problems(LISTING, TODAY, SAVED, date(2026, 12, 23)), [])

    def test_each_stale_or_missing_dataset_is_reported(self):
        for k in vault.RULES:
            self.assertEqual(len(vault.problems([n for n in LISTING if not n.startswith(k)], TODAY, SAVED, TODAY)), 1, k)
        late = vault.problems(LISTING, date(2027, 1, 5), date(2027, 1, 5), date(2027, 1, 4))
        self.assertEqual(sorted(p.split(":")[0] for p in late), ["estimates", "macro", "prices"])

    def test_copy_of_a_dead_source_is_reported(self):
        for saved, bad in ((None, 1), (date(2026, 12, 20), 1), (date(2026, 12, 21), 0)):
            self.assertEqual(len(vault.problems(LISTING, TODAY, saved, TODAY)), bad)
        self.assertEqual(len(vault.problems(LISTING, TODAY, SAVED, date(2026, 12, 7))), 1)

    def test_dates(self):
        self.assertEqual([vault.as_date(x) for x in ("202602b", "202611a", "20261223")],
                         [date(2026, 2, 28), date(2026, 11, 15), date(2026, 12, 23)])

    def test_only_old_price_copies_expire(self):
        copies = [f"prices/private_store_202612{d:02d}.tar" for d in (5, 12, 19, 26, 28, 30)]
        self.assertEqual(vault.expired(copies[::-1] + LISTING[:4] + ["prices/keep_me.tar"]), copies[:2])
        self.assertEqual(vault.expired(LISTING), [])


class Estimates(unittest.TestCase):
    def test_statuses_and_file(self):
        replies = {"AAA": [yahoo("Alpha Inc")], "BBB": [Reply(500), yahoo("Beta plc", trend=False)],
                   "CCC": [yahoo("Another Company")], "DDD": [Reply(404)], "EEE": [Reply(500)] * 9}
        out = Path(tempfile.mkdtemp()) / "e.jsonl.gz"
        c = est.run({"AAA": "", "BBB": "BETA", "CCC": "GAMMA", "DDD": "", "EEE": ""}, out,
                    get=lambda u, **k: replies[u.rsplit("/", 1)[1]].pop(0), sleep=lambda s: None)
        rows = [json.loads(x) for x in gzip.open(out, "rt")]
        self.assertEqual([r["status"] for r in rows], ["ok", "ok", "name_mismatch", "not_found", "error:RuntimeError"])
        self.assertEqual(c, {"tickers": 5, "ok": 2, "name_mismatch": 1, "with_estimates": 1})
        self.assertTrue(all(r["fetched_at_utc"].endswith("+00:00") for r in rows))

    def refusing(self, names, refused, broken=""):
        """Yahoo refuses the first requests (its token is blocked for a while) and always those for `broken`."""
        asked, out = [], Path(tempfile.mkdtemp()) / "e.jsonl.gz"

        def get(url, **_):
            asked.append(url.rsplit("/", 1)[1])
            return Reply(401) if len(asked) <= refused or asked[-1] == broken else yahoo("Alpha Inc")
        est.run(dict.fromkeys(names, ""), out, get=get, sleep=lambda s: None)
        rows = [json.loads(x) for x in gzip.open(out, "rt")]
        self.assertEqual(sorted(r["ticker"] for r in rows), sorted(names))              # each once
        return asked, {r["ticker"]: r["status"] for r in rows}

    def test_what_yahoo_refuses_for_a_while_is_asked_for_again(self):
        _, status = self.refusing("ABCDE", 7)                                            # the first two names and a try of the third
        self.assertEqual(set(status.values()), {"ok"})
        asked, status = self.refusing("ABCDE", 0, broken="C")
        self.assertEqual(status, dict.fromkeys("ABDE", "ok") | {"C": "error:RuntimeError"})
        self.assertEqual(asked.count("C"), 9)
        asked, status = self.refusing([f"T{i}" for i in range(500)], 10**9)              # for good: soon given up
        self.assertEqual((len(asked), {s.split(":")[0] for s in status.values()}), (180, {"error"}))

    def test_universe_covers_the_index(self):
        names, unmapped = est.universe()
        self.assertGreater(len(names), 980)
        self.assertLess(unmapped, 40)
        self.assertEqual((names["AAPL"], names["LIN"]), ("", "LINDE"))


class Fails(unittest.TestCase):
    def blob(self, rows, header="SETTLEMENT DATE|CUSIP|SYMBOL|QUANTITY (FAILS)|DESCRIPTION|PRICE"):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("f.txt", header + "\r\n" + "20261116|1|A|5|X|1.0\r\n" * rows + "Trailer record count\r\n")
        return b.getvalue()

    def test_file_check(self):
        self.assertEqual(fails.check(self.blob(10_000)), 10_000)
        for bad in (self.blob(9_999), self.blob(10_000, "A|B")):
            with self.assertRaises(ValueError):
                fails.check(bad)

    def test_links_and_due(self):
        page = '<a href="/files/data/fails-deliver-data/cnsfails202611b.zip">x</a><a href="/x/cnsfails202612a_0.zip">y</a>'
        links = fails.published(page + '<a href="/x/cnsfails202609a.zip">old</a>')
        self.assertEqual(links["cnsfails202612a.zip"], "https://www.sec.gov/x/cnsfails202612a_0.zip")
        self.assertEqual(fails.due(links, {"cnsfails202611b.zip"}, "202611"), ["cnsfails202612a.zip"])


class Workflow(unittest.TestCase):
    def test_writes_only_inside_the_vault(self):
        text = (ROOT / ".github" / "workflows" / "data_vault_weekly.yml").read_text(encoding="utf-8")
        self.assertIn("github.ref == 'refs/heads/master'", text)
        inside = ("$VAULT/", "$RUNNER_TEMP/", "data_system/public")
        moves = re.findall(r'rclone (copy|copyto) "[^"]*" "?([^"\s]*)', text)
        self.assertEqual(len(moves), 5)
        for _, target in moves:
            self.assertTrue(target.startswith(inside), target)
        self.assertEqual(re.findall(r"rclone (?:delete\w*|purge|sync|move\w*) .*", text), ['rclone deletefile "$VAULT/$old"'])

    def step(self, name):
        """Run one step as GitHub does (bash -e) with a collector that writes its file and then fails."""
        text = (ROOT / ".github" / "workflows" / "data_vault_weekly.yml").read_text(encoding="utf-8")
        body = re.search(rf"- name: {re.escape(name)}\n.*?run: \|\n(.*?)(?=\n\n|\Z)", text, re.S)[1]
        d = Path(tempfile.mkdtemp())
        (d / "bin").mkdir()
        (d / "out").mkdir()
        (d / "private" / "macro_fred").mkdir(parents=True)
        (d / "private" / "macro_fred" / "X.csv").write_text("x")
        for tool, line in {"python": 'while [ $# -gt 0 ]; do [ "$1" = --out ] && echo row > "$2"; shift; done; exit 1',
                           "rclone": f'echo "$@" >> "{d}/calls"'}.items():
            (d / "bin" / tool).write_text(f"#!/bin/bash\n{line}\n")
            (d / "bin" / tool).chmod(0o755)
        (d / "s.sh").write_text(textwrap.dedent(body))
        r = subprocess.run(["bash", "-e", str(d / "s.sh")], cwd=ROOT, capture_output=True, text=True, env={
            "PATH": f"{d}/bin:{os.environ['PATH']}", "OUT": f"{d}/out", "RUNNER_TEMP": str(d), "VAULT": "V", "DAY": "20261226",
            "STAMP": "20261226T1117Z", "R1000_PRIVATE_DATA_DIR": f"{d}/private"})
        return r.returncode, (d / "calls").read_text() if (d / "calls").exists() else ""

    def test_a_failed_collector_is_still_stored_and_reported(self):
        for name, stored in (("Analyst estimates (forward-only)", "V/estimates/estimates_20261226T1117Z.jsonl.gz"),
                             ("Macro series", "V/macro/macro_20261226.tar.gz")):
            code, calls = self.step(name)
            self.assertEqual(code, 1, name)
            self.assertIn(stored, calls, name)


if __name__ == "__main__":
    unittest.main()
