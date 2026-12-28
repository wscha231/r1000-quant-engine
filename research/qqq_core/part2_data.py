"""Part 2 data: Nasdaq-100 members, QQQ share counts and prices -> total-return panel in the private store.

Definitions: prereg/QQQ_CORE_V1_ADDENDUM2.md. Raw files (<store>/qqq_core/part2/):
  hold_map.csv   report date, member symbol, issuer, shares, value   (QQQ N-30B-2 and NPORT-P filings, matched to members)
  spells.csv     member symbol, first day in, first day out          (n100tickers lists)
  shares.csv     member symbol, entry date, shares outstanding       (SEC reports filed before the entry)
  scale.csv      report date, median of QQQ shares / shares outstanding
  filed.csv      report date, day the report was filed
  ftd_cusip.csv  settlement date, CUSIP, symbol, price               (SEC fails-to-deliver files)
  cusips.json    member symbol -> CUSIPs
  px/<symbol>.json  Yahoo daily history
Nothing here is published: prices, CUSIPs and holdings stay private.
"""
from __future__ import annotations

import bisect
import collections
import csv
import datetime as dt
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
STORE = Path(os.environ.get("R1000_PRIVATE_DATA_DIR") or (REPO / "data_system" / "private")) / "qqq_core" / "part2"
END = "2026-12-18"

# Yahoo files a renamed company under its last symbol.
RENAMED = {"HANS": "MNST", "FB": "META", "PCLN": "BKNG", "CTRP": "TCOM", "RIMM": "BB", "SYMC": "GEN", "NLOK": "GEN",
           "WLTW": "WTW", "KFT": "MDLZ", "MYL": "VTRS", "VIP": "VEON"}
# One company, one series: member symbol -> series name (all others keep their symbol).
SERIES = {"ERTS": "EA", "WFMI": "WFM", "LINTA": "QRTEA", "QVCA": "QRTEA", "NWSA": "FOXA", "KRFT": "KHC", "DISCA": "WBD"}
# Two share lines of one company count as one name.
COMPANY = {"GOOG": "GOOGL", "FOX": "FOXA", "DISCK": "WBD", "LBTYK": "LBTYA", "LMCK": "LMCA", "LILAK": "LILA",
           "BATRK": "BATRA"}
# Lines created by a split-off or a class distribution join at the next QQQ report (their value is in the parent's return).
FROM_NEXT_REPORT = {"DISCK", "LMCK", "LSXMA", "LSXMK", "LILA", "LILAK", "BATRA", "BATRK", "GOOGL", "FOX", "LBTYK",
                    "CEG", "SOLS", "VSNT", "HONA"}
ADS_PER_SHARE = {"JD": 0.5, "PDD": 0.25, "AZN": 2.0}
# Series that use Yahoo after a fails-file history: series -> first Yahoo day.
SPLICE = {"FOXA": "2019-03-20", "FOX": "2019-03-20", "KHC": "2015-07-06"}
LAST_DAY = {"LMCA": "2016-04-15", "LMCK": "2016-04-15"}
# Corporate actions of names priced from the fails files: series -> (first settlement row on the new basis,
# new shares per old share, value of everything else received per old share). Spin-off values are ratio x first price.
EVENTS = {
    "ANSS": [("2007-06-08", 2, 0)], "LIFE": [("2008-06-02", 2, 0)],
    "ALXN": [("2008-08-28", 2, 0), ("2011-05-26", 2, 0)], "ATVI": [("2008-09-11", 2, 0)], "CELG": [("2014-07-01", 2, 0)],
    "CERN": [("2011-06-30", 2, 0), ("2013-07-05", 2, 0)], "CTRX": [("2010-09-23", 2, 0), ("2012-10-05", 2, 0)],
    "WBD": [("2008-09-24", 1, 1.25), ("2014-08-08", 2, 0)], "DISCK": [("2014-08-12", 2, 0)],
    "DISH": [("2008-01-03", 1, 6.75)], "ESRX": [("2007-06-28", 2, 0), ("2010-06-11", 2, 0)],
    "FLIR": [("2007-12-14", 2, 0)], "FMCN": [("2007-04-16", 2, 0)], "FWLT": [("2008-01-28", 2, 0)],
    "HOLX": [("2008-04-08", 2, 0)], "GMCR": [("2007-08-02", 3, 0), ("2010-05-21", 3, 0)], "IACI": [("2008-08-26", 0.5, 10.08)],
    "JAVA": [("2007-11-13", 0.25, 0)], "QRTEA": [("2012-08-10", 1, 2.12), ("2014-10-20", 1, 4.28)],
    "LMCA": [("2014-07-25", 3, 0), ("2014-11-06", 1, 12.5)], "LMCK": [("2014-11-06", 1, 12.37)],
    "STRZA": [("2013-01-15", 1, 110.74)], "CTXS": [("2017-02-02", 1, 17.70)], "WCRX": [("2010-09-10", 1, 8.50)],
    "UAUA": [("2008-01-08", 1, 2.15)], "WFM": [("2013-06-04", 2, 0)],
    "FOXA": [("2013-07-02", 1, 3.75), ("2019-03-20", 1 / 3, 38.0)], "FOX": [("2019-03-20", 1 / 3, 38.0)],
    "KHC": [("2015-07-06", 1, 16.50)]}


