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


def test_universe_extra_tickers_cover_engine_macro_prices() -> None:
    from r1000_config import MACRO_PRICE_TICKERS

    assert set(MACRO_PRICE_TICKERS.values()) <= set(bootstrap.UNIVERSE_EXTRA_TICKERS)
    assert "^GSPC" in bootstrap.UNIVERSE_EXTRA_TICKERS


def main() -> int:
    test_free_data_lake_bootstrap_dry_run_outputs_manifest()
    test_universe_price_mode_runs_books_then_universe()
    test_universe_price_mode_without_universe_skips_second_pass()
    test_universe_extra_tickers_cover_engine_macro_prices()
    print("free data lake bootstrap smoke passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
