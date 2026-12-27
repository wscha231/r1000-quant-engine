"""Raw closes and corporate actions of a private watch list, one file per NYSE session. PRIVATE output.

The list is a private file on Drive: {"symbols": [...], "first": "YYYY-MM-DD", "last": "YYYY-MM-DD"}. Each file holds every
session from `first` to its own date, so a missed night leaves no gap and a later correction shows as a difference between
two files. A stored file is never replaced. Prices are Alpaca's consolidated (SIP) daily bars as traded, not adjusted.
Corporate actions are listed by the day they are processed, so the request reaches past the session: a dividend paid
weeks later is already in the file. Readers must use the ex-date and ignore what lies after their own date.

If any symbol lacks a bar for any session, nothing is written and the run fails. No other price source takes its place.
Logs carry counts and dates only.

Run:  python data_system/collectors/alpaca_watch.py --request <request.json> --out <dir> --have <listing.txt>
Needs ALPACA_API_KEY and ALPACA_API_SECRET.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path

import pandas as pd
import requests

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[2] / "research" / "clean_v2")]
from common import get_with_retry, utc_now  # noqa: E402
from paper import completed_sessions, nyse_calendar  # noqa: E402

BARS = "https://data.alpaca.markets/v2/stocks/bars"
ACTIONS = "https://data.alpaca.markets/v1/corporate-actions"
CALENDAR = nyse_calendar                         # the tests substitute a weekday calendar
SETTLED = pd.Timedelta("3h45min")                # after the 16:30 margin: extended trading is over at 20:15 New York
BEFORE, AFTER = pd.Timedelta(days=7), pd.Timedelta(days=90)     # processing days of corporate actions around the sessions
MAX_SYMBOLS, MAX_PAGES = 100, 50


def read_request(path: Path) -> tuple[list[str], pd.Timestamp, pd.Timestamp]:
    r = json.loads(path.read_text(encoding="utf-8"))
    names, first, last = r["symbols"], pd.Timestamp(r["first"]), pd.Timestamp(r["last"])
    if (not names or len(names) > MAX_SYMBOLS or len(set(names)) != len(names) or first > last
            or not all(isinstance(s, str) and s.replace(".", "").isalpha() and s.isupper() for s in names)):
        raise ValueError("the request is not valid")
    return names, first, last


def due(first: pd.Timestamp, last: pd.Timestamp, now: pd.Timestamp) -> list[str]:
    """Sessions of the watch whose prices are settled at `now`."""
    today = now.tz_convert("America/New_York").tz_localize(None).normalize()
    if today < first:
        return []
    cal = pd.DatetimeIndex(CALENDAR(first, min(today, last)).index)
    return [f"{d:%Y-%m-%d}" for d in completed_sessions(cal, now - SETTLED)]


def pages(session: requests.Session, url: str, params: dict, field: str) -> dict[str, list]:
    """All pages of an answer whose `field` maps names to lists."""
    out: dict[str, list] = {}
    token, seen = None, set()
    for _ in range(MAX_PAGES):
        got = get_with_retry(session, url, throttle_s=0.4, params=params | ({"page_token": token} if token else {})).json()
        for k, rows in (got[field] or {}).items():
            out.setdefault(k, []).extend(rows)
        token = got.get("next_page_token")
        if not token:
            return out
        if token in seen:
            break
        seen.add(token)
    raise ValueError("the pages do not end")


def collect(session: requests.Session, names: list[str], days: list[str]) -> dict:
    asked = {"symbols": ",".join(names), "timeframe": "1Day", "feed": "sip", "adjustment": "raw", "limit": 10000,
             "start": f"{days[0]}T00:00:00Z", "end": f"{days[-1]}T23:59:00Z"}
    got = pages(session, BARS, asked, "bars")
    bars, missing = {}, 0
    for s in names:
        rows = {}
        for b in got.get(s, []):
            d = f"{pd.Timestamp(b['t']).tz_convert('America/New_York'):%Y-%m-%d}"
            if d in rows:
                raise ValueError("two bars for one session")
            rows[d] = {"timestamp": d, "open": b["o"], "high": b["h"], "low": b["l"], "close": b["c"], "volume": b["v"], "vwap": b.get("vw")}
        good = [rows[d] for d in days if d in rows and math.isfinite(rows[d]["close"]) and rows[d]["close"] > 0]
        missing += len(days) - len(good)
        bars[s] = good
    if missing:
        raise ValueError(f"{missing} of {len(names) * len(days)} closes are missing")
    near = {"symbols": ",".join(names), "limit": 1000, "sort": "asc", "start": f"{pd.Timestamp(days[0]) - BEFORE:%Y-%m-%d}",
            "end": f"{pd.Timestamp(days[-1]) + AFTER:%Y-%m-%d}"}
    return {"fetched_at_utc": utc_now(), "request": asked | {"symbols": names, "tz": "America/New_York"}, "bars": bars,
            "actions_request": near | {"symbols": names}, "announcements": pages(session, ACTIONS, near, "corporate_actions")}


def main(argv: list[str] | None = None, now: pd.Timestamp | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--request", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--have", type=Path, required=True, help="text file with the names already stored")
    a = ap.parse_args(argv)
    try:
        names, first, last = read_request(a.request)
        days = due(first, last, now if now is not None else pd.Timestamp.now(tz="UTC"))
        if not days:
            print(f"[watch] nothing to do before the close of {first:%Y-%m-%d}")
            return 0
        name = f"watch_{days[-1]}.json"
        if name in {Path(x.strip()).name for x in a.have.read_text().splitlines()}:
            print(f"[watch] {days[-1]} is already stored")
            return 0
        key, secret = (os.environ.get(k, "").strip() for k in ("ALPACA_API_KEY", "ALPACA_API_SECRET"))
        if not (key and secret):
            raise ValueError("no Alpaca key")
        session = requests.Session()
        session.headers.update({"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})
        doc = collect(session, names, days)
    except Exception as exc:      # noqa: BLE001 - a failed request's message holds the address with the private list
        note = f": {exc}" if type(exc) is ValueError else ""
        print(f"::error::[watch] nothing stored ({type(exc).__name__}{note})")
        return 1
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / name).write_text(json.dumps(doc), encoding="utf-8")
    print(f"[watch] {name}: {len(names)} symbols, {len(days)} sessions, {sum(map(len, doc['announcements'].values()))} corporate actions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
