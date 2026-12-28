"""Offline checks of the weekly data vault (no network). Run: python tests/data_vault_smoke.py"""
import gzip
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import textwrap
import unittest
import unittest.mock
import zipfile
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "data_system"), str(ROOT / "data_system" / "collectors")]
import fund_files  # noqa: E402
import sec_fails_prices as fails  # noqa: E402
import sec_fund_reports as reports  # noqa: E402
import vault  # noqa: E402
import yahoo_estimates as est  # noqa: E402

TODAY = date(2026, 12, 26)
LISTING = ["estimates/README.md", "estimates/estimates_20261223.jsonl.gz", "estimates/estimates_20261226T1117Z.jsonl.gz",
           "macro/macro_20261226.tar.gz", "prices/private_store_20261226.tar", "sec_fails/cnsfails202611b.zip",
           "fund_files/fund_shares_20261226T1117Z.csv.gz", "fund_files/fund_holdings_20261226T1117Z.tar.gz",
           "nport/nport_20261226T1117Z.jsonl.gz", "form13f/form13f_20261130_v2.csv.gz",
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
            gone = [n for n in LISTING if not re.fullmatch(vault.RULES[k][0], n)]
            self.assertEqual([p.split(":")[0] for p in vault.problems(gone, TODAY, SAVED, TODAY)], [k])
        late = vault.problems(LISTING, date(2027, 1, 5), date(2027, 1, 5), date(2027, 1, 4))
        self.assertEqual(sorted(p.split(":")[0] for p in late), ["estimates", "fund_holdings", "fund_shares", "macro", "nport", "prices"])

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


class Funds(unittest.TestCase):
    def ishares(self, last="Dec 24, 2026"):
        cell = lambda *v: "<ss:Row>" + "".join(f"<ss:Cell><ss:Data ss:Type='String'>{x}</ss:Data></ss:Cell>" for x in v) + "</ss:Row>"  # noqa: E731
        return ('<?xml version="1.0"?><ss:Worksheet ss:Name="Holdings">' + cell("As Of", "x") + '</ss:Worksheet>'
                '<ss:Worksheet ss:Name="Historical">' + cell("As Of", "NAV per Share", "Ex-Dividends", "Shares Outstanding")
                + cell(last, "10.5", "--", "1,200,000") + cell("Dec 23, 2026", "10.0", "--", "1,000,000")
                + cell("Jan 02, 2020", "5.0", "--", "900,000") + cell("Dec 22, 2026", "--", "--", "--")
                + "</ss:Worksheet>").encode()

    def ssga(self):
        b = io.BytesIO()
        pd.DataFrame([["Fund Name:", "X"], [None, None], ["Date", "NAV", "Shares Outstanding", "Total Net Assets"],
                      ["24-Dec-2026", "100.5", "2000000", "201000000"], ["23-Dec-2026", "100.0", "2100000", "210000000"],
                      ["Past performance is not a reliable indicator"]]).to_excel(b, header=False, index=False)
        return b.getvalue()

    def collect(self, broken=(), last="Dec 24, 2026"):
        held = b"Fund Holdings as of,x\r\n\r\nTicker,Name\r\n" + b"AAA,Alpha\r\n" * 20

        def get(url):
            if any(b in url for b in broken):
                raise RuntimeError("refused")
            if "ishares" in url:
                return held if "component=holdings" in url else self.ishares(last)
            return b"PK" + b"0" * 6000 if "holdings-daily" in url else self.ssga()
        out = Path(tempfile.mkdtemp())
        return fund_files.main(["--out", str(out), "--stamp", "20261226T1117Z"], get=get), out

    def test_share_counts_and_holdings_are_stored(self):
        code, out = self.collect()
        self.assertEqual(code, 0)
        d = pd.read_csv(out / "fund_shares_20261226T1117Z.csv.gz")
        n = len(fund_files.ISHARES) + len(fund_files.SSGA)
        self.assertEqual((d.etf.nunique(), len(d)), (n, 2 * n))                          # old rows and rows without values are left out
        self.assertEqual(d[d.etf.eq("IWB")][["date", "nav", "shares"]].values.tolist(),
                         [["2026-12-23", 10.0, 1e6], ["2026-12-24", 10.5, 1.2e6]])
        self.assertEqual(d[d.etf.eq("XBI")].shares.tolist(), [2.1e6, 2e6])
        with tarfile.open(out / "fund_holdings_20261226T1117Z.tar.gz") as tar:
            self.assertEqual(len(tar.getnames()), n - 1)                                 # gold has none

    def test_gaps_turn_the_run_red_but_keep_the_rest(self):
        code, out = self.collect(broken=["ssga.com"])
        self.assertEqual((code, len(list(out.iterdir()))), (1, 2))
        self.assertEqual(self.collect(broken=["-xbi."])[0], 0)
        self.assertEqual(self.collect(last="Dec 23, 2026")[0], 0)
        old = date(2026, 12, 24) - fund_files.timedelta(days=30)
        with unittest.mock.patch.object(fund_files, "tidy", side_effect=lambda d, t, s: pd.DataFrame(
                {"etf": [t], "date": [old], "nav": [1.0], "shares": [1.0], "source": [s]})):
            self.assertEqual(self.collect()[0], 1)                                       # a page that stopped updating


class SecReports(unittest.TestCase):
    XML = b"""<edgarSubmission xmlns="u"><formData><genInfo><seriesId>S1</seriesId><repPdDate>2026-09-30</repPdDate></genInfo><fundInfo>
      <netAssets>1000.5</netAssets><mon1Flow redemption="3" reinvestment="1" sales="10"/>
      <mon2Flow redemption="N/A" reinvestment="N/A" sales="N/A"/><mon3Flow redemption="9" reinvestment="0" sales="4"/></fundInfo>
      <invstOrSecs><invstOrSec><name>Alpha</name><cusip>000000000</cusip><identifiers><isin value="IE00A"/></identifiers>
      <pctVal>60.0</pctVal><assetCat>EC</assetCat></invstOrSec><invstOrSec><name>Cash</name><pctVal>1</pctVal>
      <assetCat>STIV</assetCat></invstOrSec></invstOrSecs></formData></edgarSubmission>"""

    def test_nport(self):
        self.assertEqual(reports.nport(self.XML, "S1"), {
            "period": "2026-09-30", "net_assets": 1000.5, "net_flow": [8.0, None, -5.0],
            "equities": [["Alpha", "000000000", "IE00A", "60.0"]]})
        atom = ("<filing-date>2026-11-23</filing-date><filing-href>https://x/a/1/i.htm</filing-href>"
                "<filing-date>2026-05-23</filing-date><filing-href>https://x/a/2/i.htm</filing-href>")
        self.assertEqual(reports.filings(atom, "2026-08-18"), [("2026-11-23", "https://x/a/1")])

        def get(broken):
            def f(url):
                if url.endswith("mf.json"):
                    return json.dumps({"data": [[1, f"S{t}", "C", t] for t in reports.FUNDS]}).encode()
                if any(f"CIK=S{t}&" in url for t in broken):
                    raise RuntimeError("refused")
                if url.endswith("primary_doc.xml"):
                    return self.XML.replace(b"S1<", f"S{url.split('/')[-2]}<".encode())
                return atom.replace("/a/", f"/{url.split('CIK=S')[1].split('&')[0]}/").replace("/1/i", "/i").encode()
            return f
        for broken, code in ((reports.FUNDS[:5], 0), (reports.FUNDS[:20], 1)):
            out = Path(tempfile.mkdtemp())
            self.assertEqual(reports.run_nport(out, "20261226T1117Z", get(broken)), code)
            rows = [json.loads(x) for x in gzip.open(out / "nport_20261226T1117Z.jsonl.gz", "rt")]
            self.assertEqual(len(rows), len(reports.FUNDS) - len(broken))

    def test_reports_of_another_series_are_refused(self):
        for other in (b"<seriesId>S2</seriesId>", b"", b"<seriesId>S1</seriesId><seriesId>S2</seriesId>"):
            with self.assertRaises(reports.WrongSeries):
                reports.nport(self.XML.replace(b"<seriesId>S1</seriesId>", other), "S1")

        def get(url):
            if url.endswith("mf.json"):
                return json.dumps({"data": [[1, f"S{t}", "C", t] for t in reports.FUNDS]}).encode()
            t = url.split("CIK=S")[1].split("&")[0] if "CIK=S" in url else url.split("/")[-2]
            if url.endswith("primary_doc.xml"):
                return self.XML.replace(b"S1<", b"S2<" if t == "HACK" else f"S{t}<".encode())
            return f"<filing-date>2026-11-23</filing-date><filing-href>https://x/{t}/i.htm</filing-href>".encode()
        out = Path(tempfile.mkdtemp())
        self.assertEqual(reports.run_nport(out, "20261226T1117Z", get), 1)               # one is enough to turn the run red
        rows = [json.loads(x) for x in gzip.open(out / "nport_20261226T1117Z.jsonl.gz", "rt")]
        self.assertEqual({r["etf"] for r in rows}, set(reports.FUNDS) - {"HACK"})

    def data_set(self, filings, rows):
        """A 13F data set. filings: (accession, day, form, manager, amendment type[, amendment number]); rows: (accession, cusip, value, shares, type, put/call)."""
        p = Path(tempfile.mkdtemp()) / "x.zip"
        with zipfile.ZipFile(p, "w") as z:
            for name, head, body in (
                    ("SUBMISSION", "ACCESSION_NUMBER FILING_DATE SUBMISSIONTYPE CIK PERIODOFREPORT",
                     [(a, f"{d}-NOV-2026", k, c, "30-SEP-2026") for a, d, k, c, *_ in filings]),
                    ("COVERPAGE", "ACCESSION_NUMBER AMENDMENTNO AMENDMENTTYPE", [(f[0], (*f, "")[5], f[4]) for f in filings]),
                    ("INFOTABLE", "ACCESSION_NUMBER CUSIP VALUE SSHPRNAMT SSHPRNAMTTYPE PUTCALL",
                     [(*r, "SH", "")[:6] if len(r) == 4 else r for r in rows])):
                z.writestr(f"d/{name}.tsv", "".join("\t".join(map(str, r)) + "\n" for r in (head.split(), *body)))
        return p

    def test_13f_counts_managers_once_and_leaves_out_options(self):
        p = self.data_set([("a", 14, "13F-HR", 1, ""), ("b", 14, "13F-HR", 2, "")], [
            ("a", "00000000a", 10, 5), ("a", "00000000A", 20, 7), ("b", "A", 30, 8),                      # leading zeros dropped
            ("b", "00000000A", 9, 9, "SH", "Call"), ("b", "00000000A", 9, 9, "PRN", "")])
        self.assertEqual(reports.aggregate(p).values.tolist(), [["20260930", "00000000A", 20, 60, 2]])

    def test_13f_uses_each_managers_newest_report(self):
        p = self.data_set([
            ("a1", 12, "13F-HR", 1, ""), ("a2", 12, "13F-HR/A", 1, "RESTATEMENT"),                         # corrected the same day
            ("b1", 10, "13F-HR", 2, ""), ("b2", 11, "13F-HR/A", 2, "NEW HOLDINGS"),                        # an addition
            ("c1", 10, "13F-HR", 3, ""), ("c2", 11, "13F-HR/A", 3, "NEW HOLDINGS"), ("c3", 12, "13F-HR/A", 3, "RESTATEMENT"),
            ("d1", 10, "13F-HR", 4, "NEW HOLDINGS"),                                                       # an original with the box ticked
            ("e1", 10, "13F-HR", 5, ""), ("e2", 11, "13F-HR", 5, "")],                                     # sent twice
            [(a, "00000000A", 10 * n, n) for a, n in (("a1", 900), ("a2", 1), ("b1", 10), ("b2", 20), ("c1", 900), ("c2", 900),
                                                      ("c3", 100), ("d1", 1000), ("e1", 10000), ("e2", 10000))])
        self.assertEqual(reports.aggregate(p).values.tolist(), [["20260930", "00000000A", 11131, 111310, 5]])

    def test_13f_amendments_of_one_day_count_in_their_own_order(self):
        """Accession numbers start with the sender's id, so they do not tell which of two senders filed later."""
        p = self.data_set([
            ("9-1", 12, "13F-HR", 1, ""), ("1-1", 12, "13F-HR/A", 1, "RESTATEMENT", 1),
            ("9-2", 12, "13F-HR/A", 2, "RESTATEMENT", 9), ("1-2", 12, "13F-HR/A", 2, "NEW HOLDINGS", 10)],
            [(a, "00000000A", 10 * n, n) for a, n in (("9-1", 900), ("1-1", 1), ("9-2", 10), ("1-2", 100))])
        self.assertEqual(reports.aggregate(p).values.tolist(), [["20260930", "00000000A", 111, 1110, 2]])

    def test_13f_reference_price_gives_each_manager_one_vote(self):
        rows = [("odd", "00000000A", 1, 100)] * 12 + [(f"g{i}", "00000000A", 1000, 100) for i in range(11)]
        rows += [("odd", "00000000B", 10, 10 ** 6)]                                                        # hides the loss from the 5% limit
        t = reports.aggregate(self.data_set([(a, 10, "13F-HR", n, "") for n, a in enumerate(dict.fromkeys(r[0] for r in rows))], rows))
        self.assertEqual(t[t.cusip.eq("00000000A")].values.tolist(), [["20260930", "00000000A", 2300, 23000, 12]])

    def test_13f_shares_without_a_value_count_as_left_out(self):
        rows = [(f"g{i}", "00000000A", 1000, 100) for i in range(12)]
        filings = [(a, 10, "13F-HR", n, "") for n, a in enumerate([*(r[0] for r in rows), "x"])]
        for value in ("", "0", "none"):
            with self.assertRaisesRegex(ValueError, "no believable price"):
                reports.aggregate(self.data_set(filings, [*rows, ("x", "00000000A", value, 10 ** 6)]))
            self.assertEqual(reports.aggregate(self.data_set(filings, [*rows, ("x", "00000000A", value, 1)])).values.tolist(),
                             [["20260930", "00000000A", 1200, 12000, 12]])

    def test_13f_repairs_units_and_swapped_columns(self):
        price = {"A": 10, "B": 31, "C": 32, "D": 400, "E": 250}
        good = [(f"g{i}", c, p * 100, 100) for i in range(12) for c, p in price.items()]
        k = [("k", c, p * 5, 5000) for c, p in price.items()] + [("k", "X", 7, 1000)]      # thousands; nobody else holds X
        s = [("s", c, 700, price[c] * 700) for c in "ADE"]                                 # value and shares changed places
        m = [("m", c, p * 100, 100) for c, p in price.items() if c != "D"] + [("m", "D", 40, 100)]           # one row in thousands
        odd = [("o", "A", 5, 100)]                                                         # 200 times too cheap: left out
        names = [f"g{i}" for i in range(12)] + ["k", "s", "m", "o"]
        filings = [(a, 10, "13F-HR", n, "") for n, a in enumerate(names)]
        t = reports.aggregate(self.data_set(filings, good + k + s + m + odd)).set_index("cusip")
        for c, p in price.items():
            row = t.loc[c.zfill(9)]
            n = 6300 + (700 if c in "ADE" else 0)
            self.assertEqual((row.shares, row.value, row.holders), (n, p * n, 15 if c in "ADE" else 14), c)
        self.assertEqual(t.loc["00000000X", ["shares", "value"]].tolist(), [1000, 7000])

    def test_13f_with_too_many_unbelievable_prices_is_refused(self):
        rows = [(f"g{i}", "A", 1000, 100) for i in range(12)] + [("o", "A", 5, 100)]
        with self.assertRaises(ValueError):
            reports.aggregate(self.data_set([(a, 10, "13F-HR", n, "") for n, (a, *_) in enumerate(rows)], rows))

    def test_13f_tables_with_the_old_errors_are_made_again(self):
        page = unittest.mock.Mock(text='<a href="/f/01sep2026-30nov2026_form13f.zip">x</a>', content=b"")
        table = pd.DataFrame({"period": "20260930", "cusip": range(6000), "shares": 1, "value": 1, "holders": 1})
        for have, made in (("form13f_20261130.csv.gz", ["form13f_20261130_v2.csv.gz"]), ("form13f_20261130_v2.csv.gz", [])):
            out = Path(tempfile.mkdtemp())
            with unittest.mock.patch.object(reports, "get_with_retry", return_value=page), \
                    unittest.mock.patch.object(reports, "aggregate", return_value=table):
                self.assertEqual(reports.run_form13f(out, {have}, "20260831", None), 0)
            self.assertEqual([f.name for f in out.iterdir()], made)
        self.assertIsNone(vault.newest(["form13f/form13f_20261130.csv.gz"])["form13f"])

    def test_data_set_links(self):
        self.assertEqual(reports.data_sets('<a href="/f/01sep2026-30nov2026_form13f.zip">x</a><a href="/f/2023q4_form13f.zip">y</a>'),
                         {"20261130": "https://www.sec.gov/f/01sep2026-30nov2026_form13f.zip"})


class Workflow(unittest.TestCase):
    def test_writes_only_inside_the_vault(self):
        text = (ROOT / ".github" / "workflows" / "data_vault_weekly.yml").read_text(encoding="utf-8")
        self.assertIn("github.ref == 'refs/heads/master'", text)
        inside = ("$VAULT/", "$RUNNER_TEMP/", "data_system/public")
        moves = re.findall(r'rclone (copy|copyto) "[^"]*" "?([^"\s]*)', text)
        self.assertEqual(len(moves), 8)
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
