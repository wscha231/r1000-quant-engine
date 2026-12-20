"""Pre-registered fixed-exposure versus stop-loss test (prereg/EXPOSURE_VS_STOP_V1.md).

  python research/clean_v2/run_exposure.py

Arms per account: S (current Paper rules, trailing stop, 100% stocks) and X90 / X80 / X70 (same
picks, no stop, 90/80/70% stocks rebalanced at each month-end trade, the rest in BIL).
Writes aggregate metrics and the pre-registered decision to results/exposure_vs_stop_v1.json.
NAV and trade files derive from licensed prices and stay in the private output folder.
"""
from __future__ import annotations

import json
import sys
from contextlib import contextmanager
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bt  # noqa: E402

# Kept here rather than imported from run_earnings: the Paper's daily smoke test imports this
# module, and it must not depend on the SEC research code.
HALVES = {"design_2020_2022": ("2019-12-31", "2022-12-30"), "test_2023_2026": ("2022-12-30", "2026-12-31")}

PREREG = "research/clean_v2/prereg/EXPOSURE_VS_STOP_V1.md"
START = "2019-12-31"
COST = 0.0025                     # per side, stocks and ETFs (BIL included), as in the Paper
ACCOUNTS = {
    "main": {"rules": {"n": 20, "keep": 40}, "stop": 0.20},
    "concentrated": {"rules": {"n": 8, "keep": 15, "sector_cap": 0.40}, "stop": 0.15},
}
ARMS = {"S": None, "X90": 0.90, "X80": 0.80, "X70": 0.70}
CRISES = {"covid_2020": ("2020-02-19", "2020-03-23"), "year_2022": ("2021-12-31", "2022-12-30"),
          "semis_2026": ("2026-06-22", "2026-11-20")}
RESULT = HERE / "results" / "exposure_vs_stop_v1.json"


@contextmanager
def fixed_exposure(level: float | None):
    """Regime 'none' returns `level` instead of 1.0, and spare weight always goes to BIL."""
    if level is None:
        yield
        return
    orig_exp, orig_def = bt.Regime.exposure, bt.defensive_pick
    bt.Regime.exposure = lambda self, *a, **k: level
    bt.defensive_pick = lambda A, i: "BIL"
    try:
        yield
    finally:
        bt.Regime.exposure, bt.defensive_pick = orig_exp, orig_def


def summary(nav: pd.Series, bench: dict) -> dict:
    """Same as run_earnings.summary: full period, both halves and calendar years."""
    out = {"full": bt.metrics(nav, bench)}
    for seg, (a, b) in HALVES.items():
        out[seg] = bt.metrics(nav[(nav.index >= a) & (nav.index <= b)], bench)
    yr = nav.resample("YE").last()
    yr = pd.concat([pd.Series([1.0], index=[nav.index[0]]), yr]).pct_change().dropna()
    out["yearly"] = {str(k.year): round(float(v), 4) for k, v in yr.items()}
    return out


def window_return(nav: pd.Series, a: str, b: str) -> float:
    s = nav[(nav.index >= a) & (nav.index <= b)]
    return float(s.iloc[-1] / s.iloc[0] - 1)


def stress(nav: pd.Series) -> dict:
    monthly = nav.resample("ME").last().pct_change().dropna()
    peak = nav.cummax()
    under, longest, start = nav < peak, 0, None
    for d, u in under.items():
        if u and start is None:
            start = d
        if not u and start is not None:
            longest, start = max(longest, (d - start).days), None
    if start is not None:
        longest = max(longest, (nav.index[-1] - start).days)
    out = {k: window_return(nav, a, b) for k, (a, b) in CRISES.items()}
    out.update({"worst_month": float(monthly.min()), "longest_underwater_days": int(longest)})
    return out


def decide(res: dict) -> dict:
    out = {}
    for acct in ACCOUNTS:
        base = res[acct]["S"]
        rows = {}
        for arm in ("X90", "X80", "X70"):
            x = res[acct][arm]
            checks = {
                "cagr_plus_1pp": x["full"]["cagr"] - base["full"]["cagr"] >= 0.01,
                "mdd_within_30pct": x["full"]["mdd"] >= -0.30,
                "half_mdd_within_30pct": all(x[s]["mdd"] >= -0.30 for s in HALVES),
                "both_halves_better": all(x[s]["cagr"] > base[s]["cagr"] for s in HALVES),
                "sharpe_not_worse_0_05": x["full"]["sharpe"] >= base["full"]["sharpe"] - 0.05,
            }
            checks = {k: bool(v) for k, v in checks.items()}
            rows[arm] = {"delta_cagr": float(x["full"]["cagr"] - base["full"]["cagr"]),
                         "checks": checks, "pass": all(checks.values())}
        passed = [a for a in rows if rows[a]["pass"]]
        pick = max(passed, key=lambda a: ARMS[a]) if passed else None
        out[acct] = {"arms": rows, "verdict": f"ADOPT_CANDIDATE_{pick}" if pick else "REJECT"}
    return out


def main() -> int:
    h, A, C, V = bt.load()
    dgs10 = bt.macro()
    bench = {b: A[b] for b in ("SPY", "QQQ")}
    print(f"prices {A.index.min().date()}..{A.index.max().date()}", flush=True)
    res: dict = {}
    for acct, cfg in ACCOUNTS.items():
        res[acct] = {}
        for arm, level in ARMS.items():
            stop = cfg["stop"] if level is None else None
            with fixed_exposure(level):
                nv, tr, lg, _ = bt.run(h, A, C, V, dgs10, start=START, cost_stock=COST, cost_etf=COST,
                                       stop=stop, name=f"{acct}_{arm}", **cfg["rules"])
            out = summary(nv.nav, bench)
            out["stress"] = stress(nv.nav)
            out["stops"] = len(lg.attrs.get("stops", []))
            yrs = (nv.index[-1] - nv.index[0]).days / 365.25
            out["turnover_per_year"] = float((tr.w_to - tr.w_from).abs().sum() / 2 / yrs)
            out["avg_target_exposure"] = float(nv.exposure.mean())
            res[acct][arm] = out
            nv.to_csv(bt.OUT / f"nav_exposure_{acct}_{arm}.csv")
            f = out["full"]
            print(f"{acct:12s} {arm:3s} CAGR {f['cagr']:.2%} MDD {f['mdd']:.2%} Sharpe {f['sharpe']:.2f} | "
                  f"design {out['design_2020_2022']['cagr']:.2%}/{out['design_2020_2022']['mdd']:.2%} "
                  f"test {out['test_2023_2026']['cagr']:.2%}/{out['test_2023_2026']['mdd']:.2%} "
                  f"stops {out['stops']}", flush=True)
    decision = decide(res)
    for b in ("SPY", "QQQ"):
        nv = A[b][A.index >= START]
        res[b] = summary(nv / nv.iloc[0], bench)
        res[b]["stress"] = stress(nv / nv.iloc[0])
    out = {"prereg": PREREG, "start": START, "end": str(A.index.max().date()), "cost_per_side": COST,
           "decision": decision, "metrics": res}
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    RESULT.write_text(json.dumps(out, indent=1, default=float) + "\n")
    print(json.dumps(decision, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
