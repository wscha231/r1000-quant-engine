"""Weekly copy of what iShares and State Street publish about their funds: daily shares outstanding and holdings.

Private only: the sites allow personal use, not redistribution. Net creations are the change in shares times NAV.
iShares restates old shares and NAV after a split; State Street does not. State Street publishes only the newest
holdings, so a week that is missed cannot be collected later.

Run:  python data_system/collectors/fund_files.py --out <dir> --stamp 20261226T1117Z [--days 60]
"""
from __future__ import annotations

import argparse
import gzip
import io
import re
import sys
import tarfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import get_with_retry  # noqa: E402

ISHARES = dict(
    IYT=239501, ITA=239502, IYM=239503, IAI=239504, IYK=239505, IYC=239506, IYE=239507, IYF=239508, IYG=239509,
    IHF=239510, IYH=239511, ITB=239512, IYJ=239514, IAK=239515, IHI=239516, IEO=239517, IEZ=239518, IHE=239519,
    IYR=239520, IAT=239521, IYW=239522, IDU=239524, REM=239543, POWR=239653, RING=239654, PICK=239655, SLVP=239656,
    IBB=239699, SOXX=239705, IWB=239707, ICLN=239738, IGF=239746, IGM=239769, IDGT=239770, IGV=239771, XT=272532,
    IFRA=294315, ARTY=297905, IDRV=307332, IHAK=307352, IDNA=308878, IBLC=326614)
SSGA = ("CNRG GII GLD GNR HAIL KBE KCE KIE KRE MDY NANR RWR SPY XAR XBI XES XHB XHE XHS XITK XLB XLC XLE XLF XLI XLK "
        "XLP XLRE XLU XLV XLY XME XNTK XOP XPH XRT XSD XSW XTL XTN").split()
NO_HOLDINGS = {"GLD"}   # holds metal
I_URL = ("https://www.ishares.com/varnish-api/blk-one01-product-data/product-data/api/v1/get-fund-document"
         "?appType=PRODUCT_PAGE&appSubType=ISHARES&targetSite=us-ishares&locale=en_US&userType=individual"
         "&portfolioId={}&component={}")
S_URL = "https://www.ssga.com/library-content/products/fund-data/etfs/us/{}-us-en-{}.xlsx"
MIN_SHARE, MAX_LAG = 0.9, 7   # funds that must be complete; days their newest count may lag


def ishares_history(text: str) -> pd.DataFrame:
    sheet = re.search(r'<ss:Worksheet ss:Name="Historical".*?</ss:Worksheet>', text, re.S)
    rows = [re.findall(r"<ss:Data[^>]*>(.*?)</ss:Data>", r, re.S)
            for r in re.findall(r"<ss:Row.*?</ss:Row>", sheet[0], re.S)]
    k = next(i for i, r in enumerate(rows) if r and "As Of" in r[0])
    return pd.DataFrame([r[:len(rows[k])] for r in rows[k + 1:] if len(r) >= len(rows[k])], columns=rows[k])


def ssga_history(blob: bytes) -> pd.DataFrame:
    raw = pd.read_excel(io.BytesIO(blob), header=None, dtype=str)
    k = raw.index[raw[0].astype(str).str.strip().eq("Date")][0]
    return raw.iloc[k + 1:].set_axis([str(c).strip() for c in raw.loc[k]], axis=1)


def tidy(d: pd.DataFrame, etf: str, source: str) -> pd.DataFrame:
    col = {c.lower(): c for c in d.columns}
    nav, shares = (next(col[c] for c in col if c.startswith(p)) for p in ("nav", "shares outstanding"))
    num = lambda c: pd.to_numeric(d[c].astype(str).str.replace(",", ""), errors="coerce")  # noqa: E731
    out = pd.DataFrame({"etf": etf, "date": pd.to_datetime(d.iloc[:, 0], errors="coerce", format="mixed").dt.date,
                        "nav": num(nav), "shares": num(shares), "source": source})
    return out[out.shares.gt(0) & out.nav.gt(0)].dropna().drop_duplicates("date").sort_values("date")


def holdings_ok(etf: str, blob: bytes) -> bool:
    if etf in ISHARES:
        return b"\nTicker," in blob.replace(b"\r", b"") and blob.count(b"\n") > 15
    return blob[:2] == b"PK" and len(blob) > 5_000


def main(argv: list[str] | None = None, get=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--stamp", default=datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ"))
    ap.add_argument("--days", type=int, default=60, help="days of share counts to keep; the sources hold all of them")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    if get is None:
        s = requests.Session()
        s.headers["User-Agent"] = "Mozilla/5.0 (compatible; r1000-research)"
        get = lambda u: get_with_retry(s, u, throttle_s=0.5, timeout=90).content  # noqa: E731
    today = datetime.strptime(a.stamp[:8], "%Y%m%d").date()
    names = [*ISHARES, *SSGA]
    rows, held, bad, stale = [], {}, {}, []
    for t in names:
        try:
            if t in ISHARES:
                d = tidy(ishares_history(get(I_URL.format(ISHARES[t], "fundDownload")).decode("utf-8-sig", "replace")), t, "iShares")
            else:
                d = tidy(ssga_history(get(S_URL.format("navhist", t.lower()))), t, "SSGA")
            if (today - d.date.max()).days > MAX_LAG:
                stale.append(t)
            rows.append(d[d.date >= today - timedelta(days=a.days)])
        except Exception as exc:  # one fund must not stop the others
            bad[f"{t} shares"] = type(exc).__name__
        if t in NO_HOLDINGS:
            continue
        try:
            blob = get(I_URL.format(ISHARES[t], "holdings") if t in ISHARES else S_URL.format("holdings-daily", t.lower()))
            if not holdings_ok(t, blob):
                raise ValueError("not a holdings file")
            held[f"{t}.csv" if t in ISHARES else f"{t}.xlsx"] = blob
        except Exception as exc:
            bad[f"{t} holdings"] = type(exc).__name__
    if rows:
        with gzip.open(a.out / f"fund_shares_{a.stamp}.csv.gz", "wt") as f:
            pd.concat(rows).to_csv(f, index=False)
    if held:
        with tarfile.open(a.out / f"fund_holdings_{a.stamp}.tar.gz", "w:gz") as tar:
            for n, blob in held.items():
                info = tarfile.TarInfo(n)
                info.size = len(blob)
                tar.addfile(info, io.BytesIO(blob))
    fresh = len(rows) - len(stale)
    newest = max((d.date.max() for d in rows if len(d)), default=None)
    print(f"[fund_files] shares {len(rows)}/{len(names)} (fresh {fresh}, newest {newest}), "
          f"holdings {len(held)}/{len(names) - len(NO_HOLDINGS)}")
    for k, v in bad.items():
        print(f"[fund_files] failed: {k} ({v})")
    if stale:
        print(f"[fund_files] older than {MAX_LAG} days: {' '.join(stale)}")
    enough = fresh >= MIN_SHARE * len(names) and len(held) >= MIN_SHARE * (len(names) - len(NO_HOLDINGS))
    return 0 if enough else 1


if __name__ == "__main__":
    raise SystemExit(main())
