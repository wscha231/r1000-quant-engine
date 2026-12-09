"""Point-in-time Russell 1000 membership from iShares IWB N-PORT filings (SEC).

Each quarterly NPORT-P lists every IWB holding with CUSIP, ISIN, market value,
share balance and weight. The public availability clock is the EDGAR
ACCEPTANCE-DATETIME of the filing, not the report date: a backtest may use a
filing only from `available_from_et` onward (about 55-60 days after quarter end).

Output (public, committed): public/iwb_membership/iwb_nport_holdings.csv.gz
Run:  python data_system/collectors/sec_iwb_membership.py [--max-filings 100]
"""
from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import PRIVATE, PUBLIC, get_with_retry, record_status, sec_session, sha256_file  # noqa: E402

IWB_SERIES_ID = "S000004347"
OUT = PUBLIC / "iwb_membership" / "iwb_nport_holdings.csv.gz"
RAW = PRIVATE / "cache" / "sec_nport_iwb"
ARCHIVE_RE = re.compile(r"/Archives/edgar/data/(\d+)/(\d{18})/")
ACCEPT_RE = re.compile(r"(?:<|&lt;)ACCEPTANCE-DATETIME(?:>|&gt;)\s*(\d{14})")
COLUMNS = ["available_from_et", "as_of_date", "accession", "form", "cusip", "isin", "name",
           "title", "asset_cat", "pct", "value_usd", "balance"]


def _tag(el: ET.Element) -> str:
    return el.tag.split("}")[-1]


def list_filings(session, series_id: str, max_filings: int) -> list[dict[str, str]]:
    resp = get_with_retry(session, "https://www.sec.gov/cgi-bin/browse-edgar", params={
        "action": "getcompany", "CIK": series_id, "type": "NPORT-P", "dateb": "",
        "owner": "include", "count": "100", "output": "atom"})
    root = ET.fromstring(resp.text)
    out = []
    for entry in root.iter():
        if _tag(entry) != "entry":
            continue
        f = {_tag(e): (e.text or "").strip() for e in entry.iter()}
        form = (f.get("filing-type") or "").upper()
        m = ARCHIVE_RE.search(f.get("filing-href", ""))
        if form not in ("NPORT-P", "NPORT-P/A") or not m:
            continue
        cik, folder = m.group(1), m.group(2)
        acc = f"{folder[:10]}-{folder[10:12]}-{folder[12:]}"
        base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{folder}"
        out.append({"accession": acc, "form": form, "doc": f"{base}/primary_doc.xml",
                    "header": f"{base}/{acc}-index-headers.html"})
    return out[:max_filings]


def acceptance_et(header_text: str) -> str:
    m = ACCEPT_RE.search(header_text or "")
    if not m:
        return ""
    ts = pd.to_datetime(m.group(1), format="%Y%m%d%H%M%S").tz_localize("America/New_York")
    return ts.isoformat()


def parse_holdings(xml_text: str, series_id: str) -> tuple[str, list[dict]]:
    root = ET.fromstring(xml_text)
    series = {(e.text or "").strip().upper() for e in root.iter() if _tag(e) == "seriesId"}
    if series != {series_id}:
        raise ValueError(f"series mismatch: {sorted(series)}")
    rep = next(((e.text or "").strip() for e in root.iter() if _tag(e) == "repPdDate"), "")
    rows = []
    for inv in root.iter():
        if _tag(inv) != "invstOrSec":
            continue
        kids = {_tag(c): c for c in inv}

        def txt(k: str) -> str:
            return (kids[k].text or "").strip() if k in kids and kids[k].text else ""
        isin = ""
        if "identifiers" in kids:
            for c in kids["identifiers"].iter():
                if _tag(c) == "isin":
                    isin = c.attrib.get("value", "")
        rows.append({"cusip": txt("cusip"), "isin": isin, "name": txt("name"), "title": txt("title"),
                     "asset_cat": txt("assetCat"), "pct": float(txt("pctVal") or 0),
                     "value_usd": float(txt("valUSD") or 0), "balance": float(txt("balance") or 0)})
    return rep, rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-filings", type=int, default=100)
    args = ap.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    old = pd.read_csv(OUT, dtype=str) if OUT.exists() else pd.DataFrame(columns=COLUMNS)
    have = set(old["accession"].unique())
    s = sec_session()
    new_rows, failures = [], []
    for f in list_filings(s, IWB_SERIES_ID, args.max_filings):
        if f["accession"] in have:
            continue
        try:
            avail = acceptance_et(get_with_retry(s, f["header"]).text)
            raw = RAW / f"{f['accession']}.xml"
            if not raw.exists():
                raw.write_bytes(get_with_retry(s, f["doc"]).content)
            rep, rows = parse_holdings(raw.read_text(encoding="utf-8", errors="replace"), IWB_SERIES_ID)
            if not avail or not rep:
                raise ValueError("missing acceptance clock or report date")
        except Exception as exc:  # keep going; report at the end
            failures.append({"accession": f["accession"], "error": str(exc)[:200]})
            continue
        for r in rows:
            new_rows.append({"available_from_et": avail, "as_of_date": rep, "accession": f["accession"],
                             "form": f["form"], **r})
    parts = [x for x in (old, pd.DataFrame(new_rows, columns=COLUMNS)) if not x.empty]
    df = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=COLUMNS)
    df = df.sort_values(["available_from_et", "asset_cat", "cusip"]).reset_index(drop=True)
    df.to_csv(OUT, index=False, compression={"method": "gzip", "mtime": 0})
    eq = df[df["asset_cat"] == "EC"]
    record_status("sec_iwb_nport_membership", rows=len(df), filings=int(df["accession"].nunique()),
                  first_as_of=str(df["as_of_date"].min()), last_as_of=str(df["as_of_date"].max()),
                  last_available_from_et=str(df["available_from_et"].max()),
                  equity_cusips=int(eq["cusip"].nunique()), new_filings=len({r["accession"] for r in new_rows}),
                  failures=failures, sha256=sha256_file(OUT))
    print(f"filings={df['accession'].nunique()} new_rows={len(new_rows)} failures={len(failures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
