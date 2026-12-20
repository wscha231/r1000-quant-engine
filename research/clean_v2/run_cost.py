"""Pre-registered trading-cost estimate (prereg/COST_ESTIMATE_V1.md).

  R1000_PRIVATE_DATA_DIR=<store> CLEAN_V2_OUT=<private out> python research/clean_v2/run_cost.py

Runs the three Paper accounts once at zero cost and once at 25bp per side (2016-02-29..2026-12-18),
prices every trade of the zero-cost run with the repository's execution cost model (prior 20-session
Corwin-Schultz median half-spread + square-root impact), a paper-style Corwin-Schultz mean (reference)
and a simulated zero-spread noise floor, then rebuilds the NAV at those costs. Cost is only a NAV
multiplier in bt.run, so the rebuild is exact; it is checked against the 25bp run first.
Writes aggregate metrics to results/cost_estimate_v1.json; per-trade costs stay private.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "tools"))
import bt  # noqa: E402
from execution_cost_model import (  # noqa: E402  (the existing model, default settings)
    ExecutionCostConfig, ExecutionCostModel, _corwin_schultz_full_spread)

PREREG = "research/clean_v2/prereg/COST_ESTIMATE_V1.md"
START, END = "2016-02-29", "2026-12-18"
PERIODS = {"P1": ("2016-02-29", "2019-12-31"), "P2": ("2019-12-31", "2026-12-18")}
ASSUMED = 0.0025
ACCOUNT_USD = 100_000.0          # paper.INIT_CASH
SIZES = {"usd_1m": 1_000_000.0, "usd_10m": 10_000_000.0}
LOOKBACK = 20                    # two-day estimates per window (ExecutionCostConfig default)
MIN_ESTIMATES = 11               # the model needs min_history_sessions - 1
BLOCKED_LIMIT = 0.01
MDD_LIMIT = -0.30
SEED = 20261220
RESULT = HERE / "results" / "cost_estimate_v1.json"
VARIANTS = ("flat25", "U", "L", "CS2")


# ---------------------------------------------------------------- estimators
def cs_two_day(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    """Corwin-Schultz two-day full spread with their overnight adjustment, negatives set to 0.

    The value at row t uses days t-1 and t. If day t's low is above day t-1's close (or its high
    below it), day t's high and low are shifted by that gap before the estimate.
    """
    h, l, c = (pd.to_numeric(x, errors="coerce").astype(float) for x in (high, low, close))
    ok = (h > 0) & (l > 0) & (h >= l)
    pc = c.shift(1)
    up = (l - pc).where(l > pc, 0.0).fillna(0.0)
    dn = (pc - h).where(h < pc, 0.0).fillna(0.0)
    h2, l2 = h - up + dn, l - up + dn
    beta = np.log(h.shift(1) / l.shift(1)) ** 2 + np.log(h2 / l2) ** 2
    gamma = np.log(np.maximum(h.shift(1), h2) / np.minimum(l.shift(1), l2)) ** 2
    k = 3.0 - 2.0 * math.sqrt(2.0)
    alpha = (np.sqrt(2.0 * beta) - np.sqrt(beta)) / k - np.sqrt(gamma / k)
    s = 2.0 * (np.exp(alpha) - 1.0) / (1.0 + np.exp(alpha))
    return s.clip(lower=0.0).where(ok & ok.shift(1, fill_value=False))


def simulate_bars(sigma: float, days: int, steps: int = 390, spread: float = 0.0,
                  seed: int = SEED) -> pd.DataFrame:
    """Daily bars from a continuous random walk, no overnight move; trades at bid or ask at random."""
    rng = np.random.default_rng(seed)
    lp = np.cumsum(rng.normal(0.0, sigma / math.sqrt(steps), size=days * steps)).reshape(days, steps)
    side = rng.choice([-1.0, 1.0], size=lp.shape) * (spread / 2.0)
    tp = np.exp(lp + side)
    prev = np.r_[1.0, np.exp(lp[:-1, -1])]                  # the open trades at the prior close
    hi = np.maximum(tp.max(axis=1), prev)
    lo = np.minimum(tp.min(axis=1), prev)
    return pd.DataFrame({"high": hi, "low": lo, "close": tp[:, -1]})


def floor_factors(sigma: float = 0.01, days: int = 20_000, seed: int = SEED) -> dict:
    """Half-spread each estimator reports at zero true spread, per unit of daily volatility."""
    b = simulate_bars(sigma, days, seed=seed)
    s1 = _corwin_schultz_full_spread(b.high, b.low).to_numpy()[1:]
    s2 = cs_two_day(b.high, b.low, b.close).to_numpy()[1:]
    n = len(s1) // LOOKBACK * LOOKBACK
    med = np.nanmedian(s1[:n].reshape(-1, LOOKBACK), axis=1).mean()
    mean = np.nanmean(s2[:n].reshape(-1, LOOKBACK), axis=1).mean()
    return {"median_model": float(med / 2.0 / sigma), "mean_cs": float(mean / 2.0 / sigma)}


# ---------------------------------------------------------------- NAV rebuild
def apply_costs(nav0: pd.Series, trades: pd.DataFrame, cost: pd.Series | float) -> pd.Series:
    """NAV at the given one-way cost per trade: nav0 x prod(1 - sum |dw| x cost) over trade days."""
    dw = (trades["w_to"] - trades["w_from"]).abs()
    hit = (dw * cost).groupby(trades["date"]).sum()
    f = (1.0 - hit).reindex(nav0.index).fillna(1.0)
    return nav0 * f.cumprod()


def breakeven(nav0: pd.Series, trades: pd.DataFrame, target: float, hi: float = 0.01) -> float | None:
    """Flat one-way cost at which the CAGR equals `target` (None if even zero cost falls short)."""
    def cagr(c: float) -> float:
        return bt.metrics(apply_costs(nav0, trades, c), {})["cagr"]
    if cagr(0.0) <= target:
        return None
    if cagr(hi) > target:
        return hi
    lo = 0.0
    for _ in range(40):
        mid = (lo + hi) / 2.0
        lo, hi = (mid, hi) if cagr(mid) > target else (lo, mid)
    return (lo + hi) / 2.0


def verdict(u: float, l: float, assumed: float = ASSUMED) -> str:
    if u < assumed:
        return "ASSUMPTION_CONSERVATIVE"
    if l > assumed:
        return "ASSUMPTION_TOO_LOW"
    return "INCONCLUSIVE"


def wmean(x: pd.Series, w: pd.Series) -> float:
    return float((x * w).sum() / w.sum()) if w.sum() > 0 else float("nan")


def wquantile(x: pd.Series, w: pd.Series, q: float) -> float:
    o = np.argsort(x.to_numpy())
    xs, ws = x.to_numpy()[o], w.to_numpy()[o]
    c = np.cumsum(ws) / ws.sum()
    return float(xs[np.searchsorted(c, q)])


# ---------------------------------------------------------------- pricing the trades
def ohlcv(tickers) -> dict[str, pd.DataFrame]:
    out = {}
    for t in tickers:
        p = bt.PRIV / "prices_yahoo_ext" / f"{t}.parquet"
        if p.exists():
            df = pd.read_parquet(p)[["High", "Low", "Close", "Volume"]]
            df.columns = ["high", "low", "close", "volume"]
            out[t] = df.sort_index()
    return out


def cs2_half(frame: pd.DataFrame, cs2: pd.Series, d: pd.Timestamp) -> float:
    """Mean of the paper-style two-day estimates in the 20 rows strictly before d, halved."""
    pos = frame.index.searchsorted(d, side="left")
    v = cs2.iloc[max(pos - LOOKBACK, 0):pos].dropna()
    return float(v.mean() / 2.0) if len(v) >= MIN_ESTIMATES else float("nan")


def price_trades(trades: pd.DataFrame, nav0: pd.Series, model: ExecutionCostModel,
                 prices: dict, cs2: dict, floor: dict) -> pd.DataFrame:
    rows = []
    for r in trades.itertuples(index=False):
        dw = abs(r.w_to - r.w_from)
        side = "BUY" if r.w_to > r.w_from else "SELL"
        usd = dw * ACCOUNT_USD * float(nav0.loc[r.date])
        q = model.quote(ticker=r.ticker, side=side, fill_date=r.date, gross_value=usd, fixed_cost_bps=0.0)
        row = {"date": r.date, "ticker": r.ticker, "w_from": r.w_from, "w_to": r.w_to, "dw": dw,
               "etf": r.ticker in bt.ETFS, "status": q.status}
        if q.status != "complete":
            row.update(U=ASSUMED, L=ASSUMED, CS2=ASSUMED, half=np.nan, impact=np.nan, sigma=np.nan)
            for k in SIZES:
                row[f"U_{k}"] = ASSUMED
        else:
            snap = model.snapshot(r.ticker, r.date)
            raw_half = snap.full_spread_bps / 2.0
            sig = snap.daily_volatility20
            lo_half = float(np.clip(max(raw_half - floor["median_model"] * sig * 1e4, 0.0), 1.0, 100.0))
            h2 = cs2_half(prices[r.ticker], cs2[r.ticker], r.date) * 1e4
            row.update(U=(q.half_spread_bps + q.market_impact_bps) / 1e4,
                       L=(lo_half + q.market_impact_bps) / 1e4,
                       CS2=((h2 if np.isfinite(h2) else ASSUMED * 1e4) + q.market_impact_bps) / 1e4,
                       half=q.half_spread_bps / 1e4, impact=q.market_impact_bps / 1e4, sigma=sig)
            for k, size in SIZES.items():
                qs = model.quote(ticker=r.ticker, side=side, fill_date=r.date,
                                 gross_value=usd * size / ACCOUNT_USD, fixed_cost_bps=0.0)
                row[f"U_{k}"] = (qs.half_spread_bps + qs.market_impact_bps) / 1e4
        rows.append(row)
    return pd.DataFrame(rows)


def spy_anchor(model: ExecutionCostModel, prices: dict, cs2: dict, floor: dict, days: pd.DatetimeIndex) -> dict:
    """SPY's estimated one-way spread at the session after each month-end."""
    idx = days[(days >= START) & (days <= END)]
    me = pd.Series(idx, index=idx).groupby([idx.year, idx.month]).max()
    fills = [idx[idx.get_loc(d) + 1] for d in me if idx.get_loc(d) + 1 < len(idx)]
    raw, clip, sub, h2 = [], [], [], []
    for d in fills:
        s = model.snapshot("SPY", d)
        if s.status != "complete":
            continue
        raw.append(s.full_spread_bps / 2.0)
        clip.append(s.half_spread_bps)
        sub.append(max(s.full_spread_bps / 2.0 - floor["median_model"] * s.daily_volatility20 * 1e4, 0.0))
        h2.append(cs2_half(prices["SPY"], cs2["SPY"], d) * 1e4)
    med = lambda v: float(np.nanmedian(v)) if len(v) else None  # noqa: E731
    return {"months": len(raw), "model_half_spread_bps_raw_median": med(raw),
            "model_half_spread_bps_clipped_median": med(clip),
            "model_minus_floor_bps_median": med(sub), "cs_mean_half_spread_bps_median": med(h2),
            "known_quoted_half_spread_bps": "about 0.1-0.3 (one cent on the SPY price)"}


