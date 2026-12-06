#!/usr/bin/env python3
"""Smoke checks for free data lake bootstrap without network downloads."""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import tools.run_free_data_lake_bootstrap as bootstrap  # noqa: E402
from tools import build_replay_price_cache as replay_prices  # noqa: E402
from tools.run_free_data_lake_bootstrap import run  # noqa: E402


def test_free_data_lake_bootstrap_dry_run_outputs_manifest() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        latest = root / "latest"
        reports = latest / "reports"
        reports.mkdir(parents=True)

        pd.DataFrame(
            [
                {"ticker": "NVDA", "rebalance_date": "2026-03-31", "weight": 0.05},
                {"ticker": "MSFT", "rebalance_date": "2026-03-31", "weight": 0.04},
            ]
        ).to_csv(reports / "main_monthly_weights.csv", index=False)
        pd.DataFrame(
            [
                {"ticker": "NVDA", "rebalance_date": "2026-03-31", "weight": 0.45},
            ]
        ).to_csv(reports / "concentrated_strategy_holdings.csv", index=False)
        pd.DataFrame(
            [
                {"ticker": "NVDA", "score": 10.0},
                {"ticker": "MSFT", "score": 9.0},
            ]
        ).to_csv(latest / "scored_latest.csv", index=False)
        (latest / "backtest_metrics.json").write_text('{"cagr":0.2,"sharpe":1.0,"max_drawdown":-0.2}\n', encoding="utf-8")
        (latest / "concentrated_backtest_metrics.json").write_text('{"cagr":0.3,"sharpe":1.1,"max_drawdown":-0.3}\n', encoding="utf-8")

        args = argparse.Namespace(
            latest_run=str(latest),
            data_root=str(root),
            output_dir=str(root / "outputs" / "free_data_lake_bootstrap"),
            manifest_dir=str(root / "manifests" / "free_data"),
            price_cache=str(root / "cache_prices"),
            pit_label="pit_proxy_universe",
            sec_companyfacts=False,
            sec_max_age_days=7.0,
            skip_macro_snapshot=True,
            price_mode="dry_run",
            price_start="2020-01-01",
            max_price_tickers=10,
            max_scored=5,
            batch_size=2,
            required_downloads=False,
        )
        payload = run(args)
        assert payload["coverage"]["pit_label"] == "pit_proxy_universe"
        assert payload["coverage"]["sources"]["universe"]["status"] == "available"
        assert (root / "manifests" / "free_data" / "latest_manifest.json").exists()
        assert (root / "data_pit" / "free" / "coverage_audit.json").exists()
        price_manifest = root / "data_raw" / "free" / "prices" / "replay_price_cache_manifest.json"
        assert price_manifest.exists()
        price_payload = json.loads(price_manifest.read_text(encoding="utf-8"))
        assert price_payload["status"] == "dry_run"


def write_latest_run(latest: Path, *, scored: bool = True) -> None:
    reports = latest / "reports"
    reports.mkdir(parents=True)
    pd.DataFrame(
        [{"ticker": "NVDA", "rebalance_date": "2026-03-31", "weight": 0.05}]
    ).to_csv(reports / "main_monthly_weights.csv", index=False)
    pd.DataFrame(
        [{"ticker": "NVDA", "rebalance_date": "2026-03-31", "weight": 0.45}]
    ).to_csv(reports / "concentrated_strategy_holdings.csv", index=False)
    if scored:
        pd.DataFrame({"ticker": ["NVDA", "MSFT", "AAPL"], "score": [3.0, 2.0, 1.0]}).to_csv(
            latest / "scored_latest.csv", index=False
        )


