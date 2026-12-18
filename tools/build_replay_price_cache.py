#!/usr/bin/env python3
"""Build a minimal price cache for artifact-only replay workflows.

Full rebuild runners normally have cache_prices from the collector cache. A
fast replay run may not. This helper downloads only the tickers needed by
monthly books plus a bounded set of latest scored names, then writes the same
hashed parquet cache format consumed by run_weekly_evaluation.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import uuid
from collections.abc import Callable
from datetime import date
from functools import partial
from pathlib import Path
from typing import Any

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.run287_paper_splits import (  # noqa: E402
    AS_TRADED_CLOSE_BASIS,
    SPLIT_COLUMN,
    yahoo_as_traded_prices,
)
from tools.run_weekly_evaluation import CASH_TICKERS, px_cache_name
from tools.validate_daily_close_prices import (  # noqa: E402
    collect_required_tickers as collect_close_required_tickers,
)


DEFAULT_OUTPUT = "cache_prices"
MAX_DOWNLOAD_RETRIES = 2
MAX_DOWNLOAD_ATTEMPTS = 1 + MAX_DOWNLOAD_RETRIES
PRICE_CACHE_TRANSACTION_JOURNAL = "replay_price_cache_transaction.json"
PRICE_CACHE_TRANSACTION_SCHEMA = "run287-price-cache-transaction-v1"
REPLAY_PRICE_CACHE_MANIFEST = "replay_price_cache_manifest.json"
# The universe lane (every candidate-universe ticker plus benchmark, sector and
# macro ETFs) writes its own manifest so the target-book manifest, its
# common_coverage_end and its readiness consumers keep their exact meaning.
UNIVERSE_PRICE_CACHE_MANIFEST = "universe_price_cache_manifest.json"
PRICE_CACHE_MANIFEST_NAMES = (
    REPLAY_PRICE_CACHE_MANIFEST,
    UNIVERSE_PRICE_CACHE_MANIFEST,
)
# Incremental downloads re-fetch the last N sessions and compare them with the
# cached bars. A relative difference above this tolerance in Close or Adj Close
# means the provider re-based the history (split, dividend, late correction),
# so the cached history is replaced by a full provider history instead of
# being stitched to bars on a different scale.
ADJUSTMENT_BREAK_REL_TOL = 1e-6

DownloadFn = Callable[
    [list[str], str, str],
    tuple[dict[str, pd.DataFrame], dict[str, Any]],
]

# Floor the auto-derived cache start so it always covers the official backtest
# start with warmup. Without this the cache started ~2019-06-14 (min_dt-14d) and
# the engine's first monthly fill snapped to 2019-07-01, yielding a 6.965y
# broker-ledger window < the 7.0y acceptance gate. Anchoring to
# OFFICIAL_BACKTEST_START_DATE - 25d lands the first month-end rebalance on
# 2019-05-31 -> fill 2019-06-03 -> ~7.04y (inside the [7.0, 7.05] band that also
# keeps the pit-universe-label gate moot). Guarded import + literal fallback so
# this tool never hard-fails on the heavy config import.
try:
    from r1000_config import OFFICIAL_BACKTEST_START_DATE as _OFFICIAL_BACKTEST_START_DATE
except Exception:  # pragma: no cover - config import is best-effort here
    _OFFICIAL_BACKTEST_START_DATE = "2019-06-03"
OFFICIAL_START_WARMUP_DAYS = 25


def repo_path(path_like: str | Path) -> Path:
    path = Path(path_like)
    return path if path.is_absolute() else REPO_ROOT / path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception:
        return pd.DataFrame()


def normalize_ticker(value: Any) -> str:
    ticker = str(value or "").upper().strip()
    if not ticker or ticker in CASH_TICKERS or ticker == "NAN":
        return ""
    return ticker


def yfinance_symbol(ticker: str) -> str:
    # Yahoo uses dashes for class-share tickers such as BRK.B.
    return str(ticker).replace(".", "-")


def collect_book_tickers(paths: list[Path]) -> tuple[set[str], pd.Timestamp | None, pd.Timestamp | None]:
    tickers: set[str] = set()
    min_dt: pd.Timestamp | None = None
    max_dt: pd.Timestamp | None = None
    for path in paths:
        frame = read_csv(path)
        if frame.empty or "ticker" not in frame.columns:
            continue
        for ticker in frame["ticker"].map(normalize_ticker):
            if ticker:
                tickers.add(ticker)
        if "rebalance_date" in frame.columns:
            dates = pd.to_datetime(frame["rebalance_date"], errors="coerce").dropna()
            if not dates.empty:
                cur_min = pd.Timestamp(dates.min()).normalize()
                cur_max = pd.Timestamp(dates.max()).normalize()
                min_dt = cur_min if min_dt is None else min(min_dt, cur_min)
                max_dt = cur_max if max_dt is None else max(max_dt, cur_max)
    return tickers, min_dt, max_dt


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        out = float(value)
        if math.isfinite(out):
            return out
    except (TypeError, ValueError):
        pass
    return default


def collect_scored_tickers(path: Path, max_scored: int) -> set[str]:
    frame = read_csv(path)
    if frame.empty or "ticker" not in frame.columns or max_scored <= 0:
        return set()
    d = frame.copy()
    score_cols = [
        col
        for col in [
            "score",
            "raw_score",
            "portfolio_monster_early_score",
            "rs_acceleration_score",
            "h6_dynamic_leader_score",
            "relative_strength_composite",
            "dollar_volume_20d",
        ]
        if col in d.columns
    ]
    if score_cols:
        rank_score = pd.Series(0.0, index=d.index)
        for col in score_cols:
            series = pd.to_numeric(d[col], errors="coerce")
            if series.notna().any():
                rank_score = rank_score + series.rank(pct=True).fillna(0.0)
        d["_rank_score"] = rank_score
        d = d.sort_values("_rank_score", ascending=False)
    out: set[str] = set()
    for ticker in d["ticker"].map(normalize_ticker).head(max_scored):
        if ticker:
            out.add(ticker)
    return out


def collect_universe_file_tickers(paths: list[Path]) -> set[str]:
    """Every ticker of each CSV/parquet file (ticker or symbol column)."""

    out: set[str] = set()
    for path in paths:
        if not path.is_file():
            continue
        if path.suffix.lower() == ".parquet":
            try:
                frame = pd.read_parquet(path)
            except Exception:
                continue
        else:
            frame = read_csv(path)
        if frame.empty:
            continue
        columns = {str(col).strip().lower(): col for col in frame.columns}
        column = columns.get("ticker", columns.get("symbol"))
        if column is None:
            continue
        for ticker in frame[column].map(normalize_ticker):
            if ticker:
                out.add(ticker)
    return out


def parse_required_tickers(values: list[str] | str | None) -> set[str]:
    if not values:
        return set()
    if isinstance(values, str):
        raw_values = [values]
    else:
        raw_values = values
    out: set[str] = set()
    for value in raw_values:
        for token in str(value or "").replace(";", ",").split(","):
            ticker = normalize_ticker(token)
            if ticker:
                out.add(ticker)
    return out


def existing_cache_count(output_dir: Path, tickers: set[str]) -> int:
    return sum(1 for ticker in tickers if (output_dir / px_cache_name(ticker)).exists())


def naive_datetime_index(values: Any) -> pd.DatetimeIndex:
    """Preserve each timestamp's wall-clock date while removing its timezone."""

    normalized: list[pd.Timestamp] = []
    for value in values:
        try:
            timestamp = pd.Timestamp(value)
        except (TypeError, ValueError, OverflowError):
            timestamp = pd.NaT
        if pd.isna(timestamp):
            normalized.append(pd.NaT)
            continue
        if timestamp.tzinfo is not None:
            timestamp = timestamp.tz_localize(None)
        normalized.append(timestamp)
    return pd.DatetimeIndex(normalized)


def naive_normalized_timestamp(value: Any, *, field: str) -> pd.Timestamp:
    timestamp = naive_datetime_index([value])[0]
    if pd.isna(timestamp):
        raise ValueError(f"{field}_invalid")
    return pd.Timestamp(timestamp).normalize()


def cached_max_date(output_dir: Path, ticker: str) -> pd.Timestamp | None:
    path = output_dir / px_cache_name(ticker)
    if not path.exists():
        return None
    try:
        frame = pd.read_parquet(path)
    except Exception:
        return None
    if frame.empty:
        return None
    idx = naive_datetime_index(frame.index).dropna()
    if idx.empty:
        return None
    return pd.Timestamp(idx.max()).normalize()


def market_observation_values(raw: pd.Series, *, allow_zero: bool = False) -> pd.Series:
    """Keep finite values from supported market data types at their original index."""
    if any(check(raw) for check in (
        pd.api.types.is_bool_dtype,
        pd.api.types.is_datetime64_any_dtype,
        pd.api.types.is_timedelta64_dtype,
        pd.api.types.is_complex_dtype,
    )):
        return pd.Series(index=raw.index, dtype=float)
    numeric_type = raw.map(lambda value: (
        isinstance(value, str) or pd.api.types.is_number(value)
    ) and not (
        pd.api.types.is_bool(value)
        or pd.api.types.is_timedelta64_dtype(type(value))
        or pd.api.types.is_complex_dtype(type(value))
    ))
    values = pd.to_numeric(raw.where(numeric_type), errors="coerce").astype(float)
    valid = values.map(math.isfinite) & (values >= 0.0 if allow_zero else values > 0.0)
    return values.where(valid)


