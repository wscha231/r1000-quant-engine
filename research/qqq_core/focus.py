"""Fewer than ten stocks and cash: a stock enters only if all eight opinions agree. Rules: prereg/FOCUS_V1.md. RESEARCH ONLY.

  python research/qqq_core/focus.py dev       # 1974-1994 only; nothing later is read
  python research/qqq_core/focus.py run       # the registered test, 1995-01 to 2025-11, once

Private input: ELITE_DIR as in elite.py, plus ff3.csv (Ken French: month, mkt, rf). Needs lightgbm.
"""
from __future__ import annotations

import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import elite as e  # noqa: E402
from leaders_long import compare, cost, growth  # noqa: E402

NAMES, ENTER, LEAVE = 8, 0.8, 0.5       # places; the weakest opinion needed to enter; the weakest opinion allowed to stay
FALL, MEAN = -0.20, 10                  # crisis: this far under the 12-month high and under the mean of so many months
SKILL, EXTRA = 0.95, 0.01
RESULT = HERE / "results" / "focus_v1.json"
SPANS = {"full": (e.FIRST, e.LAST), "first_half": (e.FIRST, "2010-06"), "second_half": (e.MIDDLE, e.LAST), "since_2007": ("2007-01", e.LAST), "since_2016": ("2016-01", e.LAST)}


# ---------------------------------------------------------------- opinions
def opinions(d: dict, start: str) -> np.ndarray:
    """The eight opinions of ELITE_V1 kept apart: four horizons, line and trees, each a percentile among the month's 1,000."""
    months = d["months"]
    first = [t for t, m in enumerate(months) if m[5:] == "12" and months[min(t + 12, len(months) - 1)] >= start]
    e.SHARED.clear()
    e.SHARED.update({h: e.target(d, h) for h in e.HORIZONS} | {"d": d})
    P = np.full((len(d["m"]), 2 * len(e.HORIZONS)), np.nan)
    with ProcessPoolExecutor(4, mp_context=get_context("fork")) as ex:
        for h, t, *both in ex.map(e._year, [(t, h) for t in first for h in e.HORIZONS]):
            now, j = (d["m"] >= t) & (d["m"] < t + 12), e.HORIZONS.index(h)
            for i, v in enumerate(both):
                P[now, 2 * j + i] = pd.Series(v).groupby(d["m"][now]).rank(pct=True).to_numpy()
    return P


def weakest(d: dict, P: np.ndarray, chosen: np.ndarray) -> np.ndarray:
    """Month x stock: the lowest of the eight opinions for the stocks allowed that month, 0 for all others."""
    v = np.zeros((len(d["months"]), len(d["ids"])))
    v[d["m"][chosen], d["p"][chosen]] = np.nan_to_num(P[chosen].min(1))
    return v


def calm(market: pd.Series) -> np.ndarray:
    """False in a crisis: the market is 20% under its 12-month high and under its 10-month mean."""
    w = (1 + market.fillna(0.0)).cumprod()
    return ~((w / w.rolling(12, min_periods=1).max() - 1 < FALL) & (w < w.rolling(MEAN).mean())).to_numpy()


# ---------------------------------------------------------------- account
def account(d: dict, v: np.ndarray, start: str, spare: pd.Series, late: int = 0, returns: str = "R", ok: np.ndarray | None = None) -> tuple[pd.Series, dict]:
    """Eight places of an eighth. Entry: weakest opinion at least ENTER, best first. Exit: under LEAVE. Winners are not trimmed.

    A place without a stock earns `spare`. `ok` False: everything is sold and nothing is bought."""
    R, months, held, idle, out = d[returns], d["months"], {}, 1.0, {}
    traded, inside, count = 0.0, [], []
    for t in range(months.index(start) - 1 + late, len(months) - 1):
        if months[t + 1] > e.LAST:
            break
        now, open_ = v[t - late], ok is None or ok[t - late]
        total = idle + sum(held.values())
        out_ = [c for c in held if not (open_ and now[c] >= LEAVE and np.isfinite(R[t, c]))]
        fee, moved = cost(months[t]), sum(held.pop(c) for c in out_)
        idle += moved * (1 - fee)
        new = [c for c in np.lexsort((d["ids"], -now)) if now[c] >= ENTER and np.isfinite(R[t, c]) and c not in held][:NAMES - len(held)] if open_ else []
        for c in new:
            held[c] = min(total / NAMES, idle / (len(new) - new.index(c)) / (1 + fee))
            idle -= held[c] * (1 + fee)
            moved += held[c]
        traded += moved / 2 / total
        inside.append(sum(held.values()) / total)
        count.append(len(held))
        held = {c: x * (1 + np.nan_to_num(R[t + 1, c])) for c, x in held.items()}
        idle *= 1 + spare[months[t + 1]]
        out[months[t + 1]] = (idle + sum(held.values())) / total - 1
    facts = {"turnover_a_year": 12 * traded / len(out), "in_stocks_pct": 100 * np.mean(inside), "names": np.mean(count), "most_names": max(count)}
    return pd.Series(out), {k: round(float(x), 2) for k, x in facts.items()}


def drifting(rng, shape: tuple, keep: float) -> np.ndarray:
    """Scores without meaning that change as slowly as `keep` says: percentiles of a random walk pulled back to its mean."""
    x = np.empty(shape)
    x[0] = rng.normal(size=shape[1])
    for t in range(1, len(x)):
        x[t] = keep * x[t - 1] + (1 - keep ** 2) ** 0.5 * rng.normal(size=shape[1])
    return x


