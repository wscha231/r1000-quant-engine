"""Buffett (good companies early, held long) and Druckenmiller (liquidity, leaving overheated stocks). Rules: prereg/MASTERS_V1.md.

  python research/qqq_core/masters_v1.py build <companyfacts.zip>   # SEC company facts -> point-in-time fundamentals
  python research/qqq_core/masters_v1.py check                      # coverage only, no signal-return relation
  python research/qqq_core/masters_v1.py placebo                    # how often would noise pass?
  python research/qqq_core/masters_v1.py run                        # the registered tests, once

Private inputs: R1000_PRIVATE_DATA_DIR (clean_v2 2016 store, qqq_core/part1 and qqq_core/world) and INSTITUTIONS_DIR.
"""
from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "clean_v2")]
import analyst_v1 as base  # noqa: E402

PASS_T, WATCH_T, HOLD, COST = 2.4, 1.0, 12, 0.0025
REVENUE = ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
           "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet")
CASH_FLOW = ("NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations")
STALE = pd.Timedelta(days=135)
HOT_FIRST, TWO_YEARS, YEAR, QUARTER, RUN_UP = "2016-06-30", 504, 252, 63, 1.0
EASE, TIGHT, STEP = 1.25, 0.75, 0.25           # exposure when the short rate fell / rose by STEP points in 12 months
MANAGERS = {"berkshire": "0001067983", "duquesne": "0001536411"}
COPY_FIRST = "2014-08-29"
RESULT = HERE / "results" / "masters_v1_corrected.json"    # masters_v1.json is the run before the erratum


# ---------------------------------------------------------------- fundamentals
def first_filed(rows: list[dict]) -> pd.DataFrame:
    """First-filed value of each period; usable from the day after filing."""
    d = pd.DataFrame(rows)
    if d.empty:
        return table([]).assign(start=pd.NaT, days=np.nan)
    if "start" not in d:
        d["start"] = None
    d = d.assign(**{c: pd.to_datetime(d[c], errors="coerce") for c in ("start", "end", "filed")}).dropna(subset=["end", "filed", "val"])
    d = d.sort_values(["filed", "accn"]).drop_duplicates(["start", "end"])
    d["avail"], d["days"] = d["filed"] + pd.Timedelta(days=1), (d["end"] - d["start"]).dt.days
    return d[["start", "end", "val", "avail", "days"]].reset_index(drop=True)


def table(rows: list[tuple]) -> pd.DataFrame:
    d = pd.DataFrame(rows, columns=["end", "val", "avail"])
    return d.astype({"end": "datetime64[ns]", "val": float, "avail": "datetime64[ns]"})


def day(s: pd.Series) -> np.ndarray:
    return s.to_numpy("datetime64[D]").astype(int)


def ttm(f: pd.DataFrame) -> pd.DataFrame:
    """Last twelve months per period end: a fiscal year, or last year + this year to date - last year to the same date."""
    f = f.dropna(subset=["start"])
    year, part = f[f["days"].between(340, 390)], f[f["days"].between(70, 290)]
    out = list(zip(year["end"], year["val"], year["avail"]))
    ys, ye, ps, pe = day(year["start"]), day(year["end"]), day(part["start"]), day(part["end"])
    for k, p in enumerate(part.itertuples()):
        for n in np.flatnonzero(np.abs(ps[k] - ye - 1) <= 7):
            gap = pe[k] - pe
            q = np.flatnonzero((np.abs(ps - ys[n]) <= 7) & (gap >= 350) & (gap <= 380))
            if len(q):
                y, before = year.iloc[n], part.iloc[q[0]]
                out.append((p.end, y["val"] + p.val - before["val"], max(p.avail, y["avail"], before["avail"])))
    return table(out).sort_values(["end", "avail"]).drop_duplicates("end").reset_index(drop=True)


def year_ago(d: pd.DataFrame, how) -> pd.DataFrame:
    """Each row combined by `how(now, then)` with the row that ends 350-380 days earlier."""
    e, out = day(d["end"]), []
    for k, r in enumerate(d.itertuples()):
        q = np.flatnonzero((e[k] - e >= 350) & (e[k] - e <= 380))
        if len(q):
            then = d.iloc[q[-1]]
            out.append((r.end, how(r.val, then["val"]), max(r.avail, then["avail"])))
    return table(out).dropna().reset_index(drop=True)


