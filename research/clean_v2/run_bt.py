import json, sys
import numpy as np, pandas as pd
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
import bt

h, A, C, V = bt.load(); dgs10 = bt.macro()
print("prices", A.shape, A.index.min().date(), A.index.max().date(), flush=True)
VARIANTS = {
    # Main: 20 names, sell when rank > 40
    "main_base":      dict(n=20, keep=40),
    "main_stop":      dict(n=20, keep=40, stop=0.20),
    "main_score":     dict(n=20, keep=40, stop=0.20, regime="score"),
    "main_v1":        dict(n=20, keep=40, stop=0.20, regime="v1", vol_target=0.20),
    "main_fast":      dict(n=20, keep=40, stop=0.20, regime="fast"),
    "main_fast_vt":   dict(n=20, keep=40, stop=0.20, regime="fast", vol_target=0.20),
    # Concentrated: 8 names, sell when rank > 15
    "conc_base":      dict(n=8, keep=15),
    "conc_stop":      dict(n=8, keep=15, stop=0.15),
    "conc_score":     dict(n=8, keep=15, stop=0.15, regime="score"),
    "conc_v1":        dict(n=8, keep=15, stop=0.15, regime="v1", vol_target=0.28),
    "conc_fast":      dict(n=8, keep=15, stop=0.15, regime="fast"),
    "conc_fast_vt":   dict(n=8, keep=15, stop=0.15, regime="fast", vol_target=0.28),
    # robustness of the base engines (V1 section 6.7)
    "main_n15":       dict(n=15, keep=30),
    "main_n25":       dict(n=25, keep=50),
    "main_cost2x":    dict(n=20, keep=40, cost_stock=0.0020),
    "conc_n6":        dict(n=6, keep=12),
    "conc_n10":       dict(n=10, keep=20),
    "conc_cost2x":    dict(n=8, keep=15, cost_stock=0.0020),
    "main_scorew":    dict(n=20, keep=40, weight="score"),
    # V1 pre-registered sector caps (FF12 from SEC SIC): Main 30%, Concentrated 40%
    "main_sector":    dict(n=20, keep=40, sector_cap=0.30),
    "conc_sector":    dict(n=8, keep=15, sector_cap=0.40),
    "main_sector_stop": dict(n=20, keep=40, sector_cap=0.30, stop=0.20),
    "conc_sector_stop": dict(n=8, keep=15, sector_cap=0.40, stop=0.15),
    "conc10_sector":  dict(n=10, keep=20, sector_cap=0.40),
}
only = sys.argv[1:] or list(VARIANTS)
res = {}; navs = {}
start = "2019-12-31"
bench = {b: A[b] for b in ["SPY", "QQQ"]}
for name in only:
    nv, tr, lg, reg = bt.run(h, A, C, V, dgs10, name=name, start=start, **VARIANTS[name])
    navs[name] = nv.nav
    out = {"full": bt.metrics(nv.nav, bench)}
    for seg, (a, b) in {"design_2020_2022": ("2019-12-31", "2022-12-30"), "test_2023_2026": ("2022-12-30", "2026-12-31")}.items():
        out[seg] = bt.metrics(nv.nav[(nv.index >= a) & (nv.index <= b)], bench)
    yr = nv.nav.resample("YE").last(); yr = pd.concat([pd.Series([1.0], index=[nv.index[0]]), yr]).pct_change().dropna()
    out["yearly"] = {str(k.year): round(v, 4) for k, v in yr.items()}
    out["stops"] = len(lg.attrs.get("stops", []))
    sh = lg.attrs.get("stale_held", [])
    out["stale_held_days"] = len(sh)                       # held-name days valued at the last price
    out["stale_held_tickers"] = sorted({t for _, t in sh})
    out["valuation_status"] = "INCOMPLETE_STALE_MARKS" if sh else "OBSERVED_ON_RUN_GRID"
    out["breadth_missing_days"] = None if reg is None else int(reg.loc[nv.index, "breadth_raw"].isna().sum())
    out["deferred_trades"] = len(lg.attrs.get("deferred", []))   # trades that waited for a quote
    out["avg_exposure"] = float(nv.exposure.mean()); out["trades"] = int(len(tr))
    out["turnover_per_year"] = float(tr.assign(dw=(tr.w_to - tr.w_from).abs()).dw.sum() / 2 / ((nv.index[-1] - nv.index[0]).days / 365.25))
    res[name] = out
    nv.to_csv(bt.OUT / f"nav_{name}.csv"); tr.to_csv(bt.OUT / f"trades_{name}.csv", index=False); lg.to_csv(bt.OUT / f"picks_{name}.csv", index=False)
    if reg is not None: reg.to_csv(bt.OUT / "regime_table.csv")
    lg.attrs["final_w"].sort_values(ascending=False).to_csv(bt.OUT / f"final_weights_{name}.csv", header=["weight"])
    f = out["full"]
    print(f"{name:16s} CAGR {f['cagr']:.2%} MDD {f['mdd']:.2%} Sharpe {f['sharpe']:.2f} UpCapQQQ {f['up_capture_QQQ']:.2f} DnCapQQQ {f['down_capture_QQQ']:.2f} | "
          f"design {out['design_2020_2022']['cagr']:.2%} test {out['test_2023_2026']['cagr']:.2%} exp {out['avg_exposure']:.2f}", flush=True)
for b in ["SPY", "QQQ"]:
    nv = A[b][A.index >= start]; nv = nv / nv.iloc[0]
    out = {"full": bt.metrics(nv, bench)}
    for seg, (a, c) in {"design_2020_2022": ("2019-12-31", "2022-12-30"), "test_2023_2026": ("2022-12-30", "2026-12-31")}.items():
        out[seg] = bt.metrics(nv[(nv.index >= a) & (nv.index <= c)], bench)
    yr = nv.resample("YE").last(); yr = pd.concat([pd.Series([1.0], index=[nv.index[0]]), yr]).pct_change().dropna()
    out["yearly"] = {str(k.year): round(v, 4) for k, v in yr.items()}
    res[b] = out
    print(f"{b:16s} CAGR {out['full']['cagr']:.2%} MDD {out['full']['mdd']:.2%} Sharpe {out['full']['sharpe']:.2f} | design {out['design_2020_2022']['cagr']:.2%} test {out['test_2023_2026']['cagr']:.2%}")
json.dump(res, open(bt.OUT / ("metrics_" + "_".join(only)[:60] + ".json" if sys.argv[1:] else "metrics_all.json"), "w"), indent=1, default=float)
