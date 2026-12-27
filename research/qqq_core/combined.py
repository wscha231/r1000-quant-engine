"""One score from relative strength, earnings, chart, insider trades and company quality. Rules: prereg/COMBINED_V1.md. RESEARCH ONLY.

  python research/qqq_core/combined.py build 2020-12-31    # private panel cut at that day
  python research/qqq_core/combined.py dev                 # decisions 2016-03..2020-11, prints only
  python research/qqq_core/combined.py run                 # once -> results/combined_v1.json

Private inputs: those of leaders_v1.py, EARNINGS_SPEED_DIR/releases.parquet and COMBINED_DIR/trades.parquet (SEC Forms 4:
cik, filed, RPTOWNERCIK, TRANS_CODE P or S, usd). The panel is written to COMBINED_DIR and never published.
"""
from __future__ import annotations

import json
import os
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "clean_v2")]
import leaders_v1 as lead  # noqa: E402

GROUPS = {
    "strength": ["x3", "x6", "x12", "beat"],                              # against QQQ over 3, 6, 12 months; months ahead of it
    "earnings": ["g_rev", "g_ni", "y_rev", "y_ni", "ac_rev", "ac_ni", "react"],
    "chart": ["hi52", "ma200", "cross", "upvol"],
    "insider": ["buyers", "net"],
    "extra": ["gpa", "roe", "d_opm", "fy", "less_assets", "calm"],
}
STRONG, WIDE = 0.70, 60                                                   # a group is strong in the best 30%; sessions a release stays fresh
SLOTS, KEEP = 8, 24
RESULT = HERE / "results" / "combined_v1_corrected_2.json"           # the two runs before the errata are kept beside it


def folder() -> Path:
    return Path(os.environ["COMBINED_DIR"])


# ---------------------------------------------------------------- measures
def prices(L: np.ndarray, V: np.ndarray, q: int, i: int, k: np.ndarray) -> pd.DataFrame:
    """From daily levels with dividends (L) and volumes (V), rows up to i only. q is the column of QQQ."""
    w = L[i - 252: i + 1]
    s, b = w[:, k], w[:, q]
    x = pd.DataFrame({f"x{n}": s[-1] / s[-1 - 21 * n] - b[-1] / b[-1 - 21 * n] for n in (3, 6, 12)})
    m, mb = s[::21], b[::21]                                              # thirteen points, a month apart, the last one is day i
    x["beat"] = ((m[1:] / m[:-1]) > (mb[1:] / mb[:-1])[:, None]).mean(0)
    x["hi52"], x["ma200"], x["cross"] = s[-1] / s.max(0), s[-1] / s[-200:].mean(0), s[-50:].mean(0) / s[-200:].mean(0)
    up, vol = s[-50:] > s[-51:-1], np.nan_to_num(V[i - 49: i + 1][:, k])
    with np.errstate(invalid="ignore", divide="ignore"):
        x["upvol"] = (vol * up).sum(0) / vol.sum(0)
    x["calm"] = -np.log(s[1:] / s[:-1]).std(0)
    return x


def insiders(T: pd.DataFrame, ciks: list[str], traded: np.ndarray, t: pd.Timestamp) -> pd.DataFrame:
    """Forms 4 filed in the 180 days up to t. Buyers: people who bought 25,000 dollars or more. Net: dollars over a day's trading."""
    z = T[(T.filed <= t) & (T.filed > t - pd.Timedelta(days=180))]
    b, s = z[z.TRANS_CODE == "P"], z[z.TRANS_CODE == "S"]
    big = b.groupby(["cik", "RPTOWNERCIK"]).usd.sum()
    n = big[big >= 25e3].reset_index().groupby("cik").size()
    usd = b.groupby("cik").usd.sum().sub(s.groupby("cik").usd.sum(), fill_value=0.0)
    return pd.DataFrame({"buyers": n.reindex(ciks).fillna(0.0).to_numpy(), "net": usd.reindex(ciks).fillna(0.0).to_numpy() / traded})


