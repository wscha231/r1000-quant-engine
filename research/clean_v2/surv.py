import sys, numpy as np, pandas as pd
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent)); import bt
h, A, C, V = bt.load()
qs = sorted(h.as_of_date.unique()); rows = []
for a, b in zip(qs[:-1], qs[1:]):
    x = h[h.as_of_date == a].groupby("ticker").pct.sum()
    da, db = A.index[A.index <= a][-1], A.index[A.index <= b][-1]
    px = A.loc[[da, db], [t for t in x.index if t in A.columns]]
    r = (px.iloc[1] / px.iloc[0] - 1).dropna()
    w = x.reindex(r.index); cov_r = (w * r).sum() / w.sum()
    iwb = A.loc[db, "IWB"] / A.loc[da, "IWB"] - 1
    rows.append({"from": a, "to": b, "covered_return": cov_r, "iwb_return": iwb, "gap": iwb - cov_r, "weight_used": w.sum()})
d = pd.DataFrame(rows); print(d.round(4).to_string())
yrs = (pd.Timestamp(qs[-1]) - pd.Timestamp(qs[0])).days / 365.25
cg = (1 + d.covered_return).prod() ** (1 / yrs) - 1; ig = (1 + d.iwb_return).prod() ** (1 / yrs) - 1
print(f"covered-universe CAGR {cg:.2%}  IWB CAGR {ig:.2%}  annual gap (IWB - covered) {ig - cg:+.2%}")
d.to_csv(bt.OUT / "survivorship_check.csv", index=False)
