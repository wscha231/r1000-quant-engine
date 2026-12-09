"""Ticker -> SEC CIK, SIC industry code and Fama-French 12 sector (public SEC data).

Sources: www.sec.gov/files/company_tickers.json (current tickers) and
data.sec.gov/submissions/CIK##########.json (sic, sicDescription).
Output (public): public/identifiers/sec_company_profile.csv

Point-in-time note: SIC is the issuer's current code. Codes rarely change, but
treat the sector as a static label, not as a dated observation. Tickers absent
from SEC's current list (mostly delisted issuers) stay unmapped.

Run after verify_identifiers.py:  python data_system/collectors/sec_company_profile.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import PUBLIC, get_with_retry, record_status, sec_session  # noqa: E402

MAP = PUBLIC / "identifiers" / "cusip_ticker_map.csv"
OUT = PUBLIC / "identifiers" / "sec_company_profile.csv"

# Fama-French 12-industry definitions by SIC range (Ken French data library).
FF12 = {
    "NoDur": [(100, 999), (2000, 2399), (2700, 2749), (2770, 2799), (3100, 3199), (3940, 3989)],
    "Durbl": [(2500, 2519), (2590, 2599), (3630, 3659), (3710, 3711), (3714, 3714), (3716, 3716),
              (3750, 3751), (3792, 3792), (3900, 3939), (3990, 3999)],
    "Manuf": [(2520, 2589), (2600, 2699), (2750, 2769), (3000, 3099), (3200, 3569), (3580, 3629),
              (3700, 3709), (3712, 3713), (3715, 3715), (3717, 3749), (3752, 3791), (3793, 3799),
              (3830, 3839), (3860, 3899)],
    "Enrgy": [(1200, 1399), (2900, 2999)],
    "Chems": [(2800, 2829), (2840, 2899)],
    "BusEq": [(3570, 3579), (3660, 3692), (3694, 3699), (3810, 3829), (7370, 7379)],
    "Telcm": [(4800, 4899)],
    "Utils": [(4900, 4949)],
    "Shops": [(5000, 5999), (7200, 7299), (7600, 7699)],
    "Hlth": [(2830, 2839), (3693, 3693), (3840, 3859), (8000, 8099)],
    "Money": [(6000, 6999)],
}


def ff12(sic: object) -> str:
    try:
        code = int(str(sic))
    except (TypeError, ValueError):
        return ""
    for sector, ranges in FF12.items():
        if any(lo <= code <= hi for lo, hi in ranges):
            return sector
    return "Other"


def main() -> int:
    s = sec_session()
    listing = get_with_retry(s, "https://www.sec.gov/files/company_tickers.json").json()
    cik_of = {str(v["ticker"]).upper().replace(".", "-"): int(v["cik_str"]) for v in listing.values()}
    tickers = sorted(set(pd.read_csv(MAP, dtype=str).dropna(subset=["ticker"])["ticker"]))
    old = pd.read_csv(OUT, dtype=str) if OUT.exists() else pd.DataFrame(columns=["ticker"])
    known = set(old["ticker"])
    rows, failures = [], []
    for t in tickers:
        if t in known:
            continue
        cik = cik_of.get(t.upper())
        if cik is None:
            rows.append({"ticker": t, "cik": "", "sec_name": "", "sic": "", "sic_description": "", "ff12": ""})
            continue
        try:
            j = get_with_retry(s, f"https://data.sec.gov/submissions/CIK{cik:010d}.json", throttle_s=0.12).json()
        except Exception as exc:
            failures.append(f"{t}: {str(exc)[:120]}")
            continue
        rows.append({"ticker": t, "cik": str(cik), "sec_name": j.get("name", ""), "sic": str(j.get("sic") or ""),
                     "sic_description": j.get("sicDescription") or "", "ff12": ff12(j.get("sic"))})
    out = pd.concat([old, pd.DataFrame(rows)], ignore_index=True) if len(old) else pd.DataFrame(rows)
    out = out.sort_values("ticker").reset_index(drop=True)
    out.to_csv(OUT, index=False)
    record_status("sec_company_profile", tickers=len(out), with_sic=int((out["sic"].fillna("") != "").sum()),
                  by_ff12=out["ff12"].fillna("").value_counts().to_dict(), failures=failures[:20])
    print(f"tickers={len(out)} with_sic={(out['sic'].fillna('') != '').sum()} failures={len(failures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