def quarterly(o: pd.DataFrame) -> pd.DataFrame:
    """Adds y_, the mean step of four quarters, and known_, the day by which every figure behind a measure was public.

    A step is this figure minus the one a quarter before, over the revenue a quarter before. So a measure that looks back over four
    steps rests on the figure itself in five quarters and on revenue in the four quarters before the newest."""
    import earnings_speed_data as es
    o = o.copy()
    sales, days = o[["cik", "end", "a_rev"]].copy(), []
    for _ in range(4):
        sales["a_rev"] = es.before(sales, "a_rev")
        days.append(sales.a_rev.to_numpy())
    for k in ("rev", "ni"):
        back, z, known = [o["d_" + k].to_numpy()], o[["cik", "end", "d_" + k, "a_" + k]].copy(), [o["a_" + k].to_numpy(), *days]
        for n in range(4):
            z["d_" + k], z["a_" + k] = es.before(z, "d_" + k), es.before(z, "a_" + k)
            known.append(z["a_" + k].to_numpy())
            if n < 3:
                back.append(z["d_" + k].to_numpy())
        o["y_" + k] = np.mean(back, axis=0)                               # all four quarters needed
        o["known_" + k] = np.fmax.reduce(known)
    return o


def releases(end: pd.Timestamp, cal: pd.DatetimeIndex) -> pd.DataFrame:
    """One row per company and quarter with the session that first closed after the release."""
    import earnings_speed_data as es
    o = quarterly(es.quarters(es.accounts()))
    o = o[o.end >= "2014-12-01"].assign(key=lambda d: d.end + pd.Timedelta(days=8)).sort_values("key")
    r = pd.read_parquet(es.folder() / "releases.parquet").sort_values("at")
    q = pd.merge_asof(o, r[r["at"] <= end], left_on="key", right_on="at", by="cik", direction="forward", tolerance=pd.Timedelta(days=82))
    for k in ("rev", "ni"):
        q.loc[~((q["a_" + k] - q["at"]).dt.days <= es.SLOW), [p + k for p in ("d_", "y_", "ac_")]] = np.nan
    q["i"] = es.reaction_day(q["at"], cal)
    q = q[q["at"].notna() & (q.i < len(cal))].rename(columns={"d_rev": "g_rev", "d_ni": "g_ni"})
    return q.sort_values(["i", "end"])[["cik", "i", "known_rev", "known_ni", "g_rev", "g_ni", "y_rev", "y_ni", "ac_rev", "ac_ni"]].reset_index(drop=True)


def earnings(R: pd.DataFrame, ciks: list[str], i: int, t: pd.Timestamp) -> pd.DataFrame:
    """What was known at the close of session i, day t: the last release (column i), and the newest public figures."""
    z = R[(R.i + 1 <= i) & (R.i > i - 63 - WIDE)]
    out = z.drop_duplicates("cik", keep="last").set_index("cik")[["i"]].reindex(ciks)
    for k in ("rev", "ni"):
        c = [p + k for p in ("g_", "y_", "ac_")]
        out[c] = z[z["known_" + k] <= t].drop_duplicates("cik", keep="last").set_index("cik")[c].reindex(ciks)
    return out.reset_index(drop=True)


