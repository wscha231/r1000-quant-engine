#!/usr/bin/env python3
"""Smoke checks for the review-only next-close forward paper ledger."""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.run_daily_simulated_fill_ledger import (  # noqa: E402
    GENESIS_HASH,
    canonical_hash,
    event_payload_for_hash,
    materialize_lifecycle_adjusted_target,
    next_nyse_session_after,
    normalized_target,
    run,
    target_hash,
    validate_event_chain,
    validate_restored_snapshot,
)
from tools.run287_paper_ledger_integrity import (  # noqa: E402
    PaperLedgerIntegrityError,
    require_state_descends_from,
    write_integrity_manifest,
)
from tools.reserve_asset_policy import (  # noqa: E402
    RESERVE_REASON_SOURCE_HASH_FIELD,
    reserve_reason_reconciliation,
    resolve_reserve_asset_policy,
)
from tools.security_lifecycle import empty_snapshot  # noqa: E402
from tools.run_weekly_evaluation import px_cache_name  # noqa: E402


def write_prices(cache: Path, ticker: str, closes: list[float]) -> None:
    dates = pd.to_datetime(["2026-01-02", "2026-01-05", "2026-01-06"])
    pd.DataFrame(
        {
            "Open": closes,
            "Close": closes,
            "Adj Close": closes,
            "Volume": [1_000_000] * len(closes),
        },
        index=dates,
    ).to_parquet(cache / px_cache_name(ticker))


