#!/usr/bin/env python3
"""Build a historical PIT series of ETF holdings from SEC Form N-PORT filings.

ROOT CAUSE THIS FIXES: run_etf_holdings_refresh.py stamps every holding with
``available_from = <run date>``. In a historical replay, _etf_snapshot_asof()
keeps only holdings with available_from <= rebalance_date, so a single
today-stamped snapshot matches NO past rebalance date -> ETF coverage 0% across
the entire backtest. The ETF lane's alpha was structurally dead.

FIX: ETFs file Form N-PORT (NPORT-P) with the SEC. Each filing carries a full
holdings list as of a reporting-period end, and EDGAR records the *accepted*
timestamp when it became public (~60 days after period end). Stamping each
holding with available_from = SEC accepted timestamp gives a true point-in-time
holdings series going back years with no lookahead.

This module separates pure, unit-tested parsers (parse_nport_holdings,
nport_ticker_coverage, parse_mf_ticker_map, parse_series_filing_feed,
parse_acceptance_datetime, filing_matches_series, merge_with_existing) from the
network layer (load_fund_series_map / fetch_series_nport_filings /
build_history), so the correctness-critical XML, series-identity, PIT-clock and
merge logic is fully testable offline. An ETF resolves to one trust series; only
filings whose primary document names that series, whose SEC header carries an
acceptance clock and whose top equity weight is mostly ticker-identified are
kept, and only their equity positions become holdings. Output:
data_pit/etf_holdings/etf_holdings_nport_history.parquet with the same schema
run_etf_holdings_refresh.py emits, so it concatenates cleanly.

Research-only shadow evidence. Network calls hit data.sec.gov with a contact
User-Agent per SEC fair-access policy.
"""
from __future__ import annotations

import argparse
import io
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Iterable, Optional

import pandas as pd

try:
    import requests  # noqa: F401
except Exception:  # pragma: no cover - requests always present in CI
    requests = None  # type: ignore

try:
    import yaml
except Exception:  # pragma: no cover
    yaml = None  # type: ignore


REPO_ROOT = Path(__file__).resolve().parent.parent
SEC_WWW = "https://www.sec.gov"
DEFAULT_UNIVERSE = "research/etf_holdings_universe_20260520/thematic_etfs.yaml"
DEFAULT_OUTPUT = "data_pit/etf_holdings/etf_holdings_nport_history.parquet"

OUTPUT_COLUMNS = [
    "etf_ticker", "etf_label", "theme", "holding_ticker", "holding_name",
    "holding_weight", "source", "as_of_date", "available_from",
]


def repo_path(value: str | Path) -> Path:
    p = Path(value)
    return p if p.is_absolute() else REPO_ROOT / p


def _strip_ns(tag: str) -> str:
    """Drop an XML namespace prefix: '{ns}name' -> 'name'."""
    return tag.split("}", 1)[1] if "}" in tag else tag


def _find_first(elem: ET.Element, name: str) -> Optional[ET.Element]:
    for child in elem.iter():
        if _strip_ns(child.tag) == name:
            return child
    return None


def _text(elem: Optional[ET.Element]) -> str:
    return (elem.text or "").strip() if elem is not None else ""


def _to_weight(pct_text: str) -> float:
    """N-PORT pctVal is a percentage of net assets at every magnitude.

    7.34 means 7.34% and 0.53 means 0.53%. A magnitude heuristic would turn
    every sub-1% holding of a broad ETF into a 100x larger fraction, so the
    value is always divided by 100. Negative (short) exposure is not a long
    weight and becomes 0.
    """
    try:
        v = float(str(pct_text).replace("%", "").strip())
    except (TypeError, ValueError):
        return 0.0
    if v != v or v in (float("inf"), float("-inf")):  # NaN/inf
        return 0.0
    # Normalise to fraction in [0,1] to match run_etf_holdings_refresh weights.
    return max(0.0, v / 100.0)


