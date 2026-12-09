"""Macro, rates, liquidity and credit series from FRED's public CSV endpoint (no key).

Each series carries a redistribution class:
- public:  U.S. government source marked public domain on FRED (Treasury, Fed
           Board, BLS, BEA, Census, DOL). Written to public/macro_fred/ and committed.
- private: copyrighted or third-party licensed (ICE BofA spreads, Cboe VIX,
           Chicago Fed indexes, ...). Written to the private store only.

Point-in-time: FRED serves the CURRENT vintage. Daily market series (rates,
breakevens) are not revised and are safe as of their date + 1 business day.
Monthly/weekly statistics (CPI, payrolls, claims, NFCI) ARE revised: use them
only with the release lag in the catalog, or through ALFRED vintages.

Run:  python data_system/collectors/fred_macro.py
"""
from __future__ import annotations

import io
import sys
import time
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import PRIVATE, PUBLIC, record_status  # noqa: E402

# id: (group, redistribution)
SERIES: dict[str, tuple[str, str]] = {
    "DGS10": ("rates", "public"), "DGS2": ("rates", "public"), "DGS3MO": ("rates", "public"),
    "DTB3": ("rates", "public"), "DFF": ("rates", "public"), "DFII10": ("rates", "public"),
    "T10Y2Y": ("rates", "public"), "T10Y3M": ("rates", "public"),
    "T5YIE": ("inflation_expectations", "public"), "T10YIE": ("inflation_expectations", "public"),
    "WALCL": ("liquidity", "public"), "WTREGEN": ("liquidity", "public"), "WRESBAL": ("liquidity", "public"),
    "M2SL": ("liquidity", "public"), "DTWEXBGS": ("dollar", "public"),
    "ICSA": ("labor", "public"), "CCSA": ("labor", "public"), "UNRATE": ("labor", "public"),
    "PAYEMS": ("labor", "public"), "CPIAUCSL": ("inflation", "public"), "CPILFESL": ("inflation", "public"),
    "PCEPILFE": ("inflation", "public"), "INDPRO": ("activity", "public"), "RSAFS": ("activity", "public"),
    "RRPONTSYD": ("liquidity", "private"), "SAHMREALTIME": ("labor", "private"),
    "NFCI": ("financial_conditions", "private"), "ANFCI": ("financial_conditions", "private"),
    "NFCICREDIT": ("financial_conditions", "private"), "STLFSI4": ("financial_conditions", "private"),
    "BAMLH0A0HYM2": ("credit", "private"), "BAMLC0A0CM": ("credit", "private"),
    "VIXCLS": ("volatility", "private"),
}


def fetch(series_id: str) -> pd.DataFrame:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
    for attempt in range(3):
        try:
            r = requests.get(url, timeout=60)
            r.raise_for_status()
            df = pd.read_csv(io.StringIO(r.text))
            df.columns = ["date", "value"]
            df["value"] = pd.to_numeric(df["value"], errors="coerce")
            return df.dropna()
        except Exception:
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"FRED fetch failed: {series_id}")


def main() -> int:
    pub, priv = PUBLIC / "macro_fred", PRIVATE / "macro_fred"
    pub.mkdir(parents=True, exist_ok=True)
    priv.mkdir(parents=True, exist_ok=True)
    summary, failures = {}, []
    for sid, (group, cls) in SERIES.items():
        try:
            df = fetch(sid)
        except Exception as exc:
            failures.append(f"{sid}: {exc}")
            continue
        (pub if cls == "public" else priv).joinpath(f"{sid}.csv").write_text(df.to_csv(index=False), encoding="utf-8")
        summary[sid] = {"group": group, "class": cls, "rows": len(df),
                        "first": str(df["date"].iloc[0]), "last": str(df["date"].iloc[-1])}
        time.sleep(0.5)
    record_status("fred_macro", series=summary, failures=failures)
    print(f"series={len(summary)} failures={len(failures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
