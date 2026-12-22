"""Pre-registered structure test (prereg/STRUCTURE_V1.md): lower turnover and an SPY blend.

  R1000_PRIVATE_DATA_DIR=<store> CLEAN_V2_OUT=<private out> python research/clean_v2/run_structure.py

Arms per Paper account, one continuous run 2016-02-29..2026-12-18 cut into P1 and P2:
  B      current rules
  TA     no stop, keep buffer 3 x n
  TB     TA with selection only at quarter-end months (and once at the start)
  C50    50% SPY + 50% B, rebalanced the session after each month-end, 25bp on the moved amount
  C50TA  50% SPY + 50% TA
Needs the private outputs of ext2016.py. Writes aggregate metrics to results/structure_v1.json.
"""
from __future__ import annotations

import json
import sys
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bt  # noqa: E402
import ext2016 as ex  # noqa: E402
from paper import ACCOUNTS  # noqa: E402
from run_exposure import fixed_exposure  # noqa: E402
from run_extend import run_kwargs, window, years  # noqa: E402

PREREG = "research/clean_v2/prereg/STRUCTURE_V1.md"
START, END = "2016-02-29", "2026-12-18"
PERIODS = {"P1": ("2016-02-29", "2019-12-31"), "P2": ("2019-12-31", "2026-12-18")}
COST, COST_LOW = 0.0025, 0.0010
CORE = "SPY"
CORE_WEIGHT = 0.5
SLEEVE_ARMS = ("B", "TA", "TB")
ARMS = ("B", "TA", "TB", "C50", "C50TA")
RESULT = HERE / "results" / "structure_v1.json"


def arm_kwargs(cfg: dict, arm: str) -> dict:
    kw = run_kwargs(cfg)
    if arm in ("TA", "TB"):
        kw.update(stop=None, keep=3 * kw["n"])
    return kw


@contextmanager
def quarterly(active: bool):
    """Selection only at quarter-end month-ends (and at the first month-end of the run)."""
    if not active:
        yield
        return
    orig = bt.stock_scores
    state = {"first": True}

    def scores(A, C, V, members, t):
        if state["first"] or t.month in (3, 6, 9, 12):
            sc = orig(A, C, V, members, t)
            if len(sc):
                state["first"] = False
            return sc
        return pd.Series(dtype=float)

    bt.stock_scores = scores
    try:
        yield
    finally:
        bt.stock_scores = orig


def blend(sleeve: pd.Series, core: pd.Series, w: float = CORE_WEIGHT, cost: float = COST) -> pd.Series:
    """Core w / sleeve 1-w, rebalanced the session after each month-end, cost on both legs' moves."""
    idx = sleeve.index
    core = core.reindex(idx).ffill()
    rs, rc = sleeve.pct_change().fillna(0.0), core.pct_change().fillna(0.0)
    month_end = set(pd.Series(idx, index=idx).groupby([idx.year, idx.month]).max())
    nav = 1.0 - w * cost                     # buying the core half on day one
    wc, ws = w, 1.0 - w
    out, pend = [], False
    for k, d in enumerate(idx):
        if k:
            vc, vs = wc * (1 + rc.iloc[k]), ws * (1 + rs.iloc[k])
            tot = vc + vs
            nav *= tot
            wc, ws = vc / tot, vs / tot
        if pend:
            nav *= 1 - cost * (abs(wc - w) + abs(ws - (1 - w)))
            wc, ws, pend = w, 1.0 - w, False
        out.append(nav)
        if d in month_end:
            pend = True
    return pd.Series(out, index=idx)


def funded_blend(sleeve: pd.Series, core: pd.Series, cost: float) -> pd.Series:
    """Return an investor series with start capital as the time-zero observation.

    blend() starts post-purchase. Dividing by its first value in metrics or
    window would otherwise cancel the initial SPY charge. Leave every later
    date unchanged, including the common P1/P2 boundary.
    """
    funded = blend(sleeve, core, cost=cost)
    funded.iloc[0] = 1.0
    return funded


def add_blends(navs, low, gross, done, acct, core):
    for arm, sleeve in (("C50", "B"), ("C50TA", "TA")):
        navs[arm] = funded_blend(navs[sleeve], core, COST)
        for dest, cost in ((low, COST_LOW), (gross, 0.0)):
            nav = funded_blend(done[acct, sleeve, cost][0].nav, core, cost)
            dest[arm] = float(bt.metrics(nav, {})["cagr"])


def m(nav: pd.Series, bench: dict) -> dict:
    return {k: float(v) for k, v in bt.metrics(nav, bench).items()}


def describe(nav: pd.Series, bench: dict) -> dict:
    out = {"continuous": m(nav, bench), "years": years(nav)}
    for p, (a, b) in PERIODS.items():
        out[p] = m(window(nav, a, b), bench)
    return out


