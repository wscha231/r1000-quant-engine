"""Which data do the vendor keys open? One small request per dataset; prints only results, counts and dates.

Nothing a vendor sends is stored or printed: no values, messages, addresses or keys. An answer like PLAN is a finding,
not a failure. The questions behind the list:
  - daily fund size or shares outstanding for security ETFs (CIBR), which today only SEC reports two months late
  - a second source of analyst estimates and opinions next to Yahoo, and whether old estimates are dated
  - prices of companies that left the market

Run:  python data_system/collectors/source_probe.py     (keys come from the environment; about 25 requests)
"""
from __future__ import annotations

import json
import os
import re
import time
from datetime import date, timedelta
from typing import Any, NamedTuple
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

MAX_BYTES = 8_000_000
FMP, FINNHUB, EODHD, TWELVE = ("https://financialmodelingprep.com/stable/", "https://finnhub.io/api/v1/",
                               "https://eodhd.com/api/", "https://api.twelvedata.com/")
KEYS = {"FMP": "FMP_API_KEY", "Finnhub": "FINNHUB_API_KEY", "EODHD": "EODHD_API_KEY", "Twelve Data": "TWELVE_API_KEY"}
PAUSE = {"Twelve Data": 8.0}   # eight requests a minute on the free plan
STOP = {"KEY_REJECTED", "RATE_LIMIT"}   # no point in asking this vendor further


class Ask(NamedTuple):
    vendor: str
    what: str
    url: str
    query: dict[str, str]
    rows: str          # dotted path to the list or object that holds the data, "" for the whole answer
    fields: tuple      # fields that must be there and not empty for the data to be of use
    day: str = ""      # field with the date


def asks(today: date) -> list[Ask]:
    past, ahead, month = str(today - timedelta(days=370)), str(today + timedelta(days=14)), str(today - timedelta(days=30))
    return [
        Ask("FMP", "CIBR: fund size and NAV now", FMP + "etf/info", {"symbol": "CIBR"}, "", ("assetsUnderManagement", "nav"), "updatedAt"),
        Ask("FMP", "CIBR: shares outstanding now", FMP + "shares-float", {"symbol": "CIBR"}, "", ("outstandingShares",), "date"),
        Ask("FMP", "CIBR: daily market value, history", FMP + "historical-market-capitalization",
            {"symbol": "CIBR", "from": past, "to": str(today), "limit": "400"}, "", ("marketCap",), "date"),
        Ask("FMP", "CIBR: holdings", FMP + "etf/holdings", {"symbol": "CIBR"}, "", ("asset", "weightPercentage"), "updatedAt"),
        Ask("FMP", "FTNT: estimates by fiscal year", FMP + "analyst-estimates", {"symbol": "FTNT", "period": "annual", "limit": "10"}, "",
            ("epsAvg", "revenueAvg"), "date"),
        Ask("FMP", "FTNT: opinion changes, history", FMP + "grades", {"symbol": "FTNT"}, "", ("newGrade", "gradingCompany"), "date"),
        Ask("FMP", "FTNT: price target summary", FMP + "price-target-summary", {"symbol": "FTNT"}, "", ("lastMonthAvgPriceTarget",)),
        Ask("FMP", "FTNT: report dates and surprises", FMP + "earnings", {"symbol": "FTNT", "limit": "40"}, "", ("epsActual", "epsEstimated"), "date"),
        Ask("FMP", "Delisted companies list", FMP + "delisted-companies", {"page": "0", "limit": "100"}, "", ("symbol", "delistedDate"), "delistedDate"),
        Ask("FMP", "SPLK (delisted): daily prices", FMP + "historical-price-eod/full", {"symbol": "SPLK", "from": "2023-01-01", "to": "2024-12-31"},
            "", ("close",), "date"),
        Ask("Finnhub", "CIBR: fund size and NAV now", FINNHUB + "etf/profile", {"symbol": "CIBR"}, "profile", ("aum", "nav")),
        Ask("Finnhub", "CIBR: holdings", FINNHUB + "etf/holdings", {"symbol": "CIBR"}, "holdings", ("symbol", "percent")),
        Ask("Finnhub", "FTNT: opinion counts by month", FINNHUB + "stock/recommendation", {"symbol": "FTNT"}, "", ("strongBuy", "hold"), "period"),
        Ask("Finnhub", "FTNT: earnings surprises", FINNHUB + "stock/earnings", {"symbol": "FTNT"}, "", ("actual", "estimate"), "period"),
        Ask("Finnhub", "Report dates, next two weeks", FINNHUB + "calendar/earnings", {"from": str(today), "to": ahead}, "earningsCalendar",
            ("symbol", "epsEstimate"), "date"),
        Ask("Finnhub", "FTNT: opinion changes, history", FINNHUB + "stock/upgrade-downgrade", {"symbol": "FTNT"}, "", ("toGrade", "company")),
        Ask("Finnhub", "FTNT: revenue estimates", FINNHUB + "stock/revenue-estimate", {"symbol": "FTNT"}, "data", ("revenueAvg",), "period"),
        # EODHD's free plan has 20 units a day and fundamentals cost ten: one of them only.
        Ask("EODHD", "CIBR: daily prices", EODHD + "eod/CIBR.US", {"from": month, "fmt": "json"}, "", ("close",), "date"),
        Ask("EODHD", "FTNT: estimates with 7/30/60/90 days ago", EODHD + "calendar/trends", {"symbols": "FTNT.US", "fmt": "json"}, "trends",
            ("epsTrendCurrent", "epsTrend90daysAgo"), "date"),
        Ask("EODHD", "CIBR: fund size", EODHD + "fundamentals/CIBR.US", {"filter": "ETF_Data", "fmt": "json"}, "", ("TotalAssets",)),
        Ask("Twelve Data", "CIBR: daily prices", TWELVE + "time_series", {"symbol": "CIBR", "interval": "1day", "outputsize": "30"}, "values",
            ("close",), "datetime"),
        Ask("Twelve Data", "CIBR: fund size", TWELVE + "etfs/world/summary", {"symbol": "CIBR"}, "etf.summary", ("net_assets", "nav")),
        Ask("Twelve Data", "FTNT: estimate changes", TWELVE + "eps_trend", {"symbol": "FTNT"}, "eps_trend", ("current_estimate", "90_days_ago"), "date"),
    ]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):   # a key must not travel to another address
        return None


