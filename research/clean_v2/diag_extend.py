"""Diagnostics for the 2016-2019 out-of-sample result (not a test: no rule is chosen from these).

  R1000_PRIVATE_DATA_DIR=<store> CLEAN_V2_OUT=<private out> EXT2016_S2=<S2 folder> \\
      python research/clean_v2/diag_extend.py

Answers "is the data gap or the strategy the cause" with three views:
  1. Gap to SPY split into survivorship/identity, weighting, selection and cost, for 2016-2019 and
     2019-2026 (same price folder, same code).
  2. Per calendar year: rank IC of the momentum score against next-month return, and the next-month
     excess of the top 20 / top 8 over all candidates, with their size and volatility relative to
     the candidates.
  3. Unpriced names: quarterly momentum from IWB value / shares for every listed security (priced
     or not), so names without a price file are compared with priced ones on the same footing.
Writes aggregate numbers only to results/extend_2016_diag_v1.json.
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
import ext2016 as ex  # noqa: E402
from paper import ACCOUNTS  # noqa: E402
from run_exposure import fixed_exposure  # noqa: E402
from run_extend import COST, OOS_END, START, pcw, run_kwargs, window  # noqa: E402

PERIODS = {"oos_2016_2019": (START, OOS_END), "insample_2019_2026": (OOS_END, "2026-12-18")}
RESULT = HERE / "results" / "extend_2016_diag_v1.json"
SPLITS = (2.0, 3.0, 4.0, 5.0, 1.5, 0.5, 1 / 3, 0.25, 0.2, 2 / 3)


def cagr(nav: pd.Series) -> float:
    yrs = (nav.index[-1] - nav.index[0]).days / 365.25
    return float((nav.iloc[-1] / nav.iloc[0]) ** (1 / yrs) - 1)


def cut(A, C, V, P, end):
    keep = A.index <= end
    bt.AS_TRADED = P.loc[keep]
    return A.loc[keep], C.loc[keep], V.loc[keep]


# ---------------------------------------------------------------- 1. gap decomposition
def decomposition(h, A, C, V, P, dgs10) -> dict:
    out = {}
    for name, (a, b) in PERIODS.items():
        Ac, Cc, Vc = cut(A, C, V, P, b)
        row = {"SPY": cagr(window(Ac["SPY"].dropna(), a, b)), "IWB": cagr(window(Ac["IWB"].dropna(), a, b)),
               "PCW": cagr(pcw(h, Ac, a, b))}
        for cost, tag in ((0.0, "gross"), (COST, "net")):
            nv, _, _, _ = bt.run(h, Ac, Cc, Vc, dgs10, start=a, cost_stock=cost, cost_etf=cost,
                                 n=5000, keep=5000, name="pew")
            row[f"PEW_{tag}"] = cagr(window(nv.nav, a, b))
        for acct, cfg in ACCOUNTS.items():
            for cost, tag in ((0.0, "gross"), (COST, "net")):
                with fixed_exposure(cfg.get("exposure")):
                    nv, tr, _, _ = bt.run(h, Ac, Cc, Vc, dgs10, start=a, cost_stock=cost, cost_etf=cost,
                                          name=acct, **run_kwargs(cfg))
                row[f"{acct}_{tag}"] = cagr(window(nv.nav, a, b))
            if acct == "main":      # the same picks without the trailing stop
                nv, _, _, _ = bt.run(h, Ac, Cc, Vc, dgs10, start=a, cost_stock=0.0, cost_etf=0.0,
                                     name="main_nostop", **{**run_kwargs(cfg), "stop": None})
                row["main_nostop_gross"] = cagr(window(nv.nav, a, b))
        parts = {}
        for acct in ACCOUNTS:
            parts[acct] = {
                "gap_to_spy": row[f"{acct}_net"] - row["SPY"],
                "survivorship_identity (PCW-IWB)": row["PCW"] - row["IWB"],
                "index_vs_spy (IWB-SPY)": row["IWB"] - row["SPY"],
                "weighting (PEW_gross-PCW)": row["PEW_gross"] - row["PCW"],
                "selection_stops_exposure (gross-PEW_gross)": row[f"{acct}_gross"] - row["PEW_gross"],
                "cost (net-gross)": row[f"{acct}_net"] - row[f"{acct}_gross"],
            }
        parts["main"]["of_which_stop (stop-nostop, gross)"] = row["main_gross"] - row["main_nostop_gross"]
        out[name] = {"cagr": row, "parts": parts}
        print(name, {k: f"{v:.2%}" for k, v in row.items()}, flush=True)
    bt.AS_TRADED = P
    return out


# ---------------------------------------------------------------- 2. signal by year
def signal_by_year(h, A, C, V) -> dict:
    days = A.index[A.index >= START]
    ends = sorted(pd.Series(days, index=days).groupby([days.year, days.month]).max())
    Af = A.ffill()
    vol = A.pct_change(fill_method=None).rolling(63).std()
    rows = []
    for t, t2 in zip(ends[:-1], ends[1:]):
        members, pct = bt.membership_at(h, t)
        sc = bt.stock_scores(A, C, V, members, t)
        if len(sc) < 50:
            continue
        r = (Af.loc[t2, sc.index] / Af.loc[t, sc.index] - 1).dropna()
        s = sc.reindex(r.index)
        size = pct.reindex(r.index).rank(pct=True)
        vv = vol.loc[t, r.index]
        rec = {"t": t, "year": t.year, "ic": s.rank().corr(r.rank()), "all": r.mean()}
        for k in (20, 8):
            top = [x for x in sc.index[:k] if x in r.index]
            rec[f"top{k}"] = r[top].mean()
            rec[f"top{k}_size_pct"] = size[top].median()
            rec[f"top{k}_vol_ratio"] = vv[top].mean() / vv.mean()
        rows.append(rec)
    d = pd.DataFrame(rows)
    d["ex20"], d["ex8"] = d["top20"] - d["all"], d["top8"] - d["all"]
    out = {}
    for y, g in d.groupby("year"):
        out[str(y)] = {"months": len(g), "ic_mean": float(g.ic.mean()),
                       "top20_minus_all_per_month": float(g.ex20.mean()),
                       "top8_minus_all_per_month": float(g.ex8.mean()),
                       "top20_hit_rate": float((g.ex20 > 0).mean()),
                       "top20_size_pct_median": float(g.top20_size_pct.median()),
                       "top20_vol_ratio": float(g.top20_vol_ratio.mean())}
    for name, (a, b) in PERIODS.items():
        g = d[(d.t >= a) & (d.t < b)]
        t_ic = g.ic.mean() / (g.ic.std() / np.sqrt(len(g)))
        t_ex = g.ex20.mean() / (g.ex20.std() / np.sqrt(len(g)))
        out[name] = {"months": len(g), "ic_mean": float(g.ic.mean()), "ic_t": float(t_ic),
                     "top20_minus_all_per_month": float(g.ex20.mean()), "top20_t": float(t_ex),
                     "top8_minus_all_per_month": float(g.ex8.mean()),
                     "top20_size_pct_median": float(g.top20_size_pct.median()),
                     "top20_vol_ratio": float(g.top20_vol_ratio.mean())}
    return out


# ---------------------------------------------------------------- 3. unpriced names
def split_factor(share_ratio: float, flow: float) -> float:
    """IWB share count change beyond the fund's own flow, snapped to a common split ratio (else 1)."""
    if not np.isfinite(share_ratio) or flow <= 0:
        return 1.0
    s = share_ratio / flow
    for k in SPLITS:
        if abs(s / k - 1) < 0.04:
            return k
    return 1.0