def build(last: str) -> int:
    """Everything after `last` is dropped before anything is computed."""
    end = pd.Timestamp(last)
    D = lead.prepare(end)
    _, C, V, *_ = lead.base.load(with_events=False)
    L = D["L"]
    C, V = (z[:end].reindex(columns=L.columns).to_numpy() for z in (C, V))
    cal, col, v, q = L.index, {c: k for k, c in enumerate(L.columns)}, L.to_numpy(), L.columns.get_loc("QQQ")
    T, R, panel = pd.read_parquet(folder() / "trades.parquet"), releases(end, cal), {}
    T = T[T.filed <= end]
    for t, names in D["names"].items():
        i, ciks = cal.get_loc(t), [D["cik"].get(c, "-") for c in names]
        if i < 260 or not names:
            continue
        k = np.array([col[c] for c in names])
        x = prices(v, V, q, i, k)
        money = np.nanmedian(C[i - 19: i + 1][:, k] * V[i - 19: i + 1][:, k], axis=0)
        x = pd.concat([x, insiders(T, ciks, money, t)], axis=1)
        z = earnings(R, ciks, i, t)
        j = z.i.fillna(1).astype(int).to_numpy()
        z["react"] = np.where(z.i.notna(), v[j + 1, k] / v[j - 1, k] - v[j + 1, q] / v[j - 1, q], np.nan)
        x = pd.concat([x, z.drop(columns="i")], axis=1)
        x.index = names
        f = D["panel"][t]
        x["gpa"], x["roe"], x["d_opm"], x["fy"], x["less_assets"] = f.gpa, f.roe, f.d_opm, f.fy, -f["inv"]
        panel[t] = x[sum(GROUPS.values(), [])]
    with open(folder() / f"panel_{end.year}.pkl", "wb") as h:
        pickle.dump({"L": L, "panel": panel, "cik": D["cik"], "names": {t: list(x.index) for t, x in panel.items()}}, h)
    n = pd.concat(panel.values())
    print(len(panel), "months", round(len(n) / len(panel)), "names a month; filled:", n.notna().mean().round(2).to_dict())
    return 0


# ---------------------------------------------------------------- score
def grades(x: pd.DataFrame) -> pd.DataFrame:
    """Place of each name in each group, 0..1: the mean place of its measures (a missing one counts as the middle), placed again."""
    r = x.rank(pct=True).fillna(0.5)
    return pd.DataFrame({g: r[c].mean(axis=1).round(12).rank(pct=True) for g, c in GROUPS.items()})


def mean_score(g: pd.DataFrame) -> pd.Series:
    return g.mean(axis=1)


def strong_score(g: pd.DataFrame) -> pd.Series:
    """How many groups are strong at the same time; the mean place decides among equals."""
    return (g >= STRONG).sum(axis=1) + g.mean(axis=1)


SCORES = {"mean": mean_score, "strong": strong_score}


# ---------------------------------------------------------------- study
def forward(L: pd.DataFrame, panel: dict, n: int) -> dict:
    """Month-end -> return over the next n decisions, bought and sold one session late, minus the mean of the candidates."""
    days, out = sorted(panel), {}
    for a, b in zip(days, days[n:]):
        i, j = L.index.get_loc(a) + 1, L.index.get_loc(b) + 1
        if j < len(L):
            r = L[panel[a].index].iloc[j] / L[panel[a].index].iloc[i] - 1
            out[a] = r - r.mean()
    return out


