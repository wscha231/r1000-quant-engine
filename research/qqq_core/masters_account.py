"""Ten-year account backtest of the Buffett and Druckenmiller parts. Rules: prereg/MASTERS_ACCOUNT_V1.md. RESEARCH ONLY.

  python research/qqq_core/masters_account.py run     # once -> results/masters_account_v1.json

Private inputs are those of masters_v1.py.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "clean_v2")]
import analyst_v1 as base  # noqa: E402
import masters_v1 as m  # noqa: E402

COST, SLOTS, PICKS, FIRST_BUY, END = 0.0025, 4, 5, "2016-02-29", "2026-12-18"
BUY_MONTHS = (2, 5, 8, 11)
WINDOWS = {"full": ("2016-03-01", END), "last_8_years": ("2018-12-18", END)}
RESULT = HERE / "results" / "masters_account_v1.json"


# ---------------------------------------------------------------- engine
def simulate(R: np.ndarray, start: int, w: np.ndarray, plan: dict, cost: float = COST) -> np.ndarray:
    """NAV from the close of day `start`. plan[i] is called with the drifted weights at the close of day i and returns the new ones."""
    nav, out = 1.0 - cost, [1.0]
    for i in range(start + 1, len(R)):
        g = 1.0 + float(w @ R[i])
        nav *= g
        w = w * (1.0 + R[i]) / g
        if i in plan:
            new = plan[i](w)
            nav *= 1.0 - cost * float(np.abs(new - w).sum())
            w = new
        out.append(nav)
    return np.array(out)


def fixed(w: np.ndarray):
    return lambda now: w


# ---------------------------------------------------------------- stock part
def choose(scores: pd.DataFrame, held: set, cik: dict, n: int = PICKS) -> list[str]:
    """Highest scores first, one line per company (the more traded one), nothing already held in another slot."""
    x = scores.assign(co=[cik.get(c, c) for c in scores.index]).sort_values("dollar", ascending=False, kind="stable").drop_duplicates("co")
    taken = {cik.get(c, c) for c in held}
    x = x[~x["co"].isin(taken)]
    return sorted(x.index, key=lambda c: (-round(x.at[c, "score"], 12), c))[:n]


def schedule(scores: dict, hot: dict, cik: dict, avoid: bool) -> list[tuple]:
    """(month-end, slot, names to buy or None, names to sell to QQQ). Slot k is renewed once a year in the k-th buying month."""
    slots, out = [[] for _ in range(SLOTS)], []
    for t in sorted(scores):
        if avoid:
            for k in range(SLOTS):
                bad = [c for c in slots[k] if c in hot[t]]
                if bad:
                    slots[k] = [c for c in slots[k] if c not in bad]
                    out.append((t, k, None, bad))
        if t.month in BUY_MONTHS:
            k = BUY_MONTHS.index(t.month)
            other = {c for j in range(SLOTS) if j != k for c in slots[j]}
            x = scores[t]
            slots[k] = choose(x[~x.index.isin(hot[t])] if avoid else x, other, cik)
            out.append((t, k, list(slots[k]), None))
    return out


def stock_part(R: np.ndarray, col: dict, after: dict, start: int, moves: list[tuple]) -> tuple[np.ndarray, list[int]]:
    """Four separate quarters of the money. Each waits in QQQ, buys five stocks in equal amounts and keeps them a year."""
    q, n, total = col["QQQ"], R.shape[1], 0.0
    for k in range(SLOTS):
        w0, plan = np.zeros(n), {}
        w0[q] = 1.0
        begin = w0
        for t, slot, buy, sell in moves:
            if slot != k:
                continue
            if buy is not None:
                w = np.zeros(n)
                w[[col[c] for c in buy]] = 1.0 / len(buy)
                step = fixed(w)
            else:
                def step(now, gone=tuple(col[c] for c in sell)):
                    new = now.copy()
                    new[q] += new[list(gone)].sum()
                    new[list(gone)] = 0.0
                    return new
            i = after[t]
            if i == start and buy is not None:
                begin = w                                       # the first group is bought when the account opens
            elif i in plan:                                     # an overheated sale and the renewal fall on one day
                first = plan[i]
                plan[i] = lambda now, a=first, b=step: b(a(now))
            else:
                plan[i] = step
        total = total + simulate(R, start, begin, plan) / SLOTS
    return total


# ---------------------------------------------------------------- measures
def measure(nav: pd.Series, q: pd.Series) -> dict:
    out = {}
    for k, (a, b) in WINDOWS.items():
        n, z = nav.loc[a:b], q.loc[a:b]
        years = (n.index[-1] - n.index[0]).days / 365.25
        month = lambda s: s.groupby(s.index.to_period("M")).last().pct_change().dropna()  # noqa: E731
        d = (month(n) - month(z)).dropna()
        out[k] = {"cagr": float((n.iloc[-1] / n.iloc[0]) ** (1 / years) - 1), "mdd": float((n / n.cummax() - 1).min()),
                  "from_100000": float(100000 * n.iloc[-1] / n.iloc[0]), "vs_QQQ_t": base.tstat(d) if d.abs().sum() > 0 else None}
    y = nav.groupby(nav.index.year).last()
    y = pd.concat([pd.Series({y.index[0] - 1: 1.0}), y]).pct_change().dropna()
    return out | {"by_year": {str(k): round(float(v), 4) for k, v in y.items()}}


def luck(F: np.ndarray, col: dict, after: dict, start: int, pools: dict, draws: int = 1000) -> np.ndarray:
    """Final value of the stock part when each renewal buys five random stocks of the pool instead (costs in, QQQ while waiting)."""
    rng, last = np.random.default_rng(20261223), len(F) - 1
    total = np.zeros(draws)
    for k, month in enumerate(BUY_MONTHS):
        ts = [t for t in sorted(pools) if t.month == month]
        v = np.full(draws, (1 - COST) * F[after[ts[0]], col["QQQ"]] / F[start, col["QQQ"]] * (1 - (2 * COST if after[ts[0]] > start else 0)))
        for t, u in zip(ts, ts[1:] + [None]):
            i, j = after[t], after[u] if u is not None else last
            g = F[j, [col[c] for c in pools[t]]] / F[i, [col[c] for c in pools[t]]]
            pick = np.array([rng.choice(len(g), PICKS, replace=False) for _ in range(draws)])
            v = v * g[pick].mean(axis=1) * (1 - 2 * COST if u is not None else 1)
        total += v / SLOTS
    return total


# ---------------------------------------------------------------- the accounts
def accounts() -> tuple[dict, dict]:
    import bt
    import exposure_v2 as ex
    import institutions_v1 as inst
    import part1 as p1
    A, C, V, P, _, _, sector, h = base.load(with_events=False)
    E = p1.us_returns()[0]
    A = A[A.index <= END]
    F = A.ffill()
    names = list(A.columns)
    D = F.pct_change(fill_method=None).fillna(0.0)
    D["2x fund"], D["T-bills"] = E["two"].reindex(D.index), E["cash"].reindex(D.index)    # names no stock can have
    col, R = {c: i for i, c in enumerate(D.columns)}, D.to_numpy()
    s = pd.Series(A.index, index=A.index).groupby(A.index.to_period("M")).last()
    ends = [t for t in s if t >= pd.Timestamp(FIRST_BUY) and A.index.get_loc(t) + 1 < len(A) and t.to_period("M") != A.index[-1].to_period("M")]
    after = {t: A.index.get_loc(t) + 1 for t in ends}
    start = after[ends[0]]

    f, cik, scores, hot = pd.read_parquet(m.fundamentals_file()), m.cik_map(), {}, {}
    for t in ends:
        live = base.tradable(A, C, V, P, sorted(c for c in bt.membership_at(h, t)[0] if c in col and c not in bt.ETFS), t)
        x = m.compounders(f, cik, A, live, sector, t) if t.month in BUY_MONTHS else pd.DataFrame()
        if len(x):
            i = A.index.get_loc(t)
            x["dollar"] = (C[x.index].iloc[i - 19: i + 1] * V[x.index].iloc[i - 19: i + 1]).median()
        scores[t] = x
        o = m.overheated(A, V, live, t) if t >= pd.Timestamp(m.HOT_FIRST) else None
        hot[t] = set() if o is None else set(o.index[o["hot"]])

    days = A.index[start:]
    part = {k: stock_part(R, col, after, start, schedule(scores, hot, cik, k)) for k in (False, True)}
    rate = m.easing(ex.fred("IR3TIB01USM156N")).fillna(1.0)
    level = {t: float(rate.get(t.to_period("M"), 1.0)) for t in ends}

    # account of four pieces: stock part, QQQ, QLD, cash; reset after every month-end
    def mix(stock: np.ndarray, share: float, use_level: bool) -> np.ndarray:
        piece = np.zeros((len(days), 4))
        piece[1:, 0] = stock[1:] / stock[:-1] - 1
        piece[:, 1:] = R[start:][:, [col["QQQ"], col["2x fund"], col["T-bills"]]]

        def weights(t):
            e = level[t] if use_level else 1.0
            return np.array([share, 1 - share - abs(e - 1), max(e - 1, 0), max(1 - e, 0)])
        plan = {after[t] - start: fixed(weights(t)) for t in ends if after[t] > start}
        return simulate(piece, 0, weights(ends[0]), plan)

    def hold(c):
        w = np.zeros(R.shape[1])
        w[col[c]] = 1.0
        return simulate(R, start, w, {})

    navs = {"QQQ": hold("QQQ"), "SPY": hold("SPY"), "berkshire_stock": hold("BRK-B"),
            "quality_20": part[False], "quality_20_sell_overheated": part[True],
            "QQQ_with_liquidity": mix(part[True], 0.0, True), "combined": mix(part[True], 0.5, True)}

    held, tickers = inst.load_holdings(), inst.tickers()
    copy = {}
    for k, c in m.MANAGERS.items():
        d = held[held["cik"].str.zfill(10) == c].assign(ticker=lambda y: y["cusip"].map(tickers))
        d = d[d["ticker"].isin(col)]
        copy[k] = {t: m.copy_weights(d, A, t) for t in ends}
    copy["both_managers"] = {t: copy["berkshire"][t].div(2).add(copy["duquesne"][t].div(2), fill_value=0) for t in ends}
    for k, w in copy.items():
        full = {t: x.reindex(D.columns).fillna(0.0).to_numpy() for t, x in w.items()}
        navs[f"copy_{k}"] = simulate(R, start, full[ends[0]], {after[t]: fixed(full[t]) for t in ends if after[t] > start})
    navs = {k: pd.Series(v, index=days) for k, v in navs.items()}

    pools = {t: [c for c in x.index] for t, x in scores.items() if len(x)}
    top = {t: base.groups(x["score"])[0] for t, x in scores.items() if len(x)}
    years, draws = (days[-1] - days[0]).days / 365.25, {}
    for k, p in (("any_candidate", pools), ("top_fifth", top)):
        z = luck(F[names].to_numpy(), col, after, start, p)
        draws[k] = {"cagr_5_50_95": [float(v ** (1 / years) - 1) for v in np.percentile(z, (5, 50, 95))],
                    "share_above_QQQ": float((z > navs["QQQ"].iloc[-1]).mean()), "share_below_quality_20": float((z < navs["quality_20"].iloc[-1]).mean())}
    info = {"start": str(days[0].date()), "end": str(days[-1].date()), "years": years, "random_stock_choice": draws,
            "overheated_sales": sum(len(x[3]) for x in schedule(scores, hot, cik, True) if x[3]),
            "liquidity_months": {str(e): sum(v == e for v in level.values()) for e in (1.25, 1.0, 0.75)}}
    return navs, info


def run() -> int:
    if RESULT.exists():
        raise SystemExit("already run once; see " + str(RESULT))
    from signals_long import committed
    code = committed()
    navs, info = accounts()
    out = {"code": code, **info, "accounts": {k: measure(v, navs["QQQ"]) for k, v in navs.items()}}
    pd.DataFrame(navs).to_csv(m.fundamentals_file().parent / "masters_account_v1_nav.csv")
    RESULT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit({"run": run}[sys.argv[1]]())