def has_valid_exact_close(
    frame: pd.DataFrame,
    required_date: pd.Timestamp,
) -> bool:
    if frame is None or frame.empty:
        return False
    dates = naive_datetime_index(frame.index)
    required = pd.Timestamp(required_date)
    if required.tzinfo is not None:
        required = required.tz_localize(None)
    required = required.normalize()
    mask = dates.normalize() == required
    if int(mask.sum()) != 1 or "Close" not in frame.columns:
        return False
    columns = ("Close", "Adj Close") if "Adj Close" in frame.columns else ("Close",)
    for column in columns:
        observed = frame.loc[mask, column]
        if not isinstance(observed, pd.Series) or market_observation_values(observed).isna().any():
            return False
    return True


def cached_date_range(output_dir: Path, tickers: set[str]) -> tuple[pd.Timestamp | None, pd.Timestamp | None, int]:
    dates: list[pd.Timestamp] = []
    for ticker in sorted(tickers):
        path = output_dir / px_cache_name(ticker)
        if not path.exists():
            continue
        try:
            frame = pd.read_parquet(path)
        except Exception:
            continue
        if frame.empty:
            continue
        idx = naive_datetime_index(frame.index).dropna()
        if idx.empty:
            continue
        dates.append(pd.Timestamp(idx.min()).normalize())
        dates.append(pd.Timestamp(idx.max()).normalize())
    if not dates:
        return None, None, 0
    return min(dates), max(dates), len(dates) // 2


def common_cached_end(
    output_dir: Path,
    tickers: set[str],
) -> pd.Timestamp | None:
    if not tickers:
        return None
    dates = [cached_max_date(output_dir, ticker) for ticker in sorted(tickers)]
    if any(value is None for value in dates):
        return None
    return min(value for value in dates if value is not None)


def stale_cache_tickers(
    output_dir: Path,
    tickers: set[str],
    *,
    today: pd.Timestamp,
    refresh_stale_days: int,
) -> list[str]:
    if refresh_stale_days < 0:
        return []
    stale: list[str] = []
    for ticker in sorted(tickers):
        path = output_dir / px_cache_name(ticker)
        if not path.exists():
            continue
        max_dt = cached_max_date(output_dir, ticker)
        if max_dt is None:
            stale.append(ticker)
            continue
        if (today - max_dt).days > int(refresh_stale_days):
            stale.append(ticker)
    return stale


def cache_tickers_behind_date(
    output_dir: Path,
    tickers: set[str],
    required_through_date: pd.Timestamp | None,
) -> list[str]:
    if required_through_date is None:
        return []
    behind: list[str] = []
    for ticker in sorted(tickers):
        path = output_dir / px_cache_name(ticker)
        try:
            frame = pd.read_parquet(path)
        except Exception:
            frame = pd.DataFrame()
        if not has_valid_exact_close(frame, required_through_date):
            behind.append(ticker)
    return behind


def normalize_download_frame(
    data: pd.DataFrame, ticker: str, symbol: str, *, paper_split_basis: bool = False
) -> pd.DataFrame:
    if data.empty:
        return pd.DataFrame()
    frame = data.copy()
    if isinstance(frame.columns, pd.MultiIndex):
        if ticker in frame.columns.get_level_values(0):
            frame = frame[ticker].copy()
        elif symbol in frame.columns.get_level_values(0):
            frame = frame[symbol].copy()
        elif ticker in frame.columns.get_level_values(-1):
            frame = frame.xs(ticker, axis=1, level=-1).copy()
        elif symbol in frame.columns.get_level_values(-1):
            frame = frame.xs(symbol, axis=1, level=-1).copy()
        else:
            return pd.DataFrame()
    columns = ["Open", "High", "Low", "Close", "Adj Close", "Volume"]
    if paper_split_basis:
        columns.append(SPLIT_COLUMN)
    keep = [col for col in columns if col in frame.columns]
    if "Close" not in keep and "Adj Close" not in keep:
        return pd.DataFrame()
    out = frame[keep].copy()
    if paper_split_basis:
        # Preserve only populated rows before validation. Timestamp(YYYYMMDD)
        # silently treats integers as nanoseconds since 1970, moving actions
        # outside the capture horizon. Never infer missing calendar fields.
        out = out.dropna(how="all")
        if any(
            not isinstance(value, date)
            and not (isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value))
            for value in out.index
        ):
            return pd.DataFrame()
    out.index = naive_datetime_index(out.index)
    if paper_split_basis and out.index.hasnans:
        return pd.DataFrame()
    out = out[out.index.notna()].sort_index()
    if paper_split_basis:
        try:
            out = yahoo_as_traded_prices(out)
        except (TypeError, ValueError):
            return pd.DataFrame()
    return out.dropna(how="all")


def download_yfinance(
    tickers: list[str],
    start: str,
    end: str,
    *,
    paper_split_basis: bool = False,
) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    import yfinance as yf

    symbol_to_ticker = {yfinance_symbol(ticker): ticker for ticker in tickers}
    symbols = list(symbol_to_ticker.keys())
    try:
        data = yf.download(
            symbols if len(symbols) > 1 else symbols[0],
            start=start,
            end=end,
            auto_adjust=False,
            actions=paper_split_basis,
            group_by="ticker",
            threads=True,
            progress=False,
            timeout=30,
        )
        error = ""
    except Exception as exc:
        data = pd.DataFrame()
        error = f"{type(exc).__name__}:{exc}"
    frames = {
        ticker: normalize_download_frame(
            data, ticker, symbol, paper_split_basis=paper_split_basis
        )
        for symbol, ticker in symbol_to_ticker.items()
    }
    return frames, {
        "provider": "yfinance",
        "provider_version": str(getattr(yf, "__version__", "")),
        "ticker_count": len(tickers),
        "start": start,
        "end_exclusive": end,
        "error": error,
    }


def run_download_batches(
    tickers: list[str],
    *,
    start: str,
    end: str,
    batch_size: int,
    attempt: int,
    download_fn: DownloadFn,
) -> tuple[dict[str, pd.DataFrame], list[dict[str, Any]]]:
    frames: dict[str, pd.DataFrame] = {}
    audits: list[dict[str, Any]] = []
    size = max(int(batch_size), 1)
    for offset in range(0, len(tickers), size):
        batch = tickers[offset : offset + size]
        try:
            downloaded, audit = download_fn(batch, start, end)
        except Exception as exc:
            downloaded = {}
            audit = {
                "provider": "download_fn",
                "error": f"{type(exc).__name__}:{exc}",
            }
        frames.update(downloaded)
        audits.append(
            {
                **audit,
                "attempt": int(attempt),
                "batch_index": offset // size + 1,
                "requested_tickers": list(batch),
            }
        )
    return frames, audits


def normalized_frame_for_required_date(
    frame: pd.DataFrame,
    required_through_date: pd.Timestamp | None,
) -> tuple[pd.DataFrame, str, str]:
    if frame is None or frame.empty:
        return pd.DataFrame(), "", "empty_download"
    normalized = frame.copy()
    normalized.index = naive_datetime_index(normalized.index)
    normalized = normalized.loc[normalized.index.notna()].sort_index()
    normalized = normalized.loc[~normalized.index.duplicated(keep="last")]
    if normalized.empty:
        return pd.DataFrame(), "", "invalid_download_index"
    latest = pd.Timestamp(normalized.index.max()).normalize()
    if required_through_date is None:
        return normalized, latest.date().isoformat(), ""
    normalized = normalized.loc[
        normalized.index.normalize() <= required_through_date
    ].copy()
    if normalized.empty:
        return (
            pd.DataFrame(),
            latest.date().isoformat(),
            "required_date_before_provider_start",
        )
    dates = pd.DatetimeIndex(normalized.index).normalize()
    if required_through_date not in dates:
        return (
            pd.DataFrame(),
            latest.date().isoformat(),
            "missing_exact_required_date",
        )
    if not has_valid_exact_close(normalized, required_through_date):
        return (
            pd.DataFrame(),
            latest.date().isoformat(),
            "invalid_exact_required_close",
        )
    return normalized, latest.date().isoformat(), ""


def normalize_price_history(frame: pd.DataFrame) -> pd.DataFrame:
    if frame is None or frame.empty:
        return pd.DataFrame()
    normalized = frame.copy()
    normalized.index = naive_datetime_index(normalized.index)
    normalized = normalized.loc[normalized.index.notna()].sort_index()
    normalized = normalized.loc[~normalized.index.duplicated(keep="last")]
    if isinstance(normalized.columns, pd.MultiIndex):
        normalized.columns = normalized.columns.get_level_values(0)
    return normalized


def merge_price_history(
    existing: pd.DataFrame,
    provider: pd.DataFrame,
) -> pd.DataFrame:
    """Fill cache gaps from the provider without revising accepted history."""

    provider_normalized = normalize_price_history(provider)
    if provider_normalized.empty:
        raise ValueError("provider_price_history_empty")
    existing_normalized = normalize_price_history(existing)
    columns = list(existing_normalized.columns)
    columns.extend(
        column for column in provider_normalized.columns if column not in columns
    )
    existing_for_merge = existing_normalized.reindex(columns=columns).copy()
    provider_for_merge = provider_normalized.reindex(columns=columns).copy()

    for frame in (existing_for_merge, provider_for_merge):
        for column in ("Close", "Adj Close"):
            if column in frame.columns:
                frame[column] = market_observation_values(frame[column])
    has_both_closes = {"Close", "Adj Close"}.issubset(columns)
    if has_both_closes:
        provider_for_merge["Adj Close"] = provider_for_merge["Adj Close"].combine_first(
            provider_for_merge["Close"]
        )
    merged = existing_for_merge.combine_first(provider_for_merge)
    if has_both_closes:
        merged["Adj Close"] = merged["Adj Close"].combine_first(merged["Close"])
    merged = merged.sort_index().reindex(columns=columns)
    merged.index.name = (
        existing_normalized.index.name
        or provider_normalized.index.name
    )
    return merged


