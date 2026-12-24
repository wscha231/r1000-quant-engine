"""Best ideas of small-portfolio managers with a proven copy record. Rules: prereg/CONCENTRATION_V1.md. RESEARCH ONLY.

  python research/qqq_core/concentration_v1.py dev     # filings and prices cut at 2020-12-31, prints only
  python research/qqq_core/concentration_v1.py run     # once -> results/concentration_v1_corrected.json

Private inputs: <store>/concentration_v1/*.parquet (concentration_data.py) and the price store of analyst_v1.py.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "clean_v2")]
import concentration_data as cd  # noqa: E402

COST, RECORD, MANAGERS, FEWEST, LARGEST = 0.0025, 36, 10, 5, 30
RICH, KNOWN, DECIDE = 1e8, 0.75, (2, 5, 8, 11)
CUT, END = pd.Timestamp("2020-12-31"), pd.Timestamp("2026-11-30")
DRAWS = 1000
RESULT = HERE / "results" / "concentration_v1_corrected.json"      # the first run, concentration_v1.json, is kept
MONTH = pd.offsets.MonthEnd


# ---------------------------------------------------------------- copy records
def copies(h: pd.DataFrame, s: pd.DataFrame, F: pd.DataFrame, P: pd.DataFrame) -> pd.DataFrame:
    """month x manager: return of holding the newest filed portfolio, bought at the month-end after filing and left alone.

    A portfolio counts for at most six months after its quarter-end, or until a newer filing takes over, also one with too few or
    too many positions to count itself. `s`: every original filing. NaN when 75% or less of the reported value has a price, or when
    the filing reports less than 100 million dollars.
    """
    s = s.assign(buy=s["filed"] + MONTH(1)).sort_values(["cik", "period"], ascending=[True, False])      # the month-end after filing
    after = s.groupby("cik")["buy"].transform(lambda x: x.shift().cummin())
    over = dict(zip(zip(s["cik"], s["period"]), after))
    at, col = {m: i for i, m in enumerate(F.index)}, {c: j for j, c in enumerate(F.columns)}
    V = F.to_numpy(dtype=float)
    L = np.nancumsum(np.log(V), axis=0)
    h = h[h["n"] >= FEWEST].sort_values(["cik", "period"])
    value, columns, unit = h["value"].to_numpy(dtype=float), h["cusip"].map(col).to_numpy(dtype=float), dollars(h, P).to_numpy()
    ciks, periods, days = h["cik"].to_numpy(), h["period"].to_numpy(), h["filed"].to_numpy()
    edge = np.flatnonzero(np.r_[True, (ciks[1:] != ciks[:-1]) | (periods[1:] != periods[:-1])])
    out = {}
    for a, b in zip(edge, np.r_[edge[1:], len(h)]):
        q = at.get(pd.Timestamp(periods[a]) + MONTH(0))
        if q is None:
            continue
        buy, end = pd.Timestamp(days[a]) + MONTH(1), over[ciks[a], pd.Timestamp(periods[a])]
        w, ok = value[a:b], ~np.isnan(columns[a:b])
        j, rich = columns[a:b][ok].astype(int), w.sum() * unit[a] >= RICH
        for i in range(q + 1, min(q + 7, len(F))):
            if F.index[i] <= buy or F.index[i] > end:
                continue
            x, r = w[ok] * np.exp(L[i - 1, j] - L[q, j]), V[i, j]
            priced = np.isfinite(r)
            enough = rich and w[ok][priced].sum() > KNOWN * w.sum()
            out[(F.index[i], ciks[a])] = (x[priced] * r[priced]).sum() / x[priced].sum() - 1 if enough else np.nan
    return pd.Series(out).unstack()


def dollars(h: pd.DataFrame, P: pd.DataFrame) -> pd.Series:
    """1, or 1000 where the filing reports thousands of dollars: value per share against the price at the quarter-end."""
    price = P.stack().rename("price")
    price.index.names = ["q", "cusip"]
    x = pd.DataFrame({"accession": h["accession"], "q": h["period"] + MONTH(0), "cusip": h["cusip"],
                      "paid": h["value"] / h["shares"].where(h["shares"] > 0)}, index=h.index)
    x["ratio"] = x["paid"] / x.merge(price.reset_index(), how="left", on=["q", "cusip"])["price"].to_numpy()
    middle = x.groupby("accession")["ratio"].transform("median")
    return pd.Series(np.where(middle.isna(), h["filed"] < pd.Timestamp("2023-01-03"), middle < 0.03), h.index).map({True: 1000.0, False: 1.0})


def able(copy: pd.DataFrame, q: pd.Series, h: pd.DataFrame, t: pd.Timestamp) -> tuple[pd.Series, pd.DataFrame]:
    """Record of every manager that can be chosen at month-end t, and their newest portfolios.

    The record is the mean of the 36 monthly gaps to QQQ that ended at the month-end before t, over their spread.
    """
    x = copy.loc[t - MONTH(RECORD):t - MONTH(1)]
    x = x.sub(q.reindex(x.index), axis=0)
    x = x.loc[:, x.notna().all()] if len(x) == RECORD else x.iloc[:, :0]
    g = h[(h["period"] + MONTH(0) == t - MONTH(2)) & (h["filed"] < t) & (h["n"] >= FEWEST) & (h["n"] <= LARGEST) & h["cik"].isin(x.columns)]
    x = x[sorted(g["cik"].unique())]
    return x.mean() / x.std(), g


def book(g: pd.DataFrame, managers: list, traded: pd.Index) -> pd.Series:
    """Equal money per manager in the largest position; a name that has no price is skipped for that manager's next one."""
    g = g[g["cik"].isin(managers) & g["cusip"].isin(traded)].sort_values(["cik", "value", "cusip"], ascending=[True, False, True])
    n = g.drop_duplicates("cik").groupby("cusip").size()
    return n / n.sum()


