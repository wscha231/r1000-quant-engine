"""Analyst rating and price-target changes per ticker from Yahoo (quoteSummary upgradeDowngradeHistory). PRIVATE output.

Each event holds the publication time, the firm, the grade before and after, and the target before and after.
Yahoo keeps no history for tickers that no longer trade. No price or return is read here.

Run:  python research/qqq_core/analyst_fetch.py --tickers <file, one per line> --out <history.jsonl.gz>
"""
from __future__ import annotations

import argparse
import gzip
import json
import time
from datetime import datetime, timezone
from pathlib import Path

URL = "https://query2.finance.yahoo.com/v10/finance/quoteSummary/"


def fetch(get, ticker: str) -> tuple[str, dict | None]:
    err = ""
    for wait in (0, 5, 20):
        time.sleep(wait)
        try:
            r = get(URL + ticker, params={"modules": "upgradeDowngradeHistory,price", "formatted": "false"}, timeout=20)
            if r.status_code == 404:
                return "not_found", None
            r.raise_for_status()
            x = r.json()["quoteSummary"]["result"][0]
            p = x.get("price") or {}
            return "ok", {"name": p.get("longName") or p.get("shortName"),
                          "events": (x.get("upgradeDowngradeHistory") or {}).get("history", [])}
        except Exception as exc:
            err = type(exc).__name__
    return "error:" + err, None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tickers", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    from yfinance.data import YfData       # handles Yahoo's cookie and crumb
    get, count = YfData().get, {}
    names = sorted(set(a.tickers.read_text().split()))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = a.out.with_name(a.out.name + ".partial")
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        for t in names:
            status, data = fetch(get, t)
            count[status] = count.get(status, 0) + 1
            fh.write(json.dumps({"ticker": t, "status": status, "data": data,
                                 "fetched_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}) + "\n")
            time.sleep(0.2)
    tmp.replace(a.out)
    print("[analyst]", json.dumps({"tickers": len(names), **count}))
    return 0 if count.get("ok", 0) >= 0.9 * len(names) else 1


if __name__ == "__main__":
    raise SystemExit(main())