def universe_bootstrap_args(root: Path, latest: Path, **overrides: object) -> argparse.Namespace:
    values = dict(
        latest_run=str(latest),
        data_root=str(root),
        output_dir=str(root / "outputs" / "free_data_lake_bootstrap"),
        manifest_dir=str(root / "manifests" / "free_data"),
        price_cache=str(root / "cache_prices"),
        pit_label="pit_proxy_universe",
        sec_companyfacts=False,
        sec_max_age_days=7.0,
        skip_macro_snapshot=True,
        price_mode="universe",
        price_start="2016-01-01",
        max_price_tickers=80,
        max_scored=250,
        batch_size=40,
        required_downloads=False,
        universe_file=[],
        universe_overlap_sessions=10,
        universe_batch_size=100,
    )
    values.update(overrides)
    return argparse.Namespace(**values)


def capture_commands(monkey_target: dict[str, list[list[str]]]):
    def fake_run_command(name: str, command: list[str], required: bool) -> bootstrap.CommandResult:
        monkey_target.setdefault(name, []).append(list(command))
        if name == "price_cache":
            write_bound_price_manifest(
                Path(option_values(command, "--output-dir")[0]),
                [Path(path) for path in option_values(command, "--books")],
            )
        return bootstrap.CommandResult(
            name=name, command=command, exit_code=0, status="passed", required=required, stdout_tail=""
        )

    return fake_run_command


def option_values(command: list[str], option: str) -> list[str]:
    values: list[str] = []
    for index, token in enumerate(command):
        if token == option:
            for value in command[index + 1 :]:
                if value.startswith("--"):
                    break
                values.append(value)
    return values


def write_bound_price_manifest(cache: Path, books: list[Path], *, missing: set[str] | None = None) -> dict:
    cache.mkdir(parents=True, exist_ok=True)
    tickers, _, _ = replay_prices.collect_book_tickers(books)
    files = {}
    for ticker in sorted(tickers - (missing or set())):
        path = cache / replay_prices.px_cache_name(ticker)
        pd.DataFrame(
            {"Close": [100.0, 101.0], "Adj Close": [100.0, 101.0]},
            index=pd.to_datetime(["2026-03-30", "2026-03-31"]),
        ).to_parquet(path)
        files[ticker] = {"file": path.name, "bytes": path.stat().st_size, "sha256": replay_prices.sha256_file(path)}
    payload = {
        "schema_version": "run287-replay-price-cache-manifest-v2",
        "status": "already_cached", "failed_count": 0, "failed": [],
        "ticker_count": len(tickers), "book_ticker_count": len(tickers),
        "refresh_through_date": "", "cache_files": files,
        "book_inputs": [{"path": str(book), "bytes": book.stat().st_size, "sha256": replay_prices.sha256_file(book)} for book in books],
        "review_only": True, "production_mutation_allowed": False, "live_trading_enabled": False,
    }
    bootstrap.write_json(cache / bootstrap.REPLAY_PRICE_MANIFEST, payload)
    return payload


def coverage_fixture(root: Path) -> tuple[argparse.Namespace, list[Path], Path, dict]:
    latest = root / "latest"
    write_latest_run(latest)
    args = universe_bootstrap_args(root, latest, price_mode="none")
    books = bootstrap.target_book_paths(latest)
    cache = Path(args.price_cache)
    payload = write_bound_price_manifest(cache, books)
    return args, books, cache, payload


def coverage_for(args: argparse.Namespace, cache: Path, payload: dict, actions=None) -> dict:
    bootstrap.write_json(cache / bootstrap.REPLAY_PRICE_MANIFEST, payload)
    bootstrap.copy_price_manifest(cache, Path(args.data_root) / "data_raw/free/prices")
    return bootstrap.build_coverage_audit(args, actions or [], bootstrap.latest_run_summary(Path(args.latest_run)))


