"""How close does anything come to 1.5x the S&P 500's return with a similar drawdown? A look back, not a test. RESEARCH ONLY.

Uses the inputs of stack_v1.py plus a few more in the same private folder (never committed).

  python research/qqq_core/goal15_scan.py fetch
  python research/qqq_core/goal15_scan.py run      # -> results/goal15_scan.json, about a minute
"""
from __future__ import annotations

import itertools
import json
import re
import sys
import zipfile

import numpy as np
import pandas as pd

import stack_v1 as st

RESULT = st.HERE / "results" / "goal15_scan.json"
SPANS = {"1999": ("1999-03-10", st.LAST), "2007": ("2007-12-31", st.LAST), "2016": ("2016-02-29", st.LAST)}
TIMES, NEAR = 1.5, 0.05                               # the goal: 1.5x the return; a drawdown no more than 5 points deeper
MORE = ["IEF", "TLT", "VUSTX", "SSO", "XLK"]
FRENCH = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/{}_CSV.zip"


def data() -> pd.DataFrame:
    """Daily returns. The trend column holds real funds only, from 2007-03."""
    p, days = st.load()
    d = st.table(p, days, pd.Series(np.nan, days), st.fund_group(p, days), 0.0)
    m = pd.read_csv(st.RAW / "more.csv", index_col=0, parse_dates=True)
    ten = st.markets(p, days)[0]["DGS10"] + d["cash"]
    d["bond"] = st.change(m, "IEF", days).combine_first(ten)
    d["long"] = st.change(m, "TLT", days).combine_first(st.change(m, "VUSTX", days))
    d["two_spy"] = st.change(m, "SSO", days).combine_first(2 * d["spy"] - d["cash"] - st.FUND / 252)
    d["xlk"] = st.change(m, "XLK", days)
    return d.iloc[1:]


def meets(v: pd.Series, s: pd.Series) -> bool:
    return st.cagr(v) >= TIMES * st.cagr(s) and st.drop(v) >= st.drop(s) - NEAR


def board(d: pd.DataFrame) -> dict:
    """Simple holdings against the goal; five-year windows from every month-end."""
    kinds = {"SPY": {"spy": 1.0}, "QQQ": {"qqq": 1.0}, "XLK": {"xlk": 1.0}, "QLD50_gold25_bond25": {"two": .5, "gold": .25, "bond": .25},
             "QLD50_gold25_trend25": {"two": .5, "gold": .25, "trend": .25}, "QLD50_trend50": {"two": .5, "trend": .5},
             "QLD50_cash50": {"two": .5, "cash": .5}, "SSO50_gold25_bond25": {"two_spy": .5, "gold": .25, "bond": .25}}
    out = {}
    for name, mix in kinds.items():
        x = d.loc["2007-03-01" if "trend" in mix else "1999-03-11":st.LAST]
        v, s = st.account(x, mix), st.account(x, {"spy": 1.0})
        rows = {k: {"cagr": st.cagr(v.loc[a:b]), "times_spy": st.cagr(v.loc[a:b]) / st.cagr(s.loc[a:b]), "drop": st.drop(v.loc[a:b]), "spy_drop": st.drop(s.loc[a:b]),
                    "meets": meets(v.loc[a:b], s.loc[a:b])} for k, (a, b) in SPANS.items() if v.index[0] <= pd.Timestamp(a)}
        out[name] = {**rows, "five_years": st.goal_windows(v, s, 5)}
    return out


def mixes(d: pd.DataFrame) -> dict:
    """Every fixed mix in ten-point steps: the 2x funds at most half of the account, total exposure at most 1.5x."""
    names = ["two", "two_spy", "qqq", "spy", "gold", "bond", "long"]
    steps = [range(0, 6 if n.startswith("two") else 11) for n in names]
    m = np.array([w for w in itertools.product(*steps) if sum(w) <= 10 and w[0] + w[1] <= 5 and sum(w) + w[0] + w[1] <= 15]) / 10
    m = np.c_[m, 1 - m.sum(1)]
    x = d.loc["1999-03-11":st.LAST, [*names, "cash"]]
    q = x.index.to_period("Q")
    first, y, w, v, out = np.r_[False, q[1:] != q[:-1]], x.to_numpy(float), m.copy(), np.ones(len(m)), [np.ones(len(m))]
    for i in range(len(y)):
        g = 1 + w @ y[i]
        v, w = v * g, w * (1 + y[i]) / g[:, None]
        if first[i]:
            v, w = v * (1 - st.SIDE * np.abs(m - w)[:, :7].sum(1)), m.copy()
        out.append(v)
    n, s = np.array(out), st.account(x.assign(spy=d["spy"]), {"spy": 1.0})
    ok, res = [], {"tried": len(m)}
    for k, (a, b) in SPANS.items():
        i, j = s.index.searchsorted(pd.Timestamp(a)), s.index.searchsorted(pd.Timestamp(b))
        z, base = n[i:j + 1], s.iloc[i:j + 1]
        c = (z[-1] / z[0]) ** (365.25 / (base.index[-1] - base.index[0]).days) - 1
        dd = (z / np.maximum.accumulate(z) - 1).min(0)
        near = dd >= st.drop(base) - NEAR
        ok.append(near & (c >= TIMES * st.cagr(base)))
        best = int(np.argmax(np.where(near, c, -1)))
        res[k] = {"meet": int(ok[-1].sum()), "best_near_spy_drawdown": {"times_spy": float(c[best] / st.cagr(base)), "drop": float(dd[best]),
                                                                       "mix": {t: float(q) for t, q in zip([*names, "cash"], m[best]) if q > 0.001}}}
    return {**res, "meet_all": int(np.all(ok, axis=0).sum())}


