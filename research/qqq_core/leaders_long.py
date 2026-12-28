"""Leaders picked from the 500 largest US stocks, 1995-2025. Rules: prereg/LEADERS_LONG_V1.md. RESEARCH ONLY.

  python research/qqq_core/leaders_long.py build    # private panel from the stock-level file
  python research/qqq_core/leaders_long.py check    # rebuilt returns against the market; the rule on 1970-1994 only
  python research/qqq_core/leaders_long.py run      # the registered test, once

Private input: LEADERS_LONG_DIR with wide.parquet (Open Source Asset Pricing, October 2026, signed_predictors_dl_wide,
CC BY 4.0), ff3.csv (French monthly factors) and qqq.csv (month, ret: Nasdaq-100 to 1999-03, QQQ with dividends after).
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

FIRST, MIDDLE, LAST, DEV = "1995-01", "2010-07", "2025-11", ("1970-02", "1994-12")
TOP, NAMES, KEEP, LARGEST = 500, 25, 75, 1.5
SCORE, VALUE = ["Mom12m", "IntMom", "GP"], ["BM", "AM", "EP", "SP"]
SKILL_T, EXTRA = 2.0, 0.01
RESULT = Path(__file__).resolve().parent / "results" / "leaders_long_v1.json"


def label(t: int) -> str:
    return f"{t // 12}-{t % 12 + 1:02d}"


def monthly_returns(season: np.ndarray, five: np.ndarray, listed: np.ndarray) -> np.ndarray:
    """Return of month t: the "same month last year" value shown in month t+11, else from the five-month return shown in t+1."""
    r = np.full(season.shape, np.nan)
    r[:-11] = season[11:]
    for t in range(4, len(r) - 1):
        v = (1 + five[t + 1]) / np.prod(1 + r[t - 4:t], axis=0) - 1
        k = np.isnan(r[t]) & np.isfinite(v) & listed[t]
        r[t, k] = v[k]
    r[~listed] = np.nan
    return r


def company_size(dollar_lag2: np.ndarray, turnover: np.ndarray) -> np.ndarray:
    """Market value: mean dollar volume of twelve months (nine needed) over the same volume scaled by market value."""
    v = np.full(dollar_lag2.shape, np.nan)
    v[:-2] = dollar_lag2[2:]
    return pd.DataFrame(v).rolling(12, min_periods=9).mean().to_numpy() / turnover


def last_months(r: pd.DataFrame, flat: float = 0.0, fallen: float = -0.5) -> pd.DataFrame:
    """The month after the last known return: `fallen` if the stock had halved in six months, otherwise `flat`."""
    a = r.to_numpy().copy()
    known = np.isfinite(a)
    last = np.where(known.any(0), len(a) - 1 - known[::-1].argmax(0), -1)
    grow = np.nancumsum(np.log1p(np.nan_to_num(a).clip(-0.9999)), axis=0)
    for j, t in enumerate(last):
        if 0 <= t < len(a) - 1:
            a[t + 1, j] = fallen if t >= 6 and grow[t, j] - grow[t - 6, j] < np.log(0.5) else flat
    return pd.DataFrame(a, r.index, r.columns)


def growth_half(x: pd.DataFrame) -> pd.DataFrame:
    """The more expensive half of the 500 by the mean rank of four value measures (high = cheap)."""
    v = x.groupby("month")[VALUE].rank(pct=True).mean(axis=1)
    return x[(v.groupby(x.month).rank(pct=True) <= 0.5).to_numpy()].reset_index(drop=True)


def score(g: pd.DataFrame) -> pd.Series:
    return g.groupby("month")[SCORE].rank(pct=True).fillna(0.5).sum(axis=1)


def cost(month: str) -> float:
    return 0.005 if month < "2001-04" else 0.0025


def account(g: pd.DataFrame, s: pd.Series, r: pd.DataFrame, start: str, late: int = 0) -> tuple[pd.Series, float, pd.Series]:
    """Signal at a month end, held from the next month. A stock is sold only outside the best 75; money shared among new ones."""
    a, col = r.to_numpy(), {c: k for k, c in enumerate(r.columns)}
    row = {m: k for k, m in enumerate(r.index)}
    order = {m: k.sort_values(["s", "permno"], ascending=[False, True]).permno.to_numpy()[:KEEP]
             for m, k in g.assign(s=s.to_numpy()).groupby("month") if m >= start}
    months, held, out, count, traded = sorted(order), {}, {}, {}, 0.0
    for k in range(late, len(months)):
        i, best = row[months[k]], order[months[k - late]]
        if i + 1 >= len(a):
            break
        total = sum(held.values()) if held else 1.0
        now = {p: v for p, v in held.items() if p in set(best) and np.isfinite(a[i, col[p]])}
        new = [p for p in best if p not in now and np.isfinite(a[i, col[p]])][:NAMES - len(now)]
        cash = total - sum(now.values())
        if new:
            now.update(dict.fromkeys(new, min(cash / len(new), LARGEST * total / NAMES)))
        rest, inside = total - sum(now.values()), sum(now.values())
        paid = cost(months[k]) * (cash * (2 if held else 1))
        now = {p: v * (1 + rest / inside) * (1 - paid / total) for p, v in now.items()}
        held = {p: v * (1 + np.nan_to_num(a[i + 1, col[p]])) for p, v in now.items()}
        out[r.index[i + 1]], count[r.index[i + 1]] = sum(held.values()) / total - 1, len(held)
        traded += cash / total
    return pd.Series(out), 12 * traded / len(out), pd.Series(count)


def by_size(x: pd.DataFrame, r: pd.DataFrame) -> pd.Series:
    """Return of the next month weighted by market value."""
    i, j = r.index.get_indexer(x.month), r.columns.get_indexer(x.permno)
    ok = i + 1 < len(r)
    w = x["size"].to_numpy()[ok]
    d = pd.DataFrame({"month": r.index[i[ok] + 1], "w": w, "p": w * np.nan_to_num(r.to_numpy()[i[ok] + 1, j[ok]])}).groupby("month").sum()
    return d.p / d.w


def growth(r: pd.Series) -> float:
    return float((1 + r).prod() ** (12 / len(r)) - 1)


def deepest(r: pd.Series) -> float:
    w = np.concatenate([[1.0], (1 + r).cumprod()])
    return float((w / np.maximum.accumulate(w) - 1).min())


def compare(r: pd.Series, b: pd.Series) -> dict:
    z = pd.concat([r, b], axis=1, keys=["r", "b"]).dropna()
    d = z.r - z.b
    return {"months": len(z), "cagr_pct": round(100 * growth(z.r), 2), "other_cagr_pct": round(100 * growth(z.b), 2),
            "t": round(float(d.mean() / d.std() * len(d) ** 0.5), 2), "deviation_pct": round(100 * float(d.std()) * 12 ** 0.5, 1),
            "drawdown_pct": round(100 * deepest(z.r), 1), "other_drawdown_pct": round(100 * deepest(z.b), 1)}


def judge(r: pd.Series, late: pd.Series, harsh: pd.Series, growth_stocks: pd.Series, qqq: pd.Series) -> dict:
    full = r.index
    a, b = full[full < MIDDLE], full[full >= MIDDLE]
    d = (r - growth_stocks.reindex(full))
    gap = lambda s, m: growth(s.reindex(m)) - growth(qqq.reindex(m))  # noqa: E731
    skill = {"t": d.mean() / d.std() * len(d) ** 0.5 >= SKILL_T, "both_halves": min(d[a].mean(), d[b].mean()) > 0}
    beats = {"full": gap(r, full) >= EXTRA, "both_halves": min(gap(r, a), gap(r, b)) >= 0,
             "one_month_late": gap(late, late.index) >= 0, "worse_endings": gap(harsh, full) >= 0}
    skill, beats = ({k: bool(v) for k, v in q.items()} for q in (skill, beats))
    return {"picks_better_growth_stocks": all(skill.values()), "beats_qqq": all(beats.values()), "gates": {"skill": skill, "qqq": beats}}


def folder() -> Path:
    return Path(os.environ["LEADERS_LONG_DIR"])


def build() -> None:
    names = list(dict.fromkeys(["permno", "yyyymm", "MomSeasonShort", "Mom6m", "DolVol", "VolMkt"] + SCORE + VALUE))
    d = pd.read_parquet(folder() / "wide.parquet", columns=names).astype("float64")
    d["t"] = (d.yyyymm // 100 * 12 + d.yyyymm % 100 - 1).astype(int)
    d["permno"] = d.permno.astype(int)
    span = range(d.t.min(), d.t.max() + 1)
    wide = lambda c: d.pivot(index="t", columns="permno", values=c).reindex(span)  # noqa: E731
    season = wide("MomSeasonShort")
    index = pd.Index([label(t) for t in span], name="month")
    r = pd.DataFrame(monthly_returns(season.to_numpy(), wide("Mom6m").to_numpy(), wide("yyyymm").notna().to_numpy()), index, season.columns)
    size = pd.DataFrame(company_size(np.exp(-wide("DolVol").to_numpy()), -wide("VolMkt").to_numpy()), index, season.columns)
    s = size.loc["1963-01":].stack().rename("size").reset_index()
    d["month"] = d.t.map(label)
    x = d.dropna(subset=["Mom12m"])[["month", "permno"] + SCORE + VALUE].merge(s, on=["month", "permno"])
    x = x[x.groupby("month")["size"].rank(ascending=False) <= TOP].sort_values(["month", "permno"])
    x.to_parquet(folder() / "panel.parquet", index=False)
    r.columns = r.columns.astype(str)
    r.loc["1962-01":].astype("float64").to_parquet(folder() / "returns.parquet")
    size.columns = size.columns.astype(str)
    size.loc["1962-01":].to_parquet(folder() / "sizes.parquet")
    print("rows", len(x), "months", x.month.min(), x.month.max(), "returns to", r.dropna(how="all").index[-1])


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    r = pd.read_parquet(folder() / "returns.parquet")
    r.columns = r.columns.astype(int)
    return pd.read_parquet(folder() / "panel.parquet"), r.loc[:LAST]


def check() -> None:
    x, r = load()
    size = pd.read_parquet(folder() / "sizes.parquet")
    ff = pd.read_csv(folder() / "ff3.csv", index_col=0)
    w = size.shift(1).reindex(r.index).to_numpy()
    ok = np.isfinite(w) & np.isfinite(r.to_numpy())
    mine = pd.Series(np.where(ok, w * np.nan_to_num(r.to_numpy()), 0).sum(1) / np.where(ok, w, 0).sum(1), r.index)
    for a, b in (("1963-02", "1994-12"), (FIRST, "2009-12"), ("2010-01", LAST)):
        z = pd.concat([mine, ff.mkt + ff.rf], axis=1).loc[a:b].dropna()
        print(a, b, "months", len(z), "correlation", round(z.corr().iloc[0, 1], 4), "yearly gap", round(1200 * float((z[0] - z[1]).mean()), 2))
    n = x.groupby("month").size()
    print("stocks a month", n.min(), n.max(), "filled", x[SCORE + VALUE].notna().mean().round(3).to_dict())
    known = last_months(r.loc[:DEV[1]])
    x = x[x.month <= DEV[1]]
    g = growth_half(x)
    a, turn, _ = account(g, score(g), known, "1970-01")
    print("1970-1994", compare(a, by_size(g, known)), "turnover", round(turn, 2))


def run() -> None:
    if RESULT.exists():
        sys.exit("already run")
    x, r = load()
    start = label(int(FIRST[:4]) * 12 + int(FIRST[5:]) - 2)
    x, plain = x[x.month >= start], last_months(r)
    g = growth_half(x)
    s = score(g)
    qqq = pd.read_csv(folder() / "qqq.csv", index_col=0).ret
    main, turn, count = account(g, s, plain, start)
    late = account(g, s, plain, start, late=1)[0]
    harsh = account(g, s, last_months(r, -0.3, -1.0), start)[0]
    if not (main.index[0], main.index[-1], len(main)) == (FIRST, LAST, 371) or qqq.reindex(main.index).isna().any():
        sys.exit("BLOCKED: months missing")
    peers, market = by_size(g, plain), by_size(x, plain)
    spans = {"full": (FIRST, LAST), "first_half": (FIRST, "2010-06"), "second_half": (MIDDLE, LAST), "since_2007": ("2007-01", LAST), "since_2016": ("2016-01", LAST)}
    out = {"verdict": judge(main, late, harsh, peers, qqq)}
    for name, b in (("vs_qqq", qqq), ("vs_growth_half", peers), ("vs_top_500", market)):
        out[name] = {k: compare(main.loc[a:z], b) for k, (a, z) in spans.items()}
    out["one_month_late_vs_qqq"], out["worse_endings_vs_qqq"] = compare(late, qqq), compare(harsh, qqq)
    out["turnover_a_year"], out["names"] = round(turn, 2), [int(count.min()), int(count.max())]
    year = pd.concat([main, qqq], axis=1, keys=["stocks", "qqq"]).dropna().groupby(lambda m: m[:4])
    out["years_pct"] = {k: [round(100 * float(v), 1) for v in (1 + d).prod() - 1] for k, d in year}
    rng, luck = np.random.default_rng(20261225), []
    for _ in range(100):
        fixed = dict(zip(sorted(g.permno.unique()), rng.random(g.permno.nunique())))
        luck.append(100 * growth(account(g, g.permno.map(fixed), plain, start)[0]))
    out["random_picks_cagr_pct"] = {str(q): round(float(np.percentile(luck, q)), 2) for q in (5, 50, 95)}
    out["input_sha256"] = {n: hashlib.sha256((folder() / n).read_bytes()).hexdigest() for n in ("panel.parquet", "returns.parquet", "qqq.csv")}
    RESULT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    {"build": build, "check": check, "run": run}[sys.argv[1]]()
