"""2016-2019 extension data for the out-of-sample check (prereg/EXTEND_2016_V1.md).

  R1000_PRIVATE_DATA_DIR=<store> EXT2016_S2=<folder with S2_joined.private.csv> \\
      python research/clean_v2/ext2016.py figi|prices|verify|sectors|all

Steps (each reads the previous step's private output):
  figi     OpenFIGI tickers for the S2 CUSIPs the current map has not verified.
  prices   Fresh Yahoo daily history from 2014-06-01 for every candidate, verified ticker and ETF.
  verify   Price check of each candidate against IWB value / shares at the S1 quarter ends.
  sectors  FF12 sector from SEC for passing tickers missing in sec_company_profile.csv.

Everything this writes holds CUSIPs, holdings or licensed prices, so it goes under the private
store (<store>/ext2016/ and <store>/prices_yahoo_ext/) and never into the repository.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import requests

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bt  # noqa: E402

sys.path.insert(0, str(bt.DS / "collectors"))
from common import get_with_retry, sec_session, security_key  # noqa: E402
from openfigi_cusip_map import candidates as figi_candidates  # noqa: E402
from sec_company_profile import ff12  # noqa: E402
from verify_identifiers import MAX_STALE_DAYS, MIN_MATCH_SHARE, TOLERANCE, raw_close  # noqa: E402

STORE = bt.PRIV / "ext2016"
PRICES = bt.PRIV / "prices_yahoo_ext"
FIGI_CACHE = STORE / "openfigi_raw.private.json"
CAND_FILE = STORE / "candidates.private.csv"
MAP_FILE = STORE / "ticker_map.private.csv"
HOLD_FILE = STORE / "holdings_ticker.private.csv"
SECTOR_FILE = STORE / "sectors_added.csv"
BUILD_FILE = STORE / "build.json"
PUBLIC_FIGI = bt.DS / "public" / "identifiers" / "openfigi_cusip_raw.json"
MAP = bt.DS / "public" / "identifiers" / "cusip_ticker_map.csv"
PRICE_START = "2014-06-01"
BASE_SECTORS = bt.sectors          # kept: run_extend replaces bt.sectors with sector_map
KEEP_STATUS = ("AGREE", "ONE")


def s2_dir() -> Path:
    p = os.environ.get("EXT2016_S2")
    if not p:
        raise SystemExit("set EXT2016_S2 to the folder holding S2_joined.private.csv")
    return Path(p)


def holdings(path: Path | None = None) -> pd.DataFrame:
    """S1 common-stock rows with the S2 CUSIP. pct is the share of each list's common-stock total."""
    j = pd.read_csv(path or (s2_dir() / "S2_joined.private.csv"), dtype=str)
    j["value"] = j["value_usd"].astype(float)
    j["shares_n"] = j["shares"].astype(float)
    j["pct"] = j["value"] / j.groupby("asof")["value"].transform("sum") * 100
    j["as_of"] = pd.to_datetime(j["asof"])
    j["avail"] = pd.to_datetime(j["available_from"])
    j["keep"] = j["status"].isin(KEEP_STATUS) & j["key_candidate"].notna()
    j["cusip"] = j["key_candidate"].fillna("").str.upper()
    return j


def verified_map() -> dict[str, str]:
    m = pd.read_csv(MAP, dtype=str)
    m = m[m["status"] == "verified"]
    return dict(zip(m["security_key"], m["ticker"]))


# ---------------------------------------------------------------- figi
def _figi_post(jobs: list[dict]) -> list:
    headers = {"Content-Type": "application/json"}
    if os.environ.get("OPENFIGI_API_KEY"):
        headers["X-OPENFIGI-APIKEY"] = os.environ["OPENFIGI_API_KEY"]
    for _ in range(8):
        r = requests.post("https://api.openfigi.com/v3/mapping", headers=headers, timeout=60, json=jobs)
        if r.status_code == 429:
            time.sleep(20)
            continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError("OpenFIGI kept answering 429")


def _figi_rows(res: dict) -> list | dict:
    rows = res.get("data") or []
    us = [x for x in rows if x.get("exchCode") == "US"] or rows
    if not us:
        return {"error": res.get("error") or res.get("warning", "no_match")}
    return [{k: x.get(k) for k in ("ticker", "name", "exchCode", "securityType", "compositeFIGI")} for x in us[:3]]


