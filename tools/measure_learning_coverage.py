"""Read local evidence only. Emit aggregate M0 diagnostics on stdout, never security rows."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

THEMES = "XLK XLF XLE XLV XLI XLY XLP XLU XLB XLRE XLC SMH IGV XBI KRE ITB XOP XME IYT XRT".split()
LAKE_HEAD = "af1f245078f54c4f382a973240d83ea7da6d48e284e37b8581b47efad51c9d22"
CUTOFF = "2026-12-10T14:35:00+00:00"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_vintages(rows):
    """Never splice amendments into the original quarter, even with disjoint keys."""
    seen = {}
    cutoff = datetime.fromisoformat(CUTOFF)
    for period, accession, form, clock in rows:
        accepted = datetime.fromisoformat(clock)
        if (not accession.strip() or form != "NPORT-P" or accepted.utcoffset() is None
                or accepted > cutoff or accepted.date() <= date.fromisoformat(period)):
            raise ValueError("Missing, late or unreviewed filing version")
        version = (accession, accepted.astimezone(timezone.utc))
        if seen.setdefault(period, version) != version:
            raise ValueError("Mixed filing versions in a quarter")
    if not seen:
        raise ValueError("Empty filing universe")


def bulk_inventory(path, prior_report=None):
    """Pin the same bulk generation, optionally reusing its reviewed inventory only."""
    expected = "c72627d20d7da7e8f93ae4001a921fb93c006ae4a431e7bb3eee5dd972d43e6f"
    if prior_report is not None:
        data = prior_report.read_bytes().replace(b"\r\n", b"\n")
        if digest(data) != "41a2566a710de730a0c516ce20f79be66518cc22272a92323adb4a606db2ec9f":
            raise ValueError("Unrecognized prior M0 evidence")
        previous = json.loads(data)
        if previous["input_sha256"]["companyfacts"] != expected:
            raise ValueError("Unrecognized bulk generation")
        return expected, previous["bulk_members_latest_zip_date"]
    with path.open("rb") as fp:
        if hashlib.file_digest(fp, "sha256").hexdigest() != expected:
            raise ValueError("Companyfacts inventory generation changed")
        fp.seek(0)
        with zipfile.ZipFile(fp) as z:
            return expected, [len(z.infolist()), list(max(i.date_time for i in z.infolist())[:3])]


def measure(drive: Path, prices: Path, manifest: Path, prior_report: Path | None = None):
    import pandas as pd
    import pandas_market_calendars as calendars
    sys.path.insert(0, str(ROOT))
    from data_system.collectors.common import security_key
    from tools import audit_sec_13f_filing_freshness as audit
    from tools import build_sec_13f_manager_universe as managers

    hashes = {}
    public = ROOT / "data_system/public"
    handoff = drive / "handoff/claude_20261209"
    pit = drive / "data_pit"

    def read(label, path):
        data = path.read_bytes()
        if path.is_relative_to(ROOT) and path.suffix in {".csv", ".json"}:
            data = data.replace(b"\r\n", b"\n")
        hashes[label] = digest(data)
        return data

    def table(label, path, **kwargs):
        return pd.read_csv(io.BytesIO(read(label, path)), keep_default_na=False, **kwargs)

    def parquet(label, path, columns=None):
        return pd.read_parquet(io.BytesIO(read(label, pit / path)), columns=columns)

    def checked(label, path, expected):
        data = read(label, path)
        if digest(data) != expected:
            raise ValueError(f"{label} evidence mismatch")
        return data

    def pack(label, filename, expected, member):
        raw = checked(label, handoff / filename, expected)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            lines = z.read("SHA256SUMS.txt").decode("utf-8-sig").splitlines()
            for line in lines:
                h, name = line.split(maxsplit=1)
                if digest(z.read(name)) != h:
                    raise ValueError(f"{label} member mismatch")
            return list(csv.DictReader(io.StringIO(z.read(member).decode("utf-8-sig"))))

    legacy = pack("s2", "R1000_IWB_S2_FILING_AND_PRICE_AUDIT_20261210.private.zip",
                  "115195d9c926a742cdc3bdd646b6f5c1ed23e6f9c013d88aa1b020a746866512",
                  "S2_summary.csv")
    earlier = {x["asof"]: [int(x["rows"]), float(x["key_pct"]),
                           None if x["asof"] < "2018-12-31" else float(x["within2_pct"])]
               for x in legacy}
    n = table("nport", public / "iwb_membership/iwb_nport_holdings.csv.gz",
              dtype=str, compression="gzip")
    check_vintages(n[["as_of_date", "accession", "form", "available_from_et"]]
                   .drop_duplicates().itertuples(index=False, name=None))
    n = n[(n.asset_cat == "EC") & (n.balance.astype(float) > 0)].copy()
    n["key"] = [security_key(c, i) for c, i in zip(n.cusip, n["isin"])]
    mapping = table("map", public / "identifiers/cusip_ticker_map.csv", dtype=str)
    if n.key.eq("").any() or n.duplicated(["as_of_date", "key"]).any() or not mapping.security_key.is_unique:
        raise ValueError("Resolve missing identities, duplicates or amendments before measuring")
    gaps = checked("gap_list", handoff / "R1000_IWB_S2_243_PRICE_LOCATORS_20261210.private.csv",
                   "c59e41a7c5402c2088ca25a5c8878120a16c1604137354874607f40f6f869d0d")
    keys = set(pd.read_csv(io.BytesIO(gaps), dtype=str).candidate_only)
    status = mapping.set_index("security_key").status
    mapped = n.key.map(status).eq("verified")
    nominal = {}
    for dt, part in n.groupby("as_of_date"):
        value = part.value_usd.astype(float)
        nominal[dt] = [len(part), round(100 * value[mapped.loc[part.index]].sum() / value.sum(), 5)]
    result = {"legacy_rows_candidate_pct_quote_proxy_pct": earlier,
              "nport_rows_legacy_map_pct": nominal, "gap_overlap": len(keys & set(n.key)),
              "gap_union": len(keys | set(status[status.isin(["no_price", "mismatch"])].index)),
              "nport_first_acceptance": n.available_from_et.min(),
              "gap_status": status.reindex(sorted(keys)).fillna("absent").value_counts().to_dict()}
    profile = table("profiles", public / "identifiers/sec_company_profile.csv", dtype=str)
    result["profiles_with_sic_total"] = [int(profile.sic.ne("").sum()), len(profile)]
    candidates = table("candidates", public / "identifiers/cusip_candidates.csv", dtype=str)
    result["candidate_rows"] = len(candidates)
    observed = table("prices_manifest", manifest, dtype=str)
    if not observed.ticker.is_unique:
        raise ValueError("Duplicate file locator")
    calendar = calendars.get_calendar("NYSE")
    days = calendar.valid_days("2019-09-01", max(nominal)).strftime("%Y-%m-%d").tolist()
    sessions = {dt: max(day for day in days if day <= dt) for dt in nominal}
    quotes = {}
    first, last, liquid, present = [], [], 0, set()
    for row in observed.itertuples():
        if Path(row.ticker).name != row.ticker or "/" in row.ticker or "\\" in row.ticker:
            raise ValueError("Invalid price locator")
        data = (prices / (row.ticker + ".parquet")).read_bytes()
        if digest(data) != row.sha256:
            raise ValueError("Price file differs from inventory")
        frame = pd.read_parquet(io.BytesIO(data))
        if not frame.index.is_unique or not frame.index.is_monotonic_increasing:
            raise ValueError("Invalid daily index")
        frame.index = pd.DatetimeIndex(frame.index).strftime("%Y-%m-%d")
        if not frame.index.is_unique:
            raise ValueError("Duplicate trading day")
        valid = (frame.Close > 0) & (frame["Adj Close"] > 0) & (frame.Volume > 0)
        split = frame["Stock Splits"].fillna(0).replace(0, 1)
        if not (split > 0).all():
            raise ValueError("Invalid split ratio")
        raw = frame.Close * split[::-1].cumprod()[::-1].shift(-1, fill_value=1)
        quotes[row.ticker] = {dt: float(raw[day]) for dt, day in sessions.items()
                              if day in frame.index and valid[day]}
        if valid.any():
            first.append(str(frame.index[valid][0])[:10])
            last.append(str(frame.index[valid][-1])[:10])
            present.add(row.ticker)
            liquid += int(valid.sum())
    result["prices"] = dict(files=len(observed), files_with_positive_bars=len(present),
                            positive_bars=liquid, earliest=min(first), latest=max(last),
                            themes_present=len(set(THEMES) & present),
                            benchmarks_present=len({"SPY", "BIL"} & present))
    # Later mappings and split corrections are diagnostics only. Never backdate them.
    verified = mapping[mapping.status == "verified"].set_index("security_key").ticker
    diagnostics = {}
    for dt, part in n.groupby("as_of_date"):
        tickers = part.key.map(verified)
        price = tickers.map(lambda t: quotes.get(t, {}).get(dt))
        value = part.value_usd.astype(float)
        ok = ~tickers.duplicated(keep=False) & price.gt(0)
        ok &= (value / part.balance.astype(float) / price - 1).abs().le(0.02)
        diagnostics[dt] = [sessions[dt], int(ok.sum()), round(100 * value[ok].sum() / value.sum(), 5)]
    result["nport_session_compatible_n_pct"] = diagnostics
    life = table("exit_overlap", handoff / "identity_evidence_20261210/lifecycle_overlap_20261210/lifecycle_overlap.csv",
                 dtype=str)
    life = life[life.in_scope == "Y"]
    events = life[["merger", "exchange_verified", "delisting_obs", "form25"]].ne("").any(axis=1)
    result["exit_leads_total"] = [int(events.sum()), len(life)]
    result["lifecycle_rows"] = len(table("lifecycle", ROOT / "data_static/run287_exact_packet/security_lifecycle_events.csv"))
    hashes["companyfacts"], result["bulk_members_latest_zip_date"] = bulk_inventory(
        drive / "data_raw/free/sec/companyfacts.zip", prior_report)
    fsds = sorted((drive / "cache_fsds").glob("????q?.zip"))
    checked_zip = read("latest_fsds", fsds[-1])
    with zipfile.ZipFile(io.BytesIO(checked_zip)) as z:
        result["fsds"] = [len(fsds), fsds[0].stem, fsds[-1].stem, len(z.infolist())]
    f = parquet("filing_index", "sec/sec_filings_index.parquet",
                ["form_type", "item_2_02_reported_results", "earnings_announcement_time_verified"])
    filings = f[f.form_type.isin(["8-K", "8-K/A"])]
    result["index_rows_8k_item202_verified"] = [
        len(f), len(filings), int(filings.item_2_02_reported_results.eq(True).sum()),
        int(filings.earnings_announcement_time_verified.eq(True).sum())]
    tx = parquet("form4", "sec/form4_transactions.parquet", ["available_from", "issuer_cik10", "accepted_at"])
    available = pd.to_datetime(tx.available_from, utc=True, errors="coerce")
    accepted = pd.to_datetime(tx.accepted_at, utc=True, errors="coerce")
    result["form4"] = [len(tx), int(tx.issuer_cik10.nunique()), int((available >= accepted).sum()),
                       str(available.min().date()), str(available.max().date())]
    index = parquet("13f_index", "sec/13f_latest/sec_filings_index.parquet")
    holdings = parquet("13f_holdings", "sec/institutional_13f_holdings.parquet",
                       "manager_cik report_period available_from source_accession issuer_name cusip ticker_mapped amendment_type market_value_usd".split())
    receipt = json.loads(read("13f_receipt", pit / "sec/institutional_13f_holdings_summary.json"))
    if receipt["output_sha256"]["parquet"] != hashes["13f_holdings"]:
        raise ValueError("Holdings receipt mismatch")
    universe = ROOT / managers.DEFAULT_MANAGER_UNIVERSE
    read("managers", universe)
    read("schedule", ROOT / audit.DEFAULT_SCHEDULE)
    tokens = managers.manager_tokens(managers.load_manager_universe(universe), require_verified=True,
                                     min_aum_usd=0, max_managers=50)
    report = audit.evaluate_freshness(
        schedule=audit.load_schedule(audit.DEFAULT_SCHEDULE), filings=index,
        selected_manager_ciks=audit.manager_ciks_from_text("\n".join(tokens)),
        as_of=date(2026, 12, 10), as_of_at=CUTOFF,
        holdings=holdings, require_parsed_holdings=True)
    result["13f"] = {k: report[k] for k in (
        "selected_manager_count", "covered_selected_manager_count", "required_period_parsed_manager_count",
        "required_period_mapped_row_coverage", "required_period_mapped_value_coverage")}
    result["13f"]["q3_rows"] = int(holdings.report_period.eq("2026-09-30").sum())
    estimates = parquet("consensus", "events/earnings_revision_signals.parquet",
                        ["as_of_date", "has_forward_estimate"])
    result["estimates"] = [len(estimates), int(estimates.has_forward_estimate.eq(1).sum()),
                           str(estimates.as_of_date.min()), str(estimates.as_of_date.max())]
    etf = parquet("etf", "etf_holdings/etf_holdings_nport_history.parquet", ["as_of_date"])
    result["multi_etf_rows"] = len(etf)
    lake = drive / "research/macro_technical_evidence/v1/scheduled/long-history-v1"
    head = json.loads(checked("commit", lake / "commits" / LAKE_HEAD, LAKE_HEAD))
    catalog = json.loads(checked("catalog", lake / "catalogs" / head["catalog"], head["catalog"]))
    if catalog["run_id"] != head["run_id"]:
        raise ValueError("Unbound catalog")
    receipts = []
    for path in sorted((lake / "executions").glob("?" * 64)):
        data = path.read_bytes()
        if digest(data) != path.name:
            raise ValueError("Execution checksum mismatch")
        r = json.loads(data)
        if r["commit_sha256"] == LAKE_HEAD and r["catalog_sha256"] == head["catalog"]:
            receipts.append(path.name)
    result["lake"] = [head["generation"], len(catalog["datasets"]), len(receipts)]
    result["public_fred_files"] = len([read("fred_" + f.stem, f) for f in sorted((public / "macro_fred").glob("*.csv"))])
    result["paper_manifest_dates"] = [
        json.loads(read(book, drive / "paper_archive/run287_daily_simulated_fill_ledger" / book / "manifest.json"))["as_of_date"]
        for book in ("main", "concentrated")]
    result["inventory_and_exclusions"] = [
        len(json.loads(read(name, ROOT / "docs" / (name + ".json")))["entries"])
        for name in ("run287_u0_experiment_inventory", "run287_do_not_repeat_registry")]
    result["input_sha256"] = hashes
    result["script_sha256"] = digest(Path(__file__).read_bytes().replace(b"\r\n", b"\n"))
    result["purpose"] = "INVENTORY_ONLY"
    result["eligible_for_training"] = False
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prior-report", type=Path, help="Reuse only the pinned Dec 10 ZIP inventory, never a fresh read")
    for opt in ("drive", "prices", "manifest"):
        parser.add_argument("--" + opt, required=True, type=Path)
    args = parser.parse_args()
    if args.prior_report is not None:
        print("Reusing reviewed M0 bulk metadata only. No new companyfacts verification.", file=sys.stderr)
    print(json.dumps(measure(**vars(args)), indent=2, sort_keys=True, allow_nan=False))
