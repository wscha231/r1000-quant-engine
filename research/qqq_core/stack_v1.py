"""50% QLD + 25% gold + 25% trend following. Registration: prereg/STACK_V1.md. RESEARCH ONLY.

Inputs in <R1000_PRIVATE_DATA_DIR>/qqq_core/stack (never committed): Yahoo adjusted closes, FRED series, monthly gold prices.

  python research/qqq_core/stack_v1.py fetch    # download the inputs
  python research/qqq_core/stack_v1.py proxy    # the stand-in for trend funds against the real ones, 2010-01 to 2026-11
  python research/qqq_core/stack_v1.py run      # once -> results/stack_v1.json
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
RAW = Path(os.environ.get("R1000_PRIVATE_DATA_DIR") or (HERE.parents[1] / "data_system" / "private")) / "qqq_core" / "stack"
RESULT = HERE / "results" / "stack_v1.json"

# ---- registered constants
MIX = {"two": 0.50, "gold": 0.25, "trend": 0.25}
SIDE, FUND, GOLD_FEE = 0.0025, 0.0145, 0.004          # cost per side; loan spread + fee of the 2x fund; yearly fee on gold before GLD
OLD, THIRDS = ("1973-01-01", "2007-02-28"), [("1973-01-01", "1984-12-31"), ("1985-01-01", "1995-12-31"), ("1996-01-01", "2007-02-28")]
SEEN, LAST = [("2007-12-31", "2026-12-18"), ("2016-02-29", "2026-12-18")], "2026-12-18"
CHECK = ("2010-01", "2026-11")
FUNDS = ["RYMFX", "AQMIX", "AMFAX", "MFTFX", "WTMF", "EVOIX", "FMF", "PQTIX", "ABYIX", "DBMF", "KMLM", "CTA", "AHLT"]
FX = {"DEXJPUS": (-1, ["INTDSRJPM193N", "IRSTCI01JPM156N"]), "DEXUSUK": (1, ["IR3TIB01GBM156N"]), "DEXCAUS": (-1, ["IR3TIB01CAM156N"]),
      "DEXSZUS": (-1, ["IRSTCI01CHM156N"]), "DEXUSAL": (1, ["IR3TIB01AUM156N"]), "DEXUSEU": (1, ["IR3TIB01DEM156N"])}
BONDS = {"DGS2": 2, "DGS5": 5, "DGS10": 10, "DGS30": 30}
STOCKS = {"^GSPC": "IR3TIB01USM156N", "^N225": "JP", "^FTSE": "IR3TIB01GBM156N", "^GSPTSE": "IR3TIB01CAM156N", "^AORD": "IR3TIB01AUM156N",
          "^HSI": "IR3TIB01USM156N", "^GDAXI": "IR3TIB01DEM156N", "^FCHI": "IR3TIB01DEM156N"}
STOCK_DIVIDEND, NASDAQ_DIVIDEND, NDX_DIVIDEND = 0.025, 0.015, 0.003      # yearly, where only a price index exists
LOOKS, VOL_DAYS, TARGET, FLOOR = (21, 63, 252), 126, 0.10, {"bond": 0.01, "fx": 0.05, "stock": 0.05}
TRADE, FEE = 0.0003, 0.015                            # stand-in: cost per side of the traded amount; yearly fund fee
MIN_CORR, EDGE, WORST_THIRD = 0.5, 0.005, -0.010
YAHOO = ["SPY", "^SP500TR", "QQQ", "QLD", "^NDX", "^IXIC", "GLD", "GC=F", *STOCKS, *FUNDS]
FRED = ["DTB3", "IR3TIB01USM156N", *BONDS, *FX, *sorted({s for _, x in FX.values() for s in x})]
TABLES = {"gold_monthly": "https://raw.githubusercontent.com/datasets/gold-prices/main/data/monthly.csv",
          "spx_dividends": "https://raw.githubusercontent.com/datasets/s-and-p-500/main/data/data.csv"}      # Shiller: dividends of the last 12 months


# ---- inputs
def fred(sid: str) -> pd.Series:
    d = pd.read_csv(RAW / f"{sid}.csv")
    return pd.Series(pd.to_numeric(d.iloc[:, 1], errors="coerce").to_numpy(), pd.to_datetime(d.iloc[:, 0])).dropna()


def on(s: pd.Series, days: pd.DatetimeIndex, limit: int | None = None) -> pd.Series:
    """The last known value on each day, never older than `limit` days of the list."""
    return s.reindex(days.union(s.index)).ffill(limit=limit).reindex(days)


def rate(sids: list[str], days: pd.DatetimeIndex) -> pd.Series:
    """Yearly interest: the last full month's average, known at the month's end. A later series replaces an earlier one."""
    out = fred(sids[0])
    for s in sids[1:]:
        n = fred(s)
        out = pd.concat([out[out.index < n.index[0]], n])
    out.index = out.index + pd.offsets.MonthBegin(1)
    return on(out, days) / 100


def cash(days: pd.DatetimeIndex) -> pd.Series:
    d = on(fred("DTB3"), days).shift(1) / 100
    return (365 * d / (360 - 91 * d) * pd.Series(days, days).diff().dt.days / 365).fillna(0.0)


def load() -> tuple[pd.DataFrame, pd.DatetimeIndex]:
    p = pd.read_csv(RAW / "prices.csv", index_col=0, parse_dates=True)
    return p, p.loc["1971-02-05":LAST, "^GSPC"].dropna().index


def change(p: pd.DataFrame, t: str, days: pd.DatetimeIndex) -> pd.Series:
    return p[t].reindex(days).pct_change(fill_method=None)


# ---- the stand-in for trend funds
def markets(p: pd.DataFrame, days: pd.DatetimeIndex) -> tuple[pd.DataFrame, dict[str, str]]:
    """Daily returns over cash of every market the stand-in trades."""
    out, kind, bill = {}, {}, cash(days)
    for s, years in BONDS.items():
        y = on(fred(s), days, 5) / 100
        y0, n = y.shift(1), 2 * years
        out[s] = y0 / 2 * (1 - (1 + y / 2) ** -n) / (y / 2) + (1 + y / 2) ** -n - 1 + y0 / 252 - bill
        kind[s] = "bond"
    home = rate(["IR3TIB01USM156N"], days)
    for s, (sign, r) in FX.items():
        x = on(fred(s), days, 5)
        out[s] = (x if sign == 1 else 1 / x).pct_change(fill_method=None) + (rate(r, days) - home) / 252
        kind[s] = "fx"
    for t, r in STOCKS.items():
        x = on(p[t].dropna(), days, 10)
        out[t] = x.pct_change(fill_method=None) + (STOCK_DIVIDEND - rate(FX["DEXJPUS"][1] if r == "JP" else [r], days)) / 252
        kind[t] = "stock"
    return pd.DataFrame(out), kind


def positions(x: pd.DataFrame, kind: dict[str, str]) -> pd.DataFrame:
    """Amounts held per unit of the account, decided at each month's last close: the average sign of the last 1, 3 and 12 months."""
    month = x.index.to_period("M")
    ends = np.flatnonzero(np.r_[month[1:] != month[:-1], False])
    logs, rows = np.log1p(x), {}
    for i in ends[ends >= max(LOOKS)]:
        full = x.columns[x.iloc[i - max(LOOKS) + 1:i + 1].notna().sum() >= 0.95 * max(LOOKS)]
        past = x[full].iloc[i - VOL_DAYS + 1:i + 1].fillna(0.0)
        side = sum(np.sign(logs[full].iloc[i - k + 1:i + 1].sum()) for k in LOOKS) / len(LOOKS)
        vol = past.std() * 252 ** 0.5
        groups = pd.Series({c: kind[c] for c in full})
        w = side / vol.clip(lower=groups.map(FLOOR)) / groups.map(groups.value_counts())
        size = float((past @ w).std() * 252 ** 0.5)
        rows[x.index[i]] = w * (TARGET / size) if size > 0 else w * 0
    return pd.DataFrame(rows).T.reindex(columns=x.columns)