def figi(cusips: list[str]) -> dict:
    """CUSIP lookup, then CINS for foreign-issuer numbers (first character a letter) with no match."""
    STORE.mkdir(parents=True, exist_ok=True)
    cache = json.loads(FIGI_CACHE.read_text()) if FIGI_CACHE.exists() else {}
    public = json.loads(PUBLIC_FIGI.read_text()) if PUBLIC_FIGI.exists() else {}
    for c in cusips:
        if c not in cache and isinstance(public.get(c), list):
            cache[c] = public[c]
    # A batch whose answer comes back short leaves names uncached: the second CUSIP pass retries them.
    for id_type in ("ID_CUSIP", "ID_CUSIP", "ID_CINS"):
        if id_type == "ID_CUSIP":
            todo = [c for c in cusips if c not in cache]
        else:
            todo = [c for c in cusips if c[:1].isalpha() and not isinstance(cache.get(c), list)
                    and not cache.get(c, {}).get("cins_tried")]
        for i in range(0, len(todo), 10):
            batch = todo[i:i + 10]
            res = _figi_post([{"idType": id_type, "idValue": c} for c in batch])
            if len(res) != len(batch):
                continue
            for c, r in zip(batch, res):
                v = _figi_rows(r)
                if id_type == "ID_CINS" and isinstance(v, dict):
                    v = {**cache.get(c, {}), "cins_tried": True}
                cache[c] = v
            FIGI_CACHE.write_text(json.dumps(cache, indent=0, sort_keys=True))
            time.sleep(2.6)            # anonymous limit: 25 requests per minute
    return {c: cache.get(c, {"error": "no_answer"}) for c in cusips}


def build_candidates(j: pd.DataFrame) -> pd.DataFrame:
    """One row per CUSIP: ordered candidate tickers (verified map, OpenFIGI, S2 hint)."""
    vm = verified_map()
    keys = sorted(set(j.loc[j["keep"], "cusip"]))
    need = [c for c in keys if c not in vm]
    cache = figi(need)
    fc = figi_candidates(cache).set_index("security_key") if cache else pd.DataFrame()
    hint = (j[j["keep"]].dropna(subset=["retrospective_ticker_hint"])
            .groupby("cusip")["retrospective_ticker_hint"].agg(lambda s: list(dict.fromkeys(s))))
    rows = []
    for c in keys:
        cands, srcs = [], []
        if c in vm:
            cands.append(vm[c]); srcs.append("map")
        if c in fc.index and fc.loc[c, "candidates"]:
            for t in str(fc.loc[c, "candidates"]).split("|"):
                cands.append(t); srcs.append("figi")
        for t in hint.get(c, []):
            cands.append(str(t).replace(".", "-")); srcs.append("hint")
        seen, oc, os_ = set(), [], []
        for t, s in zip(cands, srcs):
            if t and t not in seen:
                seen.add(t); oc.append(t); os_.append(s)
        rows.append({"cusip": c, "candidates": "|".join(oc), "sources": "|".join(os_)})
    out = pd.DataFrame(rows)
    out.to_csv(CAND_FILE, index=False)
    return out


# ---------------------------------------------------------------- prices
def fetch_prices(tickers: list[str]) -> dict:
    from yahoo_prices import download
    PRICES.mkdir(parents=True, exist_ok=True)
    end = (date.today() + timedelta(days=1)).isoformat()
    todo = [t for t in tickers if not (PRICES / f"{t}.parquet").exists()]
    got = download(todo, PRICE_START, end)
    for t, df in got.items():
        df.to_parquet(PRICES / f"{t}.parquet")
    stored = sorted(p.stem for p in PRICES.glob("*.parquet"))
    return {"requested": len(tickers), "fetched_now": len(got), "stored": len(stored),
            "missing": len(set(tickers) - set(stored))}


def price_universe(cand: pd.DataFrame) -> list[str]:
    names = set(bt.ETFS) | set(verified_map().values())
    for v in cand["candidates"].fillna(""):
        names.update(t for t in v.split("|") if t)
    return sorted(names)


# ---------------------------------------------------------------- verify
def check(g: pd.DataFrame, s: pd.Series | None) -> tuple[int, int, float]:
    """(matched, priced, median ratio) of a raw close series against IWB value / shares."""
    if s is None or s.empty:
        return 0, 0, float("nan")
    ratios = []
    for as_of, implied in zip(g["as_of"], g["implied"]):
        px = s[:as_of]
        ok = not px.empty and (as_of - px.index[-1]).days <= MAX_STALE_DAYS and implied > 0
        ratios.append(px.iloc[-1] / implied if ok else np.nan)
    r = np.array(ratios, dtype=float)
    priced = int(np.isfinite(r).sum())
    return int((np.abs(r - 1) <= TOLERANCE).sum()), priced, float(np.nanmedian(r)) if priced else float("nan")