def write_seed(path: Path, portfolio: str) -> None:
    bootstrap_target = pd.DataFrame(
        [
            {"ticker": "AAA", "target_weight": 0.50},
            {"ticker": "CASH", "target_weight": 0.50},
        ]
    )
    bootstrap_target_bytes = bootstrap_target.to_csv(index=False).encode("utf-8")
    payload = {
        "schema_version": "account-ledger-v1",
        "portfolio_kind": portfolio,
        "as_of_date": "2026-01-02",
        "starting_capital_usd": 2_000.0,
        "equity_usd": 2_000.0,
        "cash_usd": 1_000.0,
        "cash_weight": 0.5,
        "stock_value_usd": 1_000.0,
        "position_count": 1,
        "fill_mode": "next_close",
        "cost_bps_per_side": 25.0,
        "integer_shares": True,
        "positions": [
            {
                "as_of_date": "2026-01-02",
                "ticker": "AAA",
                "shares": 10.0,
                "price": 100.0,
                "market_value_usd": 1_000.0,
                "weight": 0.5,
                "cost_basis": 90.0,
            }
        ],
        "realized_pnl_by_ticker": {},
        "assumed_applied_target_hash": target_hash(bootstrap_target),
        "target_sha256": hashlib.sha256(bootstrap_target_bytes).hexdigest(),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def write_target(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(
        [
            {"rebalance_date": "2026-01-05", "ticker": "AAA", "weight": 0.25},
            {"rebalance_date": "2026-01-05", "ticker": "BBB", "weight": 0.50},
            {"rebalance_date": "2026-01-05", "ticker": "CASH", "weight": 0.25},
        ]
    ).to_csv(path, index=False)


def write_lifecycle(
    path: Path,
    *,
    event_type: str = "cash_merger",
    ticker: str = "AAA",
    successor_ticker: str = "",
    cash_consideration: str = "110.00",
) -> None:
    identity = event_type in {"ticker_change", "security_successor"}
    stable = f"SECURITY:{ticker}"
    successor = f"SECURITY:{successor_ticker}" if successor_ticker else ""
    pd.DataFrame(
        [
            {
                "stable_security_id": stable,
                "stable_issuer_id": f"ISSUER:{ticker}",
                "ticker": ticker,
                "aliases": "|".join(value for value in (ticker, successor_ticker) if value),
                "event_type": event_type,
                "available_from": "2026-01-06T13:00:00Z",
                "effective_date": "2026-01-06",
                "last_trading_date": "2026-01-05",
                "predecessor_security_id": stable if identity else "",
                "successor_security_id": (stable if event_type == "ticker_change" else successor) if identity else "",
                "successor_ticker": successor_ticker,
                "cash_consideration": cash_consideration if event_type == "cash_merger" else "",
                "delisting_proceeds": "",
                "currency": "USD",
                "source_url": f"https://example.test/filing/{ticker.lower()}",
                "accession_number": "0000000000-26-000001",
                "stable_event_id": f"EVENT:{ticker}:20260106",
                "source_sha256": "a" * 64,
                "exact_available_from": "true",
                "evidence_status": "verified",
                "review_status": "approved",
                "notes": "generic lifecycle fixture",
            }
        ]
    ).to_csv(path, index=False)


def args_for(
    root: Path, as_of_date: str, lifecycle: str | None = None, suppress_new_orders: bool = False
) -> SimpleNamespace:
    lifecycle_path = (
        str(ROOT / "data_static" / "run287_exact_packet" / "security_lifecycle_events.csv")
        if lifecycle is None
        else lifecycle
    )
    return SimpleNamespace(
        state_dir=str(root / "paper"),
        price_cache=str(root / "cache_prices"),
        order_preview_root=str(root / "previews"),
        main_bootstrap_account=str(root / "seed" / "main.json"),
        concentrated_bootstrap_account=str(root / "seed" / "concentrated.json"),
        main_target=str(root / "targets" / "main.csv"),
        concentrated_target=str(root / "targets" / "concentrated.csv"),
        as_of_date=as_of_date,
        decision_time_utc=f"{as_of_date}T23:00:00Z",
        security_lifecycle_events=lifecycle_path,
        cost_bps=25.0,
        max_fill_lag_days=7,
        suppress_new_orders=suppress_new_orders,
    )


def directory_hashes(path: Path) -> dict[str, str]:
    return {
        file.relative_to(path).as_posix(): hashlib.sha256(file.read_bytes()).hexdigest()
        for file in sorted(item for item in path.rglob("*") if item.is_file())
    }


def test_pending_resolves_once_at_next_close() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cache = root / "cache_prices"
        cache.mkdir(parents=True)
        write_prices(cache, "AAA", [100.0, 102.0, 103.0])
        write_prices(cache, "BBB", [50.0, 51.0, 52.0])
        for portfolio in ("main", "concentrated"):
            write_seed(root / "seed" / f"{portfolio}.json", portfolio)
            write_target(root / "targets" / f"{portfolio}.csv")

        first = run(args_for(root, "2026-01-05"))
        assert first["status"] == "completed"
        for portfolio in ("main", "concentrated"):
            embedded_bootstrap = (
                root / "paper" / "bootstrap" / f"{portfolio}_account.json"
            )
            assert embedded_bootstrap.read_bytes() == (
                root / "seed" / f"{portfolio}.json"
            ).read_bytes()
            directory = root / "paper" / portfolio
            pending = pd.read_csv(directory / "pending_orders.csv")
            assert len(pending) == 2
            assert set(pending["pending_status"]) == {"PENDING_NEXT_CLOSE"}
            assert not (directory / "fills.csv").read_text(encoding="utf-8").strip()
            account = json.loads((directory / "account_state_latest.json").read_text(encoding="utf-8"))
            manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
            preview_metrics = json.loads(
                (root / "previews" / portfolio / "preview_metrics.json").read_text(
                    encoding="utf-8"
                )
            )
            preview_manifest = json.loads(
                (root / "previews" / portfolio / "order_batch_manifest.json").read_text(
                    encoding="utf-8"
                )
            )
            assert account["review_only"] is True
            assert account["live_trading_enabled"] is False
            assert account["production_mutation_allowed"] is False
            reserve_source_hash = account[RESERVE_REASON_SOURCE_HASH_FIELD]
            assert len(reserve_source_hash) == 64
            assert manifest[RESERVE_REASON_SOURCE_HASH_FIELD] == reserve_source_hash
            assert preview_metrics[RESERVE_REASON_SOURCE_HASH_FIELD] == reserve_source_hash
            assert preview_manifest[RESERVE_REASON_SOURCE_HASH_FIELD] == reserve_source_hash
            assert account["position_count_total"] == (
                account["equity_position_count"] + account["reserve_position_count"]
            )
            assert account["position_count"] == account["equity_position_count"]

        second = run(args_for(root, "2026-01-06"))
        assert second["status"] == "completed"
        for portfolio in ("main", "concentrated"):
            directory = root / "paper" / portfolio
            fills = pd.read_csv(directory / "fills.csv").sort_values("event_sequence")
            pending = pd.read_csv(directory / "pending_orders.csv") if (directory / "pending_orders.csv").stat().st_size else pd.DataFrame()
            account = json.loads((directory / "account_state_latest.json").read_text(encoding="utf-8"))
            manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
            assert len(fills) == 2
            assert pending.empty
            assert fills.iloc[0]["side"] == "SELL"
            assert fills.iloc[1]["side"] == "BUY"
            assert fills.iloc[0]["sell_taxonomy"] == "EXECUTION_RECONCILIATION"
            assert fills.iloc[1]["sell_taxonomy"] == "NOT_APPLICABLE"
            assert set(fills["date"]) == {"2026-01-06"}
            assert set(fills["fill_mode"]) == {"next_close"}
            assert set(fills["record_type"]) == {"FORWARD_PAPER"}
            assert set(fills["execution_status"]) == {"SIMULATED_FILL"}
            assert float(account["cash_usd"]) >= 0.0
            assert account["pending_order_count"] == 0
            assert manifest["event_sequence"] == 2
            assert manifest["forward_metrics"]["cagr_status"] == "UNDERPOWERED"
            assert manifest["historical_cagr_mdd_replacement_allowed"] is False

        third = run(args_for(root, "2026-01-06"))
        assert third["status"] == "completed"
        assert third["same_session_reused_portfolio_count"] == 2
        for portfolio in ("main", "concentrated"):
            fills = pd.read_csv(root / "paper" / portfolio / "fills.csv")
            assert len(fills) == 2
            assert fills["client_order_id"].is_unique
            assert third["portfolios"][portfolio]["same_session_reused"] is True

        main_dir = root / "paper" / "main"
        fills = pd.read_csv(main_dir / "fills.csv")
        rejection_path = main_dir / "rejections.csv"
        rejections = pd.read_csv(rejection_path) if rejection_path.read_text(encoding="utf-8").strip() else pd.DataFrame()
        validate_event_chain(fills, rejections)

        tampered = fills.copy()
        tampered.loc[tampered.index[0], "fill_price"] += 1.0
        try:
            validate_event_chain(tampered, rejections)
        except ValueError as exc:
            assert "hash mismatch" in str(exc)
        else:
            raise AssertionError("tampered forward fill chain was accepted")


def test_next_close_uses_nyse_calendar_and_never_skips_missing_session() -> None:
    assert next_nyse_session_after(
        "2026-01-16", label="test.signal_date"
    ).date().isoformat() == "2026-01-20"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cache = root / "cache_prices"
        cache.mkdir(parents=True)
        write_prices(cache, "AAA", [100.0, 102.0, 103.0])
        write_prices(cache, "BBB", [50.0, 51.0, 52.0])
        for portfolio in ("main", "concentrated"):
            write_seed(root / "seed" / f"{portfolio}.json", portfolio)
            write_target(root / "targets" / f"{portfolio}.csv")
        run(args_for(root, "2026-01-05"))
        before = directory_hashes(root / "paper")

        dates = pd.to_datetime(
            ["2026-01-02", "2026-01-05", "2026-01-07"]
        )
        for ticker, closes in (
            ("AAA", [100.0, 102.0, 104.0]),
            ("BBB", [50.0, 51.0, 53.0]),
        ):
            pd.DataFrame(
                {
                    "Open": closes,
                    "Close": closes,
                    "Adj Close": closes,
                    "Volume": [1_000_000] * len(closes),
                },
                index=dates,
            ).to_parquet(cache / px_cache_name(ticker))
        try:
            run(args_for(root, "2026-01-07"))
        except PaperLedgerIntegrityError as exc:
            assert exc.status == "BLOCKED_SESSION_GAP"
            assert "2026-01-06" in str(exc)
        else:
            raise AssertionError(
                "a later session skipped the missing next NYSE session"
            )
        assert directory_hashes(root / "paper") == before
        try:
            run(args_for(root, "2026-01-06"))
        except PaperLedgerIntegrityError as exc:
            assert exc.status == "BLOCKED_MISSING_EXACT_CLOSE"
            assert "2026-01-06" in str(exc)
        else:
            raise AssertionError(
                "the missing next NYSE close was silently accepted"
            )
        assert directory_hashes(root / "paper") == before


def test_verified_cash_merger_settles_without_future_close_and_cancels_pending() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cache = root / "cache_prices"
        cache.mkdir(parents=True)
        write_prices(cache, "AAA", [100.0, 102.0, 103.0])
        write_prices(cache, "BBB", [50.0, 51.0, 52.0])
        lifecycle = root / "security_lifecycle.csv"
        pd.DataFrame(
            [
                {
                    "stable_security_id": "SECURITY:AAA",
                    "stable_issuer_id": "ISSUER:AAA",
                    "ticker": "AAA",
                    "aliases": "AAA",
                    "event_type": "cash_merger",
                    "available_from": "2026-01-06T13:00:00Z",
                    "effective_date": "2026-01-06",
                    "last_trading_date": "2026-01-05",
                    "predecessor_security_id": "",
                    "successor_security_id": "",
                    "successor_ticker": "",
                    "cash_consideration": "110.00",
                    "delisting_proceeds": "",
                    "currency": "USD",
                    "source_url": "https://example.test/filing/aaa",
                    "accession_number": "0000000000-26-000001",
                    "stable_event_id": "EVENT:AAA:20260106",
                    "source_sha256": "a" * 64,
                    "exact_available_from": "true",
                    "evidence_status": "verified",
                    "review_status": "approved",
                    "notes": "generic cash merger fixture",
                }
            ]
        ).to_csv(lifecycle, index=False)
        for portfolio in ("main", "concentrated"):
            write_seed(root / "seed" / f"{portfolio}.json", portfolio)
            write_target(root / "targets" / f"{portfolio}.csv")

        first = run(args_for(root, "2026-01-05", str(lifecycle)))
        assert first["status"] == "completed"

        aaa_path = cache / px_cache_name("AAA")
        aaa = pd.read_parquet(aaa_path)
        aaa.loc[pd.to_datetime(aaa.index).normalize() <= pd.Timestamp("2026-01-05")].to_parquet(aaa_path)
        second = run(args_for(root, "2026-01-06", str(lifecycle)))
        assert second["status"] == "completed"
        for portfolio in ("main", "concentrated"):
            directory = root / "paper" / portfolio
            account = json.loads((directory / "account_state_latest.json").read_text(encoding="utf-8"))
            fills = pd.read_csv(directory / "fills.csv")
            rejections = pd.read_csv(directory / "rejections.csv")
            assert "AAA" not in {row["ticker"] for row in account["positions"]}
            settlement = fills[fills["event_type"] == "LIFECYCLE_SETTLEMENT"]
            assert len(settlement) == 1
            assert float(settlement.iloc[0]["fee_usd"]) == 0.0
            assert float(settlement.iloc[0]["gross_value"]) == 1_100.0
            assert "lifecycle_terminal_cancelled" in set(rejections["event_reason"])
            manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
            assert manifest["security_lifecycle_actions"]["settled_positions"] == 1
            assert manifest["security_lifecycle_terminal_tickers"] == ["AAA"]
            validate_event_chain(fills, rejections)


def test_delayed_catchup_fills_before_terminal_settlement() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cache = root / "cache_prices"
        cache.mkdir(parents=True)
        write_prices(cache, "AAA", [100.0, 102.0, 103.0])
        write_prices(cache, "BBB", [50.0, 51.0, 52.0])
        lifecycle = root / "security_lifecycle.csv"
        write_lifecycle(lifecycle)
        for portfolio in ("main", "concentrated"):
            seed_path = root / "seed" / f"{portfolio}.json"
            write_seed(seed_path, portfolio)
            seed = json.loads(seed_path.read_text(encoding="utf-8"))
            seed["as_of_date"] = "2026-01-01"
            seed["positions"][0]["as_of_date"] = "2026-01-01"
            seed_path.write_text(json.dumps(seed), encoding="utf-8")
            target_path = root / "targets" / f"{portfolio}.csv"
            write_target(target_path)
            target = pd.read_csv(target_path)
            target["rebalance_date"] = "2026-01-02"
            target.to_csv(target_path, index=False)

        first = run(args_for(root, "2026-01-02", str(lifecycle)))
        assert first["status"] == "completed"
        catchup = run(args_for(root, "2026-01-05", str(lifecycle)))
        assert catchup["status"] == "completed"
        second = run(args_for(root, "2026-01-06", str(lifecycle)))
        assert second["status"] == "completed"
        for portfolio in ("main", "concentrated"):
            fills = pd.read_csv(root / "paper" / portfolio / "fills.csv").sort_values("event_sequence")
            aaa = fills[fills["ticker"].eq("AAA")]
            assert aaa["event_type"].tolist() == ["FILL", "LIFECYCLE_SETTLEMENT"]
            assert aaa["date"].tolist() == ["2026-01-05", "2026-01-06"]
            rejections_path = root / "paper" / portfolio / "rejections.csv"
            rejections = (
                pd.read_csv(rejections_path)
                if rejections_path.read_text(encoding="utf-8").strip()
                else pd.DataFrame()
            )
            assert rejections.empty or "lifecycle_terminal_cancelled" not in set(rejections["event_reason"])


def test_ticker_change_uses_successor_exact_close_after_last_trade() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cache = root / "cache_prices"
        cache.mkdir(parents=True)
        write_prices(cache, "AAA", [100.0, 102.0, 80.0])
        write_prices(cache, "NEW", [100.0, 105.0, 120.0])
        lifecycle = root / "security_lifecycle.csv"
        write_lifecycle(
            lifecycle,
            event_type="ticker_change",
            ticker="AAA",
            successor_ticker="NEW",
            cash_consideration="",
        )
        for portfolio in ("main", "concentrated"):
            write_seed(root / "seed" / f"{portfolio}.json", portfolio)
            (root / "targets").mkdir(parents=True, exist_ok=True)
            pd.DataFrame(
                [
                    {"rebalance_date": "2026-01-05", "ticker": "AAA", "weight": 0.50},
                    {"rebalance_date": "2026-01-05", "ticker": "CASH", "weight": 0.50},
                ]
            ).to_csv(root / "targets" / f"{portfolio}.csv", index=False)

        result = run(args_for(root, "2026-01-06", str(lifecycle)))
        assert result["status"] == "completed"
        for portfolio in ("main", "concentrated"):
            positions = pd.read_csv(root / "paper" / portfolio / "positions_latest.csv")
            assert float(positions.loc[positions["ticker"].eq("AAA"), "price"].iloc[0]) == 120.0


def test_post_cutover_exit_executes_against_predecessor_ledger_position() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cache = root / "cache_prices"
        cache.mkdir(parents=True)
        dates = pd.to_datetime(["2026-01-02", "2026-01-05"])
        pd.DataFrame(
            {"Open": [100.0, 101.0], "Close": [100.0, 101.0], "Adj Close": [100.0, 101.0]},
            index=dates,
        ).to_parquet(cache / px_cache_name("OLD"))
        successor_dates = pd.to_datetime(["2026-01-06", "2026-01-07"])
        pd.DataFrame(
            {"Open": [120.0, 121.0], "Close": [120.0, 121.0], "Adj Close": [120.0, 121.0]},
            index=successor_dates,
        ).to_parquet(cache / px_cache_name("NEW"))
        lifecycle = root / "lifecycle.csv"
        write_lifecycle(
            lifecycle,
            event_type="ticker_change",
            ticker="OLD",
            successor_ticker="NEW",
        )
        for portfolio in ("main", "concentrated"):
            seed_path = root / "seed" / f"{portfolio}.json"
            write_seed(seed_path, portfolio)
            seed = json.loads(seed_path.read_text(encoding="utf-8"))
            seed["as_of_date"] = "2026-01-05"
            seed["positions"][0]["ticker"] = "OLD"
            seed_path.write_text(json.dumps(seed), encoding="utf-8")
            target_path = root / "targets" / f"{portfolio}.csv"
            target_path.parent.mkdir(parents=True, exist_ok=True)
            pd.DataFrame(
                [{"rebalance_date": "2026-01-06", "ticker": "CASH", "weight": 1.0}]
            ).to_csv(target_path, index=False)

        first = run(args_for(root, "2026-01-06", str(lifecycle)))
        assert first["status"] == "completed"
        for portfolio in ("main", "concentrated"):
            pending = pd.read_csv(root / "paper" / portfolio / "pending_orders.csv")
            assert pending["ticker"].tolist() == ["OLD"]
            assert pending["execution_ticker"].tolist() == ["NEW"]

        second = run(args_for(root, "2026-01-07", str(lifecycle)))
        assert second["status"] == "completed"
        for portfolio in ("main", "concentrated"):
            account = json.loads(
                (root / "paper" / portfolio / "account_state_latest.json").read_text(
                    encoding="utf-8"
                )
            )
            assert not account["positions"]
            fills = pd.read_csv(root / "paper" / portfolio / "fills.csv")
            assert set(fills["ticker"]) == {"OLD"}
            assert set(fills["execution_ticker"]) == {"NEW"}
            source_path = (
                root
                / "paper"
                / portfolio
                / str(fills.iloc[0]["execution_price_source_path"])
            )
            source = json.loads(source_path.read_text(encoding="utf-8"))
            assert source["ticker"] == "OLD"
            assert source["execution_ticker"] == "NEW"
            assert source["fill_date"] == "2026-01-07"
            assert float(source["observations"][0]["close"]) == 121.0


def test_last_terminal_stock_materializes_explicit_all_cash_target() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cache = root / "cache_prices"
        cache.mkdir(parents=True)
        write_prices(cache, "AAA", [100.0, 102.0, 103.0])
        lifecycle = root / "security_lifecycle.csv"
        write_lifecycle(lifecycle)
        for portfolio in ("main", "concentrated"):
            write_seed(root / "seed" / f"{portfolio}.json", portfolio)
            (root / "targets").mkdir(parents=True, exist_ok=True)
            target = pd.DataFrame(
                [
                    {"rebalance_date": "2026-01-05", "ticker": "AAA", "weight": 0.50},
                    {"rebalance_date": "2026-01-05", "ticker": "CASH", "weight": 0.50},
                ]
            )
            source_reconciliation = reserve_reason_reconciliation(
                target,
                policy=resolve_reserve_asset_policy(context="current_paper"),
                weight_col="weight",
            )
            target[RESERVE_REASON_SOURCE_HASH_FIELD] = source_reconciliation[
                RESERVE_REASON_SOURCE_HASH_FIELD
            ]
            target.to_csv(root / "targets" / f"{portfolio}.csv", index=False)
        run(args_for(root, "2026-01-05", str(lifecycle)))
        run(args_for(root, "2026-01-06", str(lifecycle)))
        for portfolio in ("main", "concentrated"):
            target = pd.read_csv(root / "paper" / portfolio / "effective_target_latest.csv")
            assert target["ticker"].tolist() == ["CASH"]
            assert float(target.iloc[0]["weight"]) == 1.0
            assert target[RESERVE_REASON_SOURCE_HASH_FIELD].nunique() == 1
            assert target.iloc[0][RESERVE_REASON_SOURCE_HASH_FIELD] != source_reconciliation[
                RESERVE_REASON_SOURCE_HASH_FIELD
            ]


def test_empty_source_target_never_synthesizes_all_cash() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = root / "empty_target.csv"
        pd.DataFrame(columns=["rebalance_date", "ticker", "weight"]).to_csv(
            source, index=False
        )
        try:
            materialize_lifecycle_adjusted_target(
                source_target_path=source,
                output_path=root / "effective.csv",
                portfolio="main",
                as_of_date=pd.Timestamp("2026-01-06"),
                lifecycle=empty_snapshot(
                    session_date=pd.Timestamp("2026-01-06"),
                    decision_time_utc=pd.Timestamp("2026-01-06T23:00:00Z"),
                ),
                reserve_policy=resolve_reserve_asset_policy(),
                reserve_mode_explicit=False,
            )
        except Exception as exc:
            assert getattr(exc, "status", "") == "BLOCKED_TARGET_EVIDENCE"
        else:
            raise AssertionError("empty target was converted to CASH=1.0")


def test_same_session_reuse_without_lifecycle_source_hash_blocks() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cache = root / "cache_prices"
        cache.mkdir(parents=True)
        write_prices(cache, "AAA", [100.0, 102.0, 103.0])
        write_prices(cache, "BBB", [50.0, 51.0, 52.0])
        for portfolio in ("main", "concentrated"):
            write_seed(root / "seed" / f"{portfolio}.json", portfolio)
            write_target(root / "targets" / f"{portfolio}.csv")
        run(args_for(root, "2026-01-05", ""))
        try:
            run(args_for(root, "2026-01-05", ""))
        except Exception as exc:
            assert getattr(exc, "status", "") == "BLOCKED_LIFECYCLE_EVIDENCE"
            assert "source hash" in str(exc)
        else:
            raise AssertionError("exact bundle reuse without lifecycle source hash was accepted")


def test_bootstrap_does_not_retrade_an_already_effective_target() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cache = root / "cache_prices"
        cache.mkdir(parents=True)
        write_prices(cache, "AAA", [100.0, 102.0, 103.0])
        write_prices(cache, "BBB", [50.0, 51.0, 52.0])
        for portfolio in ("main", "concentrated"):
            seed_path = root / "seed" / f"{portfolio}.json"
            write_seed(seed_path, portfolio)
            seed = json.loads(seed_path.read_text(encoding="utf-8"))
            seed["as_of_date"] = "2026-01-05"
            seed_path.write_text(json.dumps(seed), encoding="utf-8")
            write_target(root / "targets" / f"{portfolio}.csv")

        payload = run(args_for(root, "2026-01-05"))
        assert payload["status"] == "completed"
        for portfolio in ("main", "concentrated"):
            directory = root / "paper" / portfolio
            pending = pd.read_csv(directory / "pending_orders.csv")
            meta = json.loads((directory / "state_meta.json").read_text(encoding="utf-8"))
            assert pending.empty
            assert meta["last_enqueue_status"] == "BOOTSTRAP_TARGET_ASSUMED_APPLIED"


def test_same_session_price_revision_reuses_frozen_state_and_input_change_fails_closed() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cache = root / "cache_prices"
        cache.mkdir(parents=True)
        write_prices(cache, "AAA", [100.0, 102.0, 103.0])
        write_prices(cache, "BBB", [50.0, 51.0, 52.0])
        for portfolio in ("main", "concentrated"):
            write_seed(root / "seed" / f"{portfolio}.json", portfolio)
            write_target(root / "targets" / f"{portfolio}.csv")

        first = run(args_for(root, "2026-01-05"))
        assert first["same_session_reused_portfolio_count"] == 0
        before = {
            portfolio: directory_hashes(root / "paper" / portfolio)
            for portfolio in ("main", "concentrated")
        }

        write_prices(cache, "AAA", [100.0, 999.0, 103.0])
        revised = run(args_for(root, "2026-01-05"))
        assert revised["same_session_reused_portfolio_count"] == 2
        assert revised["same_session_preview_rebuilt_portfolio_count"] == 0
        for portfolio in ("main", "concentrated"):
            assert revised["portfolios"][portfolio]["same_session_reused"] is True
            assert revised["portfolios"][portfolio]["same_session_preview_rebuilt"] is False
            assert directory_hashes(root / "paper" / portfolio) == before[portfolio]

        for portfolio in ("main", "concentrated"):
            shutil.rmtree(root / "previews" / portfolio)
        rebuilt = run(args_for(root, "2026-01-05"))
        assert rebuilt["same_session_reused_portfolio_count"] == 2
        assert rebuilt["same_session_preview_rebuilt_portfolio_count"] == 2
        for portfolio in ("main", "concentrated"):
            assert rebuilt["portfolios"][portfolio]["same_session_preview_rebuilt"] is True
            assert directory_hashes(root / "paper" / portfolio) == before[portfolio]
            for name in (
                "preview_metrics.json",
                "order_batch_manifest.json",
                "orders_preview.csv",
                "target_weights.csv",
            ):
                assert (root / "previews" / portfolio / name).is_file()

        target = pd.read_csv(root / "targets" / "main.csv")
        target.loc[target["ticker"] == "AAA", "weight"] = 0.30
        target.to_csv(root / "targets" / "main.csv", index=False)
        try:
            run(args_for(root, "2026-01-05"))
        except ValueError as exc:
            assert (
                "genesis identity changed" in str(exc)
                or "target_hash" in str(exc)
                or "target weight exceeds one" in str(exc)
            )
        else:
            raise AssertionError("same-session target mutation was silently accepted")
        for portfolio in ("main", "concentrated"):
            assert directory_hashes(root / "paper" / portfolio) == before[portfolio]


def test_suppressed_mark_can_transition_once_to_fresh_same_close_target() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cache = root / "cache_prices"
        cache.mkdir(parents=True)
        write_prices(cache, "AAA", [100.0, 102.0, 103.0])
        write_prices(cache, "BBB", [50.0, 51.0, 52.0])
        for portfolio in ("main", "concentrated"):
            seed_path = root / "seed" / f"{portfolio}.json"
            target_path = root / "targets" / f"{portfolio}.csv"
            write_seed(seed_path, portfolio)
            write_target(target_path)
            seed = json.loads(seed_path.read_text(encoding="utf-8"))
            original = normalized_target(target_path, portfolio, pd.Timestamp("2026-01-05"))
            seed["assumed_applied_target_hash"] = target_hash(original)
            seed["target_sha256"] = hashlib.sha256(target_path.read_bytes()).hexdigest()
            seed_path.write_text(json.dumps(seed), encoding="utf-8")

        suppressed = run(args_for(root, "2026-01-05", suppress_new_orders=True))
        assert suppressed["new_order_generation_suppressed"] is True
        for portfolio in ("main", "concentrated"):
            manifest = json.loads(
                (root / "paper" / portfolio / "manifest.json").read_text(encoding="utf-8")
            )
            assert manifest["new_order_generation_suppressed"] is True
            assert manifest["enqueued_this_run"] == 0
            preview_manifest = json.loads(
                (root / "previews" / portfolio / "order_batch_manifest.json").read_text(
                    encoding="utf-8"
                )
            )
            preview_target = pd.read_csv(
                root / "previews" / portfolio / "target_weights.csv"
            )
            assert RESERVE_REASON_SOURCE_HASH_FIELD in preview_target.columns
            assert set(preview_target[RESERVE_REASON_SOURCE_HASH_FIELD]) == {
                preview_manifest[RESERVE_REASON_SOURCE_HASH_FIELD]
            }

        for portfolio in ("main", "concentrated"):
            path = root / "targets" / f"{portfolio}.csv"
            target = pd.read_csv(path)
            target.loc[target["ticker"].eq("AAA"), "weight"] = 0.40
            target.loc[target["ticker"].eq("BBB"), "weight"] = 0.35
            target.to_csv(path, index=False)

        selected = run(args_for(root, "2026-01-05"))
        assert selected["new_order_generation_suppressed"] is False
        for portfolio in ("main", "concentrated"):
            manifest = selected["portfolios"][portfolio]
            assert manifest["new_order_generation_suppressed"] is False
            assert manifest["enqueued_this_run"] > 0
            pending = pd.read_csv(root / "paper" / portfolio / "pending_orders.csv")
            assert not pending.empty


def _write_standard_fixture_inputs(root: Path) -> None:
    cache = root / "cache_prices"
    cache.mkdir(parents=True)
    write_prices(cache, "AAA", [100.0, 102.0, 103.0])
    write_prices(cache, "BBB", [50.0, 51.0, 52.0])
    for portfolio in ("main", "concentrated"):
        write_seed(root / "seed" / f"{portfolio}.json", portfolio)
        write_target(root / "targets" / f"{portfolio}.csv")


def _reseal_fill_chain(portfolio_dir: Path) -> None:
    fills_path = portfolio_dir / "fills.csv"
    from tools.run_daily_simulated_fill_ledger import read_csv

    # Rejections and fills share one event chain, including settlements.
    rejection_path = portfolio_dir / "rejections.csv"
    frames = [read_csv(fills_path), read_csv(rejection_path)]
    ordered = sorted(
        (int(row["event_sequence"]), kind, idx, row)
        for kind, frame in enumerate(frames)
        for idx, row in enumerate(frame.to_dict("records"))
    )
    previous = GENESIS_HASH
    for _, kind, idx, row in ordered:
        row["previous_event_hash"] = previous
        previous = canonical_hash(event_payload_for_hash(row))
        frames[kind].at[idx, "previous_event_hash"] = row["previous_event_hash"]
        frames[kind].at[idx, "event_hash"] = previous
    for frame, path in zip(frames, (fills_path, rejection_path)):
        if not frame.empty:
            frame.to_csv(path, index=False)
    sequence, chain_hash, _client_ids = validate_event_chain(
        read_csv(fills_path), read_csv(rejection_path)
    )
    for name in ("manifest.json", "state_meta.json"):
        path = portfolio_dir / name
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["event_sequence"] = sequence
        payload["event_chain_hash"] = chain_hash
        path.write_text(json.dumps(payload), encoding="utf-8")


def test_restored_snapshot_rejects_resealed_impossible_fill() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _write_standard_fixture_inputs(root)
        run(args_for(root, "2026-01-05"))
        run(args_for(root, "2026-01-06"))
        directory = root / "paper" / "main"
        validate_restored_snapshot(
            directory,
            "main",
            bootstrap_path=root / "seed" / "main.json",
        )

        fills_path = directory / "fills.csv"
        fills = pd.read_csv(fills_path).sort_values("event_sequence")
        fills.loc[fills.index[0], "cash_delta"] = 1_000_000_000.0
        fills.to_csv(fills_path, index=False)
        _reseal_fill_chain(directory)
        try:
            validate_restored_snapshot(
                directory,
                "main",
                bootstrap_path=root / "seed" / "main.json",
            )
        except PaperLedgerIntegrityError as exc:
            assert "cash_delta_mismatch" in str(exc)
        else:
            raise AssertionError(
                "hash-resealed economically impossible fill was accepted"
            )


def test_restored_snapshot_binds_fill_to_attested_execution_close() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _write_standard_fixture_inputs(root)
        run(args_for(root, "2026-01-05"))
        run(args_for(root, "2026-01-06"))
        directory = root / "paper" / "main"
        fills_path = directory / "fills.csv"
        fills = pd.read_csv(fills_path).sort_values("event_sequence")
        first = fills.iloc[0]
        source_relative = str(first["execution_price_source_path"])
        source_path = directory / source_relative
        source = json.loads(source_path.read_text(encoding="utf-8"))
        assert source["execution_ticker"] == first["execution_ticker"]
        assert source["fill_date"] == first["date"]
        assert float(source["observations"][0]["close"]) == float(
            first["fill_price"]
        )
        integrity = json.loads(
            (root / "paper" / "snapshot_integrity.json").read_text(
                encoding="utf-8"
            )
        )
        integrity_key = f"main/{source_relative}"
        assert (
            integrity["files"][integrity_key]
            == hashlib.sha256(source_path.read_bytes()).hexdigest()
            == first["execution_price_source_sha256"]
        )

        # Mutating the frozen source and resealing both its event reference and
        # the event-chain manifests must still fail exact-close semantic replay.
        source["observations"][0]["close"] = (
            float(source["observations"][0]["close"]) + 1.0
        )
        source_path.write_text(json.dumps(source), encoding="utf-8")
        fills.loc[
            fills.index[0], "execution_price_source_sha256"
        ] = hashlib.sha256(source_path.read_bytes()).hexdigest()
        fills.to_csv(fills_path, index=False)
        _reseal_fill_chain(directory)
        try:
            validate_restored_snapshot(
                directory,
                "main",
                bootstrap_path=root / "seed" / "main.json",
            )
        except PaperLedgerIntegrityError as exc:
            assert "execution_price_exact_close_mismatch" in str(exc)
        else:
            raise AssertionError(
                "hash-resealed mutated execution close was accepted"
            )


def test_execution_price_source_chronology_fails_closed() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _write_standard_fixture_inputs(root)
        run(args_for(root, "2026-01-05"))
        run(args_for(root, "2026-01-06"))
        directory = root / "paper" / "main"
        fills_path = directory / "fills.csv"
        fills = pd.read_csv(fills_path).sort_values("event_sequence")
        source_path = (
            directory / str(fills.iloc[0]["execution_price_source_path"])
        )
        originals = {
            path: path.read_bytes()
            for path in (
                fills_path,
                directory / "manifest.json",
                directory / "state_meta.json",
                source_path,
            )
        }

        def restore() -> tuple[pd.DataFrame, dict]:
            for path, payload in originals.items():
                path.write_bytes(payload)
            return (
                pd.read_csv(fills_path).sort_values("event_sequence"),
                json.loads(source_path.read_text(encoding="utf-8")),
            )

        for mode in ("same_day", "stale", "future"):
            candidate_fills, source = restore()
            if mode == "same_day":
                event_date = str(candidate_fills.iloc[0]["date"])
                candidate_fills.loc[
                    candidate_fills.index[0], "signal_date"
                ] = event_date
                source["signal_date"] = event_date
                source["first_eligible_date"] = (
                    pd.Timestamp(event_date) + pd.Timedelta(days=1)
                ).date().isoformat()
            elif mode == "stale":
                source["observations"][0]["date"] = source["signal_date"]
            else:
                source["captured_through"] = (
                    pd.Timestamp(source["fill_date"]) + pd.Timedelta(days=1)
                ).date().isoformat()
            source_path.write_text(json.dumps(source), encoding="utf-8")
            candidate_fills.loc[
                candidate_fills.index[0],
                "execution_price_source_sha256",
            ] = hashlib.sha256(source_path.read_bytes()).hexdigest()
            candidate_fills.to_csv(fills_path, index=False)
            _reseal_fill_chain(directory)
            try:
                validate_restored_snapshot(
                    directory,
                    "main",
                    bootstrap_path=root / "seed" / "main.json",
                )
            except PaperLedgerIntegrityError as exc:
                if mode == "stale":
                    assert "execution_price_exact_close_mismatch" in str(exc)
                else:
                    assert (
                        "execution_price_source_chronology_invalid"
                        in str(exc)
                    )
            else:
                raise AssertionError(
                    f"{mode} execution price source was accepted"
                )


def test_restored_snapshot_rejects_pending_schema_and_domain_tampering() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _write_standard_fixture_inputs(root)
        run(args_for(root, "2026-01-05"))
        directory = root / "paper" / "main"
        seed = root / "seed" / "main.json"
        validate_restored_snapshot(
            directory, "main", bootstrap_path=seed
        )
        pending_path = directory / "pending_orders.csv"
        original = pending_path.read_bytes()

        pending = pd.read_csv(pending_path)
        pending["broker_order_sent"] = True
        pending.to_csv(pending_path, index=False)
        try:
            validate_restored_snapshot(
                directory, "main", bootstrap_path=seed
            )
        except PaperLedgerIntegrityError as exc:
            assert "pending:schema_mismatch" in str(exc)
        else:
            raise AssertionError("pending order schema expansion was accepted")

        pending_path.write_bytes(original)
        pending = pd.read_csv(pending_path)
        pending.loc[pending.index[0], "quantity"] = -1
        pending.to_csv(pending_path, index=False)
        try:
            validate_restored_snapshot(
                directory, "main", bootstrap_path=seed
            )
        except PaperLedgerIntegrityError as exc:
            assert "positive_integer_required" in str(exc)
        else:
            raise AssertionError("negative pending order quantity was accepted")


def test_restored_snapshot_rejects_fill_schema_tampering() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _write_standard_fixture_inputs(root)
        run(args_for(root, "2026-01-05"))
        run(args_for(root, "2026-01-06"))
        directory = root / "paper" / "main"
        fills_path = directory / "fills.csv"
        fills = pd.read_csv(fills_path).drop(columns=["execution_ticker"])
        fills.to_csv(fills_path, index=False)
        _reseal_fill_chain(directory)

        try:
            validate_restored_snapshot(
                directory,
                "main",
                bootstrap_path=root / "seed" / "main.json",
            )
        except PaperLedgerIntegrityError as exc:
            assert "fills:schema_mismatch" in str(exc)
            assert "execution_ticker" in str(exc)
        else:
            raise AssertionError("hash-resealed incomplete fill schema was accepted")


def test_restored_snapshot_rejects_zero_fill_account_totals_tampering() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _write_standard_fixture_inputs(root)
        run(args_for(root, "2026-01-05"))
        directory = root / "paper" / "main"
        account_path = directory / "account_state_latest.json"
        account = json.loads(account_path.read_text(encoding="utf-8"))
        assert account["forward_fill_count"] == 0
        account["total_fees_usd"] = 123.0
        account["forward_fill_count"] = 7
        account_path.write_text(json.dumps(account), encoding="utf-8")

        try:
            validate_restored_snapshot(
                directory,
                "main",
                bootstrap_path=root / "seed" / "main.json",
            )
        except PaperLedgerIntegrityError as exc:
            assert "account.fill_totals:replay_mismatch" in str(exc)
        else:
            raise AssertionError("zero-fill account totals tampering was accepted")


def test_advancing_snapshot_preserves_restored_fill_header_order() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _write_standard_fixture_inputs(root)
        run(args_for(root, "2026-01-05"))
        run(args_for(root, "2026-01-06"))

        state = root / "paper"
        prior_integrity = json.loads(
            (state / "snapshot_integrity.json").read_text(encoding="utf-8")
        )
        expected_headers: dict[str, list[str]] = {}
        for portfolio in ("main", "concentrated"):
            fills_path = state / portfolio / "fills.csv"
            fills = pd.read_csv(fills_path)
            assert not fills.empty
            legacy_order = [
                "portfolio_kind",
                "date",
                "signal_date",
                "ticker",
                *[
                    column
                    for column in fills.columns
                    if column not in {"portfolio_kind", "date", "signal_date", "ticker"}
                ],
            ]
            assert legacy_order != sorted(legacy_order)
            fills.reindex(columns=legacy_order).to_csv(fills_path, index=False)
            expected_headers[portfolio] = legacy_order

        (state / "snapshot_integrity.json").unlink()
        write_integrity_manifest(
            state,
            as_of_date="2026-01-06",
            previous_snapshot_hash=str(
                prior_integrity.get("previous_snapshot_hash") or ""
            ),
        )
        anchor = root / "anchor"
        shutil.copytree(state, anchor)

        dates = pd.to_datetime(
            ["2026-01-02", "2026-01-05", "2026-01-06", "2026-01-07"]
        )
        for ticker, closes in (
            ("AAA", [100.0, 102.0, 103.0, 104.0]),
            ("BBB", [50.0, 51.0, 52.0, 53.0]),
        ):
            pd.DataFrame(
                {
                    "Open": closes,
                    "Close": closes,
                    "Adj Close": closes,
                    "Volume": [1_000_000] * len(closes),
                },
                index=dates,
            ).to_parquet(root / "cache_prices" / px_cache_name(ticker))

        run(args_for(root, "2026-01-07", suppress_new_orders=True))
        for portfolio, expected in expected_headers.items():
            observed = list(
                pd.read_csv(state / portfolio / "fills.csv", nrows=0).columns
            )
            assert observed == expected
        continuity = require_state_descends_from(state, anchor)
        assert continuity["continuity_status"] == "CANDIDATE_DESCENDS_FROM_ANCHOR"


def test_reused_symbol_keeps_identity_across_pending_and_fill() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cache = root / "cache_prices"
        cache.mkdir()
        write_prices(cache, "AAA", [100., 102., 103.])
        write_prices(cache, "BBB", [50., 51., 52.])
        events = root / "events.csv"
        write_lifecycle(events)
        portfolios = ("main", "concentrated")
        ids = {"AAA": "SECURITY:NEW", "BBB": "SECURITY:BBB"}
        for portfolio in portfolios:
            seed = root / "seed" / f"{portfolio}.json"
            write_seed(seed, portfolio)
            account = json.loads(seed.read_text(encoding="utf-8"))
            account["positions"][0]["stable_security_id"] = ids["AAA"]
            seed.write_text(json.dumps(account), encoding="utf-8")
            target = root / "targets" / f"{portfolio}.csv"
            write_target(target)
            frame = pd.read_csv(target)
            frame["stable_security_id"] = frame.ticker.map(ids)
            frame.to_csv(target, index=False)
        run(args_for(root, "2026-01-05", str(events)))
        for portfolio in portfolios:
            pending = pd.read_csv(root / "paper" / portfolio / "pending_orders.csv")
            assert dict(zip(pending.ticker, pending.stable_security_id)) == ids
        run(args_for(root, "2026-01-06", str(events)))
        for portfolio in portfolios:
            path = root / "paper" / portfolio / "account_state_latest.json"
            positions = json.loads(path.read_text(encoding="utf-8"))["positions"]
            assert {p["ticker"]: p["stable_security_id"] for p in positions} == ids
            assert all(p["shares"] > 0 for p in positions)


def test_dated_chain_consumed_by_score_preview_and_ledger() -> None:
    from security_lifecycle_smoke import rename_pair, resolve
    from tools.run_account_order_preview import lifecycle_execution_ticker
    from tools.run_daily_simulated_fill_ledger import load_prices
    from tools.run_run287_scored_latest_refresh import merge_current_vintage, REQUIRED_PRICE_COLUMNS
    from tools.security_lifecycle import SecurityLifecycleError
    from unittest import TestCase

    holder, snapshot = resolve(rename_pair(), session="2026-01-07",
                               decision="2026-01-07T21:15:00Z", active={"ACQ"})
    with holder as tmp:
        cache = Path(tmp)
        links = snapshot.provider_symbol_links
        days = pd.date_range("2026-01-05", periods=3)
        frames = {}
        for i, name in enumerate(("ACQ", "MID", "END")):
            values = [999., 999., 999.]
            values[i] = 100. + i
            frames[name] = pd.DataFrame({k: values for k in REQUIRED_PRICE_COLUMNS}, index=days)
            frames[name].to_parquet(cache / px_cache_name(name))
            assert lifecycle_execution_ticker(
                "ACQ", as_of_date=days[i], provider_symbol_links=links
            ) == name
        args = dict(session_date=days[-1], provider_symbol_link=links["ACQ"])
        with TestCase().assertRaisesRegex(SecurityLifecycleError, "missing_intermediate"):
            merge_current_vintage(frames["ACQ"], frames["END"], **args)
        with TestCase().assertRaisesRegex(SecurityLifecycleError, "intermediate_session"):
            merge_current_vintage(
                frames["ACQ"], frames["END"], intermediate_reader=lambda _: frames["MID"].drop(days[1]),
                **args,
            )
        scored, _ = merge_current_vintage(
            frames["ACQ"], frames["END"], intermediate_reader=frames.get, **args
        )
        expected = [100., 101., 102.]
        assert scored.Close.tolist() == expected
        prices = load_prices(cache, {"ACQ"}, snapshot.provider_symbol_overrides, links)
        assert prices["ACQ"]["close"].tolist() == expected


def test_successor_is_not_an_exchange_instruction() -> None:
    from tools.security_lifecycle import SecurityLifecycleError
    from unittest import TestCase

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cache = root / "cache_prices"
        cache.mkdir()
        for ticker in ("AAA", "BBB", "NEW"):
            write_prices(cache, ticker, [100., 102., 103.])
        events = root / "lifecycle.csv"
        write_lifecycle(events, event_type="security_successor", ticker="BBB", successor_ticker="NEW")
        for portfolio in ("main", "concentrated"):
            seed = root / "seed" / f"{portfolio}.json"
            write_seed(seed, portfolio)
            account = json.loads(seed.read_bytes())
            account["positions"][0]["stable_security_id"] = "SECURITY:AAA"
            seed.write_text(json.dumps(account), encoding="utf-8")
            target = root / "targets" / f"{portfolio}.csv"
            write_target(target)
            frame = pd.read_csv(target)
            frame["stable_security_id"] = ["SECURITY:AAA", "SECURITY:BBB", ""]
            frame.to_csv(target, index=False)
        with TestCase().assertRaisesRegex(SecurityLifecycleError, "successor_requires_economic_terms"):
            run(args_for(root, "2026-01-06", str(events)))
        assert not list((root / "paper").rglob("pending_orders.csv"))
        run(args_for(root, "2026-01-05", str(events)))
        prior = directory_hashes(root / "paper")
        with TestCase().assertRaisesRegex(SecurityLifecycleError, "successor_requires_economic_terms"):
            run(args_for(root, "2026-01-06", str(events)))
        assert prior == directory_hashes(root / "paper")


def test_rename_during_fill_and_new_buy_binding() -> None:
    for before, two_steps in ((True, False), (False, False), (True, True)):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / "cache_prices"
            cache.mkdir()
            for i, ticker in enumerate(("AAA", "BBB", "NEW", "MID")):
                write_prices(cache, ticker, [100. + i, 102. + i, 103. + i])
            events = root / "lifecycle.csv"
            write_lifecycle(events, event_type="ticker_change", ticker="BBB", successor_ticker="NEW")
            if two_steps:
                row = pd.read_csv(events, keep_default_na=False).iloc[0].to_dict()
                pd.DataFrame([
                    dict(row, aliases="BBB|MID", successor_ticker="MID",
                         available_from="2026-01-05T13:00:00Z", last_trading_date="2026-01-02",
                         effective_date="2026-01-05", stable_event_id="EVENT:BBB:20260105"),
                    dict(row, ticker="MID", aliases="MID|NEW"),
                ]).to_csv(events, index=False)
            portfolios = ("main", "concentrated")
            for portfolio in portfolios:
                seed = root / "seed" / f"{portfolio}.json"
                write_seed(seed, portfolio)
                account = json.loads(seed.read_bytes())
                account["positions"][0]["stable_security_id"] = "SECURITY:AAA"
                seed.write_text(json.dumps(account), encoding="utf-8")
                target = root / "targets" / f"{portfolio}.csv"
                write_target(target)
                frame = pd.read_csv(target)
                frame["stable_security_id"] = ["SECURITY:AAA", "SECURITY:BBB", ""]
                if not before:
                    frame["rebalance_date"] = "2026-01-06"
                frame.to_csv(target, index=False)
            if before:
                run(args_for(root, "2026-01-05", str(events)))
            run(args_for(root, "2026-01-06", str(events)))
            for portfolio in portfolios:
                directory = root / "paper" / portfolio
                if before:
                    fills = pd.read_csv(directory / "fills.csv")
                    logical = "MID" if two_steps else "BBB"
                    assert fills.loc[fills.ticker == logical, "execution_ticker"].tolist() == ["NEW"]
                else:
                    pending = pd.read_csv(directory / "pending_orders.csv")
                    assert pending.loc[pending.ticker == "NEW", "stable_security_id"].tolist() == ["SECURITY:BBB"]
                validate_restored_snapshot(directory, portfolio, bootstrap_path=root / "seed" / f"{portfolio}.json")


def test_materialized_reserve_does_not_inherit_stock_identity() -> None:
    from tools.security_lifecycle import SecurityLifecycleError, security_bindings
    from unittest import TestCase

    with TestCase().assertRaisesRegex(SecurityLifecycleError, "invalid_security_binding"):
        security_bindings(pd.DataFrame([dict(ticker="AAA", stable_security_id="", reserve_asset_mode="BIL_TOTAL_RETURN")]))
    for reserve in ("BIL", "SGOV"):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / "cache_prices"
            cache.mkdir()
            for ticker in ("AAA", "BBB", reserve):
                write_prices(cache, ticker, [100., 102., 103.])
            portfolios = ("main", "concentrated")
            for portfolio in portfolios:
                seed = root / "seed" / f"{portfolio}.json"
                write_seed(seed, portfolio)
                account = json.loads(seed.read_bytes())
                account["positions"][0]["stable_security_id"] = "SECURITY:AAA"
                seed.write_text(json.dumps(account), encoding="utf-8")
                target = root / "targets" / f"{portfolio}.csv"
                write_target(target)
                frame = pd.read_csv(target)
                frame["stable_security_id"] = ["SECURITY:AAA", "SECURITY:BBB", ""]
                frame.to_csv(target, index=False)
            for day in ("2026-01-05", "2026-01-06"):
                args = args_for(root, day)
                args.reserve_mode = reserve + "_TOTAL_RETURN"
                run(args)
                for portfolio in portfolios:
                    directory = root / "paper" / portfolio
                    validate_restored_snapshot(directory, portfolio, bootstrap_path=root / "seed" / f"{portfolio}.json")
                    name = "pending_orders" if day.endswith("05") else "positions_latest"
                    rows = pd.read_csv(directory / f"{name}.csv")
                    assert reserve in rows.ticker.tolist()
                    assert security_bindings(rows) == {"AAA": "SECURITY:AAA", "BBB": "SECURITY:BBB"}


def test_verified_settlement_survives_restore_only_with_receipt() -> None:
    for proceeds in (0., 1.2345678901234, 4e-13, 1e-18):
        _check_verified_settlement(proceeds, "delisting")
    _check_verified_settlement(4e-13, "cash_merger")
    _check_verified_settlement(9668.111221579571, "cash_merger")
    _check_verified_settlement(190686.89007910222, "cash_merger", single=True)


def _check_verified_settlement(proceeds: float, event_type: str, *, single: bool = False) -> None:
    import math
    from tools.run_daily_simulated_fill_ledger import _settlement_proof
    from unittest import TestCase

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cache = root / "cache_prices"
        cache.mkdir()
        for ticker in ("AAA", "BBB"):
            write_prices(cache, ticker, [100., 101., 102.])
        events = root / "events.csv"
        write_lifecycle(events, event_type=event_type, cash_consideration=str(proceeds))
        if event_type == "delisting":
            data = pd.read_csv(events, keep_default_na=False)
            data["delisting_proceeds"] = proceeds
            data.to_csv(events, index=False)
        portfolios = ("main", "concentrated")
        for portfolio in portfolios:
            write_seed(root / "seed" / f"{portfolio}.json", portfolio)
            write_target(root / "targets" / f"{portfolio}.csv")
        run(args_for(root, "2026-01-05", str(events), suppress_new_orders=single))
        run(args_for(root, "2026-01-06", str(events), suppress_new_orders=single))
        if single:
            shutil.copytree(root / "paper", root / "anchor")
        path = cache / px_cache_name("BBB")
        prices = pd.read_parquet(path)
        prices.loc[pd.Timestamp("2026-01-07")] = prices.iloc[-1]
        prices.to_parquet(path)
        run(args_for(root, "2026-01-07", str(events), suppress_new_orders=single))
        if single:
            require_state_descends_from(root / "paper", root / "anchor")
        for portfolio in portfolios:
            directory = root / "paper" / portfolio
            if single:
                first = pd.read_csv(directory / "fills.csv", dtype=str)
                assert first.previous_event_hash.tolist() == [GENESIS_HASH]
            seed = root / "seed" / f"{portfolio}.json"
            validate_restored_snapshot(directory, portfolio, bootstrap_path=seed)
            fills = pd.read_csv(directory / "fills.csv", float_precision="round_trip")
            settled = fills.loc[fills.event_type == "LIFECYCLE_SETTLEMENT"]
            assert settled.ticker.tolist() == ["AAA"]
            assert settled.fill_price.tolist() == [round(proceeds, 12)]
            total = round(proceeds * float(settled.quantity.iloc[0]), 12)
            assert settled.gross_value.tolist() == settled.cash_delta.tolist() == [total]
            if proceeds == 4e-13:
                assert total > 0 and settled.fill_price.iloc[0] == 0
            assert settled.shares_after.tolist() == [0.]
            assert (fills.loc[fills.event_type == "FILL", "fill_price"] > 0).all()
            path = directory / "manifest.json"
            record = json.loads(path.read_bytes())
            proof = next(iter(record["settlement_receipts"].values()))
            assert proof["events"][0]["verified_proceeds"] == proceeds
            row = settled.iloc[0].to_dict()
            day = pd.Timestamp(row["date"])
            altered = round(proceeds, 12) + max(1e-12, math.ulp(proceeds))
            assert _settlement_proof(row, record, day, altered) is None
            proof["events"][0]["verified_proceeds"] = 10.
            path.write_text(json.dumps(record), encoding="utf-8")
            with TestCase().assertRaisesRegex(PaperLedgerIntegrityError, "lifecycle_fill_contract_invalid"):
                validate_restored_snapshot(directory, portfolio, bootstrap_path=seed)
            if proceeds == 4e-13:
                proof["events"][0]["verified_proceeds"] = proceeds
                path.write_text(json.dumps(record), encoding="utf-8")
                fills.loc[settled.index, "cash_delta"] = 0.
                fills.to_csv(directory / "fills.csv", index=False)
                _reseal_fill_chain(directory)
                with TestCase().assertRaisesRegex(PaperLedgerIntegrityError, "lifecycle_total_mismatch"):
                    validate_restored_snapshot(directory, portfolio, bootstrap_path=seed)


def test_legacy_proceeds_require_original_source_and_digest() -> None:
    from tools.run_daily_simulated_fill_ledger import _prior_settlement_payload
    from tools.security_lifecycle import resolve_security_lifecycle

    with tempfile.TemporaryDirectory() as tmp:
        events = Path(tmp) / "events.csv"
        write_lifecycle(events, cash_consideration="190686.89007910222")
        current = resolve_security_lifecycle(
            events, session_date=pd.Timestamp("2026-01-06"),
            decision_time_utc=pd.Timestamp("2026-01-06T23:00Z"), active_tickers={"AAA", "BBB"},
        )
        # Frozen decision from 304262e5, before receipts were persisted.
        digest = "8e4a8699a809bee7f4aa7e09c6e461d996a8cd9f659f225a408038e4d73a02a6"
        prior = _prior_settlement_payload(current, digest)
        assert prior and canonical_hash(prior) == digest
        assert prior["events"][0]["verified_proceeds"] == 190686.89007910225
        assert current.settlement_payload["events"][0]["verified_proceeds"] == 190686.89007910222
        assert current.snapshot_hash == canonical_hash(current.settlement_payload) != digest
        assert _prior_settlement_payload(current, "f" * 64) is None
        # Even if the decision amounts would match, raw bytes must be unchanged.
        with events.open("ab") as handle:
            handle.write(b"\n")
        assert _prior_settlement_payload(current, digest) is None


def test_prior_positive_settlement_requires_exact_reconstruction() -> None:
    from unittest import TestCase
    from tools.run_daily_simulated_fill_ledger import _settlement_history
    from tools.security_lifecycle import resolve_security_lifecycle

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        events = root / "events.csv"
        write_lifecycle(events)
        original = resolve_security_lifecycle(
            events, session_date=pd.Timestamp("2026-01-06"),
            decision_time_utc=pd.Timestamp("2026-01-06T23:00Z"), active_tickers={"AAA", "BBB"},
        )
        later = resolve_security_lifecycle(
            events, session_date=pd.Timestamp("2026-01-07"),
            decision_time_utc=pd.Timestamp("2026-01-07T23:00Z"), active_tickers={"BBB"},
        )
        directory = root / "main"
        directory.mkdir()
        (root / "summary.json").write_text(json.dumps({"security_lifecycle": original.audit()}))
        (directory / "manifest.json").write_text(json.dumps({
            "as_of_date": original.session_date,
            "security_lifecycle_source_sha256": original.source_sha256,
            "security_lifecycle_snapshot_hash": original.snapshot_hash,
        }))
        fills = pd.DataFrame([dict(event_type="LIFECYCLE_SETTLEMENT", target_hash=original.snapshot_hash)])
        receipts = _settlement_history(directory, fills, later)
        assert receipts == {original.snapshot_hash: original.settlement_payload}
        # A different security in the same snapshot is a directly bound
        # successor which also changed ticker. Do not resolve it unbound.
        approved = pd.read_csv(events, keep_default_na=False)
        write_lifecycle(events, ticker="OLD", event_type="security_successor", successor_ticker="BBB")
        predecessor = pd.read_csv(events, keep_default_na=False)
        write_lifecycle(events, ticker="BBB", event_type="ticker_change", successor_ticker="NEXT")
        rename = pd.read_csv(events, keep_default_na=False)
        pd.concat([approved, predecessor, rename]).to_csv(events, index=False)
        later = resolve_security_lifecycle(
            events, session_date=pd.Timestamp("2026-01-07"),
            decision_time_utc=pd.Timestamp("2026-01-07T23:00Z"), active_tickers={"NEXT"},
        )
        bound = resolve_security_lifecycle(
            events, require_economic_continuity=True, session_date=pd.Timestamp("2026-01-06"),
            decision_time_utc=pd.Timestamp("2026-01-06T23:00Z"), active_tickers={"AAA", "BBB"},
            active_security_ids={"AAA": "SECURITY:AAA", "BBB": "SECURITY:BBB"},
        )
        target = root / "target.csv"
        write_target(target)
        frame = pd.read_csv(target)
        frame["stable_security_id"] = ["SECURITY:AAA", "SECURITY:BBB", ""]
        frame.to_csv(target, index=False)
        source_hash = hashlib.sha256(target.read_bytes()).hexdigest()
        (root / "summary.json").write_text(json.dumps({
            "security_lifecycle": bound.audit(), "portfolios": {"main": {"source_target_sha256": source_hash}},
        }))
        prior = json.loads((directory / "manifest.json").read_bytes())
        prior["security_lifecycle_snapshot_hash"] = bound.snapshot_hash
        prior["security_lifecycle_source_sha256"] = bound.source_sha256
        (directory / "manifest.json").write_text(json.dumps(prior))
        fills["target_hash"] = bound.snapshot_hash
        receipts = _settlement_history(directory, fills, later, target_paths={"main": target})
        assert receipts[bound.snapshot_hash] == bound.settlement_payload
        target.write_bytes(target.read_bytes() + b"\n")
        with TestCase().assertRaisesRegex(PaperLedgerIntegrityError, "prior target changed"):
            _settlement_history(directory, fills, later, target_paths={"main": target})
        (root / "summary.json").write_text("{}")
        with TestCase().assertRaisesRegex(PaperLedgerIntegrityError, "unbound prior settlement"):
            _settlement_history(directory, fills, later)


def main() -> int:
    test_legacy_proceeds_require_original_source_and_digest()
    test_prior_positive_settlement_requires_exact_reconstruction()
    test_verified_settlement_survives_restore_only_with_receipt()
    test_successor_is_not_an_exchange_instruction()
    test_materialized_reserve_does_not_inherit_stock_identity()
    test_rename_during_fill_and_new_buy_binding()
    test_dated_chain_consumed_by_score_preview_and_ledger()
    test_reused_symbol_keeps_identity_across_pending_and_fill()
    test_pending_resolves_once_at_next_close()
    test_next_close_uses_nyse_calendar_and_never_skips_missing_session()
    test_verified_cash_merger_settles_without_future_close_and_cancels_pending()
    test_delayed_catchup_fills_before_terminal_settlement()
    test_ticker_change_uses_successor_exact_close_after_last_trade()
    test_post_cutover_exit_executes_against_predecessor_ledger_position()
    test_last_terminal_stock_materializes_explicit_all_cash_target()
    test_empty_source_target_never_synthesizes_all_cash()
    test_same_session_reuse_without_lifecycle_source_hash_blocks()
    test_bootstrap_does_not_retrade_an_already_effective_target()
    test_same_session_price_revision_reuses_frozen_state_and_input_change_fails_closed()
    test_suppressed_mark_can_transition_once_to_fresh_same_close_target()
    test_restored_snapshot_rejects_resealed_impossible_fill()
    test_restored_snapshot_binds_fill_to_attested_execution_close()
    test_execution_price_source_chronology_fails_closed()
    test_restored_snapshot_rejects_pending_schema_and_domain_tampering()
    test_restored_snapshot_rejects_fill_schema_tampering()
    test_restored_snapshot_rejects_zero_fill_account_totals_tampering()
    test_advancing_snapshot_preserves_restored_fill_header_order()
    print("daily_simulated_fill_ledger_smoke: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
