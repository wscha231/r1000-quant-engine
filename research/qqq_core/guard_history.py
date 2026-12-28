"""What PAPER_GUARD_V1.md's rule would have done since 1999, beside QQQ 100%. A description of known years, not a test.

  export R1000_PRIVATE_DATA_DIR=<private store>
  python research/qqq_core/guard_history.py      # -> results/guard_history.json (dates, weights and returns; no prices)

Inputs: those of exposure_v2.py and <store>/qqq_core/gold/{GLD,GC}.csv (adjusted closes of the fund and of gold futures,
which stand in before the fund began, less its fee).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exposure_v2 as ex  # noqa: E402
import paper_guard as guard  # noqa: E402
import part1 as p1  # noqa: E402

RESULT = p1.HERE / "results" / "guard_history.json"
GOLD_FEE = 0.004
WINDOWS = {"since_1999": "1999-03-10", "since_2007": "2006-12-29", "since_2010": "2009-12-31", "last_10_years": "2016-12-16"}
SPLITS = {"half_gold": 0.5, "all_cash": 0.0, "all_gold": 1.0}      # share of the money outside QQQ that goes to gold


def returns() -> pd.DataFrame:
    r = p1.us_returns()[0][["one", "cash"]]
    read = lambda n: pd.read_csv(p1.STORE.parent / "gold" / f"{n}.csv", index_col=0, parse_dates=True)["adj"]  # noqa: E731
    future = read("GC").reindex(r.index, method="ffill").pct_change(fill_method=None) - GOLD_FEE / 252
    return r.assign(gold=read("GLD").pct_change().reindex(r.index).fillna(future))


def account(r: pd.DataFrame, share: pd.Series, gold: float = 0.5, late: int = 0) -> tuple[pd.Series, list]:
    """Daily value and trades [day, share before, share after]. A month-end's share is set at the next close, only when it changes."""
    month = r.index.to_period("M")
    want = share.reindex(month - 1 - late).fillna(1.0).to_numpy()
    first = np.r_[False, month[1:] != month[:-1]]
    x, w, have, value, out, trades = r[["one", "cash", "gold"]].to_numpy(float), np.array([1.0, 0, 0]), 1.0, 1 - guard.RULES["cost"], [1.0], []
    for i in range(1, len(r)):
        up = 1 + float(w @ np.where(w > 0, x[i], 0.0))
        value, w = value * up, w * (1 + np.nan_to_num(x[i])) / up
        if first[i] and want[i] != have:
            new = np.array([want[i], (1 - want[i]) * (1 - gold), (1 - want[i]) * gold])
            value *= 1 - guard.RULES["cost"] * float(abs(new - w).sum())
            trades.append([r.index[i], have, want[i]])
            w, have = new, want[i]
        out.append(value)
    return pd.Series(out, r.index), trades


def main() -> int:
    r, share = returns(), ex.qqq_exposure().clip(upper=1.0)
    navs = {"QQQ": p1.buy_hold(r["one"], guard.RULES["cost"])}
    for k, g in SPLITS.items():
        navs[k], trades = account(r, share, g)
    navs["half_gold_one_month_late"], _ = account(r, share, late=1)
    n = pd.DataFrame(navs)
    year = n.groupby(n.index.year).last()
    grown = (1 + r.fillna(0)).cumprod()
    peak = n["QQQ"] / n["QQQ"].cummax() - 1
    ends = [t[0] for t in trades[1:]] + [r.index[-1]]
    out = {"last": f"{r.index[-1]:%Y-%m-%d}", "months": {guard.STATES[k]: int(v) for k, v in share.value_counts().items()},
           "windows": {k: {c: {"cagr": ex.cagr(n.loc[a:, c]), "mdd": ex.mdd(n.loc[a:, c]), "volatility": float(n.loc[a:, c].pct_change().std() * 252 ** 0.5)}
                           for c in n} for k, a in WINDOWS.items()},
           "by_year": (year / year.shift().fillna(1.0) - 1)[["QQQ", "half_gold"]].round(4).rename(index=str).to_dict("index"),
           "trades": [{"day": f"{d:%Y-%m-%d}", "qqq_from": a, "qqq_to": b, "qqq_below_its_high": round(float(peak[d]), 4), "until": f"{e:%Y-%m-%d}",
                       "then": {k: round(float(grown[c][e] / grown[c][d] - 1), 4) for k, c in (("QQQ", "one"), ("gold", "gold"), ("bills", "cash"))}}
                      for (d, a, b), e in zip(trades, ends)]}
    RESULT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("last", "months", "windows")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
