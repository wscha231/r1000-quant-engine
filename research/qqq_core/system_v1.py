"""One yardstick for every way of holding the core, and the rule that moves money to stock accounts. Registration: prereg/SYSTEM_V1.md. RESEARCH ONLY.

  export R1000_PRIVATE_DATA_DIR=<private store> ELITE_DIR=<folder of the CRSP-based accounts>
  python research/qqq_core/system_v1.py run      # once -> results/system_v1.json, about a minute
  python research/qqq_core/system_v1.py correct  # what review found after the run -> results/system_v1_correction.json

Inputs (never committed): those of stack_v1.py and exposure_v2.py, and the saved returns of the registered stock tests.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exposure_v2 as ex  # noqa: E402
import scoreboard as board  # noqa: E402
import stack_v1 as st  # noqa: E402

RESULT, FIXED = st.HERE / "results" / "system_v1.json", st.HERE / "results" / "system_v1_correction.json"
ASSETS = ["qqq", "two", "gold", "trend", "cash"]
COST, TAX = 0.0025, 0.22
QQQ = {"qqq": 1.0}
MIX = {"qqq": .6, "two": .2, "gold": .2}
WARN, EARLY = {"qqq": .5, "cash": .25, "gold": .25}, {"qqq": .75, "cash": .125, "gold": .125}
# name -> (weights by state of exposure_v2.ladder, when the weights are restored besides a change of state)
PLANS = {
    "qqq": ({s: QQQ for s in (ex.UP, ex.NORMAL, ex.WARNING, ex.EARLY)}, "never"),
    "qqq80_qld20": ({s: {"qqq": .8, "two": .2} for s in (ex.UP, ex.NORMAL, ex.WARNING, ex.EARLY)}, "quarter"),
    "qqq60_qld20_gold20": ({s: MIX for s in (ex.UP, ex.NORMAL, ex.WARNING, ex.EARLY)}, "quarter"),
    "qld50_gold25_bills25": ({s: {"two": .5, "gold": .25, "cash": .25} for s in (ex.UP, ex.NORMAL, ex.WARNING, ex.EARLY)}, "quarter"),
    "qld50_gold25_trend25": ({s: {"two": .5, "gold": .25, "trend": .25} for s in (ex.UP, ex.NORMAL, ex.WARNING, ex.EARLY)}, "quarter"),
    "ladder": ({ex.UP: {"qqq": .75, "two": .25}, ex.NORMAL: QQQ, ex.WARNING: {"qqq": .5, "cash": .5}, ex.EARLY: {"qqq": .75, "cash": .25}}, "month"),
    "guard": ({ex.UP: QQQ, ex.NORMAL: QQQ, ex.WARNING: WARN, ex.EARLY: EARLY}, "never"),
    "mix_and_guard": ({ex.UP: MIX, ex.NORMAL: MIX, ex.WARNING: WARN, ex.EARLY: EARLY}, "quarter"),
}
START, END = "1973-01-01", st.LAST
SPANS = [("1973-01-01", "1986-12-31"), ("1986-12-31", "1999-12-31"), ("1999-12-31", "2012-12-31"), ("2012-12-31", END)]
SEEN = [("2006-12-29", END), ("2015-12-31", END)]
EDGE, WORST_SPAN, DEEPER, COUNTRIES, LUCK = 0.005, -0.010, 0.03, 12, 0.90      # gates
YEARS, BLOCK, DRAWS, SEED = 20, 12, 5000, 20261226
DIVIDEND = 0.025                                                             # yearly, on the foreign price indices


# ---- market data
def market() -> tuple[pd.DataFrame, pd.Series]:
    """Daily returns since 1973 and the state decided at each month-end. Before 2007-03 the trend column is as weak as the real funds were after."""
    p, days = st.load()
    fake, real, check = st.proxy(p, days)
    if not check["valid"]:
        raise SystemExit("BLOCKED: the stand-in for trend funds is not valid")
    d = st.table(p, days, fake, real, check["haircut"])
    state = states(d["qqq"], ex.fred("UNRATENSA"))
    d, old = d.loc[START:], d.loc[START:].index <= st.OLD[1]
    over = np.log1p(d["trend"]) - np.log1p(d["cash"])
    gap = max(0.0, float((over[old].mean() - over[~old].mean()) * 252))
    d["trend"] = np.where(old, np.exp(np.log1p(d["trend"]) - gap / 252) - 1, d["trend"])
    if d[ASSETS].isna().any().any():
        raise SystemExit("BLOCKED: a return is missing")
    return d[ASSETS], state


def states(r: pd.Series, jobless: pd.Series) -> pd.Series:
    v = (1 + r.fillna(0.0)).cumprod()
    m = v.groupby(v.index.to_period("M")).last()
    return ex.ladder(m.iloc[:-1], jobless, 1).fillna(ex.NORMAL)          # the last month is not complete


# ---- the account
def vector(w: dict[str, float]) -> np.ndarray:
    return np.array([w.get(a, 0.0) for a in ASSETS])


def account(d: pd.DataFrame, plan: tuple, state: pd.Series, side: float = COST, late: int = 0, tax: float = 0.0) -> pd.Series:
    """Value of the account from 1.0. A month-end's state is traded at the next session's close, `late` months later.

    With `tax`, the year's net realised gain (average cost, no carry of losses) is taxed at the last close of the year,
    and what is left unsold is taxed on the last day."""
    by_state, when = plan
    x, month = d[ASSETS].to_numpy(float), d.index.to_period("M")
    first = np.r_[False, month[1:] != month[:-1]]
    quarter = first & np.isin(month.month, (1, 4, 7, 10))
    last_of_year = np.r_[d.index.year[1:] != d.index.year[:-1], False]
    seen = state.reindex(month - 1 - late).fillna(ex.NORMAL).to_numpy()
    paid = np.array([a != "cash" for a in ASSETS])
    now, h = seen[0], vector(by_state[seen[0]])                            # h: money in each asset
    h = h * (1 - side * h[paid].sum())
    basis, gain, out = h.copy(), 0.0, []
    for i in range(len(x)):
        h = h * (1 + x[i])
        if first[i]:
            changed = by_state[seen[i]] != by_state[now]
            now = seen[i]
            if changed or when == "month" or (when == "quarter" and quarter[i]):
                w, v = vector(by_state[now]), h.sum()
                v -= side * np.abs(w * v - h)[paid].sum()
                new = w * v
                sold = np.clip(1 - np.divide(new, h, out=np.ones_like(h), where=h > 0), 0, None)
                gain += float((sold * (h - basis))[paid].sum())
                basis = basis * (1 - sold) + np.clip(new - h, 0, None)
                h = new
        if tax and last_of_year[i]:
            due = tax * max(gain, 0.0) / h.sum()                             # sold in proportion; its own gain counts next year
            gain = float((due * (h - basis))[paid].sum())
            h, basis = h * (1 - due), basis * (1 - due)
        out.append(h.sum())
    if tax:
        out[-1] -= tax * max(gain + float((h - basis)[paid].sum()), 0.0)
    return pd.Series([1.0, *out], [d.index[0] - pd.Timedelta(days=1), *d.index])


def monthly(v: pd.Series) -> pd.Series:
    m = v.groupby(v.index.to_period("M")).last()
    return np.log(m).diff().dropna()


def luck(u: np.ndarray, rng: np.random.Generator) -> float:
    """Chance that the account is ahead of QQQ after 20 years, drawing whole years of months from history with replacement."""
    n = YEARS * 12 // BLOCK
    at = rng.integers(0, len(u), (DRAWS, n))[:, :, None] + np.arange(BLOCK)
    return float((u[at % len(u)].sum(axis=(1, 2)) > 0).mean())


# ---- the same structure abroad
def held(r: pd.DataFrame, plan: tuple, state: pd.Series) -> pd.Series:
    """Monthly returns when each month's return runs from one monthly average to the next and trades are made at the first of the two."""
    by_state, when = plan
    out, h, now = [], np.zeros(len(ASSETS)), None
    for m, x, s in zip(r.index, r[ASSETS].to_numpy(float), state.reindex(r.index).fillna(ex.NORMAL)):
        if now is None or by_state[s] != by_state[now] or when == "month" or (when == "quarter" and (m - 1).month in (1, 4, 7, 10)):
            h = vector(by_state[s])
        now, new = s, h * (1 + x)
        out.append(new.sum() / h.sum() - 1)
        h = new / new.sum()
    return pd.Series(out, r.index, dtype=float)