def first_public(parts: list[pd.DataFrame]) -> pd.DataFrame:
    """For each period end, the row that was public first; the same day: the earlier part of the list."""
    return pd.concat(parts).sort_values(["end", "avail"], kind="stable").drop_duplicates("end").reset_index(drop=True)


def company(facts: dict) -> pd.DataFrame:
    """quality = operating cash flow / assets; better = its change in a year; faster = change of revenue growth in a year.

    Each tag gives its own twelve-month sums; a last series joins all tags, for years in which a company changed the tag."""
    raw = {k: facts.get(k, {}).get("units", {}).get("USD", []) for k in ("Assets", *CASH_FLOW, *REVENUE)}
    years = lambda tags: [ttm(first_filed(x)) for x in ([raw[k] for k in tags] + [sum((raw[k] for k in tags), [])])]  # noqa: E731
    a = first_filed(raw["Assets"])
    a = a[a["start"].isna() & (a["val"] > 0)]
    q = first_public(years(CASH_FLOW)).merge(a[["end", "val", "avail"]], on="end", suffixes=("", "_a"))
    q = pd.DataFrame({"end": q["end"], "val": q["val"] / q["val_a"], "avail": q[["avail", "avail_a"]].max(axis=1)})
    better = year_ago(q, lambda x, y: x - y)
    growth = first_public([year_ago(x, lambda x, y: x / y - 1 if x > 0 and y > 0 else np.nan) for x in years(REVENUE)])
    faster = year_ago(growth, lambda x, y: x - y)
    x = q.merge(better, on="end", suffixes=("", "_b")).merge(faster, on="end", suffixes=("", "_f"))
    x["avail"] = x[["avail", "avail_b", "avail_f"]].max(axis=1)
    return x.rename(columns={"val": "quality", "val_b": "better", "val_f": "faster"})[["end", "avail", "quality", "better", "faster"]]


def cik_map() -> dict[str, str]:
    import ext2016
    import sec_earnings
    out = {}
    if ext2016.SECTOR_FILE.exists():
        a = pd.read_csv(ext2016.SECTOR_FILE, dtype=str).dropna(subset=["cik"])
        out = {t: c.zfill(10) for t, c in zip(a["ticker"], a["cik"])}
    return out | sec_earnings.ticker_cik()


def fundamentals_file() -> Path:
    import sec_earnings
    return sec_earnings.STORE / "masters_v1.parquet"


def _companies(job: tuple[str, list[str]]) -> pd.DataFrame:
    path, ciks = job
    out = []
    with zipfile.ZipFile(path) as z:
        have = set(z.namelist())
        for c in ciks:
            if f"CIK{c}.json" in have:
                out.append(company(json.loads(z.read(f"CIK{c}.json"))["facts"].get("us-gaap", {})).assign(cik=c))
    return pd.concat(out)


def build(path: str) -> int:
    import ext2016
    m = cik_map()
    ciks = sorted({m[p.stem] for p in ext2016.PRICES.glob("*.parquet") if p.stem in m})
    with ProcessPoolExecutor(3) as ex:
        d = pd.concat(ex.map(_companies, [(path, ciks[k::24]) for k in range(24)]))
    d = d.sort_values(["cik", "end"]).reset_index(drop=True)
    fundamentals_file().parent.mkdir(parents=True, exist_ok=True)
    d.to_parquet(fundamentals_file())
    print(json.dumps({"companies": int(d["cik"].nunique()), "asked": len(ciks), "rows": len(d)}))
    return 0


