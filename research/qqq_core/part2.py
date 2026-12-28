"""Part 2 (name tilt) of the pre-registered QQQ core test: prereg/QQQ_CORE_V1.md + QQQ_CORE_V1_ADDENDUM2.md.

  export R1000_PRIVATE_DATA_DIR=<private store>
  python research/qqq_core/part2.py gate    # QQQ replication and missing prices (no strategy return)
  python research/qqq_core/part2.py run     # the single registered run -> results/part2_v1.json

RESEARCH ONLY. Prices, holdings and NAVs stay in the private store; only aggregate metrics are written here.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import part1
import part2_data as data

HERE = Path(__file__).resolve().parent
# ---- registered constants -------------------------------------------------------------------
START, SPLIT, END = "2007-12-31", "2015-12-31", "2026-12-18"
WINDOWS = {"full": (START, END), "first": (START, SPLIT), "second": (SPLIT, END)}
TOP, PICKS, TRANCHES = 10, 20, 3
MIN_PRICE, MIN_HISTORY = 5.0, 260
STALE_DAYS, MISSING_LIMIT = 10, 0.03
CORR_MIN, FULL_GAP, YEAR_GAP = 0.995, 0.01, 0.02
REFERENCE_START = "2008-06-30"      # by then the delisted names have 260 days of prices too
RANDOM, SEED = 5000, 20261223


# ---- rule -----------------------------------------------------------------------------------
def trend_scores(a: pd.DataFrame) -> pd.Series:
    """clean_v2 bt.stock_scores formula on total-return levels ending at the signal day (columns: eligible names)."""
    last = a.iloc[-1]
    f = pd.DataFrame({"m12": a.iloc[-22] / a.iloc[-253] - 1, "m6": a.iloc[-22] / a.iloc[-127] - 1,
                      "hi": last / a.iloc[-252:].max(), "r3": last / a.iloc[-64] - 1}).dropna()
    r = f.rank(pct=True)
    return 0.35 * r.m12 + 0.25 * r.m6 + 0.25 * r.hi + 0.15 * r.r3


def pick(D: dict, V: pd.DataFrame, i: int) -> tuple[pd.Series, list, list, pd.Series]:
    """Target weights from closes up to trading day i, the 20 picks, all eligible names, and company index weights."""
    v = V.iloc[i]
    v = v[v > 0]
    w = v / v.sum()
    comp = pd.Series([data.COMPANY.get(s, s) for s in w.index], index=w.index)
    cw = w.groupby(comp).sum()
    top = sorted(cw.index, key=lambda c: (-cw[c], c))[:TOP]
    lead = {c: w[comp == c].idxmax() for c in cw.index if c not in top}       # line with the larger weight is scored
    ok = [c for c, s in lead.items() if D["live"][s].iloc[i] and i - D["since"][s] + 1 >= MIN_HISTORY
          and D["traded"][s].iloc[i] >= MIN_PRICE]
    a = D["tr"][[lead[c] for c in ok]].iloc[: i + 1]
    a.columns = ok
    sc = trend_scores(a)
    chosen = sorted(sc.index, key=lambda c: (-sc[c], c))[:PICKS]
    return target(w, comp, cw, top, chosen), chosen, list(sc.index), cw


def target(w: pd.Series, comp: pd.Series, cw: pd.Series, top: list, chosen: list) -> pd.Series:
    out = w[comp.isin(top)]
    rest = w[comp.isin(chosen)]
    return pd.concat([out, rest / rest.sum() * (1 - cw[top].sum())])


def month_ends(cal: pd.DatetimeIndex) -> list[int]:
    m = cal.to_period("M")
    return [i for i in range(len(cal) - 1) if m[i] != m[i + 1]]


def schedule(D: dict, V: pd.DataFrame, lag: int, start: str = START) -> list:
    """(fill day, tranche or None for all, signal day). Signals at month-end closes, filled lag closes later."""
    b = D["cal"].get_loc(start)
    out = [(b, None, b - lag)]
    for n, i in enumerate(i for i in month_ends(D["cal"]) if i > b):
        if i + lag < len(D["cal"]):
            out.append((i + lag, n % TRANCHES, i))
    return out


def simulate(D: dict, plan: list, targets: dict, cost: float) -> tuple[pd.Series, float]:
    """Three separate accounts of one third each. Returns NAV from the first fill and total traded value / NAV."""
    names = list(D["tr"].columns)
    pos = {s: k for k, s in enumerate(names)}
    T = D["tr"].to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        G = np.nan_to_num(T[1:] / T[:-1], nan=1.0)
    end = np.array([np.flatnonzero(D["live"][s].to_numpy())[-1] for s in names])
    fills = {f: (k, s) for f, k, s in plan}
    b = plan[0][0]
    H = np.zeros((TRANCHES, len(names)))
    nav, traded = [1.0], 0.0
    for i in range(b, len(T)):
        if i > b:
            H *= G[i - 1]
            for k in range(TRANCHES):                 # a price series that ended yesterday: spread the proceeds
                gone = (H[k] > 0) & (end < i)
                if gone.any():
                    cash = H[k][gone].sum()
                    H[k][gone] = 0.0
                    H[k] *= 1 + cash * (1 - cost) / H[k].sum()
                    traded += cash / H.sum()
        if i in fills:
            k, s = fills[i]
            w = np.zeros(len(names))
            for n, x in targets[s].items():
                w[pos[n]] = x
            for j in range(TRANCHES) if k is None else [k]:
                v = 1.0 / TRANCHES if i == b else H[j].sum()
                t = np.abs(w * v - H[j]).sum()
                H[j] = w * (v - cost * t)
                traded += t / (1.0 if i == b else H.sum())
        if i > b:
            nav.append(H.sum())
    return pd.Series(nav, index=D["cal"][b:]), traded


# ---- gate -----------------------------------------------------------------------------------
def rebuilt(D: dict, V: pd.DataFrame) -> pd.Series:
    r = (D["tr"] / D["tr"].shift(1) - 1).fillna(0.0)
    return (V.div(V.sum(axis=1), axis=0).shift(1) * r).sum(axis=1)


def annual(r: pd.Series) -> float:
    return float((1 + r).prod() ** (252 / len(r)) - 1)


def gate(D: dict, V: pd.DataFrame) -> dict:
    r = pd.DataFrame({"rebuilt": rebuilt(D, V), "QQQ": D["qqq"].pct_change()}).loc[START:END].iloc[1:]
    y = (1 + r).groupby(r.index.year).prod() - 1
    gap = y.rebuilt - y.QQQ
    obs = D["observed"].to_numpy()
    seen = np.maximum.accumulate(np.where(obs, np.arange(len(obs))[:, None], -10**6), axis=0)
    age = np.arange(len(obs))[:, None] - seen
    W = V.div(V.sum(axis=1), axis=0).to_numpy()
    b = D["cal"].get_loc(START)
    ends = [b] + [i for i in month_ends(D["cal"]) if i > b]
    stale = [float(W[i][age[i] > STALE_DAYS].sum()) for i in ends]
    same = [float(W[i][age[i] > 0].sum()) for i in ends]
    out = {"daily_correlation": float(r.corr().iloc[0, 1]), "rebuilt": annual(r.rebuilt), "QQQ": annual(r.QQQ),
           "gap_by_year": {str(k): float(v) for k, v in gap.items()},
           "missing_weight_mean": float(np.mean(stale)), "missing_weight_max": float(np.max(stale)),
           "no_price_same_day_weight_mean": float(np.mean(same)),
           "entrants_at_median_weight": len([1 for d, _ in D["log"]["fallback"] if START <= d < END])}
    out["pass"] = {"correlation": out["daily_correlation"] >= CORR_MIN,
                   "full_gap": abs(out["rebuilt"] - out["QQQ"]) <= FULL_GAP,
                   "each_year": bool(gap.abs().max() <= YEAR_GAP),
                   "missing_prices": out["missing_weight_mean"] <= MISSING_LIMIT}
    return out


# ---- run ------------------------------------------------------------------------------------
def summary(nav: pd.Series, bench: dict, start: str = START) -> dict:
    import bt
    win = {k: (max(a, start), b) for k, (a, b) in WINDOWS.items()}
    return {k: {m: float(v) for m, v in bt.metrics(nav.loc[a:b], bench).items()} for k, (a, b) in win.items()}


def judge(strategy: dict, qqq: dict, delayed_cagr: float, t: float) -> dict:
    d = {k: strategy[k]["cagr"] - qqq[k]["cagr"] for k in WINDOWS}
    g = {"skill_t": t >= 1.65, "full_window": d["full"] >= 0.005,
         "both_halves": min(d["first"], d["second"]) >= -0.01,
         "drawdown": all(strategy[k]["mdd"] >= qqq[k]["mdd"] - 0.03 for k in ("first", "second")),
         "delay": delayed_cagr >= qqq["full"]["cagr"]}
    g = {k: bool(v) for k, v in g.items()}
    rest = all(v for k, v in g.items() if k != "skill_t")
    return {"gates": g, "verdict": "PASS" if all(g.values()) else "HOLD" if rest and t >= 0.84 else "FAIL"}


def case(D: dict, V: pd.DataFrame, start: str = START) -> tuple[dict, dict]:
    """Everything the decision needs, for one start day and one set of index weights."""
    plan, late = schedule(D, V, 1, start), schedule(D, V, 2, start)
    info = {s: pick(D, V, s) for s in sorted({s for p in (plan, late) for _, _, s in p})}
    tg = {s: x[0] for s, x in info.items()}
    q = D["qqq"].loc[start:]
    bench = {"QQQ": q, "SPY": D["spy"].loc[start:]}
    out, navs = {}, {}
    for k, c in part1.COSTS.items():
        s, traded = simulate(D, plan, tg, c)
        l, _ = simulate(D, late, tg, c)
        h = part1.buy_hold(q.pct_change(), c)
        navs[f"strategy_{k}"], navs[f"late_{k}"], navs[f"QQQ_{k}"] = s, l, h
        out[k] = {"strategy": summary(s, bench, start), "QQQ": summary(h, bench, start),
                  "one_day_later": summary(l, bench, start)}
        out["traded_per_year"] = traded / (len(s) / 252)
    gross, _ = simulate(D, plan, tg, 0.0)
    navs["strategy_gross"] = gross
    bill = part1.cash_return(D["cal"], None).loc[start:].iloc[1:]
    s, x = gross.pct_change().iloc[1:] - bill, rebuilt(D, V).loc[start:].iloc[1:] - bill
    u, beta = part1.skill(s, x)
    t, a, n = part1.t5(u)
    out["skill"] = {"t": t, "excess_per_year": a, "beta": beta, "blocks": n,
                    "difference_vol": float((s - x).std() * 252 ** 0.5)}
    j = out[part1.JUDGED]
    out["decision"] = judge(j["strategy"], j["QQQ"], j["one_day_later"]["full"]["cagr"], t)
    return out, {"navs": navs, "plan": plan, "info": info}


def random_picks(D: dict, V: pd.DataFrame, plan: list, info: dict) -> dict:
    """Reference: same calendar, weights and pool, 20 names drawn at random. Before cost."""
    rng = np.random.default_rng(SEED)
    T = D["tr"]
    last = len(T) - 1
    grow, mine = np.ones((TRANCHES, RANDOM)), np.ones(TRANCHES)
    for k in range(TRANCHES):
        steps = [(f, s) for f, j, s in plan if j in (None, k)]
        for n, (f, s) in enumerate(steps):
            g = T.iloc[steps[n + 1][0] if n + 1 < len(steps) else last] / T.iloc[f]
            w, chosen, pool, cw = info[s]
            v = V.iloc[s]
            comp = {c: [m for m in v.index[v > 0] if data.COMPANY.get(m, m) == c] for c in pool}
            cv = np.array([v[comp[c]].sum() for c in pool])
            cg = np.array([(v[comp[c]] * g[comp[c]]).sum() for c in pool]) / cv
            own = w.index.isin([m for c in chosen for m in comp[c]])
            fixed, share = float((w[~own] * g[w.index[~own]]).sum()), float(w[own].sum())
            idx = np.argpartition(rng.random((RANDOM, len(pool))), PICKS - 1, axis=1)[:, :PICKS]
            grow[k] *= fixed + share * (cv[idx] * cg[idx]).sum(1) / cv[idx].sum(1)
            sel = [pool.index(c) for c in chosen]
            mine[k] *= fixed + share * (cv[sel] * cg[sel]).sum() / cv[sel].sum()
    years = (last - plan[0][0]) / 252
    r, m = grow.mean(0) ** (1 / years) - 1, float(mine.mean() ** (1 / years) - 1)
    return {"strategy_cagr": m, "random_median": float(np.median(r)), "random_95th": float(np.quantile(r, 0.95)),
            "percentile": float((r < m).mean())}


def run() -> int:
    result = HERE / "results" / "part2_v1.json"
    if result.exists():
        raise SystemExit("the registered run has already been made; see " + str(result))
    head = part1.committed()
    D = data.build()
    V = data.index_values(D)
    out: dict = {"commit": head, "windows": WINDOWS, "costs_per_side": part1.COSTS, "judged_cost": part1.JUDGED,
                 "gate": gate(D, V)}
    if not all(out["gate"]["pass"].values()):
        raise SystemExit("a data gate failed; no strategy return was computed\n" + json.dumps(out["gate"], indent=1))
    main, x = case(D, V)
    out.update(main)
    j = main[part1.JUDGED]
    import bt
    ret = {k: x["navs"][f"{k}_{part1.JUDGED}"].pct_change().dropna() for k in ("strategy", "QQQ")}
    fails_name = lambda c: "yahoo" not in D["source"][c]
    chosen = [(D["cal"][s], x["info"][s][1]) for _, _, s in x["plan"]]
    F = data.index_values(D, from_filing=True)
    keep = lambda c: {k: c[k] for k in (part1.JUDGED, "skill", "decision")}
    out["reference"] = {
        "SPY": summary(part1.buy_hold(D["spy"].loc[START:].pct_change(), part1.COSTS[part1.JUDGED]), {}),
        "by_year": {k: {str(y): float((1 + v).prod() - 1) for y, v in r.groupby(r.index.year)} for k, r in ret.items()},
        "random_picks": random_picks(D, V, x["plan"], x["info"]),
        "start_2008_06_30": keep(case(D, V, REFERENCE_START)[0]),
        "weights_from_filing_day": keep(case(D, F)[0]),
        "picks_weight_mean": float(np.mean([1 - i[3].nlargest(TOP).sum() for i in x["info"].values()])),
        "share_of_picks_delisted_names": float(np.mean([np.mean([fails_name(c) for c in p]) for _, p in chosen])),
        "share_of_pool_delisted_names": float(np.mean([np.mean([fails_name(c) for c in x["info"][s][2]])
                                                       for _, _, s in x["plan"]])),
        "drawdown_limits": {str(m): {w: {n: bool(j[n][w]["mdd"] >= -m / 100) for n in ("strategy", "QQQ")}
                                     for w in WINDOWS} for m in (25, 30, 35)}}
    files = [p for p in sorted(data.STORE.iterdir()) if p.is_file() and p.suffix in (".csv", ".json")]
    out["inputs_sha256"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    h = hashlib.sha256()
    for p in sorted((data.STORE / "px").glob("*.json")):
        h.update(p.name.encode() + p.read_bytes())
    out["inputs_sha256"]["px"] = h.hexdigest()
    result.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    pd.DataFrame(x["navs"]).to_csv(data.STORE.parent / "part2_nav_v1.csv")
    print(json.dumps({"decision": out["decision"], "skill": out["skill"]}, indent=1))
    return 0


def show_gate() -> int:
    D = data.build()
    print(json.dumps(gate(D, data.index_values(D)), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit({"gate": show_gate, "run": run}[sys.argv[1]]())
