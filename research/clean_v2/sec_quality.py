"""Point-in-time ROA and share issuance from SEC XBRL (prereg/QUALITY_ISSUANCE_V1.md).

  python research/clean_v2/sec_quality.py fetch   # Assets and weighted shares per CIK (public SEC data)
  python research/clean_v2/sec_quality.py build   # ROA and issuance tables, prints their SHA-256

Rules (fixed in the pre-registration):
- Net income quarters are the EARNINGS_SUE_V1 quarters (sec_earnings.quarters): NetIncomeLoss, or
  ProfitLoss when NetIncomeLoss has fewer than 8 quarters and ProfitLoss has at least 8.
- ROA = sum of 4 consecutive quarters (first and last end 260-300 days apart) / Assets on the last
  quarter's end date (first-filed value, > 0). Usable from the latest input availability.
- Issuance = ln(current / prior-year) basic weighted shares, both values from ONE filing (accn), so a
  split restates both. Latest-ending quarter (70-110 days) against the quarter ending 350-380 days
  earlier; if a filing has no such pair, the same with annual values (340-390 days). A company with
  no issuance row from WeightedAverageNumberOfSharesOutstandingBasic uses
  WeightedAverageNumberOfShareOutstandingBasicAndDiluted. Usable from filed + 1 day.
- At a signal date t: the row with the latest end among rows usable by t (ties: first usable), and
  only if it became usable at most 135 days before t.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sec_earnings as se  # noqa: E402

ASSETS = "Assets"
SHARES = ("WeightedAverageNumberOfSharesOutstandingBasic",
          "WeightedAverageNumberOfShareOutstandingBasicAndDiluted")
ROA_FILE = se.STORE / "roa_v1.csv"
ISS_FILE = se.STORE / "issuance_v1.csv"
BUILD_FILE = se.STORE / "quality_issuance_v1_build.json"
QUARTER, ANNUAL, PRIOR_YEAR = (70, 110), (340, 390), (350, 380)


def facts(concept: str, cik: str, unit: str) -> pd.DataFrame:
    """Every fact of one concept with its filing: start (NaT for instants), end, val, accn, filed, dur."""
    p = se.concept_path(concept, cik)
    if not p.exists():
        return pd.DataFrame()
    js = json.loads(gzip.decompress(p.read_bytes()))
    df = pd.DataFrame(js.get("units", {}).get(unit, []))
    if df.empty or not {"end", "val", "filed", "accn"} <= set(df.columns):
        return pd.DataFrame()
    if "start" not in df.columns:
        df["start"] = None
    df = df.dropna(subset=["end", "val", "filed", "accn"]).copy()
    for c in ("start", "end", "filed"):
        df[c] = pd.to_datetime(df[c], errors="coerce")
    df = df.dropna(subset=["end", "filed"])
    df["accn"] = df["accn"].astype(str)
    df["val"] = pd.to_numeric(df["val"], errors="coerce")
    df["dur"] = (df["end"] - df["start"]).dt.days
    return df.sort_values(["filed", "accn"]).reset_index(drop=True)[
        ["start", "end", "val", "accn", "filed", "dur"]]


def income_quarters(cik: str) -> pd.DataFrame:
    q = se.quarters(se.raw_values("NetIncomeLoss", cik))
    if len(q) < se.MIN_QUARTERS:
        q2 = se.quarters(se.raw_values("ProfitLoss", cik))
        if len(q2) >= se.MIN_QUARTERS:
            return q2
    return q


def roa_rows(q: pd.DataFrame, assets: pd.DataFrame) -> pd.DataFrame:
    """ROA per quarter end: columns end, value, avail."""
    cols = ["end", "value", "avail"]
    if len(q) < 4 or assets.empty:
        return pd.DataFrame(columns=cols)
    a = assets[assets.start.isna()].drop_duplicates(["end"], keep="first")   # first-filed instant
    a_map = {e: (v, f + pd.Timedelta(days=1)) for e, v, f in zip(a.end, a.val, a.filed)}
    q = q.sort_values("end").reset_index(drop=True)
    rows = []
    for k in range(3, len(q)):
        w = q.iloc[k - 3: k + 1]
        span = (w.end.iloc[-1] - w.end.iloc[0]).days
        if not 260 <= span <= 300:
            continue
        hit = a_map.get(w.end.iloc[-1])
        if hit is None or not np.isfinite(hit[0]) or hit[0] <= 0:
            continue
        rows.append((w.end.iloc[-1], float(w.q.sum()) / float(hit[0]), max(w.avail.max(), hit[1])))
    return pd.DataFrame(rows, columns=cols)


def _pair(g: pd.DataFrame, band: tuple[int, int]):
    gg = g[g.dur.between(*band)]
    if gg.empty:
        return None
    end = gg.end.max()
    cur = gg[gg.end == end].iloc[0]
    gap = (end - gg.end).dt.days
    prev = gg[gap.between(*PRIOR_YEAR)]
    if prev.empty:
        return None
    prev = prev.iloc[0]
    if not (cur.val > 0 and prev.val > 0):
        return None
    return end, float(np.log(cur.val / prev.val))


def issuance_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Issuance per filing: columns end, value, avail."""
    cols = ["end", "value", "avail"]
    if df.empty:
        return pd.DataFrame(columns=cols)
    df = df.dropna(subset=["start"])
    rows = []
    for _, g in df.groupby("accn", sort=False):
        hit = _pair(g, QUARTER) or _pair(g, ANNUAL)
        if hit is not None:
            rows.append((hit[0], hit[1], g.filed.min() + pd.Timedelta(days=1)))
    return pd.DataFrame(rows, columns=cols)


