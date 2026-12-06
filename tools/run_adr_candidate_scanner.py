#!/usr/bin/env python3
"""Build ADR/universe review candidates without editing the live YAML.

The monthly workflow should produce a PR-review artifact. Promotion into
adr_universe.yaml remains a human-approved repo change because universe edits
change the production search space.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd


REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from tools.build_replay_price_cache import (
    has_valid_exact_close, naive_datetime_index, naive_normalized_timestamp, normalize_ticker,
    require_file_identity, sha256_file,
)
from tools.run_weekly_evaluation import px_cache_name


class CandidateInputError(ValueError):
    """Stable input failure code; never publish arbitrary source exceptions."""


def repo_path(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else REPO / path


def safe_float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        out = float(value)
        return out if math.isfinite(out) else None
    except Exception:
        return None


def read_existing_symbols(path: Path) -> set[str]:
    if not path.exists():
        return set()
    text = path.read_text(encoding="utf-8", errors="ignore")
    found = set(re.findall(r"(?:ticker|symbol)\s*:\s*['\"]?([A-Z][A-Z0-9.\-]+)", text))
    for line in text.splitlines():
        item = line.strip().lstrip("-").strip()
        if re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", item):
            found.add(item)
    return found


def first_col(frame: pd.DataFrame, names: list[str]) -> str | None:
    lower = {str(c).lower(): c for c in frame.columns}
    for name in names:
        if name.lower() in lower:
            return str(lower[name.lower()])
    return None


def standardize_candidate_frame(frame: pd.DataFrame, source: str) -> pd.DataFrame:
    if frame.empty:
        return pd.DataFrame()
    ticker_col = first_col(frame, ["ticker", "symbol", "act_symbol"])
    if not ticker_col:
        return pd.DataFrame()
    price_col = first_col(frame, ["last_price", "price", "close", "adj_close", "adjusted_close"])
    volume_col = first_col(frame, ["avg_volume_20d", "avg_volume", "volume", "last_volume"])
    dollar_col = first_col(frame, ["avg_dollar_volume_20d", "dollar_volume", "avg_dollar_volume"])
    mcap_col = first_col(frame, ["market_cap", "mcap", "marketcap"])
    exchange_col = first_col(frame, ["exchange", "listing_exchange"])
    tradable_col = first_col(frame, ["alpaca_tradable", "tradable", "is_tradable"])
    adr_col = first_col(frame, ["is_adr", "adr", "security_type"])

    rows: list[dict[str, Any]] = []
    for _, raw in frame.iterrows():
        raw_ticker = raw.get(ticker_col)
        ticker = "" if pd.isna(raw_ticker) else normalize_ticker(raw_ticker)
        if not ticker or not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,15}", ticker):
            continue
        price = safe_float(raw.get(price_col)) if price_col else None
        volume = safe_float(raw.get(volume_col)) if volume_col else None
        dollar_volume = safe_float(raw.get(dollar_col)) if dollar_col else None
        if dollar_volume is None and price is not None and volume is not None:
            dollar_volume = price * volume
        mcap = safe_float(raw.get(mcap_col)) if mcap_col else None
        exchange = str(raw.get(exchange_col) or "").strip().upper() if exchange_col else ""
        tradable_raw = raw.get(tradable_col) if tradable_col else None
        tradable = None if tradable_raw is None else str(tradable_raw).strip().lower() in {"1", "true", "yes", "y"}
        adr_raw = str(raw.get(adr_col) or "").strip().lower() if adr_col else ""
        is_adr = None
        if adr_col:
            is_adr = adr_raw in {"1", "true", "yes", "y", "adr", "american depositary receipt"}
        rows.append(
            {
                "ticker": ticker,
                "source": source,
                "exchange": exchange,
                "is_adr": is_adr,
                "last_price": price,
                "avg_volume_20d": volume,
                "avg_dollar_volume_20d": dollar_volume,
                "market_cap": mcap,
                "alpaca_tradable": tradable,
            }
        )
    return pd.DataFrame(rows)


def load_candidate_csv(path: Path) -> pd.DataFrame:
    if not path.is_file():
        raise CandidateInputError("candidate_csv_missing")
    try:
        size, digest = path.stat().st_size, sha256_file(path)
        if not size:
            raise CandidateInputError("candidate_csv_empty")
        raw = pd.read_csv(path, low_memory=False)
        require_file_identity(path, expected_sha256=digest, expected_bytes=size, label="candidate_csv")
    except CandidateInputError:
        raise
    except Exception:
        raise CandidateInputError("candidate_csv_unreadable") from None
    if raw.empty:
        raise CandidateInputError("candidate_csv_empty")
    ticker_col = first_col(raw, ["ticker", "symbol", "act_symbol"])
    if not ticker_col:
        raise CandidateInputError("candidate_csv_ticker_column_missing")
    frame = standardize_candidate_frame(raw, str(path))
    if frame.empty:
        raise CandidateInputError("candidate_csv_no_valid_tickers")
    if len(frame) != len(raw):
        raise CandidateInputError("candidate_csv_invalid_tickers")
    frame.attrs["input_evidence"] = {"bytes": size, "sha256": digest, "raw_rows": len(raw),
        "valid_ticker_rows": len(frame), "ticker_column": ticker_col,
        "observation_start": None, "observation_end": None,
        "observation_clock_status": "NOT_VERIFIED", "adr_identity_status": "MANUAL_REVIEW_REQUIRED"}
    return frame


def verified_cache_entries(price_cache: Path) -> tuple[list, dict, Path, str, int]:
    """Read identity bindings only; never recover or fabricate a transaction."""
    if not price_cache.is_dir():
        raise CandidateInputError("price_cache_missing")
    if (price_cache / "replay_price_cache_transaction.json").exists():
        raise CandidateInputError("price_cache_transaction_pending")
    manifest_path = price_cache / "replay_price_cache_manifest.json"
    if not manifest_path.is_file():
        raise CandidateInputError("price_cache_manifest_missing")
    try:
        digest, size = sha256_file(manifest_path), manifest_path.stat().st_size
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        if (payload.get("schema_version") != "run287-replay-price-cache-manifest-v2"
                or payload.get("status") not in {"completed", "already_cached"}
                or not isinstance(payload.get("cache_files"), dict) or not payload["cache_files"]):
            raise ValueError("contract")
        entries, names = [], set()
        for ticker, entry in payload["cache_files"].items():
            if not isinstance(entry, dict):
                raise ValueError("entry")
            name, sha, count = entry.get("file"), entry.get("sha256"), entry.get("bytes")
            if (not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,15}", ticker)
                    or normalize_ticker(ticker) != ticker or name != px_cache_name(ticker)
                    or name in names or not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha)
                    or type(count) is not int or count <= 0):
                raise ValueError("identity")
            path = (price_cache / name).resolve()
            path.relative_to(price_cache.resolve())
            require_file_identity(path, expected_sha256=sha, expected_bytes=count, label="adr_price_input")
            entries.append((ticker, path, entry))
            names.add(name)
        require_file_identity(manifest_path, expected_sha256=digest, expected_bytes=size, label="adr_cache_manifest")
    except Exception:
        raise CandidateInputError("price_cache_identity_invalid") from None
    return entries, payload, manifest_path, digest, size


def scan_price_cache(price_cache: Path, max_files: int = 2000) -> pd.DataFrame:
    if max_files <= 0:
        raise CandidateInputError("price_cache_limit_invalid")
    entries, manifest, manifest_path, digest, size = verified_cache_entries(price_cache)
    required_date = None
    if manifest.get("refresh_through_date"):
        count = len(entries)
        if (manifest.get("refresh_through_exact_coverage") is not True
                or manifest.get("refresh_through_missing_tickers") != []
                or any(manifest.get(key) != count for key in ("ticker_count", "refresh_through_ticker_count",
                                                             "refresh_through_exact_ticker_count"))):
            raise CandidateInputError("price_cache_exact_coverage_invalid")
        try:
            required_date = naive_normalized_timestamp(manifest["refresh_through_date"], field="adr_required_date")
        except (ValueError, TypeError):
            raise CandidateInputError("price_cache_exact_date_invalid") from None
    rows: list[dict[str, Any]] = []
    dates = []
    for index, (ticker, path, identity) in enumerate(entries):
        # Verify all claimed exact-date entries; only the requested bounded
        # subset becomes candidates. Filename hashes are never ticker symbols.
        if index >= max_files and required_date is None:
            continue
        try:
            frame = pd.read_parquet(path)
            require_file_identity(path, expected_sha256=identity["sha256"], expected_bytes=identity["bytes"], label="adr_price_input")
        except Exception:
            raise CandidateInputError("price_cache_unreadable") from None
        if frame.empty or not isinstance(frame.index, pd.DatetimeIndex) or frame.index.hasnans or not frame.index.is_unique:
            raise CandidateInputError("price_cache_observation_invalid")
        # Cache indices are session date labels, not instants. Preserve the
        # producer's wall-clock date instead of shifting tomorrow into today.
        observed_end = naive_datetime_index(frame.index).max()
        if observed_end.normalize() > pd.Timestamp.now(tz="UTC").tz_localize(None).normalize():
            raise CandidateInputError("price_cache_future_observation")
        if required_date is not None and not has_valid_exact_close(frame, required_date):
            raise CandidateInputError("price_cache_exact_close_missing")
        if index >= max_files:
            continue
        frame = frame.sort_index()
        dates.extend([frame.index.min().isoformat(), frame.index.max().isoformat()])
        price_col = first_col(frame, ["adj_close", "adjusted_close", "close", "price"])
        volume_col = first_col(frame, ["volume", "vol"])
        if not price_col:
            raise CandidateInputError("price_cache_close_missing")
        tail = frame.tail(20)
        price = safe_float(tail[price_col].iloc[-1])
        if price is None or price <= 0:
            raise CandidateInputError("price_cache_close_invalid")
        volume = safe_float(pd.to_numeric(tail[volume_col], errors="coerce").mean()) if volume_col else None
        dollar_volume = price * volume if price is not None and volume is not None else None
        rows.append(
            {
                "ticker": ticker,
                "source": str(path),
                "exchange": "",
                "is_adr": None,
                "last_price": price,
                "avg_volume_20d": volume,
                "avg_dollar_volume_20d": dollar_volume,
                "market_cap": None,
                "alpaca_tradable": None,
            }
        )
    try:
        require_file_identity(manifest_path, expected_sha256=digest, expected_bytes=size, label="adr_cache_manifest")
        if (price_cache / "replay_price_cache_transaction.json").exists():
            raise ValueError("new transaction")
    except Exception:
        raise CandidateInputError("price_cache_changed_during_scan") from None
    result = pd.DataFrame(rows)
    result.attrs["input_evidence"] = {"manifest_path": str(manifest_path), "sha256": digest, "bytes": size,
        "manifest_entry_count": len(entries), "selected_entry_count": len(rows), "max_files": max_files,
        "observation_start": min(dates) if dates else None, "observation_end": max(dates) if dates else None,
        "refresh_through_date": manifest.get("refresh_through_date"),
        "current_session_verified": False, "adr_identity_status": "MANUAL_REVIEW_REQUIRED"}
    return result


def score_candidates(
    candidates: pd.DataFrame,
    existing: set[str],
    *,
    min_price: float,
    min_dollar_volume: float,
    min_market_cap: float,
) -> pd.DataFrame:
    if candidates.empty:
        return pd.DataFrame(
            columns=[
                "ticker",
                "candidate_status",
                "review_reason",
                "exchange",
                "is_adr",
                "last_price",
                "avg_dollar_volume_20d",
                "market_cap",
                "alpaca_tradable",
                "source",
            ]
        )
    rows: list[dict[str, Any]] = []
    for _, row in candidates.drop_duplicates("ticker").iterrows():
        ticker = str(row.get("ticker") or "").upper()
        price = safe_float(row.get("last_price"))
        dollar_volume = safe_float(row.get("avg_dollar_volume_20d"))
        market_cap = safe_float(row.get("market_cap"))
        tradable = row.get("alpaca_tradable")
        exchange = str(row.get("exchange") or "").upper()
        reasons: list[str] = []
        if ticker in existing:
            status = "already_listed"
            reasons.append("already_in_adr_universe")
        else:
            if price is None or price < min_price:
                reasons.append("price_below_floor_or_missing")
            if dollar_volume is None or dollar_volume < min_dollar_volume:
                reasons.append("liquidity_below_floor_or_missing")
            if market_cap is None:
                reasons.append("market_cap_missing")
            elif market_cap < min_market_cap:
                reasons.append("market_cap_below_floor")
            if tradable is not True:
                reasons.append("alpaca_tradability_missing_or_false")
            if exchange and exchange not in {"NYSE", "NASDAQ", "NYSEARCA", "NYSEMKT"}:
                reasons.append("non_nyse_nasdaq_exchange")
            status = "review_add" if not reasons else "review_watch"
        out = row.to_dict()
        out["candidate_status"] = status
        out["review_reason"] = ";".join(reasons) if reasons else "passes_price_liquidity_mcap_tradability"
        rows.append(out)
    return pd.DataFrame(rows).sort_values(["candidate_status", "avg_dollar_volume_20d", "ticker"], ascending=[True, False, True])


def render_markdown(review: pd.DataFrame, summary: dict[str, Any]) -> str:
    lines = [
        "# ADR Candidate Review",
        "",
        "- This artifact is review-only and does not edit adr_universe.yaml.",
        f"- status: `{summary['status']}`",
        f"- blockers: `{', '.join(summary['blockers']) or 'none'}`",
        f"- generated_at_utc: `{summary['generated_at_utc']}`",
        f"- candidates: `{summary['candidate_count']}`",
        f"- review_add: `{summary['review_add_count']}`",
        "",
        "| Ticker | Status | Reason | Price | Dollar Volume | Market Cap | Exchange | Tradable |",
        "| --- | --- | --- | ---: | ---: | ---: | --- | --- |",
    ]
    for _, row in review.head(100).iterrows():
        lines.append(
            "| {ticker} | {status} | {reason} | {price} | {dvol} | {mcap} | {exchange} | {tradable} |".format(
                ticker=row.get("ticker"),
                status=row.get("candidate_status"),
                reason=row.get("review_reason"),
                price="" if pd.isna(row.get("last_price")) else f"{float(row.get('last_price')):.2f}",
                dvol="" if pd.isna(row.get("avg_dollar_volume_20d")) else f"{float(row.get('avg_dollar_volume_20d')):,.0f}",
                mcap="" if pd.isna(row.get("market_cap")) else f"{float(row.get('market_cap')):,.0f}",
                exchange=row.get("exchange") or "",
                tradable=row.get("alpaca_tradable"),
            )
        )
    lines.append("")
    return "\n".join(lines)


def yaml_scalar(value: Any) -> str:
    text = "" if value is None or (isinstance(value, float) and pd.isna(value)) else str(value)
    text = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{text}"'


def proposed_adr_records(review: pd.DataFrame) -> list[dict[str, Any]]:
    if review.empty or "candidate_status" not in review.columns:
        return []
    additions = review.loc[review["candidate_status"].astype(str).eq("review_add")].copy()
    if additions.empty:
        return []
    if "avg_dollar_volume_20d" in additions.columns:
        additions["_sort_dollar_volume"] = pd.to_numeric(additions["avg_dollar_volume_20d"], errors="coerce").fillna(0.0)
        additions = additions.sort_values(["_sort_dollar_volume", "ticker"], ascending=[False, True])
    records: list[dict[str, Any]] = []
    for _, row in additions.iterrows():
        market_cap = safe_float(row.get("market_cap"))
        mcap_usd_b = round(market_cap / 1_000_000_000.0, 3) if market_cap is not None else None
        ticker = str(row.get("ticker") or "").upper().strip()
        entry = {
            "ticker": ticker,
            "name": "",
            "country": "",
            "sector": "ADR_REVIEW_REQUIRED",
            "sub_sector": "",
            "mcap_usd_b": mcap_usd_b,
            "listed_since": "",
            "themes": [],
            "notes": "Candidate generated by run_adr_candidate_scanner.py; verify ADR/ADS status, country, sector, listing date, mcap, and liquidity before merging.",
        }
        records.append(
            {
                "ticker": ticker,
                "candidate_status": row.get("candidate_status"),
                "review_reason": row.get("review_reason"),
                "exchange": row.get("exchange"),
                "last_price": safe_float(row.get("last_price")),
                "avg_dollar_volume_20d": safe_float(row.get("avg_dollar_volume_20d")),
                "market_cap": market_cap,
                "alpaca_tradable": bool(row.get("alpaca_tradable")) if row.get("alpaca_tradable") is not None else None,
                "source": row.get("source"),
                "proposed_entry": entry,
            }
        )
    return records


def render_yaml_additions(records: list[dict[str, Any]]) -> str:
    lines = [
        "# Review-only ADR additions generated by tools/run_adr_candidate_scanner.py.",
        "# Do not paste blindly. Verify each name's ADR/ADS listing, country, sector,",
        "# listing date, market cap, liquidity, and Alpaca tradability before merging.",
        "adr_universe:",
    ]
    if not records:
        lines.append("  []")
        return "\n".join(lines) + "\n"
    for record in records:
        entry = record["proposed_entry"]
        lines.extend(
            [
                f"  - ticker: {entry['ticker']}",
                f"    name: {yaml_scalar(entry.get('name'))}",
                f"    country: {yaml_scalar(entry.get('country'))}",
                f"    sector: {yaml_scalar(entry.get('sector'))}",
                f"    sub_sector: {yaml_scalar(entry.get('sub_sector'))}",
                f"    mcap_usd_b: {entry.get('mcap_usd_b') if entry.get('mcap_usd_b') is not None else 'null'}",
                f"    listed_since: {yaml_scalar(entry.get('listed_since'))}",
                "    themes: []",
                f"    notes: {yaml_scalar(entry.get('notes'))}",
            ]
        )
    return "\n".join(lines) + "\n"


def write_update_manifest(output_dir: Path, review: pd.DataFrame, summary: dict[str, Any]) -> dict[str, str]:
    records = proposed_adr_records(review)
    manifest = {
        "schema_version": "adr-universe-update-manifest-v1",
        "status": summary["status"],
        "blockers": summary["blockers"],
        "generated_at_utc": summary["generated_at_utc"],
        "production_mutation_allowed": False,
        "manual_review_required": True,
        "target_file": summary["adr_universe_path"],
        "proposed_add_count": len(records),
        "proposed_additions": records,
        "review_steps": [
            "Confirm each ticker is a NYSE/NASDAQ ADR, ADS, or foreign ordinary share, not OTC.",
            "Fill name, country, sector, sub_sector, listed_since, and themes before editing adr_universe.yaml.",
            "Run ADR scanner and ADR data checks again after applying a reviewed YAML change.",
        ],
    }
    manifest_path = output_dir / "adr_universe_update_manifest.json"
    yaml_path = output_dir / "adr_universe_additions.yaml"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
    yaml_path.write_text(render_yaml_additions(records), encoding="utf-8")
    return {
        "update_manifest_path": str(manifest_path),
        "yaml_additions_path": str(yaml_path),
        "proposed_add_count": str(len(records)),
    }


def run(args: argparse.Namespace) -> dict[str, Any]:
    output_dir = repo_path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    existing = read_existing_symbols(repo_path(args.adr_universe))
    frames: list[pd.DataFrame] = []
    blockers: list[str] = []
    input_sources = []
    def collect(kind: str, path: Path, loader) -> None:
        evidence = {"kind": kind, "path": str(path)}
        try:
            frame = loader()
            evidence.update(frame.attrs.get("input_evidence", {}))
            evidence["status"] = "INPUT_READ"
            frames.append(frame)
        except CandidateInputError as exc:
            evidence.update(status="BLOCKED", blocker=str(exc))
            blockers.append(str(exc))
        input_sources.append(evidence)
    if args.candidate_csv:
        path = repo_path(args.candidate_csv)
        collect("candidate_csv", path, lambda: load_candidate_csv(path))
    if args.scan_price_cache:
        path = repo_path(args.price_cache)
        collect("price_cache", path, lambda: scan_price_cache(path, max_files=args.max_files))
    nonempty_frames = [frame for frame in frames if not frame.empty]
    if not blockers and not nonempty_frames:
        blockers.append("no_usable_candidate_input")
    candidates = pd.concat(nonempty_frames, ignore_index=True) if nonempty_frames and not blockers else pd.DataFrame()
    review = score_candidates(
        candidates,
        existing,
        min_price=float(args.min_price),
        min_dollar_volume=float(args.min_dollar_volume),
        min_market_cap=float(args.min_market_cap),
    )
    summary = {
        "schema_version": "adr-candidate-scanner-v1",
        "status": "BLOCKED" if blockers else "REVIEW_READY",
        "blockers": sorted(set(blockers)),
        "input_sources": input_sources,
        "generated_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "production_mutation_allowed": False,
        "adr_universe_path": str(repo_path(args.adr_universe)),
        "existing_adr_count": len(existing),
        "candidate_count": int(len(review)),
        "review_add_count": int((review.get("candidate_status") == "review_add").sum()) if not review.empty else 0,
        "thresholds": {
            "min_price": float(args.min_price),
            "min_dollar_volume": float(args.min_dollar_volume),
            "min_market_cap": float(args.min_market_cap),
        },
    }
    review.to_csv(output_dir / "adr_candidate_review.csv", index=False)
    manifest_paths = write_update_manifest(output_dir, review, summary)
    summary.update(
        {
            "manual_review_required": True,
            "proposed_add_count": int(manifest_paths["proposed_add_count"]),
            "update_manifest_path": manifest_paths["update_manifest_path"],
            "yaml_additions_path": manifest_paths["yaml_additions_path"],
        }
    )
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (output_dir / "adr_candidate_review.md").write_text(render_markdown(review, summary), encoding="utf-8")
    print(json.dumps(summary, indent=2, sort_keys=True))
    return summary


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--price-cache", default="cache_prices")
    parser.add_argument("--adr-universe", default="adr_universe.yaml")
    parser.add_argument("--candidate-csv", default="")
    parser.add_argument("--output-dir", default="outputs/adr_candidates")
    parser.add_argument("--min-price", type=float, default=5.0)
    parser.add_argument("--min-dollar-volume", type=float, default=5_000_000.0)
    parser.add_argument("--min-market-cap", type=float, default=1_000_000_000.0)
    parser.add_argument("--scan-price-cache", action="store_true")
    parser.add_argument("--max-files", type=int, default=2000)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    summary = run(parse_args(argv))
    return 2 if summary["status"] == "BLOCKED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
