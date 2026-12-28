"""Do the signals chosen in LIBRARY_V1 beat QQQ inside the Nasdaq-100? Rules: prereg/LIBRARY_STOCKS_V1.md. RESEARCH ONLY.

  python research/qqq_core/library_stocks.py build <companyfacts.zip>   # company accounts -> private store
  python research/qqq_core/library_stocks.py check     # coverage, match with the library, noise; no return of the rule
  python research/qqq_core/library_stocks.py placebo 40 1   # random scores, draws and seed
  python research/qqq_core/library_stocks.py run       # the registered test, once

Private inputs: R1000_PRIVATE_DATA_DIR (part 2 store, clean_v2 extension store, library_stocks/ciks.json and ff3.csv) and LIBRARY_DIR.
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

START, SPLIT, END = "2012-12-31", "2019-12-31", "2026-12-18"
STEP, MIN_THEMES, STALE, LATE, MATCH = 2, 5, pd.Timedelta(days=230), pd.Timedelta(days=45), 0.5
RESULT = HERE / "results" / "library_stocks_v1.json"

FLOW = {"rev": m.REVENUE, "cfo": m.CASH_FLOW, "ni": ("NetIncomeLoss", "ProfitLoss"), "op": ("OperatingIncomeLoss",),
        "da": ("DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet", "DepreciationAndAmortization"),
        "rd": ("ResearchAndDevelopmentExpense",),
        "capex": ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"),
        "buy": ("PaymentsForRepurchaseOfCommonStock",), "sell": ("ProceedsFromIssuanceOfCommonStock", "ProceedsFromStockOptionsExercised")}
STOCK = {"at": ("Assets",), "equity": ("StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"),
         "ca": ("AssetsCurrent",), "cl": ("LiabilitiesCurrent",), "cash": ("CashAndCashEquivalentsAtCarryingValue",),
         "sti": ("ShortTermInvestments", "MarketableSecuritiesCurrent", "AvailableForSaleSecuritiesDebtSecuritiesCurrent", "AvailableForSaleSecuritiesCurrent"),
         "lti": ("MarketableSecuritiesNoncurrent", "LongTermInvestments", "AvailableForSaleSecuritiesDebtSecuritiesNoncurrent", "AvailableForSaleSecuritiesNoncurrent"),
         "dl": ("LongTermDebtNoncurrent", "LongTermDebt"), "ds": ("DebtCurrent", "LongTermDebtCurrent", "ShortTermBorrowings"),
         "inv": ("InventoryNet",), "ppe": ("PropertyPlantAndEquipmentNet",)}
ZERO = ("rd", "buy", "sell", "sti", "lti", "dl", "ds", "inv")      # not reported means none
# library name -> sign of the good side (the library's own)
SIGN = {"cop_at": 1, "cowc_gr1a": -1, "dbnetis_at": -1, "debt_gr3": -1, "dsale_dinv": 1, "ebitda_mev": 1, "fcf_me": 1,
        "fnl_gr1a": -1, "inv_gr1": -1, "inv_gr1a": -1, "ncoa_gr1a": -1, "netis_at": -1, "nfna_gr1a": 1, "niq_su": 1,
        "nncoa_gr1a": -1, "noa_at": -1, "noa_gr1a": -1, "oaccruals_at": -1, "oaccruals_ni": -1, "ocf_at": 1,
        "ppeinv_gr1a": -1, "resff3_12_1": 1, "ret_12_7": 1, "sale_me": 1}
LEFT_OUT = {"eq_dur", "ival_me", "mispricing_mgmt", "lnoa_gr1a", "seas_6_10an"}


def store() -> Path:
    return Path(os.environ["R1000_PRIVATE_DATA_DIR"]) / "library_stocks"


# ---------------------------------------------------------------- accounts
def merged(parts: list[dict]) -> dict:
    """Facts of one listed company that filed under several numbers, as one."""
    out: dict = {}
    for f in parts:
        for space in ("us-gaap", "dei"):
            for tag, x in f.get(space, {}).items():
                for unit, rows in x["units"].items():
                    out.setdefault(space, {}).setdefault(tag, {"units": {}})["units"].setdefault(unit, []).extend(rows)
    return out


def company(facts: dict, name: str) -> pd.DataFrame | None:
    """One row per period end: trailing-year flows and balances, all known on day `avail` (the last of the items present)."""
    g = facts.get("us-gaap", {})
    raw = lambda k: g.get(k, {}).get("units", {}).get("USD", [])  # noqa: E731
    parts = {}
    for k, tags in FLOW.items():
        p = [m.ttm(m.first_filed(raw(x))) for x in tags if raw(x)]
        if p:
            parts[k] = m.first_public(p)
    for k, tags in STOCK.items():
        p = [f[f.start.isna()][["end", "val", "avail"]] for f in (m.first_filed(raw(x)) for x in tags if raw(x))]
        if p:
            parts[k] = m.first_public(p)
    if "at" not in parts or not ({"ni", "cfo"} & set(parts)):
        return None
    out = parts["at"].rename(columns={"val": "at", "avail": "a_at"})
    for k, v in parts.items():
        if k != "at":
            out = out.merge(v.rename(columns={"val": k, "avail": "a_" + k}), on="end", how="left")
    days = [c for c in out if c.startswith("a_")]
    for c in days:                                                  # an item first shown long after the balance sheet is left empty
        out.loc[out[c] > out.a_at + LATE, [c, c[2:]]] = [pd.NaT, np.nan]
    out["avail"] = out[days].max(axis=1)
    for k in list(FLOW) + list(STOCK):
        if k not in out:
            out[k] = np.nan
    return out.drop(columns=days).assign(name=name).sort_values("end").reset_index(drop=True)


def shares(facts: dict, name: str) -> pd.DataFrame | None:
    rows = facts.get("dei", {}).get("EntityCommonStockSharesOutstanding", {}).get("units", {}).get("shares", [])
    if not rows:
        return None
    d = pd.DataFrame(rows)[["end", "filed", "val"]]
    d = d.drop_duplicates(["filed", "end"], keep="last")
    d["avail"] = pd.to_datetime(d.filed) + pd.Timedelta(days=1)
    return d.assign(name=name)[["name", "avail", "val"]]


def _job(a):
    path, group = a
    acc, sh = [], []
    with zipfile.ZipFile(path) as z:
        have = set(z.namelist())
        for name, ciks in group:
            f = [json.loads(z.read(f"CIK{c}.json")).get("facts", {}) for c in ciks if f"CIK{c}.json" in have]
            if f:
                f = merged(f)
                acc.append(company(f, name))
                sh.append(shares(f, name))
    return [x for x in acc if x is not None], [x for x in sh if x is not None]


def build(path: str) -> int:
    """ciks.json: {"n100": {symbol: [cik, ...]}, "r1000": {ticker: [cik, ...]}}."""
    c = json.loads((store() / "ciks.json").read_text())
    jobs = sorted({tuple(v) for g in c.values() for v in g.values()})
    jobs = [("+".join(v), v) for v in jobs]
    with ProcessPoolExecutor(4) as ex:
        got = list(ex.map(_job, [(path, jobs[k::64]) for k in range(64)]))
    a, s = (pd.concat([x for g in got for x in g[k]], ignore_index=True) for k in (0, 1))
    a.to_parquet(store() / "accounts.parquet")
    s.to_parquet(store() / "shares.parquet")
    print("companies", a.name.nunique(), "rows", len(a), "with shares", s.name.nunique())
    return 0


# ---------------------------------------------------------------- signals
def signals(d: pd.DataFrame) -> pd.DataFrame:
    """Accounting signals per company and period. Lags are the row 350-380 days (or three years) earlier; public when both are."""
    d = d.sort_values(["name", "end"], kind="stable").reset_index(drop=True)
    d[list(ZERO)] = d[list(ZERO)].fillna(0.0)
    d["rev"] = d.rev.where(d.rev > 0)
    d["at"] = d["at"].where(d["at"] > 0)
    d["che"], d["debt"] = d.cash + d.sti, d.dl + d.ds
    d["ebitda"], d["oacc"] = d.op + d.da, d.ni - d.cfo
    d["noa"] = d.equity + d.debt - d.che - d.lti
    d["cowc"] = (d.ca - d.che) - (d.cl - d.ds)
    d["ncoa"] = d["at"] - d.ca - d.lti
    d["nncoa"] = d.ncoa - (d["at"] - d.equity - d.cl - d.dl)
    d["nfna"], d["ppeinv"] = d.sti + d.lti - d.debt, d.ppe + d.inv

    def back(days: int, tol: int) -> pd.DataFrame:
        k = pd.DataFrame({"name": d.name, "key": d.end - pd.Timedelta(days=days), "row": np.arange(len(d))}).sort_values("key", kind="stable")
        r = d.assign(e0=d.end).sort_values("e0", kind="stable")
        z = pd.merge_asof(k, r, left_on="key", right_on="e0", by="name", direction="nearest", tolerance=pd.Timedelta(days=tol))
        return z.sort_values("row").reset_index(drop=True)

    y, y3 = back(365, 15), back(1096, 20)
    x = pd.DataFrame({"name": d.name, "end": d.end})
    x["cop_at"] = (d.ebitda + d.rd - d.oacc) / d["at"]
    x["ocf_at"] = d.cfo / d["at"]
    x["oaccruals_at"], x["oaccruals_ni"] = d.oacc / d["at"], d.oacc / d.ni.abs().where(d.ni != 0)
    for k, c in (("cowc_gr1a", "cowc"), ("dbnetis_at", "debt"), ("fnl_gr1a", "debt"), ("inv_gr1a", "inv"), ("ncoa_gr1a", "ncoa"),
                 ("nfna_gr1a", "nfna"), ("nncoa_gr1a", "nncoa"), ("noa_gr1a", "noa"), ("ppeinv_gr1a", "ppeinv")):
        x[k] = (d[c] - y[c]) / d["at"]
    x["noa_at"] = d.noa / y["at"]
    x["netis_at"] = (d.sell - d.buy + d.debt - y.debt) / d["at"]
    x["inv_gr1"] = d.inv / y.inv.where(y.inv > 0) - 1
    x["inv_gr1a"] = x.inv_gr1a.where((d.inv > 0) | (y.inv > 0))
    x["dsale_dinv"] = d.rev / y.rev - 1 - x.inv_gr1
    x["debt_gr3"] = d.debt / y3.debt.where(y3.debt > 0) - 1
    # last quarter's profit less the one a year earlier = change of the twelve-month sum
    q = d.groupby("name").ni.diff().where(d.groupby("name").end.diff().dt.days.between(80, 100))
    g = q.groupby(d.name)
    past = g.shift(1).groupby(d.name).rolling(8, min_periods=6)
    x["niq_su"] = (q - past.mean().droplevel(0)) / past.std().droplevel(0)
    for c in ("rev", "ebitda", "debt", "che"):
        x["_" + c] = d[c]
    x["_fcf"] = d.cfo - d.capex.fillna(0.0)
    x["avail"] = d.avail.groupby(d.name).cummax()
    return x.replace([np.inf, -np.inf], np.nan)


def asof(x: pd.DataFrame, names: list[str], t: pd.Timestamp) -> pd.DataFrame:
    """The newest period that was public at the close of day t and is not older than 230 days."""
    z = x[(x.avail <= t) & (x.end >= t - STALE)].drop_duplicates("name", keep="last").set_index("name")
    return z.reindex(names)


def price_signals(M: pd.DataFrame, factors: pd.DataFrame, t: pd.Timestamp) -> pd.DataFrame:
    """M: month-end total-return levels up to the month of t. factors: monthly market, size and value returns."""
    out = pd.DataFrame(index=M.columns, columns=["ret_12_7", "resff3_12_1"], dtype=float)
    if len(M) >= 13:
        out["ret_12_7"] = M.iloc[-8] / M.iloc[-13] - 1
    if len(M) >= 38:
        r = M.pct_change(fill_method=None).iloc[-37:-1]            # 36 months, the latest one left out
        F = factors.reindex(r.index)
        if F.notna().all().all():
            X = np.column_stack([np.ones(36), F[["mkt", "smb", "hml"]].to_numpy()])
            ok = r.columns[r.notna().all()]
            y = r[ok].sub(F.rf, axis=0).to_numpy()
            e = (y - X @ np.linalg.lstsq(X, y, rcond=None)[0])[-11:]
            out.loc[ok, "resff3_12_1"] = e.sum(0) / e.std(0, ddof=1)
    return out


def caps(weight: pd.Series, price: pd.Series, sh: pd.Series) -> pd.Series:
    """Company value from the index weight; the level comes from shares x price of the middle company."""
    k = (sh * price / weight).replace([np.inf, -np.inf], np.nan).dropna()
    return weight * k.median()


def table(x: pd.DataFrame, px: pd.DataFrame, cap: pd.Series) -> pd.DataFrame:
    """All 24 signals, turned so that high is good. x, px and cap share one index of names."""
    s = x[[c for c in SIGN if c in x]].copy()
    s["fcf_me"], s["sale_me"] = x._fcf / cap, x._rev / cap
    ev = cap + x._debt - x._che
    s["ebitda_mev"] = x._ebitda / ev.where(ev > 0)
    s[["ret_12_7", "resff3_12_1"]] = px
    return s[list(SIGN)].mul(pd.Series(SIGN)).astype(float)


def score(s: pd.DataFrame, themes: pd.Series) -> pd.Series:
    """Percentile per signal, mean within a theme, mean over the themes (five or more), percentile again: 0..1, middle 0.5."""
    r = (s.rank() - 0.5) / s.notna().sum()
    g = r.T.groupby(themes.reindex(r.columns).to_numpy()).mean().T
    x = g.mean(axis=1).where(g.notna().sum(axis=1) >= MIN_THEMES)
    return (x.round(12).rank() - 0.5) / x.notna().sum()


def tilt(w: pd.Series, p: pd.Series) -> pd.Series:
    """Index weight plus up to two average weights for the best and minus up to two for the worst; never below zero."""
    x = (w + STEP * (2 * p.reindex(w.index).fillna(0.5) - 1) / len(w)).clip(lower=0.0)
    return x / x.sum()


# ---------------------------------------------------------------- inputs
def themes() -> pd.Series:
    return pd.read_csv(Path(os.environ["LIBRARY_DIR"]) / "clusters.csv").set_index("characteristic").cluster


def factors() -> pd.DataFrame:
    f = pd.read_csv(store() / "ff3.csv", index_col=0)
    f.index = pd.PeriodIndex(f.index, freq="M")
    return f


def latest(s: pd.DataFrame, names: list[str], t: pd.Timestamp) -> pd.Series:
    return s[s.avail <= t].drop_duplicates("name", keep="last").set_index("name").val.reindex(names)


def base() -> dict:
    c = json.loads((store() / "ciks.json").read_text())
    return {"x": signals(pd.read_parquet(store() / "accounts.parquet")).sort_values(["name", "end"], kind="stable"),
            "sh": pd.read_parquet(store() / "shares.parquet").sort_values(["name", "avail"], kind="stable"),
            "id": {g: {k: "+".join(v) for k, v in d.items()} for g, d in c.items()}, "f": factors(), "themes": themes()}


def month_levels(levels: pd.DataFrame, t: pd.Timestamp) -> pd.DataFrame:
    z = levels.loc[:t]
    z = z.groupby(z.index.to_period("M")).last()
    return z.iloc[-38:]


def rate(B: dict, group: str, names: list[str], levels: pd.DataFrame, price: pd.Series, weight: pd.Series, t: pd.Timestamp) -> pd.DataFrame:
    ids = [B["id"][group].get(n, "-") for n in names]
    x, sh = asof(B["x"], ids, t).set_axis(names), latest(B["sh"], ids, t).set_axis(names)
    return table(x, price_signals(month_levels(levels[names], t), B["f"], t), caps(weight.reindex(names), price.reindex(names), sh))


# ---------------------------------------------------------------- Nasdaq-100 account
class Tilt:
    """Stands in for part2.pick: target weights at the close of trading day i."""

    def __init__(self, D: dict, B: dict, draw=None):
        import part2_data
        self.D, self.B, self.draw, self.company, self.log = D, B, draw, part2_data.COMPANY, {}
        self.levels = D["tr"].where(D["live"])

    def lines(self, V, i):
        v = V.iloc[i]
        w = v[v > 0] / v[v > 0].sum()
        comp = pd.Series([self.company.get(s, s) for s in w.index], index=w.index)
        cw = w.groupby(comp).sum()
        return w, comp, cw, {c: w[comp == c].idxmax() for c in cw.index}

    def score(self, V, i):
        w, comp, cw, lead = self.lines(V, i)
        t, names = self.D["cal"][i], [lead[c] for c in cw.index]
        s = rate(self.B, "n100", names, self.levels, self.D["traded"].iloc[i], cw.set_axis(names), t)
        return score(s, self.B["themes"]).set_axis(cw.index), s

    def __call__(self, D, V, i):
        w, comp, cw, _ = self.lines(V, i)
        if self.draw is not None:
            p = pd.Series(self.draw.permutation((np.arange(len(cw)) + 0.5) / len(cw)), cw.index)
        else:
            p = self.score(V, i)[0]
        x = tilt(cw, p)
        self.log[i] = (p, cw, x)
        return w * comp.map(x / cw), [], list(cw.index), cw


def nasdaq():
    import part2
    import part2_data
    part2.START, part2.SPLIT, part2.END = START, SPLIT, END
    part2.WINDOWS = {"full": (START, END), "first": (START, SPLIT), "second": (SPLIT, END)}
    D = part2_data.build()
    return part2, D, part2_data.index_values(D)


# ---------------------------------------------------------------- match with the library in the Russell 1000
def replica(B: dict, last: str = "2024-11-30") -> pd.DataFrame:
    """Month -> good third minus bad third, value weighted, for every signal, from 2016-03 to the month after `last`."""
    import analyst_v1
    import bt
    A, C, V, P, _, members, _, h = analyst_v1.load(with_events=False)
    L, out = A.ffill(), {}
    days = [t for t in members if t <= pd.Timestamp(last)]
    for t in days:
        names = analyst_v1.tradable(A, C, V, P, members[t], t)
        w = bt.membership_at(h, t)[1].reindex(names).dropna()
        s = rate(B, "r1000", list(w.index), A, P.loc[t], w, t)
        n = L.index[L.index.to_period("M") == t.to_period("M") + 1][-1]
        ret = L.loc[n, w.index] / L.loc[t, w.index] - 1
        row = {}
        for k in s:
            p = s[k].rank(pct=True)
            hi, lo = p[p > 2 / 3].index, p[p <= 1 / 3].index
            row[k] = np.average(ret[hi], weights=w[hi]) - np.average(ret[lo], weights=w[lo]) if min(len(hi), len(lo)) >= 10 else np.nan
        out[f"{t.to_period('M') + 1}"] = row
    return pd.DataFrame(out).T


def check() -> int:
    import library_v1 as lib
    B = base()
    us = lib.load(Path(os.environ["LIBRARY_DIR"]), "2024-12")[0]
    mine, cl = replica(B), B["themes"]
    a, b = lib.combine(mine, list(SIGN), cl), lib.combine(us, list(SIGN), cl).reindex(mine.index)
    each = {k: round(float(mine[k].corr(us[k].reindex(mine.index))), 2) for k in SIGN}
    print(json.dumps({"months": len(mine), "match_with_library": round(float(a.corr(b)), 3), "needed": MATCH, "each_signal": each}))
    p2, D, V = nasdaq()
    T, rows = Tilt(D, B), []
    first = D["cal"].get_loc(START)
    for i in [first - 1] + [i for i in p2.month_ends(D["cal"]) if i > first][::6]:
        p, s = T.score(V, i)
        cw = T.lines(V, i)[2]
        rows.append({"day": D["cal"][i].date(), "companies": len(cw), "scored": int(p.notna().sum()), "weight_scored": round(float(cw[p.notna()].sum()), 3),
                     "signals": round(float(s.notna().mean().mean()), 2), "moved": round(float((tilt(cw, p) - cw).abs().sum() / 2), 3)})
    print(pd.DataFrame(rows).to_string())
    return 0


def placebo(n: int = 40, seed: int = 0) -> int:
    """Random scores through the same account. Split over processes with different seeds."""
    p2, D, V = nasdaq()
    for k in range(n):
        p2.pick = Tilt(D, {}, np.random.default_rng([20261225, seed, k]))
        r = p2.case(D, V, START)[0]
        print(json.dumps([r["skill"]["t"], r["skill"]["difference_vol"], r["decision"]["verdict"], r["skill"]["excess_per_year"], r["traded_per_year"]]), flush=True)
    return 0


def run() -> int:
    if RESULT.exists():
        raise SystemExit("already run once")
    B = base()
    p2, D, V = nasdaq()
    p2.pick = T = Tilt(D, B)
    out, full = p2.case(D, V, START)
    y = lambda s: s.groupby(s.index.year).last() / s.groupby(s.index.year).last().shift().fillna(s.iloc[0]) - 1  # noqa: E731
    a, q = y(full["navs"]["strategy_25bp"]), y(full["navs"]["QQQ_25bp"])
    out["years"] = {str(k): [round(float(a[k]), 4), round(float(q[k]), 4)] for k in a.index}
    out["weight_moved"] = float(np.mean([(x - cw).abs().sum() / 2 for _, cw, x in T.log.values()]))
    import library_v1 as lib
    r = lib.combine(replica(B, "2026-10-30"), list(SIGN), B["themes"])
    out["russell_1000_reference"] = {"2016-03..2026-11": lib.describe(r), "2025-01..2026-11": lib.describe(r.loc["2025-01":])}
    RESULT.write_text(json.dumps(out, indent=1, default=float) + "\n", encoding="utf-8")
    pd.DataFrame(full["navs"]).to_csv(store() / "nav.csv")
    print(json.dumps(out, indent=1, default=float))
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    raise SystemExit(build(a[1]) if a[:1] == ["build"] else {"check": check, "placebo": placebo, "run": run}[a[0]](*map(int, a[1:])))