EQUITY_ASSET_CATEGORIES = frozenset({"EC", "EP"})
DEFAULT_MIN_TICKER_COVERAGE = 0.9


def _equity_positions(root: ET.Element) -> list[dict[str, Any]]:
    """Every equity position (assetCat EC or EP), with ticker '' when it has none.

    Repurchase agreements, futures and other derivatives, money-market vehicles
    and other categories are not ETF holdings for the overlay, even when the
    filer gives them a ticker-like code (BNYREPOS, AIXZ26, FRGXX).
    """
    out: list[dict[str, Any]] = []
    for sec in root.iter():
        if _strip_ns(sec.tag) != "invstOrSec":
            continue
        name = ticker = pct = category = ""
        for child in sec:
            tag = _strip_ns(child.tag)
            if tag == "name" and not name:
                name = _text(child)
            elif tag == "pctVal":
                pct = _text(child)
            elif tag == "assetCat":
                category = _text(child).upper()
            elif tag == "identifiers":
                # ticker can appear as <ticker value="AAPL"/>; fall back to none.
                for ident in child.iter():
                    if _strip_ns(ident.tag) == "ticker":
                        val = (ident.get("value") or _text(ident)).strip()
                        if val and val.upper() not in {"N/A", "NA", "NONE"}:
                            ticker = val
        if category not in EQUITY_ASSET_CATEGORIES:
            continue
        out.append({
            "holding_ticker": ticker.upper().strip(),
            "holding_name": name,
            "holding_weight": _to_weight(pct),
        })
    return out


def nport_ticker_coverage(xml_text: str, *, max_holdings: int) -> float:
    """Share of the top long equity weight that carries a ticker, in [0, 1].

    The top `max_holdings` equity positions are ranked by weight whether or not
    they have a ticker. When a filer identifies most holdings only by CUSIP or
    ISIN, the ticker-bearing rows are not the ETF's top holdings, so callers skip
    the filing below a threshold. Returns 0.0 without positive equity weight.
    """
    if not xml_text or not xml_text.strip():
        return 0.0
    try:
        root = ET.fromstring(xml_text)
    except (ET.ParseError, ValueError):
        return 0.0
    longs = sorted(
        (p for p in _equity_positions(root) if p["holding_weight"] > 0),
        key=lambda p: p["holding_weight"],
        reverse=True,
    )[: max(1, int(max_holdings))]
    total = sum(p["holding_weight"] for p in longs)
    if total <= 0:
        return 0.0
    return sum(p["holding_weight"] for p in longs if p["holding_ticker"]) / total


def parse_nport_holdings(
    xml_text: str,
    *,
    spec: dict[str, Any],
    accepted_ts: str,
    max_holdings: int = 200,
) -> pd.DataFrame:
    """Parse one N-PORT primary_doc.xml into normalised equity holding rows.

    available_from is the SEC accepted timestamp (PIT-correct public
    availability). as_of_date is repPdDate, the date as of which the report is
    made, for provenance only. repPdEnd is the fund's fiscal year end, often a
    future date, and is never used. Only equity positions with a ticker are kept.
    """
    if not xml_text or not xml_text.strip():
        return pd.DataFrame(columns=OUTPUT_COLUMNS)
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return pd.DataFrame(columns=OUTPUT_COLUMNS)

    # NOTE: a childless ElementTree Element is falsy, so `a or b` would silently
    # drop a valid <repPdDate> that has only text. Use explicit `is not None`.
    report_date = ""
    rep = _find_first(root, "repPdDate")
    if rep is not None:
        report_date = _text(rep)

    rows = [p for p in _equity_positions(root) if p["holding_ticker"]]

    if not rows:
        return pd.DataFrame(columns=OUTPUT_COLUMNS)
    out = pd.DataFrame(rows)
    # Collapse duplicate identifiers within one filing (multiple lots).
    out = (
        out.groupby("holding_ticker", as_index=False)
        .agg({"holding_name": "first", "holding_weight": "sum"})
        .sort_values("holding_weight", ascending=False)
        .head(int(max_holdings))
    )
    out["etf_ticker"] = spec["etf_ticker"]
    out["etf_label"] = spec["etf_label"]
    out["theme"] = spec["theme"]
    out["source"] = "sec_nport"
    out["as_of_date"] = report_date
    out["available_from"] = accepted_ts
    return out[OUTPUT_COLUMNS].reset_index(drop=True)