def abroad(d: pd.DataFrame, plan: tuple) -> dict:
    """The plan around 17 other markets' own index: monthly averages, gold and trend as dollar returns over dollar bills."""
    level = (1 + d[["gold", "trend", "cash"]]).cumprod()
    avg = level.groupby(level.index.to_period("M")).mean().pct_change(fill_method=None)
    side = avg[["gold", "trend"]].sub(avg["cash"], axis=0)
    diff = {}
    for c in ex.MARKETS:
        px, u, r = ex.fred(f"SPASTT01{c}M661N"), ex.fred(f"LRHUTTTT{c}M156N"), ex.fred(f"IR3TIB01{c}M156N")
        rate = r.reindex(px.index.union(r.index)).ffill().reindex(px.index) / 1200
        own = px.pct_change(fill_method=None) + DIVIDEND / 12
        s = ex.ladder(px, u, 2).fillna(ex.NORMAL).shift(2, freq="M").reindex(px.index)        # decided in t, bought at t+1's average
        r = pd.DataFrame({"qqq": own, "two": 2 * own - rate - st.FUND / 12, "gold": rate + side["gold"].reindex(px.index),
                          "trend": rate + side["trend"].reindex(px.index), "cash": rate}).loc[START[:7]:END[:7]].dropna()
        diff[c] = np.log1p(held(r, plan, s)) - np.log1p(own[r.index])
    z = pd.DataFrame(diff)
    y = z[z.notna().sum(axis=1) >= ex.MIN_MARKETS].mean(axis=1)
    return {"excess_per_year": float(y.mean() * 12), "ahead": int((z.mean() > 0).sum()), "markets": z.shape[1], "from": str(y.index[0]),
            "each": {c: float(z[c].mean() * 12) for c in z}}


