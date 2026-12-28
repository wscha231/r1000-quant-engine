"""Verification gate for stock-selection rules. Rules and input files: prereg/SELECTION_GATE_V1.md. RESEARCH ONLY.

  python research/qqq_core/selection_gate.py <private case folder> [--out result.json] [--workers 3]

This is a judge, not another backtest engine. Every account, the random ones too, runs through the broker ledger
(tools/run_broker_ledger_replay.py). Spread, impact and capacity come from tools/execution_cost_model.py, the overfitting tests
from tools/run_run287_multiple_testing_gate.py, yearly windows from tools/run_cagr_walkforward.py, holding times from
tools/run_leader_lifecycle_audit.py and index membership from tools/run_pit_membership_audit.py.

It never places an order, changes a target or promotes anything. The last grade is always a person's decision.
Exit: 0 every automatic grade passed, 1 a grade failed, 2 blocked or still waiting.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tools")) if p not in sys.path]
from tools.execution_cost_model import EXECUTION_COST_MODE_SPREAD_ADV_IMPACT, ExecutionCostConfig  # noqa: E402
from tools.run_broker_ledger_replay import CASH_TICKERS, CashCarryConfig, calc_metrics, cash_valuation_dates, replay  # noqa: E402
from tools.run_cagr_walkforward import yearly_window  # noqa: E402
from tools.run_leader_lifecycle_audit import holding_period_stats  # noqa: E402
from tools.run_pit_membership_audit import audit_membership_file, normalized_membership_rows, read_csv_rows  # noqa: E402
from tools.run_run287_multiple_testing_gate import (  # noqa: E402
    CANONICAL_THRESHOLDS, cscv_pbo, deflated_sharpe, selected_trial, sharpe_vector, white_reality_check)
from tools.run_weekly_evaluation import load_price_series, px_cache_name  # noqa: E402

VERSION = "SELECTION_GATE_V1"
STAGES = {"data": "데이터 무결성", "economic": "경제적 유효성", "independent": "독립 표본외", "forward": "전진 관찰", "live": "실전 승인"}
RULES = {
    # data
    "max_pool_age_days": 45, "min_pool": 100, "min_cuts": 2, "min_ended_per_year": 0.01, "max_missing": 0.005, "max_repeated": 0.005,
    # economic
    "min_calendars": 3, "cost_bps": 25.0, "min_lead": 0.005, "min_beaten": 0.90, "draws": 200, "seed": 20261228, "max_drawdown": 0.25,
    "max_unusable_draws": 0.05, "buckets": 5, "min_train": 756, "test": 252, "embargo": 21, "min_folds": 2,
    # liquidity: only the time to sell is a condition
    "volume_line": 20e6, "exit_share": 0.10, "max_exit_days": 5.0, "larger_capital": 10,
    # winners: never a condition
    "remove": (1, 3, 5), "winner_sessions": 126, "winner_share": 0.10, "rise_sessions": 252, "min_rise": 0.20,
    # independent and forward
    "min_unseen_sessions": 500, "min_forward_sessions": 252, "forward_beaten": 0.50,
}
STRESS = {"cost_x2": (2, 0), "late_1": (1, 1), "cost_x2_late_1": (2, 1), "cost_x3": (3, 0), "late_3": (1, 3), "late_5": (1, 5)}
BINDING = ("cost_x2", "late_1", "cost_x2_late_1")          # the others are reported
NY = "America/New_York"


class Blocked(Exception):
    """The inputs cannot support a verdict."""


def need(ok, why: str) -> None:
    if not ok:
        raise Blocked(why)


def check(ok, **detail) -> dict:
    return {"ok": None if ok is None else bool(ok), **detail}


def status(checks: dict) -> str:
    marks = [c["ok"] for c in checks.values()]
    return "BLOCKED" if None in marks else "PASS" if all(marks) else "FAIL"


def table(path: Path, columns: tuple, numbers: tuple = (), dates: tuple = ("date",)) -> pd.DataFrame:
    """Text stays text (a ticker may be 'NA'); a number that is missing stops the run instead of becoming 0."""
    need(path.is_file(), f"{path.name}: missing")
    x = pd.read_csv(path, dtype=str, keep_default_na=False)
    need(set(columns) <= set(x) and len(x), f"{path.name}: empty or columns missing")
    x = x[list(columns)].copy()
    for c in numbers:
        x[c] = pd.to_numeric(x[c], errors="coerce")
        need(np.isfinite(x[c]).all(), f"{path.name}: {c} is not a number in some rows")
    for c in dates:
        x[c] = pd.to_datetime(x[c], format="%Y-%m-%d", errors="coerce")
        need(x[c].notna().all(), f"{path.name}: {c} is not a date in some rows")
    return x


def known(x: pd.Series) -> pd.Series:
    """The moment a value was public. A bare date counts as the end of that day in New York."""
    timed = x.str.contains("T")
    out = pd.Series(pd.NaT, index=x.index, dtype="datetime64[ns, UTC]")
    if timed.any():
        out[timed] = pd.to_datetime(x[timed], errors="coerce", utc=True, format="ISO8601")
    if (~timed).any():
        day = pd.to_datetime(x[~timed], errors="coerce", format="%Y-%m-%d") + pd.Timedelta(days=1)
        out[~timed] = day.dt.tz_localize(NY).dt.tz_convert("UTC")
    return out


def close_of(day: pd.Series) -> pd.Series:
    return (day + pd.Timedelta(hours=16)).dt.tz_localize(NY).dt.tz_convert("UTC")


# ---------------------------------------------------------------- inputs
class World:
    """The case folder. Names are replaced by codes at once, so none reaches a log, a temporary file or the result."""

    def __init__(self, folder: Path, rules: dict):
        self.folder, self.rules = Path(folder), rules
        try:
            c = self.case = json.loads((self.folder / "case.json").read_text(encoding="utf-8"))
            self.through = pd.Timestamp(c["data_through"])
            self.registered = pd.Timestamp(c["registered_at"])
            self.capital, self.trials_declared = float(c["capital_usd"]), int(c["trials_declared"])
            p = c["periods"]
            self.seen = tuple(pd.Timestamp(d) for d in p["seen"])
            u = p.get("unseen")
            self.unseen = (tuple(pd.Timestamp(d) for d in u["dates"]), bool(u["used_before"])) if u else None
            self.forward = pd.Timestamp(p["forward_from"]) if p.get("forward_from") else None
            self.candidate, self.rule, self.universe = str(c["candidate"]), str(c["rule_sha256"]), c["universe"]
            ready = (len(self.rule) == 64 and self.registered.tzinfo is not None and self.universe in ("rule", "membership")
                     and self.capital > 0 and self.trials_declared > 0 and len(self.seen) == 2)
        except (OSError, KeyError, TypeError, ValueError) as e:
            raise Blocked("case.json is missing or not valid") from e
        need(ready, "case.json is not valid")
        spans = [self.seen] + ([self.unseen[0]] if self.unseen else [])
        need(all(a < b for a, b in spans), "a period ends before it starts")
        spans += [(self.forward, max(self.forward, self.through))] if self.forward is not None else []
        need(all(a[1] <= b[0] or b[1] <= a[0] for i, a in enumerate(spans) for b in spans[:i]), "the periods overlap")

        self.pool = table(self.folder / "pool.csv", ("date", "key", "group", "dollar_volume", "public_at"), ("dollar_volume",))
        books = table(self.folder / "books.csv", ("calendar", "date", "key", "weight"), ("weight",))
        need(not self.pool.duplicated(["date", "key"]).any() and not books.duplicated(["calendar", "date", "key"]).any(), "a name twice on one date")
        need(not self.pool.key.isin(CASH_TICKERS).any(), "CASH is reserved for cash")
        need((books.weight >= 0).all() and (books.groupby(["calendar", "date"]).weight.sum() <= 1 + 1e-6).all(), "books.csv: weights below 0% or above 100%")
        self.books = books
        stocks = books[~books.key.isin(CASH_TICKERS)]
        self.keys = sorted(set(self.pool.key) | set(stocks.key) | {c["benchmark"]})
        self.code = {k: f"K{i:05d}" for i, k in enumerate(self.keys)}
        self.col = {v: i for i, v in enumerate(self.code.values())}
        self.bench = self.code[c["benchmark"]]
        self.events = {}
        if (self.folder / "events.csv").is_file():
            e = table(self.folder / "events.csv", ("key", "last_session", "terminal_price", "source"), ("terminal_price",), ("last_session",))
            need(not e.key.duplicated().any() and (e.terminal_price >= 0).all() and (e.source.str.strip() != "").all(), "events.csv: repeated names, negative prices or no source")
            self.events = {k: (d, x) for k, d, x in zip(e.key, e.last_session, e.terminal_price)}

        first = min(self.pool.date.min(), books.date.min())
        self.days = pd.DatetimeIndex(cash_valuation_dates(first, self.through))
        self.at = {d: i for i, d in enumerate(self.days)}
        need(self.pool.date.isin(self.days).all() and books.date.isin(self.days).all(), "a list or book is not dated on a trading day up to data_through")
        self.prices()
        self.pool["code"] = self.pool.key.map(self.code)
        n = self.rules["buckets"]
        self.pool["bucket"] = self.pool.groupby("date").dollar_volume.transform(lambda v: np.floor((v.rank(method="first") - 1) / len(v) * n)).astype(int)
        self.pools = {self.at[d]: z.set_index("code") for d, z in self.pool.groupby("date")}
        self.pool_days = np.array(sorted(self.pools))
        self.plans = {}
        for (k, d), z in books.groupby(["calendar", "date"]):
            z = z[~z.key.isin(CASH_TICKERS) & (z.weight > 0)]
            self.plans.setdefault(k, []).append((self.at[d], {self.code[a]: float(b) for a, b in zip(z.key, z.weight)}))

    def prices(self) -> None:
        """Closing prices as observed. A missing price stays missing."""
        n, m = len(self.days), len(self.keys)
        self.P, self.last = np.full((n, m), np.nan), np.full(m, n)
        self.odd, self.without_event, self.wrong_event = 0, 0, 0
        for i, k in enumerate(self.keys):
            px = load_price_series(self.folder / "prices", k)
            if px.empty:
                continue
            s = px["close"].where(px["close"] > 0).dropna()
            s.index = s.index.normalize()
            need(not s.index.duplicated().any(), "two prices for one name on one day")
            need(s.index.max() <= self.through, "a price is dated after data_through")
            s = s[s.index >= self.days[0]]
            self.odd += int((~s.index.isin(self.days)).sum())
            s = s[s.index.isin(self.days)]
            if not len(s):
                continue
            self.P[self.days.get_indexer(s.index), i] = s
            end = int(self.days.get_indexer([s.index.max()])[0])
            if k in self.events:
                day, value = self.events[k]
                self.wrong_event += day != self.days[end]
                self.last[i] = end
                if end + 1 < n:                       # what the holder was paid, one session later; a total loss leaves 0.01%
                    self.P[end + 1, i] = max(value, 1e-4 * self.P[end, i])
            elif end < n - 6:
                self.without_event += 1
                self.last[i] = end
        self.filled = pd.DataFrame(self.P).ffill().to_numpy()       # only to value a position between two observations

    def cache(self, out: Path) -> Path:
        """The same price files under codes, plus the settlement price of names that ended."""
        out.mkdir()
        for k, c in self.code.items():
            source, target, i = self.folder / "prices" / px_cache_name(k), out / px_cache_name(c), self.col[c]
            if not source.is_file():
                continue
            if k in self.events and self.last[i] + 1 < len(self.days):
                x = pd.read_parquet(source)
                x.index = pd.to_datetime(x.index).tz_localize(None)
                x.loc[self.days[self.last[i] + 1], [q for q in x.columns if q != "Volume"]] = self.P[self.last[i] + 1, i]
                x.to_parquet(target)
            else:
                try:
                    os.link(source, target)
                except OSError:
                    shutil.copyfile(source, target)
        return out

    def pool_at(self, i: int) -> pd.DataFrame | None:
        j = np.searchsorted(self.pool_days, i, side="right") - 1
        ok = j >= 0 and (self.days[i] - self.days[self.pool_days[j]]).days <= self.rules["max_pool_age_days"]
        return self.pools[self.pool_days[j]] if ok else None

    def missing(self, i: int, j: int, codes) -> tuple[int, int, int]:
        """Name-days expected, without a price, and in a run of three or more unchanged prices, after session i up to session j."""
        c = np.array([self.col[x] for x in codes], dtype=int)
        rows = np.arange(max(i, 3), j + 1)[:, None]
        if not len(c) or not len(rows):
            return 0, 0, 0
        live, p = rows <= self.last[c], self.P
        same = (p[rows, c] == p[rows - 1, c]) & (p[rows - 1, c] == p[rows - 2, c]) & (p[rows - 2, c] == p[rows - 3, c])
        return int(live.sum()), int((np.isnan(p[rows, c]) & live).sum()), int((same & live).sum())


# ---------------------------------------------------------------- books
def inside(plan: list, w: World, a: pd.Timestamp, b: pd.Timestamp) -> tuple[list, int]:
    end = int(w.days.searchsorted(b, side="right")) - 1
    return [x for x in plan if w.days[x[0]] >= a and x[0] < end], end


def settle(plan: list, w: World, end: int) -> list:
    """Sell a name at its final payment and leave the rest as it stands. The money waits in cash until the next trade."""
    out = []
    for n, (i, target) in enumerate(plan):
        stop = plan[n + 1][0] if n + 1 < len(plan) else end
        now = {c: x for c, x in target.items() if w.last[w.col[c]] > i}
        out.append((i, now))
        base = i + 1
        for e in sorted({int(w.last[w.col[c]]) for c in now if w.last[w.col[c]] < min(stop, end)}):
            grown = {c: x * w.filled[e + 1, w.col[c]] / w.filled[base, w.col[c]] for c, x in now.items()}
            total = 1 - sum(now.values()) + sum(grown.values())
            now, base = {c: x / total for c, x in grown.items() if w.last[w.col[c]] > e}, e + 1
            out.append((e, now))
    return out


def late(plan: list, days: int) -> list:
    return [(i + days, x) for i, x in plan]


def purchases(plan: list) -> list:
    held, out = set(), []
    for i, x in plan:
        out += [(i, c) for c in x if c not in held]
        held = set(x)
    return out


def additions(plan: list, w: World) -> list:
    """Every purchase of a plan: new names, and names raised by more than 0.1 point above what they had grown to."""
    held, since, out = {}, 0, []
    dates = {i for i, _ in plan}
    for i, x in settle(plan, w, len(w.days) - 1):
        col = [w.col[c] for c in held]
        moved = np.nan_to_num(w.filled[i, col] / w.filled[since, col], nan=1.0) if since <= i else np.ones(len(col))
        grown = dict(zip(held, moved * np.array(list(held.values()))))
        total = 1 - sum(held.values()) + sum(grown.values())
        if i in dates:                                   # the other entries only pay out a name that ended
            out += [(i, c) for c, v in x.items() if c not in held or v > grown[c] / total + 1e-3]
        held, since = x, i + 1
    return out


def record(w: World, a: pd.Timestamp, b: pd.Timestamp) -> int:
    """Sessions of the shortest account of a period, counted from its first purchase and not from the calendar."""
    found = [inside(p, w, a, b) for p in w.plans.values()]
    return min((end - p[0][0] if p else 0) for p, end in found)


def positions(plan: list, end: int) -> list:
    """(name, session of the buy signal, session of the sell signal or the end)."""
    held, out = {}, []
    for i, x in plan:
        out += [(c, held.pop(c), i) for c in list(held) if c not in x]
        for c in x:
            held.setdefault(c, i)
    return out + [(c, i, end) for c, i in held.items()]


def stand_ins(plan: list, w: World, rng: np.random.Generator, per_group: int) -> list:
    """The same dates, weights and trades with random names of the same list and the same trading-volume fifth."""
    held, fifth, out = {}, {}, []
    for i, x in plan:
        pool, before = w.pool_at(i), list(held.values())           # a name just sold is not bought back
        held = {c: s for c, s in held.items() if c in x and w.last[w.col[s]] > i}
        new = [c for c in x if c not in held]
        if new:
            need(pool is not None, "no recent list for a purchase")
            col = np.array([w.col[c] for c in pool.index])
            fill = min(i + 1, len(w.days) - 1)
            free = pd.Series((w.last[col] > i) & np.isfinite(w.P[fill, col]), pool.index)
            for c in rng.permutation(new):
                fifth[c] = int(pool.bucket[c]) if c in pool.index else fifth.get(c, 0)
                groups = pool.group.reindex(list(held.values())).value_counts()
                full = groups.index[groups >= per_group]
                ok = pool.index[free & ~pool.index.isin(before + list(held.values())) & (pool.bucket == fifth[c]) & ~pool.group.isin(full)]
                need(len(ok), "no name is left to draw")
                held[c] = ok[rng.integers(len(ok))]
        out.append((i, {held[c]: v for c, v in x.items()}))
    return out


def per_group(plan: list, w: World) -> int:
    most = 1
    for i, x in plan:
        pool = w.pool_at(i)
        counts = pool.group.reindex(list(x)).value_counts() if pool is not None and x else ()
        most = max(most, int(max(counts, default=1)))
    return most


# ---------------------------------------------------------------- accounts
@lru_cache(maxsize=None)
def observed(cache: str, code: str) -> frozenset:
    x = load_price_series(Path(cache), code)
    return frozenset(x.index[x["close"] > 0].strftime("%Y-%m-%d")) if len(x) else frozenset()


def path(days, equity) -> dict:
    m = calc_metrics(pd.DataFrame({"date": days, "equity_usd": equity, "fill_mode": "next_close"}), pd.DataFrame(), 1.0)
    return {"cagr": m["cagr"], "max_drawdown": m["max_dd"], "sharpe": m["sharpe"]}


def benchmark_cagr(market: dict, start: pd.Timestamp) -> float:
    """The benchmark bought on `start`: it pays for its purchase like the candidate does."""
    z = market["days"] >= start
    return path(market["days"][z], market["line"][z] / market["line"][z][0] * market["line"][0])["cagr"]


def usual_volume(prices: pd.DataFrame, config: ExecutionCostConfig) -> pd.Series:
    """liquidity_snapshot().adv20_usd for all days at once (a test compares the two); unknown where too few earlier days have volume."""
    v = prices["dollar_volume"].where(np.isfinite(prices["dollar_volume"]) & (prices["dollar_volume"] > 0)).shift(1)
    n = config.lookback_sessions
    full, part = v.rolling(n).mean(), v.rolling(n + 1, min_periods=config.min_history_sessions).mean()
    return full.where(v.rolling(n + 1).count() == n + 1, part)


def run_book(job: dict) -> dict:
    """One book through the broker ledger, and what each name added to it. Days on which a held price is missing are left out, not set to 0."""
    folder = Path(tempfile.mkdtemp(dir=job["work"]))
    try:
        rows = [(d, c, x) for d, book in job["plan"] for c, x in {**book, "CASH": max(0.0, 1 - sum(book.values()))}.items() if x > 1e-12]
        pd.DataFrame(rows, columns=["rebalance_date", "ticker", "weight"]).to_csv(folder / "book.csv", index=False)
        cost = ExecutionCostConfig(mode=EXECUTION_COST_MODE_SPREAD_ADV_IMPACT) if job.get("impact") else None
        m = replay(target_book=folder / "book.csv", price_cache=Path(job["cache"]), output_dir=folder / "o", portfolio_kind="research",
                   starting_capital=job["capital"], fill_mode="next_close", cost_bps=job["cost"], integer_shares=True,
                   disable_concentrated_champion_filter=True, cash_carry_config=CashCarryConfig(mode="none"),
                   evidence_end_date=job["end"], execution_cost_config=cost)
        if m.get("status") != "completed":
            return {"blocked": str(m.get("reason") or m.get("status"))}
        e = pd.read_csv(folder / "o" / "equity_curve.csv")
        read = lambda name: pd.read_csv(folder / "o" / name) if (folder / "o" / name).stat().st_size > 2 else pd.DataFrame()  # noqa: E731
        h, t = read("holdings_daily.csv"), read("trades.csv")
        gain = pd.DataFrame(0.0, index=e.date, columns=["none"])
        stale = np.zeros(len(e), dtype=bool)
        if len(h):
            value = h.pivot_table(index="date", columns="ticker", values="market_value_usd", aggfunc="last").reindex(e.date).fillna(0.0)  # no row = not held
            t["paid"] = np.where(t.side == "BUY", t.gross_value, -t.gross_value) + t.fee_usd
            paid = t.pivot_table(index="date", columns="ticker", values="paid", aggfunc="sum").reindex(index=e.date, columns=value.columns).fillna(0.0)
            before = e.equity_usd.shift(1).fillna(job["capital"]).to_numpy()
            gain = (value.diff().fillna(value.iloc[:1]) - paid).div(before, axis=0)
            if np.abs(gain.sum(axis=1).to_numpy() - (e.equity_usd.to_numpy() / before - 1)).max() > 1e-8:
                return {"blocked": "the ledger rows do not add up to the account"}
            bad = {d for c, z in h.groupby("ticker") for d in set(z.date) - observed(job["cache"], c)}
            stale = e.date.isin(bad).to_numpy()
        days, line = pd.to_datetime(e.date)[~stale], (e.equity_usd / job["capital"])[~stale]
        out = {**path(days, line), "stale_days": int(stale.sum()), "summary": m.get("execution_cost_summary")}
        total = gain.sum()
        clean = lambda g: path(days, (1 + g.sum(axis=1)).cumprod().to_numpy()[~stale])  # noqa: E731
        out["without"] = {n: clean(gain.drop(columns=total.nlargest(n).index))["cagr"] for n in job.get("remove", ())}
        if "small" in job:
            g = gain.copy()
            for c, a, b in job["small"]:
                if c in g:
                    g.loc[a:b, c] = 0.0
            out["without_small"], out["gain_small"] = clean(g)["cagr"], float(gain.to_numpy().sum() - g.to_numpy().sum())
        ends = pd.Series(line.to_numpy(), pd.DatetimeIndex(days)).groupby(lambda d: d.year).last()
        out["yearly"] = (ends / ends.shift(1, fill_value=1.0) - 1).to_dict()
        if job.get("full"):
            out.update(days=pd.DatetimeIndex(days), line=line.to_numpy(), gain=gain, trades=t, holdings=h)
        return out
    finally:
        shutil.rmtree(folder, ignore_errors=True)


class Runner:
    def __init__(self, w: World, work: Path, workers: int):
        self.w, self.work, self.cache, self.pool = w, str(work), str(w.cache(work / "prices")), ProcessPoolExecutor(workers)

    def job(self, plan: list, end: int, cost: float, **more) -> dict:
        w, stop = self.w, end
        book = [(w.days[i].date().isoformat(), x) for i, x in settle([x for x in plan if x[0] < stop], w, stop)]
        return {"plan": book, "end": w.days[stop].date().isoformat(), "cost": cost, "capital": w.capital, "cache": self.cache, "work": self.work, **more}

    def run(self, jobs: list) -> list:
        return list(self.pool.map(run_book, jobs, chunksize=max(1, len(jobs) // 64)))


def day(w: World, i: int) -> str:
    return w.days[min(i, len(w.days) - 1)].date().isoformat()


def deepest(falls: list, limit: float) -> dict:
    """One calendar below the limit is enough to fail; an average is never taken."""
    return check(min(falls) >= -limit, limit=-limit, worst=min(falls), all=sorted(falls))


def small(plan: list, w: World, end: int) -> tuple[list, float]:
    """Positions bought below the dollar-volume line, and their share of all purchases."""
    out, held = [], positions(plan, end)
    for c, i, j in held:
        pool = w.pool_at(i)
        if pool is not None and c in pool.index and pool.dollar_volume[c] < w.rules["volume_line"]:
            out.append((c, day(w, i + 1), day(w, j + 1)))
    return out, len(out) / max(1, len(held))


# ---------------------------------------------------------------- 1. data
def listed_members(w: World, source: Path) -> tuple[int, int]:
    """Lists without a membership record of the last days before them, and names on a list that the record does not have."""
    m = pd.DataFrame(normalized_membership_rows(read_csv_rows(source)[1]))
    m["date"] = pd.to_datetime(m.rebalance_date, errors="coerce")
    by_date = {d: z for d, z in m.dropna(subset=["date"]).groupby("date")}
    known_dates, dates, names = pd.DatetimeIndex(sorted(by_date)), 0, 0
    for d, z in w.pool.groupby("date"):
        j = known_dates.searchsorted(d, side="right") - 1
        if j < 0 or (d - known_dates[j]).days > w.rules["max_pool_age_days"]:
            dates += 1
            continue
        x = by_date[known_dates[j]]
        members = set(x.ticker[(x.membership_end_date == "") | (x.membership_end_date >= str(d.date()))])
        names += int((~z.key.str.upper().isin(members)).sum())
    return dates, names


def ended_per_year(w: World) -> list:
    """Share of the list that ended, for every twelve months and for the last twelve."""
    a, b, step = w.pool.date.min(), w.pool.date.max(), pd.Timedelta(days=365)
    starts = [a + n * step for n in range(max(1, (b - a) // step))]
    if b - a > step and starts[-1] + step < b:
        starts.append(b - step)
    sizes, ends = w.pool.groupby("date").size(), pd.Series([w.events[k][0] for k in set(w.pool.key) if k in w.events], dtype="datetime64[ns]")
    out = []
    for x in starts:
        stop = min(x + step, b)
        out.append(float(ends.between(x, stop, inclusive="both" if stop == b else "left").sum() / sizes[(sizes.index >= x) & (sizes.index <= stop)].mean() / max((stop - x) / step, 1e-9)))
    return out


def data_stage(w: World) -> dict:
    r, pool, out = w.rules, w.pool, {}
    late_rows = int((~(known(pool.public_at) <= close_of(pool.date))).sum())
    out["public_before_signal"] = check(late_rows == 0, rows=len(pool), too_late_or_undated=late_rows)
    if w.universe == "membership":
        with tempfile.TemporaryDirectory() as t:
            source = w.folder / "membership.csv"
            ok = audit_membership_file(source, Path(t))["audit"]["pit_evidence_eligible"] if source.is_file() else None
        dates, names = listed_members(w, source) if ok else (0, 0)
        out["index_membership"] = check((None if dates else names == 0) if ok else ok, lists_without_recent_members=dates, names_that_were_not_members=names)

    unlisted = sum(1 for p in w.plans.values() for i, c in additions(p, w) if (q := w.pool_at(i)) is None or c not in q.index)
    out["bought_from_the_list"] = check(unlisted == 0, purchases_outside=unlisted)
    wrong, left = 0, set()
    for f in sorted((w.folder / "cuts").glob("*.csv")):
        until = pd.Timestamp(f.stem)
        before, after = w.books.date[w.books.date <= until], (w.books.date > until).any() and (pool.date > until).any()
        if not len(before) or not after:                                   # nothing was removed, so nothing was tested
            continue
        left.add(before.max())
        again = table(f, ("calendar", "date", "key", "weight"), ("weight",))
        a, b = (x[x.date <= until].set_index(["calendar", "date", "key"]).weight for x in (w.books, again))
        both = pd.concat([a, b], axis=1).fillna(0.0)                       # not in a book = 0% of it
        wrong += int((both.iloc[:, 0] - both.iloc[:, 1]).abs().max() > 1e-6) if len(a) and len(b) else 1
    out["same_books_without_later_data"] = check(False if wrong else None if len(left) < r["min_cuts"] else True, cuts=len(left), different=wrong)

    sizes, ended = pool.groupby("date").size(), ended_per_year(w)
    out["pool_size"] = check(sizes.min() >= r["min_pool"], smallest=int(sizes.min()))
    out["names_that_ended_are_included"] = check(min(ended) >= r["min_ended_per_year"], lowest_year=round(min(ended), 4), years=[round(x, 4) for x in ended])
    out["final_payment_known"] = check(None if w.without_event else w.wrong_event == 0, prices_stop_without_an_event=w.without_event, event_on_another_day=w.wrong_event)

    n = np.zeros(3, dtype=int)
    for k, i in enumerate(w.pool_days):
        stop = w.pool_days[k + 1] if k + 1 < len(w.pool_days) else min(len(w.days) - 1, i + 21)
        n += w.missing(i + 1, stop, w.pools[i].index)
    own = np.zeros(3, dtype=int)
    for p in w.plans.values():
        for c, i, j in positions(settle(p, w, len(w.days) - 1), len(w.days) - 1):
            own += w.missing(i + 1, min(j + 1, len(w.days) - 1), [c])
    out["prices_present"] = check(None if own[1] or n[1] > r["max_missing"] * n[0] else w.odd == 0, list_name_days=int(n[0]), list_missing=round(n[1] / max(n[0], 1), 5),
                                  own_missing_days=int(own[1]), prices_on_closed_days=w.odd)
    out["no_filled_prices"] = check(max(n[2] / max(n[0], 1), own[2] / max(own[0], 1)) <= r["max_repeated"],
                                    list_repeated=round(n[2] / max(n[0], 1), 5), own_repeated=round(own[2] / max(own[0], 1), 5))
    return out


# ---------------------------------------------------------------- 2.-4. accounts of one period
def overfitting(w: World, main: dict, bench: dict) -> tuple[dict, dict]:
    """Every rule that was tried on these years, beside the candidate. Nothing is imputed."""
    days = main["days"][1:]
    both = pd.DataFrame({"own": pd.Series(main["line"], main["days"]), "market": pd.Series(bench["line"], bench["days"])}).loc[main["days"]]
    need(both.notna().all().all(), "the benchmark has no price on some days")
    own, market = both.pct_change().iloc[1:].to_numpy().T
    X, ids = own[:, None], ["candidate"]
    if (w.folder / "trials.csv").is_file():
        t = table(w.folder / "trials.csv", ("date", "trial", "ret"), ("ret",))
        need(not t.duplicated(["date", "trial"]).any(), "trials.csv: a trial twice on one day")
        t = t.pivot(index="date", columns="trial", values="ret").reindex(days)
        if t.isna().any().any():
            return check(None, why="a trial has days without a return"), check(None)
        X, ids = np.column_stack([own, t.to_numpy()]), ids + list(t.columns)
    if len(ids) != w.trials_declared or len(days) < CANONICAL_THRESHOLDS["minimum_synchronous_observations"]:
        return check(None, why="the daily returns of some trials are missing or the period is short", declared=w.trials_declared, found=len(ids)), check(None)
    excess = X - market[:, None]
    if excess.std(axis=0).min() < 1e-12:
        return check(None, why="a trial is the same as the benchmark; its test is undefined"), check(None)
    try:
        return tests_of_trials(w, X, market, excess, ids, days)
    except ValueError as e:                                  # the shared statistics refuse a stretch without any variation
        return check(None, why=f"a statistical test is undefined: {e}"), check(None)


def tests_of_trials(w: World, X: np.ndarray, market: np.ndarray, excess: np.ndarray, ids: list, days) -> tuple[dict, dict]:
    r, white = w.rules, white_reality_check(excess, ids)
    tests = {"trials": len(ids), "white_p": max(x["p_value"] for x in white["results"])}
    ok = white["passed"]
    if len(ids) > 1:
        sharpe, pbo = deflated_sharpe(excess, ids, 0), cscv_pbo(excess, ids)[0]
        tests.update(deflated_sharpe_probability=sharpe["probability"], overfitting_probability=pbo["probability"])
        ok = ok and sharpe["passed"] and pbo["passed"]

    picked, folds, start = [], [], r["min_train"]
    while start + r["test"] <= len(days):
        k = selected_trial(ids, sharpe_vector(excess[: start - r["embargo"]]))[1]
        part = slice(start, start + r["test"])
        picked.append(np.column_stack([X[part, k], market[part]]))
        folds.append({"from": str(days[start].date()), "kept_the_candidate": k == 0})
        start += r["test"]
    if len(folds) < r["min_folds"]:
        return check(ok, **tests), check(None, folds=len(folds))
    a, b = (np.prod(1 + np.vstack(picked), axis=0) ** (252 / (len(folds) * r["test"])) - 1)
    return check(ok, **tests), check(a > b, best_rule_so_far=float(a), benchmark=float(b), folds=folds)


def winners(w: World, plan: list, books: list, end: int, main: dict, draws: list) -> dict:
    """How the money was made. Looks ahead on purpose, so it is an account of the past and never an input."""
    r, F = w.rules, w.filled
    top = {}
    for i in {i for p in [plan, *books] for i, _ in purchases(p)}:
        pool, j = w.pool_at(i), i + 1 + r["winner_sessions"]
        if pool is not None and j <= end:
            col = [w.col[c] for c in pool.index]
            x = pd.Series(F[j, col] / F[i + 1, col], pool.index).dropna()
            top[i] = set(x.nlargest(max(1, round(len(x) * r["winner_share"]))).index)

    def describe(p: list) -> dict:
        p = settle(p, w, end)
        bought = [(i, c) for i, c in purchases(p) if i in top]
        kept, days = [], []
        for c, i, j in positions(p, end):
            a, b, k = i + 1, min(j + 1, end), w.col[c]
            days.append((w.days[b] - w.days[a]).days)
            rise = np.nanmax(F[a:min(a + r["rise_sessions"], end) + 1, k]) / F[a, k] - 1
            if rise >= r["min_rise"]:
                kept.append((F[b, k] / F[a, k] - 1) / rise)
        return {"found": float(np.mean([c in top[i] for i, c in bought])) if bought else None, "kept": float(np.median(kept)) if kept else None, "days": days}

    own, rand = describe(plan), [describe(p) for p in books]
    middle = lambda k: float(np.median([x[k] for x in rand if x[k] is not None])) if any(x[k] is not None for x in rand) else None  # noqa: E731
    total = main["gain"].sum().sort_values(ascending=False)
    groups = w.pool.drop_duplicates("code", keep="last").set_index("code").group.reindex(total.index)
    by_group = total.groupby(groups.to_numpy()).sum()
    usual = pd.DataFrame([d["yearly"] for d in draws]).median()
    yearly = [g.sum().nlargest(3).index for _, g in main["gain"].groupby(main["gain"].index.str[:4])]
    return {"gate": False, "winners_found": own["found"], "winners_found_random": middle("found"),
            "share_of_rise_kept": own["kept"], "share_of_rise_kept_random": middle("kept"),
            "holding_days": holding_period_stats(pd.DataFrame({"holding_days": own["days"]})),
            "share_of_gain_from_best": {n: float(total.head(n).sum() / total.sum()) for n in r["remove"]},
            "gain_by_group": {str(k): float(v) for k, v in by_group.sort_values(ascending=False).items()},
            "different_names_in_yearly_top3": f"{len({c for y in yearly for c in y})}/{sum(len(y) for y in yearly)}",
            "gain_by_year": {str(k): float(v) for k, v in main["gain"].sum(axis=1).groupby(main["gain"].index.str[:4]).sum().items()},
            "years_ahead_of_random": f"{sum(v > usual[y] for y, v in main['yearly'].items())}/{len(usual)}"}


def liquidity(w: World, run: Runner, plan: list, end: int, main: dict) -> tuple[dict, dict]:
    """Order size against dollar volume, spread, impact and the days needed to sell, at the stated capital and at a multiple."""
    r = w.rules
    usual, large = run.run([run.job(plan, end, r["cost_bps"], impact=True, capital=w.capital * k) for k in (1, r["larger_capital"])])
    if "blocked" in usual or not (usual["summary"] or {}).get("coverage_complete"):
        return check(None, why="high, low or volume is missing for some orders"), {}
    config, slow = ExecutionCostConfig(mode=EXECUTION_COST_MODE_SPREAD_ADV_IMPACT), []
    for c, z in main["holdings"].groupby("ticker"):                                # every day it is held, not only after a trade
        volume = usual_volume(load_price_series(Path(run.cache), c, include_liquidity=True), config).reindex(pd.to_datetime(z.date))
        slow += list(z.market_value_usd.to_numpy() / (r["exit_share"] * volume.to_numpy()))
    if not np.isfinite(slow).all():
        return check(None, why="the dollar volume of a held name is missing"), {}
    s = usual["summary"]
    report = {"capital_usd": w.capital, "cagr_with_spread_and_impact": usual["cagr"], "mean_cost_bps": s["gross_weighted_total_cost_bps"],
              "largest_order_of_daily_volume": s["max_participation_rate"], "p95_order_of_daily_volume": s["p95_participation_rate"],
              "days_to_sell_longest": float(max(slow)), "days_to_sell_p95": float(np.quantile(slow, 0.95)),
              "capital_at_the_limit_usd": float(w.capital * r["max_exit_days"] / max(slow)), "capacity": s["capacity_scenarios"],
              f"cagr_at_{r['larger_capital']}x_capital": large.get("cagr")}
    return check(max(slow) <= r["max_exit_days"], **report), report


def period(w: World, run: Runner, a: pd.Timestamp, b: pd.Timestamp, kind: str) -> tuple[dict, dict]:
    """Checks (they decide) and reports (they do not) of one period."""
    r, cost = w.rules, w.rules["cost_bps"]
    plans = {k: inside(p, w, a, b) for k, p in w.plans.items()}
    need(all(p for p, _ in plans.values()), "a calendar has no trade in the period")
    end = max(e for _, e in plans.values())
    first = min(p[0][0] for p, _ in plans.values())
    jobs = {("base", k): run.job(p, e, cost, full=True, remove=r["remove"], small=small(p, w, e)[0]) for k, (p, e) in plans.items()}
    jobs["market"] = run.job([(first, {w.bench: 1.0})], end, cost, full=True)
    done = dict(zip(jobs, run.run(list(jobs.values()))))
    need(not any("blocked" in x for x in done.values()), "the ledger refused a book: a price is missing on a trading day")
    market = done["market"]
    need(all(x["stale_days"] == 0 for x in done.values()), "a held price is missing on some days")

    def ahead(x: dict, start: int) -> float:
        return x["cagr"] - benchmark_cagr(market, w.days[min(start + 1, end)])

    leads = {k: ahead(done["base", k], p[0][0]) for k, (p, _) in plans.items()}
    middle = sorted(leads, key=leads.get)[(len(leads) - 1) // 2]       # nobody picks the lucky calendar: the rest is judged on the middle one
    (plan, end), main = plans[middle], done["base", middle]
    small_share = small(plan, w, end)[1]
    rng, most = np.random.default_rng(r["seed"]), per_group(plan, w)
    books = [stand_ins(plan, w, rng, most) for _ in range(r["draws"])]
    jobs = {("stress", k): run.job(late(plan, days), end, cost * times) for k, (times, days) in STRESS.items()}
    jobs.update({("random", n): run.job(p, end, cost, remove=r["remove"], small=small(p, w, end)[0]) for n, p in enumerate(books)})
    done.update(zip(jobs, run.run(list(jobs.values()))))
    need(not any("blocked" in x for k, x in done.items() if k[0] == "stress"), "the ledger refused a delayed book: a price is missing on a trading day")
    draws = [x for k, x in done.items() if k[0] == "random" and "blocked" not in x]
    beaten = lambda own, other: float(np.mean([own > x for x in other])) if other else None  # noqa: E731
    checks, report = {}, {}
    lead, unusable = leads[middle], 1 - len(draws) / r["draws"]
    checks["calendars"] = check(None if len(plans) < r["min_calendars"] else True, count=len(plans))
    checks["ahead_of_benchmark"] = check(lead >= (0.0 if kind == "forward" else r["min_lead"]), cagr=main["cagr"], benchmark=main["cagr"] - lead, lead=lead, leads=sorted(leads.values()))
    share = beaten(main["cagr"], [x["cagr"] for x in draws])
    checks["ahead_of_random"] = check(None if unusable > r["max_unusable_draws"] else share >= (r["forward_beaten"] if kind == "forward" else r["min_beaten"]),
                                      beaten=share, random_median=float(np.median([x["cagr"] for x in draws])) if draws else None, draws=len(draws),
                                      unusable=round(unusable, 3), days_left_out_mean=float(np.mean([x["stale_days"] for x in draws])) if draws else None)
    checks["drawdown_every_calendar"] = deepest([done["base", k]["max_drawdown"] for k in plans], r["max_drawdown"])
    stress = {k: {"cagr": done["stress", k]["cagr"], "lead": ahead(done["stress", k], plan[0][0] + STRESS[k][1]), "max_drawdown": done["stress", k]["max_drawdown"]} for k in STRESS}
    checks["cost_and_delay"] = check(all(stress[k]["lead"] >= 0 for k in BINDING), binding=list(BINDING), **stress)
    checks["can_be_sold"], report["liquidity"] = liquidity(w, run, plan, end, main)
    if kind == "seen":
        checks["overfitting"], checks["walk_forward"] = overfitting(w, main, market)
    report["without_best_names"] = {"gate": False, **{n: {"cagr": main["without"][n], "lead": main["without"][n] - main["cagr"] + lead,
                                    "random_beaten": beaten(main["without"][n], [x["without"][n] for x in draws])} for n in r["remove"]}}
    report["volume_line"] = {"gate": False, "line_usd": r["volume_line"], "purchases_below": small_share, "gain_from_below": main["gain_small"],
                             "cagr_without": main["without_small"], "random_beaten_without": beaten(main["without_small"], [x["without_small"] for x in draws])}
    report["winners"] = winners(w, plan, books, end, main, draws)
    frame = pd.DataFrame({"date": main["days"], "equity": main["line"]})
    report["years"] = [{k: v[k] for k in ("year", "actual_return", "max_drawdown", "partial")} for v in (yearly_window(frame, y) for y in sorted(set(main["days"].year)))]
    report["sessions"] = len(main["days"])
    return checks, report


# ---------------------------------------------------------------- grades
def first_look(w: World, looks: Path) -> str | None:
    """Why the unseen period is not independent for this rule, or None. The look is written down before any return is calculated."""
    (a, b), used = w.unseen
    if used:
        return "the period was used before"
    rows = [json.loads(x) for x in looks.read_text(encoding="utf-8").splitlines() if x] if looks.is_file() else []
    if any(x["rule_sha256"] != w.rule and x["from"] <= str(b.date()) and x["to"] >= str(a.date()) for x in rows):
        return "another rule was tested on these dates"
    if not any(x["rule_sha256"] == w.rule and x["from"] == str(a.date()) and x["to"] == str(b.date()) for x in rows):
        with looks.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "rule_sha256": w.rule, "from": str(a.date()), "to": str(b.date())}) + "\n")
    return None


def evaluate(folder: Path, looks: Path | None = None, workers: int = 3, rules: dict | None = None) -> dict:
    """The five grades in order. A later grade is not opened before the earlier ones have passed."""
    rules, folder = {**RULES, **(rules or {})}, Path(folder)
    out = {"schema": VERSION, "gate_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), "rules": rules, "grades": {k: {"name": v, "status": "NOT_OPENED"} for k, v in STAGES.items()},
           "research_only": True, "promotion_allowed": False, "orders_allowed": False}
    grades, step = out["grades"], "data"
    try:
        w = World(folder, rules)
        out.update(candidate=w.candidate, rule_sha256=w.rule, inputs={f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(folder.glob("*.*")) if f.is_file()})
        checks = data_stage(w)
        grades[step].update(status=status(checks), checks=checks)
        if grades[step]["status"] != "PASS":
            return out
        with tempfile.TemporaryDirectory(prefix="gate_") as t:
            run = Runner(w, Path(t), workers)
            try:
                step = "economic"
                checks, report = period(w, run, *w.seen, "seen")
                grades[step].update(status=status(checks), checks=checks, report=report)
                if grades[step]["status"] != "PASS":
                    return out
                step = "independent"
                need(w.unseen is not None, "no unseen period is left; wait for the forward record")
                (a, b), _ = w.unseen
                need(record(w, a, b) >= rules["min_unseen_sessions"], "the accounts of the unseen period are short")
                why = first_look(w, looks or folder.parent / "looks.jsonl")
                need(why is None, why or "")
                checks, report = period(w, run, a, b, "unseen")
                grades[step].update(status=status(checks), checks=checks, report=report)
                if grades[step]["status"] != "PASS":
                    return out
                step = "forward"
                need(w.forward is not None and w.registered < close_of(pd.Series([w.forward]))[0], "no forward period after the registration")
                sessions = record(w, w.forward, w.through)
                if sessions < rules["min_forward_sessions"]:
                    grades[step].update(status="WAITING", sessions=sessions, needed=rules["min_forward_sessions"])
                    return out
                checks, report = period(w, run, w.forward, w.through, "forward")
                grades[step].update(status=status(checks), checks=checks, report=report)
                if grades[step]["status"] == "PASS":
                    grades["live"].update(status="HUMAN_DECISION", why="this program cannot approve; the owner decides")
            finally:
                run.pool.shutdown()
    except Blocked as e:
        grades[step].update(status="BLOCKED", why=str(e))
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder", type=Path)
    p.add_argument("--out", type=Path, help="full result; an existing file is never replaced")
    p.add_argument("--looks", type=Path, help="record of every rule that opened an unseen period (default: looks.jsonl beside the case folder)")
    p.add_argument("--workers", type=int, default=3)
    a = p.parse_args(argv)
    if a.out and a.out.exists():
        p.error("the output file already exists")
    result = evaluate(a.folder, a.looks, a.workers)
    if a.out:
        with a.out.open("x", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=1, default=lambda x: x.item() if hasattr(x, "item") else str(x))
    for g in result["grades"].values():
        not_passed = [k for k, c in g.get("checks", {}).items() if not c["ok"]]
        print(f"{g['name']}: {g['status']}" + (f" ({', '.join(not_passed) or g.get('why', '')})" if not_passed or g.get("why") else ""))
    marks = {g["status"] for g in result["grades"].values()}
    return 1 if "FAIL" in marks else 0 if "HUMAN_DECISION" in marks else 2


if __name__ == "__main__":
    raise SystemExit(main())
