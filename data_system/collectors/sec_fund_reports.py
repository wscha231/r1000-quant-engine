"""Two SEC sources on where money goes. Public domain; stored privately with the rest of the vault.

nport:  monthly sales and redemptions (and equity holdings) that theme ETFs report on Form N-PORT. The only free
        flow figures for funds of First Trust, Global X, VanEck, Invesco and others. Known about two months late.
form13f: SEC's quarterly 13F data sets, added up by report period and CUSIP: shares, value, number of managers.
        Original reports only (no amendments), share positions only (no options). Usable from the filing date on.

Run:  python data_system/collectors/sec_fund_reports.py nport --out <dir> --stamp 20261226T1117Z
      python data_system/collectors/sec_fund_reports.py form13f --out <dir> --have <listing.txt> [--since 20261130]
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import get_with_retry, sec_session, utc_now  # noqa: E402

FUNDS = ("CIBR HACK BUG IHAK SMH SOXX SOXQ PSI FTXL IGV FDN PNQI SKYY CLOU WCLD AIQ XBI IBB PPH KBWB KRE KIE OIH XOP XLE "
         "TAN PBW QCLN ICLN GDX GDXJ XME URA NLR ITA XAR PPA PAVE GRID XRT XLI XLP XLY XLU IYZ QQQ").split()
SEC = "https://www.sec.gov"
F13_PAGE = f"{SEC}/data-research/sec-markets-data/form-13f-data-sets"
LOOKBACK_DAYS, MIN_SHARE = 130, 0.8
MIN_CUSIPS = 5_000


def tag(e: ET.Element) -> str:
    return e.tag.rsplit("}", 1)[-1]


def filings(atom: str, since: str) -> list[tuple[str, str]]:
    """(filing date, folder address) of the listed filings, newest first."""
    pairs = zip(re.findall(r"<filing-date>(.*?)</filing-date>", atom), re.findall(r"<filing-href>(.*?)</filing-href>", atom))
    return [(d, u.rsplit("/", 1)[0]) for d, u in pairs if d >= since]


class WrongSeries(ValueError):
    """The document is not, or not only, about the fund that was asked for."""


def nport(xml: bytes, series: str) -> dict:
    root = ET.fromstring(xml)
    if {(e.text or "").strip() for e in root.iter() if tag(e) == "seriesId"} != {series}:
        raise WrongSeries(series)
    first: dict[str, ET.Element] = {}
    for e in root.iter():
        first.setdefault(tag(e), e)

    def flow(k: int) -> float | None:
        try:
            m = first[f"mon{k}Flow"].attrib
            return float(m["sales"]) + float(m.get("reinvestment") or 0) - float(m["redemption"])
        except (KeyError, ValueError):   # absent or "N/A": unknown, not zero
            return None
    held = []
    for e in root.iter():
        if tag(e) == "invstOrSec":
            v = {tag(c): (c.text or "").strip() for c in e}
            if v.get("assetCat") == "EC":
                isin = next((c.get("value") for c in e.iter() if tag(c) == "isin"), None)
                held.append([v.get("name"), v.get("cusip"), isin, v.get("pctVal")])
    return {"period": first["repPdDate"].text, "net_assets": float(first["netAssets"].text),
            "net_flow": [flow(k) for k in (1, 2, 3)], "equities": held}


def run_nport(out: Path, stamp: str, get) -> int:
    ids = {row[3]: row[1] for row in json.loads(get(f"{SEC}/files/company_tickers_mf.json"))["data"]}
    since = str(datetime.strptime(stamp[:8], "%Y%m%d").date() - timedelta(days=LOOKBACK_DAYS))
    rows, seen, bad = [], set(), {}
    for t in FUNDS:
        try:
            atom = get(f"{SEC}/cgi-bin/browse-edgar?action=getcompany&CIK={ids[t]}&type=NPORT-P&dateb=&owner=include"
                       "&count=10&output=atom").decode("utf-8", "replace")
            for filed, folder in filings(atom, since):
                rows.append({"etf": t, "filed": filed, "source": folder, "fetched_at_utc": utc_now(),
                             **nport(get(f"{folder}/primary_doc.xml"), ids[t])})
                seen.add(t)
        except Exception as exc:  # one fund must not stop the others
            bad[t] = type(exc).__name__
    if rows:
        with gzip.open(out / f"nport_{stamp}.jsonl.gz", "wt") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
    print(f"[nport] funds {len(seen)}/{len(FUNDS)}, reports {len(rows)}, newest period {max((r['period'] for r in rows), default=None)}")
    for k, v in bad.items():
        print(f"[nport] failed: {k} ({v})")
    return 1 if "WrongSeries" in bad.values() or len(seen) < MIN_SHARE * len(FUNDS) else 0


def data_sets(html: str) -> dict[str, str]:
    """End date (YYYYMMDD) of the filing window -> address of the data set."""
    links = re.findall(r'href="([^"]*-(\d{2}[a-z]{3}\d{4})_form13f\.zip)"', html)
    return {datetime.strptime(d, "%d%b%Y").strftime("%Y%m%d"): (u if u.startswith("http") else SEC + u) for u, d in links}


def aggregate(path: Path) -> pd.DataFrame:
    with zipfile.ZipFile(path) as z:
        member = {n.rsplit("/", 1)[-1].upper(): n for n in z.namelist()}

        def read(name: str, cols: list[str]) -> pd.DataFrame:
            with z.open(member[name]) as f:
                return pd.read_csv(f, sep="\t", quoting=3, usecols=cols, dtype=str, encoding_errors="replace")
        sub = read("SUBMISSION.TSV", ["ACCESSION_NUMBER", "SUBMISSIONTYPE", "CIK", "PERIODOFREPORT"])
        info = read("INFOTABLE.TSV", ["ACCESSION_NUMBER", "CUSIP", "VALUE", "SSHPRNAMT", "SSHPRNAMTTYPE", "PUTCALL"])
    info = info[info.SSHPRNAMTTYPE.eq("SH") & info.PUTCALL.fillna("").eq("")]
    d = info.merge(sub[sub.SUBMISSIONTYPE.eq("13F-HR")], on="ACCESSION_NUMBER")
    d = d.assign(cusip=d.CUSIP.str.upper(), shares=pd.to_numeric(d.SSHPRNAMT, errors="coerce"),
                 value=pd.to_numeric(d.VALUE, errors="coerce"),
                 period=pd.to_datetime(d.PERIODOFREPORT, format="%d-%b-%Y").dt.strftime("%Y%m%d"))
    return d.groupby(["period", "cusip"]).agg(shares=("shares", "sum"), value=("value", "sum"), holders=("CIK", "nunique")).reset_index()


def run_form13f(out: Path, have: set[str], since: str, session) -> int:
    links = data_sets(get_with_retry(session, F13_PAGE).text)
    if not links:
        print("[form13f] no data sets found on the SEC page")
        return 1
    for end in sorted(links):
        name = f"form13f_{end}.csv.gz"
        if end < since or name in have:
            continue
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "set.zip"
            p.write_bytes(get_with_retry(session, links[end], timeout=300).content)
            table = aggregate(p)
        main_period = table[table.period.eq(table.period.value_counts().idxmax())]
        if len(main_period) < MIN_CUSIPS:
            raise ValueError(f"{name}: only {len(main_period)} securities")
        table.to_csv(out / name, index=False)
        print(f"[form13f] {name} rows {len(table)}, main period {main_period.period.iloc[0]}, securities {len(main_period)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["nport", "form13f"])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--stamp", default=datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ"))
    ap.add_argument("--have", type=Path, help="text file with the names already stored")
    ap.add_argument("--since", default="20261130")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    s = sec_session()
    if a.what == "nport":
        return run_nport(a.out, a.stamp, lambda u: get_with_retry(s, u).content)
    have = {Path(x.strip()).name for x in a.have.read_text().splitlines()} if a.have else set()
    return run_form13f(a.out, have, a.since, s)


if __name__ == "__main__":
    raise SystemExit(main())
