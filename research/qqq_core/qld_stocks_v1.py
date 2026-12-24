"""40% QLD + 60% low-risk large stocks against QQQ. Registration: prereg/QLD_STOCKS_V1.md. RESEARCH ONLY.

Inputs in <R1000_PRIVATE_DATA_DIR>/qqq_core/qld_stocks: Kenneth French CSV zips and Yahoo adjusted closes (never committed).

  python research/qqq_core/qld_stocks_v1.py fetch   # download the inputs
  python research/qqq_core/qld_stocks_v1.py dev     # Nasdaq Composite, 1971-03 to 2006-06
  python research/qqq_core/qld_stocks_v1.py run     # once -> results/qld_stocks_v1_corrected.json
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from signals_long import table  # noqa: E402

RAW = Path(os.environ.get("R1000_PRIVATE_DATA_DIR") or (HERE.parents[1] / "data_system" / "private")) / "qqq_core" / "qld_stocks"
RESULT = HERE / "results" / "qld_stocks_v1_corrected.json"      # the first run, qld_stocks_v1.json, is kept

# ---- registered constants
LEVERED, SIDE, INNER, FUND = 0.40, 0.0025, 0.0025, 0.0145     # share in the 2x fund; cost per side; yearly cost inside the stocks; loan spread + fee
SEALED, OLD, ETF, DEV = ("2006-07", "2026-10"), ("1926-07", "1971-02"), ("2006-07", "2026-11"), ("1971-03", "2006-06")
SAFE = ["NoDur", "Hlth", "Utils"]
FUNDS = ["XLP", "XLV", "XLU"]
FILES = ["F-F_Research_Data_Factors", "12_Industry_Portfolios", "25_Portfolios_ME_BETA_5x5", "25_Portfolios_ME_VAR_5x5",
         "25_Portfolios_ME_OP_5x5", "25_Portfolios_5x5"]
TICKERS = ["^NDX", "QQQ", "QLD", *FUNDS]


def french(name: str) -> pd.DataFrame:
    with zipfile.ZipFile(RAW / f"{name}.zip") as z:
        text = z.read(z.namelist()[0]).decode("latin1")
    if name.startswith("F-F"):
        return table("Factors\n" + text[text.index(",Mkt-RF"):], "Factors")
    return table("\n".join(x.strip() if "Value Weighted Returns -- Monthly" in x else x for x in text.splitlines()))


def monthly(prices: pd.DataFrame) -> pd.DataFrame:
    """Month returns between the last closes of two months."""
    m = prices.resample("ME").last()
    r = m / m.shift(1) - 1
    r.index = r.index.to_period("M")
    return r


def stocks() -> pd.DataFrame:
    """Monthly returns of the stock groups that can fill the 60%, and the risk-free rate."""
    ff, ind = french(FILES[0]), french(FILES[1])
    big = {k: french(f)[c] for k, f, c in (("low_beta", FILES[2], "BIG LoBETA"), ("low_variance", FILES[3], "BIG LoVAR"),
                                           ("profitable", FILES[4], "BIG HiOP"), ("cheap", FILES[5], "BIG HiBM"))}
    return pd.DataFrame({**big, **ind[SAFE], "market": ff["Mkt-RF"] + ff["RF"],
                         "tech": ind["BusEq"], "rf": ff["RF"]})


def account(two: pd.Series, stock: pd.Series | pd.DataFrame, share: float = LEVERED, side: float = SIDE, inner: float = INNER) -> pd.Series:
    """Monthly returns of `share` in the 2x fund and equal parts of the rest in every stock column, reset only at quarter-ends."""
    y = pd.DataFrame(stock) - inner / 12
    want = np.r_[share, np.full(y.shape[1], (1 - share) / y.shape[1])]
    w, out = want, []
    for m, x in zip(two.index, np.c_[two, y]):
        w = w * (1 + x)
        total, reset = w.sum(), m.month % 3 == 0
        fee = side * np.abs(w / total - want).sum() if reset else 0.0
        w = want if reset else w / total
        out.append(total * (1 - fee) - 1)
    return pd.Series(out, two.index)


def cagr(r: pd.Series) -> float:
    return float((1 + r).prod() ** (12 / len(r)) - 1)


def drop(r: pd.Series) -> float:
    v = np.r_[1.0, (1 + r).cumprod()]
    return float((v / np.maximum.accumulate(v) - 1).min())


def compare(r: pd.Series, q: pd.Series) -> dict:
    """The account `r` against the index `q` over the same months."""
    if r.isna().any() or q.isna().any() or not r.index.equals(q.index):
        raise SystemExit("BLOCKED: months are missing")
    u, h, ten = np.log1p(r) - np.log1p(q), len(r) // 2, (np.log1p(r) - np.log1p(q)).rolling(120).sum().dropna()
    years = r.index.year
    return {"months": len(r), "cagr": cagr(r), "index": cagr(q), "excess": cagr(r) - cagr(q),
            "halves": [cagr(r.iloc[:h]) - cagr(q.iloc[:h]), cagr(r.iloc[h:]) - cagr(q.iloc[h:])],
            "drop": [drop(r), drop(q)], "vol": [float(x.std() * 12 ** .5) for x in (r, q)],
            "t": float(u.mean() / u.std() * len(u) ** .5), "ten_years_ahead": float((ten > 0).mean()) if len(ten) else None,
            "years": {int(y): [float((1 + r[years == y]).prod() - 1), float((1 + q[years == y]).prod() - 1)] for y in sorted(set(years))}}


def same_risk(two: pd.Series, q: pd.Series, vol: float) -> dict:
    """QQQ and the 2x fund, reset quarterly, at the mix whose volatility is nearest to `vol`."""
    best = min((account(two, q, x, inner=0.0) for x in np.arange(0, 0.501, 0.01)), key=lambda r: abs(r.std() * 12 ** .5 - vol))
    return {"cagr": cagr(best), "drop": drop(best), "vol": float(best.std() * 12 ** .5)}


def verdict(sealed: dict, old: dict, etf: dict) -> tuple[str, float]:
    n, m = sealed["months"], old["months"]
    z = (sealed["t"] * n ** .5 + old["t"] * m ** .5) / (n + m) ** .5
    if (sealed["excess"] >= .005 and min(sealed["halves"]) >= -.01 and sealed["drop"][0] >= sealed["drop"][1] - .03
            and old["excess"] >= .005 and z >= 1.65 and etf["excess"] >= 0):
        return "pass", z
    return ("watch" if sealed["excess"] > 0 and old["excess"] > 0 and z >= 1.0 else "fail"), z


def run() -> dict:
    s, p = stocks(), monthly(pd.read_csv(RAW / "prices.csv", index_col=0, parse_dates=True))
    a, o, e = s.loc[SEALED[0]:SEALED[1]], s.loc[OLD[0]:OLD[1]], p.loc[ETF[0]:ETF[1]]
    q, two, two_old = p["QQQ"].reindex(a.index), p["QLD"].reindex(a.index), 2 * o["tech"] - o["rf"] - FUND / 12
    if (len(a), len(o), len(e)) != tuple(len(pd.period_range(*x, freq="M")) for x in (SEALED, OLD, ETF)):
        raise SystemExit("BLOCKED: a test period is incomplete")
    sealed, old = compare(account(two, a["low_beta"]), q), compare(account(two_old, o[SAFE]), o["tech"])
    etf = compare(account(e["QLD"], e[FUNDS]), e["QQQ"])
    word, z = verdict(sealed, old, etf)
    kinds = {k: a[k] for k in ("low_beta", "low_variance", "profitable", "cheap", "market")} | {"safe_industries": a[SAFE]}
    other = {k: compare(account(two, x), q) for k, x in kinds.items() if k != "low_beta"}
    return {"verdict": word, "z": z, "sealed": sealed, "old": old, "etf": etf,
            "described": {"same_risk_qqq": same_risk(two, q, sealed["vol"][0]),
                          "stocks_alone": {k: cagr(account(two, x, 0.0, inner=0.0)) for k, x in kinds.items()},
                          "other_stocks": {k: {j: v[j] for j in ("cagr", "excess", "drop", "vol", "t")} for k, v in other.items()}}}


def dev() -> dict:
    s = stocks().loc[DEV[0]:DEV[1]]
    f = pd.read_csv(RAW / "NASDAQCOM.csv", index_col=0, parse_dates=True).iloc[:, 0]
    q = monthly(pd.to_numeric(f, errors="coerce").dropna().to_frame("x"))["x"]
    p = monthly(pd.read_csv(RAW / "prices.csv", index_col=0, parse_dates=True)[["^NDX", "QQQ"]].loc[:"2006-06-30"])
    q = p["QQQ"].combine_first(p["^NDX"]).combine_first(q).reindex(s.index)
    r = compare(account(2 * q - s["rf"] - FUND / 12, s["low_beta"]), q)
    return {k: v for k, v in r.items() if k != "years"}


def fetch() -> None:
    import requests
    import yfinance as yf
    RAW.mkdir(parents=True, exist_ok=True)
    for f in FILES:
        r = requests.get(f"https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/{f}_CSV.zip", timeout=60)
        r.raise_for_status()
        (RAW / f"{f}.zip").write_bytes(r.content)
    r = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM", timeout=60)
    r.raise_for_status()
    (RAW / "NASDAQCOM.csv").write_bytes(r.content)
    d = yf.download(TICKERS, start="1985-01-01", auto_adjust=False, progress=False)["Adj Close"]
    if d[TICKERS].tail(5).isna().all().any():
        raise SystemExit("BLOCKED: a price series is missing")
    d[TICKERS].to_csv(RAW / "prices.csv")


def main(argv: list[str]) -> int:
    if argv == ["fetch"]:
        fetch()
    elif argv == ["dev"]:
        print(json.dumps(dev(), indent=1))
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