def write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    if temporary.parent.resolve() != path.parent.resolve():
        raise ValueError("json_stage_outside_output_dir")
    if temporary.exists():
        raise FileExistsError("json_stage_path_exists")
    try:
        temporary.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def price_cache_transaction_journal(output_dir: Path) -> Path:
    return output_dir / PRICE_CACHE_TRANSACTION_JOURNAL


def transaction_record_path(output_dir: Path, name: Any) -> Path:
    token = str(name or "")
    relative = Path(token)
    if (
        not token
        or relative.is_absolute()
        or relative.name != token
        or len(relative.parts) != 1
    ):
        raise ValueError("price_cache_transaction_path_invalid")
    path = output_dir / relative
    if path.parent.resolve() != output_dir.resolve():
        raise ValueError("price_cache_transaction_path_outside_output_dir")
    return path


def transaction_payload(transaction: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": PRICE_CACHE_TRANSACTION_SCHEMA,
        "transaction_id": transaction["transaction_id"],
        "phase": transaction["phase"],
        "records": transaction["records"],
    }


def validate_price_cache_transaction(
    transaction: dict[str, Any],
) -> None:
    output_dir = transaction.get("output_dir")
    if not isinstance(output_dir, Path):
        raise ValueError("price_cache_transaction_output_dir_invalid")
    transaction_id = str(transaction.get("transaction_id") or "")
    if re.fullmatch(r"[0-9a-f]{32}", transaction_id) is None:
        raise ValueError("price_cache_transaction_id_invalid")
    if transaction.get("phase") not in {"prepared", "committed"}:
        raise ValueError("price_cache_transaction_phase_invalid")
    records = transaction.get("records")
    if (
        not isinstance(records, list)
        or not records
        or len(records) > 5_000
    ):
        raise ValueError("price_cache_transaction_records_invalid")
    expected_keys = {
        "kind",
        "destination",
        "temporary",
        "backup",
        "had_destination",
        "original_sha256",
        "original_bytes",
        "staged_sha256",
        "staged_bytes",
    }
    used_paths: set[str] = set()
    manifest_count = 0
    for index, record in enumerate(records):
        if not isinstance(record, dict) or set(record) != expected_keys:
            raise ValueError("price_cache_transaction_record_invalid")
        kind = record["kind"]
        destination_name = str(record["destination"])
        if kind == "price_parquet":
            if re.fullmatch(r"[0-9a-f]{16}\.parquet", destination_name) is None:
                raise ValueError(
                    "price_cache_transaction_price_destination_invalid"
                )
        elif kind == "manifest_json":
            manifest_count += 1
            if (
                destination_name not in PRICE_CACHE_MANIFEST_NAMES
                or index != len(records) - 1
            ):
                raise ValueError(
                    "price_cache_transaction_manifest_destination_invalid"
                )
        else:
            raise ValueError("price_cache_transaction_kind_invalid")
        expected_temporary = (
            f".{destination_name}.{transaction_id}.{index}.tmp"
        )
        expected_backup = (
            f".{destination_name}.{transaction_id}.{index}.bak"
        )
        if (
            record["temporary"] != expected_temporary
            or record["backup"] != expected_backup
        ):
            raise ValueError("price_cache_transaction_stage_name_invalid")
        for field in ("destination", "temporary", "backup"):
            path = transaction_record_path(output_dir, record[field])
            if path.name in used_paths:
                raise ValueError("price_cache_transaction_path_duplicate")
            used_paths.add(path.name)
        if not isinstance(record["had_destination"], bool):
            raise ValueError(
                "price_cache_transaction_had_destination_invalid"
            )
        original_sha256 = str(record["original_sha256"])
        original_bytes = record["original_bytes"]
        if record["had_destination"]:
            if (
                re.fullmatch(r"[0-9a-f]{64}", original_sha256) is None
                or not isinstance(original_bytes, int)
                or isinstance(original_bytes, bool)
                or original_bytes < 0
            ):
                raise ValueError(
                    "price_cache_transaction_original_identity_invalid"
                )
        elif original_sha256 != "" or original_bytes != 0:
            raise ValueError(
                "price_cache_transaction_absent_original_invalid"
            )
        if (
            re.fullmatch(r"[0-9a-f]{64}", str(record["staged_sha256"]))
            is None
            or not isinstance(record["staged_bytes"], int)
            or isinstance(record["staged_bytes"], bool)
            or record["staged_bytes"] <= 0
        ):
            raise ValueError(
                "price_cache_transaction_staged_identity_invalid"
            )
    if manifest_count > 1:
        raise ValueError("price_cache_transaction_manifest_count_invalid")


def persist_price_cache_transaction(transaction: dict[str, Any]) -> None:
    validate_price_cache_transaction(transaction)
    write_json_atomic(
        price_cache_transaction_journal(transaction["output_dir"]),
        transaction_payload(transaction),
    )


def new_transaction_record(
    output_dir: Path,
    destination: Path,
    *,
    transaction_id: str,
    index: int,
    kind: str,
) -> dict[str, Any]:
    if destination.parent.resolve() != output_dir.resolve():
        raise ValueError("price_cache_destination_outside_output_dir")
    suffix = f"{transaction_id}.{index}"
    temporary = destination.with_name(f".{destination.name}.{suffix}.tmp")
    backup = destination.with_name(f".{destination.name}.{suffix}.bak")
    for path in (temporary, backup):
        if path.parent.resolve() != output_dir.resolve():
            raise ValueError("price_cache_stage_outside_output_dir")
        if path.exists():
            raise FileExistsError("price_cache_stage_path_exists")
    if destination.exists() and not destination.is_file():
        raise ValueError("price_cache_destination_not_file")
    had_destination = destination.is_file()
    return {
        "kind": kind,
        "destination": destination.name,
        "temporary": temporary.name,
        "backup": backup.name,
        "had_destination": had_destination,
        "original_sha256": (
            sha256_file(destination)
            if had_destination
            else ""
        ),
        "original_bytes": (
            destination.stat().st_size
            if had_destination
            else 0
        ),
        "staged_sha256": "",
        "staged_bytes": 0,
    }


def require_file_identity(
    path: Path,
    *,
    expected_sha256: str,
    expected_bytes: int,
    label: str,
) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"{label}_missing:{path.name}")
    if (
        path.stat().st_size != expected_bytes
        or sha256_file(path) != expected_sha256
    ):
        raise ValueError(f"{label}_identity_mismatch:{path.name}")


def validate_transaction_install_state(
    transaction: dict[str, Any],
    records: list[dict[str, Any]],
) -> None:
    validate_price_cache_transaction(transaction)
    output_dir = transaction["output_dir"]
    record_ids = {id(record) for record in transaction["records"]}
    if any(id(record) not in record_ids for record in records):
        raise ValueError("price_cache_install_record_not_registered")
    for record in records:
        destination = transaction_record_path(
            output_dir,
            record["destination"],
        )
        temporary = transaction_record_path(
            output_dir,
            record["temporary"],
        )
        backup = transaction_record_path(output_dir, record["backup"])
        require_file_identity(
            temporary,
            expected_sha256=record["staged_sha256"],
            expected_bytes=record["staged_bytes"],
            label="price_cache_staged_file",
        )
        if backup.exists():
            raise ValueError(
                f"price_cache_backup_exists_before_install:{backup.name}"
            )
        if record["had_destination"]:
            require_file_identity(
                destination,
                expected_sha256=record["original_sha256"],
                expected_bytes=record["original_bytes"],
                label="price_cache_original",
            )
        elif destination.exists():
            raise ValueError(
                f"price_cache_new_destination_exists:{destination.name}"
            )


def install_price_cache_transaction(
    transaction: dict[str, Any],
    records: list[dict[str, Any]] | None = None,
    *,
    replace_fn: Callable[[str | Path, str | Path], Any] | None = None,
) -> None:
    output_dir = transaction["output_dir"]
    replacer = replace_fn or os.replace
    selected_records = (
        records if records is not None else transaction["records"]
    )
    validate_transaction_install_state(transaction, selected_records)
    for record in selected_records:
        destination = transaction_record_path(
            output_dir,
            record["destination"],
        )
        temporary = transaction_record_path(
            output_dir,
            record["temporary"],
        )
        backup = transaction_record_path(output_dir, record["backup"])
        if record["had_destination"]:
            replacer(destination, backup)
        replacer(temporary, destination)


