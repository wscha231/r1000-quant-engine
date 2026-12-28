"""Inputs of concentration_v1.py: small 13F portfolios and month-end prices of every CUSIP. Rules: prereg/CONCENTRATION_V1.md.

  python research/qqq_core/concentration_data.py <folder of SEC 13F zips> <folder of SEC fails-to-deliver zips>

Writes <store>/concentration_v1/{filings,holdings,prices}.parquet. Only public SEC files are read; no return is computed.
"""
from __future__ import annotations

import os
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

MOST = 50        # positions of the largest portfolio kept
LATE = pd.Timedelta(days=100)
COLUMNS = ["ACCESSION_NUMBER", "CUSIP", "VALUE", "SSHPRNAMT", "SSHPRNAMTTYPE", "PUTCALL"]


def folder() -> Path:
    return Path(os.environ["R1000_PRIVATE_DATA_DIR"]) / "concentration_v1"


# ---------------------------------------------------------------- 13F
def quarter(path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Original 13F-HR filings of one SEC file, and the long share positions of those with 3 to 50 of them."""
    with zipfile.ZipFile(path) as z:
        name = {Path(k).name.upper(): k for k in z.namelist()}
        s = pd.read_csv(z.open(name["SUBMISSION.TSV"]), sep="\t", dtype=str)
        s = s[s["SUBMISSIONTYPE"] == "13F-HR"]
        day = lambda c: pd.to_datetime(s[c], format="%d-%b-%Y")  # noqa: E731
        s = pd.DataFrame({"accession": s["ACCESSION_NUMBER"], "cik": s["CIK"], "period": day("PERIODOFREPORT"), "filed": day("FILING_DATE")})
        parts = []
        for c in pd.read_csv(z.open(name["INFOTABLE.TSV"]), sep="\t", chunksize=500_000, quoting=3, on_bad_lines="skip", usecols=COLUMNS,
                             dtype={k: str for k in COLUMNS}):
            c = c[(c["SSHPRNAMTTYPE"] == "SH") & c["PUTCALL"].isna() & c["ACCESSION_NUMBER"].isin(s["accession"])]
            parts.append(pd.DataFrame({"accession": c["ACCESSION_NUMBER"], "cusip": c["CUSIP"].str.strip().str.upper().str.zfill(9),
                                       "value": pd.to_numeric(c["VALUE"], errors="coerce"), "shares": pd.to_numeric(c["SSHPRNAMT"], errors="coerce")}))
    h = pd.concat(parts).groupby(["accession", "cusip"], as_index=False)[["value", "shares"]].sum()
    h = h[h["value"] > 0]
    n = h.groupby("accession")["cusip"].transform("size")
    return s, h.assign(n=n)[(n >= 3) & (n <= MOST)]


def originals(s: pd.DataFrame) -> pd.DataFrame:
    """The first original filing of each manager and quarter, if it came within 100 days."""
    s = s[(s["filed"] > s["period"]) & (s["filed"] <= s["period"] + LATE)]
    return s.sort_values(["filed", "accession"]).drop_duplicates(["cik", "period"]).reset_index(drop=True)


# ---------------------------------------------------------------- prices
def fails(path: Path) -> list[tuple[str, str, float]]:
    """(month, CUSIP, last price in the file). The price is the close of the day before the settlement date."""
    out = {}
    with zipfile.ZipFile(path) as z:
        for line in z.read(z.namelist()[0]).decode("latin-1").splitlines()[1:]:
            q = line.split("|")
            if len(q) >= 6 and len(q[1]) == 9:
                try:
                    p = float(q[5])
                except ValueError:
                    continue
                if p > 0:
                    out[q[1]] = p
    return [(path.name[8:14], c, p) for c, p in out.items()]


def factors(P: pd.DataFrame, holders: pd.DataFrame, store: pd.DataFrame) -> pd.DataFrame:
    """Growth of one dollar over each month. `store`: the same from adjusted closes, used where it has the CUSIP.

    The SEC prices are not adjusted for splits. When the holders' share counts moved by m in the quarter and the price by
    about 1/m in one month of it, that month was a split. `holders`: cik, cusip, pm (quarter-end), shares.
    """
    r = P / P.shift(1)
    x = holders.sort_values("pm")
    x = x.assign(before=x.groupby(["cik", "cusip"])["shares"].shift(), last=x.groupby(["cik", "cusip"])["pm"].shift())
    x = x[(x["last"] == x["pm"] - pd.offsets.MonthEnd(3)) & (x["before"] > 0) & (x["shares"] > 0)]
    x = x.assign(m=x["shares"] / x["before"]).groupby(["cusip", "pm"])["m"].agg(["median", "size"])
    x = x[(x["size"] >= 3) & (np.abs(np.log(x["median"])) > np.log(1.3))]
    for (c, pm), m in x["median"].items():
        if c in r:
            months = [d for d in pd.date_range(end=pm, periods=3, freq="ME") if d in r.index and r.at[d, c] > 0]
            fit = [d for d in months if abs(np.log(r.at[d, c] * m)) < 0.15]
            if len(fit) == 1:
                r.at[fit[0], c] *= m
    return pd.concat([r.drop(columns=r.columns.intersection(store.columns)),
                      store.reindex(r.index).combine_first(r[r.columns.intersection(store.columns)])], axis=1).clip(0.05, 4.0)


def main(filings: str, prices: str) -> int:
    out = folder()
    out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(2) as ex:
        got = list(ex.map(quarter, sorted(Path(filings).glob("*.zip"))))
    s = originals(pd.concat([a for a, _ in got]))
    h = pd.concat([b for _, b in got])
    h = h[h["accession"].isin(set(s["accession"]))].drop_duplicates(["accession", "cusip"]).merge(s, on="accession")
    s.to_parquet(out / "filings.parquet")
    h.to_parquet(out / "holdings.parquet")
    with ProcessPoolExecutor(2) as ex:
        rows = [x for r in ex.map(fails, sorted(Path(prices).glob("cnsfails*b.zip")), chunksize=4) for x in r]
    P = pd.DataFrame(rows, columns=["month", "cusip", "p"])
    P = P[P["cusip"].isin(set(h["cusip"]))].drop_duplicates(["month", "cusip"], keep="last").pivot(index="month", columns="cusip", values="p")
    P.index = pd.to_datetime(P.index, format="%Y%m") + pd.offsets.MonthEnd(0)
    P.sort_index().to_parquet(out / "prices.parquet")
    print("filings", len(s), "portfolios", h["accession"].nunique(), "months", len(P), "CUSIPs", P.shape[1], "gaps",
          [f"{d:%Y-%m}" for d in pd.date_range(P.index[0], P.index[-1], freq="ME") if d not in P.index])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:3]))
