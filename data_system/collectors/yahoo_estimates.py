"""Weekly snapshot of Yahoo analyst estimates for the current Russell 1000. PRIVATE output, forward-only.

One raw JSON line per ticker (quoteSummary modules, untouched), stamped with the fetch time. Yahoo also
serves the estimate as it says it stood 7, 30, 60 and 90 days earlier. Those values may be used from the
fetch time only: they are a vendor's later statement, not something seen on that day. Never use a snapshot
as historical point-in-time evidence.

Run:  python data_system/collectors/yahoo_estimates.py --out <file.jsonl.gz> [--limit N]
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import PUBLIC, security_key  # noqa: E402

MODULES = "earningsTrend,calendarEvents,earningsHistory,recommendationTrend,defaultKeyStatistics,price"
URL = "https://query2.finance.yahoo.com/v10/finance/quoteSummary/"
MIN_COVERAGE = 0.90


def universe(public: Path = PUBLIC) -> tuple[dict[str, str], int]:
    """Ticker -> word its company name must contain ('' = verified by price), and holdings without a ticker.

    Names come from the latest IWB filing. Issuers the price check cannot verify (mostly foreign ones, reported
    without a CUSIP) are listed in identifiers/index_extra_tickers.csv and are checked by company name instead.
    """
    h = pd.read_csv(public / "iwb_membership" / "iwb_nport_holdings.csv.gz", dtype=str).fillna("")
    h = h[(h["as_of_date"] == h["as_of_date"].max()) & (h["asset_cat"] == "EC")]
    keys = {k for k in map(security_key, h["cusip"], h["isin"]) if k}
    m = pd.read_csv(public / "identifiers" / "cusip_ticker_map.csv", dtype=str).fillna("")
    m = m[(m["status"] == "verified") & (m["ticker"] != "") & m["security_key"].isin(keys)]
    out, done = {t: "" for t in m["ticker"]}, set(m["security_key"])
    with open(public / "identifiers" / "index_extra_tickers.csv", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["security_key"] in keys - done and r["ticker"] not in out:
                out[r["ticker"]] = r["name_word"]
                done.add(r["security_key"])
    return dict(sorted(out.items())), len(keys - done)


def fetch(get, ticker: str, sleep=time.sleep) -> tuple[str, dict | None]:
    err = ""
    for wait in (0, 5, 20):
        sleep(wait)
        try:
            r = get(URL + ticker, params={"modules": MODULES, "formatted": "false"}, timeout=20)
            if r.status_code == 404:
                return "not_found", None
            r.raise_for_status()
            res = r.json()["quoteSummary"]["result"]
            return ("ok", res[0]) if res else ("empty", None)
        except Exception as exc:
            err = type(exc).__name__
    return "error:" + err, None


def fetch_all(get, tickers, pause: float = 0.25, sleep=time.sleep, patience: int = 60):
    """(ticker, status, data) of every ticker, once. Now and then Yahoo refuses every request for some minutes: what failed is
    asked for again after the others, twice at most, and after `patience` failures in a row nothing more is asked for."""
    queue, failed = [(t, 2) for t in tickers], 0
    for t, more in queue:                         # the list grows while it is read
        status, data = "error:refused", None
        if failed < patience:
            status, data = fetch(get, t, sleep)
            sleep(pause)
            failed = failed + 1 if status.startswith("error") else 0
            if failed and more:
                queue.append((t, more - 1))
                continue
        yield t, status, data


def name_ok(data: dict | None, word: str) -> bool:
    p = (data or {}).get("price") or {}
    return not word or word in f"{p.get('longName')} {p.get('shortName')}".upper()


def coverage(rows: list[dict]) -> dict:
    """Counts only; safe for a public log."""
    good = [r for r in rows if r["status"] == "ok"]
    return {"tickers": len(rows), "ok": len(good),
            "name_mismatch": sum(r["status"] == "name_mismatch" for r in rows),
            "with_estimates": sum(bool((r["data"].get("earningsTrend") or {}).get("trend")) for r in good)}


def run(names: dict[str, str], out: Path, get=None, pause: float = 0.25, sleep=time.sleep) -> dict:
    if get is None:
        from yfinance.data import YfData  # imported lazily: optional dependency; handles Yahoo's cookie and crumb
        get = YfData().get
    rows = []
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".partial")
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        for t, status, data in fetch_all(get, names, pause, sleep):
            if status == "ok" and not name_ok(data, names[t]):
                status = "name_mismatch"
            row = {"ticker": t, "fetched_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   "source": "yahoo quoteSummary", "status": status, "data": data}
            rows.append(row)
            fh.write(json.dumps(row) + "\n")
    tmp.replace(out)
    return coverage(rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    names, unmapped = universe()
    c = run(dict(list(names.items())[: a.limit]), a.out)
    print("[estimates]", json.dumps({**c, "holdings_without_ticker": unmapped}))
    return 0 if c["tickers"] and c["with_estimates"] >= MIN_COVERAGE * c["tickers"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