def choose(g: pd.DataFrame, cands: list[str], series) -> dict:
    """Best passing candidate: most matched quarters, then earlier in the candidate order."""
    best = None
    for k, t in enumerate(cands):
        matched, priced, med = check(g, series(t))
        ok = priced > 0 and matched / priced >= MIN_MATCH_SHARE
        if ok and (best is None or matched > best["matched"]):
            best = {"ticker": t, "matched": matched, "priced": priced, "median_ratio": med, "order": k}
    return best or {"ticker": "", "matched": 0, "priced": 0, "median_ratio": float("nan"), "order": -1}


def resolve_clashes(rows: pd.DataFrame) -> pd.DataFrame:
    """Two CUSIPs on one ticker in one list: keep the one with more matched quarters (then larger value)."""
    rows = rows.sort_values(["asof", "ticker", "matched", "value"], ascending=[True, True, False, False])
    return rows.drop_duplicates(["asof", "ticker"], keep="first")


def verify(j: pd.DataFrame, cand: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    j = j[j["keep"]].copy()
    j["implied"] = j["value"] / j["shares_n"]
    cache: dict[str, pd.Series | None] = {}

    def series(t: str) -> pd.Series | None:
        if t not in cache:
            p = PRICES / f"{t}.parquet"
            cache[t] = raw_close(pd.read_parquet(p)) if p.exists() else None
        return cache[t]

    cmap = dict(zip(cand["cusip"], cand["candidates"].fillna("")))
    smap = dict(zip(cand["cusip"], cand["sources"].fillna("")))
    rows = []
    for c, g in j.groupby("cusip"):
        cands = [t for t in cmap.get(c, "").split("|") if t]
        b = choose(g, cands, series)
        src = smap.get(c, "").split("|")[b["order"]] if b["order"] >= 0 else ""
        rows.append({"cusip": c, "ticker": b["ticker"], "source": src, "quarters": len(g),
                     "matched": b["matched"], "priced": b["priced"], "median_ratio": b["median_ratio"],
                     "status": "verified" if b["ticker"] else "no_price"})
    m = pd.DataFrame(rows)
    m.to_csv(MAP_FILE, index=False)
    hold = j.merge(m[m["status"] == "verified"][["cusip", "ticker", "matched"]], on="cusip")
    hold = resolve_clashes(hold)
    hold[["asof", "avail", "ticker", "pct", "value", "shares_n"]].to_csv(HOLD_FILE, index=False)
    return m, hold


def coverage(j: pd.DataFrame, hold: pd.DataFrame) -> pd.DataFrame:
    tot = j.groupby("asof")["pct"].sum()
    got = hold.groupby("asof")["pct"].sum().reindex(tot.index).fillna(0)
    out = pd.DataFrame({"rows": j.groupby("asof").size(), "priced_rows": hold.groupby("asof").size(),
                        "priced_weight_pct": (got / tot * 100).round(2)})
    out["grade"] = np.where(out["priced_weight_pct"] >= 90, "good",
                            np.where(out["priced_weight_pct"] >= 80, "fair", "limited"))
    return out


# ---------------------------------------------------------------- sectors
def add_sectors(tickers: list[str]) -> pd.DataFrame:
    prof = pd.read_csv(bt.DS / "public" / "identifiers" / "sec_company_profile.csv", dtype=str)
    known = set(prof["ticker"])
    old = pd.read_csv(SECTOR_FILE, dtype=str) if SECTOR_FILE.exists() else pd.DataFrame(columns=["ticker"])
    todo = [t for t in tickers if t not in known and t not in set(old["ticker"]) and t not in bt.ETFS]
    if not todo:
        return old
    s = sec_session()
    listing = get_with_retry(s, "https://www.sec.gov/files/company_tickers.json").json()
    cik_of = {str(v["ticker"]).upper().replace(".", "-"): int(v["cik_str"]) for v in listing.values()}
    rows = []
    for t in todo:
        cik = cik_of.get(t.upper())
        sic = ""
        if cik is not None:
            js = get_with_retry(s, f"https://data.sec.gov/submissions/CIK{cik:010d}.json", throttle_s=0.12).json()
            sic = str(js.get("sic") or "")
        rows.append({"ticker": t, "cik": str(cik or ""), "sic": sic, "ff12": ff12(sic) if sic else ""})
    out = pd.concat([old, pd.DataFrame(rows)], ignore_index=True)
    out.to_csv(SECTOR_FILE, index=False)
    return out


def sector_map() -> dict[str, str]:
    """bt.sectors() plus the SEC sectors added for extension tickers (missing stays Unknown)."""
    out = BASE_SECTORS()
    if SECTOR_FILE.exists():
        add = pd.read_csv(SECTOR_FILE, dtype=str)
        for t, f in zip(add["ticker"], add["ff12"].fillna("")):
            out.setdefault(t, f or "Unknown")
    return out


# ---------------------------------------------------------------- load for the backtest
def nport_h() -> pd.DataFrame:
    m = pd.read_csv(MAP, dtype=str)
    m = m[m["status"] == "verified"][["security_key", "ticker"]]
    h = pd.read_csv(bt.DS / "public/iwb_membership/iwb_nport_holdings.csv.gz", dtype={"cusip": str, "isin": str})
    h = h[h["asset_cat"] == "EC"].copy()
    h["security_key"] = [security_key(c, i) for c, i in zip(h["cusip"], h["isin"])]
    h = h.merge(m, on="security_key")
    h["avail"] = (pd.to_datetime(h["available_from_et"], utc=True).dt.tz_convert("America/New_York")
                  .dt.tz_localize(None).dt.normalize() + pd.Timedelta(days=1))
    h["src"] = "nport"
    return h[["ticker", "avail", "pct", "src"]]


def ext_h() -> pd.DataFrame:
    e = pd.read_csv(HOLD_FILE, parse_dates=["avail"])
    e["src"] = "s1"
    return e[["ticker", "avail", "pct", "src"]]


def load(start: str = PRICE_START):
    """Same as bt.load(), on the extension price folder and the S1 + N-PORT membership."""
    h = pd.concat([ext_h(), nport_h()], ignore_index=True)
    tickers = sorted(set(h["ticker"]) | set(bt.ETFS))
    adj, close, vol, raw = {}, {}, {}, {}
    for t in tickers:
        p = PRICES / f"{t}.parquet"
        if not p.exists():
            continue
        df = pd.read_parquet(p)
        if len(df) < 30:
            continue
        adj[t], close[t], vol[t] = df["Adj Close"], df["Close"], df["Volume"]
        raw[t] = raw_close(df)
    A = pd.DataFrame(adj).sort_index(); C = pd.DataFrame(close).reindex(A.index)
    V = pd.DataFrame(vol).reindex(A.index); P = pd.DataFrame(raw).reindex(A.index)
    A = A[A.index >= start]
    spy_days = A["SPY"].dropna().index
    A, C, V, P = A.loc[spy_days], C.loc[spy_days], V.loc[spy_days], P.loc[spy_days]
    stocks = [c for c in A.columns if c not in bt.ETFS]
    had = A[stocks].shift(1).notna(); has = A[stocks].notna() & had
    share = has.sum(axis=1) / had.sum(axis=1).replace(0, np.nan)
    while len(share) and share.iloc[-1] < 0.95:
        share = share.iloc[:-1]
    A, C, V, P = A.loc[share.index], C.loc[share.index], V.loc[share.index], P.loc[share.index]
    bt.AS_TRADED = P
    return h, A, C, V


def main() -> int:
    step = sys.argv[1] if len(sys.argv) > 1 else "all"
    STORE.mkdir(parents=True, exist_ok=True)
    j = holdings()
    build = json.loads(BUILD_FILE.read_text()) if BUILD_FILE.exists() else {}
    if step in ("figi", "all"):
        cand = build_candidates(j)
        build["candidates"] = {"cusips": len(cand), "with_candidate": int((cand["candidates"] != "").sum())}
    cand = pd.read_csv(CAND_FILE, dtype=str)
    if step in ("prices", "all"):
        build["prices"] = fetch_prices(price_universe(cand))
    if step in ("verify", "all"):
        m, hold = verify(j, cand)
        build["verify"] = {"by_status": m["status"].value_counts().to_dict(),
                           "by_source": m.loc[m["status"] == "verified", "source"].value_counts().to_dict(),
                           "coverage": coverage(j, hold).reset_index().to_dict("records")}
    if step in ("sectors", "all"):
        hold = pd.read_csv(HOLD_FILE, dtype=str)
        add = add_sectors(sorted(set(hold["ticker"])))
        build["sectors_added"] = {"tickers": len(add), "with_ff12": int((add["ff12"].fillna("") != "").sum())}
    BUILD_FILE.write_text(json.dumps(build, indent=1, default=str) + "\n")
    print(json.dumps(build, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