def rules(d: pd.DataFrame) -> dict:
    """Simple monthly rules on 1972-2026: eight ways to choose the stock part, five sizes, five things beside it."""
    m = (1 + d[["cash", "spy", "qqq", "two", "two_spy", "gold", "bond"]].loc["1971-03":"2026-11"]).groupby(lambda t: t.to_period("M")).prod() - 1
    level = (1 + m).cumprod()
    z = 0 * m["qqq"]
    above = {k: (level[k] > level[k].rolling(10).mean()).astype(float) for k in ("qqq", "spy", "gold", "bond")}
    lead = (level["qqq"].pct_change(12) > level["spy"].pct_change(12)).astype(float)
    vol = {k: (d[k].rolling(63).std() * 252 ** .5).groupby(d.index.to_period("M")).last().reindex(m.index) for k in ("qqq", "spy")}
    stock = {"Nasdaq": (z + 1, z), "S&P": (z, z + 1), "half": (z + .5, z + .5), "leader of 12 months": (lead, 1 - lead),
             "Nasdaq above 10-month average, else S&P": (above["qqq"], 1 - above["qqq"]), "Nasdaq above 10-month average, else cash": (above["qqq"], z),
             "leader above its average, else cash": (lead * above["qqq"], (1 - lead) * above["spy"]), "S&P above average, else cash": (z, above["spy"])}
    beside = {"nothing": (z, z), "gold 25, bonds 25": (z + .25, z + .25), "the same, each only above its average": (.25 * above["gold"], .25 * above["bond"]),
              "bonds 50": (z, z + .5), "gold 50": (z + .5, z)}
    cols = ["two", "two_spy", "qqq", "spy", "gold", "bond", "cash"]
    x, s = m[cols].to_numpy(), (1 + m["spy"].iloc[12:]).cumprod()
    s = pd.concat([pd.Series([1.0], [m.index[11]]), s])
    eras = {"1972-1999": ("1972-02", "1999-12"), "2000-2026": ("1999-12", "2026-11"), "2007-2026": ("2007-12", "2026-11"), "2016-2026": ("2016-02", "2026-11")}
    cg = lambda v: (v.iloc[-1] / v.iloc[0]) ** (12 / (len(v) - 1)) - 1                      # noqa: E731
    rows = []
    for (sn, (n, p)), size, (bn, (g, b)) in itertools.product(stock.items(), (1.0, 1.25, 1.5, "vol to 1", "vol to 1.5"), beside.items()):
        k = size if isinstance(size, float) else (0.18 / (n * vol["qqq"] + p * vol["spy"]).replace(0, np.nan)).clip(upper=float(size[7:])).fillna(1.0)
        want, room, part = (n + p) * k, 1 - g - b, (n / (n + p).replace(0, np.nan)).fillna(0)
        two = np.minimum((want - room).clip(lower=0), room)
        one = np.minimum((want - 2 * two).clip(lower=0), room - two)
        w = pd.DataFrame({"two": two * part, "two_spy": two * (1 - part), "qqq": one * part, "spy": one * (1 - part), "gold": g, "bond": b})
        w = w.assign(cash=1 - w.sum(axis=1))[cols].to_numpy()
        cur, r = np.zeros(7), np.zeros(len(m))
        for i in range(1, len(m)):                                                          # chosen and bought at a month's last close
            gain = 1 + w[i - 1] @ x[i]
            r[i], cur = (1 - st.SIDE * np.abs(w[i - 1] - cur)[:6].sum()) * gain - 1, w[i - 1] * (1 + x[i]) / gain
        v = pd.concat([pd.Series([1.0], [m.index[11]]), (1 + pd.Series(r, m.index).iloc[12:]).cumprod()])
        e = {t: (cg(v.loc[a:c]) / cg(s.loc[a:c]), st.drop(v.loc[a:c]) - st.drop(s.loc[a:c])) for t, (a, c) in eras.items()}
        rows.append({"stock": sn, "size": size, "beside": bn, **{t: [float(q) for q in u] for t, u in e.items()}})
    good = lambda q, t: q[t][0] >= TIMES and q[t][1] >= -NEAR                                # noqa: E731
    near = [q for q in rows if all(q[t][1] >= -NEAR for t in eras)]
    return {"tried": len(rows), "meet": {t: sum(good(q, t) for q in rows) for t in eras}, "meet_all": sum(all(good(q, t) for t in eras) for q in rows),
            "best_worst_era_near_spy_drawdown": max(near, key=lambda q: min(q[t][0] for t in eras)),
            "best_1972_1999_near_spy_drawdown": max((q for q in rows if q["1972-1999"][1] >= -NEAR), key=lambda q: q["1972-1999"][0])}


