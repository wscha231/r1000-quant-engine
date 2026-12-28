"""Early leaders: weights re-learnt every year from finished outcomes only. Rules: prereg/LEADERS_V1.md. RESEARCH ONLY.

  python research/qqq_core/leaders_v1.py dev     # data cut at 2020-12-31, prints only
  python research/qqq_core/leaders_v1.py run     # once -> results/leaders_v1_corrected.json

Private inputs: those of masters_v1.py and <store>/leaders_v1/fundamentals.parquet (leaders_data.py build).
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "clean_v2")]
import analyst_v1 as base  # noqa: E402
import bt  # noqa: E402
import leaders_data as ld  # noqa: E402
import masters_v1 as m  # noqa: E402

COST, SLOTS, KEEP, YEAR, WINDOW, LEADER = 0.0025, 20, 100, 252, 36, 0.10
RIDGE = (0.3, 3.0)
SETS = {"all": ld.FEATURES, "company": ld.FUNDAMENTAL + ld.VALUE, "no_size_no_risk": [c for c in ld.FEATURES if c not in ("size", "vol")]}
FIRST, SEALED, END = pd.Timestamp("2016-02-29"), pd.Timestamp("2020-12-31"), pd.Timestamp("2026-12-18")
DRAWS, REST = 1000, "QQQ"
RESULT = HERE / "results" / "leaders_v1_corrected.json"    # leaders_v1.json is the run before the erratum


# ---------------------------------------------------------------- learning
def learn(X: np.ndarray, y: np.ndarray, months: np.ndarray, lam: float) -> np.ndarray:
    """Ridge weights; every month counts the same whatever its number of names."""
    w = 1.0 / pd.Series(months).map(pd.Series(months).value_counts()).to_numpy()
    G = (X * w[:, None]).T @ X
    return np.linalg.solve(G + lam * np.trace(G) / X.shape[1] * np.eye(X.shape[1]), (X * w[:, None]).T @ y)


def teachers(days: list, done: dict, t: pd.Timestamp) -> list:
    """The 36 latest month-ends whose one-year outcome was complete before day t."""
    return [d for d in days if d in done and done[d] < t][-WINDOW:]


def scores(panel: dict, outcome: dict, done: dict) -> dict:
    """month-end -> score of every name. Weights are learnt each December month-end and used for twelve decisions."""
    days = sorted(panel)
    rank = {t: panel[t].rank(pct=True).fillna(0.5) - 0.5 for t in days}
    win = {t: (outcome[t].rank(pct=True) > 1 - LEADER).where(outcome[t].notna()).astype(float) - LEADER for t in done}
    out, models = {}, None
    for t in days:
        if t.month == 12 or models is None:
            past = teachers(days, done, t)
            if len(past) == WINDOW:
                X, y = pd.concat([rank[d] for d in past]), pd.concat([win[d] for d in past]).to_numpy()
                mo, ok = np.repeat(np.arange(len(past)), [len(rank[d]) for d in past]), np.isfinite(y)
                models = [(c, learn(X[c].to_numpy()[ok], y[ok], mo[ok], lam)) for c in SETS.values() for lam in RIDGE]
            elif t.month == 12:
                models = None
        if models is not None:
            s = [pd.Series(rank[t][c].to_numpy() @ w, rank[t].index).rank(pct=True) for c, w in models]
            out[t] = sum(s) / len(s)
    return out


# ---------------------------------------------------------------- account
def order(s: pd.Series) -> list[str]:
    return sorted(s.index, key=lambda c: (-round(s[c], 12), c))


def fund(cash: float, spare: float, buys: int, before: float, slots: int, cost: float) -> tuple[float, float]:
    """Money for each of `buys` new names, and how much of the waiting QQQ (`spare`) is sold to pay for them."""
    each = min((cash + spare * (1 - cost)) / buys, 1.5 * before / slots)
    return each, min(spare, max(0.0, each * buys - cash) / (1 - cost))


def account(L: pd.DataFrame, ranked: dict, cik: dict, cost: float = COST, late: int = 1, slots: int = SLOTS, keep: int = KEEP):
    """Buy the best names at the close `late` days after the decision; sell a name only when it leaves the best `keep`.

    A new name gets at most 1.5 slots of money. What is left over waits in QQQ and pays for later purchases.
    """
    v, col, cal = L.to_numpy(), {c: k for k, c in enumerate(L.columns)}, L.index
    todo = {cal.get_loc(t) + late: t for t in ranked if cal.get_loc(t) + late < len(cal)}
    cash, held, nav, sold, log = 1.0, {}, [], 0, []
    worth = lambda i: cash + sum(u * v[i, col[c]] for c, u in held.items())  # noqa: E731
    for i in range(min(todo), len(cal)):
        if i in todo:
            names, before = ranked[todo[i]], worth(i)
            best = set(names[:keep])
            for c in [c for c in held if c not in best and c != REST]:
                cash += held.pop(c) * v[i, col[c]] * (1 - cost)
                sold += 1
            full = {c for c in held if c != REST}
            owned, new = {cik.get(c, c) for c in full}, []
            for c in names:
                if len(full) + len(new) == slots:
                    break
                if cik.get(c, c) not in owned:
                    new.append(c)
                    owned.add(cik.get(c, c))
            if new:
                each, part = fund(cash, held.get(REST, 0.0) * v[i, col[REST]], len(new), before, slots, cost)
                if part > 0:
                    held[REST] -= part / v[i, col[REST]]
                    cash += part * (1 - cost)
                for c in new:
                    held[c] = each * (1 - cost) / v[i, col[c]]
                    cash -= each
            if cash > 1e-9 * before:
                held[REST] = held.get(REST, 0.0) + cash * (1 - cost) / v[i, col[REST]]
                cash = 0.0
            log.append((todo[i], {c: u * v[i, col[c]] / worth(i) for c, u in held.items()}))
        nav.append(worth(i))
    return pd.Series(nav, cal[min(todo):]), {"months": len(log), "sold": sold, "log": log}


def luck(L: pd.DataFrame, names: dict, leave: float, draws: int = DRAWS, seed: int = 20261224, slots: int = SLOTS) -> np.ndarray:
    """Final value of accounts that pick at random from the same lists and replace as many names a month.

    Money that is left over waits in QQQ and pays for later purchases, as in `account`.
    """
    rng, v, col, cal = np.random.default_rng(seed), L.to_numpy(), {c: k for k, c in enumerate(L.columns)}, L.index
    steps = [(cal.get_loc(t) + 1, [col[c] for c in names[t]]) for t in sorted(names) if cal.get_loc(t) + 1 < len(cal)]
    out = []
    for _ in range(draws):
        cash, held, rest = 1.0, {}, 0.0
        for i, pool in steps:
            ok, q = set(pool), v[i, col[REST]]
            before = cash + rest * q + sum(u * v[i, c] for c, u in held.items())
            for c in [c for c in held if c not in ok or rng.random() < leave]:
                cash += held.pop(c) * v[i, c] * (1 - COST)
            new = [c for c in rng.permutation(pool) if c not in held][: slots - len(held)]
            if new:
                each, part = fund(cash, rest * q, len(new), before, slots, COST)
                rest, cash = rest - part / q, cash + part * (1 - COST)
                for c in new:
                    held[c] = each * (1 - COST) / v[i, c]
                    cash -= each
            if cash > 1e-9 * before:
                rest, cash = rest + cash * (1 - COST) / q, 0.0
        out.append(cash + rest * v[-1, col[REST]] + sum(u * v[-1, c] for c, u in held.items()))
    return np.array(out)


# ---------------------------------------------------------------- measuring
def yearly(x: pd.Series) -> float:
    return float((x.iloc[-1] / x.iloc[0]) ** (365.25 / (x.index[-1] - x.index[0]).days) - 1)


def by_month(x: pd.Series) -> pd.Series:
    e = x.groupby(x.index.to_period("M")).last()
    return pd.concat([pd.Series([x.iloc[0]], [e.index[0] - 1]), e]).pct_change().dropna()


def measure(nav: pd.Series, q: pd.Series) -> dict:
    q = q.reindex(nav.index)
    d, half = by_month(nav) - by_month(q), nav.index[len(nav) // 2]
    y = lambda x: x.groupby(x.index.year).last() / x.groupby(x.index.year).last().shift().fillna(x.iloc[0]) - 1  # noqa: E731
    return {"cagr": yearly(nav), "qqq": yearly(q), "excess": yearly(nav) - yearly(q),
            "halves": [yearly(nav[:half]) - yearly(q[:half]), yearly(nav[half:]) - yearly(q[half:])],
            "t": float(d.mean() / d.std() * np.sqrt(len(d))), "max_dd": float((nav / nav.cummax() - 1).min()),
            "qqq_max_dd": float((q / q.cummax() - 1).min()), "end_100k": float(1e5 * nav.iloc[-1] / nav.iloc[0]),
            "qqq_end_100k": float(1e5 * q.iloc[-1] / q.iloc[0]),
            "years": {int(k): [float(a), float(b)] for (k, a), b in zip(y(nav).items(), y(q))}}


def verdict(r: dict, late: dict, beaten: float) -> str:
    steady = min(r["halves"]) >= -0.01 and late["excess"] >= 0
    if r["excess"] >= 0.02 and r["t"] >= 2.0 and steady and beaten >= 0.95:
        return "pass"
    return "watch" if r["excess"] >= 0.005 and steady and beaten >= 0.90 else "fail"


# ---------------------------------------------------------------- run
_G: dict = {}


def _month(t):
    return t, ld.month(_G["A"], _G["W"], _G["tables"], _G["names"][t], _G["size"][t], _G["cik"], t)


def prepare(end: pd.Timestamp) -> dict:
    """Panel up to `end`. Later prices, filings and members are dropped before anything is computed."""
    A, C, V, P, _, _, _, h = base.load(with_events=False)
    A, C, V, P, h = A[:end], C[:end], V[:end], P[:end], h[h.avail <= end]
    days = [t for t in pd.Series(A.index, A.index).groupby(A.index.to_period("M")).last() if FIRST <= t and (t < end or t == SEALED)]
    member = {t: bt.membership_at(h, t) for t in days}
    names = {t: base.tradable(A, C, V, P, sorted(c for c in member[t][0] if c in A.columns and c not in bt.ETFS), t) for t in days}
    L = A.ffill()
    f = ld.measures(pd.read_parquet(ld.store() / "fundamentals.parquet"))
    _G.update(A=A, W=L.loc[pd.Series(A.index, A.index).groupby(A.index.to_period("M")).last()], cik=m.cik_map(), names=names,
              size={t: member[t][1] for t in days}, tables={k: v[v.avail <= end] for k, v in f.items()})
    with ProcessPoolExecutor(3) as ex:
        panel = dict(ex.map(_month, days, chunksize=6))
    outcome, done = {}, {}
    for t in days:
        i = A.index.get_loc(t) + 1
        if i + YEAR < len(A):
            outcome[t], done[t] = L[names[t]].iloc[i + YEAR] / L[names[t]].iloc[i] - 1, A.index[i + YEAR]
    return {"L": L, "names": names, "panel": panel, "outcome": outcome, "done": done, "cik": _G["cik"]}


def half_half(a: pd.Series, q: pd.Series) -> pd.Series:
    """Half in the account, half in QQQ, evened out at the first trading day of each year (cost on the amount moved)."""
    x, y, out = 0.5, 0.5, []
    ra, rq = a.pct_change().fillna(0), q.reindex(a.index).pct_change().fillna(0)
    for k, d in enumerate(a.index):
        x, y = x * (1 + ra.iloc[k]), y * (1 + rq.iloc[k])
        if k and d.year != a.index[k - 1].year:
            s = x + y - 2 * COST * abs(x - y) / 2
            x = y = s / 2
        out.append(x + y)
    return pd.Series(out, a.index)


def study(end: pd.Timestamp, first: pd.Timestamp, draws: int = DRAWS) -> tuple[dict, dict]:
    D = prepare(end)
    s = {t: order(x) for t, x in scores(D["panel"], D["outcome"], D["done"]).items() if t >= first}
    L, q = D["L"], D["L"]["QQQ"]
    nav, log = account(L, s, D["cik"])
    late, _ = account(L, s, D["cik"], late=2)
    leave = max(0.0, log["sold"] / (log["months"] * SLOTS))
    r, rl = measure(nav, q), measure(late, q)
    final = luck(L, {t: D["names"][t] for t in s}, leave, draws)
    beaten = float((final < nav.iloc[-1]).mean())
    gain = {}
    for (t, w), (u, _) in zip(log["log"], log["log"][1:] + [(end, None)]):
        a, b = L.index.get_loc(t) + 1, min(L.index.get_loc(u) + 1, len(L) - 1) if u in L.index else len(L) - 1
        for c, x in w.items():
            gain[c] = gain.get(c, 0.0) + x * float(L[c].iloc[b] / L[c].iloc[a] - 1)
    res = {"window": [str(nav.index[0].date()), str(nav.index[-1].date())], "leaders": r, "one_day_later": rl,
           "half_qqq": measure(half_half(nav, q), q), "no_cost": measure(account(L, s, D["cik"], cost=0.0)[0], q),
           "random": {"median": float(np.median(final) ** (365.25 / (nav.index[-1] - nav.index[0]).days) - 1), "beaten": beaten,
                      "share_above_qqq": float((final > q.reindex(nav.index).iloc[-1] / q.reindex(nav.index).iloc[0]).mean())},
           "sold_per_year": 12 * log["sold"] / log["months"],
           "share_of_gain_top3": float(sum(sorted(gain.values())[-3:]) / sum(gain.values())), "names_held": len(gain),
           "verdict": verdict(r, rl, beaten)}
    return res, {"nav": nav, "late": late, "log": log["log"], "ranked": s, "D": D, "gain": gain}


def run(mode: str) -> int:
    if mode == "dev":
        res, _ = study(SEALED, pd.Timestamp("2019-12-31"))
        print(json.dumps(res, indent=1))
        return 0
    if RESULT.exists():
        print("already run")
        return 1
    res, full = study(END, SEALED)
    RESULT.write_text(json.dumps(res, indent=1) + "\n")
    out = ld.store()
    pd.DataFrame({"leaders": full["nav"], "one_day_later": full["late"]}).to_csv(out / "nav.csv")
    pd.DataFrame([(str(t.date()), c, w) for t, x in full["log"] for c, w in x.items()], columns=["day", "name", "weight"]).to_csv(out / "held.csv", index=False)
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1]) if sys.argv[1:] in (["dev"], ["run"]) else 2)
