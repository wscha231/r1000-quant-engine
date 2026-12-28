"""Do the holdings of concentrated managers (SEC Form 13F) pick better large US stocks? Rules: prereg/INSTITUTIONS_V1.md.

  python research/qqq_core/institutions_v1.py build <zip folder>   # SEC data sets -> holdings of concentrated managers
  python research/qqq_core/institutions_v1.py check                # coverage only, no signal-return relation
  python research/qqq_core/institutions_v1.py run                  # the registered test, once

Universe, returns, groups, t value and verdict are analyst_v1's. Private inputs: R1000_PRIVATE_DATA_DIR and
INSTITUTIONS_DIR (output of build).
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
sys.path.insert(0, str(HERE))
import analyst_v1 as base  # noqa: E402

MIN_POS, MAX_POS, TOP = 10, 100, 5            # positions of a concentrated manager; its largest positions
DEADLINE = pd.Timedelta(days=46)              # 13F is due 45 days after the quarter ends
MIN_HOLDERS = 5
MIN_STOCKS = 0.5                              # at least half of the reported value in index stocks we can identify
RESULT = HERE / "results" / "institutions_v1_corrected.json"    # institutions_v1.json is the run before the erratum


# ---------------------------------------------------------------- SEC data sets
def reduce_zip(path: Path, out: Path) -> tuple[str, int, int]:
    """Original 13F-HR filings with 10-100 long share positions, one row per filing and CUSIP; and a list of all originals."""
    dst = out / f"{path.stem}.parquet"
    with zipfile.ZipFile(path) as z:
        name = {Path(n).name.upper(): n for n in z.namelist()}
        sub = pd.read_csv(z.open(name["SUBMISSION.TSV"]), sep="\t", dtype=str)
        sub = sub[sub["SUBMISSIONTYPE"] == "13F-HR"].set_index("ACCESSION_NUMBER")
        sub = pd.DataFrame({"cik": sub["CIK"], "period": pd.to_datetime(sub["PERIODOFREPORT"], format="%d-%b-%Y"),
                            "filed": pd.to_datetime(sub["FILING_DATE"], format="%d-%b-%Y")}).rename_axis("accession")
        parts = []
        for c in pd.read_csv(z.open(name["INFOTABLE.TSV"]), sep="\t", chunksize=500_000, quoting=3, on_bad_lines="skip",
                             usecols=["ACCESSION_NUMBER", "CUSIP", "VALUE", "SSHPRNAMTTYPE", "PUTCALL"],
                             dtype={"ACCESSION_NUMBER": str, "CUSIP": str, "SSHPRNAMTTYPE": str, "PUTCALL": str}):
            c = c[(c["SSHPRNAMTTYPE"] == "SH") & c["PUTCALL"].isna() & c["ACCESSION_NUMBER"].isin(sub.index)]
            c = c.assign(CUSIP=c["CUSIP"].str.upper().str.strip().str.zfill(9), VALUE=pd.to_numeric(c["VALUE"], errors="coerce"))
            parts.append(c.groupby(["ACCESSION_NUMBER", "CUSIP"], as_index=False)["VALUE"].sum())
    d = pd.concat(parts).groupby(["ACCESSION_NUMBER", "CUSIP"], as_index=False)["VALUE"].sum()
    d = d[d["VALUE"] > 0]
    n = d.groupby("ACCESSION_NUMBER")["CUSIP"].transform("size")
    d = d[(n >= MIN_POS) & (n <= MAX_POS)]
    d["weight"] = d["VALUE"] / d.groupby("ACCESSION_NUMBER")["VALUE"].transform("sum")
    d["rank"] = d.groupby("ACCESSION_NUMBER")["VALUE"].rank(ascending=False, method="first").astype(int)
    d = d.join(sub, on="ACCESSION_NUMBER").rename(columns={"ACCESSION_NUMBER": "accession", "CUSIP": "cusip"})
    d = d[["accession", "cik", "period", "filed", "cusip", "weight", "rank"]]
    (out / "filings").mkdir(exist_ok=True)
    sub.reset_index().to_parquet(out / "filings" / dst.name)
    d.to_parquet(dst)
    return path.name, d["cik"].nunique(), len(d)


def build(folder: Path) -> int:
    out = Path(os.environ["INSTITUTIONS_DIR"])
    out.mkdir(parents=True, exist_ok=True)
    todo = [p for p in sorted(folder.glob("*.zip")) if not (out / f"{p.stem}.parquet").exists()]
    with ProcessPoolExecutor(3) as ex:
        for r in ex.map(reduce_zip, todo, [out] * len(todo)):
            print(*r, flush=True)
    return 0


def load_holdings() -> pd.DataFrame:
    """First original filing per manager and quarter, on or before a year after the quarter; dropped if not concentrated.

    The first is chosen among all originals, whatever their number of positions. Same day: lowest accession number."""
    src = Path(os.environ["INSTITUTIONS_DIR"])
    s = pd.concat([pd.read_parquet(p) for p in sorted((src / "filings").glob("*.parquet"))])
    s = s[(s["filed"] > s["period"]) & (s["filed"] <= s["period"] + pd.Timedelta(days=365))]
    first = s.sort_values(["filed", "accession"]).drop_duplicates(["cik", "period"])["accession"]
    d = pd.concat([pd.read_parquet(p) for p in sorted(src.glob("*.parquet"))])
    return d[d["accession"].isin(first)].drop_duplicates(["accession", "cusip"]).reset_index(drop=True)


def tickers() -> dict[str, str]:
    """CUSIP -> ticker, only where the clean_v2 price check verified the pair."""
    import ext2016
    a = pd.read_csv(ext2016.MAP, dtype=str)
    b = pd.read_csv(ext2016.MAP_FILE, dtype=str)
    out = dict(b.loc[b["status"] == "verified", ["cusip", "ticker"]].to_numpy())
    return out | dict(a.loc[a["status"] == "verified", ["security_key", "ticker"]].to_numpy())


# ---------------------------------------------------------------- signal
def quarter_for(t: pd.Timestamp) -> pd.Timestamp:
    """Newest quarter whose filing deadline passed before t."""
    q = pd.offsets.QuarterEnd().rollback(t.normalize())
    while q + DEADLINE >= t:
        q -= pd.offsets.QuarterEnd()
    return q


def parts(held: pd.DataFrame, t: pd.Timestamp) -> pd.DataFrame:
    """Per ticker: net new holders and share of top-5 positions among managers that filed both quarters before t."""
    q = quarter_for(t)
    now = held[(held["period"] == q) & (held["filed"] < t)]
    old = held[(held["period"] == q - pd.offsets.QuarterEnd()) & (held["filed"] < t)]
    both = set(now["cik"]) & set(old["cik"])
    now, old = now[now["cik"].isin(both)], old[old["cik"].isin(both)]
    a, b = set(zip(now["cik"], now["ticker"])), set(zip(old["cik"], old["ticker"]))
    n_now, n_old = now.groupby("ticker")["cik"].nunique(), old.groupby("ticker")["cik"].nunique()
    new = pd.Series([k[1] for k in a - b], dtype=object).value_counts()
    gone = pd.Series([k[1] for k in b - a], dtype=object).value_counts()
    top = now[now["rank"] <= TOP].groupby("ticker")["cik"].nunique()
    x = pd.DataFrame({"now": n_now, "old": n_old, "new": new, "gone": gone, "top": top}).fillna(0.0)
    holders = pd.concat([now, old]).groupby("ticker")["cik"].nunique()       # held it in at least one of the two quarters
    x = x[holders.reindex(x.index) >= MIN_HOLDERS]
    return pd.DataFrame({"flow": (x["new"] - x["gone"]) / x[["now", "old"]].mean(axis=1),
                         "conviction": x["top"] / x["now"].clip(lower=1)})


def signal(held, A, C, V, names, sector, t) -> pd.DataFrame:
    x = parts(held, t)
    x = x.reindex([c for c in names if c in x.index])
    i = A.index.get_loc(t)
    a = A[list(x.index)]
    for k, n in (("r1", 21), ("r3", 63), ("r12", 252)):
        x[k] = a.iloc[i] / a.iloc[i - n] - 1
    x["dollar"] = (C[x.index].iloc[i - 19: i + 1] * V[x.index].iloc[i - 19: i + 1]).median()
    x = x.dropna().sort_index()
    r = x.rank(pct=True)
    raw = (r["flow"] + r["conviction"]) / 2
    dummies = pd.get_dummies(pd.Series([sector.get(c, "none") for c in x.index], index=x.index), dtype=float)
    X = np.column_stack([r[["r1", "r3", "r12", "dollar"]].to_numpy(), dummies.to_numpy()])
    x["score"] = raw - X @ np.linalg.lstsq(X, raw.to_numpy(), rcond=None)[0]
    return x


def panel(data, held) -> dict[pd.Timestamp, pd.DataFrame]:
    A, C, V, P, _, members, sector, _ = data
    return {t: signal(held, A, C, V, base.tradable(A, C, V, P, members[t], t), sector, t) for t in base.month_ends(A.index)}


def inputs():
    data, held = base.load(with_events=False), load_holdings()
    held["ticker"] = held["cusip"].map(tickers())
    held = held.dropna(subset=["ticker"])
    held = held[held.groupby(["cik", "period"])["weight"].transform("sum") >= MIN_STOCKS]
    held = held.sort_values("rank").drop_duplicates(["cik", "period", "ticker"])
    managers = held.groupby("period")["cik"].nunique()
    return data, held, managers


def check() -> int:
    data, held, managers = inputs()
    p, rows, prev = panel(data, held), [], None
    for t, x in p.items():
        good = set(base.groups(x["score"])[0])
        rows.append({"month": f"{t:%Y-%m}", "scored": len(x), "managers": int(managers.get(quarter_for(t), 0)),
                     "any_flow": (x["flow"] != 0).mean(), "any_top5": (x["conviction"] > 0).mean(),
                     "new_in_top": 1 - len(good & prev) / len(good) if prev else np.nan})
        prev = good
    d = pd.DataFrame(rows).set_index("month")
    print(d.groupby(d.index.str[:4]).mean(numeric_only=True).round(3).to_string())
    print("months", len(d), "min scored", int(d["scored"].min()))
    return 0


def run() -> int:
    if RESULT.exists():
        raise SystemExit("already run once; the registered test is not repeated")
    from signals_long import committed
    code = committed()
    data, held, _ = inputs()
    p = panel(data, held)
    ret = base.holding_returns(data[0], list(p))
    ls, large = base.spread(p, ret), base.spread(p, ret, base.BIG)
    out = {"code": code, **base.verdict(ls, large), "reference": base.reference(p, ret, ls, large)}
    RESULT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    if sys.argv[1] == "build":
        raise SystemExit(build(Path(sys.argv[2])))
    raise SystemExit({"check": check, "run": run}[sys.argv[1]]())
