#!/usr/bin/env python3
"""Bootstrap and audit the free-first data lake.

This tool is intentionally a coordinator, not a second data engine. It calls
existing collectors where possible, writes a durable manifest, and labels the
resulting data as PIT-safe, proxy, or research-only so backtests cannot hide
data-quality assumptions.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LATEST_RUN = "cloud_results/full_rebuild/latest_global_alpha_universe"
DEFAULT_OUTPUT_DIR = "outputs/free_data_lake_bootstrap"
DEFAULT_MANIFEST_DIR = "manifests/free_data"
DEFAULT_PIT_LABEL = "pit_proxy_universe"
REPLAY_PRICE_MANIFEST = "replay_price_cache_manifest.json"
UNIVERSE_PRICE_MANIFEST = "universe_price_cache_manifest.json"

try:  # the engine's macro price inputs; literal fallback keeps this tool light
    from r1000_config import MACRO_PRICE_TICKERS as _MACRO_PRICE_TICKERS
except Exception:  # pragma: no cover - config import is best-effort here
    _MACRO_PRICE_TICKERS = {
        "spy": "SPY", "qqq": "QQQ", "smh": "SMH", "gld": "GLD", "slv": "SLV",
        "cper": "CPER", "dba": "DBA", "uso": "USO", "ung": "UNG",
    }

# Benchmarks (engine default benchmark ^GSPC, SPY, Russell 1000/2000 ETFs),
# SPDR sector ETFs and semiconductor ETFs, plus the engine macro price inputs.
UNIVERSE_EXTRA_TICKERS = tuple(
    sorted(
        {
            "^GSPC", "SPY", "QQQ", "IWB", "IWM",
            "XLB", "XLC", "XLE", "XLF", "XLI", "XLK", "XLP", "XLRE", "XLU", "XLV", "XLY",
            "SMH", "SOXX",
            *(str(ticker).upper() for ticker in _MACRO_PRICE_TICKERS.values()),
        }
    )
)


@dataclass
class CommandResult:
    name: str
    command: list[str]
    exit_code: int
    status: str
    required: bool
    stdout_tail: str


def repo_path(path_like: str | Path) -> Path:
    path = Path(path_like)
    return path if path.is_absolute() else REPO_ROOT / path


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def path_stats(path: Path) -> dict[str, Any]:
    exists = path.exists()
    file_count = 0
    size_bytes = 0
    if exists and path.is_file():
        file_count = 1
        size_bytes = path.stat().st_size
    elif exists and path.is_dir():
        for item in path.rglob("*"):
            if item.is_file():
                file_count += 1
                try:
                    size_bytes += item.stat().st_size
                except OSError:
                    pass
    return {
        "path": rel(path),
        "exists": exists,
        "is_file": path.is_file(),
        "is_dir": path.is_dir(),
        "file_count": file_count,
        "size_bytes": size_bytes,
        "size_mb": round(size_bytes / 1024 / 1024, 3),
    }


def rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        return str(path)


def run_command(name: str, command: list[str], required: bool) -> CommandResult:
    proc = subprocess.run(
        command,
        cwd=REPO_ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    out = proc.stdout or ""
    tail = out[-6000:]
    status = "passed" if proc.returncode == 0 else "failed"
    print(f"[free-data] {name}: {status} exit_code={proc.returncode}", flush=True)
    if tail.strip():
        print(tail, flush=True)
    if required and proc.returncode != 0:
        raise SystemExit(proc.returncode)
    return CommandResult(
        name=name,
        command=command,
        exit_code=proc.returncode,
        status=status,
        required=required,
        stdout_tail=tail,
    )


def count_csv_rows(path: Path) -> int:
    if not path.exists():
        return 0
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as handle:
            total = sum(1 for _ in handle)
        return max(total - 1, 0)
    except OSError:
        return 0


def safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def latest_run_summary(latest_run: Path) -> dict[str, Any]:
    reports = latest_run / "reports"
    backtest = read_json(latest_run / "backtest_metrics.json", {}) or {}
    concentrated = read_json(latest_run / "concentrated_backtest_metrics.json", {}) or {}
    dataset_audit = read_json(reports / "dataset_coverage_audit.json", {}) or {}
    return {
        "latest_run": rel(latest_run),
        "exists": latest_run.exists(),
        "scored_latest_rows": count_csv_rows(latest_run / "scored_latest.csv"),
        "candidate_replay_rows": count_csv_rows(reports / "candidate_replay_book.csv"),
        "main_monthly_weight_rows": count_csv_rows(reports / "main_monthly_weights.csv"),
        "concentrated_holding_rows": count_csv_rows(reports / "concentrated_strategy_holdings.csv"),
        "main_cagr": backtest.get("cagr"),
        "main_sharpe": backtest.get("sharpe"),
        "main_max_drawdown": backtest.get("max_drawdown"),
        "concentrated_cagr": concentrated.get("cagr"),
        "concentrated_sharpe": concentrated.get("sharpe"),
        "concentrated_max_drawdown": concentrated.get("max_drawdown"),
        "dataset_audit_status": dataset_audit.get("status"),
        "dataset_audit_label": dataset_audit.get("dataset_label") or dataset_audit.get("pit_label"),
    }


def copy_price_manifest(cache_dir: Path, price_raw_dir: Path) -> None:
    for name in (REPLAY_PRICE_MANIFEST, UNIVERSE_PRICE_MANIFEST):
        src = cache_dir / name
        if src.exists():
            price_raw_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, price_raw_dir / src.name)


def universe_price_files(args: argparse.Namespace, latest_run: Path) -> list[Path]:
    """Every scored ticker of the latest run plus optional extra lists."""

    files = [
        latest_run / "scored_latest.csv",
        latest_run / "reports" / "candidate_replay_book.csv",
    ]
    files.extend(repo_path(path) for path in (getattr(args, "universe_file", None) or []))
    return [path for path in files if path.is_file()]


def universe_price_command(
    args: argparse.Namespace,
    *,
    books: list[Path],
    universe_files: list[Path],
    cache_dir: Path,
    refresh_context: dict[str, Any] | None = None,
) -> list[str]:
    command = [
        sys.executable,
        str(REPO_ROOT / "tools" / "build_replay_price_cache.py"),
        "--books",
        *(str(path) for path in books),
        "--output-dir",
        str(cache_dir),
        "--start",
        args.price_start,
        "--batch-size",
        str(args.universe_batch_size),
        "--overlap-sessions",
        str(args.universe_overlap_sessions),
        "--manifest-name",
        UNIVERSE_PRICE_MANIFEST,
        "--required-tickers",
        *UNIVERSE_EXTRA_TICKERS,
    ]
    for path in universe_files:
        command += ["--universe-file", str(path)]
    if refresh_context:
        command += daily_price_options(refresh_context, include_required=False)
    return command


def price_cache_data_file_count(cache_dir: Path) -> int:
    if not cache_dir.exists() or not cache_dir.is_dir():
        return 0
    return sum(1 for path in cache_dir.glob("*.parquet") if path.is_file())


def target_book_paths(latest_run: Path) -> list[Path]:
    reports = latest_run / "reports"
    return [reports / "main_monthly_weights.csv", reports / "concentrated_strategy_holdings.csv"]


class DailyPricePreparationError(ValueError):
    """A daily input/session refusal; no approval or state mutation is implied."""


def requested_price_books(args: argparse.Namespace) -> list[Path]:
    explicit = getattr(args, "price_book", None) or []
    return [repo_path(path) for path in explicit] if explicit else target_book_paths(repo_path(args.latest_run))


def daily_price_requested(args: argparse.Namespace) -> bool:
    return bool(getattr(args, "daily_price_refresh", False) or getattr(args, "price_refresh_through_date", ""))


def _state_price_inputs(state: Path) -> list[Path]:
    return sorted([*state.glob("*/account_state_latest.json"), *state.glob("*/pending_orders.csv")])


def resolve_price_refresh_context(args: argparse.Namespace, *, now_utc=None) -> dict[str, Any] | None:
    if not daily_price_requested(args):
        if any(getattr(args, key, None) for key in ("price_book", "price_account", "price_state_dir")):
            raise DailyPricePreparationError("operating_price_paths_require_daily_mode")
        return None
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from tools import build_replay_price_cache as prices
    from tools.run_daily_market_session_gate import evaluate_market_session
    from tools.validate_daily_close_prices import collect_required_tickers, DATE_COLUMNS

    def validate_tickers(frame, column, *, allow_cash=False, require_rows=False):
        raw = frame[column]
        if raw.isna().any() or (require_rows and frame.empty):
            raise DailyPricePreparationError("daily_price_ticker_rows_invalid")
        valid = []
        for value in raw:
            text = str(value).strip().upper()
            if allow_cash and text in prices.CASH_TICKERS:
                continue
            ticker = prices.normalize_ticker(value)
            if not re.fullmatch(r"[A-Z0-9^][A-Z0-9^._-]{0,20}", ticker):
                raise DailyPricePreparationError("daily_price_ticker_rows_invalid")
            valid.append(ticker)
        return valid

    try:
        # Do not pass the assertion date as --force/--session-date. The same
        # existing freshness, holiday and settlement policy governs both passes.
        gate = evaluate_market_session(now_utc=now_utc, force=False, session_date=None)
        if gate.get("ready") is not True or gate.get("calendar") != "NYSE" or gate.get("forced"):
            raise DailyPricePreparationError("daily_market_session_not_ready")
        session = str(gate.get("latest_completed_session_date") or "")
        date = prices.naive_normalized_timestamp(session, field="daily_session")
        if date.strftime("%Y-%m-%d") != session or gate.get("session_date") != session:
            raise DailyPricePreparationError("daily_market_session_invalid")
        requested = str(getattr(args, "price_refresh_through_date", "") or "")
        if requested and requested != session:
            raise DailyPricePreparationError("daily_requested_session_mismatch")
        if args.price_mode == "none":
            raise DailyPricePreparationError("daily_price_mode_required")

        books = requested_price_books(args)
        accounts = [repo_path(path) for path in (getattr(args, "price_account", None) or [])]
        state_arg = str(getattr(args, "price_state_dir", "") or "")
        if not accounts or not state_arg or not repo_path(state_arg).is_dir():
            raise DailyPricePreparationError("daily_operating_account_or_state_missing")
        state = repo_path(state_arg)
        state_files = _state_price_inputs(state)
        state_accounts = [path for path in state_files if path.name == "account_state_latest.json"]
        if not state_accounts or any(not (path.parent / "pending_orders.csv").is_file() for path in state_accounts):
            raise DailyPricePreparationError("daily_operating_state_files_missing")
        if len({path.name for path in accounts}) != len(accounts) or len({path.name for path in books}) != len(books):
            raise DailyPricePreparationError("daily_price_input_names_ambiguous")
        explicit_universe = (getattr(args, "universe_file", None) or []) if args.price_mode == "universe" else []
        for path in explicit_universe:
            if not repo_path(path).is_file():
                raise DailyPricePreparationError("daily_universe_input_missing")
        universe_candidates = ([repo_path(args.latest_run) / "scored_latest.csv",
            repo_path(args.latest_run) / "reports/candidate_replay_book.csv",
            *(repo_path(path) for path in explicit_universe)] if args.price_mode == "universe" else [])
        universe_files = [path for path in universe_candidates if path.is_file()]
        inputs = sorted(set([*books, *accounts, *state_files, *universe_files]))
        identities = [{"path": str(path), "bytes": path.stat().st_size, "sha256": prices.sha256_file(path)} for path in inputs]
        for path in [*accounts, *state_accounts]:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict) or not isinstance(payload.get("positions"), list):
                raise DailyPricePreparationError("daily_account_positions_invalid")
            for row in payload["positions"]:
                if not isinstance(row, dict) or not prices.normalize_ticker(row.get("ticker")):
                    raise DailyPricePreparationError("daily_account_position_invalid")
                quantity = row.get("shares", row.get("quantity", row.get("current_shares")))
                if isinstance(quantity, bool) or not math.isfinite(float(quantity)) or float(quantity) < 0:
                    raise DailyPricePreparationError("daily_account_quantity_invalid")
        for path in state_files:
            if path.name == "pending_orders.csv":
                frame = prices.pd.read_csv(path)
                if not {"ticker", "pending_status"}.issubset(frame.columns):
                    raise DailyPricePreparationError("daily_pending_schema_invalid")
                if frame["ticker"].isna().any() or frame["pending_status"].isna().any():
                    raise DailyPricePreparationError("daily_pending_rows_invalid")
                validate_tickers(frame, "ticker")
                # This is the existing pending ledger contract, not a new
                # catch-all status policy (see run_daily_simulated_fill_ledger).
                if not frame["pending_status"].eq("PENDING_NEXT_CLOSE").all():
                    raise DailyPricePreparationError("daily_pending_status_invalid")
        for path in books:
            frame = prices.pd.read_csv(path)
            column = next((c for c in DATE_COLUMNS if c in frame.columns), None)
            if frame.empty or "ticker" not in frame or not column or frame["ticker"].isna().any():
                raise DailyPricePreparationError("daily_target_book_invalid")
            validate_tickers(frame, "ticker", allow_cash=True, require_rows=True)
            dates = prices.naive_datetime_index(frame[column])
            if dates.hasnans or not (dates.normalize() <= date).any():
                raise DailyPricePreparationError("daily_target_book_date_invalid")
        for path in universe_files:
            frame = prices.pd.read_parquet(path) if path.suffix.lower() == ".parquet" else prices.pd.read_csv(path)
            columns = {str(column).strip().lower(): column for column in frame.columns}
            column = columns.get("ticker", columns.get("symbol"))
            if column is None or not validate_tickers(frame, column, allow_cash=True, require_rows=True):
                raise DailyPricePreparationError("daily_universe_tickers_missing_or_invalid")
        required, sources = collect_required_tickers(targets=books, accounts=accounts, state_dir=state,
            required_tickers=UNIVERSE_EXTRA_TICKERS, session_date=date)
        book_tickers = set().union(*(set(v) for k, v in sources.items() if k.startswith("target:")))
        context = {"status": "READY_DAILY_PRICE_PREPARATION", "session_date": session, "market_gate": gate,
            "books": [str(path) for path in books], "accounts": [str(path) for path in accounts],
            "state_dir": str(state), "state_input_paths": [str(path) for path in state_files],
            "input_identities": identities, "required_tickers": sorted(required),
            "book_tickers": sorted(book_tickers), "operating_ticker_sources": sources,
            "universe_files": [str(path) for path in universe_files],
            "universe_candidate_paths": [str(path) for path in universe_candidates],
            "universe_tickers": sorted(prices.collect_universe_file_tickers(universe_files)),
            "state_authority_verified": False, "target_approval_verified": False,
            "production_mutation_allowed": False}
        verify_price_refresh_inputs(context)
        return context
    except DailyPricePreparationError:
        raise
    except Exception:
        raise DailyPricePreparationError("daily_price_preparation_inputs_or_calendar_invalid") from None


def verify_price_refresh_inputs(context: dict[str, Any]) -> None:
    from tools import build_replay_price_cache as prices
    try:
        if [str(path) for path in _state_price_inputs(Path(context["state_dir"]))] != context["state_input_paths"]:
            raise ValueError("state inventory changed")
        if [path for path in context["universe_candidate_paths"] if Path(path).is_file()] != context["universe_files"]:
            raise ValueError("universe inventory changed")
        for entry in context["input_identities"]:
            prices.require_file_identity(Path(entry["path"]), expected_bytes=entry["bytes"],
                                         expected_sha256=entry["sha256"], label="daily_price_input")
    except Exception:
        raise DailyPricePreparationError("daily_price_inputs_changed") from None


def daily_price_options(context: dict[str, Any], *, include_required: bool = True) -> list[str]:
    options = ["--refresh-through-date", context["session_date"], "--refresh-stale-days", "-1",
               "--exact-operating-universe", "--state-dir", context["state_dir"]]
    for path in context["accounts"]:
        options += ["--account", path]
    if include_required:
        options += ["--required-tickers", *UNIVERSE_EXTRA_TICKERS]
    return options


def bound_price_coverage(
    books: list[Path],
    cache_dir: Path,
    manifest_path: Path,
    actions: list[CommandResult],
    *,
    refresh_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Verify the requested book set; unrelated cache files are inventory only."""
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from tools import build_replay_price_cache as prices

    blockers: list[str] = []
    payload = read_json(manifest_path, {})
    if not isinstance(payload, dict):
        payload = {}
    required: set[str] = set()
    try:
        if not books or any(not book.is_file() for book in books):
            raise ValueError("target_books_missing")
        for book in books:
            frame = prices.read_csv(book)
            if frame.empty or "ticker" not in frame.columns:
                raise ValueError("target_book_rows_missing_or_invalid")
        required, _, _ = prices.collect_book_tickers(books)
        if refresh_context:
            required = set(refresh_context["required_tickers"])
            verify_price_refresh_inputs(refresh_context)
        if not required:
            raise ValueError("target_book_tickers_missing")
    except DailyPricePreparationError as exc:
        blockers.append(str(exc))
    except Exception:
        blockers.append("target_books_missing_or_invalid")

    # A previous good manifest cannot erase a failed action in this attempt.
    if any(action.name == "price_cache"
           and (action.exit_code != 0 or action.status != "passed") for action in actions):
        blockers.append("price_action_not_successful")
    if type(payload.get("failed_count")) is not int or payload["failed_count"] != 0 or payload.get("failed"):
        blockers.append("price_manifest_has_failed_or_unknown_downloads")
    book_count = len(refresh_context["book_tickers"]) if refresh_context else len(required)
    if type(payload.get("book_ticker_count")) is not int or payload["book_ticker_count"] != book_count:
        blockers.append("price_manifest_book_count_mismatch")
    if refresh_context and (payload.get("refresh_through_date") != refresh_context["session_date"]
            or payload.get("exact_operating_universe") is not True
            or payload.get("operating_required_ticker_count") != len(required)
            or payload.get("operating_ticker_sources") != refresh_context["operating_ticker_sources"]
            or payload.get("accounts") != refresh_context["accounts"]
            or payload.get("state_dir") != refresh_context["state_dir"]):
        blockers.append("daily_price_manifest_scope_or_session_mismatch")

    inputs = payload.get("book_inputs")
    books_verified = isinstance(inputs, list) and len(inputs) == len(books)
    if books_verified:
        for book in books:
            # Absolute workspace prefixes change when retained bytes are
            # restored. Bind each unique canonical book name and its bytes.
            entries = [entry for entry in inputs if isinstance(entry, dict)
                       and str(entry.get("path") or "").replace("\\", "/").rsplit("/", 1)[-1] == book.name]
            if (len(entries) != 1 or not book.is_file()
                    or entries[0].get("sha256") != prices.sha256_file(book)
                    or type(entries[0].get("bytes")) is not int
                    or entries[0]["bytes"] != book.stat().st_size):
                books_verified = False
                break
    if not books_verified:
        blockers.append("price_manifest_book_inputs_mismatch")

    manifest_verified = False
    try:
        prices.verify_price_cache_manifest(cache_dir, payload)
        manifest_verified = True
    except Exception:
        blockers.append("price_manifest_or_cache_integrity_invalid")
    files = payload.get("cache_files") if isinstance(payload.get("cache_files"), dict) else {}
    missing = sorted(required - set(files))
    invalid: list[str] = []
    verified: list[str] = []
    if manifest_verified:
        for ticker in sorted(required & set(files)):
            try:
                frame = prices.read_existing_price_frame(cache_dir, ticker)
                column = "Adj Close" if "Adj Close" in frame.columns else "Close"
                if (not isinstance(frame.index, prices.pd.DatetimeIndex)
                        or frame.index.hasnans or not frame.index.is_unique):
                    raise ValueError("price_session_index_invalid")
                if column not in frame.columns or any(check(frame[column]) for check in (
                        prices.pd.api.types.is_bool_dtype,
                        prices.pd.api.types.is_datetime64_any_dtype,
                        prices.pd.api.types.is_timedelta64_dtype)):
                    raise ValueError("price_close_type_invalid")
                if prices.date_indexed_positive_closes(frame, column).empty:
                    raise ValueError("no_valid_price_observations")
                verified.append(ticker)
            except Exception:
                invalid.append(ticker)
    if missing or invalid or len(verified) != len(required):
        blockers.append("required_target_book_prices_unverified")
    return {
        "ready": bool(required) and not blockers,
        "required_ticker_count": len(required),
        "book_ticker_count": book_count,
        "verified_book_ticker_count": len(set(verified) & set(refresh_context["book_tickers"])) if refresh_context else len(verified),
        "verified_required_ticker_count": len(verified),
        "coverage_ratio": round(len(verified) / len(required), 6) if required else 0.0,
        "missing_required_sample": missing[:20],
        "invalid_required_sample": invalid[:20],
        "manifest_status": str(payload.get("status") or "missing"),
        "manifest_verified": manifest_verified,
        "book_inputs_verified": books_verified,
        "blockers": blockers,
        "scope": "daily_operating_price_preparation" if refresh_context else "target_books_only",
        "basis": "current_book_bytes_and_manifest_bound_price_observations",
        "historical_pit_certified": False,
        "current_session_certified": bool(refresh_context) and bool(required) and not blockers,
        "state_authority_verified": False,
        "requested_session": refresh_context["session_date"] if refresh_context else None,
    }


