"""Estimate-revision score for the forward test. Rules: prereg/FORWARD_V1.md.

  python research/qqq_core/forward_v1.py check <snapshot.jsonl.gz>    # coverage only

Input: the private weekly snapshots of data_system/collectors/yahoo_estimates.py. The institutional signal of the
same registration is institutions_v1.signal, unchanged. Returns are computed once, after the last month is over.
"""
from __future__ import annotations

import gzip
import json
import sys

import numpy as np
import pandas as pd

YEARS, MIN_ANALYSTS, MAX_AGE = ("0y", "+1y"), 3, pd.Timedelta(days=10)


def number(v) -> float:
    v = v.get("raw") if isinstance(v, dict) else v
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else np.nan


def revisions(rows) -> pd.DataFrame:
    """Per ticker, averaged over this and next fiscal year: 90-day estimate change and net share of analysts revising up."""
    out = {}
    for r in rows:
        if r["status"] != "ok":            # name_mismatch rows keep the data of another company
            continue
        trend = {q.get("period"): q for q in ((r["data"] or {}).get("earningsTrend") or {}).get("trend", [])}
        got = []
        for y in YEARS:
            q = trend.get(y, {})
            t, v, e = (q.get(k) or {} for k in ("epsTrend", "epsRevisions", "earningsEstimate"))
            now, old, n = number(t.get("current")), number(t.get("90daysAgo")), number(e.get("numberOfAnalysts"))
            up, down = number(v.get("upLast30days")), number(v.get("downLast30days"))
            old = old if old else np.nan       # Yahoo sends 0 for a past estimate it does not have: unknown, not zero
            got.append(((now - old) / ((abs(now) + abs(old)) / 2), np.clip((up - down) / n, -1, 1) if n >= MIN_ANALYSTS else np.nan))
        out[r["ticker"]] = np.mean(got, axis=0)
    return pd.DataFrame.from_dict(out, orient="index", columns=["change", "breadth"]).dropna().sort_index()


def newest(fetched: dict[str, pd.Timestamp], t: pd.Timestamp) -> str | None:
    """Name of the latest snapshot whose last ticker was fetched before the New York close of day t, at most 10 days old."""
    close = (t.normalize() + pd.Timedelta(hours=16)).tz_localize("America/New_York")
    ok = {k: v for k, v in fetched.items() if close - MAX_AGE <= v < close}
    return max(ok, key=ok.get) if ok else None


def score(x: pd.DataFrame, A: pd.DataFrame, names: list[str], sector: dict, t: pd.Timestamp) -> pd.DataFrame:
    """Average rank of the two parts, less what past returns and sector explain (as in analyst_v1)."""
    x = x.reindex([c for c in names if c in x.index]).copy()
    i, a = A.index.get_loc(t), A[list(x.index)]
    for k, n in (("r1", 21), ("r3", 63), ("r12", 252)):
        x[k] = a.iloc[i] / a.iloc[i - n] - 1
    x = x.dropna().sort_index()
    r = x.rank(pct=True)
    raw = (r["change"] + r["breadth"]) / 2
    dummies = pd.get_dummies(pd.Series([sector.get(c, "none") for c in x.index], index=x.index), dtype=float)
    X = np.column_stack([r[["r1", "r3", "r12"]].to_numpy(), dummies.to_numpy()])
    x["score"] = raw - X @ np.linalg.lstsq(X, raw.to_numpy(), rcond=None)[0]
    return x


if __name__ == "__main__":
    with gzip.open(sys.argv[2], "rt", encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh]
    d = revisions(rows)
    print(json.dumps({"tickers": len(rows), "scored": len(d), "changed": round(float((d["change"] != 0).mean()), 3),
                      "revised": round(float((d["breadth"] != 0).mean()), 3)}))
