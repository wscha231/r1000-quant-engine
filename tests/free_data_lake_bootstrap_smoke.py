#!/usr/bin/env python3
"""Smoke checks for free data lake bootstrap without network downloads."""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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


class DailyPriceContractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.latest = self.root / "latest"
        write_latest_run(self.latest)
        self.account = self.root / "main_account.json"
        self.account.write_text(json.dumps({"positions": [{"ticker": "HELD", "shares": 1}]}))
        self.state = self.root / "state"
        (self.state / "main").mkdir(parents=True)
        (self.state / "main/account_state_latest.json").write_bytes(self.account.read_bytes())
        pd.DataFrame({"ticker": ["PEND"], "pending_status": ["PENDING_NEXT_CLOSE"]}).to_csv(
            self.state / "main/pending_orders.csv", index=False)
        self.args = universe_bootstrap_args(self.root, self.latest, daily_price_refresh=True,
            price_refresh_through_date="2026-12-04", price_account=[str(self.account)],
            price_state_dir=str(self.state), price_book=[], price_start="2026-12-01", max_price_tickers=1)
        self.gate = {"ready": True, "status": "READY_COMPLETED_SESSION", "calendar": "NYSE",
            "forced": False, "session_date": "2026-12-04", "latest_completed_session_date": "2026-12-04"}

    def quiet_run(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return run(self.args)

    def test_daily_stale_gate_blocks_before_any_collection(self):
        calls = {}
        with patch('tools.run_daily_market_session_gate.evaluate_market_session',
                   return_value={**self.gate, "ready": False, "status": "SKIP_STALE_SESSION"}), \
             patch.object(bootstrap, 'run_command', capture_commands(calls)):
            try:
                self.quiet_run()
            except ValueError:
                pass
        self.assertEqual(calls, {}, "daily session refusal must precede both price passes")

    def test_daily_book_and_universe_get_same_exact_session(self):
        calls = {}
        # A legacy manifest is sufficient to reproduce the missing options;
        # the post-fix integration test below uses the real lower producer.
        with patch('tools.run_daily_market_session_gate.evaluate_market_session', return_value=self.gate), \
             patch.object(bootstrap, 'run_command', capture_commands(calls)):
            self.quiet_run()
        command = calls["price_cache"][0]
        self.assertEqual(option_values(command, "--refresh-through-date"), ["2026-12-04"])
        self.assertEqual(option_values(command, "--refresh-stale-days"), ["-1"])


    def real_producer(self, *, after_book=None, fail_broad=False, provider_frames=None):
        calls, downloads, book_hashes = {}, [], {}
        def provider(tickers, start, end):
            downloads.append(list(tickers))
            frames = {ticker: pd.DataFrame({"Open": [99., 100.], "High": [101., 102.],
                "Low": [98., 99.], "Close": [100., 101.], "Adj Close": [100., 101.], "Volume": [1000., 1100.]},
                index=pd.to_datetime(["2026-12-03", "2026-12-04"])) for ticker in tickers}
            frames.update({ticker: frame.copy() for ticker, frame in (provider_frames or {}).items() if ticker in frames})
            return frames, {"provider": "offline_fixture"}
        def execute(name, command, required):
            calls.setdefault(name, []).append(command)
            if name == "universe_price_cache" and fail_broad:
                return bootstrap.CommandResult(name, command, 2, "failed", required, "fixture broad failure")
            with patch.object(sys, 'argv', [command[1], *command[2:]]):
                lower_args = replay_prices.parse_args()
            payload = replay_prices.run(lower_args, download_fn=provider)
            if name == "price_cache":
                book_hashes.update({ticker: row["sha256"] for ticker, row in payload["cache_files"].items()})
                if after_book:
                    after_book(payload)
            code = replay_prices.exit_code_for_payload(payload)
            return bootstrap.CommandResult(name, command, code, "passed" if code == 0 else "failed", required, "offline real producer")
        return execute, calls, downloads, book_hashes

    def test_daily_books_refuse_invalid_provider_closes(self):
        dates = pd.to_datetime(["2026-12-03", "2026-12-04"])
        cases = {
            "adjusted_only": {"Adj Close": [99.0, 100.0]},
            "missing_raw_on_session": {"Close": [100.0, float("nan")], "Adj Close": [99.0, 100.0]},
            "boolean_raw": {"Close": [100.0, True], "Adj Close": [99.0, 100.0]},
            "boolean_adjusted": {"Close": [100.0, 101.0], "Adj Close": [99.0, True]},
        }
        self.args.price_mode = "target_books"
        for name, columns in cases.items():
            with self.subTest(name=name):
                cache = self.root / name
                cache.mkdir()
                self.args.price_cache = str(cache)
                existing = cache / replay_prices.px_cache_name("NVDA")
                pd.DataFrame({"Close": [100.0], "Adj Close": [99.0]}, index=dates[:1]).to_parquet(existing)
                original = existing.read_bytes()
                execute, calls, _, _ = self.real_producer(provider_frames={"NVDA": pd.DataFrame(columns, index=dates)})
                with patch('tools.run_daily_market_session_gate.evaluate_market_session', return_value=self.gate), \
                     patch.object(bootstrap, 'run_command', execute):
                    result = self.quiet_run()
                verification = result["coverage"]["sources"]["prices"]["verification"]
                self.assertFalse(verification["current_session_certified"])
                self.assertEqual(list(calls), ["price_cache"])
                self.assertEqual(existing.read_bytes(), original)

    def test_daily_modes_refetch_retained_adjusted_only_close(self):
        dates = pd.to_datetime(["2026-12-03", "2026-12-04"])
        for mode in ("target_books", "universe"):
            with self.subTest(mode=mode):
                cache = self.root / mode
                cache.mkdir()
                self.args.price_cache = str(cache)
                self.args.price_mode = mode
                existing = cache / replay_prices.px_cache_name("NVDA")
                pd.DataFrame({"Close": [100.0, float("nan")], "Adj Close": [100.0, 101.0]}, index=dates).to_parquet(existing)
                execute, _, downloads, _ = self.real_producer()
                with patch('tools.run_daily_market_session_gate.evaluate_market_session', return_value=self.gate), \
                     patch.object(bootstrap, 'run_command', execute):
                    result = self.quiet_run()
                self.assertIn("NVDA", set().union(*map(set, downloads)))
                self.assertTrue(result["coverage"]["sources"]["prices"]["verification"]["current_session_certified"])
                self.assertEqual(pd.read_parquet(existing)["Close"].tolist(), [100.0, 101.0])

    def test_legacy_merge_keeps_adjusted_only_observation_without_filling_raw(self):
        dates = pd.to_datetime(["2026-12-03", "2026-12-04"])
        existing = pd.DataFrame({"Close": [100.0], "Adj Close": [99.0]}, index=dates[:1])
        provider = pd.DataFrame({"Adj Close": [100.0]}, index=dates[1:])
        merged = replay_prices.merge_price_history(existing, provider)
        self.assertEqual(merged.at[dates[1], "Adj Close"], 100.0)
        self.assertTrue(pd.isna(merged.at[dates[1], "Close"]))

    def test_real_two_passes_bind_exact_union_and_do_not_redownload_current_books(self):
        main_book = self.latest / "reports/main_monthly_weights.csv"
        pd.DataFrame({"ticker": ["OLD", "NVDA"], "rebalance_date": ["2026-02-27", "2026-03-31"], "weight": [1., 1.]}).to_csv(main_book, index=False)
        cache = Path(self.args.price_cache)
        cache.mkdir()
        pd.DataFrame({"Open": [99.], "High": [101.], "Low": [98.], "Close": [100.],
                      "Adj Close": [100.], "Volume": [1000.]}, index=pd.to_datetime(["2026-12-03"])).to_parquet(
                          cache / replay_prices.px_cache_name("NVDA"))
        execute, calls, downloads, book_hashes = self.real_producer()
        with patch('tools.run_daily_market_session_gate.evaluate_market_session', return_value=self.gate) as gate, \
             patch.object(bootstrap, 'run_command', execute):
            result = self.quiet_run()
        self.assertEqual(gate.call_count, 1)
        self.assertFalse(gate.call_args.kwargs["force"])
        self.assertEqual(list(calls), ["price_cache", "universe_price_cache"])
        for name in calls:
            command = calls[name][0]
            self.assertEqual(option_values(command, "--refresh-through-date"), ["2026-12-04"])
            self.assertEqual(option_values(command, "--refresh-stale-days"), ["-1"])
            self.assertEqual(option_values(command, "--account"), [str(self.account)])
            self.assertIn("--exact-operating-universe", command)
        self.assertTrue({"NVDA", "HELD", "PEND"} <= set(downloads[0]))
        self.assertNotIn("OLD", set().union(*map(set, downloads)))
        self.assertFalse(set(downloads[0]) & set().union(*map(set, downloads[1:])))
        for ticker, digest in book_hashes.items():
            self.assertEqual(replay_prices.sha256_file(cache / replay_prices.px_cache_name(ticker)), digest)
        prices = result["coverage"]["sources"]["prices"]
        self.assertTrue(prices["verification"]["current_session_certified"])
        self.assertTrue(prices["universe_refresh"]["coverage_verified"])
        self.assertEqual(result["coverage"]["readiness"], "ready_for_daily_price_preparation")
        self.assertFalse(result["coverage"]["daily_price_preparation"]["state_authority_verified"])
        self.assertEqual(prices["required_target_book_ticker_count"], 1)
        self.assertGreater(prices["required_operating_ticker_count"], self.args.max_price_tickers)

    def test_real_calendar_and_requested_date_assertion(self):
        context = bootstrap.resolve_price_refresh_context(self.args, now_utc="2026-12-04T23:00:00Z")
        self.assertEqual(context["session_date"], "2026-12-04")
        self.assertFalse(context["market_gate"]["forced"])
        for requested in ("2026-12-03", "2026-12-05", "2026-12-07", "2026-12-4"):
            with self.subTest(requested=requested):
                self.args.price_refresh_through_date = requested
                with self.assertRaises(ValueError):
                    bootstrap.resolve_price_refresh_context(self.args, now_utc="2026-12-04T23:00:00Z")
        self.args.price_refresh_through_date = "2026-12-04"
        for when in ("2026-12-04T21:10:00Z", "2026-12-06T01:00:00Z"):
            with self.assertRaises(ValueError):
                bootstrap.resolve_price_refresh_context(self.args, now_utc=when)

    def test_missing_or_corrupt_accounts_and_pending_cannot_be_empty_union(self):
        for raw in ("not json", '{"positions": {}}', '{"positions": [{"ticker": "HELD", "shares": "NaN"}]}'):
            self.account.write_text(raw)
            with patch('tools.run_daily_market_session_gate.evaluate_market_session', return_value=self.gate), \
                 patch.object(bootstrap, 'run_command') as runner:
                with self.assertRaises(ValueError):
                    self.quiet_run()
                runner.assert_not_called()
        self.account.unlink()
        with patch('tools.run_daily_market_session_gate.evaluate_market_session', return_value=self.gate):
            with self.assertRaises(ValueError):
                self.quiet_run()
        self.account.write_text('{"positions": []}')
        (self.state / "main/pending_orders.csv").unlink()
        with patch('tools.run_daily_market_session_gate.evaluate_market_session', return_value=self.gate):
            with self.assertRaises(ValueError):
                self.quiet_run()

    def test_same_ticker_account_byte_change_after_books_blocks_broad(self):
        def mutate(payload):
            self.account.write_text(json.dumps({"positions": [{"ticker": "HELD", "shares": 2}]}))
        execute, calls, _, _ = self.real_producer(after_book=mutate)
        with patch('tools.run_daily_market_session_gate.evaluate_market_session', return_value=self.gate), \
             patch.object(bootstrap, 'run_command', execute):
            result = self.quiet_run()
        self.assertEqual(list(calls), ["price_cache"])
        self.assertIn("daily_price_inputs_changed", result["coverage"]["known_gaps"])
        self.assertFalse(result["coverage"]["sources"]["prices"]["verification"]["current_session_certified"])

    def test_old_exact_manifest_cannot_replace_requested_session(self):
        execute, _, _, _ = self.real_producer()
        with patch('tools.run_daily_market_session_gate.evaluate_market_session', return_value=self.gate), \
             patch.object(bootstrap, 'run_command', execute):
            result = self.quiet_run()
        context = result["coverage"]["daily_price_preparation"]
        path = Path(self.args.price_cache) / bootstrap.REPLAY_PRICE_MANIFEST
        payload = json.loads(path.read_text())
        payload["refresh_through_date"] = "2026-12-03"
        bootstrap.write_json(path, payload)
        proof = bootstrap.bound_price_coverage([Path(p) for p in context["books"]], Path(self.args.price_cache),
                                               path, [], refresh_context=context)
        self.assertFalse(proof["ready"])
        self.assertIn("daily_price_manifest_scope_or_session_mismatch", proof["blockers"])

    def test_broad_failure_preserves_price_scope_but_cli_is_nonzero(self):
        execute, _, _, _ = self.real_producer(fail_broad=True)
        with patch('tools.run_daily_market_session_gate.evaluate_market_session', return_value=self.gate), \
             patch.object(bootstrap, 'run_command', execute), patch.object(bootstrap, 'parse_args', return_value=self.args), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(bootstrap.main(), 2)
        summary = json.loads((Path(self.args.output_dir) / "summary.json").read_text())
        price = summary["coverage"]["sources"]["prices"]
        self.assertTrue(price["verification"]["current_session_certified"])
        self.assertFalse(price["universe_refresh"]["coverage_verified"])

    def test_legacy_history_does_not_call_daily_gate_or_change_options(self):
        self.args = universe_bootstrap_args(self.root, self.latest)
        calls = {}
        with patch('tools.run_daily_market_session_gate.evaluate_market_session') as gate, \
             patch.object(bootstrap, 'run_command', capture_commands(calls)):
            result = self.quiet_run()
        gate.assert_not_called()
        self.assertNotIn("--refresh-through-date", calls["price_cache"][0])
        self.assertNotIn("--refresh-stale-days", calls["universe_price_cache"][0])
        self.assertEqual(result["coverage"]["readiness"], "ready_for_proxy_replay")


    def test_invalid_universe_is_not_silently_reduced_to_operating_only(self):
        scored = self.latest / "scored_latest.csv"
        for content in ("broken_column\ninvalid\n", "ticker\n", 'ticker\n" "\n', 'ticker\n"NOT A TICKER"\n'):
            scored.write_text(content)
            with patch('tools.run_daily_market_session_gate.evaluate_market_session', return_value=self.gate), \
                 patch.object(bootstrap, 'run_command') as runner:
                with self.assertRaises(ValueError):
                    self.quiet_run()
                runner.assert_not_called()
        scored.write_text("ticker\nNVDA\n")
        invalid_parquet = self.root / "bad.parquet"
        invalid_parquet.write_bytes(b"invalid parquet")
        self.args.universe_file = [str(invalid_parquet)]
        with patch('tools.run_daily_market_session_gate.evaluate_market_session', return_value=self.gate), \
             patch.object(bootstrap, 'run_command') as runner:
            with self.assertRaises(ValueError):
                self.quiet_run()
            runner.assert_not_called()
        # target_books does not consume optional universe files.
        self.args.price_mode = "target_books"
        execute, _, _, _ = self.real_producer()
        with patch('tools.run_daily_market_session_gate.evaluate_market_session', return_value=self.gate), \
             patch.object(bootstrap, 'run_command', execute):
            result = self.quiet_run()
        self.assertTrue(result["coverage"]["sources"]["prices"]["verification"]["current_session_certified"])

    def test_unknown_pending_status_and_blank_tickers_block_before_collection(self):
        pending = self.state / "main/pending_orders.csv"
        for ticker, status in (("PEND", " "), ("PEND", "UNRECOGNIZED"), ("PEND", "PENDING_LIMIT"), (" ", "PENDING_NEXT_CLOSE")):
            pd.DataFrame({"ticker": [ticker], "pending_status": [status]}).to_csv(pending, index=False)
            with patch('tools.run_daily_market_session_gate.evaluate_market_session', return_value=self.gate), \
                 patch.object(bootstrap, 'run_command') as runner:
                with self.assertRaises(ValueError):
                    self.quiet_run()
                runner.assert_not_called()
        pending.write_text("ticker,pending_status\n")
        with patch('tools.run_daily_market_session_gate.evaluate_market_session', return_value=self.gate):
            context = bootstrap.resolve_price_refresh_context(self.args)
        self.assertNotIn("PEND", context["required_tickers"])
        (self.latest / "reports/main_monthly_weights.csv").write_text('ticker,rebalance_date,weight\n" ",2026-03-31,1\n')
        with patch('tools.run_daily_market_session_gate.evaluate_market_session', return_value=self.gate):
            with self.assertRaises(ValueError):
                self.quiet_run()

    def test_new_universe_file_after_books_does_not_trigger_provider_requests(self):
        def mutate(payload):
            (self.latest / "reports/candidate_replay_book.csv").write_text("ticker\nUNPLANNED\n")
        execute, calls, downloads, _ = self.real_producer(after_book=mutate)
        with patch('tools.run_daily_market_session_gate.evaluate_market_session', return_value=self.gate), \
             patch.object(bootstrap, 'run_command', execute):
            result = self.quiet_run()
        self.assertEqual(list(calls), ["price_cache"])
        self.assertNotIn("UNPLANNED", set().union(*map(set, downloads)))
        self.assertIn("daily_price_inputs_changed", result["coverage"]["known_gaps"])


def main() -> int:
    spec = importlib.util.spec_from_file_location("current_macro_prepare_smoke", ROOT / "tests/current_macro_cache_preparation_smoke.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.run_smoke()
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
    result = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(DailyPriceContractTests))
    assert result.wasSuccessful()
    print("free data lake bootstrap smoke passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
