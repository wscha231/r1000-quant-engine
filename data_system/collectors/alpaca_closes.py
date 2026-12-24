"""Closes from Alpaca for sessions that are still blank in Yahoo's tables. PRIVATE output.

Yahoo leaves the newest close of many stocks blank for some hours at night, and sometimes for a day. Alpaca serves the
same consolidated closes: of 16,752 closes of 24 stocks from 2024-01 to 2026-10, 99.98% equal Yahoo's to half a cent and
the largest difference is 0.09%. A stock is filled only if its last closes agree, and never on the day of a split.
Yahoo's own value takes the place of a filled one at the next refresh.

Needs ALPACA_API_KEY and ALPACA_API_SECRET. Without them, or when Alpaca fails, blank closes wait for Yahoo.
"""
from __future__ import annotations

import os
import re
from collections import Counter

import numpy as np
import pandas as pd
import requests

from common import get_with_retry

URL = "https://data.alpaca.markets/v2/stocks/bars"
SYMBOL = re.compile(r"[A-Z]{1,5}(-[A-Z])?")      # one symbol Alpaca does not know the form of would spoil the whole request
BATCH = 100                                      # symbols per request; the free plan allows 200 requests a minute
OVERLAP, AGREE = 5, 0.002                        # closes compared before one is used, and how close they must be
LONGEST = pd.Timedelta(days=10)                  # a longer gap is not a late close
NOISE, SPLIT = 1e-4, 0.15                        # total return against price move: rounding below, a split or spin-off above


def priced(x: pd.DataFrame) -> pd.Index:
    return x.index[x["Close"].notna() & x["Adj Close"].notna()]


def bars(session: requests.Session, tickers: list[str], start: pd.Timestamp, day: pd.Timestamp, adjustment: str) -> dict[str, pd.DataFrame]:
    """Daily bars up to `day` by Yahoo ticker and session. Alpaca writes BRK.B where Yahoo writes BRK-B."""
    names = {t.replace("-", "."): t for t in tickers}
    end = min(day.tz_localize("UTC") + pd.Timedelta("23h59min"), pd.Timestamp.now(tz="UTC") - pd.Timedelta("16min"))      # free: 15 minutes late
    got = get_with_retry(session, URL, throttle_s=0.4, params={
        "symbols": ",".join(names), "timeframe": "1Day", "feed": "sip", "adjustment": adjustment, "limit": 10000,
        "start": f"{start:%Y-%m-%dT00:00:00Z}", "end": f"{end:%Y-%m-%dT%H:%M:%SZ}"}).json()
    if got.get("next_page_token"):
        raise ValueError("more than one page")
    out = {}
    for s, rows in (got.get("bars") or {}).items():
        x = pd.DataFrame(rows)
        x.index = pd.DatetimeIndex(pd.to_datetime(x["t"], utc=True)).tz_convert("America/New_York").tz_localize(None).normalize()
        out[names[s]] = x
    return out


def extended(x: pd.DataFrame, raw: pd.DataFrame, total: pd.DataFrame, day: pd.Timestamp) -> tuple[pd.DataFrame, str]:
    """The table with its missing sessions up to `day`, and what happened. `raw`: prices as traded; `total`: adjusted for dividends and splits."""
    prev = priced(x)[-1]
    both = priced(x).intersection(raw.index).intersection(total.index)[-OVERLAP:]
    if len(both) < OVERLAP or both[-1] != prev or (raw.loc[both, "c"] / x.loc[both, "Close"] - 1).abs().max() > AGREE:
        return x, "disagree"
    out, scale, how = x.copy(), x.at[prev, "Close"] / raw.at[prev, "c"], "no_bar"
    for d in raw.index[(raw.index > prev) & (raw.index <= day)].intersection(total.index):
        move = raw.at[d, "c"] / raw.at[prev, "c"]
        paid = total.at[d, "c"] / total.at[prev, "c"] / move        # above 1 on an ex-dividend day
        paid = paid if abs(paid - 1) > NOISE else 1.0
        shown = x.loc[d].reindex(["Dividends", "Stock Splits"]).fillna(0).gt(0).any() if d in x.index else False
        if abs(paid - 1) > SPLIT or (shown and paid == 1):          # a split, or an event that only Yahoo knows of so far
            return x, "wait"
        row = {k: raw.at[d, v] * scale for k, v in {"Open": "o", "High": "h", "Low": "l", "Close": "c"}.items()} | {
            "Adj Close": out.at[prev, "Adj Close"] * move * paid, "Volume": raw.at[d, "v"], "Stock Splits": 0.0,
            "Dividends": out.at[prev, "Close"] * (1 - 1 / paid)}
        out.loc[d, out.columns] = [row.get(c, np.nan) for c in out.columns]
        how = ("ex_dividend" if paid != 1 else "filled") if d == day else "no_bar"
        prev = d
    return out.sort_index(), how


def fill(tables: dict[str, pd.DataFrame], day: pd.Timestamp) -> Counter | None:
    """Add the sessions up to the completed session `day` that these Yahoo tables lack. Returns counts; None if Alpaca cannot be used."""
    key, secret = (os.environ.get(k, "").strip() for k in ("ALPACA_API_KEY", "ALPACA_API_SECRET"))
    if not (key and secret):
        return None
    last = {t: priced(x)[-1] for t, x in tables.items() if SYMBOL.fullmatch(t) and len(priced(x))}
    late = sorted(t for t, d in last.items() if d < day <= d + LONGEST)
    session, count = requests.Session(), Counter()
    session.headers.update({"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})
    try:
        for i in range(0, len(late), BATCH):
            names = late[i:i + BATCH]
            start = min(last[t] for t in names) - pd.Timedelta(days=12)        # five sessions, also around holidays
            raw, total = (bars(session, names, start, day, a) for a in ("raw", "all"))
            for t in names:
                if t in raw and t in total:
                    tables[t], how = extended(tables[t], raw[t], total[t], day)
                else:
                    how = "no_bar"
                count[how] += 1
    except Exception as exc:      # noqa: BLE001 - the message holds the address with its symbols; the type is enough
        print(f"::warning::Alpaca cannot be used ({type(exc).__name__}); blank closes wait for Yahoo")
        return None
    return count
