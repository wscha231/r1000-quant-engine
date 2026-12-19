"""Pre-registered SUE test (prereg/EARNINGS_SUE_V1.md): arms B / E1 / E2 on Main and Concentrated.

  python research/clean_v2/sec_earnings.py fetch && python research/clean_v2/sec_earnings.py build
  python research/clean_v2/run_earnings.py

Writes aggregate metrics and the pre-registered decision to results/earnings_sue_v1.json.
NAV and trade files derive from licensed prices and stay in the private output folder.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bt  # noqa: E402
import sec_earnings as se  # noqa: E402

PREREG = "research/clean_v2/prereg/EARNINGS_SUE_V1.md"
START = "2019-12-31"
COST = 0.0025                     # per side, stocks and ETFs (BIL included), as in the Paper
ACCOUNTS = {
    "main": {"variant": "main_stop", "n": 20, "keep": 40, "stop": 0.20},
    "concentrated": {"variant": "conc_sector_stop", "n": 8, "keep": 15, "stop": 0.15, "sector_cap": 0.40},
}
ARMS = ("B", "E1", "E2")
HALVES = {"design_2020_2022": ("2019-12-31", "2022-12-30"), "test_2023_2026": ("2022-12-30", "2026-12-31")}
RESULT = HERE / "results" / "earnings_sue_v1.json"

ORIGINAL_SCORES = bt.stock_scores


def overlay(mode: str, lookup: se.SueLookup):
    """bt.stock_scores with the pre-registered SUE rule applied to the ranked candidates."""
    def scores(A, C, V, members, t):
        sc = ORIGINAL_SCORES(A, C, V, members, t)
        if mode == "B" or not len(sc):
            return sc
        s = lookup.at(t, sc.index).reindex(sc.index)
        if mode == "E1":                              # 80% momentum, 20% SUE percentile (missing 0.5)
            new = 0.80 * sc + 0.20 * s.rank(pct=True).fillna(0.5)
        elif mode == "E2":                            # drop negative SUE; missing stays
            new = sc[~(s < 0)]
        else:
            raise ValueError(mode)
        order = sorted(new.index, key=lambda k: (-new[k], k))
        return new.reindex(order)
    return scores


def summary(nav: pd.Series, bench: dict) -> dict:
    out = {"full": bt.metrics(nav, bench)}
    for seg, (a, b) in HALVES.items():
        out[seg] = bt.metrics(nav[(nav.index >= a) & (nav.index <= b)], bench)
    yr = nav.resample("YE").last()
    yr = pd.concat([pd.Series([1.0], index=[nav.index[0]]), yr]).pct_change().dropna()
    out["yearly"] = {str(k.year): round(float(v), 4) for k, v in yr.items()}
    return out


def diagnostics(h, A, C, V, lookup) -> dict:
    """Coverage and monthly rank IC of SUE vs next-month return among the candidates (no decision weight)."""
    days = A.index[A.index >= START]
    ends = sorted(pd.Series(days, index=days).groupby([days.year, days.month]).max())
    Af = A.ffill()
    cov, ic = [], []
    for d, d2 in zip(ends[:-1], ends[1:]):
        members, _ = bt.membership_at(h, d)
        sc = ORIGINAL_SCORES(A, C, V, members, d)
        if not len(sc):
            continue
        s = lookup.at(d, sc.index)
        cov.append(float(s.notna().mean()))
        ret = Af.loc[d2, sc.index] / Af.loc[d, sc.index] - 1
        both = pd.DataFrame({"s": s, "r": ret}).dropna()
        if len(both) >= 30:
            ic.append(float(both.s.rank().corr(both.r.rank())))
    ic_a = np.array(ic)
    return {"months": len(cov), "coverage_mean": float(np.mean(cov)), "coverage_min": float(np.min(cov)),
            "ic_months": int(len(ic_a)), "ic_mean": float(ic_a.mean()),
            "ic_t": float(ic_a.mean() / ic_a.std(ddof=1) * np.sqrt(len(ic_a))),
            "ic_positive_share": float((ic_a > 0).mean())}


def decide(res: dict) -> dict:
    out = {}
    for acct in ACCOUNTS:
        base = res[acct]["B"]
        rows = {}
        for arm in ("E1", "E2"):
            x = res[acct][arm]
            checks = {
                "cagr_plus_1pp": x["full"]["cagr"] - base["full"]["cagr"] >= 0.01,
                "mdd_within_30pct": x["full"]["mdd"] >= -0.30,
                "both_halves_better": all(x[s]["cagr"] > base[s]["cagr"] for s in HALVES),
                "sharpe_not_worse_0_05": x["full"]["sharpe"] >= base["full"]["sharpe"] - 0.05,
            }
            checks = {k: bool(v) for k, v in checks.items()}
            rows[arm] = {"delta_cagr": float(x["full"]["cagr"] - base["full"]["cagr"]),
                         "checks": checks, "pass": all(checks.values())}
        passed = [a for a in rows if rows[a]["pass"]]
        pick = max(passed, key=lambda a: res[acct][a]["full"]["cagr"]) if passed else None
        out[acct] = {"arms": rows, "verdict": f"ADOPT_CANDIDATE_{pick}" if pick else "REJECT"}
    return out


def main() -> int:
    h, A, C, V = bt.load()
    dgs10 = bt.macro()
    tab = se.load_table()
    lookup = se.SueLookup(tab, se.ticker_cik())
    bench = {b: A[b] for b in ("SPY", "QQQ")}
    print(f"prices {A.index.min().date()}..{A.index.max().date()} sue_rows={len(tab)}", flush=True)
    res: dict = {}
    try:
        for acct, cfg in ACCOUNTS.items():
            kw = {k: v for k, v in cfg.items() if k != "variant"}
            res[acct] = {}
            for arm in ARMS:
                bt.stock_scores = overlay(arm, lookup)
                nv, tr, lg, _ = bt.run(h, A, C, V, dgs10, start=START, cost_stock=COST, cost_etf=COST,
                                       name=f"{acct}_{arm}", **kw)
                out = summary(nv.nav, bench)
                out["stops"] = len(lg.attrs.get("stops", []))
                yrs = (nv.index[-1] - nv.index[0]).days / 365.25
                out["turnover_per_year"] = float((tr.w_to - tr.w_from).abs().sum() / 2 / yrs)
                res[acct][arm] = out
                nv.to_csv(bt.OUT / f"nav_sue_{acct}_{arm}.csv")
                lg.to_csv(bt.OUT / f"picks_sue_{acct}_{arm}.csv", index=False)
                f = out["full"]
                print(f"{acct:12s} {arm:2s} CAGR {f['cagr']:.2%} MDD {f['mdd']:.2%} Sharpe {f['sharpe']:.2f} | "
                      f"design {out['design_2020_2022']['cagr']:.2%} test {out['test_2023_2026']['cagr']:.2%} "
                      f"stops {out['stops']}", flush=True)
    finally:
        bt.stock_scores = ORIGINAL_SCORES
    diag = diagnostics(h, A, C, V, lookup)
    decision = decide(res)
    build = json.loads((se.STORE / "sue_v1_build.json").read_text())
    for b in ("SPY", "QQQ"):
        nv = A[b][A.index >= START]
        res[b] = summary(nv / nv.iloc[0], bench)
    out = {"prereg": PREREG, "start": START, "end": str(A.index.max().date()), "cost_per_side": COST,
           "sec_build": build, "diagnostics": diag, "decision": decision, "metrics": res}
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    RESULT.write_text(json.dumps(out, indent=1, default=float) + "\n")
    print(json.dumps({"diagnostics": diag, "decision": decision}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
