"""Pre-registered 2016-2019 out-of-sample check of the Paper accounts (prereg/EXTEND_2016_V1.md).

  R1000_PRIVATE_DATA_DIR=<store> CLEAN_V2_OUT=<private out> python research/clean_v2/run_extend.py

Needs the private outputs of ext2016.py (identity map, S1 holdings with tickers, prices from 2014).
Writes aggregate metrics and the pre-registered verdicts to results/extend_2016_v1.json.
NAV files derive from licensed prices and stay in the private output folder.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bt  # noqa: E402
import ext2016 as ex  # noqa: E402
from paper import ACCOUNTS  # noqa: E402  (the running Paper accounts, single source)
from run_exposure import fixed_exposure  # noqa: E402

PREREG = "research/clean_v2/prereg/EXTEND_2016_V1.md"
START = "2016-02-29"
OOS_END = "2019-12-31"
REPRO = ("2019-12-31", "2026-12-18")
REPRO_SOURCE = HERE / "results" / "quality_issuance_v1.json"
REPRO_TOL = 0.01
COST = 0.0025
MDD_LIMIT = -0.30
STRESS = {"feb_2018": ("2018-01-26", "2018-02-08"), "q4_2018": ("2018-09-20", "2018-12-24")}
RESULT = HERE / "results" / "extend_2016_v1.json"


def run_kwargs(acct: dict) -> dict:
    return {k: acct[k] for k in ("n", "keep", "stop", "sector_cap")}


def window(nav: pd.Series, a: str, b: str) -> pd.Series:
    w = nav[(nav.index >= a) & (nav.index <= b)]
    return w / w.iloc[0]


def years(nav: pd.Series) -> dict:
    yr = nav.resample("YE").last()
    first = nav.iloc[0]
    out = {}
    for d, v in yr.items():
        out[str(d.year)] = float(v / first - 1)
        first = v
    return out


def stress(nav: pd.Series) -> dict:
    out = {}
    for k, (a, b) in STRESS.items():
        w = nav[(nav.index >= a) & (nav.index <= b)]
        out[k] = {"return": float(w.iloc[-1] / w.iloc[0] - 1), "mdd": float((w / w.cummax() - 1).min())}
    return out


def pcw(h: pd.DataFrame, A: pd.DataFrame, a: str, b: str) -> pd.Series:
    """Priced constituents held at IWB weights, reset only when a new list becomes available."""
    days = A.index[(A.index >= a) & (A.index <= b)]
    R = A.ffill().pct_change(fill_method=None)
    snaps = sorted(h["avail"].unique())
    nav, w, cur, out = 1.0, pd.Series(dtype=float), None, []
    for d in days:
        i = A.index.get_loc(d)
        if len(w):
            r = R.iloc[i].reindex(w.index).fillna(0.0)
            v = w * (1 + r)
            nav *= v.sum()
            w = v / v.sum()
        last = max((s for s in snaps if s <= d), default=None)
        if last is not None and last != cur:
            snap = h[h["avail"] == last]
            pct = snap.groupby("ticker")["pct"].sum()
            pct = pct[[t in A.columns and np.isfinite(A[t].iloc[i]) for t in pct.index]]
            w, cur = pct / pct.sum(), last
        out.append((d, nav))
    return pd.Series(dict(out))


def metrics(nav: pd.Series, bench: dict) -> dict:
    return {k: float(v) for k, v in bt.metrics(nav, bench).items()}


def verdict(m: dict, spy_cagr: float, bias: float) -> str:
    if m["mdd"] < MDD_LIMIT:
        return "FAIL"
    if m["cagr"] - max(bias, 0.0) > spy_cagr:
        return "CONSISTENT"
    if m["cagr"] > spy_cagr:
        return "UNCERTAIN"
    return "WEAK"


# The original result records the SHA-256 of the ordered 14-file byte stream.
# Pin it independently of the mutable result (never trust a fresh result as its own input).
S1_DIGEST = "0ee7086a0d6c814edba4aeb0bcd0608febdc4dfaee15b9a5b85c99469040dac8"
S1_LISTS = [str(d.date()) for d in pd.date_range("2015-12-31", "2019-03-31", freq="QE")]


def s1_hash(folder: str | None = None) -> str:
    """SHA-256 of the 14 S1 quarterly lists. Fails closed (EXTEND_2016_V1 section 7): no verdict
    is published unless every pre-registered list is present and non-empty."""
    p = folder if folder is not None else os.environ.get("EXT2016_S1")
    if not p:
        raise SystemExit("BLOCKED: set EXT2016_S1 to the S1 bundle folder; source provenance is required")
    files = sorted(Path(p).glob("20*.csv"))
    names = [f.stem for f in files]
    if names != S1_LISTS or any(not f.is_file() or f.stat().st_size == 0 for f in files):
        missing = sorted(set(S1_LISTS) - set(names))
        raise SystemExit(f"BLOCKED: S1 folder must hold the {len(S1_LISTS)} non-empty quarterly lists "
                         f"{S1_LISTS[0]}..{S1_LISTS[-1]} (missing {missing}, extra "
                         f"{sorted(set(names) - set(S1_LISTS))})")
    h = hashlib.sha256()
    for f in files:
        raw = f.read_bytes()
        try:
            rows = csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
            header = next(rows, [])
            if len(header) < 2 or not any(
                    len(row) == len(header) and any(v.strip() for v in row) for row in rows):
                raise SystemExit("BLOCKED: S1 list lacks holdings rows")
        except (UnicodeError, csv.Error) as exc:
            raise SystemExit("BLOCKED: unreadable S1 list") from exc
        h.update(raw)
    if h.hexdigest() != S1_DIGEST:
        raise SystemExit("BLOCKED: quarterly list contents differ from the frozen S1 source")
    return h.hexdigest()


def main() -> int:
    source_sha = s1_hash()                # before any work: no provenance, no result
    h, A, C, V = ex.load()
    dgs10 = bt.macro()
    bt.sectors = ex.sector_map            # adds SEC sectors for extension tickers
    end = str(A.index.max().date())
    print(f"prices {A.index.min().date()}..{end}  stocks {A.shape[1] - len(bt.ETFS)}", flush=True)
    bench = {b: A[b] for b in ("SPY", "QQQ")}
    build = json.loads(ex.BUILD_FILE.read_text()) if ex.BUILD_FILE.exists() else {}

    # 1. reproduction of the existing period on the new price folder
    base = json.loads(REPRO_SOURCE.read_text())["metrics"]
    repro, repro_ok = {}, True
    keep = A.index <= REPRO[1]
    full_P = bt.AS_TRADED
    bt.AS_TRADED = full_P.loc[keep]
    Ar, Cr, Vr = A.loc[keep], C.loc[keep], V.loc[keep]
    for acct, cfg in ACCOUNTS.items():
        with fixed_exposure(cfg.get("exposure")):
            nv, _, _, _ = bt.run(h, Ar, Cr, Vr, dgs10, start=REPRO[0], cost_stock=COST, cost_etf=COST,
                                 name=f"repro_{acct}", **run_kwargs(cfg))
        new = bt.metrics(nv.nav, {})["cagr"]
        old = base[acct]["B"]["full"]["cagr"]
        repro[acct] = {"cagr_new": float(new), "cagr_reference": float(old), "diff": float(new - old)}
        repro_ok &= abs(new - old) <= REPRO_TOL
        print(f"repro {acct:12s} {new:.2%} vs {old:.2%}", flush=True)
    bt.AS_TRADED = full_P

    # 2. benchmarks and survivorship measurement on the out-of-sample window
    oos = {}
    for b in ("SPY", "QQQ", "IWB"):
        nv = window(A[b].dropna(), START, OOS_END)
        cont = A[b].dropna()
        cont = cont[cont.index >= START] / cont[cont.index >= START].iloc[0]
        oos[b] = {"oos": metrics(nv, bench), "years": years(nv), "stress": stress(nv),
                  "continuous": metrics(cont, bench)}
    pc = pcw(h, A, START, OOS_END)
    oos["PCW"] = {"oos": metrics(pc, bench), "years": years(pc)}
    bias = oos["PCW"]["oos"]["cagr"] - oos["IWB"]["oos"]["cagr"]
    # every eligible candidate, equal weight (n and keep above any universe size)
    cut = A.index <= OOS_END
    bt.AS_TRADED = full_P.loc[cut]
    nv_pew, _, _, _ = bt.run(h, A.loc[cut], C.loc[cut], V.loc[cut], dgs10, start=START, cost_stock=COST,
                             cost_etf=COST, n=5000, keep=5000, name="pew")
    bt.AS_TRADED = full_P
    pew = window(nv_pew.nav, START, OOS_END)
    oos["PEW"] = {"oos": metrics(pew, bench), "years": years(pew)}
    print(f"bias PCW-IWB {bias:+.2%}/yr  SPY {oos['SPY']['oos']['cagr']:.2%}  "
          f"PEW {oos['PEW']['oos']['cagr']:.2%}", flush=True)

    # candidate counts (after the $5, liquidity and history filters) at the out-of-sample month-ends
    days = A.index[(A.index >= START) & (A.index <= OOS_END)]
    ends = sorted(pd.Series(days, index=days).groupby([days.year, days.month]).max())
    counts = [len(bt.stock_scores(A, C, V, bt.membership_at(h, d)[0], d)) for d in ends]
    eligible = {"month_ends": len(ends), "min": int(min(counts)), "median": float(np.median(counts)),
                "max": int(max(counts))}

    # 3. the three accounts
    accounts, decision = {}, {}
    spy = oos["SPY"]["oos"]["cagr"]
    for acct, cfg in ACCOUNTS.items():
        with fixed_exposure(cfg.get("exposure")):
            nv, tr, lg, _ = bt.run(h, A, C, V, dgs10, start=START, cost_stock=COST, cost_etf=COST,
                                   name=f"ext_{acct}", **run_kwargs(cfg))
        nv.to_csv(bt.OUT / f"nav_extend_{acct}.csv")
        w = window(nv.nav, START, OOS_END)
        m = metrics(w, bench)
        trw = tr[(tr.date >= START) & (tr.date <= OOS_END)]
        yrs = (w.index[-1] - w.index[0]).days / 365.25
        stops = [s for s in lg.attrs.get("stops", []) if str(s[0].date()) <= OOS_END]
        accounts[acct] = {
            "oos": m, "years": years(w), "stress": stress(w),
            "excess_cagr_vs_spy": m["cagr"] - spy,
            "excess_cagr_vs_pew": m["cagr"] - oos["PEW"]["oos"]["cagr"],
            "bias_adjusted_cagr": m["cagr"] - max(bias, 0.0),
            "stops": len(stops), "turnover_per_year": float((trw.w_to - trw.w_from).abs().sum() / 2 / yrs),
            "continuous": metrics(nv.nav, bench),
            "stale_held_days": len(lg.attrs.get("stale_held", [])),
            "deferred": len(lg.attrs.get("deferred", [])),
        }
        decision[acct] = verdict(m, spy, bias)
        print(f"{acct:12s} OOS CAGR {m['cagr']:.2%} MDD {m['mdd']:.2%} Sharpe {m['sharpe']:.2f} -> "
              f"{decision[acct]} | continuous {accounts[acct]['continuous']['cagr']:.2%}", flush=True)
    insample = {a: base[a]["B"]["full"]["cagr"] for a in ACCOUNTS}
    order_in = sorted(insample, key=insample.get, reverse=True)
    order_oos = sorted(accounts, key=lambda a: accounts[a]["oos"]["cagr"], reverse=True)

    out = {"prereg": PREREG, "start": START, "oos_end": OOS_END, "end": end, "cost_per_side": COST,
           "data": {"s1_csv_sha256": source_sha, "identity_and_prices": build},
           "reproduction": {"window": list(REPRO), "tolerance": REPRO_TOL, "ok": bool(repro_ok),
                            "accounts": repro},
           "survivorship": {"pcw_minus_iwb_cagr": bias},
           "eligible_candidates_oos": eligible,
           "decision": decision if repro_ok else {a: "NOT_INTERPRETED_REPRO_FAILED" for a in decision},
           "ordering": {"in_sample": order_in, "out_of_sample": order_oos, "same": order_in == order_oos},
           "accounts": accounts, "benchmarks": oos}
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    RESULT.write_text(json.dumps(out, indent=1, default=float) + "\n")
    print(json.dumps({"decision": out["decision"], "repro_ok": bool(repro_ok), "bias": bias}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