def series_of(symbol: str, start: str) -> str:
    if symbol == "MNST" and start < "2008-12":
        return "MWW"
    if symbol == "SNDK" and start < "2020":
        return "SNDK_OLD"
    if symbol == "LMCA" and start < "2013-06":
        return "STRZA"
    s = RENAMED.get(symbol, symbol)
    return SERIES.get(s, s)


def yahoo(symbol: str) -> pd.DataFrame | None:
    """close = split-adjusted, adj = also dividend-adjusted, traded = as printed that day."""
    p = STORE / "px" / f"{symbol}.json"
    if not p.exists():
        return None
    x = json.loads(p.read_text(encoding="utf-8"))["chart"]["result"][0]
    if len(x.get("timestamp") or []) < 50:
        return None
    off = x["meta"].get("gmtoffset") or 0
    day = [(dt.datetime(1970, 1, 1) + dt.timedelta(seconds=s + off)).date().isoformat() for s in x["timestamp"]]
    c = x["indicators"]["quote"][0]["close"]
    d = pd.DataFrame({"close": c, "adj": x["indicators"]["adjclose"][0]["adjclose"]}, index=pd.to_datetime(day), dtype=float)
    d = d[~d.index.duplicated(keep="last")].dropna()
    f = pd.Series(1.0, index=d.index)
    for v in (x.get("events", {}).get("splits") or {}).values():
        k = pd.Timestamp((dt.datetime(1970, 1, 1) + dt.timedelta(seconds=v["date"] + off)).date())
        f[f.index < k] *= v["numerator"] / v["denominator"]
    d["traded"] = d.close * f
    return d


def fails(cusips: set[str], cal: pd.DatetimeIndex, rows: dict) -> pd.Series:
    """Price per trading day. A fails row carries the close of the trading day before its settlement date."""
    out = {}
    for c in cusips:
        for d, p in rows.get(c, ()):
            i = cal.searchsorted(pd.Timestamp(d)) - 1
            if i >= 0 and p > 0.05:
                out[cal[i]] = p
    s = pd.Series(out, dtype=float).sort_index()
    while len(s) > 2:      # one-day misprints: far from both neighbours in the same direction
        a, b = np.log(s / s.shift(1)), np.log(s / s.shift(-1))
        bad = (a.abs() > 0.45) & (b.abs() > 0.45) & (np.sign(a) == np.sign(b))
        if not bad.any():
            break
        s = s[~bad]
    return s


def build() -> dict:
    """Panels indexed by QQQ trading day: tr (total-return level), pr (index-value level), traded, observed (bool)."""
    q = yahoo("QQQ")
    cal = q.index[q.index <= END]
    spells = [(t, series_of(t, a), a, b) for t, a, b in csv.reader(open(STORE / "spells.csv")) if b > "2007-12-31"]
    cus = {k: set(v) for k, v in json.load(open(STORE / "cusips.json")).items()}
    rows = collections.defaultdict(list)
    for d, c, _, p in csv.reader(open(STORE / "ftd_cusip.csv")):
        rows[c].append((f"{d[:4]}-{d[4:6]}-{d[6:]}", float(p)))
    # which CUSIPs belong to which fails-file series
    group = collections.defaultdict(set)
    for t, s, a, b in spells:
        if t in cus:
            group[s] |= cus[t]
    group["MWW"], group["SNDK_OLD"] = cus["MNST"], cus["SNDK"]
    group["STRZA"] = {"530322106"} | cus["STRZA"]
    group["LMCA"], group["LMCK"] = {"531229102"}, {"531229300"}
    group["WBD"] = {"25468Y107", "25470F104", "934423104"}
    use_fails = {s for s in group if s not in RENAMED.values() and s not in ("MNST", "SNDK")}
    cols, source = {}, {}
    for s in sorted({s for _, s, _, _ in spells}):
        y = yahoo(s) if (s not in use_fails or s in SPLICE) else None
        if s in SPLICE and y is not None:
            y = y[y.index >= SPLICE[s]]
        f = fails(group[s], cal, rows) if s in use_fails else pd.Series(dtype=float)
        if s in SPLICE:
            f = f[f.index < SPLICE[s]]
        if s in LAST_DAY:
            f = f[f.index <= LAST_DAY[s]]
        source[s] = "+".join(n for n, k in (("fails", len(f) > 0), ("yahoo", y is not None and len(y) > 0)) if k)
        r_tr, r_pr, traded = pd.Series(dtype=float), pd.Series(dtype=float), pd.Series(dtype=float)
        if len(f):
            r_tr, r_pr, traded = f / f.shift(1), f / f.shift(1), f.copy()
        if y is not None and len(y):
            y = y[y.index <= END]
            a, c = y.adj / y.adj.shift(1), y.close / y.close.shift(1)
            if len(f):
                a.iloc[0] = c.iloc[0] = y.traded.iloc[0] / f.iloc[-1]
            r_tr = pd.concat([r_tr, a]) if len(r_tr) else a
            r_pr = pd.concat([r_pr, c]) if len(r_pr) else c
            traded = pd.concat([traded, y.traded]) if len(traded) else y.traded
        if not len(traded):
            continue
        for d, n, x in EVENTS.get(s, ()):
            i = traded.index.searchsorted(cal[cal.searchsorted(pd.Timestamp(d)) - (0 if d == SPLICE.get(s) else 1)])
            if 0 < i < len(traded):
                k, prev = traded.index[i], traded.iloc[i - 1]
                r_tr[k], r_pr[k] = (n * traded.iloc[i] + x) / prev, n * traded.iloc[i] / prev
        r_tr.iloc[0] = r_pr.iloc[0] = 1.0
        cols[s] = (r_tr.cumprod(), r_pr.cumprod(), traded)
    names = sorted(cols)
    span = {s: (cols[s][2].index[0], cols[s][2].index[-1]) for s in names}
    wide = lambda k: pd.DataFrame({s: cols[s][k] for s in names}).reindex(cal).ffill()
    observed = pd.DataFrame({s: cols[s][2] for s in names}).reindex(cal).notna()
    since = {s: cal.get_loc(span[s][0]) for s in names}
    live = pd.DataFrame({s: (cal >= span[s][0]) & (cal <= span[s][1]) for s in names}, index=cal)
    return {"cal": cal, "tr": wide(0), "pr": wide(1), "traded": wide(2), "observed": observed, "live": live,
            "spells": spells, "source": source, "since": since,
            "qqq": q.adj[cal], "spy": yahoo("SPY").adj.reindex(cal)}


