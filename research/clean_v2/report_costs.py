"""Report the Paper accounts at both research costs: 25bp and 10bp per side (user decision 2026-12-21).

  R1000_PRIVATE_DATA_DIR=<store> CLEAN_V2_OUT=<private out> python research/clean_v2/report_costs.py

25bp stays the conservative cost that pre-registered verdicts use; 10bp sits inside the estimated
range of COST_ESTIMATE_V1 (5.5-20bp one way) and is reported beside it, not judged. Paper keeps 25bp.
Runs each account once at zero cost (2016-02-29..2026-12-18) and rebuilds both costs exactly with
run_cost.apply_costs. Needs the private outputs of ext2016.py. Writes results/cost_dual_v1.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bt  # noqa: E402
import run_cost as rc  # noqa: E402

REPORT_COSTS = {"25bp": 0.0025, "10bp": 0.0010}
PERIODS = {"P1": ("2016-02-29", "2019-12-31"), "P2": ("2019-12-31", "2026-12-18")}
RESULT = HERE / "results" / "cost_dual_v1.json"


def at_costs(nav0: pd.Series, trades: pd.DataFrame) -> dict[str, pd.Series]:
    """NAV at each reporting cost, rebuilt from a zero-cost run (flat cost on every trade)."""
    return {k: rc.apply_costs(nav0, trades, c) for k, c in REPORT_COSTS.items()}


def summary(nav: pd.Series, bench: dict) -> dict:
    from run_extend import window
    out = {"continuous": {k: float(v) for k, v in bt.metrics(nav, bench).items()}}
    for p, (a, b) in PERIODS.items():
        out[p] = {k: float(v) for k, v in bt.metrics(window(nav, a, b), bench).items()}
    return out


def main() -> int:
    import multiprocessing as mp
    import ext2016 as ex
    from paper import ACCOUNTS
    h, A, C, V = ex.load()
    keep = A.index <= rc.END
    bt.AS_TRADED = bt.AS_TRADED.loc[keep]
    A, C, V = A.loc[keep], C.loc[keep], V.loc[keep]
    dgs10 = bt.macro()
    bt.sectors = ex.sector_map
    rc._DATA.update(h=h, A=A, C=C, V=V, dgs10=dgs10)
    bench = {b: A[b] for b in ("SPY", "QQQ")}
    with mp.get_context("fork").Pool(3) as pool:
        done = {job: (nav, tr) for job, nav, tr in pool.imap_unordered(rc._job, [(a, 0.0) for a in ACCOUNTS])}
    accounts = {}
    for acct in ACCOUNTS:
        nav0, tr0 = done[(acct, 0.0)]
        accounts[acct] = {k: summary(n, bench) for k, n in at_costs(nav0, tr0).items()}
        for k, s in accounts[acct].items():
            print(f"{acct:12s} {k:5s} cont {s['continuous']['cagr']:.2%}/{s['continuous']['mdd']:.2%} "
                  f"P1 {s['P1']['cagr']:.2%}/{s['P1']['mdd']:.2%} P2 {s['P2']['cagr']:.2%}/{s['P2']['mdd']:.2%} "
                  f"Sharpe {s['continuous']['sharpe']:.2f}", flush=True)
    benches = {}
    for b in ("SPY", "QQQ"):
        nv = A[b].dropna()
        nv = nv[nv.index >= rc.START] / nv[nv.index >= rc.START].iloc[0]
        benches[b] = summary(nv, bench)
    out = {"decision": "user 2026-12-21: report research results at 25bp and 10bp per side; "
                       "pre-registered verdicts stay at the cost their pre-registration names; Paper keeps 25bp",
           "costs_per_side": REPORT_COSTS, "start": rc.START, "end": str(A.index.max().date()),
           "periods": PERIODS, "accounts": accounts, "benchmarks": benches}
    RESULT.write_text(json.dumps(out, indent=1, default=float) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