def stand_in(x: pd.DataFrame, kind: dict[str, str], bill: pd.Series) -> pd.Series:
    """Daily returns after costs and fee. A month-end decision is traded at the next session's close."""
    w = positions(x, kind).fillna(0.0)
    held = w.reindex(x.index).ffill().shift(1)                    # in force after the close of the session following the decision
    traded = held.fillna(0.0).diff().abs().sum(axis=1)
    r = (held.shift(1) * x.fillna(0.0)).sum(axis=1) + bill - TRADE * traded - FEE / 252
    return r[held.shift(1).notna().any(axis=1)]


def fund_group(p: pd.DataFrame, days: pd.DatetimeIndex) -> pd.Series:
    """Equal money each month in every trend fund that has prices for the whole month."""
    x, out = pd.DataFrame({t: change(p, t, days) for t in FUNDS}), []
    for _, g in x.groupby(days.to_period("M")):
        v = (1 + g.loc[:, g.notna().all()]).cumprod().mean(axis=1)
        out.append(v / v.shift(1).fillna(1.0) - 1)
    return pd.concat(out).where(x.notna().any(axis=1))


def by_month(r: pd.Series) -> pd.Series:
    return np.log1p(r).groupby(r.index.to_period("M")).sum()


def proxy(p: pd.DataFrame, days: pd.DatetimeIndex) -> tuple[pd.Series, pd.Series, dict]:
    bill = cash(days)
    x, kind = markets(p, days)
    fake, real = stand_in(x, kind, bill), fund_group(p, days)
    a, b = by_month(fake).loc[CHECK[0]:CHECK[1]], by_month(real).loc[CHECK[0]:CHECK[1]]
    gap = float((a - b).mean() * 12)
    return fake, real, {"months": len(a), "correlation": float(a.corr(b)), "stand_in_per_year": float(a.mean() * 12), "funds_per_year": float(b.mean() * 12),
                        "vol": [float(s.std() * 12 ** 0.5) for s in (a, b)], "haircut": max(0.0, gap), "valid": bool(a.corr(b) >= MIN_CORR)}


