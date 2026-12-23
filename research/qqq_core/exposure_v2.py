"""QLD / cash ladder around QQQ. Registration: prereg/EXPOSURE_V2.md. RESEARCH ONLY.

  export R1000_PRIVATE_DATA_DIR=<private store>
  python research/qqq_core/exposure_v2.py placebo   # false-pass rate of date-shifted signals (no real result shown)
  python research/qqq_core/exposure_v2.py run       # the single registered run -> results/exposure_v2.json

Inputs: <store>/qqq_core/part1/raw (QQQ, QLD, BIL, DTB3) and <store>/qqq_core/world (FRED fredgraph.csv files).
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import part1 as p1  # noqa: E402

WORLD = p1.STORE.parent / "world"
RESULT = p1.HERE / "results" / "exposure_v2.json"
PLACEBO = p1.HERE / "results" / "exposure_v2_placebo.json"

# ---- registered constants
MARKETS = ["JP", "GB", "DE", "FR", "NL", "CA", "AU", "KR", "IT", "ES", "SE", "NO", "DK", "FI", "BE", "AT", "IE"]
UP, NORMAL, WARNING, EARLY = 1.25, 1.0, 0.50, 0.75
LONG, SHORT = 10, 3
WINDOWS = {"full": ("1999-03-10", "2026-12-18"), "recent": ("2006-12-29", "2026-12-18")}
COST, PASS_T, EDGE = 0.0025, 2.0, 0.005
MIN_MARKETS, SHIFTS, MIN_SHIFT, SEED = 8, 1000, 24, 20261223


def fred(sid: str) -> pd.Series:
    d = pd.read_csv(WORLD / f"{sid}.csv")
    s = pd.Series(pd.to_numeric(d.iloc[:, 1], errors="coerce").to_numpy(), index=pd.PeriodIndex(d.iloc[:, 0], freq="M"))
    return s.reindex(pd.period_range(s.index[0], s.index[-1], freq="M"))


# ---- rule
def ladder(price: pd.Series, jobless: pd.Series, lag: int) -> pd.Series:
    """Exposure decided at each month-end. `jobless` for month m is known from month m+lag."""
    old = jobless.shift(12)
    worse = (jobless > old).astype(float).where(jobless.notna() & old.notna()).ffill()
    worse = worse.shift(lag, freq="M").reindex(price.index)
    avg, near = price.rolling(LONG).mean(), price.rolling(SHORT).mean()
    low = price < avg
    e = pd.Series(NORMAL, index=price.index)
    e[~low] = UP
    e[low & (worse == 1)] = WARNING
    e[low & (worse == 1) & (price > near)] = EARLY
    return e.where(avg.notna() & worse.notna())


# ---- foreign markets
def foreign_inputs() -> dict[str, tuple[pd.Series, pd.Series]]:
    """Per market: exposure decided each month and the index return over cash."""
    out = {}
    for c in MARKETS:
        px, u, r = fred(f"SPASTT01{c}M661N"), fred(f"LRHUTTTT{c}M156N"), fred(f"IR3TIB01{c}M156N")
        rate = r.reindex(px.index.union(r.index)).ffill().reindex(px.index)
        over = px.pct_change(fill_method=None) - rate / 1200
        out[c] = ladder(px, u, 2).dropna(), over.dropna()
    return out


def market_skill(e: pd.Series, over: pd.Series) -> pd.Series:
    """Monthly return not explained by market exposure. Decided in t, bought at t+1's average, earning from t+2."""
    pos = e.shift(2, freq="M")
    m = pos.index.intersection(over.index)
    s, x = pos[m] * over[m], over[m]
    return s - float(np.cov(s, x)[0, 1] / x.var(ddof=1)) * x


def pooled_t(cols: dict[str, pd.Series]) -> tuple[float, float, int, str]:
    z = pd.DataFrame(cols).sort_index()
    y = z[z.notna().sum(axis=1) >= MIN_MARKETS].mean(axis=1)
    q = y.groupby(y.index.asfreq("Q")).agg(["sum", "count"])
    q = q[q["count"] == 3]["sum"]
    return float(q.mean() / (q.std(ddof=1) / len(q) ** 0.5)), float(y.mean() * 12), len(q), str(y.index[0])


# ---- QQQ account
def qqq_exposure() -> pd.Series:
    q = p1.prices("QQQ", "adj")
    m = q.groupby(q.index.to_period("M")).last()
    m = m[m.index < pd.Period(WINDOWS["full"][1], "M")]  # the last month is not complete
    return ladder(m, fred("UNRATENSA"), 1).fillna(NORMAL)


def weights(e: float) -> np.ndarray:
    return np.array([2 - e, e - 1, 0.0]) if e > 1 else np.array([e, 0.0, 1 - e])


def account(R: pd.DataFrame, e: pd.Series, cost: float, late: int = 0) -> pd.Series:
    """Daily NAV. The exposure decided at a month-end is set at the next session's close (`late` months later)."""
    month = R.index.to_period("M")
    first = np.r_[False, month[1:] != month[:-1]]
    x = R[["one", "two", "cash"]].to_numpy(float)
    dec = e.reindex(month - 1 - late).to_numpy()
    w, nav, out = weights(NORMAL), 1.0 - cost, [1.0]
    for i in range(1, len(R)):
        g = 1 + float(w @ x[i])
        nav *= g
        w = w * (1 + x[i]) / g
        if first[i]:
            new = weights(NORMAL if np.isnan(dec[i]) else dec[i])
            nav *= 1 - cost * float(np.abs(new - w)[:2].sum())
            w = new
        out.append(nav)
    return pd.Series(out, index=R.index)


