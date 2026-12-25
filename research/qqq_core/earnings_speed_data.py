"""Release table of earnings_speed.py. Rules: prereg/EARNINGS_SPEED_V1.md. RESEARCH ONLY. Nothing here is published.

  python research/qqq_core/earnings_speed_data.py releases <submissions.zip>   # SEC bulk file -> releases.parquet
  python research/qqq_core/earnings_speed_data.py build <last day>             # -> ev_<year>.parquet, A_<year>.parquet

Private inputs: those of masters_v1.py and <store>/leaders_v1/fundamentals.parquet (leaders_data.py build).
"""
from __future__ import annotations

import json
import os
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "clean_v2")]
ITEMS = ("rev", "ni", "op")
SLOW = 50                       # days from the release to the first filed figure


def folder() -> Path:
    return Path(os.environ["EARNINGS_SPEED_DIR"])


def accounts() -> pd.DataFrame:
    return pd.read_parquet(Path(os.environ["R1000_PRIVATE_DATA_DIR"]) / "leaders_v1" / "fundamentals.parquet")


def _releases(a: tuple[str, list[str]]) -> list[tuple]:
    out = []
    with zipfile.ZipFile(a[0]) as z:
        have = set(z.namelist())
        for c in a[1]:
            if f"CIK{c}.json" not in have:
                continue
            f = json.loads(z.read(f"CIK{c}.json"))["filings"]
            for r in [f["recent"]] + [json.loads(z.read(x["name"])) for x in f["files"]]:
                out += [(c, when) for form, item, when in zip(r["form"], r["items"], r["acceptanceDateTime"]) if form == "8-K" and "2.02" in (item or "")]
    return out


def releases(path: str) -> None:
    """Every 8-K with item 2.02 (results of operations) and the New York time it was accepted."""
    ciks = sorted(accounts().cik.unique())
    with ProcessPoolExecutor(4) as ex:
        d = pd.DataFrame(sum(ex.map(_releases, [(path, ciks[k::32]) for k in range(32)]), []), columns=["cik", "at"]).drop_duplicates()
    d["at"] = pd.to_datetime(d["at"]).dt.tz_convert("America/New_York").dt.tz_localize(None).astype("datetime64[ns]")
    d.sort_values(["cik", "at"]).to_parquet(folder() / "releases.parquet", index=False)
    print(len(d), d.cik.nunique())


def before(f: pd.DataFrame, k: str) -> np.ndarray:
    """Value of column k one quarter earlier."""
    a = f[["cik", "end"]].assign(key=f.end - pd.Timedelta(days=91), row=range(len(f))).sort_values("key")
    b = f[["cik", "end", k]].rename(columns={"end": "e0", k: "v"}).sort_values("e0")
    z = pd.merge_asof(a, b, left_on="key", right_on="e0", by="cik", direction="nearest", tolerance=pd.Timedelta(days=12))
    return z.sort_values("row").v.to_numpy()


def quarters(f: pd.DataFrame) -> pd.DataFrame:
    """d_: the quarter against the same quarter a year ago, over a quarter of the trailing year's revenue before it.

    A change of the trailing year is this quarter minus the same quarter of last year. ac_: the step in d_ from the last quarter."""
    f = f.sort_values(["cik", "end"]).drop_duplicates(["cik", "end"]).reset_index(drop=True)
    o, base = f[["cik", "end"]].copy(), before(f, "rev")
    base = np.where(base > 0, base, np.nan)
    f["rev"] = f.rev.where(f.rev > 0)
    for k in ITEMS:
        o["d_" + k], o["a_" + k] = 4 * (f[k].to_numpy() - before(f, k)) / base, pd.to_datetime(f["a_" + k])
    for k in ITEMS:
        o["ac_" + k] = o["d_" + k].to_numpy() - before(o, "d_" + k)
    return o


def reaction_day(at: pd.Series, cal: pd.DatetimeIndex) -> np.ndarray:
    """First session that closes after the release (16:00 New York)."""
    day = at.dt.normalize()
    i = cal.searchsorted(day.fillna(pd.Timestamp("2100-01-01")))
    session = (i < len(cal)) & (cal[np.minimum(i, len(cal) - 1)] == day)
    return i + (session & (at - day >= pd.Timedelta(hours=16)).to_numpy())


def build(last: str) -> None:
    import analyst_v1 as base
    import bt
    import masters_v1 as m
    end = pd.Timestamp(last)
    A, C, V, P, _, _, _, h = base.load(with_events=False)
    A, C, V, P, h = A[:end], C[:end], V[:end], P[:end], h[h.avail <= end]
    cal, col = A.index, {c: k for k, c in enumerate(A.columns)}
    o = quarters(accounts())
    o = o[o.end >= "2014-12-01"].assign(key=lambda d: d.end + pd.Timedelta(days=8)).sort_values("key")
    q = pd.merge_asof(o, pd.read_parquet(folder() / "releases.parquet").sort_values("at"), left_on="key", right_on="at", by="cik",
                      direction="forward", tolerance=pd.Timedelta(days=82))
    for k in ITEMS:
        q.loc[(q["a_" + k] - q["at"]).dt.days > SLOW, ["d_" + k, "ac_" + k]] = np.nan
    q["i"] = reaction_day(q["at"], cal)
    ticker: dict[str, list] = {}
    for c, k in m.cik_map().items():
        if c in col and c not in bt.ETFS:
            ticker.setdefault(k, []).append(c)
    member = {t.to_period("M"): set(bt.membership_at(h, t)[0]) for t in pd.Series(cal, cal).groupby(cal.to_period("M")).last() if t >= pd.Timestamp("2016-01-29")}
    L = A.ffill()
    v, price, money, seen, bench = L.to_numpy(), P.to_numpy(), (C * V).rolling(20).median().to_numpy(), A.notna().cumsum().to_numpy(), col["QQQ"]
    out = []
    for e in q.itertuples():
        i = e.i
        names = member.get(cal[i].to_period("M") - 1, ()) if 260 <= i < len(cal) - 1 else ()
        names = [c for c in ticker.get(e.cik, []) if c in names]
        if not names:
            continue
        name = max(names, key=lambda c: np.nan_to_num(money[i, col[c]]))
        k = col[name]
        if price[i, k] >= 5 and money[i, k] >= 20e6 and seen[i, k] >= 260 and np.isfinite(A.iat[i, k]):
            out.append((name, e.cik, e.end, e.at, cal[i], i, e.d_rev, e.d_ni, e.d_op, e.ac_rev, e.ac_ni, e.ac_op,
                        v[i + 1, k] / v[i - 1, k] - v[i + 1, bench] / v[i - 1, bench]))
    x = pd.DataFrame(out, columns="name cik end at day i d_rev d_ni d_op ac_rev ac_ni ac_op react".split())
    x = x.sort_values(["i", "name"]).drop_duplicates(["cik", "end"]).reset_index(drop=True)
    x.to_parquet(folder() / f"ev_{end.year}.parquet")
    L.to_parquet(folder() / f"A_{end.year}.parquet")
    print(len(x), x.groupby(x.day.dt.year).size().to_dict(), x[["d_rev", "d_ni", "ac_rev", "ac_ni"]].notna().mean().round(2).to_dict())


if __name__ == "__main__":
    {"releases": releases, "build": build}[sys.argv[1]](sys.argv[2])
