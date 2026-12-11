"""Clean 7y backtest v1: PIT R1000 (IWB N-PORT), verified tickers, Yahoo prices, regime gears.

Rules (fixed a priori, not optimized):
- Universe at date t: latest IWB N-PORT with available_from <= t, verified ticker, price >= $5,
  20d median dollar volume >= $20M, >= 260 trading days of history.
- Signal at month-end close t, trade at close t+1. Regime computed at close d, applied at close d+1.
- Costs: 10 bps per side stocks, 3 bps ETFs. Returns from Adj Close (total return).
- Only `verified` CUSIP->ticker mappings enter the universe (`partial` ones can be another issuer).
- The $5 filter uses the as-traded close (later splits undone), not Yahoo's split-adjusted Close.
- Regime breadth counts only names that were index members (by filing availability) on that day.
- A held name with no price on a day keeps its last price; the next valid quote is reconciled
  against it (no return is dropped). Such held-days are counted and reported.
- A trade needs a quote on its execution day; otherwise that name waits (weight unchanged)
  and the rebalance is retried the next session. Deferrals are counted and reported.
"""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np, pandas as pd

import os
REPO = Path(__file__).resolve().parents[2]
DS = REPO / "data_system"
PRIV = Path(os.environ.get("R1000_PRIVATE_DATA_DIR") or (DS / "private"))
# Run outputs (NAV, trades) derive from licensed prices: keep them in the private store.
OUT = Path(os.environ.get("CLEAN_V2_OUT") or (PRIV / "backtest_clean_v2")); OUT.mkdir(parents=True, exist_ok=True)
AS_TRADED = None   # set by load(): close as traded that day (later splits undone)
ETFS = ["SPY", "QQQ", "IWB", "RSP", "IEF", "GLD", "BIL", "SHY", "TLT", "HYG", "LQD", "^VIX", "^VIX3M"]


def positive_prices(prices):
    return prices.where(np.isfinite(prices) & prices.gt(0))


# ---------------------------------------------------------------- data
def load():
    sys.path.insert(0, str(DS / "collectors"))
    from common import security_key
    from verify_identifiers import raw_close
    m = pd.read_csv(DS/"public/identifiers/cusip_ticker_map.csv", dtype=str)
    m = m[m.status == "verified"][["security_key", "ticker"]]
    h = pd.read_csv(DS/"public/iwb_membership/iwb_nport_holdings.csv.gz", dtype={"cusip": str, "isin": str})
    h = h[h.asset_cat == "EC"].copy()
    h["security_key"] = [security_key(c, i) for c, i in zip(h["cusip"], h["isin"])]
    h = h.merge(m, on="security_key")
    h["avail"] = pd.to_datetime(h.available_from_et, utc=True).dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize() + pd.Timedelta(days=1)
    tickers = sorted(set(h.ticker) | set(ETFS))
    adj, close, vol, raw = {}, {}, {}, {}
    for t in tickers:
        p = PRIV/"prices_yahoo"/f"{t}.parquet"
        if not p.exists(): continue
        df = pd.read_parquet(p)
        if len(df) < 30: continue
        adj[t], close[t], vol[t] = positive_prices(df["Adj Close"]), positive_prices(df["Close"]), df["Volume"]
        raw[t] = positive_prices(raw_close(df))
    A = pd.DataFrame(adj).sort_index(); C = pd.DataFrame(close).reindex(A.index); V = pd.DataFrame(vol).reindex(A.index)
    P = pd.DataFrame(raw).reindex(A.index)
    A = A[A.index >= "2018-12-01"]; C = C.loc[A.index]; V = V.loc[A.index]; P = P.loc[A.index]
    spy_days = A["SPY"].dropna().index
    A, C, V, P = A.loc[spy_days], C.loc[spy_days], V.loc[spy_days], P.loc[spy_days]
    # End on the last complete session: a fresh download can hold SPY's bar before the stocks'.
    stocks = [c for c in A.columns if c not in ETFS]
    had = A[stocks].shift(1).notna(); has = A[stocks].notna() & had
    share = has.sum(axis=1) / had.sum(axis=1).replace(0, np.nan)
    while len(share) and share.iloc[-1] < 0.95:
        share = share.iloc[:-1]
    A, C, V, P = A.loc[share.index], C.loc[share.index], V.loc[share.index], P.loc[share.index]
    global AS_TRADED
    AS_TRADED = P                      # as-traded close for price-level rules
    return h, A, C, V