# ---- accounts
def table(p: pd.DataFrame, days: pd.DatetimeIndex, fake: pd.Series, real: pd.Series, haircut: float) -> pd.DataFrame:
    d = pd.DataFrame({"cash": cash(days)})
    y = pd.read_csv(RAW / "spx_dividends.csv", index_col=0, parse_dates=True)
    spx = change(p, "^GSPC", days) + on(y["Dividend"] / y["SP500"], days) / 252
    for t in ("^SP500TR", "SPY"):                                                         # VFINX on Yahoo lacks its dividends before 1987
        spx = change(p, t, days).combine_first(spx)
    nas = change(p, "^IXIC", days) + NASDAQ_DIVIDEND / 252
    nas = change(p, "QQQ", days).combine_first((change(p, "^NDX", days) + NDX_DIVIDEND / 252).combine_first(nas))
    d["spy"], d["qqq"] = spx, nas
    d["two"] = change(p, "QLD", days).combine_first(2 * nas - d["cash"] - FUND / 252)
    g = pd.read_csv(RAW / "gold_monthly.csv")
    g = pd.Series(np.log(g["Price"].to_numpy(float)), pd.to_datetime(g["Date"] + "-15"))
    monthly = np.exp(g.reindex(g.index.union(days)).interpolate("time").reindex(days)).pct_change(fill_method=None)
    future = on(p["GC=F"].dropna(), days, 5).pct_change(fill_method=None)
    d["gold"] = change(p, "GLD", days).combine_first(future.where(days > pd.Timestamp("2000-08-31")).combine_first(monthly) - GOLD_FEE / 252)
    d["trend"] = real.where(days > pd.Timestamp(OLD[1])).combine_first(fake - haircut / 252)
    return d


def account(r: pd.DataFrame, mix: dict[str, float], side: float = SIDE) -> pd.Series:
    """Value of the account from 1.0, reset at the first close of each quarter. Cash trades free."""
    x, want = r[list(mix)].to_numpy(float), np.array(list(mix.values()))
    if np.isnan(x).any():
        raise SystemExit("BLOCKED: a return is missing")
    paid = np.array([k != "cash" for k in mix])
    q = r.index.to_period("Q")
    first, w, v, out = np.r_[False, q[1:] != q[:-1]], want.copy(), 1.0, []
    for i in range(len(x)):
        g = 1 + float(w @ x[i])
        v, w = v * g, w * (1 + x[i]) / g
        if first[i]:
            v, w = v * (1 - side * float(np.abs(want - w)[paid].sum())), want.copy()
        out.append(v)
    return pd.Series([1.0, *out], [r.index[0] - pd.Timedelta(days=1), *r.index])


def cagr(v: pd.Series) -> float:
    return float((v.iloc[-1] / v.iloc[0]) ** (365.25 / (v.index[-1] - v.index[0]).days) - 1)


def drop(v: pd.Series) -> float:
    return float((v / v.cummax() - 1).min())


def compare(v: pd.Series, s: pd.Series, q: pd.Series, a: str, b: str) -> dict:
    """The account, the S&P 500 and the Nasdaq between two dates."""
    v, s, q = (x.loc[a:b] for x in (v, s, q))
    u = by_month(v.pct_change().dropna()) - by_month(q.pct_change().dropna())
    return {"cagr": cagr(v), "spy": cagr(s), "qqq": cagr(q), "times_spy": cagr(v) / cagr(s), "qqq_times_spy": cagr(q) / cagr(s),
            "drop": [drop(x) for x in (v, s, q)], "vol": [float(x.pct_change().std() * 252 ** 0.5) for x in (v, s, q)],
            "t_against_qqq": float(u.mean() / u.std() * len(u) ** 0.5)}


