"""Verify security (CUSIP or ISIN) -> ticker by price: Yahoo raw close vs N-PORT implied price.

For every quarterly IWB holding, implied price = market value / shares. A
candidate ticker is accepted for a CUSIP when its unadjusted close on the
report date is within +-5% of the implied price in at least 80% of all
reported quarters and 80% of priced quarters. Multiple passing candidates
require share-class review. This retrospective check uses the supplied history.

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
TOLERANCE, MIN_MATCH_SHARE, MAX_STALE_DAYS = 0.05, 0.8, 5

# Security keys already present in the public N-PORT holdings. A price match
# cannot transfer equity through bankruptcy, a separation, or a class change.
EXCLUDED_TICKERS = {
    "165167107": {"CHK", "EXE"},     # Chesapeake before emergence
    "194014106": {"ENOV"},           # Colfax before separation
    "530307305": {"LBRDA"},          # Liberty Broadband C vs A
    "530307107": {"LBRDK"},          # Liberty Broadband A vs C
    "531229409": {"LSXMK", "LSXMB"}, # Liberty SiriusXM A
    "531229607": {"LSXMA", "LSXMB"}, # Liberty SiriusXM C
    "36164V305": {"GLIBA"},          # earlier GCI Liberty
    "30063P105": {"EXK"},            # Exact Sciences
    "09073M104": {"TE"},             # Bio-Techne
    "74051N102": {"PM"},             # Premier
    "ISIN:BMG475671050": {"INFO"},   # IHS Markit vs later symbol owner
}


def raw_close(df: pd.DataFrame) -> pd.Series:
    """Close as traded on each day: undo the split adjustment of later splits."""
    splits = df.get("Stock Splits", pd.Series(0.0, index=df.index)).replace(0, np.nan).fillna(1.0)
    later = splits[::-1].cumprod()[::-1].shift(-1).fillna(1.0)
    return (df["Close"] * later).dropna()


class ConflictingPriceHistory(ValueError):
    """A quote date has multiple closes or split factors."""

    def __init__(self, dates):
        super().__init__("conflicting observations on the same date")
        self.dates = dates.unique().sort_values()


def unique_price_dates(values):
    if not values.index.has_duplicates:
        return values
    duplicates = values[values.index.duplicated(keep=False)]
    counts = duplicates.groupby(level=0).nunique(dropna=False)
    if (counts.to_numpy() > 1).any():
        closes = values["Close"] if isinstance(values, pd.DataFrame) else values
        raise ConflictingPriceHistory(closes.index[np.isfinite(closes) & (closes > 0)])
    return values[~values.index.duplicated()]


def identifier_closes(frame):
    inputs = frame.filter(items=["Close", "Stock Splits"])
    return raw_close(unique_price_dates(inputs).sort_index())


def assess_candidates(key, reports, candidates, series):
    """Return the existing map fields for one security's reported quarters."""
    best = (0, 0)
    ticker = ""
    median_ratio = np.nan
    passing = []
    has_file = False
    conflicting_history = False
    conflicting_dates = False
    symbols = dict.fromkeys(symbol.strip().upper() for symbol in candidates if symbol.strip())
    excluded = EXCLUDED_TICKERS.get(key, ())
    for symbol in symbols:
        try:
            prices = series(symbol)
            if prices is not None:
                prices = unique_price_dates(prices)
        except ConflictingPriceHistory as error:
            has_file = True
            if len(error.dates) > 2:
                observed = error.dates.get_indexer(reports["as_of"], method="ffill",
                                                   tolerance=pd.Timedelta(days=MAX_STALE_DAYS))
                if (observed >= 0).any():
                    if symbol in excluded:
                        conflicting_history = True
                    else:
                        conflicting_dates = True
            continue
        if prices is None:
            continue
        has_file = True
        prices = prices[np.isfinite(prices) & (prices > 0)].sort_index()
        if prices.index.nunique() <= 2:
            continue
        quotes = prices.reindex(reports["as_of"], method="ffill",
                                tolerance=pd.Timedelta(days=MAX_STALE_DAYS))
        implied = reports["implied"].to_numpy(dtype=float)
        valid = np.isfinite(implied) & (implied > 0) & quotes.notna().to_numpy()
        if symbol in excluded:
            conflicting_history |= bool(valid.any())
            continue
        ratios = quotes.to_numpy()[valid] / implied[valid]
        matched = int(np.count_nonzero(np.isclose(ratios, 1, rtol=TOLERANCE, atol=1e-12)))
        priced = len(ratios)
        if priced and matched >= MIN_MATCH_SHARE * len(reports) and matched >= MIN_MATCH_SHARE * priced:
            passing.append(symbol)
        if (matched, priced) > best:
            ticker, best, median_ratio = symbol, (matched, priced), round(float(np.median(ratios)), 4)

    matched, priced = best
    if conflicting_dates:
        status, ticker = "PRICE_HISTORY_CONFLICT", ""
    elif len(passing) > 1:
        status, ticker = "CLASS_REVIEW", ""
    elif passing:
        status = "verified"
    elif matched:
        status = "partial"
    elif priced:
        status, ticker = "mismatch", ""
    elif conflicting_history:
        status = "IDENTITY_CONFLICT"
    else:
        status = "NO_HISTORY" if has_file else "no_price"
    return {"ticker": ticker, "status": status, "priced": priced, "matched": matched,
            "median_ratio": median_ratio}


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
            cache[t] = identifier_closes(pd.read_parquet(p)) if p.exists() else None
        return cache[t]

    rows = []
    for cusip, g in h.groupby("security_key"):
        src = cand.loc[cusip, "source"] if cusip in cand.index else "unmapped"
        candidates = cand.loc[cusip, "candidates"].split("|") if cusip in cand.index else []
        result = assess_candidates(cusip, g, candidates, series)
        rows.append({"security_key": cusip, "ticker": result["ticker"], "status": result["status"],
                     "source": src, "quarters": len(g), "priced": result["priced"],
                     "matched": result["matched"], "median_ratio": result["median_ratio"]})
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