def index_values(D: dict, from_filing: bool = False) -> pd.DataFrame:
    """Index value of every line at each close, in fund dollars. Zero when the line is not a member the next day.

    A report sets the values from its own date (used from the next day); between reports a value moves with the price.
    With from_filing a report is used from the day after it was filed, moved there with prices (first report excepted).
    An entrant gets shares outstanding x the fund's share of the company at the last report x price at the prior close."""
    cal, pr, traded, live = D["cal"], D["pr"], D["traded"], D["live"]
    rep = collections.defaultdict(lambda: collections.defaultdict(float))
    for d, t, _, _, v, *_ in csv.reader(open(STORE / "hold_map.csv")):
        rep[d][t] += float(v)
    scale = {d: float(v) for d, v in csv.reader(open(STORE / "scale.csv"))}
    out_sh = {(t, a): float(n) for t, a, n in csv.reader(open(STORE / "shares.csv"))}
    pos = {s: i for i, s in enumerate(pr.columns)}
    P, L, TP = pr.to_numpy(), live.to_numpy(), traded.to_numpy()
    V = np.zeros(P.shape)
    days = [d.date().isoformat() for d in cal]
    at = lambda d: days[bisect.bisect_right(days, d) - 1]              # trading day at or before a date
    first = at(min(rep))
    filed = dict(csv.reader(open(STORE / "filed.csv"))) if from_filing else {}
    use = {at(filed.get(d, d) if d != min(rep) else d): d for d in sorted(rep)}
    cur = np.zeros(P.shape[1])
    rate = scale[use[first]]
    log = {"fallback": [], "no_price": []}
    waiting: set[str] = set()
    start = days.index(first)
    nxt = days[1:] + ["2026-12-21"]
    for i in range(start, len(days)):
        d, n = days[i], nxt[i]
        if i > start:
            with np.errstate(invalid="ignore", divide="ignore"):
                g = P[i] / P[i - 1]
            cur = cur * np.where(np.isfinite(g), g, 1.0)
        member = {t: (s, a) for t, s, a, b in D["spells"] if a <= n < b}
        if d in use:
            rate = scale[use[d]]
            new = np.zeros_like(cur)
            for t, v in rep[use[d]].items():
                s = next((s for u, s, a, b in D["spells"] if u == t and a <= use[d] < b), None)
                if s in pos:
                    new[pos[s]] += v
            waiting = set()
            with np.errstate(invalid="ignore", divide="ignore"):
                g = P[i] / P[days.index(at(use[d]))]
            cur = new * np.where(np.isfinite(g), g, 1.0)
        held = {s for s, _ in member.values()}
        for t, (s, a) in member.items():
            if s not in pos:
                if a == n or i == start:
                    log["no_price"].append((d, t))
                continue
            k = pos[s]
            if cur[k] > 0 or t in waiting:
                continue
            if t in FROM_NEXT_REPORT:
                waiting.add(t)
                continue
            sh, px = out_sh.get((t, a)), TP[i, k]
            if not np.isfinite(px):
                log["no_price"].append((d, t))
                waiting.add(t)
                continue
            if sh:
                cur[k] = sh * ADS_PER_SHARE.get(t, 1.0) * rate * px
            else:
                v = np.sort(cur[cur > 0])[:-10]
                cur[k] = float(np.median(v))
                log["fallback"].append((d, t))
        for s, k in pos.items():
            if s not in held:
                cur[k] = 0.0
        V[i] = cur
    D["log"] = log
    return pd.DataFrame(V, index=cal, columns=pr.columns)