def fetch(ask: Ask, key: str) -> tuple[int, Any]:
    query, headers = dict(ask.query), {"Accept": "application/json", "User-Agent": "r1000-research"}
    if ask.vendor == "Finnhub":
        headers["X-Finnhub-Token"] = key
    elif ask.vendor == "Twelve Data":
        headers["Authorization"] = "apikey " + key
    else:
        query["apikey" if ask.vendor == "FMP" else "api_token"] = key
    try:
        with build_opener(NoRedirect()).open(Request(f"{ask.url}?{urlencode(query)}", headers=headers), timeout=30) as r:
            code, raw = r.status, r.read(MAX_BYTES + 1)
    except HTTPError as exc:
        code, raw = exc.code, b""
        exc.close()
    except Exception:   # its text may hold the address with the key
        return 0, None
    try:
        return code, json.loads(raw) if len(raw) <= MAX_BYTES else None
    except ValueError:
        return code, None


def flat(rows: Any) -> list[dict]:
    """The rows as a list of records, also from lists inside lists and from a single record."""
    if isinstance(rows, dict):
        return [rows]
    return [r for x in rows for r in flat(x)] if isinstance(rows, list) else []


def judge(ask: Ask, code: int, data: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"result": "", "rows": 0, "first": "", "last": ""}
    inner = data.get("code") if isinstance(data, dict) and str(data.get("status")) == "error" else None   # Twelve Data: 200 with an error inside
    code = inner if isinstance(inner, int) else code
    named = {0: "NO_ANSWER", 401: "KEY_REJECTED", 402: "PLAN", 403: "PLAN", 404: "NOT_FOUND", 429: "RATE_LIMIT"}
    if code != 200:
        return out | {"result": named.get(code, f"HTTP_{code}")}
    for part in filter(None, ask.rows.split(".")):
        data = data.get(part) if isinstance(data, dict) else None
    rows = flat(data)
    good = [r for r in rows if all(r.get(f) not in (None, "", [], {}) for f in ask.fields)]
    days = sorted(m[0] for r in good if (m := re.match(r"\d{4}-\d{2}-\d{2}", str(r.get(ask.day, "")))))
    if days:
        out |= {"first": days[0], "last": days[-1]}
    return out | {"result": "OK" if good else "FIELDS_MISSING" if rows else "EMPTY", "rows": len(good)}


def run(env: dict[str, str], today: date, get=fetch, sleep=lambda s: time.sleep(s)) -> list[dict[str, Any]]:
    results, stopped = [], set()
    for ask in asks(today):
        key = env.get(KEYS[ask.vendor], "").strip()
        if not key or ask.vendor in stopped:
            r = {"result": "NOT_ASKED" if key else "NO_KEY", "rows": 0, "first": "", "last": ""}
        else:
            r = judge(ask, *get(ask, key))
            sleep(PAUSE.get(ask.vendor, 1.0))
            if r["result"] in STOP:
                stopped.add(ask.vendor)
        results.append({"vendor": ask.vendor, "what": ask.what, **r})
    return results


def main() -> int:
    results = run(dict(os.environ), date.today())
    table = ["| Source | Data | Result | Rows | First | Last |", "|---|---|---|---:|---|---|"]
    table += ["| {vendor} | {what} | {result} | {rows} | {first} | {last} |".format(**r) for r in results]
    print("\n".join(table))
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as f:
            f.write("### What the vendor keys open\n\n" + "\n".join(table) + "\n")
    return 0 if any(r["result"] == "OK" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