def company_issuance(cik: str) -> tuple[pd.DataFrame, str | None]:
    for concept in SHARES:
        r = issuance_rows(facts(concept, cik, "shares"))
        if len(r):
            return r, concept
    return pd.DataFrame(columns=["end", "value", "avail"]), None


def build() -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    stats = {"ciks": 0, "roa_companies": 0, "issuance_basic": 0, "issuance_basic_and_diluted": 0,
             "issuance_none": 0, "roa_none": 0}
    roa_parts, iss_parts = [], []
    for cik in sorted(set(se.ticker_cik().values())):
        stats["ciks"] += 1
        r = roa_rows(income_quarters(cik), facts(ASSETS, cik, "USD"))
        if len(r):
            stats["roa_companies"] += 1
            roa_parts.append(r.assign(cik=cik))
        else:
            stats["roa_none"] += 1
        i, concept = company_issuance(cik)
        if concept is None:
            stats["issuance_none"] += 1
        else:
            stats["issuance_basic" if concept == SHARES[0] else "issuance_basic_and_diluted"] += 1
            iss_parts.append(i.assign(cik=cik))
    roa = pd.concat(roa_parts, ignore_index=True)[["cik", "end", "avail", "value"]]
    iss = pd.concat(iss_parts, ignore_index=True)[["cik", "end", "avail", "value"]]
    roa = roa.sort_values(["cik", "end", "avail"]).reset_index(drop=True)
    iss = iss.sort_values(["cik", "end", "avail"]).reset_index(drop=True)
    return roa, iss, stats


def write_table(tab: pd.DataFrame, path: Path) -> str:
    buf = io.StringIO()
    tab.assign(end=tab.end.dt.strftime("%Y-%m-%d"), avail=tab.avail.dt.strftime("%Y-%m-%d"),
               value=tab.value.map(lambda x: f"{x:.10g}")).to_csv(buf, index=False, lineterminator="\n")
    data = buf.getvalue().encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def load_table(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype={"cik": str}, parse_dates=["end", "avail"])


class PitLookup:
    """Value usable at t: latest end among rows with avail <= t (ties: first usable), fresh <= 135 days."""

    def __init__(self, tab: pd.DataFrame, tmap: dict[str, str], max_age_days: int = 135):
        tab = tab.sort_values(["cik", "end", "avail"])
        self.by_cik = {c: g.reset_index(drop=True) for c, g in tab.groupby("cik")}
        self.tmap = tmap
        self.max_age = pd.Timedelta(days=max_age_days)

    def at(self, t: pd.Timestamp, tickers) -> pd.Series:
        out = {}
        for tk in tickers:
            g = self.by_cik.get(self.tmap.get(tk, ""))
            if g is None:
                out[tk] = np.nan
                continue
            ok = g[g.avail <= t]
            if ok.empty:
                out[tk] = np.nan
                continue
            last = ok[ok.end == ok.end.max()].iloc[0]       # sorted by avail within an end
            out[tk] = last.value if t - last.avail <= self.max_age else np.nan
        return pd.Series(out, dtype=float)


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "build"
    if cmd == "fetch":
        s = se.sec_session()
        counts: dict[str, dict[str, int]] = {}

        def bump(concept: str, status: str) -> None:
            counts.setdefault(concept, {}).setdefault(status, 0)
            counts[concept][status] += 1

        ciks = sorted(set(se.ticker_cik().values()))
        for i, cik in enumerate(ciks):
            bump(ASSETS, se.fetch_concept(s, ASSETS, cik))
            bump(SHARES[0], se.fetch_concept(s, SHARES[0], cik))
            if not len(issuance_rows(facts(SHARES[0], cik, "shares"))):
                bump(SHARES[1], se.fetch_concept(s, SHARES[1], cik))
            if (i + 1) % 200 == 0:
                print(f"[sec] {i + 1}/{len(ciks)} {counts}", flush=True)
        print(f"[sec] done ciks={len(ciks)} {counts}")
        (se.STORE / "quality_issuance_v1_fetch.json").write_text(json.dumps(counts, indent=1))
        return 0
    roa, iss, stats = build()
    out = {"stats": stats,
           "roa": {"rows": len(roa), "companies": int(roa.cik.nunique()), "sha256": write_table(roa, ROA_FILE)},
           "issuance": {"rows": len(iss), "companies": int(iss.cik.nunique()),
                        "sha256": write_table(iss, ISS_FILE)}}
    BUILD_FILE.write_text(json.dumps(out, indent=1))
    print(f"[quality] {json.dumps(out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