# ---- judgement
def judge(r: dict) -> dict:
    g = {"whole": r["whole"]["cagr"] - r["whole"]["qqq"] >= EDGE,
         "every_span": all(s["cagr"] - s["qqq"] >= WORST_SPAN for s in r["spans"]),
         "drawdown": r["whole"]["drop"] >= r["whole"]["qqq_drop"] - DEEPER,
         "one_month_late": r["late"]["cagr"] >= r["late"]["qqq"],
         "after_tax": all(s["cagr"] >= s["qqq"] for s in r["after_tax"]),
         "abroad": r["abroad"]["excess_per_year"] >= EDGE and r["abroad"]["ahead"] >= COUNTRIES,
         "luck": r["ahead_after_20_years"] >= LUCK}
    g = {k: bool(v) for k, v in g.items()}
    return {"gates": g, "verdict": "PASS" if all(g.values()) else "WATCH" if g["whole"] and g["every_span"] and g["drawdown"] else "FAIL"}


def beside(v: pd.Series, q: pd.Series, a: str = START, b: str = END) -> dict:
    v, q = v.loc[a:b], q.loc[a:b]
    return {"from": a, "to": b, "cagr": st.cagr(v), "qqq": st.cagr(q), "drop": st.drop(v), "qqq_drop": st.drop(q)}


def core(d: pd.DataFrame, state: pd.Series) -> dict:
    q, out = account(d, PLANS["qqq"], state), {}
    ends = q.groupby(q.index.to_period("M")).last()
    for name, plan in PLANS.items():
        if name == "qqq":
            continue
        rng = np.random.default_rng(SEED)
        v = account(d, plan, state)
        u = monthly(v) - monthly(q)
        r = {"whole": beside(v, q), "spans": [beside(v, q, *s) for s in SPANS], "seen": [beside(v, q, *s) for s in SEEN],
             "late": beside(account(d, plan, state, late=1), q),
             "after_tax": [beside(*(account(d.loc[a:], p, state, tax=TAX) for p in (plan, PLANS["qqq"])), a) for a in (START, SEEN[0][0])],
             "abroad": abroad(d, plan), "t": float(u.mean() / u.std() * len(u) ** 0.5), "ahead_after_20_years": luck(u.to_numpy(), rng)}
        m = v.groupby(v.index.to_period("M")).last()
        r["ten_year_windows_ahead"] = float((np.log(m / m.shift(120)) > np.log(ends / ends.shift(120)))[120:].mean())
        r["gold_earns_only_bills"] = beside(account(d.assign(gold=d["cash"]), plan, state), q)
        r["limits"] = {f"{int(k * 100)}": bool(r["whole"]["drop"] >= -k) for k in (.25, .30, .35)}
        r["years_since_2000"] = {str(y): [float(x.loc[:str(y)].iloc[-1] / x.loc[:str(y - 1)].iloc[-1] - 1) for x in (v, q)] for y in range(2000, 2027)}
        out[name] = r | {"decision": judge(r)}
    return out


# ---- the promotion rule on the stock tests already made
def stock_files() -> dict[str, tuple[Path, str, bool]]:
    """Every registered stock account with a saved series: the file, its column, and whether it holds monthly returns (else daily values)."""
    store, crsp = st.RAW.parents[1], Path(os.environ["ELITE_DIR"])
    return {"focus_8_or_fewer": (crsp / "focus_nav.csv", "cash", True), "elite_20": (crsp / "elite_nav.csv", "elite", True),
            "nasdaq100_top_20": (store / "qqq_core" / "part2_nav_v1.csv", "strategy_25bp", False),
            "nasdaq100_tilt": (store / "library_stocks" / "nav.csv", "strategy_25bp", False),
            "copy_duquesne": (store / "sec_concepts" / "masters_account_v1_nav.csv", "copy_duquesne", False),
            "leaders": (store / "leaders_v1" / "nav.csv", "leaders", False)}


