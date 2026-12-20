"""Pre-registered ROA and share-issuance test (prereg/QUALITY_ISSUANCE_V1.md).

  python research/clean_v2/sec_quality.py fetch && python research/clean_v2/sec_quality.py build
  python research/clean_v2/run_quality.py

Arms per Paper account (main, concentrated, conc_x80): B (current rules), Q (drop candidates with
negative trailing-4-quarter ROA) and I (drop candidates whose basic weighted shares grew more than
5% year over year). Writes aggregate metrics and the pre-registered decision to
results/quality_issuance_v1.json. NAV and pick files derive from licensed prices and stay in the
private output folder.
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
import sec_quality as sq  # noqa: E402
from paper import ACCOUNTS  # noqa: E402  (the running Paper accounts, single source)
from run_exposure import HALVES, fixed_exposure, summary  # noqa: E402

PREREG = "research/clean_v2/prereg/QUALITY_ISSUANCE_V1.md"
START = "2019-12-31"
COST = 0.0025                     # per side, stocks and ETFs (BIL included), as in the Paper
ARMS = ("B", "Q", "I")
ISSUANCE_CUT = float(np.log(1.05))
RESULT = HERE / "results" / "quality_issuance_v1.json"

ORIGINAL_SCORES = bt.stock_scores


def excluded(arm: str, roa: pd.Series, iss: pd.Series) -> pd.Series:
    """True for candidates the arm drops; a missing value never drops a name."""
    if arm == "Q":
        return roa < 0
    if arm == "I":
        return iss > ISSUANCE_CUT
    raise ValueError(arm)


def overlay(arm: str, roa_lk: sq.PitLookup, iss_lk: sq.PitLookup):
    """bt.stock_scores with the arm's exclusion applied to the ranked candidates."""
    def scores(A, C, V, members, t):
        sc = ORIGINAL_SCORES(A, C, V, members, t)
        if arm == "B" or not len(sc):
            return sc
        roa = roa_lk.at(t, sc.index).reindex(sc.index)
        iss = iss_lk.at(t, sc.index).reindex(sc.index)
        return sc[~excluded(arm, roa, iss)]          # order of the kept names is unchanged
    return scores


def run_kwargs(acct: dict) -> dict:
    return {k: acct[k] for k in ("n", "keep", "stop", "sector_cap")}


def diagnostics(h, A, C, V, roa_lk, iss_lk) -> dict:
    """Coverage, exclusion share and monthly rank IC vs next-month return (no decision weight)."""
    days = A.index[A.index >= START]
    ends = sorted(pd.Series(days, index=days).groupby([days.year, days.month]).max())
    Af = A.ffill()
    acc = {k: {"cov": [], "excl": [], "ic": []} for k in ("roa", "issuance")}
    for d, d2 in zip(ends[:-1], ends[1:]):
        members, _ = bt.membership_at(h, d)
        sc = ORIGINAL_SCORES(A, C, V, members, d)
        if not len(sc):
            continue
        vals = {"roa": roa_lk.at(d, sc.index), "issuance": iss_lk.at(d, sc.index)}
        drop = {"roa": vals["roa"] < 0, "issuance": vals["issuance"] > ISSUANCE_CUT}
        ret = Af.loc[d2, sc.index] / Af.loc[d, sc.index] - 1
        for k, s in vals.items():
            acc[k]["cov"].append(float(s.notna().mean()))
            acc[k]["excl"].append(float(drop[k].mean()))
            both = pd.DataFrame({"s": s, "r": ret}).dropna()
            if len(both) >= 30:
                acc[k]["ic"].append(float(both.s.rank().corr(both.r.rank())))
    out = {}
    for k, a in acc.items():
        ic = np.array(a["ic"])
        out[k] = {"months": len(a["cov"]), "coverage_mean": float(np.mean(a["cov"])),
                  "coverage_min": float(np.min(a["cov"])), "excluded_share_mean": float(np.mean(a["excl"])),
                  "excluded_share_max": float(np.max(a["excl"])), "ic_months": int(len(ic)),
                  "ic_mean": float(ic.mean()), "ic_t": float(ic.mean() / ic.std(ddof=1) * np.sqrt(len(ic))),
                  "ic_positive_share": float((ic > 0).mean())}
    return out


def decide(res: dict) -> dict:
    out = {}
    for acct in ACCOUNTS:
        base = res[acct]["B"]
        rows = {}
        for arm in ("Q", "I"):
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
    tmap = se.ticker_cik()
    roa_lk = sq.PitLookup(sq.load_table(sq.ROA_FILE), tmap)
    iss_lk = sq.PitLookup(sq.load_table(sq.ISS_FILE), tmap)
    bench = {b: A[b] for b in ("SPY", "QQQ")}
    print(f"prices {A.index.min().date()}..{A.index.max().date()}", flush=True)
    res: dict = {}
    try:
        for acct, cfg in ACCOUNTS.items():
            res[acct] = {}
            for arm in ARMS:
                bt.stock_scores = overlay(arm, roa_lk, iss_lk)
                with fixed_exposure(cfg.get("exposure")):
                    nv, tr, lg, _ = bt.run(h, A, C, V, dgs10, start=START, cost_stock=COST, cost_etf=COST,
                                           name=f"{acct}_{arm}", **run_kwargs(cfg))
                out = summary(nv.nav, bench)
                out["stops"] = len(lg.attrs.get("stops", []))
                yrs = (nv.index[-1] - nv.index[0]).days / 365.25
                out["turnover_per_year"] = float((tr.w_to - tr.w_from).abs().sum() / 2 / yrs)
                res[acct][arm] = out
                nv.to_csv(bt.OUT / f"nav_quality_{acct}_{arm}.csv")
                lg.to_csv(bt.OUT / f"picks_quality_{acct}_{arm}.csv", index=False)
                f = out["full"]
                print(f"{acct:12s} {arm} CAGR {f['cagr']:.2%} MDD {f['mdd']:.2%} Sharpe {f['sharpe']:.2f} | "
                      f"design {out['design_2020_2022']['cagr']:.2%} test {out['test_2023_2026']['cagr']:.2%} "
                      f"stops {out['stops']}", flush=True)
    finally:
        bt.stock_scores = ORIGINAL_SCORES
    diag = diagnostics(h, A, C, V, roa_lk, iss_lk)
    decision = decide(res)
    build = json.loads(sq.BUILD_FILE.read_text())
    fetch = json.loads((se.STORE / "quality_issuance_v1_fetch.json").read_text())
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