def power(score: dict, ahead: dict, n: int) -> dict:
    """Mean monthly rank correlation with the return ahead, and what the best tenth and the best 8 made over the mean candidate."""
    ic, tenth, best = [], [], []
    for t, r in ahead.items():
        s = score[t].reindex(r.index)
        o = r[lead.order(s)]
        ic.append(s.rank().corr(r.rank()))
        tenth.append(o.iloc[: len(o) // 10].mean())
        best.append(o.iloc[:SLOTS].mean())
    ic, tenth, best = map(np.array, (ic, tenth, best))
    t = lambda z: round(float(z.mean() / z.std(ddof=1) * (len(z) / n) ** 0.5), 2)  # noqa: E731
    return {"rank_corr": round(float(ic.mean()), 3), "t": t(ic), "best_tenth_pct": round(100 * float(tenth.mean()), 2), "tenth_t": t(tenth),
            "best_8_pct": round(100 * float(best.mean()), 2), "best_8_t": t(best)}


def elements(D: dict, panel: dict) -> dict:
    g = {t: grades(x) for t, x in panel.items()}
    out = {"overlap": {}}
    C = sum(x.corr() for x in g.values()) / len(g)
    out["overlap"] = {f"{a}+{b}": round(float(C.loc[a, b]), 2) for i, a in enumerate(GROUPS) for b in list(GROUPS)[i + 1:]}
    for n in (1, 6):
        ahead, r = forward(D["L"], panel, n), {}
        for k in GROUPS:
            r[k] = power({t: x[k] for t, x in g.items()}, ahead, n)
        for k, f in SCORES.items():
            r[k] = power({t: f(x) for t, x in g.items()}, ahead, n)
        for k in GROUPS:
            r["mean without " + k] = power({t: mean_score(x.drop(columns=k)) for t, x in g.items()}, ahead, n)
        out[f"{n}_months"] = r
    return out


def book(D: dict, panel: dict, name: str, draws: int = lead.DRAWS, slots: int = SLOTS, keep: int = KEEP) -> tuple[dict, pd.Series]:
    ranked = {t: lead.order(SCORES[name](grades(x))) for t, x in panel.items()}
    L, q = D["L"], D["L"]["QQQ"]
    nav, log = lead.account(L, ranked, D["cik"], slots=slots, keep=keep)
    late = lead.account(L, ranked, D["cik"], late=2, slots=slots, keep=keep)[0]
    res = {"account": lead.measure(nav, q), "one_day_later": lead.measure(late, q),
           "no_cost": lead.yearly(lead.account(L, ranked, D["cik"], cost=0.0, slots=slots, keep=keep)[0]), "sold_a_year": 12 * log["sold"] / log["months"]}
    if draws:
        final = lead.luck(L, {t: list(x.index) for t, x in panel.items()}, log["sold"] / (log["months"] * slots), draws, slots=slots)
        years = (nav.index[-1] - nav.index[0]).days / 365.25
        res["random"] = {"median": float(np.median(final) ** (1 / years) - 1), "beaten": float((final < nav.iloc[-1]).mean())}
        res["verdict"] = lead.verdict(res["account"], res["one_day_later"], res["random"]["beaten"])
    return res, nav


def read(year: int, first: str, last: str) -> tuple[dict, dict]:
    with open(folder() / f"panel_{year}.pkl", "rb") as h:
        D = pickle.load(h)
    return D, {t: x for t, x in D["panel"].items() if pd.Timestamp(first) <= t <= pd.Timestamp(last)}


def _part(a: tuple) -> tuple:
    """One piece of a study, so that the pieces can run at the same time."""
    year, first, last, name, draws, slots, keep = a
    D, panel = read(year, first, last)
    if name == "elements":
        return name, elements(D, panel), None
    return (name if slots == SLOTS else f"{name}_{slots}", *book(D, panel, name, draws, slots, keep))


def study(year: int, first: str, last: str, draws: int) -> dict:
    jobs = [("elements", 0, SLOTS, KEEP)] + [(k, draws, n, 3 * n) for k in SCORES for n in (SLOTS, 20)]
    with ProcessPoolExecutor(3) as ex:
        return {k: (r, nav) for k, r, nav in ex.map(_part, [(year, first, last, *j) for j in jobs])}


def dev() -> int:
    r = study(2020, "2016-03-01", "2020-11-30", 200)
    e = r.pop("elements")[0]
    print("overlap", e["overlap"])
    for h in ("1_months", "6_months"):
        print(pd.DataFrame(e[h]).T.to_string())
    for k, (x, _) in r.items():
        a = x["account"]
        print(k, {b: round(100 * a[b], 1) for b in ("cagr", "qqq", "max_dd")}, "t", round(a["t"], 2), "halves", [round(100 * z, 1) for z in a["halves"]],
              "late", round(100 * x["one_day_later"]["cagr"], 1), "no cost", round(100 * x["no_cost"], 1), "sold", round(x["sold_a_year"], 1),
              "random", x["random"], x["verdict"], {y: [round(100 * c) for c in z] for y, z in a["years"].items()})
    return 0


def run() -> int:
    if RESULT.exists():
        print("already run")
        return 1
    r = study(2026, "2020-12-31", "2026-11-30", lead.DRAWS)
    RESULT.write_text(json.dumps({k: x for k, (x, _) in r.items()}, indent=1) + "\n")
    pd.DataFrame({k: nav for k, (_, nav) in r.items() if nav is not None}).to_csv(folder() / "nav.csv")
    print(RESULT.read_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(build(sys.argv[2]) if sys.argv[1:2] == ["build"] and len(sys.argv) == 3 else dev() if sys.argv[1:] == ["dev"]
                     else run() if sys.argv[1:] == ["run"] else 2)