def stock_hashes() -> dict[str, str]:
    return {f"stock_tests/{k}/{f.name}": hashlib.sha256(f.read_bytes()).hexdigest() for k, (f, *_) in stock_files().items()}


def stock_returns() -> dict[str, pd.Series]:
    """Monthly log returns after 25 bp a side."""
    month = lambda f, c: np.log1p(pd.read_csv(f, index_col=0)[c].rename(index=lambda m: pd.Period(m, "M")))  # noqa: E731
    daily = lambda f, c: monthly(pd.read_csv(f, index_col=0, parse_dates=True)[c].dropna())  # noqa: E731
    return {k: (month if by_month else daily)(f, c) for k, (f, c, by_month) in stock_files().items()}


def promoted(r: dict[str, pd.Series], q: pd.Series) -> dict:
    """QQQ with the shares scoreboard.py's rule would have given each account, decided every December on the record until then."""
    x = {k: (np.expm1(v) - np.expm1(q)).dropna() for k, v in r.items()}
    share, rows, history = dict.fromkeys(x, 0.0), {}, []
    for m in q.index[q.index >= min(v.index[0] for v in x.values())]:
        if m.month == 1:
            share = board.shares({k: v[v.index < m].to_numpy() for k, v in x.items()}, share)
            history.append({"year": m.year, **{k: s for k, s in share.items() if s}})
        old = share
        rows[m] = float(np.expm1(q[m]) + sum(s * x[k].get(m, 0.0) for k, s in old.items()))
    got = np.log1p(pd.Series(rows))
    v, b = np.exp(got.cumsum()), np.exp(q.reindex(got.index).cumsum())
    n = len(got) / 12
    return {"from": str(got.index[0]), "to": str(got.index[-1]), "cagr": float(v.iloc[-1] ** (1 / n) - 1), "qqq": float(b.iloc[-1] ** (1 / n) - 1),
            "drop": float((v / v.cummax() - 1).min()), "qqq_drop": float((b / b.cummax() - 1).min()), "shares": history,
            "alone": {k: {"from": str(s.index[0]), "to": str(s.index[-1]), **board.record(s.to_numpy())} for k, s in x.items()}}


def run() -> dict:
    d, state = market()
    q = monthly(account(d, PLANS["qqq"], state, side=0.0))
    return {"core": core(d, state), "promotion": promoted(stock_returns(), q)}


def market_hashes() -> dict[str, str]:
    return {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in [*sorted(st.RAW.iterdir()), *sorted(ex.WORLD.glob("*.csv"))]}


def correct() -> int:
    """After the run: the foreign test on every plan's own schedule, and the hashes the run left out. The registered result file stays as it is."""
    old = json.loads(RESULT.read_text(encoding="utf-8"))
    if market_hashes() != old["inputs"]:
        raise SystemExit("BLOCKED: the market data are not the registered run's")
    d, state = market()
    if json.loads(json.dumps(promoted(stock_returns(), monthly(account(d, PLANS["qqq"], state, side=0.0))))) != old["promotion"]:
        raise SystemExit("BLOCKED: the stock files are not the registered run's")
    out = {}
    for k, r in old["core"].items():
        new = r | {"abroad": abroad(d, PLANS[k])}
        out[k] = {"registered": r["abroad"], "corrected": new["abroad"], "decision_before": r["decision"], "decision": judge(new)}
    FIXED.write_text(json.dumps({"stock_inputs": stock_hashes(), "abroad": out}, indent=1) + "\n", encoding="utf-8")
    for k, r in out.items():
        a, b = r["registered"], r["corrected"]
        print(f"{k:22s} {a['excess_per_year']:+.2%} {a['ahead']:2d} -> {b['excess_per_year']:+.2%} {b['ahead']:2d}  {r['decision_before']['verdict']} -> {r['decision']['verdict']}"
              f"  gate {r['decision_before']['gates']['abroad']} -> {r['decision']['gates']['abroad']}")
    return 0


def main(argv: list[str]) -> int:
    if argv == ["correct"]:
        return correct()
    if argv != ["run"]:
        print(__doc__)
        return 2
    if RESULT.exists():
        raise SystemExit(f"{RESULT.name} exists: the registered run happens once")
    if subprocess.run(["git", "status", "--porcelain", "--", str(st.HERE)], capture_output=True, text=True, check=True).stdout.strip():
        raise SystemExit("commit the registration and the code first")
    code = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True, cwd=st.HERE).stdout.strip()
    RESULT.write_text(json.dumps({"code_sha": code, "inputs": market_hashes() | stock_hashes(), **run()}, indent=1) + "\n", encoding="utf-8")
    print(f"written {RESULT.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