# ---------------------------------------------------------------- account
def account(books: dict, F: pd.DataFrame, cost: float = COST) -> pd.Series:
    """Monthly returns. Each book is bought at the close of its month-end; a month without a price counts as flat."""
    out, held, fee, first = {}, pd.Series(dtype=float), 0.0, min(books)
    for t in F.index[F.index >= first]:
        if t > first:
            v = held * F.loc[t].reindex(held.index).fillna(1.0)
            out[t] = v.sum() * (1 - fee) - 1
            held, fee = v / v.sum(), 0.0
        if t in books:
            k = held.index.union(books[t].index)
            fee = cost * float((books[t].reindex(k, fill_value=0.0) - held.reindex(k, fill_value=0.0)).abs().sum())
            held = books[t]
    return pd.Series(out)


def luck(ready: dict, F: pd.DataFrame, draws: int, cost: float = COST) -> pd.DataFrame:
    """month x draw: the same account when the managers are drawn at random from everyone who could be chosen that day."""
    rng, days = np.random.default_rng(20261224), sorted(ready)
    V = np.c_[F.fillna(1.0).to_numpy(), np.full(len(F), np.nan)]      # the last column: a manager without a priced name
    ends = [F.index.get_loc(t) for t in days] + [len(F) - 1]
    out, old = [], [{} for _ in range(draws)]
    for t, a, b in zip(days, ends, ends[1:]):
        s, g = ready[t]
        first = g[g["cusip"].isin(F.columns[F.loc[t].notna()])].sort_values(["cik", "value", "cusip"], ascending=[True, False, True]).drop_duplicates("cik")
        j = F.columns.get_indexer(first.set_index("cik")["cusip"].reindex(sorted(s.index)))
        pick = np.array([rng.choice(j, MANAGERS, replace=False) for _ in range(draws)])
        fee = []
        for k, p in enumerate(pick):
            p = p[p >= 0]
            new = {c: n / len(p) for c, n in zip(*np.unique(p, return_counts=True))}
            fee.append(cost * sum(abs(new.get(c, 0.0) - old[k].get(c, 0.0)) for c in {*new, *old[k]}))
            grown = {c: w * V[a + 1:b + 1, c].prod() for c, w in new.items()}
            old[k] = {c: w / sum(grown.values()) for c, w in grown.items()}
        v = np.nanmean(np.cumprod(V[a + 1:b + 1][:, pick], axis=0), axis=2)
        r = v / np.vstack([np.ones(draws), v[:-1]])
        r[0] *= 1 - np.array(fee)
        out.append(r - 1)
    return pd.DataFrame(np.vstack(out), F.index[ends[0] + 1:])


def since(r, day: pd.Timestamp | None):
    """Months after `day` only; buying in at that close costs the same as any other purchase."""
    if day is None:
        return r
    r = r[r.index > day].copy()
    r.iloc[0] = (1 + r.iloc[0]) * (1 - COST) - 1
    return r


def yearly(r: pd.Series) -> float:
    return float((1 + r).prod() ** (12 / len(r)) - 1)


def tstat(x: pd.Series) -> float:
    return float(x.mean() / x.std() * np.sqrt(len(x)))


def measure(r: pd.Series, q: pd.Series) -> dict:
    q, h = q.reindex(r.index), len(r) // 2
    low = lambda x: float(((1 + x).cumprod() / (1 + x).cumprod().cummax().clip(lower=1) - 1).min())  # noqa: E731
    return {"cagr": yearly(r), "qqq": yearly(q), "excess": yearly(r) - yearly(q), "t": tstat(r - q), "months": len(r),
            "halves": [yearly(r[:h]) - yearly(q[:h]), yearly(r[h:]) - yearly(q[h:])], "max_dd": low(r), "qqq_max_dd": low(q),
            "years": {int(y): [float((1 + a).prod() - 1), float((1 + q[a.index]).prod() - 1)] for y, a in r.groupby(r.index.year)}}


def verdict(r: dict, beaten: float) -> str:
    steady = min(r["halves"]) >= -0.01
    if r["excess"] >= 0.02 and r["t"] >= 2.0 and steady and beaten >= 0.95:
        return "pass"
    return "watch" if r["excess"] >= 0.005 and steady and beaten >= 0.90 else "fail"


