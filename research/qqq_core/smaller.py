"""The learned picks among companies too small for large funds: places 501 to 2,000 by size. Rules: prereg/SMALLER_V1.md. RESEARCH ONLY.

  python research/qqq_core/smaller.py build     # private table from the stock-level file
  python research/qqq_core/smaller.py dev       # the rule on 1974-1994 only; nothing later is read
  python research/qqq_core/smaller.py run       # the registered test, 1995-01 to 2025-11, once

Private input: ELITE_DIR as in elite.py. The signals, the learners and the account are those of ELITE_V1.
"""
from __future__ import annotations

import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import elite as e  # noqa: E402
from leaders_long import compare, growth  # noqa: E402

FIRST, MIDDLE, LAST, DEV = e.FIRST, e.MIDDLE, e.LAST, e.DEV
LARGE, TAUGHT = 500, 2000       # taught on the 2,000 largest, bought below place 500
SHAPES = {10: (10, 20, 0.0, 0.15), 20: (20, 40, 0.0, 0.075), 40: (40, 80, 0.0, 0.0375)}


def fee(month: str) -> float:
    """One way. Spreads of smaller companies were wide until prices went decimal in 2001-04."""
    return 0.01 if month < "2001-04" else 0.003


def build() -> None:
    import pyarrow.parquet as pq
    f = e.folder()
    size = pd.read_parquet(f / "sizes.parquet")
    size.columns, size.index = size.columns.astype(int), size.index.astype(str)
    d = pq.read_table(f / "wide.parquet", columns=["permno", "yyyymm", "Mom12m"]).to_pandas()
    d["row"] = np.arange(len(d))
    d["month"] = (d.yyyymm // 100).astype(int).astype(str) + "-" + (d.yyyymm % 100).astype(int).astype(str).str.zfill(2)
    d = d[d.Mom12m.notna() & (d.month >= "1963-01")]
    i, j = size.index.get_indexer(d.month), size.columns.get_indexer(d.permno.astype(int))
    d["size"] = np.where((i >= 0) & (j >= 0), size.to_numpy()[i, j], np.nan)
    d = d[d["size"] > 0]
    d["place"] = d.groupby("month")["size"].rank(ascending=False, method="first").astype(int)
    d = d[d.place <= TAUGHT].sort_values(["month", "place"])
    out = [d[["month", "permno", "size", "place"]].astype({"permno": "int32", "place": "int16"}).reset_index(drop=True)]
    for k in range(0, len(e.SIGNALS), 8):
        part = pq.read_table(f / "wide.parquet", columns=e.SIGNALS[k:k + 8]).to_pandas().iloc[d.row.to_numpy()].astype("float32")
        out.append(e.as_ranks(part, d.month).reset_index(drop=True))
    x = pd.concat(out, axis=1)
    x.to_parquet(f / "smaller.parquet")
    print("rows", len(x), "months", x.month.min(), x.month.max())


def load(last: str) -> dict:
    """Nothing after `last` is kept, neither returns nor signals."""
    x = pd.read_parquet(e.folder() / "smaller.parquet", filters=[("month", "<=", last)])
    r = pd.read_parquet(e.folder() / "returns.parquet")
    r.columns, r.index = r.columns.astype(int), r.index.astype(str)
    return table(x, r.loc[:min(last, LAST)])


def table(x: pd.DataFrame, r: pd.DataFrame) -> dict:
    ids, months = np.sort(x.permno.unique()), sorted(x.month.unique())
    d = {"Z": x[[c for c in x if c in e.SIGNALS]].to_numpy("float32"), "m": np.searchsorted(months, x.month), "p": np.searchsorted(ids, x.permno),
         "size": x["size"].to_numpy(float), "place": x.place.to_numpy(), "months": months, "ids": ids}
    d["first"] = np.searchsorted(d["m"], np.arange(len(months) + 1))
    r = r.reindex(columns=ids)
    d["R"], d["hard"] = (pd.DataFrame(e.ends(r.to_numpy(), *a), r.index).reindex(months).to_numpy() for a in ((0.0, -0.5), (-0.3, -1.0)))
    return d


def smaller(d: dict) -> np.ndarray:
    return d["place"] > LARGE


def target(d: dict, h: int) -> np.ndarray:
    """Return of the next h months beyond companies of the same size group, in units of the month's spread, limited to 3."""
    R, T, y = d["R"], len(d["months"]), np.full(len(d["m"]), np.nan)
    for t in range(T - h):
        a, b = d["first"][t], d["first"][t + 1]
        v = R[t + 1:t + h + 1][:, d["p"][a:b]]
        if np.isfinite(v).any(1).all():
            y[a:b] = np.prod(1 + np.where(np.isfinite(v), v, np.nanmean(v, axis=1, keepdims=True)), axis=0) - 1
    y = pd.Series(y)
    y = y - y.groupby([d["m"], np.digitize(d["place"], [LARGE + 1, 1001])]).transform("mean")
    return (y / y.groupby(d["m"]).transform("std")).clip(-3, 3).to_numpy("float32")


def scores(d: dict, start: str) -> np.ndarray:
    """As in elite.py: taught every December on finished outcomes, mean percentile of the eight opinions among the smaller."""
    last = len(d["months"]) - 1
    first = [t for t, m in enumerate(d["months"]) if m[5:] == "12" and d["months"][min(t + 12, last)] >= start]
    e.SHARED.clear()
    e.SHARED.update({h: target(d, h) for h in e.HORIZONS} | {"d": d})
    few, s, n = smaller(d), np.zeros(len(d["m"])), np.zeros(len(d["m"]))
    with ProcessPoolExecutor(4, mp_context=get_context("fork")) as ex:
        for h, t, line, trees in ex.map(e._year, [(t, h) for t in first for h in e.HORIZONS]):
            now = (d["m"] >= t) & (d["m"] < t + 12)
            for v in (line, trees):
                s[now] += pd.Series(np.where(few[now], v, np.nan)).groupby(d["m"][now]).rank(pct=True).to_numpy()
                n[now] += 1
    return np.where(few & (n == 2 * len(e.HORIZONS)), s / np.maximum(n, 1), np.nan)


def dev() -> None:
    d = load(DEV[1])
    s, few = scores(d, DEV[0]), smaller(d)
    np.save(e.folder() / "smaller_dev_scores.npy", s)
    peers, large = (pd.Series(e.by_size(d, k, w), d["months"]) for k, w in ((few, 0.0), (~few, 1.0)))
    nasdaq = pd.read_csv(e.folder() / "nasdaq.csv", index_col=0).ret
    for n, shape in SHAPES.items():
        a, turn = e.account(d, s, few, DEV[0], shape, fee=fee)
        late, hard = e.account(d, s, few, DEV[0], shape, late=1, fee=fee)[0], e.account(d, s, few, DEV[0], shape, returns="hard", fee=fee)[0]
        print(n, "turnover", round(turn, 2), "late", round(100 * growth(late), 2), "worse endings", round(100 * growth(hard), 2))
        for name, b in (("peers", peers), ("largest 500", large), ("nasdaq", nasdaq)):
            print("   ", name, compare(a, b))
        a.to_csv(e.folder() / f"smaller_dev_{n}.csv")


if __name__ == "__main__":
    {"build": build, "dev": dev}[sys.argv[1]]()