def macro():
    d = pd.read_csv(DS/"public/macro_fred/DGS10.csv", parse_dates=["date"]).set_index("date")["value"]
    return d

# ---------------------------------------------------------------- signals
def sectors():
    p = pd.read_csv(DS/"public/identifiers/sec_company_profile.csv", dtype=str)
    return p.set_index("ticker")["ff12"].fillna("Unknown").to_dict()

def capped_picks(ranked, keepers, n, sector_of, cap):
    """Keepers first, then best-ranked names, with at most floor(cap*n) names per FF12 sector."""
    if cap is None: return (keepers + [t for t in ranked if t not in keepers])[:n]
    limit = max(1, int(np.floor(cap * n + 1e-9))); cnt = {}; out = []
    for t in keepers + [t for t in ranked if t not in keepers]:
        sec = sector_of.get(t, "Unknown")
        if cnt.get(sec, 0) >= limit: continue
        cnt[sec] = cnt.get(sec, 0) + 1; out.append(t)
        if len(out) == n: break
    return out

def membership_mask(h, index, cols):
    """True where the column was an index member on that day, by filing availability."""
    mask = pd.DataFrame(False, index=index, columns=cols)
    snaps = sorted(h.avail.unique())
    for k, a in enumerate(snaps):
        end = snaps[k + 1] if k + 1 < len(snaps) else None
        rows = (index >= a) & ((index < end) if end is not None else True)
        names = [c for c in h.loc[h.avail == a, "ticker"].unique() if c in mask.columns]
        mask.loc[rows, names] = True
    return mask

def membership_at(h, t):
    av = h[h.avail <= t]
    if av.empty: return set(), pd.Series(dtype=float)
    last = av.avail.max(); snap = av[av.avail == last]
    return set(snap.ticker), snap.groupby("ticker").pct.sum()

def stock_scores(A, C, V, members, t):
    i = A.index.get_loc(t)
    if i < 260: return pd.Series(dtype=float)
    cols = sorted(c for c in members if c in A.columns)   # set order varies by process
    a = A[cols].iloc[: i + 1]
    if AS_TRADED is None:
        raise RuntimeError("load() must run first: the $5 filter needs as-traded prices")
    px = AS_TRADED.reindex(columns=cols).iloc[i]; hist = a.notna().sum()
    dv = (C[cols].iloc[i-19:i+1] * V[cols].iloc[i-19:i+1]).median()
    ok = (px >= 5) & (hist >= 260) & (dv >= 20e6) & a.iloc[-1].notna()
    a = a.loc[:, ok[ok].index]
    if a.shape[1] == 0: return pd.Series(dtype=float)
    last = a.iloc[-1]
    m12 = a.iloc[-22] / a.iloc[-253] - 1
    m6 = a.iloc[-22] / a.iloc[-127] - 1
    r3 = last / a.iloc[-64] - 1
    hi = last / a.iloc[-252:].max()
    f = pd.DataFrame({"m12": m12, "m6": m6, "hi": hi, "r3": r3}).dropna()
    r = f.rank(pct=True)
    score = 0.35*r.m12 + 0.25*r.m6 + 0.25*r.hi + 0.15*r.r3
    order = sorted(score.index, key=lambda t: (-score[t], t))   # ties broken by ticker
    return score.reindex(order)

