"""Is data we do not have worth getting? Rules: prereg/DATA_VALUE_V1.md. RESEARCH ONLY.

  python research/qqq_core/data_value_v1.py run       # the registered test, once

Private input: DATA_VALUE_DIR with qvw.parquet and doc.csv (Open Source Asset Pricing, October 2026, CC BY 4.0), ff3.csv
(French monthly factors) and qqq.csv (month, ret).
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import pandas as pd

from library_v1 import describe, tstat

FIRST, LAST = "2007-01", "2025-12"
PASS_T, LONG_T, LEAST = 2.5, 1.0, 2
FAMILIES = {
    "estimates": ["REV6", "AnalystRevision", "FEPS", "fgr5yrLag", "EarningsForecastDisparity", "ForecastDispersion", "sfe",
                  "ChNAnalyst", "ChForecastAccrual", "ExclExp", "AnalystValue", "AOP"],
    "opinions": ["ChangeInRecommendation", "ConsRecomm", "UpRecomm", "DownRecomm"],
    "short_and_institutions": ["ShortInterest", "IO_ShortInterest", "Recomm_ShortInterest", "RIO_Disp", "RIO_MB", "RIO_Turnover",
                               "RIO_Volatility", "DelBreadth"],
    "options": ["CPVolSpread", "dCPVolSpread", "dVolCall", "dVolPut", "RIVolSpread", "SmileSlope", "skew1", "OptionVolume1", "OptionVolume2"],
    "customers_and_suppliers": ["CustomerMomentum", "iomom_cust", "iomom_supp"]}
RESULT = Path(__file__).resolve().parent / "results" / "data_value_v1.json"


def family(p: pd.DataFrame) -> pd.Series:
    """Mean over the signals of a family in the months with two or more."""
    return p.mean(axis=1).where(p.notna().sum(axis=1) >= LEAST).dropna()


def judge(spread: pd.Series, long: pd.Series) -> dict:
    h = len(spread) // 2
    g = {"spread_t": tstat(spread) >= PASS_T, "both_halves": min(spread.iloc[:h].mean(), spread.iloc[h:].mean()) > 0, "good_side_t": tstat(long) >= LONG_T}
    g = {k: bool(v) for k, v in g.items()}
    return {"worth_getting": all(g.values()), "gates": g}


def study(d: pd.DataFrame, names: list[str], market: pd.Series, qqq: pd.Series, ends: pd.Series) -> dict:
    d = d[d.signalname.isin(names)]
    wide = {k: d[d.port == p].pivot(index="month", columns="signalname", values="ret").loc[FIRST:LAST] / 100 for k, p in (("ls", "LS"), ("good", "05"))}
    ls, good = family(wide["ls"]), family(wide["good"])
    if ls.empty:
        return {"worth_getting": None, "not_judged": "fewer than two signals in the file", "in_file": list(wide["ls"].columns)}
    h = len(ls) // 2
    after = wide["ls"].copy()
    for c in after:
        after.loc[after.index <= f"{int(ends[c])}-12", c] = float("nan")       # only months after the paper's own sample
    return {**judge(ls, (good - market).dropna()), "spread": describe(ls), "first_half": describe(ls.iloc[:h]), "second_half": describe(ls.iloc[h:]),
            "since_2021": describe(ls.loc["2021-01":]), "good_side_minus_market": describe((good - market).dropna()),
            "good_side_minus_qqq": describe((good - qqq).dropna()), "after_the_papers": describe(family(after)),
            "months": [ls.index[0], ls.index[-1]], "signals": {c: describe(wide["ls"][c].dropna()) for c in wide["ls"]},
            "not_in_file": sorted(set(names) - set(wide["ls"].columns))}


def main() -> int:
    if RESULT.exists():
        raise SystemExit("already run once")
    f = Path(os.environ["DATA_VALUE_DIR"])
    d = pd.read_parquet(f / "qvw.parquet", columns=["signalname", "port", "date", "ret"])
    d["month"] = d.date.astype(str).str[:7]
    x = pd.read_csv(f / "ff3.csv", index_col=0)
    q = pd.read_csv(f / "qqq.csv", index_col=0).ret
    ends = pd.read_csv(f / "doc.csv").drop_duplicates("Acronym").set_index("Acronym").SampleEndYear
    out = {k: study(d, v, x.mkt + x.rf, q, ends) for k, v in FAMILIES.items()}
    out["inputs"] = {n: hashlib.sha256((f / n).read_bytes()).hexdigest() for n in ("qvw.parquet", "doc.csv")}
    RESULT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    for k in FAMILIES:
        print(k, json.dumps({a: b for a, b in out[k].items()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main() if sys.argv[1:] == ["run"] else 2)
