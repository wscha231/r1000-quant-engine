"""Point-in-time company measures and the monthly panel of leaders_v1.py. Rules: prereg/LEADERS_V1.md. RESEARCH ONLY.

  python research/qqq_core/leaders_data.py build <companyfacts.zip>     # -> <store>/leaders_v1/fundamentals.parquet

Every value is the one first filed for its period, and carries the day it became public. Nothing here is published.
"""
from __future__ import annotations

import json
import os
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "clean_v2")]
import masters_v1 as m  # noqa: E402

FLOW = {"rev": m.REVENUE, "cfo": m.CASH_FLOW,
        "capex": ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"),
        "gp": ("GrossProfit",), "cost": ("CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold"),
        "op": ("OperatingIncomeLoss",), "ni": ("NetIncomeLoss", "ProfitLoss"), "rd": ("ResearchAndDevelopmentExpense",)}
STOCK = {"assets": ("Assets",),
         "equity": ("StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest")}
FUNDAMENTAL = ["growth", "accel_q", "accel_y", "gm", "d_gm", "opm", "d_opm", "nim", "d_nim", "cfom", "d_cfom", "fcfm", "gpa",
               "cfoa", "roe", "rdcf", "rda", "inv", "opgrow"]
PRICE = ["lo52", "hi52", "r12_1", "r6", "r1", "vol"]
VALUE = ["ps", "ey", "fy"]
FEATURES = FUNDAMENTAL + PRICE + ["size"] + VALUE
STALE = pd.Timedelta(days=230)


def store() -> Path:
    return Path(os.environ["R1000_PRIVATE_DATA_DIR"]) / "leaders_v1"


# ---------------------------------------------------------------- filings
def company(facts: dict, cik: str) -> pd.DataFrame | None:
    """One row per period end: trailing-year flows and balances, each with a_<item> = the day it was first public."""
    g = facts.get("us-gaap", {})
    raw = lambda k: g.get(k, {}).get("units", {}).get("USD", [])  # noqa: E731
    parts = {}
    for k, tags in FLOW.items():
        p = [m.ttm(m.first_filed(raw(x))) for x in tags if raw(x)]
        if len(p) > 1:
            p.append(m.ttm(m.first_filed(sum((raw(x) for x in tags), []))))
        if p:
            parts[k] = m.first_public(p)
    if "rev" not in parts:
        return None
    for k, tags in STOCK.items():
        p = [f[f.start.isna()][["end", "val", "avail"]] for f in (m.first_filed(raw(x)) for x in tags if raw(x))]
        if p:
            parts[k] = m.first_public(p)
    out = None
    for k, v in parts.items():
        v = v.rename(columns={"val": k, "avail": "a_" + k})
        out = v if out is None else out.merge(v, on="end", how="outer")
    return out.sort_values("end").assign(cik=cik)


def _job(a: tuple[str, list[str]]) -> pd.DataFrame:
    out = []
    with zipfile.ZipFile(a[0]) as z:
        have = set(z.namelist())
        for c in a[1]:
            if f"CIK{c}.json" in have:
                out.append(company(json.loads(z.read(f"CIK{c}.json"))["facts"], c))
    return pd.concat([x for x in out if x is not None])


def build(path: str) -> int:
    ciks = sorted(pd.read_parquet(m.fundamentals_file()).cik.unique())
    with ProcessPoolExecutor(4) as ex:
        d = pd.concat(ex.map(_job, [(path, ciks[k::48]) for k in range(48)])).reset_index(drop=True)
    store().mkdir(parents=True, exist_ok=True)
    d.to_parquet(store() / "fundamentals.parquet")
    print(d.shape, d.cik.nunique())
    return 0


