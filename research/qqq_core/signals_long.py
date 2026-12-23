"""Choose stock signals on 1963-2006 large-cap portfolios, then test them once on 2007-2026.

Registration: prereg/SIGNALS_V1.md. Input: six Kenneth French "25 Portfolios" CSV zips in
<R1000_PRIVATE_DATA_DIR>/qqq_core/french. RESEARCH ONLY; the source tables are never committed.

  python research/qqq_core/signals_long.py run    # the single registered run -> results/signals_long_v1.json
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
RAW = Path(os.environ.get("R1000_PRIVATE_DATA_DIR") or (REPO / "data_system" / "private")) / "qqq_core" / "french"

# ---- registered constants
TABLE = "Average Value Weighted Returns -- Monthly"
CHOOSE = ("1963-07", "2006-12")
TEST = ("2007-01", "2026-10")
KEEP_T, PASS_T, WEAK_T = 2.0, 2.0, 1.0
SIGNALS = {  # name: (file, good column, bad column), always in the largest size fifth
    "trend": ("25_Portfolios_ME_Prior_12_2", "BIG HiPRIOR", "BIG LoPRIOR"),
    "profitability": ("25_Portfolios_ME_OP_5x5", "BIG HiOP", "BIG LoOP"),
    "low_issuance": ("25_Portfolios_ME_NI_5x5", "BIG NegNI", "BIG HiNI"),
    "low_asset_growth": ("25_Portfolios_ME_INV_5x5", "BIG LoINV", "BIG HiINV"),
    "low_accruals": ("25_Portfolios_ME_AC_5x5", "BIG LoAC", "BIG HiAC"),
    "value": ("25_Portfolios_5x5", "BIG HiBM", "BIG LoBM"),
}


def table(text: str, title: str = TABLE) -> pd.DataFrame:
    """The monthly table that follows `title`, as fractions. The first column is YYYYMM."""
    lines = text.splitlines()
    i = next(k for k, line in enumerate(lines) if line.strip() == title) + 1
    while not lines[i].startswith(","):
        i += 1
    head = [c.strip() for c in lines[i].split(",")[1:]]
    rows = {}
    for line in lines[i + 1:]:
        if not re.match(r"^\s*\d{6}\s*,", line):
            break
        p = line.split(",")
        rows[pd.Period(p[0].strip(), "M")] = [float(x) for x in p[1:len(head) + 1]]
    d = pd.DataFrame.from_dict(rows, orient="index", columns=head)
    return d.mask(d <= -99) / 100


def load(raw: Path = RAW) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Monthly good-minus-bad return and good-side return of each signal."""
    spread, good = {}, {}
    for name, (f, g, b) in SIGNALS.items():
        with zipfile.ZipFile(raw / f"{f}.zip") as z:
            t = table(z.read(z.namelist()[0]).decode("latin1"))
        spread[name], good[name] = t[g] - t[b], t[g]
    s, g = pd.DataFrame(spread).loc[CHOOSE[0]:TEST[1]], pd.DataFrame(good).loc[CHOOSE[0]:TEST[1]]
    want = pd.period_range(CHOOSE[0], TEST[1], freq="M")
    if not s.index.equals(want) or s.isna().any().any():
        raise SystemExit("BLOCKED: months are missing from the largest size fifth")
    return s, g


def stats(x: pd.Series) -> dict:
    x = x.to_numpy(float)
    sd = x.std(ddof=1)
    return {"months": len(x), "mean_per_year": float(x.mean() * 12), "vol_per_year": float(sd * 12 ** 0.5),
            "t": float(x.mean() / (sd / len(x) ** 0.5))}


def choose(early: pd.DataFrame) -> list[str]:
    if early.index.max() > pd.Period(CHOOSE[1], "M"):
        raise ValueError("signals may only be chosen on months up to " + CHOOSE[1])
    return [c for c in early if stats(early[c])["t"] >= KEEP_T]


def verdict(kept: list[str], t: float | None) -> tuple[str, float]:
    if not kept or t is None or t < WEAK_T:
        return "FAIL", 0.0
    return ("PASS", 0.40) if t >= PASS_T else ("WEAK", 0.20)


def beta_adjusted(x: pd.Series, m: pd.Series) -> dict:
    b = float(np.cov(x, m)[0, 1] / m.var(ddof=1))
    return {"beta": b, **stats(x - b * m)}


def committed() -> str:
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "research/qqq_core"], cwd=REPO,
                           capture_output=True, text=True, check=True).stdout
    if dirty.strip():
        raise SystemExit("commit the code and the registration before the run:\n" + dirty)
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True,
                          check=True).stdout.strip()


def run() -> int:
    result = HERE / "results" / "signals_long_v1.json"
    if result.exists():
        raise SystemExit("the registered run has already been made; see " + str(result))
    head = committed()
    s, g = load()
    early, late = s.loc[CHOOSE[0]:CHOOSE[1]], s.loc[TEST[0]:TEST[1]]
    kept = choose(early)
    mix = late[kept].mean(axis=1) if kept else None
    v, weight = verdict(kept, stats(mix)["t"] if kept else None)
    out = {"commit": head, "choose_months": CHOOSE, "test_months": TEST,
           "choose": {c: stats(early[c]) for c in early}, "kept": kept,
           "test": stats(mix) if kept else None, "decision": {"verdict": v, "stock_weight": weight}}
    # ---- reference only
    half = len(late) // 2
    ref = {"each_signal_2007_on": {c: stats(late[c]) for c in late}, "all_six_2007_on": stats(late.mean(axis=1))}
    if kept:
        ref["first_half"], ref["second_half"] = stats(mix.iloc[:half]), stats(mix.iloc[half:])
        ref["kept_mix_1963_2006"] = stats(early[kept].mean(axis=1))
        m = big_market().loc[TEST[0]:TEST[1]]
        ref["market_adjusted"] = beta_adjusted(mix, m)
        ref["good_side_minus_market"] = stats(g.loc[TEST[0]:TEST[1], kept].mean(axis=1) - m)
    out["reference"] = ref
    out["inputs_sha256"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(RAW.glob("*.zip"))}
    result.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("choose", "kept", "test", "decision")}, indent=1))
    return 0


def big_market(raw: Path = RAW) -> pd.Series:
    """Cap-weighted return of all stocks in the largest fifth (firms x average cap), from the B/M file."""
    with zipfile.ZipFile(raw / "25_Portfolios_5x5.zip") as z:
        text = z.read(z.namelist()[0]).decode("latin1")
    r, n, c = table(text), table(text, "Number of Firms in Portfolios"), table(text, "Average Market Cap")
    big = list(r.columns[-5:])
    w = n[big] * c[big]  # both are scaled by 1/100, which cancels
    return (r[big] * w).sum(axis=1) / w.sum(axis=1)


if __name__ == "__main__":
    raise SystemExit({"run": run}[sys.argv[1]]())