def goal_windows(v: pd.Series, s: pd.Series, years: int) -> dict:
    """Of all windows of `years` starting at a month-end: the share with 1.5x the S&P (or no loss where the S&P lost),
    the share with a drawdown within 5 points of the S&P's, and the share with both."""
    e = v.groupby(v.index.to_period("M")).tail(1).index
    hit = []
    for a in e:
        b = a + pd.DateOffset(years=years)
        if b > v.index[-1]:
            break
        x, y = v.loc[a:b], s.loc[a:b]
        hit.append((cagr(x) >= 1.5 * cagr(y) if cagr(y) > 0 else cagr(x) >= 0, drop(x) >= drop(y) - 0.05))
    h = np.array(hit)
    return {"windows": len(h), "return": float(h[:, 0].mean()), "drawdown": float(h[:, 1].mean()), "both": float(h.all(axis=1).mean())}


def verdict(valid: bool, old: dict, thirds: list[dict]) -> dict:
    gates = {"return": old["cagr"] - old["qqq"] >= EDGE, "drawdown": old["drop"][0] >= old["drop"][2],
             "every_third": all(t["cagr"] - t["qqq"] >= WORST_THIRD for t in thirds)}
    gates = {k: bool(v) for k, v in gates.items()}
    return {"gates": gates, "verdict": "BLOCKED" if not valid else "PASS" if all(gates.values()) else "FAIL"}


def run() -> dict:
    p, days = load()
    fake, real, check = proxy(p, days)
    if not check["valid"]:
        return {"proxy": check, "decision": {"verdict": "BLOCKED"}}
    d = table(p, days, fake, real, check["haircut"]).loc[OLD[0]:]
    v, s, q = account(d, MIX), account(d, {"spy": 1.0}), account(d, {"qqq": 1.0})
    old, thirds = compare(v, s, q, *OLD), [compare(v, s, q, *x) for x in THIRDS]
    others = {"10bp": account(d, MIX, 0.0010), "gold_and_cash": account(d, {"two": .5, "gold": .25, "cash": .25}), "trend_only": account(d, {"two": .5, "trend": .5}),
              "cash_only": account(d, {"two": .5, "cash": .5}), "no_haircut": account(d.assign(trend=d["trend"] + check["haircut"] / 252 * (d.index <= OLD[1])), MIX)}
    spans = {"old": OLD, "2000_2009": ("1999-12-31", "2009-12-31"), "all": ("1973-01-01", LAST), **{a[:7]: (a, b) for a, b in SEEN}}
    e = (1 + d["trend"]).cumprod()
    return {"decision": verdict(check["valid"], old, thirds), "proxy": check, "old": old, "thirds": thirds,
            "spans": {k: compare(v, s, q, *x) for k, x in spans.items()},
            "others": {n: {k: {j: compare(o, s, q, *x)[j] for j in ("cagr", "times_spy", "drop")} for k, x in spans.items()} for n, o in others.items()},
            "goal": {f"{n}_{y}y": goal_windows(x, s, y) for n, x in (("stack", v), ("qqq", q)) for y in (5, 10)},
            "trend_alone": {f"{a[:4]}-{b[:4]}": [cagr(e.loc[a:b]), drop(e.loc[a:b])] for a, b in [*THIRDS, SEEN[0]]},
            "years": {y: [float(x.loc[str(y)].iloc[-1] / x.loc[:f"{max(y - 1, 1973)}"].iloc[-1 if y > 1973 else 0] - 1) for x in (v, s, q)] for y in range(1973, 2027)}}


def fetch() -> None:
    import requests
    import yfinance as yf
    RAW.mkdir(parents=True, exist_ok=True)
    for name, url in [(s, f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}") for s in FRED] + list(TABLES.items()):
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        if "html" in r.text[:200].lower():
            raise SystemExit(f"BLOCKED: {name} is not served as a table")
        (RAW / f"{name}.csv").write_bytes(r.content)
    d = yf.download(YAHOO, start="1965-01-01", auto_adjust=False, progress=False, threads=4)["Adj Close"]
    if d[YAHOO].notna().sum().min() < 250:
        raise SystemExit("BLOCKED: a price series is missing")
    d[YAHOO].to_csv(RAW / "prices.csv")


def main(argv: list[str]) -> int:
    if argv == ["fetch"]:
        fetch()
    elif argv == ["proxy"]:
        print(json.dumps(proxy(*load())[2], indent=1))
    elif argv == ["run"]:
        if RESULT.exists():
            raise SystemExit(f"{RESULT.name} exists: the registered run happens once")
        if subprocess.run(["git", "status", "--porcelain", "--", str(HERE)], capture_output=True, text=True, check=True).stdout.strip():
            raise SystemExit("commit the registration and the code first")
        code = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True, cwd=HERE).stdout.strip()
        inputs = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(RAW.iterdir())}
        RESULT.write_text(json.dumps({"code_sha": code, "inputs": inputs, **run()}, indent=1) + "\n", encoding="utf-8")
        print(RESULT.read_text(encoding="utf-8"))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
