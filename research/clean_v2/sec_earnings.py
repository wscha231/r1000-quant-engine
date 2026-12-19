"""Point-in-time quarterly net income and SUE from SEC XBRL (prereg/EARNINGS_SUE_V1.md).

  python research/clean_v2/sec_earnings.py fetch   # companyconcept JSON per CIK (public SEC data)
  python research/clean_v2/sec_earnings.py build   # PIT quarters + SUE table, prints its SHA-256

Rules (fixed in the pre-registration):
- Concept us-gaap:NetIncomeLoss; a company with fewer than 8 PIT quarters uses us-gaap:ProfitLoss.
- For each (start, end) only the first-filed value is used; it is usable from filed + 1 day.
- A quarter is a 70-110 day value. A missing quarter ending on a fiscal-year end is derived as
  annual (340-390 days) minus the 9-month value (250-290 days) with the same start; it is usable
  from the later of the two filings + 1 day.
- d_q = Q_q - Q_{q-4} (q-4 ends 350-380 days earlier). SUE_q = d_q / std of the last 8 d_k up to q
  (at least 6, std > 0). Each SUE row is usable from the latest availability among its inputs.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

# pandas 2.x with NumPy >= 2.5 warns inside Timedelta arithmetic; not this code's units.
warnings.filterwarnings("ignore", message="The 'generic' unit for NumPy timedelta",
                        category=DeprecationWarning)

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "data_system" / "collectors"))
from common import PRIVATE, sec_session  # noqa: E402

PROFILE = REPO / "data_system" / "public" / "identifiers" / "sec_company_profile.csv"
STORE = PRIVATE / "sec_concepts"
CONCEPTS = ("NetIncomeLoss", "ProfitLoss")
SUE_FILE = STORE / "sue_v1.csv"
MIN_QUARTERS = 8


def ticker_cik() -> dict[str, str]:
    p = pd.read_csv(PROFILE, dtype=str).dropna(subset=["cik"])
    return {t: c.zfill(10) for t, c in zip(p.ticker, p.cik)}


def concept_path(concept: str, cik: str) -> Path:
    return STORE / concept / f"{cik}.json.gz"


def fetch_concept(session, concept: str, cik: str) -> str:
    """Download one companyconcept JSON. Returns 'ok', 'missing' (404) or 'error'."""
    out = concept_path(concept, cik)
    if out.exists():
        return "ok"
    url = f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik}/us-gaap/{concept}.json"
    for attempt in range(4):
        try:
            r = session.get(url, timeout=60)
        except Exception:  # network error: retry
            time.sleep(2 * (attempt + 1))
            continue
        finally:
            time.sleep(0.12)                     # SEC fair access: at most 10 requests/second
        if r.status_code == 404:
            return "missing"
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(3 * (attempt + 1))
            continue
        if r.status_code != 200:
            return "error"
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".tmp")
        tmp.write_bytes(gzip.compress(r.content))
        tmp.replace(out)
        return "ok"
    return "error"


def raw_values(concept: str, cik: str) -> pd.DataFrame:
    p = concept_path(concept, cik)
    if not p.exists():
        return pd.DataFrame()
    js = json.loads(gzip.decompress(p.read_bytes()))
    rows = js.get("units", {}).get("USD", [])
    df = pd.DataFrame(rows)
    if df.empty or not {"start", "end", "val", "filed"} <= set(df.columns):
        return pd.DataFrame()
    df = df.dropna(subset=["start", "end", "val", "filed"]).copy()
    for c in ("start", "end", "filed"):
        df[c] = pd.to_datetime(df[c], errors="coerce")
    df = df.dropna(subset=["start", "end", "filed"])
    df["accn"] = df.get("accn", "").astype(str)
    df["dur"] = (df["end"] - df["start"]).dt.days
    # first-filed value per period; later restatements are ignored
    df = df.sort_values(["filed", "accn"]).drop_duplicates(["start", "end"], keep="first")
    return df[["start", "end", "val", "filed", "dur"]]


def quarters(df: pd.DataFrame) -> pd.DataFrame:
    """PIT quarterly values: columns end, q, avail (first usable day)."""
    if df.empty:
        return pd.DataFrame(columns=["end", "q", "avail"])
    q3 = df[(df.dur >= 70) & (df.dur <= 110)]
    q3 = q3.sort_values(["filed"]).drop_duplicates(["end"], keep="first")
    out = {e: (v, f) for e, v, f in zip(q3.end, q3.val, q3.filed)}
    fy = df[(df.dur >= 340) & (df.dur <= 390)]
    m9 = df[(df.dur >= 250) & (df.dur <= 290)]
    for s, e, v, f in zip(fy.start, fy.end, fy.val, fy.filed):
        if e in out:
            continue
        cand = m9[(m9.start == s) & ((e - m9.end).dt.days.between(70, 110))]
        if len(cand) != 1:
            continue
        r = cand.iloc[0]
        out[e] = (v - r.val, max(f, r.filed))
    if not out:
        return pd.DataFrame(columns=["end", "q", "avail"])
    q = pd.DataFrame([(e, v, f) for e, (v, f) in out.items()], columns=["end", "q", "filed"])
    q["avail"] = q.filed + pd.Timedelta(days=1)
    return q.sort_values("end")[["end", "q", "avail"]].reset_index(drop=True)


def sue_rows(q: pd.DataFrame) -> pd.DataFrame:
    """SUE per quarter: columns end, sue, avail."""
    if len(q) < 5:
        return pd.DataFrame(columns=["end", "sue", "avail"])
    ends = q.end.to_numpy()
    d, d_av = [], []
    for k in range(len(q)):
        gap = (q.end.iloc[k] - q.end).dt.days
        prev = q[(gap >= 350) & (gap <= 380)]
        if len(prev) != 1:
            d.append(np.nan); d_av.append(pd.NaT); continue
        d.append(q.q.iloc[k] - prev.q.iloc[0])
        d_av.append(max(q.avail.iloc[k], prev.avail.iloc[0]))
    q = q.assign(d=d, d_av=d_av)
    rows = []
    for k in range(len(q)):
        if not np.isfinite(q.d.iloc[k]):
            continue
        win = q.iloc[max(0, k - 7): k + 1]
        win = win[np.isfinite(win.d)]
        if len(win) < 6:
            continue
        sd = float(np.std(win.d.to_numpy(), ddof=1))
        if not sd > 0:
            continue
        rows.append((ends[k], q.d.iloc[k] / sd, win.d_av.max()))
    return pd.DataFrame(rows, columns=["end", "sue", "avail"])


def build() -> tuple[pd.DataFrame, dict]:
    stats = {"ciks": 0, "net_income": 0, "profit_loss_fallback": 0, "no_quarters": 0}
    parts = []
    for cik in sorted(set(ticker_cik().values())):
        stats["ciks"] += 1
        q = quarters(raw_values("NetIncomeLoss", cik))
        src = "NetIncomeLoss"
        if len(q) < MIN_QUARTERS:
            q2 = quarters(raw_values("ProfitLoss", cik))
            if len(q2) >= MIN_QUARTERS:
                q, src = q2, "ProfitLoss"
        if len(q) < MIN_QUARTERS:
            stats["no_quarters"] += 1
            continue
        stats["net_income" if src == "NetIncomeLoss" else "profit_loss_fallback"] += 1
        s = sue_rows(q)
        if len(s):
            parts.append(s.assign(cik=cik, concept=src))
    tab = pd.concat(parts, ignore_index=True)[["cik", "concept", "end", "avail", "sue"]]
    tab = tab.sort_values(["cik", "end"]).reset_index(drop=True)
    return tab, stats


def write_table(tab: pd.DataFrame) -> str:
    buf = io.StringIO()
    tab.assign(end=tab.end.dt.strftime("%Y-%m-%d"), avail=tab.avail.dt.strftime("%Y-%m-%d"),
               sue=tab.sue.map(lambda x: f"{x:.10g}")).to_csv(buf, index=False, lineterminator="\n")
    data = buf.getvalue().encode()
    SUE_FILE.parent.mkdir(parents=True, exist_ok=True)
    SUE_FILE.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def load_table() -> pd.DataFrame:
    tab = pd.read_csv(SUE_FILE, dtype={"cik": str}, parse_dates=["end", "avail"])
    return tab


class SueLookup:
    """SUE usable at a signal date t: latest quarter with avail <= t, fresh within 135 days."""

    def __init__(self, tab: pd.DataFrame, tmap: dict[str, str], max_age_days: int = 135):
        self.by_cik = {c: g.sort_values("end").reset_index(drop=True) for c, g in tab.groupby("cik")}
        self.tmap = tmap
        self.max_age = pd.Timedelta(days=max_age_days)

    def at(self, t: pd.Timestamp, tickers) -> pd.Series:
        out = {}
        for tk in tickers:
            g = self.by_cik.get(self.tmap.get(tk, ""))
            if g is None:
                out[tk] = np.nan; continue
            ok = g[g.avail <= t]
            if ok.empty:
                out[tk] = np.nan; continue
            row = ok.loc[ok.end.idxmax()]
            out[tk] = row.sue if t - row.avail <= self.max_age else np.nan
        return pd.Series(out, dtype=float)


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "build"
    if cmd == "fetch":
        s = sec_session()
        counts: dict[str, dict[str, int]] = {}
        ciks = sorted(set(ticker_cik().values()))
        for i, cik in enumerate(ciks):
            st = fetch_concept(s, "NetIncomeLoss", cik)
            counts.setdefault("NetIncomeLoss", {}).setdefault(st, 0)
            counts["NetIncomeLoss"][st] += 1
            if len(quarters(raw_values("NetIncomeLoss", cik))) < MIN_QUARTERS:
                st2 = fetch_concept(s, "ProfitLoss", cik)
                counts.setdefault("ProfitLoss", {}).setdefault(st2, 0)
                counts["ProfitLoss"][st2] += 1
            if (i + 1) % 200 == 0:
                print(f"[sec] {i + 1}/{len(ciks)} {counts}", flush=True)
        print(f"[sec] done ciks={len(ciks)} {counts}")
        return 0
    tab, stats = build()
    digest = write_table(tab)
    print(f"[sue] rows={len(tab)} companies={tab.cik.nunique()} {stats} sha256={digest}")
    (STORE / "sue_v1_build.json").write_text(json.dumps({"stats": stats, "rows": len(tab),
                                                          "sha256": digest}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