def build_coverage_audit(
    args: argparse.Namespace,
    actions: list[CommandResult],
    latest_summary: dict[str, Any],
    *,
    refresh_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data_root = repo_path(args.data_root)
    cache_dir = repo_path(args.price_cache)
    sec_zip = data_root / "data_raw" / "free" / "sec" / "companyfacts.zip"
    listing_status = data_root / "data_pit" / "free" / "av_listing_status.parquet"
    earnings_calendar = data_root / "data_pit" / "events" / "earnings_calendar_history.parquet"
    macro_dir = data_root / "data_raw" / "free" / "macro"
    price_manifest = data_root / "data_raw" / "free" / "prices" / "replay_price_cache_manifest.json"
    price_manifest_payload = read_json(price_manifest, {}) or {}
    if not isinstance(price_manifest_payload, dict):
        price_manifest_payload = {}
    price_cache_files = price_cache_data_file_count(cache_dir)
    price_proof = bound_price_coverage(
        requested_price_books(args), cache_dir, price_manifest, actions, refresh_context=refresh_context
    )
    required_price_tickers = price_proof["required_ticker_count"]
    requested_price_tickers = safe_int(price_manifest_payload.get("ticker_count"))
    price_coverage_ratio = price_proof["coverage_ratio"]
    price_ready = price_proof["ready"]
    universe_action = next((action for action in reversed(actions) if action.name == "universe_price_cache"), None)
    universe_payload = read_json(cache_dir / UNIVERSE_PRICE_MANIFEST, {})
    if not isinstance(universe_payload, dict):
        universe_payload = {}
    universe_refresh = {
        "action_status": universe_action.status if universe_action else "not_requested",
        "exit_code": universe_action.exit_code if universe_action else None,
        "manifest_status": str(universe_payload.get("status") or "missing"),
        "failed_count": universe_payload.get("failed_count"),
        "coverage_verified": False,
    }
    if refresh_context and universe_action and universe_action.status == "passed" and universe_action.exit_code == 0:
        try:
            from tools import build_replay_price_cache as prices
            verify_price_refresh_inputs(refresh_context)
            prices.verify_price_cache_manifest(cache_dir, universe_payload)
            expected = set(refresh_context["required_tickers"]) | set(refresh_context["universe_tickers"])
            if (universe_payload.get("refresh_through_date") != refresh_context["session_date"]
                    or universe_payload.get("failed_count") != 0
                    or set(universe_payload.get("cache_files", {})) != expected
                    or universe_payload.get("operating_ticker_sources") != refresh_context["operating_ticker_sources"]):
                raise ValueError("daily universe scope mismatch")
            universe_refresh["coverage_verified"] = True
        except Exception:
            universe_refresh["verification_blocker"] = "daily_universe_scope_or_cache_unverified"
    latest_exists = bool(latest_summary.get("exists"))
    has_target_books = (
        int(latest_summary.get("main_monthly_weight_rows") or 0) > 0
        and int(latest_summary.get("concentrated_holding_rows") or 0) > 0
    )
    known_gaps: list[str] = []
    if args.pit_label != "pit_safe":
        known_gaps.append("historical Russell 1000 membership is not proven PIT-safe in the free tier")
    if not sec_zip.exists():
        known_gaps.append("SEC companyfacts bulk archive is not present in data_raw/free/sec")
    if price_cache_files <= 0:
        known_gaps.append("free price cache is not populated yet")
    elif not price_ready:
        known_gaps.append(
            f"free price cache coverage unverified: {price_proof['verified_required_ticker_count']}/{required_price_tickers} required target-book tickers"
        )
    known_gaps.extend(price_proof["blockers"])
    if universe_action and (universe_action.status != "passed" or universe_action.exit_code != 0
                            or universe_payload.get("failed_count") != 0):
        known_gaps.append("broad universe refresh incomplete or unverified; book coverage has separate scope")
    if refresh_context and universe_action and not universe_refresh["coverage_verified"]:
        known_gaps.append("daily_universe_scope_or_cache_unverified")
    if not has_target_books:
        known_gaps.append("monthly target books are missing, so proxy replay cannot run")
    readiness = "ready_for_proxy_replay" if latest_exists and has_target_books and price_ready else "manifest_only"
    if refresh_context:
        # Daily latest-target coverage cannot certify the full historical book.
        readiness = "ready_for_daily_price_preparation" if price_ready else "manifest_only"
    return {
        "schema_version": "free-data-coverage-v1",
        "generated_at_utc": now_utc(),
        "pit_label": args.pit_label,
        "readiness": readiness,
        "latest_run": latest_summary,
        "sources": {
            "sec_companyfacts": {
                "tier": "official_free",
                "status": "available" if sec_zip.exists() else "missing",
                "path": rel(sec_zip),
            },
            "av_listing_status": {
                "tier": "free_reference_lifecycle_proxy",
                "status": "available" if listing_status.exists() else "missing",
                "path": rel(listing_status),
                "pit_usage_label": "reference_lifecycle_proxy_not_index_membership",
            },
            "fmp_earnings_calendar_history": {
                "tier": "free_vendor_history_snapshot",
                "status": "available" if earnings_calendar.exists() else "missing",
                "path": rel(earnings_calendar),
                "pit_backtest_allowed": False,
                "pit_usage_label": "vendor_historical_snapshot_not_revision_history",
            },
            "macro": {
                "tier": "official_free_plus_market_proxy",
                "status": "available" if macro_dir.exists() and path_stats(macro_dir)["file_count"] > 0 else "missing",
                "path": rel(macro_dir),
            },
            "prices": {
                "tier": "free_provider_reconciled_later",
                "status": "available" if price_ready else ("unverified" if price_cache_files > 0 else "missing"),
                "cache_path": rel(cache_dir),
                "manifest_path": rel(price_manifest),
                "cache_data_file_count": price_cache_files,
                "required_target_book_ticker_count": price_proof["book_ticker_count"],
                "verified_target_book_ticker_count": price_proof["verified_book_ticker_count"],
                "required_operating_ticker_count": required_price_tickers if refresh_context else None,
                "requested_ticker_count": requested_price_tickers,
                "coverage_ratio": round(price_coverage_ratio, 6),
                "verification": price_proof,
                "universe_refresh": universe_refresh,
            },
            "universe": {
                "tier": "proxy_until_historical_constituents_added",
                "status": "available" if has_target_books else "missing",
                "label": "proxy_large_cap_target_books",
            },
        },
        "actions": [asdict(action) for action in actions],
        "known_gaps": known_gaps,
        "daily_price_preparation": refresh_context,
    }


def build_manifest(
    args: argparse.Namespace,
    actions: list[CommandResult],
    latest_summary: dict[str, Any],
    coverage: dict[str, Any],
) -> dict[str, Any]:
    data_root = repo_path(args.data_root)
    paths = [
        data_root / "data_raw" / "free",
        data_root / "data_raw" / "free" / "sec",
        data_root / "data_raw" / "free" / "prices",
        data_root / "data_raw" / "free" / "macro",
        data_root / "data_raw" / "free" / "alpha_vantage" / "listing_status",
        data_root / "data_raw" / "free" / "fmp" / "earnings_calendar",
        data_root / "data_raw" / "free" / "universe_proxy",
        data_root / "data_pit" / "free",
        data_root / "data_pit" / "events",
        repo_path(args.price_cache),
        repo_path(args.manifest_dir),
    ]
    return {
        "schema_version": "free-data-lake-manifest-v1",
        "generated_at_utc": now_utc(),
        "repo_root": str(REPO_ROOT.resolve()),
        "pit_label": args.pit_label,
        "requested": {
            "latest_run": rel(repo_path(args.latest_run)),
            "sec_companyfacts": bool(args.sec_companyfacts),
            "av_listing_status": bool(args.listing_status),
            "fmp_earnings_calendar_history": bool(args.fmp_earnings_calendar),
            "fmp_earnings_calendar_start": args.fmp_earnings_start,
            "fmp_earnings_calendar_end": args.fmp_earnings_end,
            "macro_snapshot": not bool(args.skip_macro_snapshot),
            "price_mode": args.price_mode,
            "price_start": args.price_start,
            "universe_overlap_sessions": int(getattr(args, "universe_overlap_sessions", 0) or 0),
            "universe_files": [str(path) for path in (getattr(args, "universe_file", None) or [])],
            "max_price_tickers": int(args.max_price_tickers),
            "max_scored": int(args.max_scored),
            "required_downloads": bool(args.required_downloads),
        },
        "latest_run": latest_summary,
        "coverage": {
            "readiness": coverage.get("readiness"),
            "known_gaps": coverage.get("known_gaps", []),
        },
        "paths": [path_stats(path) for path in paths],
        "actions": [asdict(action) for action in actions],
    }


def run(args: argparse.Namespace) -> dict[str, Any]:
    for attr, default in {
        "listing_status": False,
        "fmp_earnings_calendar": False,
        "fmp_earnings_start": "2016-01-01",
        "fmp_earnings_end": "",
        "fmp_chunk_days": 31,
        "fmp_max_chunks": 0,
    }.items():
        if not hasattr(args, attr):
            setattr(args, attr, default)

    data_root = repo_path(args.data_root)
    output_dir = repo_path(args.output_dir)
    manifest_dir = repo_path(args.manifest_dir)
    pit_dir = data_root / "data_pit" / "free"
    raw_sec_dir = data_root / "data_raw" / "free" / "sec"
    raw_price_dir = data_root / "data_raw" / "free" / "prices"
    raw_macro_dir = data_root / "data_raw" / "free" / "macro" / "daily_snapshot"
    raw_universe_dir = data_root / "data_raw" / "free" / "universe_proxy"
    raw_listing_dir = data_root / "data_raw" / "free" / "alpha_vantage" / "listing_status"
    raw_fmp_calendar_dir = data_root / "data_raw" / "free" / "fmp" / "earnings_calendar"
    events_dir = data_root / "data_pit" / "events"
    cache_dir = repo_path(args.price_cache)

    for path in [
        output_dir,
        manifest_dir,
        pit_dir,
        events_dir,
        raw_sec_dir,
        raw_price_dir,
        raw_macro_dir,
        raw_listing_dir,
        raw_fmp_calendar_dir,
        raw_universe_dir,
        cache_dir,
    ]:
        path.mkdir(parents=True, exist_ok=True)

    latest_run = repo_path(args.latest_run)
    latest_summary = latest_run_summary(latest_run)
    actions: list[CommandResult] = []
    try:
        refresh_context = resolve_price_refresh_context(args)
    except DailyPricePreparationError as exc:
        write_json(output_dir / "daily_price_preflight.json", {"status": "BLOCKED", "blockers": [str(exc)],
            "production_mutation_allowed": False, "collection_started": False})
        raise
    if refresh_context:
        write_json(output_dir / "daily_price_preflight.json", refresh_context)

    if args.sec_companyfacts:
        command = [
            sys.executable,
            str(REPO_ROOT / "tools" / "refresh_companyfacts_bulk.py"),
            "--base-dir",
            str(raw_sec_dir),
            "--max-age-days",
            str(args.sec_max_age_days),
        ]
        if args.required_downloads:
            command.append("--required")
        actions.append(run_command("sec_companyfacts", command, required=args.required_downloads))

    if args.listing_status:
        command = [
            sys.executable,
            str(REPO_ROOT / "tools" / "collect_alphavantage_listing_status.py"),
            "--raw-dir",
            str(raw_listing_dir),
            "--output",
            str(pit_dir / "av_listing_status.parquet"),
            "--summary",
            str(output_dir / "listing_status_summary.json"),
        ]
        actions.append(run_command("av_listing_status", command, required=False))

    if args.fmp_earnings_calendar:
        command = [
            sys.executable,
            str(REPO_ROOT / "tools" / "collect_fmp_earnings_calendar_history.py"),
            "--start",
            args.fmp_earnings_start,
            "--chunk-days",
            str(args.fmp_chunk_days),
            "--max-chunks",
            str(args.fmp_max_chunks),
            "--raw-dir",
            str(raw_fmp_calendar_dir),
            "--output",
            str(events_dir / "earnings_calendar_history.parquet"),
            "--summary",
            str(output_dir / "fmp_earnings_calendar_summary.json"),
        ]
        if args.fmp_earnings_end:
            command += ["--end", args.fmp_earnings_end]
        actions.append(run_command("fmp_earnings_calendar_history", command, required=False))

    if not args.skip_macro_snapshot:
        command = [
            sys.executable,
            str(REPO_ROOT / "tools" / "macro_daily_snapshot.py"),
            "--out-dir",
            str(raw_macro_dir),
        ]
        actions.append(run_command("macro_snapshot", command, required=False))

    if args.price_mode != "none":
        books = requested_price_books(args)
        missing_books = [str(path) for path in books if not path.exists()]
        if missing_books:
            actions.append(
                CommandResult(
                    name="price_cache",
                    command=[],
                    exit_code=0,
                    status="skipped_missing_books",
                    required=False,
                    stdout_tail="\n".join(missing_books),
                )
            )
        else:
            command = [
                sys.executable,
                str(REPO_ROOT / "tools" / "build_replay_price_cache.py"),
                "--books",
                *(str(book) for book in books),
                "--scored",
                str(latest_run / "scored_latest.csv"),
                "--max-scored",
                "0" if refresh_context else str(args.max_scored),
                "--output-dir",
                str(cache_dir),
                "--start",
                args.price_start,
                "--batch-size",
                str(args.batch_size),
            ]
            if int(args.max_price_tickers) > 0:
                command += ["--max-tickers", str(args.max_price_tickers)]
            if refresh_context:
                verify_price_refresh_inputs(refresh_context)
                command += daily_price_options(refresh_context)
            if args.price_mode == "dry_run":
                command.append("--dry-run")
            if args.price_mode == "universe":
                # Same overlap check for book tickers; otherwise a fresh but
                # stitched book file would be skipped by the universe pass.
                command += ["--overlap-sessions", str(args.universe_overlap_sessions)]
            # Target-book tickers first, exactly as before, so the operating
            # book re-valuation never waits behind the whole universe.
            actions.append(
                run_command(
                    "price_cache",
                    command,
                    required=args.required_downloads and args.price_mode in {"target_books", "universe"},
                )
            )
            if args.price_mode == "universe":
                universe_files = ([Path(path) for path in refresh_context["universe_files"]]
                                  if refresh_context else universe_price_files(args, latest_run))
                book_proof = bound_price_coverage(
                    books, cache_dir, cache_dir / REPLAY_PRICE_MANIFEST, actions, refresh_context=refresh_context
                )
                if not book_proof["ready"]:
                    actions.append(
                        CommandResult(
                            name="universe_price_cache",
                            command=[],
                            exit_code=0,
                            status="skipped_unverified_target_books",
                            required=False,
                            stdout_tail=json.dumps(book_proof, sort_keys=True),
                        )
                    )
                elif not universe_files:
                    actions.append(
                        CommandResult(
                            name="universe_price_cache",
                            command=[],
                            exit_code=0,
                            status="skipped_missing_universe",
                            required=False,
                            stdout_tail="no scored_latest.csv, candidate_replay_book.csv or --universe-file",
                        )
                    )
                else:
                    actions.append(
                        run_command(
                            "universe_price_cache",
                            universe_price_command(
                                args,
                                books=books,
                                universe_files=universe_files,
                                cache_dir=cache_dir,
                                refresh_context=refresh_context,
                            ),
                            required=False,
                        )
                    )
            copy_price_manifest(cache_dir, raw_price_dir)

    coverage = build_coverage_audit(args, actions, latest_summary, refresh_context=refresh_context)
    manifest = build_manifest(args, actions, latest_summary, coverage)

    coverage_path = pit_dir / "coverage_audit.json"
    manifest_path = manifest_dir / "latest_manifest.json"
    summary_path = output_dir / "summary.json"
    write_json(coverage_path, coverage)
    write_json(manifest_path, manifest)
    write_json(summary_path, {"manifest": manifest, "coverage": coverage})

    print(json.dumps({"summary": rel(summary_path), "manifest": rel(manifest_path), "coverage": rel(coverage_path), "readiness": coverage["readiness"]}, indent=2))
    return {"manifest": manifest, "coverage": coverage}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--latest-run", default=DEFAULT_LATEST_RUN)
    parser.add_argument("--data-root", default=".")
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--manifest-dir", default=DEFAULT_MANIFEST_DIR)
    parser.add_argument("--price-cache", default="cache_prices")
    parser.add_argument("--pit-label", default=DEFAULT_PIT_LABEL, choices=["pit_safe", "pit_proxy_universe", "research_proxy"])
    parser.add_argument("--sec-companyfacts", action="store_true")
    parser.add_argument("--sec-max-age-days", type=float, default=7.0)
    parser.add_argument("--listing-status", action="store_true", help="collect Alpha Vantage active/delisted listing lifecycle reference data")
    parser.add_argument("--fmp-earnings-calendar", action="store_true", help="collect FMP earnings calendar history as a vendor snapshot")
    parser.add_argument("--fmp-earnings-start", default="2016-01-01")
    parser.add_argument("--fmp-earnings-end", default="")
    parser.add_argument("--fmp-chunk-days", type=int, default=31)
    parser.add_argument("--fmp-max-chunks", type=int, default=0, help="0 = all chunks")
    parser.add_argument("--skip-macro-snapshot", action="store_true")
    parser.add_argument(
        "--price-mode",
        choices=["none", "dry_run", "target_books", "universe"],
        default="dry_run",
        help="universe = target books first, then every scored ticker plus benchmark/sector/macro ETFs (incremental, own manifest)",
    )
    parser.add_argument("--universe-file", action="append", default=[], help="extra CSV/parquet ticker list for --price-mode universe")
    parser.add_argument("--daily-price-refresh", action="store_true", help="opt-in current session price preparation; requires explicit account/state inputs")
    parser.add_argument("--price-refresh-through-date", default="", help="assert the existing market gate's latest completed session; never forces a date")
    parser.add_argument("--price-book", action="append", default=[], help="explicit daily target book; defaults retain existing latest-run books")
    parser.add_argument("--price-account", action="append", default=[], help="explicit daily account JSON; repeat for each account")
    parser.add_argument("--price-state-dir", default="", help="restored account/pending input directory; read only")
    parser.add_argument("--universe-overlap-sessions", type=int, default=10)
    parser.add_argument("--universe-batch-size", type=int, default=100)
    parser.add_argument("--price-start", default="2016-01-01")
    parser.add_argument("--max-price-tickers", type=int, default=80)
    parser.add_argument("--max-scored", type=int, default=250)
    parser.add_argument("--batch-size", type=int, default=40)
    parser.add_argument("--required-downloads", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        result = run(args)
    except DailyPricePreparationError as exc:
        print(json.dumps({"status": "BLOCKED", "blockers": [str(exc)], "production_mutation_allowed": False}))
        return 2
    if daily_price_requested(args):
        proof = result["coverage"]["sources"]["prices"]
        if not proof["verification"]["current_session_certified"]:
            return 2
        if args.price_mode == "universe" and not proof["universe_refresh"]["coverage_verified"]:
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