# ---------------------------------------------------------------- measures
def measures(d: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """measure -> (cik, end, val, avail). A ratio is public when its last input is."""
    d = d.sort_values(["end", "cik"], kind="stable").reset_index(drop=True)
    for k in list(FLOW) + list(STOCK):
        if k not in d:
            d[k], d["a_" + k] = np.nan, pd.NaT
        d["a_" + k] = pd.to_datetime(d["a_" + k])
    fill = d.gp.isna() & d.rev.notna() & d.cost.notna()
    d.loc[fill, "gp"] = d.rev[fill] - d.cost[fill]
    d.loc[fill, "a_gp"] = d.loc[fill, ["a_rev", "a_cost"]].max(axis=1)

    def back(days: int, tol: int) -> np.ndarray:
        k = d[["cik", "end"]].assign(key=d.end - pd.Timedelta(days=days), row=np.arange(len(d))).sort_values("key", kind="stable")
        r = d[["cik", "end"]].rename(columns={"end": "e0"}).assign(j=np.arange(len(d), dtype=float)).sort_values("e0", kind="stable")
        z = pd.merge_asof(k, r, left_on="key", right_on="e0", by="cik", direction="nearest", tolerance=pd.Timedelta(days=tol))
        return z.sort_values("row").j.to_numpy()

    year, quarter = back(365, 15), back(91, 12)

    def at(v, j) -> pd.Series:
        """The value in the row of the earlier period, empty where there is none."""
        v = pd.Series(v).reset_index(drop=True)
        ok = ~np.isnan(j)
        o = pd.Series(np.nan if v.dtype.kind == "f" else pd.NaT, index=v.index, dtype=v.dtype)
        o[ok] = v.to_numpy()[j[ok].astype(int)]
        return o

    out = {}

    def add(name: str, val, days: list) -> None:
        last = pd.concat([pd.Series(x).reset_index(drop=True) for x in days], axis=1).max(axis=1, skipna=False)
        x = pd.DataFrame({"cik": d.cik, "end": d.end, "val": pd.Series(val), "avail": last})
        out[name] = x.replace([np.inf, -np.inf], np.nan).dropna()

    late = lambda *a: pd.concat(a, axis=1).max(axis=1, skipna=False)  # noqa: E731
    rev = d.rev.where(d.rev > 0)
    rev0, a_rev0 = at(rev, year), at(d.a_rev, year)
    g, a_g = rev / rev0 - 1, late(d.a_rev, a_rev0)
    add("growth", g, [a_g])
    add("accel_q", g - at(g, quarter), [a_g, at(a_g, quarter)])
    add("accel_y", g - at(g, year), [a_g, at(a_g, year)])
    for n, c in (("gm", "gp"), ("opm", "op"), ("nim", "ni"), ("cfom", "cfo")):
        v, a = d[c] / rev, late(d["a_" + c], d.a_rev)
        add(n, v, [a])
        add("d_" + n, v - at(v, year), [a, at(a, year)])
    spend, a_spend = d.capex.fillna(0.0), d.a_capex.where(d.capex.notna()).fillna(d.a_cfo)
    add("fcfm", (d.cfo - spend) / rev, [d.a_cfo, a_spend, d.a_rev])
    add("gpa", d.gp / d.assets, [d.a_gp, d.a_assets])
    add("cfoa", d.cfo / d.assets, [d.a_cfo, d.a_assets])
    add("roe", (d.ni / d.equity.where(d.equity > 0)).clip(-1, 1), [d.a_ni, d.a_equity])
    rd, a_rd = d.rd.fillna(0.0), d.a_rd.fillna(d.a_assets)
    add("rdcf", (d.cfo + rd) / d.assets, [d.a_cfo, a_rd, d.a_assets])
    add("rda", rd / d.assets, [a_rd, d.a_assets])
    add("inv", d.assets / at(d.assets, year) - 1, [d.a_assets, at(d.a_assets, year)])
    add("opgrow", (d.op - at(d.op, year)) / rev0, [d.a_op, at(d.a_op, year), a_rev0])
    add("_logrev", np.log(rev), [d.a_rev])
    add("_ni", d.ni, [d.a_ni])
    add("_fcf", d.cfo - spend, [d.a_cfo, a_spend])
    return out


def asof(tables: dict, ciks: list[str], t: pd.Timestamp) -> pd.DataFrame:
    """The newest period of each measure that was public by day t and not older than 230 days."""
    out = pd.DataFrame(index=range(len(ciks)))
    for n, x in tables.items():
        z = x[(x.avail <= t) & (x.end >= t - STALE)].sort_values(["cik", "end", "avail"], kind="stable")
        out[n] = z.drop_duplicates("cik", keep="last").set_index("cik").val.reindex(ciks).to_numpy()
    return out


# ---------------------------------------------------------------- panel
def price_measures(W: pd.DataFrame, i: int, names: list[str]) -> pd.DataFrame:
    """From month-end levels up to row i only."""
    w = W.iloc[max(0, i - 12): i + 1][names]
    last, x = w.iloc[-1], pd.DataFrame(index=names)
    if len(w) < 13:
        return x.reindex(columns=PRICE)
    x["lo52"], x["hi52"] = last / w.min(), last / w.max()
    x["r12_1"], x["r6"], x["r1"] = w.iloc[-2] / w.iloc[0], last / w.iloc[-7], last / w.iloc[-2]
    x["vol"] = np.log(w / w.shift()).std()
    return x.where(w.notna().sum() >= 11)[PRICE]


def month(A: pd.DataFrame, W: pd.DataFrame, tables: dict, names: list[str], size: pd.Series, cik: dict, t: pd.Timestamp) -> pd.DataFrame:
    """Everything known at the close of day t for the names that could be bought."""
    x = asof(tables, [cik.get(c, "-") for c in names], t)
    x.index = names
    x["size"] = size.reindex(names)
    x["ps"], x["ey"], x["fy"] = x["_logrev"] - np.log(x["size"]), x["_ni"] / x["size"], x["_fcf"] / x["size"]
    return x.join(price_measures(W, W.index.get_loc(t), names))[FEATURES]


if __name__ == "__main__":
    raise SystemExit(build(sys.argv[2]) if sys.argv[1:2] == ["build"] and len(sys.argv) == 3 else 2)