# ---------------------------------------------------------------- study
def prepare(end: pd.Timestamp) -> tuple:
    """Filings filed and prices known up to `end` only."""
    import analyst_v1 as base
    import institutions_v1 as inst
    import part2_data
    h, s, P = (pd.read_parquet(cd.folder() / f"{k}.parquet") for k in ("holdings", "filings", "prices"))
    h, s, P = h[h["filed"] <= end], s[s["filed"] <= end], P.loc[:end]
    last = lambda x: x.loc[:end].groupby(x.loc[:end].index.to_period("M")).last().pipe(lambda y: y.set_axis(y.index.to_timestamp("M").normalize()))  # noqa: E731
    A = last(base.load(with_events=False)[0].ffill(limit=5))
    A = A / A.shift(1)
    store = pd.DataFrame({c: A[t] for c, t in inst.tickers().items() if t in A.columns})
    F = cd.factors(P, h.assign(pm=h["period"] + MONTH(0))[["cik", "cusip", "pm", "shares"]], store)
    q = last(part2_data.build()["qqq"])
    return h, s, F, P, (q / q.shift(1) - 1).dropna()


def study(h: pd.DataFrame, s: pd.DataFrame, F: pd.DataFrame, P: pd.DataFrame, q: pd.Series, first: pd.Timestamp,
          start: pd.Timestamp | None = None, draws: int = DRAWS) -> dict:
    copy = copies(h, s, F, P)
    days = [t for t in F.index if t.month in DECIDE and first <= t < F.index[-1]]
    ready = {t: able(copy, q, h, t) for t in days}
    ready = {t: v for t, v in ready.items() if len(v[0]) >= MANAGERS}
    made = lambda pick: {t: book(g, pick(s), F.columns[F.loc[t].notna()]) for t, (s, g) in ready.items()}  # noqa: E731
    best = lambda n: lambda s: list(s.sort_values(ascending=False).index[:n])  # noqa: E731
    books = made(best(MANAGERS))
    r = since(account(books, F), start)
    a = measure(r, q)
    others = since(luck(ready, F, draws), start).apply(yearly)
    a["luck"] = {"beaten": float((others < a["cagr"]).mean()), "median": float(others.median()), "p95": float(others.quantile(0.95))}
    a["names"] = float(np.mean([len(b) for b in books.values()]))
    a["no_price"] = float(np.mean([b[F.loc[m].reindex(b.index).isna()].sum() for t, b in books.items()
                                   for m in pd.date_range(t, periods=4, freq="ME")[1:] if m in F.index]))
    a["verdict"] = verdict(a, a["luck"]["beaten"])
    return {"account": a, "described": described(h, copy, F, q, ready, made(best(30)), made(lambda s: list(s.index)), start),
            "returns": r, "books": books}


def described(h, copy, F, q, ready, thirty, everyone, start) -> dict:
    """Not judged: more managers, all managers, does the record say anything about the next month, and the number of positions."""
    ic, gap = {}, {}
    for t, (s, _) in ready.items():
        for i in range(1, 4):
            m = t + MONTH(i)
            if m in copy.index and (start is None or m > start):
                z = pd.DataFrame({"s": s, "r": copy.loc[m].reindex(s.index)}).dropna()
                ic[m], gap[m] = z["s"].rank().corr(z["r"].rank()), z.loc[z["s"].rank(ascending=False) <= len(z) / 10, "r"].mean() - z["r"].mean()
    ic, gap = pd.Series(ic), pd.Series(gap)
    first = start or min(ready)
    n = h.assign(m=h["period"] + MONTH(2)).pivot_table(index="m", columns="cik", values="n", aggfunc="last").reindex(copy.index).ffill(limit=2)
    c, n = copy[copy.index > first], n.shift(1)[copy.index > first]
    size = {f"{a}-{b}": [float(c.where((n >= a) & (n <= b)).mean(axis=1).mean() * 12), float(c.where((n >= a) & (n <= b)).std(axis=1).mean())]
            for a, b in ((5, 7), (8, 12), (13, 20), (21, 30), (31, 50))}
    return {"thirty_managers": measure(since(account(thirty, F), start), q),
            "all_managers": measure(since(account(everyone, F), start), q),
            "managers": [min(len(s) for s, _ in ready.values()), max(len(s) for s, _ in ready.values())],
            "record_rank_ic": [float(ic.mean()), tstat(ic)], "best_tenth_minus_all": [float(gap.mean() * 12), tstat(gap)],
            "copy_mean_and_spread_by_positions": size}


def main(argv: list[str]) -> int:
    if argv not in (["dev"], ["run"]):
        print(__doc__)
        return 2
    if argv == ["run"] and RESULT.exists():
        print("already run")
        return 2
    # the book of November 2020 is held on 2021-01-01, the first day of the sealed period
    end, first, start = (CUT, pd.Timestamp("2016-08-31"), None) if argv == ["dev"] else (END, pd.Timestamp("2020-11-30"), CUT)
    out = study(*prepare(end), first, start)
    r, books = out.pop("returns"), out.pop("books")
    if argv == ["run"]:
        r.to_csv(cd.folder() / "returns.csv")
        pd.concat(books).to_csv(cd.folder() / "books.csv")
        RESULT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
