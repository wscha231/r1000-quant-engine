"""Pre-registered insider buying test (prereg/INSIDER_BUY_V1.md).

  python research/clean_v2/sec_insider.py fetch && python research/clean_v2/sec_insider.py build
  python research/clean_v2/run_insider.py

Arms per Paper account (main, concentrated, conc_x80): B (current rules), N1 (+0.10 to the momentum
score when insiders bought >= $10,000 in the last 90 days) and N2 (0.80 x momentum + 0.20 x the
NPR180 percentile, missing 0.5). Prices for every arm end on the last day the insider data sets
cover. Writes aggregate metrics and the decision to results/insider_buy_v1.json; NAV and pick files
stay in the private output folder.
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
import sec_insider as si  # noqa: E402
from paper import ACCOUNTS  # noqa: E402  (the running Paper accounts, single source)
from run_exposure import HALVES, fixed_exposure, summary  # noqa: E402
from run_quality import run_kwargs  # noqa: E402

PREREG = "research/clean_v2/prereg/INSIDER_BUY_V1.md"
START = "2019-12-31"
COST = 0.0025
ARMS = ("B", "N1", "N2")
BONUS = 0.10
RESULT = HERE / "results" / "insider_buy_v1.json"

ORIGINAL_SCORES = bt.stock_scores


def adjust(arm: str, sc: pd.Series, b90: pd.Series, npr: pd.Series) -> pd.Series:
    if arm == "N1":
        new = sc + BONUS * b90.reindex(sc.index).fillna(0.0)
    elif arm == "N2":
        new = 0.80 * sc + 0.20 * npr.reindex(sc.index).rank(pct=True).fillna(0.5)
    else:
        raise ValueError(arm)
    order = sorted(new.index, key=lambda k: (-new[k], k))
    return new.reindex(order)


def overlay(arm: str, lk: si.InsiderLookup):
    def scores(A, C, V, members, t):
        sc = ORIGINAL_SCORES(A, C, V, members, t)
        if arm == "B" or not len(sc):
            return sc
        return adjust(arm, sc, lk.b90(t, sc.index), lk.npr180(t, sc.index))
    return scores


def truncate(A, C, V, end: str):
    keep = A.index <= end
    bt.AS_TRADED = bt.AS_TRADED.loc[keep]
    return A.loc[keep], C.loc[keep], V.loc[keep]


def diagnostics(h, A, C, V, lk) -> dict:
    days = A.index[A.index >= START]
    ends = sorted(pd.Series(days, index=days).groupby([days.year, days.month]).max())
    Af = A.ffill()
    buy_share, npr_cov, ic, spread = [], [], [], []
    for d, d2 in zip(ends[:-1], ends[1:]):
        members, _ = bt.membership_at(h, d)
        sc = ORIGINAL_SCORES(A, C, V, members, d)
        if not len(sc):
            continue
        b, n = lk.b90(d, sc.index), lk.npr180(d, sc.index)
        ret = Af.loc[d2, sc.index] / Af.loc[d, sc.index] - 1
        buy_share.append(float(b.mean()))
        npr_cov.append(float(n.notna().mean()))
        both = pd.DataFrame({"s": n, "r": ret}).dropna()
        if len(both) >= 30:
            ic.append(float(both.s.rank().corr(both.r.rank())))
        r_ok = ret.dropna()
        yes, no = r_ok[b.reindex(r_ok.index) == 1], r_ok[b.reindex(r_ok.index) == 0]
        if len(yes) and len(no):
            spread.append(float(yes.mean() - no.mean()))
    ic_a, sp = np.array(ic), np.array(spread)
    return {"months": len(buy_share), "b90_share_mean": float(np.mean(buy_share)),
            "b90_share_max": float(np.max(buy_share)), "npr_coverage_mean": float(np.mean(npr_cov)),
            "npr_ic_months": int(len(ic_a)), "npr_ic_mean": float(ic_a.mean()),
            "npr_ic_t": float(ic_a.mean() / ic_a.std(ddof=1) * np.sqrt(len(ic_a))),
            "b90_spread_months": int(len(sp)), "b90_next_month_spread_mean": float(sp.mean()),
            "b90_spread_t": float(sp.mean() / sp.std(ddof=1) * np.sqrt(len(sp)))}


def decide(res: dict) -> dict:
    out = {}
    for acct in ACCOUNTS:
        base = res[acct]["B"]
        rows = {}
        for arm in ("N1", "N2"):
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
    build = json.loads(si.BUILD_FILE.read_text())
    h, A, C, V = bt.load()
    A, C, V = truncate(A, C, V, build["last_covered_day"])
    dgs10 = bt.macro()
    lk = si.InsiderLookup(si.load_table(), se.ticker_cik())
    bench = {b: A[b] for b in ("SPY", "QQQ")}
    print(f"prices {A.index.min().date()}..{A.index.max().date()} (insider data to {build['last_covered_day']})",
          flush=True)
    res: dict = {}
    try:
        for acct, cfg in ACCOUNTS.items():
            res[acct] = {}
            for arm in ARMS:
                bt.stock_scores = overlay(arm, lk)
                with fixed_exposure(cfg.get("exposure")):
                    nv, tr, lg, _ = bt.run(h, A, C, V, dgs10, start=START, cost_stock=COST, cost_etf=COST,
                                           name=f"{acct}_{arm}", **run_kwargs(cfg))
                out = summary(nv.nav, bench)
                out["stops"] = len(lg.attrs.get("stops", []))
                yrs = (nv.index[-1] - nv.index[0]).days / 365.25
                out["turnover_per_year"] = float((tr.w_to - tr.w_from).abs().sum() / 2 / yrs)
                res[acct][arm] = out
                nv.to_csv(bt.OUT / f"nav_insider_{acct}_{arm}.csv")
                lg.to_csv(bt.OUT / f"picks_insider_{acct}_{arm}.csv", index=False)
                f = out["full"]
                print(f"{acct:12s} {arm:2s} CAGR {f['cagr']:.2%} MDD {f['mdd']:.2%} Sharpe {f['sharpe']:.2f} | "
                      f"design {out['design_2020_2022']['cagr']:.2%} test {out['test_2023_2026']['cagr']:.2%} "
                      f"stops {out['stops']}", flush=True)
    finally:
        bt.stock_scores = ORIGINAL_SCORES
    diag = diagnostics(h, A, C, V, lk)
    decision = decide(res)
    fetch = json.loads((si.STORE / "insider_v1_fetch.json").read_text())
    for b in ("SPY", "QQQ"):
        nv = A[b][A.index >= START]
        res[b] = summary(nv / nv.iloc[0], bench)
    out = {"prereg": PREREG, "start": START, "end": str(A.index.max().date()), "cost_per_side": COST,
           "sec_fetch": fetch, "sec_build": build, "diagnostics": diag, "decision": decision, "metrics": res}
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    RESULT.write_text(json.dumps(out, indent=1, default=float) + "\n")
    print(json.dumps({"diagnostics": diag, "decision": decision}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