def decide(res: dict, spy_cagr: float) -> dict:
    out = {}
    for acct, arms in res.items():
        base = arms["B"]
        b_worst = min(base["P1"]["cagr"], base["P2"]["cagr"])
        rows = {}
        for arm in ARMS[1:]:
            x = arms[arm]
            worst = min(x["P1"]["cagr"], x["P2"]["cagr"])
            checks = {
                "cagr_plus_1pp": x["continuous"]["cagr"] >= base["continuous"]["cagr"] + 0.01,
                "worse_period_better": worst > b_worst,
                "mdd_within_30pct": x["continuous"]["mdd"] >= -0.30,
                "sharpe_not_worse": x["continuous"]["sharpe"] >= base["continuous"]["sharpe"] - 0.05,
                "beats_spy": x["continuous"]["cagr"] > spy_cagr,
            }
            checks = {k: bool(v) for k, v in checks.items()}
            first4 = all(v for k, v in checks.items() if k != "beats_spy")
            label = "ADOPT_CANDIDATE" if all(checks.values()) else ("BETTER_BUT_BELOW_SPY" if first4 else "REJECT")
            rows[arm] = {"delta_cagr": x["continuous"]["cagr"] - base["continuous"]["cagr"],
                         "worse_period_cagr": worst, "base_worse_period_cagr": b_worst,
                         "checks": checks, "label": label}
        passed = [a for a in rows if rows[a]["label"] == "ADOPT_CANDIDATE"]
        pick = max(passed, key=lambda a: arms[a]["continuous"]["cagr"]) if passed else None
        out[acct] = {"arms": rows, "verdict": f"ADOPT_CANDIDATE_{pick}" if pick else "NO_ADOPTION"}
    return out


_DATA: dict = {}


def _job(job: tuple) -> tuple:
    """One sleeve run (forked worker: the loaded prices are inherited, not pickled)."""
    acct, arm, cost = job
    cfg = ACCOUNTS[acct]
    h, A, C, V, dgs10 = (_DATA[k] for k in ("h", "A", "C", "V", "dgs10"))
    with fixed_exposure(cfg.get("exposure")), quarterly(arm == "TB"):
        nv, tr, _, _ = bt.run(h, A, C, V, dgs10, start=START, cost_stock=cost, cost_etf=cost,
                              name=f"{acct}_{arm}", **arm_kwargs(cfg, arm))
    yrs = (nv.index[-1] - nv.index[0]).days / 365.25
    return job, nv, float((tr.w_to - tr.w_from).abs().sum() / 2 / yrs)


def main() -> int:
    import multiprocessing as mp
    h, A, C, V = ex.load()
    keep = A.index <= END
    bt.AS_TRADED = bt.AS_TRADED.loc[keep]
    A, C, V = A.loc[keep], C.loc[keep], V.loc[keep]
    dgs10 = bt.macro()
    bt.sectors = ex.sector_map
    _DATA.update(h=h, A=A, C=C, V=V, dgs10=dgs10)
    bench = {b: A[b] for b in ("SPY", "QQQ")}
    core = A[CORE]
    print(f"prices {A.index.min().date()}..{A.index.max().date()}", flush=True)
    jobs = [(a, arm, c) for a in ACCOUNTS for arm in SLEEVE_ARMS for c in (COST, COST_LOW, 0.0)]
    with mp.get_context("fork").Pool(4) as pool:
        done = {job: (nv, to) for job, nv, to in pool.imap_unordered(_job, jobs)}
    res, low, gross, turnover = {}, {}, {}, {}
    for acct, cfg in ACCOUNTS.items():
        res[acct], low[acct], gross[acct], turnover[acct] = {}, {}, {}, {}
        navs = {}
        for arm in SLEEVE_ARMS:
            nv, to = done[(acct, arm, COST)]
            navs[arm] = nv.nav
            nv.to_csv(bt.OUT / f"nav_structure_{acct}_{arm}.csv")
            turnover[acct][arm] = to
            low[acct][arm] = bt.metrics(done[(acct, arm, COST_LOW)][0].nav, {})["cagr"]
            gross[acct][arm] = bt.metrics(done[(acct, arm, 0.0)][0].nav, {})["cagr"]
            print(f"{acct:12s} {arm:5s} CAGR {bt.metrics(navs[arm], {})['cagr']:.2%} "
                  f"(10bp {low[acct][arm]:.2%}, gross {gross[acct][arm]:.2%}) turnover {to:.2f}", flush=True)
        add_blends(navs, low[acct], gross[acct], done, acct, core)
        for arm in ARMS:
            res[acct][arm] = describe(navs[arm], bench)
            x = res[acct][arm]
            print(f"{acct:12s} {arm:5s} cont {x['continuous']['cagr']:.2%}/{x['continuous']['mdd']:.2%} "
                  f"P1 {x['P1']['cagr']:.2%}/{x['P1']['mdd']:.2%} P2 {x['P2']['cagr']:.2%}/{x['P2']['mdd']:.2%} "
                  f"Sharpe {x['continuous']['sharpe']:.2f}", flush=True)
    benches = {}
    for b in ("SPY", "QQQ"):
        nv = A[b].dropna()
        nv = nv[nv.index >= START] / nv[nv.index >= START].iloc[0]
        benches[b] = describe(nv, bench)
    spy = benches["SPY"]["continuous"]["cagr"]
    decision = decide(res, spy)
    out = {"prereg": PREREG, "start": START, "end": str(A.index.max().date()), "periods": PERIODS,
           "cost_per_side": COST, "core": CORE, "core_weight": CORE_WEIGHT,
           "decision": decision, "metrics": res, "benchmarks": benches,
           "sensitivity": {"cagr_at_10bp": low, "cagr_gross": gross, "sleeve_turnover_per_year": turnover}}
    RESULT.write_text(json.dumps(out, indent=1, default=float) + "\n")
    print(json.dumps({a: v["verdict"] for a, v in decision.items()}, indent=1))
    for a, v in decision.items():
        for arm, r in v["arms"].items():
            print(a, arm, r["label"], {k: int(c) for k, c in r["checks"].items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
