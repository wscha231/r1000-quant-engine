"""Point-in-time insider open-market buying from SEC Form 4 data sets (prereg/INSIDER_BUY_V1.md).

  python research/clean_v2/sec_insider.py fetch   # quarterly form345 zips (public SEC data)
  python research/clean_v2/sec_insider.py build   # insider transaction table, prints its SHA-256

Rules (fixed in the pre-registration):
- Original Form 4 filings only (DOCUMENT_TYPE "4"); usable from FILING_DATE + 1 day.
- Insiders are reporting owners whose relationship names Director or Officer; a filing counts only
  if it has at least one. Purchases: TRANS_CODE P with A; sales: S with D. Purchase value is
  shares x price, each transaction once, skipped when either is missing or not positive.
- B90 at t: purchase value filed in the 90 days before t (avail in (t-90d, t]) sums to >= $10,000.
- NPR180 at t: distinct insiders who bought (b) and sold (s) in the 180 days before t,
  (b - s) / (b + s); missing when b + s = 0.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import sys
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sec_earnings as se  # noqa: E402

STORE = se.PRIVATE / "sec_insider"
LISTING = "https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets"
FIRST = "2019q1"
TABLE = STORE / "insider_v1.csv"
BUILD_FILE = STORE / "insider_v1_build.json"
BUY_MIN_USD = 10_000.0


def quarter_links(html: str) -> dict[str, str]:
    """Quarter name ('2024q1') -> absolute URL, from the SEC listing page."""
    out = {}
    for path in re.findall(r'href="(/files/[^"]*?/(\d{4}q[1-4])_form345\.zip)"', html):
        out.setdefault(path[1], "https://www.sec.gov" + path[0])
    return out


def fetch() -> dict:
    s = se.sec_session()
    r = s.get(LISTING, timeout=60)
    r.raise_for_status()
    links = {q: u for q, u in quarter_links(r.text).items() if q >= FIRST}
    STORE.mkdir(parents=True, exist_ok=True)
    got = {}
    for q in sorted(links):
        out = STORE / f"{q}_form345.zip"
        if not out.exists():
            for attempt in range(4):
                resp = s.get(links[q], timeout=300)
                time.sleep(0.2)
                if resp.status_code == 200 and resp.content[:2] == b"PK":
                    tmp = out.with_suffix(".tmp")
                    tmp.write_bytes(resp.content)
                    tmp.replace(out)
                    break
                time.sleep(3 * (attempt + 1))
            else:
                raise SystemExit(f"[insider] download failed: {q}")
        got[q] = hashlib.sha256(out.read_bytes()).hexdigest()
        print(f"[insider] {q} {out.stat().st_size} {got[q][:12]}", flush=True)
    (STORE / "insider_v1_fetch.json").write_text(json.dumps(got, indent=1))
    return got


def _tsv(z: zipfile.ZipFile, name: str, cols: list[str]) -> pd.DataFrame:
    with z.open(name) as f:
        return pd.read_csv(f, sep="\t", usecols=cols, dtype=str, quoting=3, keep_default_na=False,
                           on_bad_lines="skip", encoding_errors="replace")


def quarter_rows(z: zipfile.ZipFile) -> pd.DataFrame:
    """One row per (filing, insider): issuer_cik, accn, avail, owner, buy_value, buy, sell."""
    sub = _tsv(z, "SUBMISSION.tsv", ["ACCESSION_NUMBER", "FILING_DATE", "DOCUMENT_TYPE", "ISSUERCIK"])
    sub = sub[sub.DOCUMENT_TYPE.str.strip() == "4"]
    own = _tsv(z, "REPORTINGOWNER.tsv", ["ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNER_RELATIONSHIP"])
    rel = own.RPTOWNER_RELATIONSHIP.str.lower()
    own = own[rel.str.contains("director") | rel.str.contains("officer")]
    tr = _tsv(z, "NONDERIV_TRANS.tsv", ["ACCESSION_NUMBER", "TRANS_CODE", "TRANS_ACQUIRED_DISP_CD",
                                         "TRANS_SHARES", "TRANS_PRICEPERSHARE"])
    code, ad = tr.TRANS_CODE.str.strip().str.upper(), tr.TRANS_ACQUIRED_DISP_CD.str.strip().str.upper()
    tr = tr.assign(is_buy=(code == "P") & (ad == "A"), is_sell=(code == "S") & (ad == "D"))
    tr = tr[tr.is_buy | tr.is_sell].copy()
    sh = pd.to_numeric(tr.TRANS_SHARES, errors="coerce")
    px = pd.to_numeric(tr.TRANS_PRICEPERSHARE, errors="coerce")
    val = sh * px
    tr["buy_value"] = np.where(tr.is_buy & (sh > 0) & (px > 0), val, 0.0)
    tr = tr[~tr.is_buy | (tr.buy_value > 0)]          # a purchase without a usable value is skipped
    per = tr.groupby("ACCESSION_NUMBER").agg(buy_value=("buy_value", "sum"), buy=("is_buy", "any"),
                                             sell=("is_sell", "any")).reset_index()
    df = sub.merge(per, on="ACCESSION_NUMBER").merge(own[["ACCESSION_NUMBER", "RPTOWNERCIK"]],
                                                    on="ACCESSION_NUMBER")
    filed = pd.to_datetime(df.FILING_DATE.str.strip(), format="%d-%b-%Y", errors="coerce")
    out = pd.DataFrame({"issuer_cik": df.ISSUERCIK.str.strip().str.zfill(10),
                        "accn": df.ACCESSION_NUMBER.str.strip(),
                        "avail": filed + pd.Timedelta(days=1),
                        "owner": df.RPTOWNERCIK.str.strip().str.zfill(10),
                        "buy_value": df.buy_value.astype(float), "buy": df.buy, "sell": df.sell})
    return out.dropna(subset=["avail"]).drop_duplicates(["accn", "owner"])


def build() -> tuple[pd.DataFrame, dict]:
    files = sorted(STORE.glob("*_form345.zip"))
    if not files:
        raise SystemExit("[insider] no data set files; run fetch first")
    parts, per_q = [], {}
    for p in files:
        with zipfile.ZipFile(p) as z:
            q = quarter_rows(z)
        per_q[p.name.split("_")[0]] = len(q)
        parts.append(q)
    tab = pd.concat(parts, ignore_index=True).drop_duplicates(["accn", "owner"])
    tab = tab.sort_values(["issuer_cik", "avail", "accn", "owner"]).reset_index(drop=True)
    covered = max(per_q)                                       # e.g. "2026q3"
    y, k = int(covered[:4]), int(covered[-1])
    stats = {"quarters": per_q, "rows": len(tab), "filings": int(tab.accn.nunique()),
             "issuers": int(tab.issuer_cik.nunique()),
             "last_covered_day": str((pd.Timestamp(year=y, month=3 * k, day=1) + pd.offsets.MonthEnd(0)).date())}
    return tab, stats


def write_table(tab: pd.DataFrame) -> str:
    buf = io.StringIO()
    tab.assign(avail=tab.avail.dt.strftime("%Y-%m-%d"), buy_value=tab.buy_value.map(lambda x: f"{x:.2f}"),
               buy=tab.buy.astype(int), sell=tab.sell.astype(int)).to_csv(buf, index=False, lineterminator="\n")
    data = buf.getvalue().encode()
    TABLE.parent.mkdir(parents=True, exist_ok=True)
    TABLE.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def load_table() -> pd.DataFrame:
    tab = pd.read_csv(TABLE, dtype={"issuer_cik": str, "accn": str, "owner": str}, parse_dates=["avail"])
    return tab.assign(buy=tab.buy.astype(bool), sell=tab.sell.astype(bool))


class InsiderLookup:
    """B90 and NPR180 at a signal date t, from filings usable in (t - window, t]."""

    def __init__(self, tab: pd.DataFrame, tmap: dict[str, str]):
        self.by_cik = {c: g.reset_index(drop=True) for c, g in tab.groupby("issuer_cik")}
        self.tmap = tmap

    def _window(self, tk: str, t: pd.Timestamp, days: int) -> pd.DataFrame | None:
        g = self.by_cik.get(self.tmap.get(tk, ""))
        if g is None:
            return None
        return g[(g.avail <= t) & (g.avail > t - pd.Timedelta(days=days))]

    def b90(self, t: pd.Timestamp, tickers) -> pd.Series:
        out = {}
        for tk in tickers:
            w = self._window(tk, t, 90)
            val = 0.0 if w is None else float(w.drop_duplicates("accn").buy_value.sum())
            out[tk] = 1.0 if val >= BUY_MIN_USD else 0.0
        return pd.Series(out, dtype=float)

    def npr180(self, t: pd.Timestamp, tickers) -> pd.Series:
        out = {}
        for tk in tickers:
            w = self._window(tk, t, 180)
            if w is None or w.empty:
                out[tk] = np.nan
                continue
            b, s = w[w.buy].owner.nunique(), w[w.sell].owner.nunique()
            out[tk] = (b - s) / (b + s) if b + s else np.nan
        return pd.Series(out, dtype=float)


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "build"
    if cmd == "fetch":
        fetch()
        return 0
    tab, stats = build()
    stats["sha256"] = write_table(tab)
    BUILD_FILE.write_text(json.dumps(stats, indent=1))
    print(f"[insider] {json.dumps(stats)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