# --------------------------------------------------------------------------- #
# Series identity and filing clock (pure; offline-tested).
#
# An ETF is one *series* of a trust. The trust CIK files N-PORT for every one of
# its series, so a trust-level filing list is not the ETF's history. The ETF is
# resolved to (trust CIK, series id) from SEC's fund ticker file, its filings are
# listed per series, and every primary document must carry the same seriesId.
# --------------------------------------------------------------------------- #

NPORT_FORMS = frozenset({"NPORT-P", "NPORT-P/A"})
_SERIES_ID_RE = re.compile(r"S\d{9}")
_ARCHIVE_RE = re.compile(r"/Archives/edgar/data/(\d+)/(\d{18})/")
_ACCEPTANCE_RE = re.compile(r"(?:<|&lt;)ACCEPTANCE-DATETIME(?:>|&gt;)\s*(\d{14})")


def nport_series_id(xml_text: str) -> str:
    """Return the one seriesId an N-PORT primary document names, or ''.

    The id appears in headerData/seriesClassInfo as well as in genInfo. A
    document whose seriesId elements disagree names no single series, so it
    returns '' and can never be attributed to an ETF. An empty copy counts as
    disagreement: a blank <seriesId/> beside a filled one does not prove the
    series.
    """
    if not xml_text or not xml_text.strip():
        return ""
    try:
        root = ET.fromstring(xml_text)
    except (ET.ParseError, ValueError):
        return ""
    ids = {_text(el).upper() for el in root.iter() if _strip_ns(el.tag) == "seriesId"}
    return next(iter(ids)) if len(ids) == 1 and "" not in ids else ""


def filing_matches_series(xml_text: str, expected_series_id: str) -> bool:
    """True only when the document names exactly the requested series."""
    expected = str(expected_series_id or "").upper().strip()
    found = nport_series_id(xml_text)
    return bool(_SERIES_ID_RE.fullmatch(expected)) and found == expected


def parse_mf_ticker_map(payload: Any) -> dict[str, dict[str, str]]:
    """symbol -> {cik, series_id} from SEC company_tickers_mf.json.

    A symbol that maps to more than one (CIK, series) is ambiguous and is left
    out rather than resolved to an arbitrary series; so is a row without a
    well-formed series id.
    """
    if not isinstance(payload, dict):
        return {}
    fields, data = payload.get("fields"), payload.get("data")
    if not isinstance(fields, list) or not isinstance(data, list):
        return {}
    try:
        i_cik, i_series, i_symbol = fields.index("cik"), fields.index("seriesId"), fields.index("symbol")
    except ValueError:
        return {}
    width = max(i_cik, i_series, i_symbol)
    seen: dict[str, set[tuple[str, str]]] = {}
    for row in data:
        if not isinstance(row, (list, tuple)) or len(row) <= width:
            continue
        symbol = str(row[i_symbol] or "").upper().strip()
        series = str(row[i_series] or "").upper().strip()
        cik = str(row[i_cik] or "").strip()
        if not symbol or not _SERIES_ID_RE.fullmatch(series) or not cik.isdigit():
            continue
        seen.setdefault(symbol, set()).add((cik.zfill(10), series))
    out: dict[str, dict[str, str]] = {}
    for symbol, pairs in seen.items():
        if len(pairs) == 1:
            cik, series = next(iter(pairs))
            out[symbol] = {"cik": cik, "series_id": series}
    return out