# ---------------------------------------------------------------- 1. good companies early, held for a year
def compounders(f: pd.DataFrame, ciks: dict, A, names, sector, t) -> pd.DataFrame:
    """Average rank of the three fundamentals, less what past returns and sector explain."""
    d = f[(f["avail"] <= t) & (f["avail"] >= t - STALE)].sort_values(["cik", "end", "avail"]).drop_duplicates("cik", keep="last").set_index("cik")
    x = d.reindex([ciks.get(c) for c in names])[["quality", "better", "faster"]].set_axis(names)
    i, a = A.index.get_loc(t), A[names]
    for k, n in (("r1", 21), ("r3", 63), ("r12", 252)):
        x[k] = a.iloc[i] / a.iloc[i - n] - 1
    x = x.replace([np.inf, -np.inf], np.nan).dropna().sort_index()
    r = x.rank(pct=True)
    raw = r[["quality", "better", "faster"]].mean(axis=1)
    dummies = pd.get_dummies(pd.Series([sector.get(c, "none") for c in x.index], index=x.index), dtype=float)
    X = np.column_stack([r[["r1", "r3", "r12"]].to_numpy(), dummies.to_numpy()])
    x["score"] = raw - X @ np.linalg.lstsq(X, raw.to_numpy(), rcond=None)[0]
    return x


def monthly(growth: np.ndarray) -> np.ndarray:
    """Monthly returns of a group bought once in equal amounts; `growth` has one row a month (first row: 1) and one column a stock."""
    v = growth.mean(axis=1)
    return v[1:] / v[:-1] - 1


def held(picks: dict, ret: dict, hold: int = HOLD) -> pd.Series:
    """Monthly return when each month's picks are bought once and kept `hold` months: the average of the groups still held."""
    days = list(picks)
    total, live = np.zeros(len(days)), np.zeros(len(days))
    for j, t in enumerate(days):
        if len(picks[t]):
            r = np.array([ret[u][picks[t]].to_numpy() for u in days[j: j + hold]])
            total[j: j + hold] += monthly(np.vstack([np.ones(r.shape[1]), np.cumprod(1 + r, axis=0)]))
            live[j: j + hold] += 1
    return pd.Series(np.divide(total, live, out=np.full(len(days), np.nan), where=live > 0), index=days)


def split(p: dict, big: int | None = None) -> tuple[dict, dict]:
    g = {t: base.groups(x["score"] if big is None else x.nlargest(big, "dollar")["score"]) for t, x in p.items()}
    return {t: v[0] for t, v in g.items()}, {t: v[1] for t, v in g.items()}


def judge(x: pd.Series, more: tuple = ()) -> dict:
    half, t = len(x) // 2, base.tstat(x)
    parts = [float(x.iloc[:half].mean() * 12), float(x.iloc[half:].mean() * 12), *more]
    v = "PASS" if t >= PASS_T and min(parts) > 0 else "WATCH" if t >= WATCH_T else "FAIL"
    return {"verdict": v, "annual": float(x.mean() * 12), "t": t, "months": len(x), "first_half": parts[0], "second_half": parts[1]}


# ---------------------------------------------------------------- 2. overheated stocks
def overheated(A, V, names, t) -> pd.DataFrame:
    """Two-year return at least RUN_UP above the average stock; hot = upper half by volatility, volume and acceleration."""
    i = A.index.get_loc(t)
    a, v = A[names].iloc[i - TWO_YEARS: i + 1], V[names].iloc[i - TWO_YEARS + 1: i + 1]
    a = a.loc[:, a.notna().all()]
    v, d = v[a.columns], a.pct_change(fill_method=None).iloc[1:]
    x = pd.DataFrame({"run": a.iloc[-1] / a.iloc[0] - 1, "vol": d.iloc[-QUARTER:].std() / d.std(), "volume": v.iloc[-QUARTER:].mean() / v.mean(),
                      "speed": np.log(a.iloc[-1] / a.iloc[-1 - YEAR]) - np.log(a.iloc[-1 - YEAR] / a.iloc[0])}).dropna()
    x["up"] = x["run"] - x["run"].mean() >= RUN_UP
    heat = x.loc[x["up"], ["vol", "volume", "speed"]].rank(pct=True).mean(axis=1)
    x["hot"] = heat.reindex(x.index) >= heat.median()
    return x


def crash_share(A, sets: dict) -> float:
    """Share of stock-months that fell 40% below the purchase price at some close within the next 252 sessions."""
    f, hit, n = A.ffill(), 0, 0
    for t, names in sets.items():
        i = A.index.get_loc(t) + 1
        if i + YEAR < len(A):
            hit += int((f[names].iloc[i: i + YEAR + 1].min() / f[names].iloc[i] <= 0.6).sum())
            n += len(names)
    return hit / n