# ---------------------------------------------------------------- runs
_DATA: dict = {}


def _job(job: tuple) -> tuple:
    from paper import ACCOUNTS
    from run_exposure import fixed_exposure
    from run_structure import arm_kwargs
    acct, cost = job
    cfg = ACCOUNTS[acct]
    h, A, C, V, dgs10 = (_DATA[k] for k in ("h", "A", "C", "V", "dgs10"))
    with fixed_exposure(cfg.get("exposure")):
        nv, tr, _, _ = bt.run(h, A, C, V, dgs10, start=START, cost_stock=cost, cost_etf=cost,
                              name=f"{acct}_cost", **arm_kwargs(cfg, "B"))
    return job, nv.nav, tr


def _m(nav: pd.Series, bench: dict) -> dict:
    return {k: float(v) for k, v in bt.metrics(nav, bench).items()}


def describe(nav: pd.Series, bench: dict) -> dict:
    from run_extend import window, years
    out = {"continuous": _m(nav, bench), "years": years(nav)}
    for p, (a, b) in PERIODS.items():
        out[p] = _m(window(nav, a, b), bench)
    return out


def yearly(f: pd.DataFrame, col: str) -> dict:
    out = {}
    for y, g in f.groupby(f["date"].dt.year):
        s = g[~g.etf]
        drag = 1.0 - float(np.prod(1.0 - (g.dw * g[col]).groupby(g.date).sum()))
        out[str(y)] = {"weighted_one_way_bps": wmean(s[col], s.dw) * 1e4, "cost_drag_pp": drag * 100}
    return out