def parse_series_filing_feed(atom_text: str) -> list[dict[str, str]]:
    """List NPORT-P and NPORT-P/A filings from one EDGAR series Atom feed.

    Each row carries the archive URLs of its primary document and SEC header.
    The accession comes from the archive folder of filing-href; an accession
    element in the entry, when present, must agree with it. The form comes from
    filing-type, else from the entry's category term. The feed's <updated>
    value is deliberately not used as a publication clock.
    """
    if not atom_text or not atom_text.strip():
        return []
    try:
        root = ET.fromstring(atom_text)
    except (ET.ParseError, ValueError):
        return []
    wanted = ("accession-number", "filing-date", "filing-href", "filing-type", "report-date")
    out: list[dict[str, str]] = []
    for entry in root.iter():
        if _strip_ns(entry.tag) != "entry":
            continue
        fields: dict[str, str] = {}
        category_term = ""
        for el in entry.iter():
            name = _strip_ns(el.tag)
            if name in wanted and name not in fields:
                fields[name] = _text(el)
            elif name == "category" and not category_term:
                category_term = str(el.get("term") or "").strip()
        form = (fields.get("filing-type") or category_term).upper()
        match = _ARCHIVE_RE.search(fields.get("filing-href", ""))
        if form not in NPORT_FORMS or not match:
            continue
        cik, folder = match.group(1), match.group(2)
        accession = f"{folder[:10]}-{folder[10:12]}-{folder[12:]}"
        stated = fields.get("accession-number", "")
        if stated and stated != accession:
            continue
        base = f"{SEC_WWW}/Archives/edgar/data/{int(cik)}/{folder}"
        out.append({
            "accession": accession,
            "form": form,
            "filing_date": fields.get("filing-date", ""),
            "report_date": fields.get("report-date", ""),
            "primary_doc_url": f"{base}/primary_doc.xml",
            "header_url": f"{base}/{accession}-index-headers.html",
        })
    return out


def parse_acceptance_datetime(header_text: str) -> str:
    """EDGAR ACCEPTANCE-DATETIME (US/Eastern wall clock) as ISO-8601 with offset.

    Returns '' when the header has no valid acceptance clock; the filing date or
    a feed timestamp is never substituted for the public availability time.
    """
    match = _ACCEPTANCE_RE.search(header_text or "")
    if not match:
        return ""
    try:
        naive = pd.to_datetime(match.group(1), format="%Y%m%d%H%M%S")
        aware = pd.Timestamp(naive).tz_localize("America/New_York", ambiguous="raise", nonexistent="raise")
    except Exception:
        return ""
    return aware.isoformat()


# --------------------------------------------------------------------------- #
# Network layer (isolated; not exercised by the offline smoke test).
# --------------------------------------------------------------------------- #

def _session(user_agent: str):  # pragma: no cover - network
    s = requests.Session()
    s.headers.update({"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"})
    return s


def _polite_get(session, url: str, *, throttle_s: float, **kwargs):  # pragma: no cover - network
    """GET and raise on HTTP errors, pausing after every request, failed or not.

    SEC fair access allows at most 10 requests per second, so a run of failing
    requests must be paced like successful ones.
    """
    try:
        resp = session.get(url, timeout=30, **kwargs)
        resp.raise_for_status()
        return resp
    finally:
        time.sleep(max(0.0, float(throttle_s)))


def load_fund_series_map(session, *, throttle_s: float = 0.2) -> dict[str, dict[str, str]]:  # pragma: no cover - network
    """ETF symbol -> {cik, series_id} from SEC's fund ticker file.

    ETFs are trust series and are absent from the operating-company ticker
    file, which is why a company-ticker lookup resolved no ETF at all.
    """
    resp = _polite_get(session, f"{SEC_WWW}/files/company_tickers_mf.json", throttle_s=throttle_s)
    return parse_mf_ticker_map(resp.json())


