"""One fixed, untrained monthly comparison. Never a source of training releases."""
from __future__ import annotations

from bisect import bisect_left
from math import isfinite

import pandas as pd


def _ny_day(value):
    """Naive filing dates and sessions are NY-local. Convert instants before truncating."""
    stamp = pd.Timestamp(value)
    if pd.isna(stamp):
        raise ValueError("missing reporting or decision clock")
    if stamp.tzinfo is not None:
        stamp = stamp.tz_convert("America/New_York").tz_localize(None)
    return stamp.normalize()


class AnnualCashReview:
    """Research-only. SEC acceptance dates are ET. Ticker links remain retrospective."""

    def __init__(self, profiles, facts):
        self.events = []
        self.reports = {}
        links = profiles[["ticker", "cik"]].dropna().drop_duplicates()
        links = links[~(links.ticker.duplicated(False) | links.cik.duplicated(False))]
        self.issuers = dict(zip(links.ticker, links.cik.astype(int)))
        facts = facts.copy()
        for name in ("accepted", "filed", "period"):
            facts[name] = facts[name].map(_ny_day)
        facts["known"] = facts[["accepted", "filed"]].max(axis=1, skipna=False)
        if facts[["known", "period"]].isna().any().any() or (facts.period > facts.known).any():
            raise ValueError("invalid reporting clock")
        for cik, series in facts.groupby("cik"):
            days, values = [], []
            period = None
            for day, filings in series.groupby("known", sort=True):
                latest = filings.period.max()
                if period and latest < period:
                    continue
                period = latest
                selected = filings[filings.period == latest]
                value = None
                if len(selected) == 1:
                    row = selected.iloc[0]
                    if isfinite(row.assets) and row.assets > 0 and isfinite(row.ocf):
                        value = row.ocf / row.assets
                days.append(day)
                values.append((period, value))
            self.reports[int(cik)] = (days, values)

    def quality(self, ticker, decision):
        decision = _ny_day(decision)
        days, values = self.reports.get(self.issuers.get(ticker), ([], []))
        i = bisect_left(days, decision) - 1
        if i < 0:
            return None
        period, quality = values[i]
        if period < decision - pd.DateOffset(months=18):
            return None
        return quality

    def select(self, decision, picks, held, rank, positions, stopped):
        """Only replace an unheld pick with a still eligible, non-stopped incumbent."""
        decision = _ny_day(decision)
        current = {t for t, weight in positions.items() if weight > 1e-12}
        if set(picks) & set(stopped):
            raise ValueError("outstanding stop in target")
        exits = sorted((current & set(held) & rank.keys()) - set(picks) - set(stopped),
                       key=rank.get)
        entries = sorted(set(picks) - current, key=rank.get, reverse=True)
        result = list(picks)
        for old, new in zip(exits, entries):
            a, b = self.quality(old, decision), self.quality(new, decision)
            usable = a is not None and b is not None
            retain = bool(usable and a > 0 > b)
            if retain:
                result[result.index(new)] = old
            self.events.append(dict(decision=decision, old=old, new=new,
                                    comparable=usable, retained=retain, old_cf=a, new_cf=b))
        return result


def realized_switch_edge(adjusted, decision, old, new, horizon, fee=0.0025):
    """Ex-post only. Freeze both legs from next close to maturity, with no terminal sale."""
    if horizon not in (63, 126) or not 0 <= fee < 1 or old == new:
        raise ValueError("invalid switch")
    if not adjusted.index.is_unique or not adjusted.index.is_monotonic_increasing:
        raise ValueError("unordered sessions")
    start = adjusted.index.get_loc(decision) + 1
    end = start + horizon
    if end >= len(adjusted):
        return {"status": "UNMATURED"}
    px = adjusted[[old, new]].iloc[[start, end]]
    if not all(isfinite(p) and p > 0 for p in px.to_numpy().flat):
        return {"status": "MISSING_QUOTE"}
    hold, swap = px.iloc[1] / px.iloc[0]
    return {"status": "OBSERVED_ONLY", "execution": adjusted.index[start],
            "maturity": adjusted.index[end], "hold": hold - 1,
            "switch": swap * (1 - fee) / (1 + fee) - 1,
            "edge": swap * (1 - fee) / (1 + fee) - hold}