def regime_table(A, C, univ_cols, dgs10, member_mask=None):
    spy = A["SPY"]; sma200 = spy.rolling(200).mean(); sma50 = spy.rolling(50).mean()
    s = pd.DataFrame(index=A.index)
    s["trend"] = np.where(spy > sma200, 1, -1)
    s["cross"] = np.where(sma50 > sma200, 1, -1)
    if member_mask is None:
        raise ValueError("regime breadth needs a point-in-time membership mask")
    px = positive_prices(A[univ_cols]); ma = px.rolling(200).mean()
    live = member_mask.reindex(index=A.index, columns=univ_cols).fillna(False).astype(bool) & ma.notna() & px.notna()
    above = ((px > ma) & live).sum(axis=1) / live.sum(axis=1).replace(0, np.nan)
    s["breadth"] = pd.Series(np.select([above > 0.60, above < 0.40], [1, -1], 0),
                             index=A.index).where(above.notna())
    vix = C["^VIX"].ffill(); term = (C["^VIX"] / C["^VIX3M"]).ffill()
    s["vix"] = np.select([vix < 20, vix > 30], [1, -1], 0) + np.where(term > 1.0, -1, 0)
    cr = (A["HYG"] / A["IEF"]); s["credit"] = np.where(cr > cr.rolling(100).mean(), 1, -1)
    y = dgs10.reindex(A.index).ffill().shift(1)   # FRED daily, 1-day lag
    s["rates"] = np.where(y - y.shift(63) > 0.75, -1, 0)
    dd = spy / spy.rolling(63).max() - 1
    s["crash"] = np.where(dd < -0.08, -2, 0)
    factors = ["trend", "cross", "breadth", "vix", "credit", "rates", "crash"]
    s["score"] = s[factors].sum(axis=1, min_count=len(factors))
    s["breadth_raw"] = above
    return s

def exposure_from_score(x, lev_attack=1.0):
    if x >= 4: return lev_attack
    if x >= 1: return 1.0
    if x >= 0: return 0.8
    if x >= -2: return 0.5
    if x >= -4: return 0.25
    return 0.0

def defensive_pick(A, i):
    """BIL unless IEF or GLD beat BIL over 6 months and sit above their 200-day average."""
    bil = A["BIL"].iloc[i] / A["BIL"].iloc[i-126] - 1
    best, br = "BIL", bil
    for t in ["IEF", "GLD"]:
        s = A[t].iloc[: i + 1]
        r = s.iloc[-1] / s.iloc[-127] - 1
        if np.isfinite(r) and r > br and s.iloc[-1] > s.iloc[-200:].mean(): best, br = t, r
    return best

class Regime:
    """Equity exposure in [0, cap]. mode: none | score | v1 | fast."""
    def __init__(self, mode, A, C, univ_cols, dgs10, vol_target=None, cap=1.0, member_mask=None):
        self.mode, self.A, self.cap, self.vol_target = mode, A, cap, vol_target
        self.reg = regime_table(A, C, univ_cols, dgs10, member_mask) if mode != "none" else None
        spy = A["SPY"]; self.spy = spy
        self.sma200, self.sma50, self.sma20 = spy.rolling(200).mean(), spy.rolling(50).mean(), spy.rolling(20).mean()
        self.hi20 = spy.rolling(20).max(); self.r10 = spy / spy.shift(10) - 1; self.r20 = spy / spy.shift(20) - 1
        cr = A["HYG"] / A["IEF"]; self.credit_off = cr < cr.rolling(100).mean()
        self.vix = C["^VIX"].ffill()
        self.brake = 1.0; self.crash = False
    def vol_coef(self, R, picks, i):
        if not self.vol_target or not len(picks): return 1.0
        b = R[list(picks)].iloc[i-62:i+1].mean(axis=1)
        v = b.std() * np.sqrt(252)
        return float(np.clip(self.vol_target / v, 0.3, self.cap)) if v > 0 else 1.0
    def exposure(self, d, i, R, picks, nav_dd, weekly_day):
        if self.mode == "none": return 1.0
        if self.mode == "score": return exposure_from_score(self.reg.score.loc[d], self.cap)
        spy = self.spy.loc[d]; br = self.reg.breadth_raw.loc[d]
        if self.mode == "v1":
            t = 1.0 if spy > self.sma200.loc[d] else (0.3 if br < 0.40 else 0.5)
            if nav_dd <= -0.18: self.brake = min(self.brake, 0.3)
            elif nav_dd <= -0.12: self.brake = min(self.brake, 0.6)
            if self.brake < 1 and spy > self.sma200.loc[d] and spy >= self.hi20.loc[d]: self.brake = 1.0
            return min(t * self.vol_coef(R, picks, i) * self.brake, self.cap)
        if self.mode == "fast":
            if self.vix.loc[d] > 35 or self.r10.loc[d] < -0.07: self.crash = True
            elif self.crash and spy > self.sma20.loc[d]: self.crash = False
            votes = int(spy < self.sma200.loc[d]) + int(self.credit_off.loc[d]) + int(br < 0.40)
            base = {0: 1.0, 1: 1.0, 2: 0.6, 3: 0.3}[votes]
            if spy > self.sma50.loc[d] and self.r20.loc[d] > 0 and self.vix.loc[d] < 25: base = max(base, 0.8)
            if self.crash: base = min(base, 0.3)
            return min(base * self.vol_coef(R, picks, i) if self.vol_target else base, self.cap)
        raise ValueError(self.mode)

