"""Do analyst rating and price-target changes pick better large US stocks? Rules: prereg/ANALYST_V1.md.

  python research/qqq_core/analyst_v1.py check      # coverage only, no signal-return relation
  python research/qqq_core/analyst_v1.py placebo    # shuffled signals: how often would noise pass?
  python research/qqq_core/analyst_v1.py run        # the registered test, once

Private inputs: R1000_PRIVATE_DATA_DIR (clean_v2 2016 extension store) and ANALYST_HISTORY (analyst_fetch.py output).
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
FIRST, LAST = "2016-02-29", "2026-10-30"      # signal month-ends
WINDOW, COVER, MIN_FIRMS = 90, 365, 3         # calendar days, calendar days, firms
MAX_LR = np.log(3)                            # a larger one-step target change is treated as a data error
PASS_T, WATCH_T, BIG = 2.24, 1.0, 200
RESULT = HERE / "results" / "analyst_v1_corrected.json"    # analyst_v1.json is the run before the erratum


# ---------------------------------------------------------------- inputs
def split_adjusted(lr: float, day: pd.Timestamp, splits: pd.Series, since: pd.Timestamp | None = None) -> float:
    """A target set after a split is compared with one set before it; undo the split when that explains the gap.

    `since` is the day of the firm's previous target: a split on or before it is already in both targets."""
    start = max(day - pd.Timedelta(days=365), since) if since is not None else day - pd.Timedelta(days=365)
    for d, ratio in splits.items():
        if start < d <= day and abs(lr + np.log(ratio)) < abs(lr):
            lr += np.log(ratio)
    return lr


def events(rows, splits: dict[str, pd.Series]) -> pd.DataFrame:
    """One row per ticker, New York publication day and firm: grade step (+1, 0, -1) and log target change."""
    out = []
    for r in rows:
        since = {}
        for e in sorted((r["data"] or {}).get("events", []), key=lambda e: e["epochGradeDate"]):
            day = pd.Timestamp(e["epochGradeDate"], unit="s", tz="UTC").tz_convert("America/New_York").tz_localize(None)
            cur, prior = e.get("currentPriceTarget") or 0, e.get("priorPriceTarget") or 0
            lr = np.log(cur / prior) if cur > 0 and prior > 0 else 0.0
            if lr:
                lr = split_adjusted(lr, day.normalize(), splits.get(r["ticker"], pd.Series(dtype=float)), since.get(e.get("firm")))
            if cur > 0:
                since[e.get("firm")] = day.normalize()
            out.append((r["ticker"], day, e.get("firm") or "", {"up": 1, "down": -1}.get(e.get("action"), 0),
                        lr if abs(lr) <= MAX_LR else 0.0))
    ev = pd.DataFrame(out, columns=["ticker", "time", "firm", "grade", "target"]).sort_values(["ticker", "time", "firm"])
    ev["day"] = ev["time"].dt.normalize()
    return ev.drop_duplicates(["ticker", "day", "firm"], keep="last").reset_index(drop=True)


def load(with_events: bool = True):
    sys.path.insert(0, str(HERE.parent / "clean_v2"))
    import bt
    import ext2016
    h, A, C, V = ext2016.load()
    P = bt.AS_TRADED
    splits = {}
    for t in A.columns:
        s = pd.read_parquet(ext2016.PRICES / f"{t}.parquet", columns=["Stock Splits"])["Stock Splits"]
        s = s[(s > 0) & (s != 1)]
        if len(s):
            splits[t] = s
    ev = None
    if with_events:
        with gzip.open(os.environ["ANALYST_HISTORY"], "rt", encoding="utf-8") as fh:
            ev = events((json.loads(x) for x in fh), splits)
    members = {}
    for t in month_ends(A.index):
        names, _ = bt.membership_at(h, t)
        members[t] = sorted(c for c in names if c in A.columns and c not in bt.ETFS)
    return A, C, V, P, ev, members, ext2016.sector_map(), h


