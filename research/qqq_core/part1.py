"""Part 1 (exposure) of the pre-registered QQQ core test: prereg/QQQ_CORE_V1.md + QQQ_CORE_V1_ADDENDUM1.md.

  export R1000_PRIVATE_DATA_DIR=<private store>
  python research/qqq_core/part1.py fetch    # index, ETF and rate histories -> <store>/qqq_core/part1/raw
  python research/qqq_core/part1.py check    # foreign-index gate: moves over 15%, gaps over 10 days
  python research/qqq_core/part1.py risk     # exposure, volatility ratio, trade count only (no return)
  python research/qqq_core/part1.py run      # the single registered run -> results/part1_v1.json

RESEARCH ONLY. Prices and NAVs stay in the private store; only aggregate metrics are written here.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
STORE = Path(os.environ.get("R1000_PRIVATE_DATA_DIR") or (REPO / "data_system" / "private")) / "qqq_core" / "part1"
RAW = STORE / "raw"
os.environ.setdefault("CLEAN_V2_OUT", str(STORE / "clean_v2_unused"))
sys.path.insert(0, str(REPO / "research" / "clean_v2"))
sys.path.insert(0, str(REPO / "data_system" / "collectors"))

# ---- registered constants -------------------------------------------------------------------
START, SPLIT, END = "1999-03-10", "2011-12-30", "2026-12-18"
WINDOWS = {"full": (START, END), "first": (START, SPLIT), "second": (SPLIT, END)}
DECAYS, SEED_DAYS = (0.94, 0.97), 60
TARGET_DAYS, MIN_DAYS = 2520, 1260
CAP, BAND = 1.5, 0.20
COSTS = {"25bp": 0.0025, "10bp": 0.0010}
JUDGED = "25bp"
LOAN_SPREAD, FUND_FEE = 0.0050, 0.0095
MOVE_LIMIT, GAP_DAYS = 0.15, 10
US = ["^NDX", "QQQ", "QLD", "BIL", "SPY"]
FOREIGN = {  # index: short rate on FRED (None = US 3-month bill)
    "^N225": "IRSTCI01JPM156N", "^FTSE": "IR3TIB01GBM156N", "^GDAXI": "IR3TIB01DEM156N",
    "^FCHI": "IR3TIB01FRM156N", "^AEX": "IR3TIB01NLM156N", "^SSMI": "IRSTCI01CHM156N",
    "^GSPTSE": "IR3TIB01CAM156N", "^AXJO": "IR3TIB01AUM156N", "^KS11": "IR3TIB01KRM156N", "^HSI": None}


# ---- rule -----------------------------------------------------------------------------------
def ewma(r2: np.ndarray, lam: float) -> np.ndarray:
    v = np.empty(len(r2))
    s = r2[:SEED_DAYS].mean()
    v[:SEED_DAYS] = s
    for i in range(SEED_DAYS, len(r2)):
        s = lam * s + (1 - lam) * r2[i]
        v[i] = s
    return v


def target(close: pd.Series) -> pd.Series:
    """Target exposure known at each close: long-run volatility over current volatility, at most CAP."""
    r2 = np.diff(np.log(close.to_numpy(float))) ** 2
    n, cs = len(r2), np.cumsum(r2)
    now = np.sqrt(252 * np.maximum(ewma(r2, DECAYS[0]), ewma(r2, DECAYS[1])))
    longrun = np.full(n, np.nan)
    k = np.arange(n)
    longrun[MIN_DAYS:TARGET_DAYS] = np.sqrt(252 * cs / (k + 1))[MIN_DAYS:TARGET_DAYS]
    longrun[TARGET_DAYS:] = np.sqrt(252 * (cs[TARGET_DAYS:] - cs[:-TARGET_DAYS]) / TARGET_DAYS)
    return pd.Series(np.r_[np.nan, np.minimum(CAP, longrun / now)], index=close.index)


def split(e: float) -> np.ndarray:
    """Weights of the 1x fund, the 2x fund and cash for exposure e."""
    return np.array([e, 0.0, 1 - e]) if e <= 1 else np.array([2 - e, e - 1, 0.0])


def simulate(rets: pd.DataFrame, tgt: pd.Series, lag: int = 1):
    """Zero-cost account. rets: daily returns of [one, two, cash]; the first row is the start day.

    At the start day's close the account buys the target known `lag` sessions earlier. After that it
    compares its drifted exposure with the target at every close and, if they differ by BAND or more,
    trades to that target `lag` sessions later. No new order is raised while one is waiting.
    Returns NAV (1.0 at the start), the trades and the exposure held into the next session.
    """
    idx = rets.index
    pos = tgt.index.get_indexer(idx)
    if (pos < lag).any():
        raise ValueError("signal calendar does not cover the account calendar")
    tv, R = tgt.to_numpy(), rets[["one", "two", "cash"]].to_numpy(float)
    w, nav, due = split(tv[pos[0] - lag]), 1.0, None
    navs, expo = [nav], [w[0] + 2 * w[1]]
    trades = [(idx[0], a, 0.0, x) for a, x in zip(("one", "two", "cash"), w) if x]
    if abs(expo[0] - tv[pos[0]]) >= BAND - 1e-12:
        due = (lag, tv[pos[0]])
    for i in range(1, len(idx)):
        g = 1 + float(w @ R[i])
        nav *= g
        w = w * (1 + R[i]) / g
        if due and i == due[0]:
            new = split(due[1])
            trades += [(idx[i], a, x, y) for a, x, y in zip(("one", "two", "cash"), w, new) if x != y]
            w, due = new, None
        e = w[0] + 2 * w[1]
        if due is None and abs(e - tv[pos[i]]) >= BAND - 1e-12:
            due = (i + lag, tv[pos[i]])
        navs.append(nav)
        expo.append(e)
    return (pd.Series(navs, index=idx), pd.DataFrame(trades, columns=["date", "ticker", "w_from", "w_to"]),
            pd.Series(expo, index=idx))


def with_cost(nav0: pd.Series, trades: pd.DataFrame, cost: float) -> pd.Series:
    """clean_v2 cost rebuild; the start value stays 1.0 so the first purchase is paid too."""
    import run_cost
    nav = run_cost.apply_costs(nav0, trades, cost)
    nav.iloc[0] = 1.0
    return nav


def buy_hold(ret: pd.Series, cost: float) -> pd.Series:
    nav = (1 + ret.where(np.arange(len(ret)) > 0, 0.0)).cumprod() * (1 - cost)
    nav.iloc[0] = 1.0
    return nav


def skill(s: pd.Series, x: pd.Series) -> tuple[pd.Series, float]:
    """Beta-adjusted excess return (alpha kept in) and beta. Both inputs are already over cash."""
    b = float(np.cov(s, x)[0, 1] / x.var(ddof=1))
    return s - b * x, b


def t5(u: pd.Series) -> tuple[float, float, int]:
    """t-value of the mean of non-overlapping 5-session sums, annual mean, and their number."""
    v = u.to_numpy()[: len(u) // 5 * 5].reshape(-1, 5).sum(1)
    return float(v.mean() / (v.std(ddof=1) / len(v) ** 0.5)), float(u.mean() * 252), len(v)


# ---- data -----------------------------------------------------------------------------------
def fetch() -> int:
    import fred_macro
    import requests
    RAW.mkdir(parents=True, exist_ok=True)
    for s in US + list(FOREIGN):
        for k in range(4):
            r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(s)}",
                             params={"period1": -2208988800, "period2": int(time.time()), "interval": "1d"},
                             headers={"User-Agent": "Mozilla/5.0"}, timeout=40)
            if r.ok:
                break
            time.sleep(2 * (k + 1))
        r.raise_for_status()
        x = r.json()["chart"]["result"][0]
        q = x["indicators"]["quote"][0]["close"]
        a = (x["indicators"].get("adjclose") or [{}])[0].get("adjclose") or q
        off = x["meta"].get("gmtoffset") or 0
        rows = [((dt.datetime(1970, 1, 1) + dt.timedelta(seconds=t + off)).date(), c, b)
                for t, c, b in zip(x["timestamp"], q, a) if c and b]
        pd.DataFrame(rows, columns=["date", "close", "adj"]).drop_duplicates("date", keep="last").to_csv(
            RAW / f"{s.strip('^')}.csv", index=False)
        time.sleep(0.4)
    for sid in ["DTB3"] + [v for v in FOREIGN.values() if v]:
        fred_macro.fetch(sid).to_csv(RAW / f"{sid}.csv", index=False)
    print("files", len(list(RAW.glob("*.csv"))))
    return 0


def prices(s: str, col: str = "close") -> pd.Series:
    d = pd.read_csv(RAW / f"{s.strip('^')}.csv", parse_dates=["date"]).set_index("date")[col]
    return d[d.index <= END].astype(float)


def rate(idx: pd.DatetimeIndex, sid: str | None) -> pd.Series:
    """Annual short rate for each day. A monthly average is used from 31 days after its month begins."""
    r = pd.read_csv(RAW / f"{sid or 'DTB3'}.csv", parse_dates=["date"]).set_index("date")["value"] / 100
    if sid:
        r.index = r.index + pd.Timedelta(days=31)
    return r.reindex(r.index.union(idx)).ffill().reindex(idx)


def cash_return(idx: pd.DatetimeIndex, sid: str | None, extra: float = 0.0) -> pd.Series:
    gap = pd.Series(idx, index=idx).diff().dt.days
    return (rate(idx, sid) + extra) * gap / 365.0


def us_returns() -> tuple[pd.DataFrame, pd.Series]:
    """Daily returns of QQQ, the 2x fund and cash, with the registered stand-ins before QLD and BIL exist."""
    q = prices("QQQ", "adj")
    one = q.pct_change()
    loan = cash_return(q.index, None, LOAN_SPREAD + FUND_FEE)
    two = prices("QLD", "adj").pct_change().reindex(q.index).fillna(2 * one - loan)
    bill = cash_return(q.index, None)
    cash = prices("BIL", "adj").pct_change().reindex(q.index).fillna(bill)
    out = pd.DataFrame({"one": one, "two": two, "cash": cash})
    return out.loc[START:END], bill.loc[START:END]


def index_returns(s: str, sid: str | None, extra: float = 0.0) -> tuple[pd.DataFrame, pd.Series]:
    """Same account on a price index: 1x index, 2x index financed at the short rate + extra, cash."""
    c = prices(s)
    one, bill = c.pct_change(), cash_return(c.index, sid)
    two = 2 * one - cash_return(c.index, sid, extra)
    t = target(c)
    ok = t.shift(1).notna() & rate(c.index, sid).shift(1).notna()
    first = ok.index[ok.to_numpy().argmax()]
    return pd.DataFrame({"one": one, "two": two, "cash": bill}).loc[first:END], t


def account_return(nav: pd.Series) -> pd.Series:
    return nav.pct_change().iloc[1:]


def foreign() -> tuple[pd.DataFrame, dict]:
    """Before-cost beta-adjusted excess returns, one column per market (NaN before it starts, 0 when closed)."""
    cols, info = {}, {}
    for s, sid in FOREIGN.items():
        R, tgt = index_returns(s, sid)
        nav, tr, ex = simulate(R, tgt)
        cash = R["cash"].iloc[1:]
        x = R["one"].iloc[1:] - cash
        u, b = skill(account_return(nav) - cash, x)
        cols[s] = u
        t, a, n = t5(u)
        info[s] = {"start": str(R.index[0].date()), "beta": b, "excess_per_year": a, "t": t, "blocks": n,
                   "mean_exposure": float(ex.mean()), "trades_per_year": tr.date.nunique() / (len(R) / 252)}
    U = pd.DataFrame(cols).sort_index()
    for s in U:
        U.loc[U.index >= U[s].first_valid_index(), s] = U.loc[U.index >= U[s].first_valid_index(), s].fillna(0.0)
    return U, info


# ---- commands -------------------------------------------------------------------------------
def check() -> int:
    for s in FOREIGN:
        c = prices(s)
        r, gap = c.pct_change(), pd.Series(c.index, index=c.index).diff().dt.days
        first = index_returns(s, FOREIGN[s])[0].index[0].date()
        rep = int((r == 0).sum())
        print(f"{s:8s} {c.index[0].date()}..{c.index[-1].date()} rows {len(c)} account from {first} unchanged closes {rep}")
        for d in c.index[(r.abs() > MOVE_LIMIT)]:
            print(f"    move {d.date()} {r[d]:+.1%}  {c.shift(1)[d]:.2f} -> {c[d]:.2f}")
        for d in c.index[gap > GAP_DAYS]:
            print(f"    gap  {int(gap[d])} days before {d.date()}")
    return 0


def risk() -> int:
    R, _ = us_returns()
    _, tr, ex = simulate(R, target(prices("^NDX")))
    for k, (a, b) in WINDOWS.items():
        e, r = ex.loc[a:b], R["one"].loc[a:b]
        s = (e.shift(1) * r).dropna()
        n = tr[(tr.date > a) & (tr.date <= b)].date.nunique()
        print(f"{k:6s} mean exposure {e.mean():.2f} volatility ratio {s.std() / r.iloc[1:].std():.2f} "
              f"trade days per year {n / (len(e) / 252):.1f} range {e.min():.2f}..{e.max():.2f}")
    for s, sid in FOREIGN.items():
        r, t = index_returns(s, sid)
        _, tr, ex = simulate(r, t)
        print(f"{s:8s} from {r.index[0].date()} mean exposure {ex.mean():.2f} trade days per year "
              f"{tr.date.nunique() / (len(r) / 252):.1f}")
    return 0


def summary(nav: pd.Series, bench: dict) -> dict:
    import bt
    return {k: {m: float(v) for m, v in bt.metrics(nav.loc[a:b], bench).items()} for k, (a, b) in WINDOWS.items()}


def committed() -> str:
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "research/qqq_core", "research/clean_v2/bt.py",
                            "research/clean_v2/run_cost.py"], cwd=REPO, capture_output=True, text=True, check=True)
    if dirty.stdout.strip():
        raise SystemExit("commit the code and the addendum before the run:\n" + dirty.stdout)
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()


def judge(strategy: dict, qqq: dict, delayed_cagr: float, t: float) -> dict:
    d = {k: strategy[k]["cagr"] - qqq[k]["cagr"] for k in WINDOWS}
    g = {"skill_t": t >= 1.65, "full_window": d["full"] >= 0.005,
         "both_halves": min(d["first"], d["second"]) >= -0.01,
         "drawdown": all(strategy[k]["mdd"] >= qqq[k]["mdd"] for k in ("first", "second")),
         "delay": delayed_cagr >= qqq["full"]["cagr"]}
    g = {k: bool(v) for k, v in g.items()}
    return {"gates": g, "verdict": "PASS" if all(g.values()) else "FAIL"}


def run() -> int:
    result = HERE / "results" / "part1_v1.json"
    if result.exists():
        raise SystemExit("the registered run has already been made; see " + str(result))
    head = committed()
    ndx_target = target(prices("^NDX"))
    R, bill = us_returns()
    spy = prices("SPY", "adj").reindex(R.index)
    nav0, tr, ex = simulate(R, ndx_target)
    late0, late_tr, _ = simulate(R, ndx_target, lag=2)
    qqq_px = (1 + R["one"].where(np.arange(len(R)) > 0, 0.0)).cumprod()
    bench = {"QQQ": qqq_px, "SPY": spy}
    out: dict = {"commit": head, "windows": WINDOWS, "costs_per_side": COSTS, "judged_cost": JUDGED}
    navs = {}
    for k, c in COSTS.items():
        s, q, l = with_cost(nav0, tr, c), buy_hold(R["one"], c), with_cost(late0, late_tr, c)
        navs[f"strategy_{k}"], navs[f"QQQ_{k}"], navs[f"late_{k}"] = s, q, l
        out[k] = {"strategy": summary(s, bench), "QQQ": summary(q, bench), "one_day_later": summary(l, bench)}
    out["SPY"] = summary(buy_hold(spy.pct_change(), COSTS[JUDGED]), bench)
    U, info = foreign()
    pooled = U.sum(axis=1) / U.notna().sum(axis=1)
    t, a, n = t5(pooled)
    out["foreign"] = {"t": t, "excess_per_year": a, "blocks": n, "start": str(U.index[0].date()), "markets": info}
    j = out[JUDGED]
    out["decision"] = judge(j["strategy"], j["QQQ"], j["one_day_later"]["full"]["cagr"], t)
    # ---- reference only
    x = R["one"].iloc[1:] - bill.iloc[1:]
    u, b = skill(account_return(nav0) - bill.iloc[1:], x)
    ut, ua, un = t5(u)
    s, q = navs[f"strategy_{JUDGED}"], navs[f"QQQ_{JUDGED}"]
    rs, rq = account_return(s), account_return(q)
    keep = ~rs.index.year.isin([2000, 2001, 2002, 2008])
    ann = lambda r: float((1 + r).prod() ** (252 / len(r)) - 1)
    year = lambda r: {str(y): float((1 + v).prod() - 1) for y, v in r.groupby(r.index.year)}
    N, nt = index_returns("^NDX", None, LOAN_SPREAD + FUND_FEE)
    N = N.loc[:START]
    n0, ntr, _ = simulate(N, nt)
    import bt
    ref = {"strategy": bt.metrics(with_cost(n0, ntr, COSTS[JUDGED]), {}),
           "index": bt.metrics(buy_hold(N["one"], COSTS[JUDGED]), {})}
    days = tr.date.nunique()
    out["reference"] = {
        "us_beta": b, "us_excess_per_year": ua, "us_t": ut, "us_blocks": un,
        "without_2000_2002_2008": {"strategy": ann(rs[keep]), "QQQ": ann(rq[keep])},
        "by_year": {"strategy": year(rs), "QQQ": year(rq)},
        "nasdaq100_index_1990_1999": {k: {m: float(v[m]) for m in ("cagr", "mdd", "vol")} for k, v in ref.items()},
        "mean_exposure": float(ex.mean()), "share_above_1x": float((ex > 1).mean()),
        "trade_days_per_year": days / (len(R) / 252),
        "traded_per_year": float((tr.w_to - tr.w_from).abs().sum() / (len(R) / 252)),
        "drawdown_limits": {str(m): {w: {n_: bool(v[w]["mdd"] >= -m / 100) for n_, v in
                                         (("strategy", j["strategy"]), ("QQQ", j["QQQ"]))} for w in WINDOWS}
                            for m in (25, 30, 35)}}
    out["inputs_sha256"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(RAW.glob("*.csv"))}
    result.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    pd.DataFrame(navs).to_csv(STORE / "nav_v1.csv")
    tr.to_csv(STORE / "trades_v1.csv", index=False)
    print(json.dumps({"decision": out["decision"], "foreign_t": t}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit({"fetch": fetch, "check": check, "risk": risk, "run": run}[sys.argv[1]]())