def validate_transaction_rollback_state(
    transaction: dict[str, Any],
) -> None:
    validate_price_cache_transaction(transaction)
    output_dir = transaction["output_dir"]
    for record in transaction["records"]:
        destination = transaction_record_path(
            output_dir,
            record["destination"],
        )
        temporary = transaction_record_path(
            output_dir,
            record["temporary"],
        )
        backup = transaction_record_path(output_dir, record["backup"])
        if temporary.exists():
            require_file_identity(
                temporary,
                expected_sha256=record["staged_sha256"],
                expected_bytes=record["staged_bytes"],
                label="price_cache_staged_file",
            )
        if record["had_destination"]:
            if backup.exists():
                require_file_identity(
                    backup,
                    expected_sha256=record["original_sha256"],
                    expected_bytes=record["original_bytes"],
                    label="price_cache_backup",
                )
                if destination.exists():
                    require_file_identity(
                        destination,
                        expected_sha256=record["staged_sha256"],
                        expected_bytes=record["staged_bytes"],
                        label="price_cache_installed_file",
                    )
            else:
                require_file_identity(
                    destination,
                    expected_sha256=record["original_sha256"],
                    expected_bytes=record["original_bytes"],
                    label="price_cache_untouched_original",
                )
        else:
            if backup.exists():
                raise ValueError(
                    f"unexpected_price_cache_backup:{backup.name}"
                )
            if destination.exists():
                require_file_identity(
                    destination,
                    expected_sha256=record["staged_sha256"],
                    expected_bytes=record["staged_bytes"],
                    label="price_cache_installed_new_file",
                )


def rollback_price_cache_transaction(
    transaction: dict[str, Any],
    *,
    replace_fn: Callable[[str | Path, str | Path], Any] | None = None,
) -> None:
    validate_transaction_rollback_state(transaction)
    output_dir = transaction["output_dir"]
    replacer = replace_fn or os.replace
    rollback_errors: list[str] = []
    for record in reversed(transaction["records"]):
        destination = transaction_record_path(
            output_dir,
            record["destination"],
        )
        temporary = transaction_record_path(
            output_dir,
            record["temporary"],
        )
        backup = transaction_record_path(output_dir, record["backup"])
        try:
            if record["had_destination"]:
                if backup.is_file():
                    destination.unlink(missing_ok=True)
                    replacer(backup, destination)
                elif not destination.is_file():
                    raise FileNotFoundError(
                        f"price_cache_original_and_backup_missing:{destination.name}"
                    )
            else:
                destination.unlink(missing_ok=True)
                if backup.exists():
                    raise ValueError(
                        f"unexpected_price_cache_backup:{backup.name}"
                    )
            temporary.unlink(missing_ok=True)
        except Exception as exc:
            rollback_errors.append(
                f"{destination.name}:{type(exc).__name__}:{exc}"
            )
    if rollback_errors:
        raise RuntimeError(
            "price_cache_atomic_rollback_failed:"
            + ",".join(rollback_errors)
        )
    price_cache_transaction_journal(output_dir).unlink(missing_ok=True)