def month_ends(index: pd.DatetimeIndex) -> list[pd.Timestamp]:
    s = pd.Series(index, index=index)
    last = s.groupby(index.to_period("M")).last()
    return [d for d in last if pd.Timestamp(FIRST) <= d <= pd.Timestamp(LAST)]


# ---------------------------------------------------------------- signal
def tradable(A, C, V, P, names, t) -> list[str]:
    i = A.index.get_loc(t)
    a, dv = A[names].iloc[: i + 1], (C[names].iloc[i - 19: i + 1] * V[names].iloc[i - 19: i + 1]).median()
    ok = (P[names].iloc[i] >= 5) & (a.notna().sum() >= 260) & (dv >= 20e6) & a.iloc[-1].notna()
    return [c for c in names if ok[c]]


def signal(ev: pd.DataFrame, A: pd.DataFrame, names: list[str], sector: dict, t: pd.Timestamp) -> pd.DataFrame:
    """Raw parts and the final score at the close of t, from events published before day t only."""
    e = ev[(ev["day"] < t) & (ev["day"] >= t - pd.Timedelta(days=COVER)) & ev["ticker"].isin(names)]
    firms = e.groupby("ticker")["firm"].nunique()
    firms = firms[firms >= MIN_FIRMS]
    w = e[e["day"] >= t - pd.Timedelta(days=WINDOW)].groupby("ticker")[["grade", "target"]].sum()
    x = w.reindex(firms.index).fillna(0.0).div(firms, axis=0)
    i = A.index.get_loc(t)
    a = A[list(x.index)]
    for k, n in (("r1", 21), ("r3", 63), ("r12", 252)):
        x[k] = a.iloc[i] / a.iloc[i - n] - 1
    x = x.dropna().sort_index()
    r = x.rank(pct=True)
    raw = (r["grade"] + r["target"]) / 2
    dummies = pd.get_dummies(pd.Series([sector.get(c, "none") for c in x.index], index=x.index), dtype=float)
    X = np.column_stack([r[["r1", "r3", "r12"]].to_numpy(), dummies.to_numpy()])     # dummies hold the constant
    x["score"] = raw - X @ np.linalg.lstsq(X, raw.to_numpy(), rcond=None)[0]
    return x


def groups(score: pd.Series) -> tuple[list[str], list[str]]:
    order = sorted(score.index, key=lambda c: (round(score[c], 12), c))
    n = len(order) // 5
    return order[-n:], order[:n]


def panel(A, C, V, P, ev, members, sector, h=None) -> dict[pd.Timestamp, pd.DataFrame]:
    out = {}
    for t in month_ends(A.index):
        x = signal(ev, A, tradable(A, C, V, P, members[t], t), sector, t)
        i = A.index.get_loc(t)
        x["dollar"] = (C[x.index].iloc[i - 19: i + 1] * V[x.index].iloc[i - 19: i + 1]).median()
        out[t] = x
    return out


# ---------------------------------------------------------------- returns
def holding_returns(A: pd.DataFrame, dates: list[pd.Timestamp]) -> dict[pd.Timestamp, pd.Series]:
    """Close of the session after each month-end to the close of the session after the next one."""
    f, idx, out = A.ffill(), A.index, {}
    s = pd.Series(idx, index=idx).groupby(idx.to_period("M")).last()
    for t in dates:
        nxt = s.get(t.to_period("M") + 1)
        out[t] = f.iloc[idx.get_loc(nxt) + 1] / f.iloc[idx.get_loc(t) + 1] - 1
    return out


def spread(scores: dict, ret: dict, big: int | None = None) -> pd.Series:
    out = {}
    for t, x in scores.items():
        s = x["score"] if big is None else x.nlargest(big, "dollar")["score"]
        good, bad = groups(s)
        out[t] = ret[t][good].mean() - ret[t][bad].mean()
    return pd.Series(out)


def tstat(x: pd.Series | np.ndarray) -> float:
    x = np.asarray(x, dtype=float)
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x))))


