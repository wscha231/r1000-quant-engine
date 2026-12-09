"""Verify security (CUSIP or ISIN) -> ticker by price: Yahoo raw close vs N-PORT implied price.

For every quarterly IWB holding, implied price = market value / shares. A
candidate ticker is accepted for a CUSIP when its unadjusted close on the
report date is within +-5% of the implied price in at least 80% of the
quarters it has prices for. This rejects reused tickers (a new issuer that took
an old symbol) and wrong OpenFIGI guesses without any licensed reference data.

Outputs (public, derived identifiers only, no prices):
- public/identifiers/cusip_ticker_map.csv        one row per security_key (CUSIP or ISIN:...)
- public/identifiers/quarterly_price_coverage.csv  index weight with verified prices
Run after sec_iwb_membership.py, openfigi_cusip_map.py and yahoo_prices.py.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import PRIVATE, PUBLIC, record_status, security_key  # noqa: E402

HOLDINGS = PUBLIC / "iwb_membership" / "iwb_nport_holdings.csv.gz"
CANDIDATES = PUBLIC / "identifiers" / "cusip_candidates.csv"
OUT = PUBLIC / "identifiers" / "cusip_ticker_map.csv"
COVERAGE = PUBLIC / "identifiers" / "quarterly_price_coverage.csv"
PRICES = PRIVATE / "prices_yahoo"
TOLERANCE, MIN_MATCH_SHARE, MAX_STALE_DAYS = 0.05, 0.8, 6


def raw_close(df: pd.DataFrame) -> pd.Series:
    """Close as traded on each day: undo the split adjustment of later splits."""
    splits = df.get("Stock Splits", pd.Series(0.0, index=df.index)).replace(0, np.nan).fillna(1.0)
    later = splits[::-1].cumprod()[::-1].shift(-1).fillna(1.0)
    return (df["Close"] * later).dropna()


def main() -> int:
    h = pd.read_csv(HOLDINGS, dtype={"cusip": str, "isin": str})
    h = h[(h["asset_cat"] == "EC") & (h["balance"] > 0)].copy()
    h["security_key"] = [security_key(c, i) for c, i in zip(h["cusip"], h["isin"])]
    h = h[h["security_key"] != ""]
    # one row per (security, report date): an amendment restates the same quarter
    h = h.sort_values("available_from_et").drop_duplicates(["security_key", "as_of_date"], keep="first")
    h["implied"] = h["value_usd"] / h["balance"]
    h["as_of"] = pd.to_datetime(h["as_of_date"])
    cand = pd.read_csv(CANDIDATES, dtype=str).fillna("").set_index("security_key")
    cache: dict[str, pd.Series | None] = {}

    def series(t: str) -> pd.Series | None:
        if t not in cache:
            p = PRICES / f"{t}.parquet"
            cache[t] = raw_close(pd.read_parquet(p)) if p.exists() else None
        return cache[t]

    rows = []
    for cusip, g in h.groupby("security_key"):
        src = cand.loc[cusip, "source"] if cusip in cand.index else "unmapped"
        best = None
        for t in (cand.loc[cusip, "candidates"].split("|") if cusip in cand.index else []):
            s = series(t) if t else None
            if s is None or s.empty:
                continue
            ratios = []
            for as_of, implied in zip(g["as_of"], g["implied"]):
                px = s[:as_of]
                ok = not px.empty and (as_of - px.index[-1]).days <= MAX_STALE_DAYS
                ratios.append(px.iloc[-1] / implied if ok else np.nan)
            r = np.array(ratios, dtype=float)
            score = (int((np.abs(r - 1) <= TOLERANCE).sum()), int(np.isfinite(r).sum()))
            if best is None or score > best[1]:
                best = (t, score, float(np.nanmedian(r)) if score[1] else np.nan)
        if best is None:
            rows.append({"security_key": cusip, "ticker": "", "status": "no_price", "source": src,
                         "quarters": len(g), "priced": 0, "matched": 0, "median_ratio": np.nan})
            continue
        t, (matched, priced), med = best
        status = ("verified" if priced and matched / priced >= MIN_MATCH_SHARE
                  else "partial" if matched else "mismatch")
        rows.append({"security_key": cusip, "ticker": t if status != "mismatch" else "", "status": status,
                     "source": src, "quarters": len(g), "priced": priced, "matched": matched,
                     "median_ratio": round(med, 4) if np.isfinite(med) else np.nan})
    m = pd.DataFrame(rows)
    names = h.sort_values("as_of").groupby("security_key").agg(last_name=("name", "last"),
                                                         first_as_of=("as_of_date", "min"),
                                                         last_as_of=("as_of_date", "max"))
    m = m.merge(names, left_on="security_key", right_index=True, how="left")
    m.to_csv(OUT, index=False)
    j = h.merge(m[["security_key", "status"]], on="security_key", how="left")
    j["ok"] = j["status"] == "verified"   # partial can be another issuer (e.g. CoreSite vs Cencora as COR)
    cov = j.groupby("as_of_date").apply(lambda x: pd.Series({
        "holdings": len(x), "holdings_priced": int(x["ok"].sum()),
        "weight_pct": round(x["pct"].sum(), 3), "weight_pct_priced": round(x.loc[x["ok"], "pct"].sum(), 3)}),
        include_groups=False)
    cov["weight_coverage"] = (cov["weight_pct_priced"] / cov["weight_pct"]).round(4)
    cov.to_csv(COVERAGE)
    record_status("cusip_ticker_verification", by_status=m["status"].value_counts().to_dict(),
                  weight_coverage_first=float(cov["weight_coverage"].iloc[0]),
                  weight_coverage_last=float(cov["weight_coverage"].iloc[-1]))
    print(m["status"].value_counts().to_dict())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