# ---------------------------------------------------------------- 3. liquidity
def easing(rate: pd.Series) -> pd.Series:
    d = (rate - rate.shift(12)).round(6)
    return pd.Series(np.select([d <= -STEP, d >= STEP], [EASE, TIGHT], 1.0), index=d.index).where(d.notna())


def liquidity_inputs():
    import exposure_v2 as ex
    world = {}
    for c in ex.MARKETS:
        px, r = ex.fred(f"SPASTT01{c}M661N"), ex.fred(f"IR3TIB01{c}M156N")
        cash = r.reindex(px.index.union(r.index)).ffill().reindex(px.index)
        world[c] = easing(r).dropna(), (px.pct_change(fill_method=None) - cash / 1200).dropna()
    return ex, world


# ---------------------------------------------------------------- 4. copying the two managers (reference only)
def copy_weights(h: pd.DataFrame, A: pd.DataFrame, t: pd.Timestamp) -> pd.Series:
    """Newest filing before t, its shares kept: reported weight times the price change since the quarter ended."""
    q = h[h["filed"] < t]
    q = q[q["period"] == q["period"].max()].dropna(subset=["ticker"])
    w = q[q["ticker"].isin(A.columns)].groupby("ticker")["weight"].sum()
    w = w * (A.loc[t, w.index] / A.loc[:q["period"].iloc[0], w.index].iloc[-1])
    w = w.dropna()
    return w / w.sum()


def follow(target: dict, ret: dict) -> pd.Series:
    """Monthly returns after COST per side on every change of weight."""
    out, now = {}, pd.Series(dtype=float)
    for t, w in target.items():
        cost = COST * w.sub(now, fill_value=0).abs().sum()
        r = ret[t][w.index]
        out[t] = (1 + float(w @ r)) * (1 - cost) - 1
        now = w * (1 + r) / (1 + float(w @ r))
    return pd.Series(out)


def after_exit(h: pd.DataFrame, A: pd.DataFrame, names: dict) -> dict:
    """Stocks gone from a filing: their next 252 sessions from the close after the filing day, less the average stock.

    The average is over the newest month-end list known by then; sales before the first list are left out."""
    f, rows, prev = A.ffill(), [], None
    for q, g in h.dropna(subset=["ticker"]).groupby("period"):
        have = set(g["ticker"]) & set(A.columns)
        i = A.index.searchsorted(g["filed"].iloc[0], side="right")
        known = [t for t in names if t <= A.index[min(i, len(A) - 1)]]
        if prev is not None and known and i + YEAR < len(A):
            r = f.iloc[i + YEAR] / f.iloc[i] - 1
            avg = r[names[known[-1]]].mean()
            rows += [r[c] - avg for c in sorted(prev - have) if A[c].iloc[i] == A[c].iloc[i]]
        prev = have
    x = np.array(rows)
    return {"exits": len(x), "mean_vs_average_stock": float(x.mean()), "median": float(np.median(x)), "share_above_average": float((x > 0).mean())}


def summary(x: pd.Series) -> dict:
    n = np.r_[1.0, (1 + x).cumprod()]
    return {"cagr": float(n[-1] ** (12 / len(x)) - 1), "mdd_month_end": float((n / np.maximum.accumulate(n) - 1).min())}


# ---------------------------------------------------------------- commands
def stock_panels():
    data = base.load(with_events=False)
    A, C, V, P, _, members, sector, _ = data
    f, ciks = pd.read_parquet(fundamentals_file()), cik_map()
    names = {t: base.tradable(A, C, V, P, members[t], t) for t in base.month_ends(A.index)}
    p = {t: compounders(f, ciks, A, n, sector, t) for t, n in names.items()}
    for t, x in p.items():
        i = A.index.get_loc(t)
        x["dollar"] = (C[x.index].iloc[i - 19: i + 1] * V[x.index].iloc[i - 19: i + 1]).median()
    hot = {t: overheated(A, V, n, t) for t, n in names.items() if t >= pd.Timestamp(HOT_FIRST)}
    return A, names, p, hot, base.holding_returns(A, list(names))