# ---------------------------------------------------------------- simulation
def defer_unquoted(tgt: pd.Series, w: pd.Series, quoted: set) -> tuple[pd.Series, list]:
    """Hold back trades in names with no quote on the execution day.

    A target change without a quote waits for the next session. Every unquoted
    holding keeps its marked value. Scale the quoted targets to fit the available gross budget.
    """
    allk = tgt.index.union(w.index)
    cur = w.reindex(allk).fillna(0.0)
    new = tgt.reindex(allk).fillna(0.0)
    wait = [tk for tk in allk if abs(new[tk] - cur[tk]) > 1e-6 and tk not in quoted]
    frozen = [tk for tk in allk if tk not in quoted and
              (abs(new[tk]) > 1e-12 or abs(cur[tk]) > 1e-12)]
    if not frozen:
        return tgt, []
    kept = cur[frozen]
    rest_t = tgt.drop(frozen, errors="ignore")
    room = max(1.0 - kept.sum(), 0.0)
    if rest_t.sum() > room and rest_t.sum() > 0:
        rest_t = rest_t * (room / rest_t.sum())
    return pd.concat([rest_t, kept[kept.abs() > 1e-12]]), wait


def settle_rebalance(w, target, quoted, cost_stock, cost_etf, *, exact=False):
    """Return post-fee weights, NAV multiplier and trade notionals in pre-fee NAV units."""
    tickers = target.index.union(w.index)
    current = w.reindex(tickers, fill_value=0.0)
    target = target.reindex(tickers, fill_value=0.0)
    tradable = tickers.intersection(sorted(quoted))
    rates = pd.Series(np.where(tradable.isin(ETFS), cost_etf, cost_stock), index=tradable)
    moves = target.loc[tradable] - current.loc[tradable]
    fee = float((moves.abs() * rates).sum())
    frozen = current.drop(index=tradable)
    frozen_value = float(frozen.sum())
    if (not exact and not frozen_value) or not fee:
        return target[target.gt(1e-12)], 1.0 - fee, moves

    # Pay the exact fee for the quoted trades without changing the marked
    # dollars of any frozen holding. Allocate the available gross budget to
    # quoted targets in their original proportions.
    desired = target.loc[tradable]
    desired_value = float(desired.sum())
    shares = desired / desired_value if desired_value else desired
    gross_target = float(target.sum())
    nav_ratio = 1.0 - fee
    for _ in range(24):
        tradable_target = shares * max(nav_ratio * gross_target - frozen_value, 0.0)
        moves = tradable_target - current.loc[tradable]
        next_ratio = 1.0 - float((moves.abs() * rates).sum())
        if abs(next_ratio - nav_ratio) <= 1e-12 and next_ratio > 0:
            post_fee = pd.concat([tradable_target, frozen]) / next_ratio
            return post_fee[post_fee.gt(1e-12)], next_ratio, moves
        nav_ratio = next_ratio
    raise ValueError("rebalance fee did not converge")


def stop_only(w, stopped, quoted, stock_fee, etf_fee):
    """Only filled sales and idle cash can fund BIL. Never scale a survivor."""
    sales = w.index.intersection(sorted(stopped))
    wait = sorted(set(sales) - quoted)
    filled = sales.intersection(sorted(quoted))
    moves = -w.loc[filled].copy()
    funds = max(0., 1. - float(w.sum())) - float(moves.sum()) * (1. - stock_fee)
    if funds > 1e-12:
        if "BIL" in quoted:
            moves.loc["BIL"] = funds / (1. + etf_fee)
        else:
            wait.append("BIL")
    fee = -float(moves.loc[filled].sum()) * stock_fee + moves.get("BIL", 0.) * etf_fee
    post = w.add(moves, fill_value=0.) / (1. - fee)
    return post[post.gt(1e-12)], 1. - fee, moves, wait