def verdict(ls: pd.Series, large: pd.Series) -> dict:
    half = len(ls) // 2
    gates = {"t": tstat(ls), "first_half": float(ls.iloc[:half].mean() * 12), "second_half": float(ls.iloc[half:].mean() * 12),
             "largest_200": float(large.mean() * 12)}
    ok = min(gates["first_half"], gates["second_half"], gates["largest_200"]) > 0
    v = "PASS" if gates["t"] >= PASS_T and ok else "WATCH" if gates["t"] >= WATCH_T else "FAIL"
    return {"verdict": v, "annual": float(ls.mean() * 12), "months": len(ls), **gates}


def reference(p: dict, ret: dict, ls: pd.Series, large: pd.Series) -> dict:
    """Reported next to the verdict, never used for it."""
    top = pd.Series({t: ret[t][groups(x["score"])[0]].mean() - ret[t][x.index].mean() for t, x in p.items()})
    ic = pd.Series({t: x["score"].rank().corr(ret[t][x.index].rank()) for t, x in p.items()})
    return {"largest_200_t": tstat(large), "good_side_minus_average": float(top.mean() * 12), "good_side_t": tstat(top),
            "rank_correlation": float(ic.mean()), "rank_correlation_t": tstat(ic),
            "years": {str(y): round(float(v), 4) for y, v in ls.groupby(ls.index.year).sum().items()}}


# ---------------------------------------------------------------- commands
def check() -> int:
    data = load()
    A, ev, members, h = data[0], data[4], data[5], data[7]
    p = panel(*data)
    rows, prev = [], None
    for t, x in p.items():
        good = set(groups(x["score"])[0])
        snap = h[h["avail"] == h.loc[h["avail"] <= t, "avail"].max()].groupby("ticker")["pct"].sum()
        rows.append({"month": f"{t:%Y-%m}", "members": len(members[t]), "scored": len(x),
                     "weight": snap.reindex(x.index).sum() / 100, "any_target": (x["target"] != 0).mean(),
                     "any_grade": (x["grade"] != 0).mean(),
                     "new_in_top": 1 - len(good & prev) / len(good) if prev else np.nan})
        prev = good
    d = pd.DataFrame(rows).set_index("month")
    print(d.groupby(d.index.str[:4]).mean(numeric_only=True).round(3).to_string())
    print("months", len(d), "min scored", int(d["scored"].min()), "last price", A.index[-1].date(), "events", len(ev))
    print("same-day share", round((ev["day"].isin(A.index)).mean(), 3), "dropped targets", int((ev["target"] == 0).sum()))
    return 0


def placebo(n: int = 1000) -> int:
    data = load()
    p, rng = panel(*data), np.random.default_rng(20261223)
    ret = holding_returns(data[0], list(p))
    r = [(ret[t][x.index].to_numpy(), len(x) // 5) for t, x in p.items()]
    ls = np.empty((n, len(r)))
    for j, (y, k) in enumerate(r):
        for b in range(n):
            q = rng.permutation(len(y))
            ls[b, j] = y[q[-k:]].mean() - y[q[:k]].mean()
    t = ls.mean(1) / (ls.std(1, ddof=1) / np.sqrt(len(r)))
    print(json.dumps({"shuffles": n, "t_at_least_2.24": float((t >= PASS_T).mean()), "limit": 0.03,
                      "typical_annual_noise": float(ls.std(1, ddof=1).mean() * np.sqrt(12))}))
    return 0


def run() -> int:
    if RESULT.exists():
        raise SystemExit("already run once; the registered test is not repeated")
    from signals_long import committed
    code = committed()
    data = load()
    p = panel(*data)
    ret = holding_returns(data[0], list(p))
    ls, large = spread(p, ret), spread(p, ret, BIG)
    out = {"code": code, "history_sha256": hashlib.sha256(Path(os.environ["ANALYST_HISTORY"]).read_bytes()).hexdigest(),
           **verdict(ls, large)}
    out["reference"] = reference(p, ret, ls, large)
    RESULT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit({"check": check, "placebo": placebo, "run": run}[sys.argv[1]]())