def luck(d: dict, v: np.ndarray, start: str, spare: pd.Series, times: int, seed: int = 20261225) -> dict:
    """Accounts with the same rules and as many entries allowed every month, but the scores are dealt to other stocks of the same 150."""
    rng, got = np.random.default_rng(seed), []
    base = -np.sort(-v, axis=1)
    allowed = v > 0
    for _ in range(times):
        x = np.where(allowed, drifting(rng, v.shape, 0.95), -np.inf)
        place = np.argsort(np.argsort(-x, axis=1, kind="stable"), axis=1)
        got.append(growth(account(d, np.where(allowed, np.take_along_axis(base, place, 1), 0.0), start, spare)[0]))
    return {"growth": np.array(got)}


# ---------------------------------------------------------------- verdict
def judge(main: pd.Series, late: pd.Series, harsh: pd.Series, random: np.ndarray, qqq: pd.Series) -> dict:
    full = main.index
    gap = lambda r, m: growth(r.reindex(m)) - growth(qqq.reindex(m))  # noqa: E731
    checks = {"better_than_95pct_of_random_picks": growth(main) > np.quantile(random, SKILL), "qqq_plus_1pp": gap(main, full) >= EXTRA,
              "both_halves": min(gap(main, full[full < e.MIDDLE]), gap(main, full[full >= e.MIDDLE])) >= 0,
              "one_month_late": gap(late, late.index) >= 0, "worse_endings": gap(harsh, full) >= 0}
    return {k: bool(x) for k, x in checks.items()} | {"passed": bool(all(checks.values()))}


def series(name: str, column: str = "ret") -> pd.Series:
    return pd.read_csv(e.folder() / name, index_col=0)[column]


def dev() -> None:
    d = e.load(e.DEV[1])
    v = weakest(d, opinions(d, e.DEV[0]), e.near(d))
    cash, nasdaq, ok = series("ff3.csv", "rf"), series("nasdaq.csv"), calm(pd.Series(d["market"], d["months"]))
    for n, spare, k in (("cash", cash, None), ("cash and crisis exit", cash, ok), ("index in empty places", nasdaq, None)):
        a, f = account(d, v, e.DEV[0], spare, ok=k)
        print(n, compare(a, nasdaq), f)
    r = luck(d, v, e.DEV[0], cash, 40)["growth"]
    print("random picks", [round(100 * float(np.quantile(r, q)), 1) for q in (0.05, 0.5, 0.95)])


def table(accounts: dict, qqq: pd.Series) -> dict:
    return {n: {k: compare(a.loc[x:z], qqq) for k, (x, z) in SPANS.items()} for n, a in accounts.items()}


def by_year(a: pd.Series, qqq: pd.Series) -> dict:
    g = pd.concat([a, qqq], axis=1, keys=["account", "qqq"]).dropna().groupby(lambda m: m[:4])
    return {k: [round(100 * float(x), 1) for x in (1 + y).prod() - 1] for k, y in g}


def run() -> None:
    if RESULT.exists():
        sys.exit("already run")
    d = e.load("2025-12")
    P, chosen = opinions(d, e.FIRST), e.near(d)
    np.save(e.folder() / "focus_opinions.npy", P)
    v, cash, qqq = weakest(d, P, chosen), series("ff3.csv", "rf"), series("qqq.csv")
    ok = calm(pd.Series(d["market"], d["months"]))
    ways = {"cash": dict(spare=cash), "cash_and_crisis_exit": dict(spare=cash, ok=ok), "qqq_in_empty_places": dict(spare=qqq)}
    got = {n: account(d, v, e.FIRST, **k) for n, k in ways.items()}
    main = got["cash"][0]
    if (main.index[0], main.index[-1], len(main)) != (e.FIRST, e.LAST, 371) or qqq.reindex(main.index).isna().any():
        sys.exit("BLOCKED: months missing")
    late, harsh = account(d, v, e.FIRST, cash, late=1)[0], account(d, v, e.FIRST, cash, returns="hard")[0]
    random = luck(d, v, e.FIRST, cash, 200)["growth"]
    out = {"verdict": judge(main, late, harsh, random, qqq), "accounts": table({n: a for n, (a, _) in got.items()}, qqq),
           "facts": {n: x for n, (_, x) in got.items()}, "one_month_late": compare(late, qqq), "worse_endings": compare(harsh, qqq),
           "random_picks_cagr_pct": {str(q): round(100 * float(np.quantile(random, q / 100)), 2) for q in (5, 50, 95)},
           "random_picks_below_pct": round(100 * float((random < growth(main)).mean()), 1),
           "crisis_months": [m for m, x in zip(d["months"], ok) if not x and m >= "1994-12"], "years_pct": by_year(main, qqq),
           "input_sha256": {n: hashlib.sha256((e.folder() / n).read_bytes()).hexdigest() for n in ("elite.parquet", "returns.parquet", "qqq.csv", "nasdaq.csv", "ff3.csv")}}
    pd.DataFrame({n: a for n, (a, _) in got.items()}).to_csv(e.folder() / "focus_nav.csv")
    RESULT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    {"dev": dev, "run": run}[sys.argv[1]]()