def test_coverage_binds_requested_books_not_directory_count() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        args, books, cache, payload = coverage_fixture(Path(tmp))
        for index in range(3):
            pd.DataFrame({"Close": [10.0]}, index=pd.to_datetime(["2026-03-31"])).to_parquet(cache / f"unrelated{index}.parquet")
        # Historical proxy data remains usable with unrelated files present;
        # it does not certify today's close or historical PIT.
        valid = coverage_for(args, cache, payload)
        assert valid["readiness"] == "ready_for_proxy_replay", valid
        assert valid["sources"]["prices"]["coverage_ratio"] == 1.0, valid
        assert valid["sources"]["prices"]["cache_data_file_count"] == 4, valid
        assert valid["sources"]["prices"]["verification"]["current_session_certified"] is False
        required = cache / replay_prices.px_cache_name("NVDA")
        required.unlink()
        payload.update(status="blocked_missing_required_through_date", cache_files={}, refresh_through_exact_coverage=False)
        invalid = coverage_for(args, cache, payload)
        prices = invalid["sources"]["prices"]
        assert invalid["readiness"] == "manifest_only", invalid
        assert prices["required_target_book_ticker_count"] == 1 and prices["coverage_ratio"] == 0.0, prices
        assert prices["status"] == "unverified", prices
        assert prices["verification"]["missing_required_sample"] == ["NVDA"], prices


def test_coverage_refuses_stale_book_or_changed_cache_bytes() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        args, books, cache, payload = coverage_fixture(Path(tmp))
        before = books[0].read_bytes()
        books[0].write_bytes(before + b"\n")
        result = coverage_for(args, cache, payload)
        assert result["readiness"] == "manifest_only", result
        assert "price_manifest_book_inputs_mismatch" in result["known_gaps"], result
        books[0].write_bytes(before)
        path = cache / replay_prices.px_cache_name("NVDA")
        frame = pd.read_parquet(path)
        frame.iloc[-1, 0] = 999.0
        frame.to_parquet(path)
        result = coverage_for(args, cache, payload)
        assert result["readiness"] == "manifest_only", result
        assert "price_manifest_or_cache_integrity_invalid" in result["known_gaps"], result


def test_coverage_refuses_failed_dry_or_invalid_price_evidence() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        args, books, cache, payload = coverage_fixture(Path(tmp))
        for delta in ({"status": "dry_run"}, {"status": "blocked_missing_required_through_date"},
                      {"failed_count": 1}, {"failed_count": None}, {"book_ticker_count": 2},
                      {"book_inputs": []}, {"cache_files": []}):
            result = coverage_for(args, cache, {**payload, **delta})
            assert result["readiness"] == "manifest_only", (delta, result)
        # Matching hashes of a Parquet containing no usable closes are still
        # not price observations.
        path = cache / replay_prices.px_cache_name("NVDA")
        pd.DataFrame({"Close": [float("nan")], "Adj Close": [float("nan")]},
                     index=pd.to_datetime(["2026-03-31"])).to_parquet(path)
        payload["cache_files"]["NVDA"].update(bytes=path.stat().st_size, sha256=replay_prices.sha256_file(path))
        result = coverage_for(args, cache, payload)
        assert result["readiness"] == "manifest_only", result
        assert result["sources"]["prices"]["verification"]["invalid_required_sample"] == ["NVDA"], result


def test_coverage_keeps_explicit_session_checks() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        args, books, cache, payload = coverage_fixture(Path(tmp))
        payload.update(refresh_through_date="2026-03-31", refresh_through_exact_coverage=True,
                       refresh_through_missing_tickers=[], refresh_through_ticker_count=1,
                       refresh_through_exact_ticker_count=1)
        assert coverage_for(args, cache, payload)["readiness"] == "ready_for_proxy_replay"
        payload["refresh_through_date"] = "2026-04-01"
        assert coverage_for(args, cache, payload)["readiness"] == "manifest_only"