def cagr(n: pd.Series) -> float:
    return float((n.iloc[-1] / n.iloc[0]) ** (365.25 / (n.index[-1] - n.index[0]).days) - 1)


def mdd(n: pd.Series) -> float:
    return float((n / n.cummax() - 1).min())


def measure(n: pd.Series) -> dict:
    return {k: {"cagr": cagr(n.loc[a:b]), "mdd": mdd(n.loc[a:b])} for k, (a, b) in WINDOWS.items()}


def judge(t: float, s: dict, q: dict, late: dict) -> dict:
    g = {"foreign_t": t >= PASS_T,
         "both_windows": all(s[k]["cagr"] - q[k]["cagr"] >= EDGE for k in WINDOWS),
         "drawdown": s["full"]["mdd"] >= q["full"]["mdd"],
         "one_month_late": late["full"]["cagr"] >= q["full"]["cagr"]}
    g = {k: bool(v) for k, v in g.items()}
    return {"gates": g, "verdict": "PASS" if all(g.values()) else "FAIL"}


def evaluate(R: pd.DataFrame, e: pd.Series, world: dict, q: dict) -> tuple[dict, dict]:
    t, a, n, start = pooled_t({c: market_skill(x, o) for c, (x, o) in world.items()})
    s, late = measure(account(R, e, COST)), measure(account(R, e, COST, late=1))
    return judge(t, s, q, late), {"foreign": {"t": t, "excess_per_year": a, "quarters": n, "start": start},
                                  "strategy": s, "one_month_late": late}


def rolled(e: pd.Series, k: int) -> pd.Series:
    return pd.Series(np.roll(e.to_numpy(), k), index=e.index)


# ---- commands
def placebo() -> int:
    head, R = p1.committed(), p1.us_returns()[0]
    q = measure(p1.buy_hold(R["one"], COST))
    e, world, rng = qqq_exposure(), foreign_inputs(), np.random.default_rng(SEED)
    # one shift for all markets keeps their signals moving together, as the real ones do
    longest = min(len(x) for x, _ in world.values())
    ts, passed = [], 0
    for _ in range(SHIFTS):
        k = int(rng.integers(MIN_SHIFT, longest - MIN_SHIFT))
        t = pooled_t({c: market_skill(rolled(x, k), o) for c, (x, o) in world.items()})[0]
        ts.append(t)
        if t >= PASS_T:  # the other gates only matter when this one is met
            j, _ = evaluate(R, rolled(e, k), {c: (rolled(x, k), o) for c, (x, o) in world.items()}, q)
            passed += j["verdict"] == "PASS"
    out = {"commit": head, "shifts": SHIFTS, "share_foreign_t_at_least_2": float(np.mean(np.array(ts) >= PASS_T)),
           "share_all_gates": passed / SHIFTS, "t_mean": float(np.mean(ts)), "t_sd": float(np.std(ts, ddof=1)),
           "distinct_shifts_possible": longest - 2 * MIN_SHIFT}
    out["ok"] = max(out["share_foreign_t_at_least_2"], out["share_all_gates"]) <= 0.05
    PLACEBO.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0 if out["ok"] else 1


def run() -> int:
    if RESULT.exists():
        raise SystemExit("the registered run has already been made; see " + str(RESULT))
    if not PLACEBO.exists() or not json.loads(PLACEBO.read_text(encoding="utf-8"))["ok"]:
        raise SystemExit("BLOCKED: the placebo check must pass first")
    head, R = p1.committed(), p1.us_returns()[0]
    q_nav = p1.buy_hold(R["one"], COST)
    q, e, world = measure(q_nav), qqq_exposure(), foreign_inputs()
    decision, detail = evaluate(R, e, world, q)
    nav = account(R, e, COST)
    avg = {k: float(e.loc[a[:7]:b[:7]].mean()) for k, (a, b) in WINDOWS.items()}
    year = lambda n: {str(y): float(v) for y, v in (n.groupby(n.index.year).last()
                                                    / n.groupby(n.index.year).last().shift().fillna(1.0) - 1).items()}
    solo = {}
    for c, (x, o) in world.items():
        s = market_skill(x, o)
        solo[c] = {"start": str(s.index[0]), "months": len(s), "excess_per_year": float(s.mean() * 12)}
    out = {"commit": head, "windows": WINDOWS, "cost_per_side": COST, "decision": decision, "QQQ": q, **detail,
           "reference": {"average_exposure": avg,
                         "fixed_same_average": measure(account(R, e * 0 + avg["full"], COST)),
                         "strategy_10bp": measure(account(R, e, 0.0010)),
                         "by_year": {"strategy": year(nav), "QQQ": year(q_nav)}, "markets": solo,
                         "share_of_months": {str(v): float((e == v).mean()) for v in (UP, NORMAL, EARLY, WARNING)}},
           "inputs_sha256": {f.name: hashlib.sha256(f.read_bytes()).hexdigest()
                             for f in [*sorted(WORLD.glob("*.csv")), *(p1.RAW / n for n in
                                       ("QQQ.csv", "QLD.csv", "BIL.csv", "DTB3.csv"))]}}
    RESULT.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    nav.to_csv(p1.STORE.parent / "exposure_v2_nav.csv")
    print(json.dumps({k: out[k] for k in ("decision", "foreign", "strategy", "QQQ", "one_month_late")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit({"placebo": placebo, "run": run}[sys.argv[1]]())
