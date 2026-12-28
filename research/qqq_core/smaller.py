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
# stocks held, sold outside this place, equal money, largest first purchase as a share of the account; the first is the one judged
SHAPES = {"40": (40, 160, 0.0, 0.0375), "20": (20, 80, 0.0, 0.075), "10": (10, 40, 0.0, 0.15)}
BANDS = {"501-1000": (500, 1000), "1001-1500": (1000, 1500), "1501-2000": (1500, 2000)}
SKILL_T, EXTRA, LUCK = 3.0, 0.01, 200
RESULT = HERE / "results" / "smaller_v1.json"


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


def equal(d: dict, chosen: np.ndarray) -> pd.Series:
    return pd.Series(e.by_size(d, chosen, 0.0), d["months"])


def skill(main: pd.Series, late: pd.Series, harsh: pd.Series, peers: pd.Series) -> dict:
    """After cost, against all candidates in equal money without cost."""
    gap = [x - peers.reindex(x.index) for x in (main, late, harsh)]
    a, b = gap[0][gap[0].index < MIDDLE], gap[0][gap[0].index >= MIDDLE]
    return {k: bool(v) for k, v in {"t": gap[0].mean() / gap[0].std() * len(gap[0]) ** 0.5 >= SKILL_T, "both_halves": min(a.mean(), b.mean()) > 0,
                                    "one_month_late": gap[1].mean() > 0, "worse_endings": gap[2].mean() > 0}.items()}


def fade(d: dict, s: np.ndarray, start: str, stop: str, names: int = 40) -> dict:
    """Mean monthly return of the best 40 beyond all candidates, 1 to 12 months after the signal, before cost, percent."""
    place, out = pd.Series(s).groupby(d["m"]).rank(ascending=False, method="first").to_numpy(), {}
    for lag in (1, 2, 3, 6, 12):
        gap = []
        for t in range(d["months"].index(start) - 1, d["months"].index(stop) - lag + 1):
            k = np.arange(d["first"][t], d["first"][t + 1])
            k = k[np.isfinite(s[k])]
            r = d["R"][t + lag, d["p"][k]]
            gap.append(np.nanmean(r[place[k] <= names]) - np.nanmean(r))
        out[str(lag)] = round(100 * float(np.mean(gap)), 2)
    return out


def dev() -> None:
    d = load(DEV[1])
    s, few = scores(d, DEV[0]), smaller(d)
    np.save(e.folder() / "smaller_dev_scores.npy", s)
    peers, nasdaq = equal(d, few), pd.read_csv(e.folder() / "nasdaq.csv", index_col=0).ret
    for n, shape in SHAPES.items():
        a, turn = e.account(d, s, few, DEV[0], shape, fee=fee)
        late, harsh = e.account(d, s, few, DEV[0], shape, late=1, fee=fee)[0], e.account(d, s, few, DEV[0], shape, returns="hard", fee=fee)[0]
        print(n, "peers", compare(a, peers), "nasdaq", compare(a, nasdaq))
        print("  turnover", round(turn, 2), "late", round(100 * growth(late), 2), "worse endings", round(100 * growth(harsh), 2), skill(a, late, harsh, peers))


def run() -> None:
    if RESULT.exists():
        sys.exit("already run")
    d = load("2025-12")
    qqq, sp500 = (pd.read_csv(e.folder() / f, index_col=0).ret for f in ("qqq.csv", "sp500.csv"))
    s, few = scores(d, FIRST), smaller(d)
    np.save(e.folder() / "smaller_scores.npy", s)
    spans = {"full": (FIRST, LAST), "first_half": (FIRST, "2010-06"), "second_half": (MIDDLE, LAST), "since_2007": ("2007-01", LAST), "since_2016": ("2016-01", LAST)}
    peers, out, nav = equal(d, few), {}, {}
    for n, shape in SHAPES.items():
        main, turn = e.account(d, s, few, FIRST, shape, fee=fee)
        late, harsh = e.account(d, s, few, FIRST, shape, late=1, fee=fee)[0], e.account(d, s, few, FIRST, shape, returns="hard", fee=fee)[0]
        if not (main.index[0], main.index[-1], len(main)) == (FIRST, LAST, 371) or pd.concat([qqq, peers], axis=1).reindex(main.index).isna().any().any():
            sys.exit("BLOCKED: months missing")
        r = {"skill": skill(main, late, harsh, peers), "beats_qqq": e.beats(main, late, harsh, qqq), "turnover_a_year": round(turn, 2)}
        for name, b in (("candidates", peers), ("qqq", qqq), ("sp500", sp500)):
            r["vs_" + name] = {k: compare(main.loc[a:z], b) for k, (a, z) in spans.items()}
        r["one_month_late_vs_qqq"], r["worse_endings_vs_qqq"] = compare(late, qqq), compare(harsh, qqq)
        r["cagr_pct_by_later_cost"] = {str(c): round(100 * growth(e.account(d, s, few, FIRST, shape, fee=lambda m, c=c: 0.01 if m < "2001-04" else c)[0]), 2) for c in (0.0015, 0.005, 0.01)}
        year = pd.concat([main, qqq, peers], axis=1, keys=["stocks", "qqq", "candidates"]).dropna().groupby(lambda m: m[:4])
        r["years_pct"] = {k: [round(100 * float(v), 1) for v in (1 + x).prod() - 1] for k, x in year}
        out[n], nav[n] = r, main
    judged = out["40"]
    out["verdict"] = {"skill": all(judged["skill"].values()), "beats_qqq": all(judged["beats_qqq"].values())}
    rng, luck = np.random.default_rng(20261227), []
    for _ in range(LUCK):
        luck.append(100 * growth(e.account(d, np.where(few, rng.random(len(d["ids"]))[d["p"]], np.nan), few, FIRST, SHAPES["40"], fee=fee)[0]))
    out["random_picks_cagr_pct"] = {str(q): round(float(np.percentile(luck, q)), 2) for q in (5, 50, 95)}
    out["bands"] = {}
    for n, (lo, hi) in BANDS.items():
        k = (d["place"] > lo) & (d["place"] <= hi)
        a = e.account(d, s, k, FIRST, SHAPES["40"], fee=fee)[0]
        out["bands"][n] = {h: compare(a.loc[x:z], equal(d, k)) for h, (x, z) in spans.items()}
    out["fade_pct_a_month"] = {h: fade(d, s, *spans[h]) for h in ("first_half", "second_half")}
    out["input_sha256"] = {n: hashlib.sha256((e.folder() / n).read_bytes()).hexdigest() for n in ("smaller.parquet", "returns.parquet", "qqq.csv", "sp500.csv")}
    pd.DataFrame(nav).to_csv(e.folder() / "smaller_nav.csv")
    RESULT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    {"build": build, "dev": dev, "run": run}[sys.argv[1]]()