def test_coverage_requires_real_session_dates_and_price_values() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        args, books, cache, payload = coverage_fixture(Path(tmp))
        path = cache / replay_prices.px_cache_name("NVDA")
        dated = pd.to_datetime(["2026-03-30", "2026-03-31"])
        invalid_frames = [
            pd.DataFrame({"Close": [100.0, 101.0], "Adj Close": [100.0, 101.0]}),
            pd.DataFrame({"Close": [100.0, 101.0]}, index=[dated[0], dated[0]]),
            pd.DataFrame({"Close": [True, True]}, index=dated),
            pd.DataFrame({"Close": dated}, index=dated),
            pd.DataFrame({"Close": pd.to_timedelta([1, 2], unit="D")}, index=dated),
        ]
        for frame in invalid_frames:
            frame.to_parquet(path)
            payload["cache_files"]["NVDA"].update(bytes=path.stat().st_size, sha256=replay_prices.sha256_file(path))
            result = coverage_for(args, cache, payload)
            assert result["readiness"] == "manifest_only", result
            assert result["sources"]["prices"]["verification"]["invalid_required_sample"] == ["NVDA"], result


def test_universe_never_follows_failed_or_partial_books() -> None:
    original = bootstrap.run_command
    try:
        for exit_code, delta in ((2, {}), (0, {"failed_count": 1}),
                                 (0, {"status": "dry_run"}), (0, {"cache_files": {}})):
            with tempfile.TemporaryDirectory() as tmp:
                args, books, cache, payload = coverage_fixture(Path(tmp))
                args.price_mode = "universe"
                payload.update(delta)
                bootstrap.write_json(cache / bootstrap.REPLAY_PRICE_MANIFEST, payload)
                calls: list[str] = []
                def fake_run_command(name, command, required):
                    calls.append(name)
                    return bootstrap.CommandResult(name, command, exit_code,
                                                   "failed" if exit_code else "passed", required, "")
                bootstrap.run_command = fake_run_command
                result = run(args)
                assert calls == ["price_cache"], (exit_code, delta, calls)
                assert result["coverage"]["readiness"] == "manifest_only", result
                assert result["manifest"]["actions"][-1]["status"] == "skipped_unverified_target_books"
    finally:
        bootstrap.run_command = original


def test_universe_cannot_hide_a_changed_book_cache_after_first_pass() -> None:
    original = bootstrap.run_command
    try:
        with tempfile.TemporaryDirectory() as tmp:
            args, books, cache, payload = coverage_fixture(Path(tmp))
            args.price_mode = "universe"
            calls: list[str] = []
            def fake_run_command(name, command, required):
                calls.append(name)
                if name == "universe_price_cache":
                    path = cache / replay_prices.px_cache_name("NVDA")
                    frame = pd.read_parquet(path)
                    frame.iloc[-1, 1] = 999.0
                    frame.to_parquet(path)
                return bootstrap.CommandResult(name, command, 0, "passed", required, "")
            bootstrap.run_command = fake_run_command
            result = run(args)
            assert calls == ["price_cache", "universe_price_cache"], calls
            assert result["coverage"]["readiness"] == "manifest_only", result
            assert "price_manifest_or_cache_integrity_invalid" in result["coverage"]["known_gaps"]
    finally:
        bootstrap.run_command = original


def test_optional_broad_failure_preserves_verified_book_scope() -> None:
    original = bootstrap.run_command
    try:
        for broad_rc in (0, 2):
            with tempfile.TemporaryDirectory() as tmp:
                args, books, cache, payload = coverage_fixture(Path(tmp))
                args.price_mode = "universe"
                def fake_run_command(name, command, required):
                    rc = broad_rc if name == "universe_price_cache" else 0
                    if name == "universe_price_cache":
                        bootstrap.write_json(cache / bootstrap.UNIVERSE_PRICE_MANIFEST,
                                             {"status": "completed", "failed_count": 1})
                    return bootstrap.CommandResult(name, command, rc, "failed" if rc else "passed", required, "")
                bootstrap.run_command = fake_run_command
                result = run(args)
                prices = result["coverage"]["sources"]["prices"]
                assert result["coverage"]["readiness"] == "ready_for_proxy_replay", result
                assert prices["verification"]["scope"] == "target_books_only", prices
                assert prices["universe_refresh"]["failed_count"] == 1, prices
                assert prices["universe_refresh"]["coverage_verified"] is False, prices
                assert any("broad universe refresh incomplete" in gap for gap in result["coverage"]["known_gaps"])
    finally:
        bootstrap.run_command = original


