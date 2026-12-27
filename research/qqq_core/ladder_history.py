"""Past years of the exposure ladder beside QQQ, and what is left after tax in two kinds of Korean account. NOT NEW EVIDENCE.

The rule, the data and the account are SYSTEM_V1's, already read; only the tax differs. No rule is chosen here.

  export R1000_PRIVATE_DATA_DIR=<private store>
  python research/qqq_core/ladder_history.py        # -> results/ladder_history.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import system_v1 as system  # noqa: E402

RESULT = system.st.HERE / "results" / "ladder_history.json"
ISA, FUND = 0.099, 0.005          # tax on the gain when the account is closed; yearly extra cost assumed for a Korean 2x fund
STARTS, YEARS = ("1973-01-01", "1999-12-31", "2006-12-29", "2015-12-31"), (3, 5, 10, 20)


def yearly(x, years: float):
    return x ** (1 / years) - 1


def closed(x, tax: float = ISA):
    """What is left of a value grown from 1 when the gain is taxed once, at the end."""
    return x - tax * np.maximum(x - 1, 0)


def main() -> int:
    d, state = system.market()
    korean = d.assign(two=d["two"] - FUND / 252)
    out: dict = {"note": "seen years, not new evidence; costs 25bp a side; allowances, dividend tax and currency are left out", "to": system.END, "spans": {}}
    for a in STARTS:
        r = {}
        for name in ("qqq", "ladder"):
            x = {k: system.account(t.loc[a:].iloc[1:], system.PLANS[name], state, tax=tax)
                 for k, t, tax in (("before_tax", d, 0.0), ("ordinary", d, system.TAX), ("isa", korean, 0.0))}
            n = (x["isa"].index[-1] - x["isa"].index[0]).days / 365.25
            r[name] = {k: float(yearly(closed(v.iloc[-1]) if k == "isa" else v.iloc[-1], n)) for k, v in x.items()} | {"drop": system.st.drop(x["before_tax"])}
        out["spans"][a] = r
    one, two = (system.account(t, system.PLANS[p], state) for t, p in ((d, "qqq"), (korean, "ladder")))
    q, v = (m.groupby(m.index.to_period("M")).last() for m in (one, two))
    out["isa_windows"] = {y: {"ahead": float((g > 1).mean()), "worst_per_year": float(yearly(g.min(), y)), "middle_per_year": float(yearly(g.median(), y))}
                          for y in YEARS for g in [(closed(v / v.shift(12 * y)) / closed(q / q.shift(12 * y))).dropna()]}
    full = system.account(d, system.PLANS["ladder"], state)
    y = pd.DataFrame({"qqq": one, "ladder": full}).pipe(lambda f: f.groupby(f.index.year).last()).pct_change(fill_method=None).loc[1973:].dropna()
    out["years"] = {int(k): {c: round(float(x), 4) for c, x in row.items()} for k, row in y.iterrows()}
    out["years_ahead"] = [int((y["ladder"] > y["qqq"]).sum()), len(y)]
    RESULT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "years"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