def industries() -> dict:
    """Leading industries (French's 49, value-weighted) against the whole US market, 25 bp a side."""
    with zipfile.ZipFile(st.RAW / "49_Industry_Portfolios.zip") as z:
        lines = z.read(z.namelist()[0]).decode("latin1").splitlines()
    tab = {}
    for i, line in enumerate(lines):
        if line.startswith(",") and re.match(r"\s*\d{6}\s*,", lines[i + 1]):
            rows = list(itertools.takewhile(lambda x: re.match(r"\s*\d{6}\s*,", x), lines[i + 1:]))
            f = pd.DataFrame([[y.strip() for y in x.split(",")] for x in rows], columns=["m", *[h.strip() for h in line.split(",")][1:]]).set_index("m").astype(float)
            f.index = pd.PeriodIndex(f.index, freq="M")
            tab[lines[i - 1].strip()] = f.where(f > -99)
    r = next(v for k, v in tab.items() if k.startswith("Average Value Weighted Returns -- Monthly")) / 100
    cap = (next(v for k, v in tab.items() if "Number of Firms" in k) * next(v for k, v in tab.items() if "Average Firm Size" in k)).reindex(r.index)
    market = (r * cap).sum(axis=1) / cap.where(r.notna()).sum(axis=1)
    logs, x, c = np.log1p(r), r.fillna(0.0).to_numpy(), cap.to_numpy()
    out = {}
    for (look, skip), (top, keep), even in itertools.product(((12, 0), (12, 1), (6, 0)), ((10, 0), (10, 5), (5, 0)), (False, True)):
        rank = logs.rolling(look - skip).sum().shift(skip + 1).where(r.notna() & cap.notna()).rank(axis=1, ascending=False).to_numpy()
        held, cur, got = np.array([], int), np.zeros(x.shape[1]), {}
        for i in range(look + 1, len(r)):
            stay = [j for j in held if rank[i, j] <= top + keep]
            order = np.argsort(np.where(np.isnan(rank[i]), 1e9, rank[i]), kind="stable")
            held = np.array((stay + [j for j in order if j not in stay])[:top])
            w = np.zeros(x.shape[1])
            w[held] = 1 / top if even else c[i, held] / c[i, held].sum()
            gain = 1 + float(w @ x[i])
            got[r.index[i]], cur = (1 - st.SIDE * np.abs(w - cur).sum()) * gain - 1, w * (1 + x[i]) / gain
        out[f"{look}-{skip} top {top} keep {top + keep} {'equal' if even else 'value'}"] = pd.Series(got)
    res = {}
    for a, b in (("1927-08", "1962-12"), ("1963-01", "1998-12"), ("1999-01", "2026-10"), ("2007-01", "2026-10")):
        g = lambda v: float((1 + v.loc[a:b]).prod() ** (12 / len(v.loc[a:b])) - 1)          # noqa: B023, E731
        t = sorted(g(v) / g(market) for v in out.values())
        res[f"{a[:4]}-{b[:4]}"] = {"market": g(market), "times_market_low_median_high": [t[0], float(np.median(t)), t[-1]], "at_least_1.5x": sum(q >= TIMES for q in t)}
    return {"tried": len(out), **res}


def fetch() -> None:
    import requests
    import yfinance as yf
    yf.download(MORE, start="1965-01-01", auto_adjust=False, progress=False)["Adj Close"][MORE].to_csv(st.RAW / "more.csv")
    r = requests.get(FRENCH.format("49_Industry_Portfolios"), timeout=60)
    r.raise_for_status()
    (st.RAW / "49_Industry_Portfolios.zip").write_bytes(r.content)


if __name__ == "__main__":
    if sys.argv[1:] == ["fetch"]:
        fetch()
    elif sys.argv[1:] == ["run"]:
        d = data()
        RESULT.write_text(json.dumps({"goal": {"times": TIMES, "drawdown_points": NEAR}, "last": st.LAST, "board": board(d), "mixes": mixes(d),
                                      "rules": rules(d), "industries": industries()}, indent=1) + "\n", encoding="utf-8")
        print(RESULT.read_text(encoding="utf-8"))
    else:
        raise SystemExit(__doc__)