def retain_monthly(w, picks, quoted, stock_fee, etf_fee, *, trim_only=False):
    """Keep incumbent notionals. Split residual among entrants, then BIL or cash."""
    held, chosen = set(w.index) - {"BIL"}, set(picks)
    entrants = chosen - held
    current = w.to_dict()
    wait = (held - chosen | entrants) - quoted
    ratio = 1.
    for _ in range(32):
        post = {t: v for t, v in current.items() if t not in quoted}
        for t in sorted(held & chosen):
            if t in quoted:
                post[t] = min(current[t], .20 * ratio)
            elif current[t] > .20 * ratio:
                wait.add(t)
        pool = max(0., ratio - sum(post.values()))
        if entrants and not trim_only:
            piece = min(.20 * ratio, pool / len(entrants))
            for t in sorted(entrants & quoted):
                post[t] = piece
            pool -= piece * len(entrants & quoted)
        if "BIL" in quoted:
            post["BIL"] = max(pool, 0.)
        elif pool > 1e-10 or ("BIL" in current and entrants):
            wait.add("BIL")
        delta = {t: post.get(t, 0.) - current.get(t, 0.) for t in sorted(set(post) | set(current))}
        next_ratio = 1. - sum(abs(v) * (etf_fee if t == "BIL" else stock_fee)
                              for t, v in delta.items())
        if abs(next_ratio - ratio) < 1e-13:
            weights = pd.Series(post, dtype=float).sort_index() / next_ratio
            return weights[weights > 1e-12], next_ratio, pd.Series(delta, dtype=float), sorted(wait)
        ratio = next_ratio
    raise ValueError("retention settlement did not converge")