def check() -> int:
    A, names, p, hot, _ = stock_panels()
    top = split(p)[0]
    days = list(p)
    d = pd.DataFrame({"tradable": {t: len(n) for t, n in names.items()}, "scored": {t: len(x) for t, x in p.items()},
                      "new_in_top": {t: 1 - len(set(top[t]) & set(top[u])) / len(top[t]) for u, t in zip(days, days[1:])},
                      "run_up": {t: int(x["up"].sum()) for t, x in hot.items()}, "hot": {t: int(x["hot"].sum()) for t, x in hot.items()}})
    print(d.groupby(d.index.year).mean().round(2).to_string())
    ex, world = liquidity_inputs()
    e = pd.DataFrame({c: x for c, (x, _) in world.items()})
    print(json.dumps({"min_scored": int(d["scored"].min()), "min_hot": int(d["hot"].min()), "months": len(d), "markets": e.shape[1],
                      "easing": round(float((e == EASE).sum().sum() / e.count().sum()), 3),
                      "tightening": round(float((e == TIGHT).sum().sum() / e.count().sum()), 3)}))
    return 0


def placebo(n: int = 1000) -> int:
    _, _, p, hot, ret = stock_panels()
    rng = np.random.default_rng(20261224)

    def rate(sets: dict, pick) -> float:
        days, total = list(sets), np.zeros((n, len(sets)))
        live = np.array([min(j + 1, HOLD) for j in range(len(days))])
        for j, t in enumerate(days):
            r = np.array([ret[u][sets[t][0]].to_numpy() for u in days[j: j + HOLD]])
            g = np.vstack([np.ones(r.shape[1]), np.cumprod(1 + r, axis=0)])
            for b in range(n):
                total[b, j: j + HOLD] += pick(g, rng.permutation(g.shape[1]), sets[t][1])
        x = total / live
        return float((x.mean(1) / (x.std(1, ddof=1) / np.sqrt(len(days))) >= PASS_T).mean())

    a = rate({t: (list(x.index), len(x) // 5) for t, x in p.items()}, lambda g, q, k: monthly(g[:, q[-k:]]) - monthly(g[:, q[:k]]))
    b = rate({t: (list(x.index), int(x["hot"].sum())) for t, x in hot.items()}, lambda g, q, k: monthly(g) - monthly(g[:, q[:k]]))
    ex, world = liquidity_inputs()
    size, ts = min(len(e) for e, _ in world.values()), []
    for _ in range(n):
        k = int(rng.integers(ex.MIN_SHIFT, size - ex.MIN_SHIFT))
        ts.append(ex.pooled_t({c: ex.market_skill(ex.rolled(e, k), o) for c, (e, o) in world.items()})[0])
    print(json.dumps({"shuffles": n, "compounders": a, "overheated": b, "liquidity": float((np.array(ts) >= PASS_T).mean()), "limit": 0.03}))
    return 0


def run() -> int:
    if RESULT.exists():
        raise SystemExit("already run once; the registered tests are not repeated")
    from signals_long import committed
    code = committed()
    A, names, p, hot, ret = stock_panels()
    good, bad = split(p)
    everyone = {t: list(x.index) for t, x in p.items()}
    big_good, big_bad = split(p, base.BIG)
    large = held(big_good, ret) - held(big_bad, ret)
    one = {"compounders": judge(held(good, ret) - held(bad, ret), (float(large.mean() * 12),))}
    one["compounders"] |= {"largest_200": float(large.mean() * 12)}
    top = held(good, ret) - held(everyone, ret)
    parts = {}
    for c in ("quality", "better", "faster"):
        g, b = split({t: x.assign(score=x[c]) for t, x in p.items()})
        s = held(g, ret) - held(b, ret)
        parts[c] = {"annual": float(s.mean() * 12), "t": base.tstat(s)}
    other = {k: held(good, ret, n) - held(bad, ret, n) for k, n in (("kept_1_month", 1), ("kept_24_months", 24))}
    one["compounders"]["reference"] = {"good_side_minus_average": float(top.mean() * 12), "good_side_t": base.tstat(top), "parts_alone": parts,
                                       **{k: {"annual": float(s.mean() * 12), "t": base.tstat(s)} for k, s in other.items()}}

    all_hot = held({t: list(x.index) for t, x in hot.items()}, ret)
    pick = lambda m: held({t: list(x.index[m(x)]) for t, x in hot.items()}, ret)  # noqa: E731
    one["overheated"] = judge(all_hot - pick(lambda x: x["hot"]))
    for k, m in (("all_run_ups", lambda x: x["up"]), ("run_ups_not_hot", lambda x: x["up"] & ~x["hot"])):
        s = all_hot - pick(m)
        one["overheated"].setdefault("reference", {})[k] = {"average_stock_minus_group": float(s.mean() * 12), "t": base.tstat(s)}
    one["overheated"]["reference"]["fell_40_percent_within_a_year"] = {
        k: crash_share(A, {t: list(x.index[m(x)]) for t, x in hot.items()})
        for k, m in (("hot", lambda x: x["hot"]), ("run_ups_not_hot", lambda x: x["up"] & ~x["hot"]), ("all", lambda x: x["run"].notna()))}

    ex, world = liquidity_inputs()
    import part1 as p1
    R = p1.us_returns()[0]
    q = ex.measure(p1.buy_hold(R["one"], COST))
    e = easing(ex.fred("IR3TIB01USM156N"))
    e = e[e.index < pd.Period(ex.WINDOWS["full"][1], "M")].reindex(pd.period_range("1999-01", "2026-11", freq="M")).fillna(1.0)
    decision, detail = ex.evaluate(R, e, world, q)
    ok = detail["foreign"]["t"] >= PASS_T and all(v for k, v in decision["gates"].items() if k != "foreign_t")
    v = "PASS" if ok else "WATCH" if detail["foreign"]["t"] >= WATCH_T else "FAIL"
    avg = {k: float(e.loc[a[:7]:b[:7]].mean()) for k, (a, b) in ex.WINDOWS.items()}
    one["liquidity"] = {"verdict": v, "gates": decision["gates"] | {"foreign_t": bool(detail["foreign"]["t"] >= PASS_T)}, **detail, "QQQ": q,
                        "reference": {"average_exposure": avg, "fixed_same_average": ex.measure(ex.account(R, e * 0 + avg["full"], COST))}}

    import institutions_v1 as inst
    h, tickers = inst.load_holdings(), inst.tickers()
    own = {k: h[h["cik"].str.zfill(10) == c].assign(ticker=lambda d: d["cusip"].map(tickers)) for k, c in MANAGERS.items()}
    s = pd.Series(A.index, index=A.index).groupby(A.index.to_period("M")).last()
    days = [d for d in s if pd.Timestamp(COPY_FIRST) <= d <= pd.Timestamp(base.LAST)]
    r = base.holding_returns(A, days)
    target = {k: {t: copy_weights(d, A, t) for t in days} for k, d in own.items()}
    target["half_half"] = {t: target["berkshire"][t].div(2).add(target["duquesne"][t].div(2), fill_value=0) for t in days}
    qqq, spy = (pd.Series({t: r[t][k] for t in days}) for k in ("QQQ", "SPY"))
    copy = {"QQQ": summary(qqq), "SPY": summary(spy), "BRK-B": summary(pd.Series({t: r[t]["BRK-B"] for t in days})), "first": str(days[0].date()), "months": len(days)}
    for k, w in target.items():
        x = follow(w, r)
        copy[k] = summary(x) | {"vs_QQQ_per_year": float((x - qqq).mean() * 12), "vs_QQQ_t": base.tstat(x - qqq), "vs_SPY_t": base.tstat(x - spy)}
    copy["after_exit"] = {k: after_exit(d, A, names) for k, d in own.items()}
    one["copying"] = copy

    out = {"code": code, "fundamentals_sha256": hashlib.sha256(fundamentals_file().read_bytes()).hexdigest(), **one}
    RESULT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    if sys.argv[1] == "build":
        raise SystemExit(build(sys.argv[2]))
    raise SystemExit({"check": check, "placebo": placebo, "run": run}[sys.argv[1]]())
