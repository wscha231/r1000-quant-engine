"""Do 153 published stock signals still work after 2006? Rules: prereg/LIBRARY_V1.md.

  python research/qqq_core/library_v1.py check     # coverage and the choice on data to 2006
  python research/qqq_core/library_v1.py run       # the registered test, once

Private input: LIBRARY_DIR with usa.csv, all.csv (JKP monthly factor returns, value weighted), clusters.csv, countries.csv.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

CHOICE, TEST = ("1963-07", "2006-12"), ("2007-01", "2024-12")
CHOOSE_T, MONTHS, LEG, COUNTRIES = 3.0, 240, 10, 5
RESULT = Path(__file__).resolve().parent / "results" / "library_v1.json"


def tstat(x: pd.Series) -> float:
    x = x.dropna()
    return float(x.mean() / x.std() * len(x) ** 0.5) if len(x) > 1 else float("nan")


def usa(d: pd.DataFrame) -> pd.DataFrame:
    return d.pivot(index="month", columns="name", values="ret").sort_index()


def abroad(d: pd.DataFrame, developed: set[str]) -> pd.DataFrame:
    """Average over the countries with enough stocks on both sides; a signal needs enough countries."""
    d = d[d.location.isin(developed - {"usa"}) & (d.n_stocks_min >= LEG)]
    g = d.groupby(["month", "name"]).ret.agg(["mean", "size"])
    return g["mean"].where(g["size"] >= COUNTRIES).unstack().sort_index()


def choose(us: pd.DataFrame) -> list[str]:
    p = us.loc[CHOICE[0]:CHOICE[1]]
    return sorted(k for k in p if p[k].count() >= MONTHS and tstat(p[k]) >= CHOOSE_T)


def combine(p: pd.DataFrame, names: list[str], cluster: pd.Series) -> pd.Series:
    """Average within each theme, then over the themes."""
    p = p.reindex(columns=names)
    return p.T.groupby(cluster.reindex(names).to_numpy()).mean().T.mean(axis=1)


def verdict(us: pd.Series, other: pd.Series) -> str:
    a, b, h = tstat(us), tstat(other), len(us) // 2
    if a >= 2 and b >= 2 and us.iloc[:h].mean() > 0 and us.iloc[h:].mean() > 0:
        return "PASS"
    return "WEAK" if a >= 1 and b >= 1 else "FAIL"


def load(folder: Path, last: str):
    """Nothing after `last` leaves this function."""
    def read(name, **k):
        d = pd.read_csv(folder / name, usecols=["location", "name", "n_stocks_min", "date", "ret"], **k)
        d["month"] = d.date.str[:7]
        return d[d.month <= last]
    c = pd.read_csv(folder / "clusters.csv").set_index("characteristic").cluster
    k = pd.read_csv(folder / "countries.csv")
    return usa(read("usa.csv")), abroad(read("all.csv"), set(k[k.group == "developed"].location)), c


def describe(x: pd.Series) -> dict:
    return {"annual_pct": round(1200 * x.mean(), 2), "t": round(tstat(x), 2), "months": int(x.count())}


def main(cmd: str) -> int:
    folder = Path(os.environ["LIBRARY_DIR"])
    us, other, cluster = load(folder, CHOICE[1] if cmd == "check" else TEST[1])
    names = choose(us)
    if cmd == "check":
        print("signals", us.shape[1], "chosen", len(names), "themes", cluster.reindex(names).value_counts().to_dict(), "without theme", cluster.reindex(names).isna().sum())
        print("abroad", other.shape, "chosen signals there", other.reindex(columns=names).loc["1990":].notna().any().sum(), other.index.min())
        print("choice period", describe(combine(us, names, cluster).loc[CHOICE[0]:]))
        return 0
    if RESULT.exists():
        raise SystemExit("already run once")
    a, b = (combine(p, names, cluster).loc[TEST[0]:TEST[1]] for p in (us, other))
    h, late = len(a) // 2, {k: p.reindex(columns=names).loc[TEST[0]:TEST[1]] for k, p in (("usa", us), ("abroad", other))}
    out = {"verdict": verdict(a, b), "chosen": names, "choice": describe(combine(us, names, cluster).loc[CHOICE[0]:CHOICE[1]]),
           "usa": describe(a), "usa_first_half": describe(a.iloc[:h]), "usa_second_half": describe(a.iloc[h:]), "abroad": describe(b),
           "abroad_first_half": describe(b.iloc[:h]), "abroad_second_half": describe(b.iloc[h:]),
           "signals_above_2": {k: int(sum(tstat(p[n]) >= 2 for n in names)) for k, p in late.items()},
           "themes": {c: {"signals": int((cluster.reindex(names) == c).sum())} | {k: describe(p[[n for n in names if cluster[n] == c]].mean(axis=1)) for k, p in late.items()}
                      for c in sorted(set(cluster.reindex(names)))},
           "inputs": {f: hashlib.sha256((folder / f).read_bytes()).hexdigest() for f in ("usa.csv", "all.csv", "clusters.csv", "countries.csv")}}
    RESULT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k not in ("inputs", "chosen")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