def run(h, A, C, V, dgs10, *, n=20, keep=40, regime="none", vol_target=None, lev_attack=1.0, stop=None, sector_cap=None,
        weight="equal", start="2019-12-31", cost_stock=0.0010, cost_etf=0.0003, margin_spread=0.01,
        min_change=0.2, name="main", research_policy=None):
    # Additional execution modes are opt-in and cannot enter the legacy grid.
    if research_policy not in (None, "ACCOUNTED", "RET_STOP", "RET_MONTHLY"):
        raise ValueError("unknown research policy")
    if research_policy and (regime != "none" or lev_attack != 1 or weight != "equal"
                            or not (0 <= cost_stock < .1 and 0 <= cost_etf < .1)):
        raise ValueError("research comparison requires unlevered equal targets and bounded fees")
    events, daily, reasons = [], [], set()
    A = positive_prices(A)
    C = positive_prices(C)
    days = A.index[A.index >= start]
    sector_of = sectors() if sector_cap else {}
    univ_cols = sorted(set(h.ticker) & set(A.columns))
    mask = membership_mask(h, A.index, univ_cols) if regime != "none" else None
    RG = Regime(regime, A, C, univ_cols, dgs10, vol_target=vol_target, cap=lev_attack, member_mask=mask)
    month_end = set(pd.Series(days, index=days).groupby([days.year, days.month]).max())
    week_end = set(pd.Series(days, index=days).groupby([days.isocalendar().year, days.isocalendar().week]).max())
    # A missing bar keeps the last price, so the next valid quote carries the full move.
    R = A.ffill().pct_change(fill_method=None)
    stale_held, deferred = [], []
    bil_r = R["BIL"].fillna(0)
    w = pd.Series(dtype=float); nav = 1.0; nav_peak = 1.0; navs, logs, trades, stops = [], [], [], []
    picks_w = pd.Series(dtype=float)          # equity sleeve weights (sum 1)
    stopped = set(); peak = {}
    pend = False; exp_cur = 1.0; def_asset = "BIL"
    for k, d in enumerate(days):
        i = A.index.get_loc(d)
        gap = []
        if len(w):
            gap = [t for t in w.index if abs(w[t]) > 1e-12 and not np.isfinite(A[t].iloc[i])]
            stale_held.extend((d, t) for t in gap)
            r = R.iloc[i].reindex(w.index).fillna(0.0)   # NaN only before a name's first price
            v = w * (1 + r)
            debt = max(w.sum() - 1.0, 0.0) * (1 + bil_r.iloc[i] + margin_spread / 252)
            cash = max(1.0 - w.sum(), 0.0)
            rel = v.sum() - debt + cash
            nav *= rel; w = v / rel
        if pend:
            live = picks_w.drop(list(stopped), errors="ignore")
            eq = live * exp_cur
            tgt = eq.copy()
            rest = 1.0 - eq.sum()
            if rest > 1e-9: tgt = pd.concat([tgt, pd.Series({def_asset: rest})])
            tgt = tgt.groupby(level=0).sum()
            allk = tgt.index.union(w.index)
            if research_policy == "RET_MONTHLY":
                allk = allk.union(["BIL"])
            volume = V.loc[d].reindex(allk)
            executable = (A.loc[d].reindex(allk).notna() & C.loc[d].reindex(allk).notna()
                          & np.isfinite(volume) & volume.gt(0) & ~allk.str.startswith("^"))
            quoted = set(allk[executable])
            if research_policy == "RET_MONTHLY" and ("MONTHLY" in reasons or "CAP" in reasons):
                trim = "MONTHLY" not in reasons
                names = (set(w.index) - {"BIL"} - stopped) if trim else set(live.index)
                settled, nav_ratio, moves, wait = retain_monthly(
                    w, names, quoted, cost_stock, cost_etf, trim_only=trim)
            elif research_policy == "RET_STOP" and reasons == {"STOP"}:
                settled, nav_ratio, moves, wait = stop_only(w, stopped, quoted, cost_stock, cost_etf)
            else:
                tgt, wait = defer_unquoted(tgt, w, quoted)
                settled, nav_ratio, moves = settle_rebalance(
                    w, tgt, quoted, cost_stock, cost_etf, exact=bool(research_policy))
            if wait:
                deferred.extend((d, tk) for tk in wait)
            if research_policy:
                before_cash = 1 - float(w.sum())
                after_cash = nav_ratio * (1 - float(settled.sum()))
                fees = sum(abs(v) * (cost_etf if t in ETFS else cost_stock) for t, v in moves.items())
                if (min(after_cash, before_cash) < -1e-10 or min(settled.values, default=0) < 0
                        or abs(before_cash - moves.sum() - fees - after_cash) > 1e-10
                        or abs(1 - fees - nav_ratio) > 1e-10):
                    raise ValueError("unfunded rebalance")
                for tk, move in moves.items():
                    if abs(move) <= 1e-12:
                        continue
                    prior = float(w.get(tk, 0))
                    kind = ("defense_change" if tk in ETFS else
                            "stop_exit" if tk in stopped and tk not in settled else
                            "monthly_membership_exit" if tk not in settled else
                            "new_entry" if prior == 0 else "survivor_reweight")
                    events.append(dict(date=d, ticker=tk, action=kind, triggers=sorted(reasons),
                                       before=prior, move=float(move), nav_before=nav,
                                       cost=abs(move) * (cost_etf if tk in ETFS else cost_stock),
                                       after=float(settled.get(tk, 0))))
                if not wait:
                    reasons.clear()
            nav *= nav_ratio
            for tk, move in moves[moves.abs().gt(1e-6)].items():
                before = float(w.get(tk, 0))
                trades.append((d, tk, before, before + float(move)))
            held_now = [tk for tk in settled.index if tk not in ETFS and settled[tk] > 1e-12]
            for tk in held_now:              # trailing stops track actual holdings only
                if tk not in peak: peak[tk] = A[tk].iloc[: i + 1].ffill().iloc[-1]
            for tk in list(peak):            # zero weight (e.g. exposure 0) drops the stop state
                if tk not in held_now: peak.pop(tk)
            w = settled; pend = bool(wait)
        if research_policy:
            daily.append((d, w.to_dict()))
        nav_peak = max(nav_peak, nav)
        navs.append((d, nav, w.sum(), exp_cur, "STALE_HELD" if gap else "OBSERVED"))
        if k == len(days) - 1: break
        # signals at today's close, executed tomorrow
        for tk in list(peak):
            px = A[tk].iloc[i]
            if np.isfinite(px):
                peak[tk] = max(peak[tk], px)
                if stop and px < peak[tk] * (1 - stop) and tk not in stopped:
                    stopped.add(tk); pend = True; stops.append((d, tk))
                    reasons.add("STOP")
        if research_policy == "RET_MONTHLY" and any(
                v > .20 + 1e-10 for t, v in w.items() if t not in ETFS):
            reasons.add("CAP")
            pend = True
        if d in month_end:
            members, _ = membership_at(h, d)
            sc = stock_scores(A, C, V, members, d)
            if len(sc):
                # a stop fired at today's close still sells tomorrow: that name sits out this
                # month's selection; stops from earlier in the month expire here as before
                fresh = {t for t in stopped if (d, t) in stops}
                if research_policy:
                    # A still-unfilled stop survives the monthly reset.
                    fresh.update(stopped.intersection(w.index))
                held = [t for t in picks_w.index if t in sc.index and t not in stopped]
                rank = {t: r for r, t in enumerate(sc.index)}
                keepers = sorted([t for t in held if rank[t] < keep], key=rank.get)
                picks = capped_picks([t for t in sc.index if t not in fresh], keepers, n, sector_of, sector_cap)
                if weight == "score":
                    s_ = sc.reindex(picks); s_ = s_ - s_.min() + 0.05; picks_w = s_ / s_.sum()
                else:
                    picks_w = pd.Series(1.0 / len(picks), index=picks)
                stopped = fresh; pend = True
                reasons.add("MONTHLY")
                logs.append({"date": d, "universe": len(sc), "picks": ",".join(picks)})
        e_new = (exp_cur if RG.reg is not None and pd.isna(RG.reg.at[d, "breadth_raw"]) else
                 RG.exposure(d, i, R, picks_w.index, nav / nav_peak - 1, d in week_end))
        da = defensive_pick(A, i) if e_new < 1 else def_asset
        if regime == "fast" and d not in week_end and not RG.crash and e_new > exp_cur:
            e_new = exp_cur                      # re-risking waits for the weekly check
        if abs(e_new - exp_cur) >= min_change - 1e-9 or pend or (e_new < 1 and da != def_asset):
            if e_new != exp_cur or da != def_asset:
                reasons.add("EXPOSURE")
            exp_cur, def_asset = e_new, da; pend = True
    nv = pd.DataFrame(navs, columns=["date", "nav", "gross", "exposure", "valuation_status"]).set_index("date")
    tr = pd.DataFrame(trades, columns=["date", "ticker", "w_from", "w_to"])
    lg = pd.DataFrame(logs); lg.attrs["stops"] = stops; lg.attrs["final_w"] = w.copy()
    lg.attrs["stale_held"] = stale_held; lg.attrs["deferred"] = deferred
    if research_policy:
        lg.attrs.update(events=events, daily=daily)
    return nv, tr, lg, RG.reg