def fetch_series_nport_filings(  # pragma: no cover - network
    session, series_id: str, *, max_filings: int, throttle_s: float = 0.2,
) -> list[dict[str, str]]:
    """Newest-first NPORT-P filings of one series from EDGAR's series feed."""
    resp = _polite_get(
        session,
        f"{SEC_WWW}/cgi-bin/browse-edgar",
        throttle_s=throttle_s,
        params={"action": "getcompany", "CIK": series_id, "type": "NPORT-P",
                "dateb": "", "owner": "include", "count": "100", "output": "atom"},
    )
    return parse_series_filing_feed(resp.text)[: max(0, int(max_filings))]


def classify_nport_filing(
    doc_text: str,
    *,
    spec: dict[str, Any],
    series_id: str,
    accepted_ts: str,
    max_holdings: int,
    min_ticker_coverage: float = DEFAULT_MIN_TICKER_COVERAGE,
) -> tuple[str, pd.DataFrame, Optional[tuple[str, str]]]:
    """Decide one clocked filing: (outcome, rows, replace_key).

    replace_key is the (etf_ticker, available_from) key under which the merge
    may drop rows an earlier run wrote for this filing. It is issued only once
    the document is proven to be this ETF's series filing. A response that does
    not prove the series (an error page served with HTTP 200, another fund's
    filing, disagreeing seriesId copies) says nothing about the earlier rows,
    so it must leave them in place.
    """
    empty = pd.DataFrame(columns=OUTPUT_COLUMNS)
    if not accepted_ts:
        return "no_clock", empty, None
    if not filing_matches_series(doc_text, series_id):
        return "series_mismatch", empty, None
    key = (str(spec["etf_ticker"]).upper().strip(), normalize_available_from_value(accepted_ts))
    if nport_ticker_coverage(doc_text, max_holdings=max_holdings) < float(min_ticker_coverage):
        return "low_ticker_coverage", empty, key
    parsed = parse_nport_holdings(doc_text, spec=spec, accepted_ts=accepted_ts, max_holdings=max_holdings)
    if parsed.empty:
        return "no_holdings", empty, key
    return "kept", parsed, key


def build_history(  # pragma: no cover - network
    specs: list[dict[str, Any]],
    *,
    user_agent: str,
    max_filings_per_etf: int,
    max_holdings: int,
    min_ticker_coverage: float = DEFAULT_MIN_TICKER_COVERAGE,
    throttle_s: float = 0.2,
) -> tuple[pd.DataFrame, set[tuple[str, str]]]:
    """Series-verified N-PORT history. Each kept filing has a header clock.

    Returns the history rows and the (etf_ticker, available_from) key of every
    filing proven to belong to the ETF's series, kept or not, so the merge can
    replace rows an earlier run wrote for the same filing. A filing whose
    clock, series or document could not be verified issues no key: its earlier
    rows stay.

    Skips are counted and printed per ETF so that an empty result is visibly a
    resolution, listing, clock, identity or coverage failure rather than a quiet
    success.
    """
    session = _session(user_agent)
    series_map = load_fund_series_map(session, throttle_s=throttle_s)
    frames: list[pd.DataFrame] = []
    processed: set[tuple[str, str]] = set()
    for spec in specs:
        ticker = spec["etf_ticker"]
        ident = series_map.get(ticker)
        if not ident:
            print(f"[nport] {ticker} unresolved: no unique fund series in SEC fund ticker file; skipping")
            continue
        try:
            filings = fetch_series_nport_filings(
                session, ident["series_id"], max_filings=max_filings_per_etf, throttle_s=throttle_s
            )
        except Exception as exc:
            print(f"[nport] {ticker} series {ident['series_id']} filing list failed: {type(exc).__name__}")
            continue
        counts = {"listed": len(filings), "kept": 0, "no_clock": 0, "series_mismatch": 0,
                  "low_ticker_coverage": 0, "no_holdings": 0, "fetch_error": 0}
        for f in filings:
            try:
                header = _polite_get(session, f["header_url"], throttle_s=throttle_s)
                accepted = parse_acceptance_datetime(header.text)
                if not accepted:
                    counts["no_clock"] += 1
                    continue
                doc = _polite_get(session, f["primary_doc_url"], throttle_s=throttle_s)
                outcome, parsed, key = classify_nport_filing(
                    doc.text, spec=spec, series_id=ident["series_id"], accepted_ts=accepted,
                    max_holdings=max_holdings, min_ticker_coverage=min_ticker_coverage,
                )
                if key is not None:
                    processed.add(key)
                counts[outcome] += 1
                if outcome == "kept":
                    frames.append(parsed)
            except Exception as exc:
                counts["fetch_error"] += 1
                status = getattr(getattr(exc, "response", None), "status_code", None)
                print(f"[nport] {ticker} {f['accession']} failed: {type(exc).__name__}"
                      + (f" {status}" if status else ""))
        print(f"[nport] {ticker} cik={ident['cik']} series={ident['series_id']} " +
              " ".join(f"{k}={v}" for k, v in counts.items()))
    if not frames:
        return pd.DataFrame(columns=OUTPUT_COLUMNS), processed
    return pd.concat(frames, ignore_index=True), processed