def unpriced_names() -> dict:
    j = ex.holdings()
    m = pd.read_csv(ex.MAP_FILE, dtype=str)
    priced = set(m.loc[m["status"] == "verified", "cusip"])
    j = j[j["keep"]].copy()
    j["px"] = j["value"] / j["shares_n"]
    j = j.drop_duplicates(["asof", "cusip"])
    P = j.pivot(index="asof", columns="cusip", values="px").sort_index()
    S = j.pivot(index="asof", columns="cusip", values="shares_n").reindex(P.index)
    Wt = j.pivot(index="asof", columns="cusip", values="pct").reindex(P.index)
    qs = list(P.index)
    adj = pd.DataFrame(np.nan, index=qs[1:], columns=P.columns)      # split-adjusted price ratios
    for a, b in zip(qs[:-1], qs[1:]):
        sr = S.loc[b] / S.loc[a]
        flow = float(sr.median())
        k = sr.apply(lambda x: split_factor(x, flow))
        adj.loc[b] = P.loc[b] / P.loc[a] * k
    rows, top_rets = [], {"priced": [], "unpriced": [], "all": []}
    for i in range(4, len(qs) - 1):
        q, q1 = qs[i], qs[i + 1]
        mom = adj.loc[qs[i - 3]:q].prod(min_count=4)          # four quarters ending at q
        mom = mom[adj.loc[qs[i - 3]:q].notna().all()]
        nxt = adj.loc[q1].reindex(mom.index)
        top = mom.sort_values(ascending=False).index[: max(1, len(mom) // 10)]
        tp = [c for c in top if c in priced]
        tu = [c for c in top if c not in priced]
        gone = int(nxt[tu].isna().sum())
        rows.append({"q": q, "ranked": len(mom), "top": len(top), "top_unpriced": len(tu),
                     "top_unpriced_weight_pct_of_top": float(Wt.loc[q, tu].sum() / Wt.loc[q, top].sum() * 100),
                     "unpriced_gone_next_quarter": gone,
                     "next_q_top_priced": float(nxt[tp].mean() - 1),
                     "next_q_top_unpriced": float(nxt[tu].mean() - 1) if len(tu) - gone else np.nan,
                     "next_q_top_all": float(nxt[top].mean() - 1),
                     "next_q_all_ranked": float(nxt.mean() - 1)})
    d = pd.DataFrame(rows)
    return {"quarters": [str(x) for x in d.q],
            "top_decile_unpriced_share_mean": float((d.top_unpriced / d.top).mean()),
            "top_decile_unpriced_weight_share_mean_pct": float(d.top_unpriced_weight_pct_of_top.mean()),
            "unpriced_top_names_gone_next_quarter": int(d.unpriced_gone_next_quarter.sum()),
            "unpriced_top_names_total": int(d.top_unpriced.sum()),
            "mean_next_quarter": {"top_priced": float(d.next_q_top_priced.mean()),
                                  "top_unpriced_still_listed": float(d.next_q_top_unpriced.mean()),
                                  "top_all_still_listed": float(d.next_q_top_all.mean()),
                                  "all_ranked_still_listed": float(d.next_q_all_ranked.mean())},
            "by_quarter": d.drop(columns=["q"]).round(4).to_dict("records")}


def main() -> int:
    h, A, C, V = ex.load()
    P = bt.AS_TRADED
    dgs10 = bt.macro()
    bt.sectors = ex.sector_map
    print("unpriced names ...", flush=True)
    un = unpriced_names()
    print(json.dumps({k: v for k, v in un.items() if k != "by_quarter"}, indent=1), flush=True)
    print("signal by year ...", flush=True)
    sig = signal_by_year(h, A, C, V)
    for k in ("oos_2016_2019", "insample_2019_2026"):
        print(k, {x: round(y, 4) for x, y in sig[k].items()}, flush=True)
    print("decomposition ...", flush=True)
    dec = decomposition(h, A, C, V, P, dgs10)
    out = {"note": "diagnostics, not a test; no rule is chosen from these numbers",
           "periods": PERIODS, "cost_per_side": COST,
           "decomposition": dec, "signal_by_year": sig, "unpriced_names": un}
    RESULT.write_text(json.dumps(out, indent=1, default=float) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