def test_universe_price_mode_runs_books_then_universe() -> None:
    original = bootstrap.run_command
    calls: dict[str, list[list[str]]] = {}
    bootstrap.run_command = capture_commands(calls)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            latest = root / "latest"
            write_latest_run(latest)
            extra = root / "extra.csv"
            pd.DataFrame({"ticker": ["TSM"]}).to_csv(extra, index=False)
            run(universe_bootstrap_args(root, latest, universe_file=[str(extra)]))
    finally:
        bootstrap.run_command = original
    assert list(calls) == ["price_cache", "universe_price_cache"], list(calls)
    books_command = calls["price_cache"][0]
    assert option_values(books_command, "--overlap-sessions") == ["10"]
    assert "--manifest-name" not in books_command
    assert option_values(books_command, "--max-tickers") == ["80"]
    universe_command = calls["universe_price_cache"][0]
    assert option_values(universe_command, "--manifest-name") == ["universe_price_cache_manifest.json"]
    assert option_values(universe_command, "--overlap-sessions") == ["10"]
    assert option_values(universe_command, "--batch-size") == ["100"]
    assert "--max-tickers" not in universe_command
    assert "--scored" not in universe_command
    universe_files = [Path(value).name for value in option_values(universe_command, "--universe-file")]
    assert universe_files == ["scored_latest.csv", "extra.csv"], universe_files
    required = set(option_values(universe_command, "--required-tickers"))
    assert {"^GSPC", "SPY", "QQQ", "IWB", "XLK", "XLE", "SOXX", "GLD", "USO"} <= required, required


def test_universe_price_mode_without_universe_skips_second_pass() -> None:
    original = bootstrap.run_command
    calls: dict[str, list[list[str]]] = {}
    bootstrap.run_command = capture_commands(calls)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            latest = root / "latest"
            write_latest_run(latest, scored=False)
            payload = run(universe_bootstrap_args(root, latest))
    finally:
        bootstrap.run_command = original
    assert list(calls) == ["price_cache"], list(calls)
    actions = payload["manifest"].get("actions") or []
    statuses = {row.get("name"): row.get("status") for row in actions if isinstance(row, dict)}
    assert statuses.get("universe_price_cache") == "skipped_missing_universe", statuses
    assert payload["coverage"]["readiness"] == "ready_for_proxy_replay", payload
    assert payload["coverage"]["sources"]["prices"]["verification"]["scope"] == "target_books_only"


def test_universe_extra_tickers_cover_engine_macro_prices() -> None:
    from r1000_config import MACRO_PRICE_TICKERS

    assert set(MACRO_PRICE_TICKERS.values()) <= set(bootstrap.UNIVERSE_EXTRA_TICKERS)
    assert "^GSPC" in bootstrap.UNIVERSE_EXTRA_TICKERS


def main() -> int:
    test_free_data_lake_bootstrap_dry_run_outputs_manifest()
    test_universe_price_mode_runs_books_then_universe()
    test_universe_price_mode_without_universe_skips_second_pass()
    test_universe_extra_tickers_cover_engine_macro_prices()
    test_coverage_binds_requested_books_not_directory_count()
    test_coverage_refuses_stale_book_or_changed_cache_bytes()
    test_coverage_refuses_failed_dry_or_invalid_price_evidence()
    test_coverage_keeps_explicit_session_checks()
    test_coverage_requires_real_session_dates_and_price_values()
    test_universe_never_follows_failed_or_partial_books()
    test_universe_cannot_hide_a_changed_book_cache_after_first_pass()
    test_optional_broad_failure_preserves_verified_book_scope()
    print("free data lake bootstrap smoke passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
