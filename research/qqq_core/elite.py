"""Stocks that move like QQQ, picked by a model that is taught only on the past. Rules: prereg/ELITE_V1.md. RESEARCH ONLY.

  python research/qqq_core/elite.py build     # private table from the stock-level file
  python research/qqq_core/elite.py dev       # the rule on 1974-1994 only; nothing later is read
  python research/qqq_core/elite.py run       # the registered test, 1995-01 to 2025-11, once

Private input: ELITE_DIR with wide.parquet (Open Source Asset Pricing, October 2026, signed_predictors_dl_wide, CC BY 4.0),
returns.parquet and sizes.parquet (leaders_long.py build), and monthly returns in qqq.csv, sp500.csv (S&P 500 with dividends)
and nasdaq.csv (Nasdaq Composite to 1985-10, Nasdaq-100 after). Needs lightgbm.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from leaders_long import compare, cost, growth  # noqa: E402

FIRST, MIDDLE, LAST, DEV = "1995-01", "2010-07", "2025-11", ("1974-01", "1994-12")
TAUGHT, TOP, LIKE = 1000, 500, 150
# stocks held, sold outside this place, money by size to this power, largest first purchase as a share of the account
SHAPE = {"elite": (20, 40, 0.0, 0.075), "wide": (60, 90, 1.0, 0.15)}
HORIZONS, PENALTY, ROUNDS = (1, 3, 6, 12), (0.01, 0.1, 1.0), 100
TREES = dict(objective="regression", learning_rate=0.05, num_leaves=16, min_data_in_leaf=1000, feature_fraction=0.4, bagging_fraction=0.6,
             bagging_freq=1, lambda_l2=10.0, max_bin=31, seed=7, deterministic=True, force_row_wise=True, num_threads=1, verbose=-1)
SKILL_T, EXTRA = 2.5, 0.01
RESULT = HERE / "results" / "elite_v1.json"
SHARED: dict = {}               # the table, read by the learning processes
# signals of the library that can be rebuilt today from prices and SEC filings (rank correlation 0.75 or more on six dates)
SIGNALS = """Mom12m Mom6m IntMom Mom12mOffSeason MomSeasonShort MomSeason MomSeason06YrPlus MomOffSeason MomOffSeason06YrPlus LRreversal
MRreversal ResidualMomentum High52 Beta BetaFP RealizedVol MaxRet ReturnSkew Illiquidity DolVol VolMkt VolumeTrend Coskewness AnnouncementReturn
BMdec AM cfp SP EntMult NetPayoutYield Leverage BookLeverage GP RoE roaq AssetGrowth InvestPPEInv Investment grcapx NOA dNoa ChNWC ChNNCOA ChInv
DelCOA DelCOL DelEqu DelFINL GrLTNOA ShareIss1Y ShareIss5Y XFIN NetEquityFinance CompositeDebtIssuance Accruals TotalAccruals PctAcc
EarningsSurprise RevenueSurprise GrSaleToGrInv RD ChTax OPLeverage""".split()


def folder() -> Path:
    return Path(os.environ["ELITE_DIR"])


# ---------------------------------------------------------------- table
def build() -> None:
    """Every month the 1,000 largest companies with a year of prices: signals as ranks from -1 to 1, a missing one is 0."""
    import pyarrow.parquet as pq
    f = folder()
    size = pd.read_parquet(f / "sizes.parquet")
    size.columns = size.columns.astype(int)
    d = pq.read_table(f / "wide.parquet", columns=["permno", "yyyymm", "Mom12m"]).to_pandas()
    d["row"] = np.arange(len(d))
    d["month"] = (d.yyyymm // 100).astype(int).astype(str) + "-" + (d.yyyymm % 100).astype(int).astype(str).str.zfill(2)
    d = d[d.Mom12m.notna() & (d.month >= "1963-01")]
    i, j = size.index.astype(str).get_indexer(d.month), size.columns.get_indexer(d.permno.astype(int))
    d["size"] = np.where((i >= 0) & (j >= 0), size.to_numpy()[i, j], np.nan)
    d = d[d["size"] > 0]
    d["place"] = d.groupby("month")["size"].rank(ascending=False, method="first").astype(int)
    d = d[d.place <= TAUGHT]
    x = pd.concat([pq.read_table(f / "wide.parquet", columns=SIGNALS[k:k + 8]).to_pandas().iloc[d.row.to_numpy()].astype("float32")
                   for k in range(0, len(SIGNALS), 8)], axis=1)
    x = pd.concat([d[["month", "permno", "size", "place"]].astype({"permno": int}), as_ranks(x, d.month)], axis=1)
    x.sort_values(["month", "place"]).reset_index(drop=True).to_parquet(f / "elite.parquet")
    print("rows", len(x), "months", x.month.min(), x.month.max())


def as_ranks(x: pd.DataFrame, month) -> pd.DataFrame:
    g = x.groupby(np.asarray(month))
    return ((2 * g.rank() - 1) / g.transform("count") - 1).fillna(0.0).astype("float32")


def load(last: str) -> dict:
    """Nothing after `last` is kept, neither returns nor signals."""
    x = pd.read_parquet(folder() / "elite.parquet", filters=[("month", "<=", last)])
    r = pd.read_parquet(folder() / "returns.parquet")
    r.columns, r.index = r.columns.astype(int), r.index.astype(str)
    return table(x, r.loc[:min(last, LAST)], pd.read_csv(folder() / "nasdaq.csv", index_col=0).ret.loc[:last])


def table(x: pd.DataFrame, r: pd.DataFrame, nasdaq: pd.Series) -> dict:
    ids, months = np.sort(x.permno.unique()), sorted(x.month.unique())
    d = {"Z": x[[c for c in x if c in SIGNALS]].to_numpy("float32"), "m": np.searchsorted(months, x.month), "p": np.searchsorted(ids, x.permno),
         "size": x["size"].to_numpy(float), "place": x.place.to_numpy(), "months": months, "ids": ids}
    d["first"] = np.searchsorted(d["m"], np.arange(len(months) + 1))
    r = r.reindex(columns=ids)
    d["R"], d["hard"] = (pd.DataFrame(ends(r.to_numpy(), *a), r.index).reindex(months).to_numpy() for a in ((0.0, -0.5), (-0.3, -1.0)))
    d["market"] = by_size(d, d["place"] <= TOP)
    d["like"] = likeness(r.reindex(months).to_numpy(), pd.Series(d["market"], months), nasdaq.reindex(months))[d["m"], d["p"]]
    return d


def ends(r: np.ndarray, flat: float, fallen: float) -> np.ndarray:
    """The first missing month after a known one: `fallen` if the stock had halved in six months, otherwise `flat`.

    A stock that comes back later is treated the same way: on that day nobody knew."""
    a, known = r.copy(), np.isfinite(r)
    sums = np.cumsum(np.where(known, np.log1p(np.where(known, r, 0.0).clip(-0.9999)), 0.0), axis=0)
    halved = np.zeros(r.shape, bool)
    halved[6:] = sums[6:] - sums[:-6] < np.log(0.5)
    t, j = np.nonzero(known[:-1] & ~known[1:])
    a[t + 1, j] = np.where(halved[t, j], fallen, flat)
    return a


def by_size(d: dict, chosen: np.ndarray, power: float = 1.0) -> np.ndarray:
    """Return of month t for the stocks chosen a month earlier, weighted by market value (power 0: equal money)."""
    out = np.full(len(d["months"]), np.nan)
    for t in range(len(out) - 1):
        k = np.arange(d["first"][t], d["first"][t + 1])[chosen[d["first"][t]:d["first"][t + 1]]]
        v = d["R"][t + 1, d["p"][k]]
        if len(k) >= 20 and np.isfinite(v).any():
            out[t + 1] = np.average(np.nan_to_num(v), weights=d["size"][k] ** power)
    return out


def likeness(r: np.ndarray, market: pd.Series, nasdaq: pd.Series) -> np.ndarray:
    """Slope on Nasdaq minus market beside the market, last 60 months with at least 24 known."""
    out, gap = np.full(r.shape, np.nan, "float32"), (nasdaq - market).to_numpy()
    X = np.column_stack([np.ones(len(r)), market.to_numpy(), gap])
    have = np.isfinite(X).all(1)
    for t in range(len(r)):
        w = np.arange(max(0, t - 59), t + 1)
        w = w[have[w]]
        if len(w) < 24 or w[-1] != t:
            continue
        ok = np.isfinite(r[w])
        s = np.flatnonzero(ok.sum(0) >= 24)
        A = np.einsum("ti,tj,ts->sij", X[w], X[w], ok[:, s].astype(float))
        b = np.einsum("ti,ts->si", X[w], np.where(ok[:, s], r[w][:, s], 0.0))
        out[t, s] = np.linalg.solve(A, b[..., None])[:, 2, 0]
    return out


def near(d: dict) -> np.ndarray:
    """The 150 of the 500 largest that move most like the Nasdaq."""
    x = pd.Series(np.where(d["place"] <= TOP, d["like"], np.nan))
    return (x.groupby(d["m"]).rank(ascending=False, method="first") <= LIKE).to_numpy()


# ---------------------------------------------------------------- learning
def target(d: dict, h: int) -> np.ndarray:
    """Return of the next h months beyond stocks of similar size and likeness, in units of the month's spread, limited to 3.

    Money of a stock that ends earns the average of all stocks. Empty while the h months are not over."""
    R, T, y = d["R"], len(d["months"]), np.full(len(d["m"]), np.nan)
    for t in range(T - h):
        a, b = d["first"][t], d["first"][t + 1]
        v = R[t + 1:t + h + 1][:, d["p"][a:b]]
        if np.isfinite(v).any(1).all():
            y[a:b] = np.prod(1 + np.where(np.isfinite(v), v, np.nanmean(v, axis=1, keepdims=True)), axis=0) - 1
    size = np.digitize(d["place"], [201, 501])
    q = pd.Series(d["like"]).groupby([d["m"], size]).rank(pct=True).to_numpy()
    q = np.where(np.isfinite(q), np.minimum(np.nan_to_num(q) * 4, 3.999).astype(int), 9)
    y = pd.Series(y)
    y = y - y.groupby([d["m"], size, q]).transform("mean")
    return (y / y.groupby(d["m"]).transform("std")).clip(-3, 3).to_numpy()


def teach(Z: np.ndarray, y: np.ndarray):
    """Two learners on the same past: a line shrunk three ways and boosted trees. Returns a scorer."""
    import lightgbm as lgb
    A, b = Z.T @ Z / len(y), Z.T @ y / len(y)
    lines = [np.linalg.solve(A + k * np.eye(len(b)), b) for k in PENALTY]
    line = sum(w / (w @ A @ w) ** 0.5 for w in lines)           # equal say, measured on the past
    trees = lgb.train(TREES, lgb.Dataset(Z, y), ROUNDS)
    return lambda x: (x @ line, trees.predict(x))


def _year(a) -> tuple[int, int, np.ndarray, np.ndarray]:
    (t, h), d = a, SHARED["d"]
    y = SHARED[h]
    past = np.isfinite(y) & (d["m"] <= t - h)
    now = (d["m"] >= t) & (d["m"] < t + 12)
    line, trees = teach(d["Z"][past], y[past])(d["Z"][now])
    return h, t, line, trees


def scores(d: dict, start: str) -> np.ndarray:
    """Taught every December on finished outcomes, used until the next November. Mean percentile of the eight opinions."""
    first = [t for t, m in enumerate(d["months"]) if m[5:] == "12" and d["months"][min(t + 12, len(d["months"]) - 1)] >= start]
    SHARED.clear()
    SHARED.update({h: target(d, h) for h in HORIZONS} | {"d": d})
    s, n = np.zeros(len(d["m"])), np.zeros(len(d["m"]))
    with ProcessPoolExecutor(4, mp_context=get_context("fork")) as ex:
        for h, t, line, trees in ex.map(_year, [(t, h) for t in first for h in HORIZONS]):
            now = (d["m"] >= t) & (d["m"] < t + 12)
            for v in (line, trees):
                s[now] += pd.Series(v).groupby(d["m"][now]).rank(pct=True).to_numpy()
                n[now] += 1
    return np.where(n == 2 * len(HORIZONS), s / np.maximum(n, 1), np.nan)


# ---------------------------------------------------------------- account
def account(d: dict, s: np.ndarray, chosen: np.ndarray, start: str, shape: tuple, late: int = 0, returns: str = "R",
            fee=cost) -> tuple[pd.Series, float]:
    """Signal at a month end, held from the next month. A stock is sold only outside the best `keep`; winners are not trimmed."""
    names, keep, power, most = shape
    R, months, p = d[returns], d["months"], d["p"]
    held, out, traded = {}, {}, 0.0
    for t in range(months.index(start) - 1 + late, len(months) - 1):
        if months[t + 1] > LAST:
            break
        k = np.arange(d["first"][t - late], d["first"][t - late + 1])
        k = k[chosen[k] & np.isfinite(s[k])]
        k = k[np.lexsort((d["ids"][p[k]], -s[k]))][:keep]
        k = k[np.isfinite(R[t, p[k]])]
        total = sum(held.values()) if held else 1.0
        now = {c: held[c] for c in p[k] if c in held}
        new = [q for q in k if p[q] not in now][:max(0, names - len(now))]
        cash = total - sum(now.values())
        if new:
            w = d["size"][new] ** power
            now.update(zip(p[new], np.minimum(cash * w / w.sum(), most * total)))
        inside = sum(now.values())
        paid = fee(months[t]) * cash * (2 if held else 1)
        scale = (1 + (total - inside) / inside) * (1 - paid / total)
        held = {c: v * scale * (1 + np.nan_to_num(R[t + 1, c])) for c, v in now.items()}
        out[months[t + 1]] = sum(held.values()) / total - 1
        traded += cash / total
    return pd.Series(out), 12 * traded / len(out)


# ---------------------------------------------------------------- verdict
def edge(r: pd.Series, others: pd.Series) -> dict:
    """Does the model order similar stocks? The wide account against all 150, both weighted by size."""
    d = r - others.reindex(r.index)
    a, b = d[d.index < MIDDLE], d[d.index >= MIDDLE]
    return {"t": bool(d.mean() / d.std() * len(d) ** 0.5 >= SKILL_T), "both_halves": bool(min(a.mean(), b.mean()) > 0)}


def beats(r: pd.Series, late: pd.Series, harsh: pd.Series, qqq: pd.Series) -> dict:
    full = r.index
    gap = lambda x, m: growth(x.reindex(m)) - growth(qqq.reindex(m))  # noqa: E731
    return {k: bool(v) for k, v in {"full": gap(r, full) >= EXTRA, "both_halves": min(gap(r, full[full < MIDDLE]), gap(r, full[full >= MIDDLE])) >= 0,
                                    "one_month_late": gap(late, late.index) >= 0, "worse_endings": gap(harsh, full) >= 0}.items()}


def dev() -> None:
    d = load(DEV[1])
    s, g = scores(d, DEV[0]), near(d)
    np.save(folder() / "elite_dev_scores.npy", s)
    nasdaq = pd.read_csv(folder() / "nasdaq.csv", index_col=0).ret
    peers = {n: pd.Series(by_size(d, g, shape[2]), d["months"]) for n, shape in SHAPE.items()}
    for n, shape in SHAPE.items():
        a, turn = account(d, s, g, DEV[0], shape)
        print(n, "similar stocks", compare(a, peers[n]), "turnover", round(turn, 2))
        print(n, "nasdaq", compare(a, nasdaq), "from 1985-11", compare(a.loc["1985-11":], nasdaq))


def run() -> None:
    if RESULT.exists():
        sys.exit("already run")
    d = load("2025-12")
    qqq, sp500 = (pd.read_csv(folder() / f, index_col=0).ret for f in ("qqq.csv", "sp500.csv"))
    s, g = scores(d, FIRST), near(d)
    np.save(folder() / "elite_scores.npy", s)
    spans = {"full": (FIRST, LAST), "first_half": (FIRST, "2010-06"), "second_half": (MIDDLE, LAST), "since_2007": ("2007-01", LAST), "since_2016": ("2016-01", LAST)}
    out, nav = {"verdict": {}}, {}
    for n, shape in SHAPE.items():
        main, turn = account(d, s, g, FIRST, shape)
        late, harsh = account(d, s, g, FIRST, shape, late=1)[0], account(d, s, g, FIRST, shape, returns="hard")[0]
        if not (main.index[0], main.index[-1], len(main)) == (FIRST, LAST, 371) or qqq.reindex(main.index).isna().any():
            sys.exit("BLOCKED: months missing")
        peers = pd.Series(by_size(d, g, shape[2]), d["months"])
        if n == "wide":
            out["verdict"]["model_orders_similar_stocks"] = edge(main, peers)
        out["verdict"][n + "_beats_qqq"] = beats(main, late, harsh, qqq)
        r = {"turnover_a_year": round(turn, 2)}
        for name, b in (("qqq", qqq), ("sp500", sp500), ("similar", peers)):
            r["vs_" + name] = {k: compare(main.loc[a:z], b) for k, (a, z) in spans.items()}
        r["one_month_late_vs_qqq"], r["worse_endings_vs_qqq"] = compare(late, qqq), compare(harsh, qqq)
        year = pd.concat([main, qqq], axis=1, keys=["stocks", "qqq"]).dropna().groupby(lambda m: m[:4])
        r["years_pct"] = {k: [round(100 * float(v), 1) for v in (1 + x).prod() - 1] for k, x in year}
        rng, luck = np.random.default_rng(20261225), []
        for _ in range(100):
            luck.append(100 * growth(account(d, rng.random(len(d["ids"]))[d["p"]], g, FIRST, shape)[0]))
        r["random_picks_cagr_pct"] = {str(q): round(float(np.percentile(luck, q)), 2) for q in (5, 50, 95)}
        out[n], nav[n] = r, main
    out["input_sha256"] = {n: hashlib.sha256((folder() / n).read_bytes()).hexdigest() for n in ("elite.parquet", "returns.parquet", "qqq.csv", "nasdaq.csv", "sp500.csv")}
    pd.DataFrame(nav).to_csv(folder() / "elite_nav.csv")
    RESULT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    {"build": build, "dev": dev, "run": run}[sys.argv[1]]()