def verify_price_cache_manifest(
    output_dir: Path,
    manifest_payload: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Read-only replay of the existing manifest/file integrity contract.

    Exact-session checks remain conditional on the manifest's explicit date.
    This verifies bytes, not source rights, historical PIT or operating scope.
    """
    if not isinstance(manifest_payload, dict):
        raise ValueError("price_cache_manifest_contract_invalid")
    if (
        manifest_payload.get("schema_version")
        != "run287-replay-price-cache-manifest-v2"
        or manifest_payload.get("status")
        not in {"already_cached", "completed"}
    ):
        raise ValueError("price_cache_manifest_contract_invalid")
    required_session = str(
        manifest_payload.get("refresh_through_date") or ""
    )
    if required_session and (
        manifest_payload.get("refresh_through_exact_coverage") is not True
        or manifest_payload.get("refresh_through_missing_tickers") != []
        or manifest_payload.get("refresh_through_exact_ticker_count")
        != manifest_payload.get("refresh_through_ticker_count")
    ):
        raise ValueError("price_cache_manifest_exact_coverage_invalid")
    cache_files = manifest_payload.get("cache_files")
    if not isinstance(cache_files, dict):
        raise ValueError("price_cache_manifest_cache_files_invalid")
    manifest_files: dict[str, dict[str, Any]] = {}
    for ticker, entry in cache_files.items():
        if not isinstance(entry, dict):
            raise ValueError("price_cache_manifest_cache_entry_invalid")
        normalized_ticker = normalize_ticker(ticker)
        filename = str(entry.get("file") or "")
        sha256 = str(entry.get("sha256") or "")
        size = entry.get("bytes")
        if (
            re.fullmatch(r"[0-9a-f]{16}\.parquet", filename) is None
            or not normalized_ticker
            or normalized_ticker != str(ticker)
            or filename != px_cache_name(normalized_ticker)
            or filename in manifest_files
            or re.fullmatch(r"[0-9a-f]{64}", sha256) is None
            or not isinstance(size, int)
            or isinstance(size, bool)
            or size <= 0
        ):
            raise ValueError("price_cache_manifest_cache_entry_invalid")
        require_file_identity(
            transaction_record_path(output_dir, filename),
            expected_sha256=sha256,
            expected_bytes=size,
            label="price_cache_manifest_bound_file",
        )
        manifest_files[filename] = entry
    if required_session:
        expected_count = len(cache_files)
        if (
            expected_count <= 0
            or manifest_payload.get("ticker_count") != expected_count
            or manifest_payload.get("refresh_through_ticker_count")
            != expected_count
            or manifest_payload.get("refresh_through_exact_ticker_count")
            != expected_count
        ):
            raise ValueError(
                "price_cache_manifest_exact_count_parity_invalid"
            )
        required_date = naive_normalized_timestamp(
            required_session,
            field="manifest_refresh_through_date",
        )
        for ticker, entry in cache_files.items():
            path = transaction_record_path(output_dir, entry["file"])
            try:
                frame = pd.read_parquet(path)
            except Exception as exc:
                raise ValueError(
                    f"price_cache_manifest_exact_file_unreadable:{ticker}"
                ) from exc
            if not has_valid_exact_close(frame, required_date):
                raise ValueError(
                    f"price_cache_manifest_exact_close_missing:{ticker}"
                )
    return manifest_files


def verify_installed_price_cache_transaction(
    transaction: dict[str, Any],
) -> None:
    validate_price_cache_transaction(transaction)
    output_dir = transaction["output_dir"]
    manifest_payload: dict[str, Any] | None = None
    price_records: list[dict[str, Any]] = []
    for record in transaction["records"]:
        destination = transaction_record_path(
            output_dir,
            record["destination"],
        )
        require_file_identity(
            destination,
            expected_sha256=record["staged_sha256"],
            expected_bytes=record["staged_bytes"],
            label="price_cache_committed_file",
        )
        if record["kind"] == "manifest_json":
            try:
                manifest_payload = json.loads(
                    destination.read_text(encoding="utf-8")
                )
            except Exception as exc:
                raise ValueError(
                    "price_cache_committed_manifest_unreadable"
                ) from exc
        else:
            price_records.append(record)
    if manifest_payload is None:
        return
    manifest_files = verify_price_cache_manifest(output_dir, manifest_payload)
    for record in price_records:
        entry = manifest_files.get(record["destination"])
        if (
            entry is None
            or entry["sha256"] != record["staged_sha256"]
            or entry["bytes"] != record["staged_bytes"]
        ):
            raise ValueError(
                "price_cache_manifest_transaction_parity_invalid"
            )


def finalize_price_cache_transaction(
    transaction: dict[str, Any],
) -> None:
    verify_installed_price_cache_transaction(transaction)
    output_dir = transaction["output_dir"]
    for record in transaction["records"]:
        transaction_record_path(
            output_dir,
            record["temporary"],
        ).unlink(missing_ok=True)
        transaction_record_path(
            output_dir,
            record["backup"],
        ).unlink(missing_ok=True)
    price_cache_transaction_journal(output_dir).unlink(missing_ok=True)


def mark_price_cache_transaction_committed(
    transaction: dict[str, Any],
) -> None:
    verify_installed_price_cache_transaction(transaction)
    candidate = {**transaction, "phase": "committed"}
    persist_price_cache_transaction(candidate)
    transaction["phase"] = "committed"


def settle_price_cache_transaction(
    transaction: dict[str, Any],
    *,
    replace_fn: Callable[[str | Path, str | Path], Any] | None = None,
) -> None:
    if transaction["phase"] == "committed":
        finalize_price_cache_transaction(transaction)
    else:
        rollback_price_cache_transaction(
            transaction,
            replace_fn=replace_fn,
        )


def recover_price_cache_transaction(output_dir: Path) -> str:
    journal = price_cache_transaction_journal(output_dir)
    if not journal.is_file():
        return "none"
    try:
        payload = json.loads(journal.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError("price_cache_transaction_journal_unreadable") from exc
    if payload.get("schema_version") != PRICE_CACHE_TRANSACTION_SCHEMA:
        raise ValueError("price_cache_transaction_schema_invalid")
    phase = str(payload.get("phase") or "")
    if phase not in {"prepared", "committed"}:
        raise ValueError("price_cache_transaction_phase_invalid")
    records = payload.get("records")
    if not isinstance(records, list) or not records:
        raise ValueError("price_cache_transaction_records_invalid")
    transaction = {
        "output_dir": output_dir,
        "transaction_id": str(payload.get("transaction_id") or ""),
        "phase": phase,
        "records": records,
    }
    if not transaction["transaction_id"]:
        raise ValueError("price_cache_transaction_id_missing")
    validate_price_cache_transaction(transaction)
    if phase == "committed":
        finalize_price_cache_transaction(transaction)
        return "finalized_committed"
    rollback_price_cache_transaction(transaction)
    return "rolled_back_prepared"


def begin_price_cache_transaction(
    frames: dict[str, pd.DataFrame],
    output_dir: Path,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    recover_price_cache_transaction(output_dir)
    transaction = {
        "output_dir": output_dir,
        "transaction_id": uuid.uuid4().hex,
        "phase": "prepared",
        "records": [],
    }
    try:
        for index, ticker in enumerate(sorted(frames)):
            destination = output_dir / px_cache_name(ticker)
            record = new_transaction_record(
                output_dir,
                destination,
                transaction_id=transaction["transaction_id"],
                index=index,
                kind="price_parquet",
            )
            transaction["records"].append(record)
            temporary = transaction_record_path(
                output_dir,
                record["temporary"],
            )
            frames[ticker].to_parquet(temporary)
            verified = pd.read_parquet(temporary)
            if verified.empty:
                raise ValueError(f"price_cache_stage_empty:{ticker}")
            record["staged_sha256"] = sha256_file(temporary)
            record["staged_bytes"] = temporary.stat().st_size
        if not transaction["records"]:
            raise ValueError("price_cache_transaction_empty")
        persist_price_cache_transaction(transaction)
        return transaction
    except BaseException:
        for record in transaction["records"]:
            transaction_record_path(
                output_dir,
                record["temporary"],
            ).unlink(missing_ok=True)
            transaction_record_path(
                output_dir,
                record["backup"],
            ).unlink(missing_ok=True)
        price_cache_transaction_journal(output_dir).unlink(missing_ok=True)
        raise


def publish_price_cache_manifest_transaction(
    transaction: dict[str, Any],
    manifest: Path,
    payload: dict[str, Any],
    *,
    replace_fn: Callable[[str | Path, str | Path], Any] | None = None,
) -> None:
    output_dir = transaction["output_dir"]
    record = new_transaction_record(
        output_dir,
        manifest,
        transaction_id=transaction["transaction_id"],
        index=len(transaction["records"]),
        kind="manifest_json",
    )
    temporary = transaction_record_path(output_dir, record["temporary"])
    try:
        temporary.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        json.loads(temporary.read_text(encoding="utf-8"))
        record["staged_sha256"] = sha256_file(temporary)
        record["staged_bytes"] = temporary.stat().st_size
        candidate = {
            **transaction,
            "records": [*transaction["records"], record],
        }
        persist_price_cache_transaction(candidate)
        transaction["records"].append(record)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    install_price_cache_transaction(
        transaction,
        [record],
        replace_fn=replace_fn,
    )
    mark_price_cache_transaction_committed(transaction)
    finalize_price_cache_transaction(transaction)


def write_price_frames_atomically(
    frames: dict[str, pd.DataFrame],
    output_dir: Path,
    *,
    replace_fn: Callable[[str | Path, str | Path], Any] | None = None,
) -> None:
    """Journal, install, and recover a multi-parquet transaction."""

    transaction = begin_price_cache_transaction(frames, output_dir)
    try:
        install_price_cache_transaction(
            transaction,
            replace_fn=replace_fn,
        )
        mark_price_cache_transaction_committed(transaction)
        finalize_price_cache_transaction(transaction)
    except BaseException:
        settle_price_cache_transaction(
            transaction,
            replace_fn=replace_fn,
        )
        raise


def read_existing_price_frame(output_dir: Path, ticker: str) -> pd.DataFrame:
    path = output_dir / px_cache_name(ticker)
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_parquet(path)
    except Exception:
        # A validated provider frame can repair a cache file that cannot
        # contribute any accepted history. The transaction still backs up and
        # restores the original bytes on failure.
        return pd.DataFrame()


def fetch_provider_frames(
    tickers: list[str],
    start: str,
    end: str,
    batch_size: int,
    *,
    required_through_date: pd.Timestamp | None,
    downloader: DownloadFn,
) -> dict[str, Any]:
    """Fetch once plus at most two retries (single-ticker batches)."""

    pending = sorted(set(tickers))
    accepted: dict[str, pd.DataFrame] = {}
    observed_latest_dates: dict[str, str] = {}
    failure_reasons: dict[str, str] = {}
    audits: list[dict[str, Any]] = []
    attempts = 0
    for attempt in range(1, MAX_DOWNLOAD_ATTEMPTS + 1):
        if not pending:
            break
        attempts = attempt
        attempt_size = (
            max(int(batch_size), 1)
            if attempt == 1
            else 1
        )
        downloaded, batch_audits = run_download_batches(
            pending,
            start=start,
            end=end,
            batch_size=attempt_size,
            attempt=attempt,
            download_fn=downloader,
        )
        audits.extend(batch_audits)
        next_pending: list[str] = []
        for ticker in pending:
            frame, latest, reason = normalized_frame_for_required_date(
                downloaded.get(ticker, pd.DataFrame()),
                required_through_date,
            )
            if latest:
                prior_latest = observed_latest_dates.get(ticker, "")
                observed_latest_dates[ticker] = max(prior_latest, latest)
            if frame.empty:
                failure_reasons[ticker] = reason or "download_rejected"
                next_pending.append(ticker)
            else:
                accepted[ticker] = frame
                failure_reasons.pop(ticker, None)
        pending = next_pending
    return {
        "accepted": accepted,
        "pending": pending,
        "observed_latest_dates": observed_latest_dates,
        "failure_reasons": failure_reasons,
        "audits": audits,
        "attempts": attempts,
    }


def merge_provider_frames(
    accepted: dict[str, pd.DataFrame],
    existing_frames: dict[str, pd.DataFrame],
    *,
    required_through_date: pd.Timestamp | None,
) -> dict[str, pd.DataFrame]:
    merged_frames: dict[str, pd.DataFrame] = {}
    for ticker, provider in accepted.items():
        merged = merge_price_history(
            existing_frames.get(ticker, pd.DataFrame()),
            provider,
        )
        if (
            required_through_date is not None
            and not has_valid_exact_close(merged, required_through_date)
        ):
            raise ValueError(
                f"merged_exact_required_close_invalid:{ticker}"
            )
        merged_frames[ticker] = merged
    return merged_frames


def install_price_frames(
    merged_frames: dict[str, pd.DataFrame],
    output_dir: Path,
) -> dict[str, Any] | None:
    if not merged_frames:
        return None
    transaction = begin_price_cache_transaction(
        merged_frames,
        output_dir,
    )
    try:
        install_price_cache_transaction(transaction)
    except BaseException:
        settle_price_cache_transaction(transaction)
        raise
    return transaction


def download_prices(
    tickers: list[str],
    start: str,
    end: str,
    output_dir: Path,
    batch_size: int,
    *,
    required_through_date: pd.Timestamp | None = None,
    download_fn: DownloadFn | None = None,
) -> dict[str, Any]:
    """Fetch once plus at most two retries; never publish a stale session."""

    downloader = download_fn or download_yfinance
    fetched = fetch_provider_frames(
        tickers,
        start,
        end,
        batch_size,
        required_through_date=required_through_date,
        downloader=downloader,
    )
    accepted: dict[str, pd.DataFrame] = fetched["accepted"]
    pending: list[str] = fetched["pending"]
    failure_reasons: dict[str, str] = fetched["failure_reasons"]
    observed_latest_dates: dict[str, str] = fetched["observed_latest_dates"]
    attempts = int(fetched["attempts"])

    write_aborted = bool(required_through_date is not None and pending)
    if write_aborted:
        accepted = {}
    existing_frames = {
        ticker: read_existing_price_frame(output_dir, ticker)
        for ticker in accepted
    }
    transaction = install_price_frames(
        merge_provider_frames(
            accepted,
            existing_frames,
            required_through_date=required_through_date,
        ),
        output_dir,
    )
    return {
        "written": len(accepted),
        "written_tickers": sorted(accepted),
        "failed": pending[:50],
        "failed_count": len(pending),
        "download_attempt_count": attempts,
        "download_retry_count": max(0, attempts - 1),
        "download_batch_audits": fetched["audits"],
        "download_observed_latest_dates": {
            ticker: observed_latest_dates.get(ticker, "")
            for ticker in sorted(set(tickers))
        },
        "download_failure_reasons": {
            ticker: failure_reasons.get(ticker, "download_rejected")
            for ticker in pending
        },
        "required_through_write_aborted": write_aborted,
        "existing_cache_preserved_on_block": write_aborted,
        "_price_cache_transaction": transaction,
    }


def date_indexed_market_observations(
    frame: pd.DataFrame,
    column: str,
    *,
    allow_zero: bool = False,
) -> pd.Series:
    if frame is None or frame.empty or column not in frame.columns:
        return pd.Series(dtype=float)
    values = market_observation_values(frame[column], allow_zero=allow_zero)
    values.index = naive_datetime_index(frame.index).normalize()
    values = values.loc[values.index.notna()]
    values = values.loc[~values.index.duplicated(keep="last")]
    return values.dropna()


def date_indexed_positive_closes(
    frame: pd.DataFrame,
    column: str,
) -> pd.Series:
    return date_indexed_market_observations(frame, column)


def incomplete_price_basis(
    frame: pd.DataFrame,
    *,
    required_columns: set[str] | None = None,
) -> str:
    """Refuse raw/adjusted fallback within a declared price basis."""

    columns = {name for name in ("Close", "Adj Close") if name in frame.columns}
    required = columns | (required_columns or set())
    observed = {
        name: date_indexed_positive_closes(frame, name)
        for name in ("Close", "Adj Close")
    }
    # Coverage is advertised from dated rows, so a row with both closes
    # missing must not vanish from the denominator or advance manifest end.
    dates = naive_datetime_index(frame.index).dropna().normalize().unique()
    if dates.empty or not required:
        return "no_valid_price_observations"
    for name in ("Close", "Adj Close"):
        if name not in required:
            continue
        if name not in columns:
            return f"missing_price_basis:{name}"
        if not dates.difference(observed[name].index).empty:
            return f"incomplete_price_basis:{name}"
    return ""


def adjustment_break_reason(
    existing: pd.DataFrame,
    provider: pd.DataFrame,
    *,
    tolerance: float = ADJUSTMENT_BREAK_REL_TOL,
) -> str:
    """Empty when every overlapping cached close matches the provider.

    A split re-bases Close and Adj Close; a dividend re-bases Adj Close; a
    late provider correction changes one bar. In each case the cached
    history and the new bars would sit on different scales if stitched.
    """

    columns = {name for name in ("Close", "Adj Close") if name in existing.columns}
    provider_columns = {
        name for name in ("Close", "Adj Close") if name in provider.columns
    }
    if columns != provider_columns:
        return "price_basis_columns_changed"
    for label, frame in (("cached", existing), ("provider", provider)):
        reason = incomplete_price_basis(frame)
        if reason:
            return f"{label}_{reason}"
    compared = 0
    for column in ("Close", "Adj Close"):
        if column not in columns:
            continue
        cached = date_indexed_positive_closes(existing, column)
        fresh = date_indexed_positive_closes(provider, column)
        overlap = cached.index.intersection(fresh.index)
        if overlap.empty:
            return "no_overlap"
        compared += len(overlap)
        relative = (fresh.loc[overlap] / cached.loc[overlap] - 1.0).abs()
        broken = relative[relative > float(tolerance)]
        if not broken.empty:
            first = pd.Timestamp(broken.index.min()).date().isoformat()
            return f"overlap_mismatch:{column}:{first}"
    return "" if compared else "no_overlap"


def frame_date_bounds(
    frame: pd.DataFrame,
) -> tuple[pd.Timestamp | None, pd.Timestamp | None]:
    if frame is None or frame.empty:
        return None, None
    index = naive_datetime_index(frame.index).dropna()
    if index.empty:
        return None, None
    return (
        pd.Timestamp(index.min()).normalize(),
        pd.Timestamp(index.max()).normalize(),
    )


def download_prices_incremental(
    tickers: list[str],
    start: str,
    end: str,
    output_dir: Path,
    batch_size: int,
    *,
    overlap_sessions: int,
    check_history_start: set[str],
    required_through_date: pd.Timestamp | None = None,
    download_fn: DownloadFn | None = None,
) -> dict[str, Any]:
    """Refresh cached prices across the requested history and recent overlap.

    Request from ``start`` if a ticker has no usable cache or its cache needs
    an earlier history request. Otherwise fetch about ``overlap_sessions``
    business days before the latest cached bar or the required session,
    whichever comes first. When an overlapping bar differs from the cache
    (``adjustment_break_reason``), the ticker's whole history is fetched
    again and replaces the cache file. If that
    history is not available or does not reach back to the cached start,
    the cache file is left untouched and the ticker is reported as
    unresolved (fail closed: no stitched scales, no lost history).
    """

    downloader = download_fn or download_yfinance
    requested_start = naive_normalized_timestamp(start, field="start")
    existing_frames: dict[str, pd.DataFrame] = {}
    cached_bounds: dict[str, tuple[pd.Timestamp | None, pd.Timestamp | None]] = {}
    groups: dict[str, list[str]] = {}
    for ticker in sorted(set(tickers)):
        frame = read_existing_price_frame(output_dir, ticker)
        existing_frames[ticker] = frame
        cached_bounds[ticker] = frame_date_bounds(frame)
        first_cached, last_cached = cached_bounds[ticker]
        group_start = requested_start
        if (
            first_cached is not None and last_cached is not None
            and (ticker not in check_history_start or first_cached <= requested_start)
        ):
            overlap_end = min(last_cached, required_through_date) if required_through_date is not None else last_cached
            group_start = max(
                requested_start,
                (overlap_end - pd.offsets.BDay(int(overlap_sessions))).normalize(),
            )
        groups.setdefault(group_start.date().isoformat(), []).append(ticker)

    accepted: dict[str, pd.DataFrame] = {}
    accepted_request_starts: dict[str, str] = {}
    pending: list[str] = []
    failure_reasons: dict[str, str] = {}
    observed_latest_dates: dict[str, str] = {}
    audits: list[dict[str, Any]] = []
    attempts = 0
    group_summary: list[dict[str, Any]] = []

    def absorb(fetched: dict[str, Any], *, group_start: str, phase: str) -> None:
        nonlocal attempts
        attempts = max(attempts, int(fetched["attempts"]))
        for ticker, latest in fetched["observed_latest_dates"].items():
            observed_latest_dates[ticker] = max(
                observed_latest_dates.get(ticker, ""),
                latest,
            )
        audits.extend(
            {**audit, "download_group_start": group_start, "download_phase": phase}
            for audit in fetched["audits"]
        )

    for group_start in sorted(groups):
        fetched = fetch_provider_frames(
            groups[group_start],
            group_start,
            end,
            batch_size,
            required_through_date=required_through_date,
            downloader=downloader,
        )
        absorb(fetched, group_start=group_start, phase="incremental")
        accepted.update(fetched["accepted"])
        accepted_request_starts.update(dict.fromkeys(fetched["accepted"], group_start))
        pending.extend(fetched["pending"])
        failure_reasons.update(fetched["failure_reasons"])
        group_summary.append(
            {
                "start": group_start,
                "phase": "incremental",
                "ticker_count": len(groups[group_start]),
            }
        )

    breaks: dict[str, str] = {}
    replacement_bases: dict[str, set[str]] = {}
    for ticker in sorted(accepted):
        if cached_bounds[ticker][0] is None:
            reason = incomplete_price_basis(accepted[ticker])
            if reason:
                accepted.pop(ticker)
                pending.append(ticker)
                failure_reasons[ticker] = reason
            continue
        reason = adjustment_break_reason(existing_frames[ticker], accepted[ticker])
        if reason:
            breaks[ticker] = reason
            replacement_bases[ticker] = {
                column for column in ("Close", "Adj Close")
                if column in existing_frames[ticker].columns
                or column in accepted[ticker].columns
            }
    full_groups: dict[str, list[str]] = {}
    for ticker in breaks:
        accepted.pop(ticker, None)
        first_cached = cached_bounds[ticker][0]
        assert first_cached is not None
        full_start = min(requested_start, first_cached)
        full_groups.setdefault(full_start.date().isoformat(), []).append(ticker)

    replaced: dict[str, pd.DataFrame] = {}
    unresolved: dict[str, str] = {}
    for group_start in sorted(full_groups):
        fetched = fetch_provider_frames(
            full_groups[group_start],
            group_start,
            end,
            batch_size,
            required_through_date=required_through_date,
            downloader=downloader,
        )
        absorb(fetched, group_start=group_start, phase="full_history")
        group_summary.append(
            {
                "start": group_start,
                "phase": "full_history",
                "ticker_count": len(full_groups[group_start]),
            }
        )
        for ticker in full_groups[group_start]:
            provider = fetched["accepted"].get(ticker)
            if provider is None:
                unresolved[ticker] = (
                    "full_history_download_failed:"
                    + fetched["failure_reasons"].get(ticker, "download_rejected")
                )
                continue
            provider_first, _ = frame_date_bounds(provider)
            first_cached = cached_bounds[ticker][0]
            assert first_cached is not None
            if provider_first is None or provider_first > first_cached:
                unresolved[ticker] = "full_history_starts_after_cache"
                continue
            # Replacing the whole file may not silently discard an existing
            # bar at either edge or inside the history. Comparing only the
            # first date admits truncated responses and interior gaps.
            cached_dates = naive_datetime_index(
                existing_frames[ticker].index
            ).dropna().normalize().unique()
            provider_dates = naive_datetime_index(
                provider.index
            ).dropna().normalize().unique()
            if not cached_dates.difference(provider_dates).empty:
                unresolved[ticker] = "full_history_missing_cached_dates"
                continue
            if any(
                not date_indexed_market_observations(
                    existing_frames[ticker], column, allow_zero=column == "Volume"
                ).index.difference(
                    date_indexed_market_observations(
                        provider, column, allow_zero=column == "Volume"
                    ).index
                ).empty
                for column in ("Open", "High", "Low", "Close", "Adj Close", "Volume")
            ):
                unresolved[ticker] = "full_history_missing_cached_values"
                continue
            reason = incomplete_price_basis(
                provider, required_columns=replacement_bases[ticker]
            )
            if reason:
                unresolved[ticker] = f"full_history_{reason}"
                continue
            replaced[ticker] = provider
            accepted_request_starts[ticker] = group_start

    write_aborted = bool(
        required_through_date is not None and (pending or unresolved)
    )
    merged_frames: dict[str, pd.DataFrame] = {}
    if not write_aborted:
        merged_frames.update(
            merge_provider_frames(
                accepted,
                existing_frames,
                required_through_date=required_through_date,
            )
        )
        merged_frames.update(
            merge_provider_frames(
                replaced,
                {},
                required_through_date=required_through_date,
            )
        )
    transaction = install_price_frames(merged_frames, output_dir)
    failed = sorted(set(pending) | set(unresolved))
    reasons = {
        ticker: failure_reasons.get(ticker, "download_rejected")
        for ticker in pending
    }
    reasons.update(unresolved)
    return {
        "written": len(merged_frames),
        "written_tickers": sorted(merged_frames),
        "failed": failed[:50],
        "failed_count": len(failed),
        "download_attempt_count": attempts,
        "download_retry_count": max(0, attempts - 1),
        "download_batch_audits": audits,
        "download_observed_latest_dates": {
            ticker: observed_latest_dates.get(ticker, "")
            for ticker in sorted(set(tickers))
        },
        "download_failure_reasons": dict(sorted(reasons.items())),
        "required_through_write_aborted": write_aborted,
        "existing_cache_preserved_on_block": write_aborted,
        "incremental_overlap_sessions": int(overlap_sessions),
        "download_groups": group_summary,
        "adjustment_break_count": len(breaks),
        "adjustment_breaks": dict(sorted(breaks.items())),
        "adjustment_break_replaced": sorted(
            ticker for ticker in replaced if ticker in merged_frames
        ),
        "adjustment_break_unresolved": dict(sorted(unresolved.items())),
        "_history_request_starts": {
            ticker: accepted_request_starts[ticker] for ticker in merged_frames
        },
        "_price_cache_transaction": transaction,
    }


def manifest_name_for(args: argparse.Namespace) -> str:
    name = str(getattr(args, "manifest_name", "") or REPLAY_PRICE_CACHE_MANIFEST)
    if name not in PRICE_CACHE_MANIFEST_NAMES:
        raise ValueError(f"price_cache_manifest_name_invalid:{name}")
    return name


def read_json_object(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def cached_history_request_starts(
    output_dir: Path, tickers: set[str],
) -> dict[str, str]:
    """Read prior successful request starts bound to the current cache bytes."""
    request_starts: dict[str, str] = {}
    current_digests: dict[str, str] = {}
    for manifest_name in PRICE_CACHE_MANIFEST_NAMES:
        manifest = read_json_object(output_dir / manifest_name)
        if manifest.get("schema_version") != "run287-replay-price-cache-manifest-v2":
            continue
        coverage = manifest.get("ticker_coverage")
        files = manifest.get("cache_files")
        if not isinstance(coverage, dict) or not isinstance(files, dict):
            continue
        for ticker in tickers.intersection(coverage, files):
            row = coverage[ticker]
            file = files[ticker]
            if not isinstance(row, dict) or not isinstance(file, dict):
                continue
            start = row.get("earliest_successful_request_start")
            try:
                if date.fromisoformat(start).isoformat() != start:
                    continue
            except (TypeError, ValueError):
                continue
            if ticker not in current_digests:
                try:
                    current_digests[ticker] = sha256_file(output_dir / px_cache_name(ticker))
                except OSError:
                    current_digests[ticker] = ""
            digest = current_digests[ticker]
            if digest and file.get("sha256") == digest:
                request_starts[ticker] = min(request_starts.get(ticker, start), start)
    return request_starts


def download_source(result: dict[str, Any]) -> str:
    providers = sorted(
        {
            str(audit.get("provider") or "")
            for audit in result.get("download_batch_audits") or []
            if isinstance(audit, dict) and audit.get("provider")
        }
    )
    return ",".join(providers)


def ticker_coverage(
    output_dir: Path,
    tickers: list[str],
    *,
    written: set[str],
    previous: Any,
    source: str,
    history_request_starts: dict[str, str],
) -> dict[str, dict[str, Any]]:
    """Per-ticker first/last observed bar, rows, and when it was fetched.

    ``fetched_at_utc`` and ``source`` are this run's for written tickers and
    are carried from the previous manifest of the same name otherwise.
    """

    prior = previous if isinstance(previous, dict) else {}
    fetched_at = pd.Timestamp.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    rows: dict[str, dict[str, Any]] = {}
    for ticker in sorted(set(tickers)):
        path = output_dir / px_cache_name(ticker)
        if not path.is_file():
            continue
        try:
            frame = pd.read_parquet(path)
        except Exception:
            continue
        first, last = frame_date_bounds(frame)
        if first is None or last is None:
            continue
        before = prior.get(ticker) if isinstance(prior.get(ticker), dict) else {}
        rows[ticker] = {
            "first_date": first.date().isoformat(),
            "last_date": last.date().isoformat(),
            "rows": int(len(frame)),
            "fetched_at_utc": (
                fetched_at if ticker in written else str(before.get("fetched_at_utc") or "")
            ),
            "source": (
                source if ticker in written else str(before.get("source") or "")
            ),
        }
        if ticker in history_request_starts:
            rows[ticker]["earliest_successful_request_start"] = history_request_starts[ticker]
    return rows


def finalize_run_result(
    result: dict[str, Any],
    *,
    args: argparse.Namespace,
    output_dir: Path,
    tickers: list[str],
    refresh_through_date: pd.Timestamp | None,
    book_paths: list[Path],
    transaction: dict[str, Any] | None,
    history_request_starts: dict[str, str],
) -> dict[str, Any]:
    try:
        behind_required_date_after = cache_tickers_behind_date(
            output_dir,
            set(tickers),
            refresh_through_date,
        )
        result["behind_refresh_through_after"] = len(
            behind_required_date_after
        )
        result["refresh_through_missing_tickers"] = (
            behind_required_date_after[:50]
        )
        result["refresh_through_ticker_count"] = len(tickers)
        result["refresh_through_exact_ticker_count"] = (
            len(tickers) - len(behind_required_date_after)
            if refresh_through_date is not None
            else 0
        )
        result["refresh_through_exact_coverage"] = (
            not behind_required_date_after
            if refresh_through_date is not None
            else None
        )
        if (
            not args.dry_run
            and refresh_through_date is not None
            and behind_required_date_after
        ):
            result["status"] = "blocked_missing_required_through_date"
        result["existing_cache_count_after"] = existing_cache_count(
            output_dir,
            set(tickers),
        )
        actual_start, actual_end, actual_ticker_count = cached_date_range(
            output_dir,
            set(tickers),
        )
        actual_common_end = common_cached_end(output_dir, set(tickers))
        result["start"] = (
            actual_start.date().isoformat()
            if actual_start is not None
            else result["requested_start"]
        )
        result["end"] = (
            actual_end.date().isoformat()
            if actual_end is not None
            else ""
        )
        result["common_coverage_end"] = (
            actual_common_end.date().isoformat()
            if actual_common_end is not None
            else ""
        )
        result["actual_cached_ticker_count"] = int(actual_ticker_count)
        manifest = output_dir / manifest_name_for(args)
        coverage = ticker_coverage(
            output_dir,
            tickers,
            written=set(result.get("written_tickers") or []),
            previous=read_json_object(manifest).get("ticker_coverage"),
            source=download_source(result),
            history_request_starts=history_request_starts,
        )
        result["ticker_coverage"] = coverage
        result["tickers_behind_latest_bar"] = sorted(
            ticker
            for ticker, row in coverage.items()
            if actual_end is not None
            and row["last_date"] < actual_end.date().isoformat()
        )[:200]
        result["tickers_behind_latest_bar_count"] = sum(
            1
            for row in coverage.values()
            if actual_end is not None
            and row["last_date"] < actual_end.date().isoformat()
        )
        result["manifest_end_source"] = (
            "actual_cached_bars"
            if actual_end is not None
            else "missing_cache"
        )
        result.update(
            {
                "schema_version": "run287-replay-price-cache-manifest-v2",
                "book_inputs": [
                    {
                        "path": str(path),
                        "sha256": sha256_file(path),
                        "bytes": path.stat().st_size,
                    }
                    for path in book_paths
                    if path.is_file()
                ],
                "cache_files": {
                    ticker: {
                        "file": px_cache_name(ticker),
                        "sha256": sha256_file(
                            output_dir / px_cache_name(ticker)
                        ),
                        "bytes": (
                            output_dir / px_cache_name(ticker)
                        ).stat().st_size,
                    }
                    for ticker in tickers
                    if (output_dir / px_cache_name(ticker)).is_file()
                },
                "review_only": True,
                "production_mutation_allowed": False,
                "live_trading_enabled": False,
            }
        )
        if transaction is None:
            write_json_atomic(manifest, result)
        else:
            publish_price_cache_manifest_transaction(
                transaction,
                manifest,
                result,
            )
            transaction = None
        return result
    except BaseException:
        if transaction is not None:
            settle_price_cache_transaction(transaction)
        raise


def run(
    args: argparse.Namespace,
    *,
    download_fn: DownloadFn | None = None,
) -> dict[str, Any]:
    output_dir = repo_path(args.output_dir)
    paper_split_basis = bool(getattr(args, "paper_split_basis", False))
    if paper_split_basis:
        if (
            not getattr(args, "exact_operating_universe", False)
            or not getattr(args, "refresh_through_date", "")
            or getattr(args, "overlap_sessions", 0)
            or (output_dir.exists() and any(output_dir.iterdir()))
        ):
            raise ValueError("Paper split prices require a new isolated exact-close cache")
        download_fn = download_fn or partial(download_yfinance, paper_split_basis=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    transaction_recovery = recover_price_cache_transaction(output_dir)
    book_paths = [repo_path(x) for x in args.books]
    book_tickers, min_dt, max_dt = collect_book_tickers(book_paths)
    scored_tickers = collect_scored_tickers(repo_path(args.scored), args.max_scored) if args.scored else set()
    required_tickers = parse_required_tickers(getattr(args, "required_tickers", None))
    universe_paths = [
        repo_path(path)
        for path in (getattr(args, "universe_files", None) or [])
    ]
    universe_tickers = collect_universe_file_tickers(universe_paths)
    manifest_name = manifest_name_for(args)
    overlap_sessions = int(getattr(args, "overlap_sessions", 0) or 0)
    if overlap_sessions < 0:
        raise ValueError("overlap_sessions_negative")
    today = pd.Timestamp.utcnow().tz_localize(None).normalize()
    refresh_through_raw = str(getattr(args, "refresh_through_date", "") or "").strip()
    refresh_through_date = (
        naive_normalized_timestamp(
            refresh_through_raw,
            field="refresh_through_date",
        )
        if refresh_through_raw
        else None
    )
    account_paths = [
        repo_path(path)
        for path in getattr(args, "accounts", [])
    ]
    state_dir_raw = str(getattr(args, "state_dir", "") or "").strip()
    state_dir = (
        repo_path(state_dir_raw)
        if state_dir_raw
        else output_dir / "__no_operating_state__"
    )
    operating_tickers: set[str] = set()
    operating_ticker_sources: dict[str, list[str]] = {}
    if bool(getattr(args, "exact_operating_universe", False)):
        operating_tickers, operating_ticker_sources = (
            collect_close_required_tickers(
                targets=book_paths,
                accounts=account_paths,
                state_dir=state_dir,
                required_tickers=required_tickers,
                session_date=refresh_through_date or today,
            )
        )
        book_tickers = set().union(
            *(
                set(values)
                for name, values in operating_ticker_sources.items()
                if name.startswith("target:")
            )
        ) if operating_ticker_sources else set()
        tickers = sorted(operating_tickers | scored_tickers | universe_tickers)
    else:
        tickers = sorted(
            book_tickers | scored_tickers | required_tickers | universe_tickers
        )
    if args.max_tickers and args.max_tickers > 0:
        tickers = sorted(
            set(tickers[: int(args.max_tickers)])
            | required_tickers
            | operating_tickers
            | universe_tickers
        )
    if args.start:
        start_dt = naive_normalized_timestamp(args.start, field="start")
    else:
        derived = (min_dt or today - pd.DateOffset(years=8)) - pd.Timedelta(days=14)
        # Never start later than the official backtest start (minus warmup), so the
        # realized broker-ledger window reaches >=7.0y regardless of the prior
        # run's book min_dt.
        official_floor = pd.Timestamp(_OFFICIAL_BACKTEST_START_DATE).normalize() - pd.Timedelta(days=OFFICIAL_START_WARMUP_DAYS)
        start_dt = min(derived, official_floor)
    end_dt = (
        naive_normalized_timestamp(args.end, field="end")
        if args.end
        else today + pd.Timedelta(days=2)
    )
    if paper_split_basis:
        # Yahoo may already publish a split on the in-progress US session.
        # Include that action before clipping quote rows to the completed close.
        provider_horizon = pd.Timestamp.now(tz="America/New_York").date()
        end_dt = max(end_dt, pd.Timestamp(provider_horizon) + pd.Timedelta(days=1))
    missing = [ticker for ticker in tickers if not (output_dir / px_cache_name(ticker)).exists()]
    stale = stale_cache_tickers(
        output_dir,
        set(tickers),
        today=today,
        refresh_stale_days=args.refresh_stale_days,
    )
    behind_required_date = cache_tickers_behind_date(output_dir, set(tickers), refresh_through_date)
    download_targets = set(missing) | set(stale) | set(behind_required_date)
    requested_start = start_dt.date().isoformat()
    history_request_starts = cached_history_request_starts(output_dir, set(tickers))
    check_history_start: set[str] = set()
    if overlap_sessions > 0 and args.start and refresh_through_date is None:
        check_history_start = set(tickers) - {
            ticker for ticker, start in history_request_starts.items() if start <= requested_start
        }
        for ticker in sorted(check_history_start - download_targets):
            first_cached, _ = frame_date_bounds(read_existing_price_frame(output_dir, ticker))
            if first_cached is None or first_cached > start_dt:
                download_targets.add(ticker)
    result: dict[str, Any] = {
        **({"paper_close_basis": AS_TRADED_CLOSE_BASIS} if paper_split_basis else {}),
        "books": [str(path) for path in book_paths],
        "scored": str(repo_path(args.scored)) if args.scored else "",
        "ticker_count": len(tickers),
        "book_ticker_count": len(book_tickers),
        "scored_ticker_count": len(scored_tickers),
        "required_tickers": sorted(required_tickers),
        "required_ticker_count": len(required_tickers),
        "universe_files": [str(path) for path in universe_paths],
        "universe_file_ticker_count": len(universe_tickers),
        "manifest_name": manifest_name,
        "incremental_overlap_sessions": overlap_sessions,
        "exact_operating_universe": bool(
            getattr(args, "exact_operating_universe", False)
        ),
        "operating_required_ticker_count": len(operating_tickers),
        "operating_ticker_sources": operating_ticker_sources,
        "accounts": [str(path) for path in account_paths],
        "state_dir": str(state_dir) if state_dir_raw else "",
        "existing_cache_count": existing_cache_count(output_dir, set(tickers)),
        "missing_before": len(missing),
        "stale_before": len(stale),
        "refresh_stale_days": int(args.refresh_stale_days),
        "refresh_through_date": refresh_through_date.date().isoformat() if refresh_through_date is not None else "",
        "behind_refresh_through_before": len(behind_required_date),
        "download_target_count": len(download_targets),
        "requested_start": requested_start,
        "requested_end": end_dt.date().isoformat(),
        "output_dir": str(output_dir),
        "transaction_recovery": transaction_recovery,
    }
    transaction: dict[str, Any] | None = None
    if args.dry_run or not download_targets:
        result.update({"downloaded": 0, "failed_count": 0, "failed": [], "status": "dry_run" if args.dry_run else "already_cached"})
    elif overlap_sessions > 0:
        download_result = download_prices_incremental(
            sorted(download_targets),
            result["requested_start"],
            result["requested_end"],
            output_dir,
            args.batch_size,
            overlap_sessions=overlap_sessions,
            check_history_start=check_history_start,
            required_through_date=refresh_through_date,
            download_fn=download_fn,
        )
        transaction = download_result.pop(
            "_price_cache_transaction",
            None,
        )
        for ticker, start in download_result.pop("_history_request_starts").items():
            history_request_starts[ticker] = min(history_request_starts.get(ticker, start), start)
        result.update(download_result)
        result["status"] = "completed"
    else:
        download_result = download_prices(
            sorted(download_targets),
            result["requested_start"],
            result["requested_end"],
            output_dir,
            args.batch_size,
            required_through_date=refresh_through_date,
            download_fn=download_fn,
        )
        transaction = download_result.pop(
            "_price_cache_transaction",
            None,
        )
        for ticker in download_result["written_tickers"]:
            history_request_starts.pop(ticker, None)
        result.update(download_result)
        result["status"] = "completed"
    return finalize_run_result(
        result,
        args=args,
        output_dir=output_dir,
        tickers=tickers,
        refresh_through_date=refresh_through_date,
        book_paths=book_paths,
        transaction=transaction,
        history_request_starts=history_request_starts,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--books", nargs="+", required=True)
    parser.add_argument("--scored", default="")
    parser.add_argument("--max-scored", type=int, default=250)
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT)
    parser.add_argument("--start", default="")
    parser.add_argument("--end", default="")
    parser.add_argument("--batch-size", type=int, default=40)
    parser.add_argument("--max-tickers", type=int, default=0)
    parser.add_argument(
        "--account",
        dest="accounts",
        action="append",
        default=[],
        help="Account JSON included by the shared exact-close ticker union.",
    )
    parser.add_argument(
        "--state-dir",
        default="",
        help="Paper state directory whose accounts and pending orders are included.",
    )
    parser.add_argument(
        "--exact-operating-universe",
        action="store_true",
        help="Use the same latest targets/accounts/pending-order ticker union as the exact-close gate.",
    )
    parser.add_argument(
        "--required-tickers",
        nargs="*",
        default=[],
        help="Tickers that must be included even if they are not in target books, e.g. SPY QQQ.",
    )
    parser.add_argument(
        "--refresh-stale-days",
        type=int,
        default=2,
        help="Refresh cached tickers whose latest cached bar is older than this many calendar days; use -1 to disable.",
    )
    parser.add_argument(
        "--refresh-through-date",
        default="",
        help="Refresh every selected ticker whose latest cached bar is before this required session date.",
    )
    parser.add_argument(
        "--paper-split-basis",
        action="store_true",
        help="Build a fresh isolated Paper cache with as-traded prices and stock split ratios.",
    )
    parser.add_argument(
        "--universe-file",
        dest="universe_files",
        action="append",
        default=[],
        help="CSV or parquet with a ticker/symbol column; every row is included and never capped by --max-tickers.",
    )
    parser.add_argument(
        "--overlap-sessions",
        type=int,
        default=0,
        help=(
            "0 keeps the full-window download. N>0 re-fetches about N business days "
            "before each cached ticker's last bar, compares the overlap, and replaces "
            "the ticker's history with a full download when the provider re-based it."
        ),
    )
    parser.add_argument(
        "--manifest-name",
        default=REPLAY_PRICE_CACHE_MANIFEST,
        choices=list(PRICE_CACHE_MANIFEST_NAMES),
    )
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def exit_code_for_payload(payload: dict[str, Any]) -> int:
    status = str(payload.get("status") or "")
    if status == "blocked_missing_required_through_date":
        return 2
    if status in {"already_cached", "completed", "dry_run"}:
        return 0
    return 1


def main() -> int:
    payload = run(parse_args())
    print(json.dumps(payload, indent=2, sort_keys=True))
    return exit_code_for_payload(payload)


if __name__ == "__main__":
    raise SystemExit(main())