def metrics(nav, bench):
    r = nav.pct_change().dropna(); yrs = (nav.index[-1] - nav.index[0]).days / 365.25
    cagr = (nav.iloc[-1] / nav.iloc[0]) ** (1 / yrs) - 1
    dd = (nav / nav.cummax() - 1).min()
    vol = r.std() * np.sqrt(252)
    down = np.sqrt((np.minimum(r, 0.0) ** 2).mean()) * np.sqrt(252)   # downside deviation, target 0
    out = {"cagr": cagr, "mdd": dd, "vol": vol, "sharpe": r.mean() / r.std() * np.sqrt(252),
           "sortino": r.mean() * 252 / down, "calmar": cagr / abs(dd), "total": nav.iloc[-1] / nav.iloc[0] - 1}
    m = nav.resample("ME").last().pct_change().dropna()
    for bn, b in bench.items():
        bm = b.reindex(nav.index).resample("ME").last().pct_change().dropna().reindex(m.index)
        up, dn = bm > 0, bm < 0
        out[f"up_capture_{bn}"] = m[up].mean() / bm[up].mean()
        out[f"down_capture_{bn}"] = m[dn].mean() / bm[dn].mean()
        out[f"beat_up_months_{bn}"] = (m[up] > bm[up]).mean()
        out[f"beat_down_months_{bn}"] = (m[dn] > bm[dn]).mean()
    return out