def load_universe(path: Path) -> list[dict[str, Any]]:
    if yaml is None or not path.exists():
        return []
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    rows = payload.get("etfs", []) if isinstance(payload, dict) else []
    out: list[dict[str, Any]] = []
    for row in rows:
        ticker = str(row.get("ticker", "")).upper().strip()
        if not ticker:
            continue
        out.append({
            "etf_ticker": ticker,
            "etf_label": str(row.get("label") or ticker).strip(),
            "theme": str(row.get("theme") or "unknown").strip(),
        })
    return out


class ExistingHoldingsUnreadable(RuntimeError):
    """The merge target exists but cannot be read; it must not be overwritten."""


def read_existing_holdings(path: Path) -> pd.DataFrame:
    """The merge target's rows: empty when absent, an error when unreadable."""
    if not path.exists():
        return pd.DataFrame(columns=OUTPUT_COLUMNS)
    try:
        return pd.read_parquet(path)
    except Exception as exc:
        raise ExistingHoldingsUnreadable(
            f"existing holdings file {path.name} is unreadable ({type(exc).__name__}); "
            "refusing to merge or overwrite it"
        ) from exc


def merge_with_existing(
    history: pd.DataFrame,
    existing_path: Path,
    *,
    replace_filings: set[tuple[str, str]] | frozenset[tuple[str, str]] = frozenset(),
) -> pd.DataFrame:
    """Union of the existing holdings file and N-PORT history.

    - Every column of the existing file is kept, in its order. Other producers
      write columns this tool does not (coverage_kind, source_weight_unit); an
      OUTPUT_COLUMNS-only result would silently strip them from their rows.
    - Existing sec_nport rows of a filing in replace_filings, keyed by
      (etf_ticker, available_from), are dropped first. A re-read filing thus
      replaces its earlier rows instead of leaving stale holdings beside them,
      and a filing now skipped leaves no rows behind.
    - The result is deduplicated on the PIT key
      (etf_ticker, holding_ticker, available_from), new rows winning.
    - An existing file that cannot be read raises ExistingHoldingsUnreadable.
      Treating it as empty would return only the new rows, and the caller would
      overwrite the file (and its Drive copy) with them.
    """
    existing = read_existing_holdings(existing_path)
    if replace_filings and not existing.empty and {"etf_ticker", "available_from", "source"} <= set(existing.columns):
        keys = zip(
            existing["etf_ticker"].astype(str).str.upper().str.strip(),
            existing["available_from"].map(normalize_available_from_value),
        )
        stale = [str(src) == "sec_nport" and key in replace_filings
                 for src, key in zip(existing["source"], keys)]
        existing = existing.loc[[not s for s in stale]]
    columns = list(existing.columns) + [c for c in OUTPUT_COLUMNS if c not in existing.columns]
    columns += [c for c in history.columns if c not in columns]
    combined = (pd.concat([existing, history], ignore_index=True, sort=False)
                if not existing.empty else history.copy())
    if combined.empty:
        return pd.DataFrame(columns=columns)
    for col in OUTPUT_COLUMNS:
        if col not in combined.columns:
            combined[col] = "" if col not in {"holding_weight"} else 0.0
    # Every existing row may have been replaced: the existing file's extra
    # columns (coverage_kind, ...) then stay in the schema with empty values.
    for col in columns:
        if col not in combined.columns:
            combined[col] = pd.NA
    combined["available_from"] = combined["available_from"].map(normalize_available_from_value)
    combined = combined.drop_duplicates(["etf_ticker", "holding_ticker", "available_from"], keep="last")
    return combined[columns].reset_index(drop=True)


