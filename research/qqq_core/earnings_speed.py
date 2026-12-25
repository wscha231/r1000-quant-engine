"""Buying right after strong earnings releases. Rules: prereg/EARNINGS_SPEED_V1.md. RESEARCH ONLY.

  python research/qqq_core/earnings_speed.py dev     # data cut at 2020-12-31, prints only
  python research/qqq_core/earnings_speed.py run     # once -> results/earnings_speed_v1.json

Private input: EARNINGS_SPEED_DIR with ev_<year>.parquet (one row per release: name, cik, at, day, i, d_rev, d_ni, ac_rev,
ac_ni, react) and A_<year>.parquet (daily levels with dividends, column QQQ), both cut at the end of the study.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

COST, SLOTS, BACK, LEAST = 0.0025, 30, 63, 150
BUY, STAY, WAIT = 0.95, 0.80, 100          # share of recent releases beaten to buy, to stay; sessions without a release
DRAWS = 500
RULES = {"growth": ["growth", "react"], "accel": ["accel", "react"]}
FIRST = {"dev": "2016-05-02", "run": "2021-01-04"}
RESULT = Path(__file__).resolve().parent / "results" / "earnings_speed_v1.json"


def place(v, i: np.ndarray) -> np.ndarray:
    """Share of the releases of the last 63 sessions, the own day included, that this one beats."""
    v, out = np.asarray(v, float), np.full(len(i), np.nan)
    for a in range(len(i)):
        w = v[(i <= i[a]) & (i > i[a] - BACK)]
        w = w[np.isfinite(w)]
        if np.isfinite(v[a]) and len(w) >= LEAST:
            out[a] = (w < v[a]).mean()
    return out


def strength(x: pd.DataFrame, parts: list[str]) -> np.ndarray:
    i, p = x.i.to_numpy(), {k: place(x[k], x.i.to_numpy()) for k in ("d_rev", "d_ni", "ac_rev", "ac_ni", "react")}
    group = {"growth": (p["d_rev"] + p["d_ni"]) / 2, "accel": (p["ac_rev"] + p["ac_ni"]) / 2, "react": p["react"]}
    return place(sum(group[k] for k in parts), i)


def account(x: pd.DataFrame, s: np.ndarray, L: pd.DataFrame, first: str, late: int = 0, cost: float = COST) -> tuple[pd.Series, dict]:
    """The reaction ends at the close after the reaction day; orders fill one close later. Free money waits in QQQ."""
    v, col = L.to_numpy(), {c: k for k, c in enumerate(L.columns)}
    q, start = col["QQQ"], L.index.searchsorted(pd.Timestamp(first))
    todo: dict[int, list] = {}
    for name, i, r in zip(x.name, x.i, s):
        todo.setdefault(int(i) + 2 + late, []).append((-1.0 if np.isnan(r) else r, name))
    rest, held, seen, out, bought, spent = (1 - cost) / v[start, q], {}, {}, [], 0, 0.0
    for d in range(start, len(v)):
        news = sorted(todo.get(d, []), key=lambda z: (-z[0], z[1]))
        total = rest * v[d, q] + sum(u * v[d, c] for c, u in held.items())
        for r, name in news:
            if col[name] in held:
                seen[col[name]] = d
        weak = {col[n] for r, n in news if r < STAY} | {c for c in held if d - seen[c] > WAIT}
        for c in [c for c in held if c in weak]:
            money = held.pop(c) * v[d, c]
            rest += money * (1 - cost) ** 2 / v[d, q]
            spent += 2 * money / total
        for r, name in news:
            c = col[name]
            if r >= BUY and c not in held and len(held) < SLOTS and np.isfinite(v[d, c]):
                money = min(total / SLOTS, rest * v[d, q])
                rest -= money / v[d, q]
                held[c], seen[c] = money * (1 - cost) ** 2 / v[d, c], d
                bought, spent = bought + 1, spent + 2 * money / total
        out.append((rest * v[d, q] + sum(u * v[d, c] for c, u in held.items()), len(held)))
    years = (len(v) - start) / 252
    n = np.array([k for _, k in out])
    return pd.Series([a for a, _ in out], L.index[start:]), {"bought_a_year": bought / years, "traded_a_year": spent / years, "names": float(n[63:].mean())}


def yearly(x: pd.Series) -> float:
    return float((x.iloc[-1] / x.iloc[0]) ** (365.25 / (x.index[-1] - x.index[0]).days) - 1)


def measure(nav: pd.Series, qqq: pd.Series) -> dict:
    q = qqq.reindex(nav.index)
    half = nav.index[len(nav) // 2]
    e = pd.concat([nav, q], axis=1, keys=["a", "q"]).groupby(nav.index.to_period("M")).last().pct_change().dropna()
    d = e.a - e.q
    y = pd.concat([nav, q], axis=1).groupby(nav.index.year).last()
    y = (y / y.shift().fillna(pd.Series([nav.iloc[0], q.iloc[0]], y.columns)) - 1) * 100
    return {"cagr_pct": round(100 * yearly(nav), 2), "qqq_pct": round(100 * yearly(q), 2),
            "halves_pct": [round(100 * (yearly(nav[a]) - yearly(q[a])), 2) for a in (slice(None, half), slice(half, None))],
            "t": round(float(d.mean() / d.std() * len(d) ** 0.5), 2), "drawdown_pct": round(100 * float((nav / nav.cummax() - 1).min()), 1),
            "qqq_drawdown_pct": round(100 * float((q / q.cummax() - 1).min()), 1), "years_pct": {int(k): [round(float(v), 1) for v in r] for k, r in zip(y.index, y.to_numpy())}}


def judge(r: dict, late: dict, beaten: float) -> str:
    more, steady = r["cagr_pct"] - r["qqq_pct"], min(r["halves_pct"]) >= -1.0 and late["cagr_pct"] >= late["qqq_pct"]
    if more >= 2.0 and r["t"] >= 2.0 and steady and beaten >= 0.95:
        return "pass"
    return "watch" if more >= 0.5 and steady and beaten >= 0.90 else "fail"


def study(year: int, first: str, draws: int) -> dict:
    d = Path(os.environ["EARNINGS_SPEED_DIR"])
    x, L = pd.read_parquet(d / f"ev_{year}.parquet"), pd.read_parquet(d / f"A_{year}.parquet")
    out = {"window": [str(L.index[L.index.searchsorted(pd.Timestamp(first))].date()), str(L.index[-1].date())], "releases": int((x.day >= first).sum())}
    rng = np.random.default_rng(20261225)
    luck = np.array([account(x, rng.random(len(x)), L, first)[0].iloc[-1] for _ in range(draws)])
    span = (L.index[-1] - pd.Timestamp(out["window"][0])).days / 365.25
    out["random_releases_pct"] = {str(p): round(100 * (float(np.percentile(luck, p)) ** (1 / span) - 1), 2) for p in (5, 50, 95)}
    for name, parts in RULES.items():
        s = strength(x, parts)
        nav, facts = account(x, s, L, first)
        r, late = measure(nav, L["QQQ"]), measure(account(x, s, L, first, late=1)[0], L["QQQ"])
        free, beaten = account(x, s, L, first, cost=0.0)[0], float((luck < nav.iloc[-1]).mean())
        out[name] = {"verdict": judge(r, late, beaten), **r, "one_day_later_pct": late["cagr_pct"], "no_cost_pct": round(100 * yearly(free), 2),
                     "random_beaten": round(beaten, 3), **{k: round(v, 1) for k, v in facts.items()}}
    return out


if __name__ == "__main__":
    if sys.argv[1:] == ["dev"]:
        print(json.dumps(study(2020, FIRST["dev"], 40), indent=1))
    elif sys.argv[1:] == ["run"] and not RESULT.exists():
        res = study(2026, FIRST["run"], DRAWS)
        RESULT.write_text(json.dumps(res, indent=1) + "\n")
        print(json.dumps(res, indent=1))
    else:
        sys.exit("dev, or run once")