def main() -> int:
    import multiprocessing as mp
    import ext2016 as ex
    from paper import ACCOUNTS
    h, A, C, V = ex.load()
    keep = A.index <= END
    bt.AS_TRADED = bt.AS_TRADED.loc[keep]
    A, C, V = A.loc[keep], C.loc[keep], V.loc[keep]
    dgs10 = bt.macro()
    bt.sectors = ex.sector_map
    _DATA.update(h=h, A=A, C=C, V=V, dgs10=dgs10)
    bench = {b: A[b] for b in ("SPY", "QQQ")}
    print(f"prices {A.index.min().date()}..{A.index.max().date()}", flush=True)
    jobs = [(a, c) for a in ACCOUNTS for c in (0.0, ASSUMED)]
    with mp.get_context("fork").Pool(4) as pool:
        done = {job: (nav, tr) for job, nav, tr in pool.imap_unordered(_job, jobs)}

    spy = A["SPY"].dropna()
    spy = spy[spy.index >= START] / spy[spy.index >= START].iloc[0]
    spy_desc = describe(spy, bench)
    spy_cagr = spy_desc["continuous"]["cagr"]

    floor = floor_factors()
    floor_3pct = floor_factors(sigma=0.03)
    print("floor", floor, "at 3%", floor_3pct, flush=True)

    tickers = sorted(set().union(*(set(done[(a, 0.0)][1].ticker) for a in ACCOUNTS)) | {"SPY"})
    prices = ohlcv(tickers)
    cs2 = {t: cs_two_day(f.high, f.low, f.close) for t, f in prices.items()}
    model = ExecutionCostModel(prices, ExecutionCostConfig())

    out_acct, checks = {}, {}
    for acct in ACCOUNTS:
        nav0, tr0 = done[(acct, 0.0)]
        nav25, tr25 = done[(acct, ASSUMED)]
        same_trades = bool(len(tr0) == len(tr25) and (tr0.reset_index(drop=True)
                           .equals(tr25.reset_index(drop=True))))
        rebuilt = apply_costs(nav0, tr0, ASSUMED)
        ratio_err = float((rebuilt / nav25 - 1.0).abs().max())
        cagr_err = abs(bt.metrics(rebuilt, {})["cagr"] - bt.metrics(nav25, {})["cagr"])
        ok = same_trades and ratio_err < 1e-6 and cagr_err < 1e-4
        checks[acct] = {"same_trades": same_trades, "max_daily_nav_ratio_error": ratio_err,
                        "cagr_error": float(cagr_err), "pass": bool(ok)}
        print(acct, checks[acct], flush=True)
        if not ok:
            out_acct[acct] = {"verdict": "BLOCKED", "reason": "rebuild_check_failed"}
            continue
        f = price_trades(tr0, nav0, model, prices, cs2, floor)
        f.to_csv(bt.OUT / f"cost_fills_{acct}.csv", index=False)
        st = f[~f.etf]
        blocked_share = float(st.dw[st.status != "complete"].sum() / st.dw.sum())
        u, lw = wmean(st.U, st.dw), wmean(st.L, st.dw)
        label = "BLOCKED" if blocked_share > BLOCKED_LIMIT else verdict(u, lw)
        navs = {"gross": nav0, "flat25": nav25}
        for v in ("U", "L", "CS2"):
            navs[v] = apply_costs(nav0, f, f[v])
        res = {k: describe(n, bench) for k, n in navs.items()}
        flags = {v: {"beats_spy": bool(res[v]["continuous"]["cagr"] > spy_cagr),
                     "mdd_within_30pct": bool(res[v]["continuous"]["mdd"] >= MDD_LIMIT)}
                 for v in ("U", "L", "CS2")}
        ss = st[st.status == "complete"]
        etf = f[f.etf & (f.status == "complete")]
        out_acct[acct] = {
            "verdict": label,
            "weighted_one_way_bps": {"U": u * 1e4, "L": lw * 1e4, "CS2": wmean(st.CS2, st.dw) * 1e4,
                                      **{f"U_{k}": wmean(st[f"U_{k}"], st.dw) * 1e4 for k in SIZES}},
            "percentiles_bps": {v: {str(q): wquantile(st[v], st.dw, q) * 1e4 for q in (0.1, 0.5, 0.9)}
                                for v in ("U", "L")},
            "spread_share_of_U": float((ss.half * ss.dw).sum() / (ss.U * ss.dw).sum()),
            "etf_weighted_one_way_bps_U": wmean(etf.U, etf.dw) * 1e4 if len(etf) else None,
            "stock_trades": int(len(st)), "etf_trades": int((f.etf).sum()),
            "blocked_trades": int((f.status != "complete").sum()), "blocked_weight_share": blocked_share,
            "weighted_daily_vol": wmean(ss.sigma, ss.dw),
            "yearly": {v: yearly(f, v) for v in ("U", "L")},
            "breakeven_flat_cost_vs_spy_bps": (lambda b: b * 1e4 if b is not None else None)(
                breakeven(nav0, tr0, spy_cagr)),
            "flags": flags, "metrics": res}
        x = out_acct[acct]
        print(f"{acct:12s} {label} U {u*1e4:.1f}bp L {lw*1e4:.1f}bp CS2 {x['weighted_one_way_bps']['CS2']:.1f}bp "
              f"blocked {blocked_share:.2%} breakeven {x['breakeven_flat_cost_vs_spy_bps']}", flush=True)
        for v in ("gross", "flat25", "U", "L", "CS2"):
            m = res[v]
            print(f"   {v:6s} cont {m['continuous']['cagr']:.2%}/{m['continuous']['mdd']:.2%} "
                  f"P1 {m['P1']['cagr']:.2%} P2 {m['P2']['cagr']:.2%} Sharpe {m['continuous']['sharpe']:.2f}",
                  flush=True)
    out = {"prereg": PREREG, "start": START, "end": str(A.index.max().date()), "periods": PERIODS,
           "assumed_one_way": ASSUMED, "account_usd": ACCOUNT_USD,
           "model": "tools/execution_cost_model.py ExecutionCostModel.quote, default ExecutionCostConfig",
           "noise_floor_per_unit_daily_vol": {"sigma_1pct": floor, "sigma_3pct": floor_3pct},
           "rebuild_check": checks, "spy_anchor": spy_anchor(model, prices, cs2, floor, A.index),
           "benchmarks": {"SPY": spy_desc}, "accounts": out_acct}
    RESULT.write_text(json.dumps(out, indent=1, default=float) + "\n")
    print(json.dumps(out["spy_anchor"], indent=1))
    print(json.dumps({a: v["verdict"] for a, v in out_acct.items()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