def normalize_available_from_value(value: Any) -> str:
    ts = pd.to_datetime(value, errors="coerce", utc=True)
    if pd.isna(ts):
        return str(value or "")
    return pd.Timestamp(ts).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--universe", default=DEFAULT_UNIVERSE)
    p.add_argument("--output", default=DEFAULT_OUTPUT)
    p.add_argument("--merge-into", default="data_pit/etf_holdings/etf_holdings.parquet",
                   help="Also write the union of N-PORT history + this file back to it (PIT-dedup).")
    p.add_argument("--user-agent", default="R1000QuantEngine research andrewcha231@gmail.com")
    p.add_argument("--max-filings-per-etf", type=int, default=24, help="~6 years of quarterly N-PORT.")
    p.add_argument("--max-holdings", type=int, default=200)
    p.add_argument("--min-ticker-coverage", type=float, default=DEFAULT_MIN_TICKER_COVERAGE,
                   help="Skip a filing when tickers cover less than this share of its top equity weight.")
    p.add_argument("--offline", action="store_true", help="Skip network; only re-merge existing files.")
    return p.parse_args()


def main() -> int:  # pragma: no cover - orchestration
    args = parse_args()
    specs = load_universe(repo_path(args.universe))
    out_path = repo_path(args.output)
    print(f"[nport] universe etfs={len(specs)}  offline={args.offline}")

    if args.merge_into:
        # Fail before any SEC request: an unreadable merge target is left as is.
        try:
            read_existing_holdings(repo_path(args.merge_into))
        except ExistingHoldingsUnreadable as exc:
            print(f"[nport] ERROR {exc}")
            return 2

    replaced: set[tuple[str, str]] = set()
    if args.offline:
        history = pd.read_parquet(out_path) if out_path.exists() else pd.DataFrame(columns=OUTPUT_COLUMNS)
    else:
        history, replaced = build_history(
            specs,
            user_agent=args.user_agent,
            max_filings_per_etf=args.max_filings_per_etf,
            max_holdings=args.max_holdings,
            min_ticker_coverage=args.min_ticker_coverage,
        )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        history.to_parquet(out_path, index=False)

    print(f"[nport] history rows={len(history)}  etfs={history['etf_ticker'].nunique() if not history.empty else 0}")
    if not history.empty:
        af = pd.to_datetime(history["available_from"], errors="coerce", utc=True)
        asof = pd.to_datetime(history["as_of_date"], errors="coerce")
        lag = (af.dt.tz_convert(None).dt.normalize() - asof).dt.days
        print(f"[nport] available_from range: {af.min()} .. {af.max()}")
        print(f"[nport] as_of_date range: {asof.min()} .. {asof.max()}  "
              f"publication_lag_days min={lag.min()} median={lag.median()}  "
              f"rows_available_before_report_date={int((lag < 0).sum())}")

    if args.merge_into and (not history.empty or replaced):
        merge_path = repo_path(args.merge_into)
        try:
            merged = merge_with_existing(history, merge_path, replace_filings=replaced)
        except ExistingHoldingsUnreadable as exc:
            print(f"[nport] ERROR {exc}")
            return 2
        merge_path.parent.mkdir(parents=True, exist_ok=True)
        merged.to_parquet(merge_path, index=False)
        print(f"[nport] merged into {merge_path}  total_rows={len(merged)}  "
              f"filings_replaced={len(replaced)}  columns={len(merged.columns)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
