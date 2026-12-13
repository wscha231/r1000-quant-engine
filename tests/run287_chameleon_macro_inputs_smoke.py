#!/usr/bin/env python3
"""Smoke tests for the Chameleon provenance-complete input normalizer."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
import pandas as pd
import pandas_market_calendars as mcal


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import build_run287_chameleon_macro_inputs as inputs  # noqa: E402


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixture_dates(as_of: str, periods: int = 320) -> pd.DatetimeIndex:
    end = pd.Timestamp(as_of)
    schedule = mcal.get_calendar("NYSE").schedule(
        start_date=(end - pd.DateOffset(years=3)).date().isoformat(),
        end_date=end.date().isoformat(),
    )
    return pd.DatetimeIndex(schedule.index[-periods:]).tz_localize(None).normalize()


def write_source_bundle(root: Path, as_of: str) -> tuple[Path, list[Path]]:
    bundle = root / "source_bundle"
    (bundle / "cboe").mkdir(parents=True)
    (bundle / "fred").mkdir(parents=True)
    (bundle / "prices").mkdir(parents=True)
    dates = fixture_dates(as_of)
    source_files: list[Path] = []

    for offset, symbol in enumerate(("VIX", "VIX3M", "VVIX")):
        path = bundle / "cboe" / f"{symbol}.csv"
        payload = {
            "DATE": [date.strftime("%m/%d/%Y") for date in dates],
            "CLOSE": np.linspace(18.0 + offset, 24.0 + offset, len(dates)),
        }
        if symbol == "VVIX":
            payload["VVIX"] = payload.pop("CLOSE")
        else:
            payload.update(
                {
                    "OPEN": 20.0 + offset,
                    "HIGH": 21.0 + offset,
                    "LOW": 19.0 + offset,
                }
            )
        pd.DataFrame(payload).to_csv(path, index=False)
        source_files.append(path)

    contract = json.loads(inputs.DEFAULT_CONTRACT.read_text(encoding="utf-8"))
    for offset, spec in enumerate(contract["fred"].values()):
        path = bundle / "fred" / f"{spec['series_id']}.csv"
        pd.DataFrame(
            {
                "observation_date": [date.date().isoformat() for date in dates],
                spec["series_id"]: np.linspace(1.0 + offset, 2.0 + offset, len(dates)),
            }
        ).to_csv(path, index=False)
        source_files.append(path)

    for offset, ticker in enumerate(contract["prices"]):
        path = bundle / "prices" / f"{ticker}.parquet"
        close = 100.0 + offset + np.linspace(0.0, 30.0, len(dates))
        pd.DataFrame(
            {
                "Date": dates,
                "Close": close,
                "Volume": np.full(len(dates), 1_000_000 + offset * 10_000),
            }
        ).to_parquet(path, index=False)
        source_files.append(path)
    return bundle, source_files


def build_args(root: Path, bundle: Path, output_name: str, as_of: str) -> argparse.Namespace:
    return argparse.Namespace(
        as_of=as_of,
        output_dir=str(root / output_name),
        contract=str(inputs.DEFAULT_CONTRACT),
        source_bundle=str(bundle),
        price_cache="",
        universe_file="",
        allow_network=False,
        http_timeout_seconds=1,
        run_engine=True,
    )


def test_normalizer_is_free_proxy_report_only_and_fail_closed() -> None:
    as_of = "2025-12-31"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        bundle, source_files = write_source_bundle(root, as_of)
        before = {str(path): sha(path) for path in source_files}
        result = inputs.build(build_args(root, bundle, "ready", as_of))

        assert result["status"] == inputs.READY_STATUS, result
        assert result["truth_class"] == "FREE_PROXY"
        assert result["historical_ab_allowed"] is False
        assert result["report_only"] is True
        assert result["selector_executed"] is False
        assert result["target_books_mutated"] is False
        assert result["trade_intents_written"] is False
        assert result["orders_generated"] is False
        assert result["ledger_mutated"] is False
        assert result["backtest_executed"] is False
        assert result["fullrun_executed"] is False
        assert result["production_activation_allowed"] is False
        assert result["live_trading_enabled"] is False
        assert result["automatic_promotion_allowed"] is False
        assert result["builder_sha256"] == sha(Path(inputs.__file__).resolve())
        assert result["engine_status"] == (
            "READY_CHAMELEON_MACRO_RISK_REPORT_ONLY_DATA_INSUFFICIENT"
        ), result
        assert before == {str(path): sha(path) for path in source_files}

        output = root / "ready"
        metrics = pd.read_csv(output / "input_metrics.csv")
        context = pd.read_csv(output / "input_context.csv")
        audit = pd.read_csv(output / "source_audit.csv")
        engine_manifest = json.loads(
            (output / "shadow_engine" / "manifest.json").read_text(encoding="utf-8")
        )
        assert set(metrics["truth_class"]) == {"FREE_PROXY"}
        assert metrics["source_sha256"].str.fullmatch(r"[0-9a-f]{64}").all()
        assert context["source_sha256"].str.fullmatch(r"[0-9a-f]{64}").all()
        assert not {
            "equity_put_call",
            "index_put_call",
            "put_call_change",
        }.intersection(metrics["component"])
        decision = pd.to_datetime(metrics["decision_time_utc"], utc=True)
        available = pd.to_datetime(metrics["available_from"], utc=True)
        assert available.le(decision).all()
        assert engine_manifest["backtest_executed"] is False
        assert engine_manifest["target_books_mutated"] is False
        assert engine_manifest["truth_class"] == "FREE_PROXY"
        assert audit["provider"].str.contains("FRED|Cboe|daily-bar", regex=True).any()
        assert not (output / "orders.csv").exists()
        assert not (output / "trade_intents.csv").exists()

        empty_bundle = root / "empty_bundle"
        empty_bundle.mkdir()
        blocked = inputs.build(build_args(root, empty_bundle, "blocked", as_of))
        assert blocked["status"] == inputs.BLOCKED_STATUS
        assert blocked["blockers"] == [
            "InputContractError:no_normalized_metric_rows"
        ]
        assert (root / "blocked" / "manifest.json").is_file()

        alternate_contract = root / "alternate_contract.json"
        alternate_contract.write_text(
            inputs.DEFAULT_CONTRACT.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        noncanonical_args = build_args(root, bundle, "noncanonical", as_of)
        noncanonical_args.contract = str(alternate_contract)
        noncanonical = inputs.build(noncanonical_args)
        assert noncanonical["status"] == inputs.BLOCKED_STATUS
        assert noncanonical["blockers"][0].startswith(
            "InputContractError:noncanonical_contract_path:"
        )


def test_source_identity_date_and_cross_section_guards() -> None:
    evidence = json.loads(
        (
            ROOT
            / "docs"
            / "run287_chameleon_macro_input_shadow_evidence_20260829.json"
        ).read_text(encoding="utf-8")
    )
    assert evidence["historical_ab_allowed"] is False
    assert evidence["report_only"] is True
    assert [run["artifact_id"] for run in evidence["runs"]] == [
        "run287_chameleon_macro_input_shadow_20260622_20260829_v6",
        "run287_chameleon_macro_input_shadow_20260702_20260829_v7",
    ]
    for run in evidence["runs"]:
        assert all(
            len(digest) == 64 and set(digest) <= set("0123456789abcdef")
            for digest in run["sha256"].values()
        )

    fred = b"observation_date,WRONG\n2025-01-02,1.5\n"
    try:
        inputs.normalize_fred(fred, "EXPECTED")
    except inputs.InputContractError as exc:
        assert str(exc) == "fred_expected_series_column_missing:EXPECTED"
    else:
        raise AssertionError("mislabeled FRED series was accepted")
    try:
        inputs.normalize_fred(
            b"observation_date,EXPECTED\n2025-01-02,1.0\n2025-01-02,2.0\n",
            "EXPECTED",
        )
    except inputs.InputContractError as exc:
        assert str(exc) == "fred_duplicate_observation_date"
    else:
        raise AssertionError("duplicate FRED observations were accepted")
    try:
        inputs.normalize_fred(
            b"observation_date,EXPECTED\n2025-01-02,1.0\n2025-01-02 00:00:00,2.0\n",
            "EXPECTED",
        )
    except inputs.InputContractError as exc:
        assert str(exc) == "fred_duplicate_observation_date"
    else:
        raise AssertionError("normalized duplicate FRED observations were accepted")
    try:
        inputs.normalize_fred(
            b"observation_date,EXPECTED\n2025-01-02 12:00:00,1.0\n",
            "EXPECTED",
        )
    except inputs.InputContractError as exc:
        assert str(exc) == "fred_non_midnight_observation_date"
    else:
        raise AssertionError("intraday FRED observation was accepted")
    try:
        inputs.normalize_fred(
            b"observation_date,DGS10,dgs10\n2025-01-02,1.0,2.0\n",
            "DGS10",
        )
    except inputs.InputContractError as exc:
        assert str(exc) == "fred_colliding_normalized_columns:dgs10"
    else:
        raise AssertionError("colliding FRED columns were accepted")
    try:
        inputs.normalize_fred(
            b"observation_date,DGS10\n2025-01-02,inf\n",
            "DGS10",
        )
    except inputs.InputContractError as exc:
        assert str(exc) == "fred_non_finite_value"
    else:
        raise AssertionError("non-finite FRED value was accepted")

    try:
        inputs.normalize_cboe(
            b"DATE,WRONG\n01/02/2025,18.0\n",
            "VIX",
        )
    except inputs.InputContractError as exc:
        assert str(exc) == "cboe_date_or_close_column_missing"
    else:
        raise AssertionError("mislabeled Cboe series was accepted")
    try:
        inputs.normalize_cboe(
            b"DATE,CLOSE\n01/02/2025,18.0\n01/02/2025,19.0\n",
            "VIX",
        )
    except inputs.InputContractError as exc:
        assert str(exc) == "cboe_duplicate_observation_date"
    else:
        raise AssertionError("duplicate Cboe observations were accepted")
    try:
        inputs.normalize_cboe(
            b"DATE,CLOSE\n01/02/2025,18.0\n2025-01-02 00:00:00,19.0\n",
            "VIX",
        )
    except inputs.InputContractError as exc:
        assert str(exc) == "cboe_duplicate_observation_date"
    else:
        raise AssertionError("normalized duplicate Cboe observations were accepted")
    try:
        inputs.normalize_cboe(
            b"DATE,CLOSE\n2025-01-02 12:00:00,18.0\n",
            "VIX",
        )
    except inputs.InputContractError as exc:
        assert str(exc) == "cboe_non_midnight_observation_date"
    else:
        raise AssertionError("intraday Cboe observation was accepted")
    try:
        inputs.normalize_cboe(
            b"DATE,CLOSE,close\n01/02/2025,18.0,19.0\n",
            "VIX",
        )
    except inputs.InputContractError as exc:
        assert str(exc) == "cboe_colliding_normalized_columns:CLOSE"
    else:
        raise AssertionError("colliding Cboe columns were accepted")
    try:
        inputs.normalize_cboe(
            b"DATE,CLOSE,VIX\n01/02/2025,18.0,19.0\n",
            "VIX",
        )
    except inputs.InputContractError as exc:
        assert str(exc) == "cboe_ambiguous_value_column"
    else:
        raise AssertionError("ambiguous Cboe value columns were accepted")
    try:
        inputs.normalize_cboe(
            b"DATE,CLOSE\n01/02/2025,inf\n",
            "VIX",
        )
    except inputs.InputContractError as exc:
        assert str(exc) == "cboe_non_finite_value"
    else:
        raise AssertionError("non-finite Cboe value was accepted")
    vvix = inputs.normalize_cboe(
        b"DATE,VVIX\n01/02/2025,90.0\n",
        "VVIX",
    )
    assert vvix["value"].tolist() == [90.0]

    holiday_release = inputs.fred_available_from(
        pd.Series(pd.to_datetime(["2025-07-03"])),
        "NEXT_BUSINESS_DAY_END_UTC",
    )
    assert holiday_release.iloc[0] == pd.Timestamp("2025-07-07T23:59:59Z")

    assert inputs.normalize_universe_tickers(
        pd.Series(["MSFT", "CASH", "__CASH__", "AAPL"]),
        1_200,
    ) == ["AAPL", "MSFT"]
    assert inputs.normalize_universe_sectors(
        pd.DataFrame(
            {
                "ticker": ["AAPL", "aapl", "CASH"],
                "sector": ["Technology", "technology", "Cash"],
            }
        ),
        "ticker",
        "sector",
    ) == {"AAPL": "technology"}
    try:
        inputs.normalize_universe_sectors(
            pd.DataFrame(
                {
                    "ticker": ["AAPL", "aapl"],
                    "sector": ["Technology", "Energy"],
                }
            ),
            "ticker",
            "sector",
        )
    except inputs.InputContractError as exc:
        assert str(exc) == "universe_conflicting_sector_assignment:AAPL"
    else:
        raise AssertionError("conflicting sector assignments were accepted")

    consumed: dict[str, str] = {}
    repeated_path = Path("repeated-price.parquet")
    inputs.record_consumed_input(consumed, repeated_path, "a" * 64)
    inputs.record_consumed_input(consumed, repeated_path, "a" * 64)
    try:
        inputs.record_consumed_input(consumed, repeated_path, "b" * 64)
    except inputs.InputContractError as exc:
        assert str(exc).startswith("source_changed_between_repeated_reads:")
    else:
        raise AssertionError("conflicting repeated-read digest was accepted")

    prices = inputs.normalize_price_frame(
        pd.DataFrame(
            {
                "Date": ["2025-01-02", "2025-01-03"],
                "Close": [100.0, 101.0],
                "Adj Close": [90.0, 91.0],
                "Volume": [1_000, 1_100],
            }
        )
    )
    assert prices["close"].tolist() == [90.0, 91.0]
    assert prices["raw_close"].tolist() == [100.0, 101.0]
    try:
        inputs.normalize_price_frame(
            pd.DataFrame(
                {
                    "Date": ["2025-01-02"],
                    "Close": [100.0],
                    "Volume": [-1.0],
                }
            )
        )
    except inputs.InputContractError as exc:
        assert str(exc) == "negative_price_volume"
    else:
        raise AssertionError("negative price volume was accepted")
    for column, value, expected in (
        ("Close", np.inf, "non_finite_price_close"),
        ("Volume", np.inf, "non_finite_price_volume"),
    ):
        payload = {"Date": ["2025-01-02"], "Close": [100.0], "Volume": [1.0]}
        payload[column] = [value]
        try:
            inputs.normalize_price_frame(pd.DataFrame(payload))
        except inputs.InputContractError as exc:
            assert str(exc) == expected
        else:
            raise AssertionError(f"non-finite {column} was accepted")
    try:
        inputs.normalize_price_frame(
            pd.DataFrame(columns=["Date", "Close", "Volume"])
        )
    except inputs.InputContractError as exc:
        assert str(exc) == "empty_normalized_price_frame"
    else:
        raise AssertionError("empty price frame was accepted")
    try:
        inputs.normalize_price_frame(
            pd.DataFrame(
                [["2025-01-02", 100.0, 101.0]],
                columns=["Date", "Close", "close"],
            )
        )
    except inputs.InputContractError as exc:
        assert str(exc) == "price_colliding_normalized_columns:close"
    else:
        raise AssertionError("colliding price columns were accepted")

    with tempfile.TemporaryDirectory() as raw_tmp:
        destination = Path(raw_tmp) / "raw.csv"
        raw = b"DATE,CLOSE\n01/02/2025,18.0\n"
        destination.write_bytes(raw)
        bound_inputs: dict[str, str] = {}
        digest = inputs.bind_raw_copy(raw, destination, bound_inputs)
        assert digest == sha(destination)
        assert bound_inputs[str(destination.resolve())] == digest

    for bad_dates, expected in (
        (["2025-01-02T00:00:00-05:00"], "timezone_aware_daily_price_date"),
        (["2025-01-02 16:00:00"], "non_midnight_daily_price_timestamp"),
        (["2025-01-02", "2025-01-02"], "duplicate_daily_price_date"),
    ):
        try:
            inputs.normalize_price_frame(
                pd.DataFrame({"Date": bad_dates, "Close": [100.0] * len(bad_dates)})
            )
        except inputs.InputContractError as exc:
            assert str(exc) == expected
        else:
            raise AssertionError(f"invalid daily dates accepted: {bad_dates}")

    dates = pd.date_range("2024-01-01", periods=200, freq="B")
    columns = [f"S{number:03d}" for number in range(500)]
    close = pd.DataFrame(100.0, index=dates, columns=columns)
    close.iloc[0, -1] = np.nan
    volume = pd.DataFrame(1_000_000.0, index=dates, columns=columns)
    components, counts = inputs.compute_universe_components(close, volume, 500)
    assert int(close.iloc[-1].notna().sum()) == 500
    assert int(counts["pct_above_ma200"].iloc[-1]) == 499
    assert pd.isna(components["pct_above_ma200"].iloc[-1])

    turnover_dates = pd.date_range("2025-01-01", periods=2, freq="B")
    adjusted = pd.DataFrame(
        {"UP": [100.0, 110.0], "DOWN": [100.0, 90.0]},
        index=turnover_dates,
    )
    raw_close = pd.DataFrame(
        {"UP": [100.0, 220.0], "DOWN": [100.0, 45.0]},
        index=turnover_dates,
    )
    turnover_volume = pd.DataFrame(1.0, index=turnover_dates, columns=adjusted.columns)
    turnover_components, _ = inputs.compute_universe_components(
        adjusted,
        turnover_volume,
        1,
        raw_close,
    )
    assert np.isclose(
        turnover_components["adv_decl_dollar_volume_ratio"].iloc[-1],
        220.0 / 45.0,
    )

    stale = pd.Series([0.4, 0.5, np.nan], index=pd.date_range("2025-01-01", periods=3))
    assert inputs.current_observed_history(stale, stale.index[-1]).empty

    correlation_dates = pd.date_range("2024-01-01", periods=80, freq="B")
    base_returns = pd.DataFrame(
        {
            "A": np.linspace(-0.02, 0.03, len(correlation_dates)),
            "B": np.sin(np.arange(len(correlation_dates)) / 5.0) / 100.0,
            "C": np.cos(np.arange(len(correlation_dates)) / 7.0) / 100.0,
        },
        index=correlation_dates,
    )
    correlation_close = 100.0 * (1.0 + base_returns).cumprod()
    correlation_close.loc[correlation_dates[10:26], "A"] = np.nan
    correlation_volume = pd.DataFrame(
        1_000_000.0,
        index=correlation_dates,
        columns=correlation_close.columns,
    )
    correlation_components, _ = inputs.compute_universe_components(
        correlation_close,
        correlation_volume,
        1,
    )
    realized_returns = correlation_close.pct_change(fill_method=None)
    market_return = realized_returns.mean(axis=1)
    expected_correlations = []
    for column in realized_returns.columns:
        pairs = pd.concat(
            [realized_returns[column], market_return],
            axis=1,
        ).tail(63).dropna()
        if len(pairs) >= 40:
            expected_correlations.append(pairs.iloc[:, 0].corr(pairs.iloc[:, 1]))
    assert np.isclose(
        correlation_components["stock_correlation"].iloc[-1],
        np.mean(expected_correlations),
    )


def test_empty_context_header_engine_propagation_and_input_limits() -> None:
    as_of = "2025-12-31"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        bundle, _ = write_source_bundle(root, as_of)

        timestamp_args = build_args(
            root, bundle, "timestamp_as_of", "2025-12-31T12:00:00-05:00"
        )
        timestamp_result = inputs.build(timestamp_args)
        assert timestamp_result["status"] == inputs.BLOCKED_STATUS
        assert timestamp_result["blockers"] == [
            "InputContractError:invalid_as_of_date:2025-12-31T12:00:00-05:00"
        ]

        maximum = json.loads(
            inputs.DEFAULT_CONTRACT.read_text(encoding="utf-8")
        )["history"]["maximum_universe_symbols"]
        universe_path = root / "oversized_universe.csv"
        pd.DataFrame(
            {"ticker": [f"S{number:04d}" for number in range(maximum + 1)]}
        ).to_csv(universe_path, index=False)
        oversized_args = build_args(root, bundle, "oversized", as_of)
        oversized_args.universe_file = str(universe_path)
        oversized_args.run_engine = False
        oversized = inputs.build(oversized_args)
        assert oversized["status"] == inputs.BLOCKED_STATUS
        assert "universe_symbol_count_exceeds_maximum" in oversized["blockers"][0]

        minimal = root / "minimal"
        (minimal / "cboe").mkdir(parents=True)
        dates = fixture_dates(as_of)
        pd.DataFrame(
            {
                "DATE": [date.strftime("%m/%d/%Y") for date in dates],
                "CLOSE": np.linspace(18.0, 24.0, len(dates)),
            }
        ).to_csv(minimal / "cboe" / "VIX.csv", index=False)
        header_only = inputs.build(build_args(root, minimal, "header_only", as_of))
        assert header_only["status"] == inputs.READY_STATUS, header_only
        context = pd.read_csv(root / "header_only" / "input_context.csv")
        assert context.empty
        assert set(inputs.risk_engine.CONTEXT_REQUIRED_COLUMNS).issubset(context.columns)

        original_build = inputs.risk_engine.build
        try:
            inputs.risk_engine.build = lambda _: {
                "status": inputs.risk_engine.BLOCKED_STATUS
            }
            propagated = inputs.build(
                build_args(root, minimal, "engine_blocked", as_of)
            )
        finally:
            inputs.risk_engine.build = original_build
        assert propagated["status"] == inputs.BLOCKED_STATUS
        assert propagated["blockers"] == [
            "InputContractError:shadow_engine_not_ready:"
            + inputs.risk_engine.BLOCKED_STATUS
        ]


def test_explicit_missing_release_blocks_prior_value_until_next_release() -> None:
    raw = (
        b"observation_date,DGS10\n2026-11-03,4.2\n"
        b"2026-11-04,.\n2026-11-05,4.4\n"
    )
    legacy = inputs.normalize_fred(raw, "DGS10")
    observations = inputs.normalize_fred(raw, "DGS10", preserve_missing=True)
    if len(legacy) != 2 or len(observations) != 3:
        raise AssertionError("Explicit missing preservation changed the default reader")
    calendar = inputs.build_calendar(
        pd.Timestamp("2026-11-10"), inputs.load_contract(inputs.DEFAULT_CONTRACT)
    )
    aligned = inputs.align_releases(
        calendar,
        observations,
        inputs.fred_available_from(
            observations["observation_date"], "NEXT_BUSINESS_DAY_END_UTC"
        ),
        preserve_missing=True,
    )
    before = aligned.loc[pd.Timestamp("2026-11-05")]
    missing = aligned.loc[pd.Timestamp("2026-11-06")]
    after = aligned.loc[pd.Timestamp("2026-11-09")]
    if before["value"] != 4.2 or not pd.isna(missing["value"]) or after["value"] != 4.4:
        raise AssertionError("Explicit missing release resurrected the previous value")
    if missing["source_observation_date"] != pd.Timestamp("2026-11-04"):
        raise AssertionError("Missing release lost its original observation date")
    if aligned.loc[pd.Timestamp("2026-11-10"), "value"] != 4.4:
        raise AssertionError("Ordinary gaps between releases changed")
    tied = inputs.align_releases(
        calendar,
        observations.iloc[:2].iloc[::-1],
        pd.Series(pd.to_datetime(["2026-11-05T00:00:00Z"] * 2), index=[1, 0]),
        preserve_missing=True,
    )
    if not pd.isna(tied.loc[pd.Timestamp("2026-11-06"), "value"]):
        raise AssertionError("Equal availability clocks resurrected an older release")
    reversed_values = observations.iloc[:2].iloc[::-1].copy()
    reversed_values["value"] = [4.4, 4.2]
    default_tied = inputs.align_releases(
        calendar,
        reversed_values,
        pd.Series(pd.to_datetime(["2026-11-05T00:00:00Z"] * 2), index=[1, 0]),
    )
    if default_tied.loc[pd.Timestamp("2026-11-06"), "value"] != 4.2:
        raise AssertionError("Default aligner tie behavior changed")

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        bundle, _ = write_source_bundle(root, "2026-11-09")
        path = bundle / "fred" / "DGS10.csv"
        frame = pd.read_csv(path)
        frame.loc[frame["observation_date"] == "2026-11-04", "DGS10"] = np.nan
        frame.to_csv(path, index=False)
        (bundle / "fred" / "BAMLH0A0HYM2.csv").write_bytes(
            b"observation_date,BAMLH0A0HYM2\n2026-11-02,3.8\n"
            b"2026-11-03,4.2\n2026-11-04,.\n2026-11-05,4.4\n"
        )
        args = build_args(root, bundle, "missing_release", "2026-11-09")
        args.run_engine = False
        result = inputs.build(args)
        if result["status"] != inputs.READY_STATUS:
            raise AssertionError("Bounded missing source blocked unrelated inputs")
        metrics = pd.read_csv(root / "missing_release" / "input_metrics.csv")
        current = metrics[metrics["decision_date"] == "2026-11-06"]
        blocked_components = {"curve_2y10y_stress", "curve_3m10y_stress"}
        if blocked_components.intersection(current["component"]):
            raise AssertionError("Normal build emitted a current curve from a missing yield")
        if current.empty:
            raise AssertionError("Unrelated current metrics were removed")
        context = pd.read_csv(root / "missing_release" / "input_context.csv").set_index("decision_date")
        if not pd.isna(context.loc["2026-11-06", "hy_spread_widening"]):
            raise AssertionError("Missing current HY resurrected an older widening flag")
        if context.loc["2026-11-05", "hy_spread_widening"] != True:
            raise AssertionError("Valid current HY widening changed")
        if context.loc["2026-11-09", "hy_spread_widening"] != True:
            raise AssertionError("New valid HY release did not resume context")


def test_vix_timed_capture_collects_only_fresh_exact_session_body() -> None:
    day = "2026-12-09"
    body = b"DATE,CLOSE\n2026-12-09,18\n"
    valid_clock = datetime(2026, 12, 9, 21, 15, tzinfo=timezone.utc)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        for key, raw, status, cached, second, expected in (
            ("fresh_integer", body, 200, False, 0, True),
            ("fresh_decimal", b"DATE,OPEN,HIGH,LOW,CLOSE\n12/09/2026,18.100000,18.500000,18.010000,18.260000\n",
             200, False, 0, True),
            ("boolean_true", b"DATE,CLOSE\n2026-12-09,True\n", 200, False, 0, False),
            ("boolean_false", b"DATE,CLOSE\n2026-12-09,False\n", 200, False, 0, False),
            ("not_a_number", b"DATE,CLOSE\n2026-12-09,NaN\n", 200, False, 0, False),
            ("infinite", b"DATE,CLOSE\n2026-12-09,inf\n", 200, False, 0, False),
            ("overflow", b"DATE,CLOSE\n2026-12-09,1e999\n", 200, False, 0, False),
            ("zero", b"DATE,CLOSE\n2026-12-09,0\n", 200, False, 0, False),
            ("negative", b"DATE,CLOSE\n2026-12-09,-1\n", 200, False, 0, False),
            ("missing_close", b"DATE,CLOSE\n2026-12-09,\n", 200, False, 0, False),
            ("duplicate_day", b"DATE,CLOSE\n2026-12-09,18\n12/09/2026,19\n", 200, False, 0, False),
            ("late", body, 200, False, 1, True),
            ("before_close", body, 200, False, -901, False),
            ("cached", body, 200, True, 0, False),
            ("not_modified", body, 304, False, 0, False),
            ("empty", b"", 200, False, 0, False),
            ("denied", body, 403, False, 0, False),
            ("stale", b"DATE,CLOSE\n2026-12-08,18\n", 200, False, 0, False),
        ):
            bundle = root / (key + "_bundle")
            (bundle / "prices").mkdir(parents=True)
            dates = fixture_dates(day, 28)
            pd.DataFrame({"Date": dates, "Close": np.arange(len(dates)) + 100,
                          "Volume": 1_000_000}).to_csv(bundle / "prices/SPY.csv", index=False)
            if cached:
                (bundle / "cboe").mkdir()
                (bundle / "cboe/VIX.csv").write_bytes(body)
            output = root / key
            args = argparse.Namespace(as_of=day, contract=str(inputs.DEFAULT_CONTRACT),
                source_bundle=str(bundle), price_cache="", universe_file="", output_dir=str(output),
                allow_network=True, http_timeout_seconds=1, run_engine=False)
            vix_url = inputs.load_contract(inputs.DEFAULT_CONTRACT)["cboe"]["VIX"]
            response = Mock(status_code=status, content=raw)
            if status == 403:
                response.raise_for_status.side_effect = inputs.requests.HTTPError("fixture forbidden")

            def fetch(url, **_):
                if url != vix_url:
                    raise inputs.requests.HTTPError("fixture source absent")
                assert not cached
                return response

            received = valid_clock + timedelta(seconds=second)
            with patch.object(inputs.requests, "get", side_effect=fetch), patch.object(inputs, "datetime") as clock:
                clock.now.return_value = received
                manifest = inputs.build(args)
            assert manifest["status"] == inputs.READY_STATUS, manifest
            assert manifest["truth_class"] == "FREE_PROXY" and not manifest["historical_ab_allowed"]
            lineage = json.loads((output / "source_lineage.json").read_bytes())
            receipt = output / "vix_timed_capture.json"
            if expected:
                assert json.loads(receipt.read_bytes()) == {
                    "schema": inputs.VIX_CAPTURE_SCHEMA,
                    "original_sha256": hashlib.sha256(raw).hexdigest(),
                    "observation_date": day,
                    "body_received_at_utc": received.isoformat(),
                }
                assert lineage[inputs.VIX_CAPTURE_LINEAGE_KEY] == sha(receipt)
                assert sha(output / inputs.VIX_CAPTURE_ORIGINAL) == hashlib.sha256(raw).hexdigest()
            else:
                assert not receipt.exists()
                assert (inputs.VIX_CAPTURE_LINEAGE_KEY in lineage) == (not cached)
                assert lineage.get(inputs.VIX_CAPTURE_LINEAGE_KEY) is None


def test_treasury_holiday_non_observation_keeps_original_clocks_and_business_day_blocks() -> None:
    calendar = inputs.build_calendar(
        pd.Timestamp("2026-11-16"), inputs.load_contract(inputs.DEFAULT_CONTRACT)
    )
    for series in sorted(inputs.TREASURY_DAILY_YIELD_SERIES):
        raw = ("observation_date," + series + "\n2026-11-10,4.1\n"
               "2026-11-11,\n2026-11-12,4.2\n").encode()
        observed = inputs.normalize_fred(raw, series, preserve_missing=True)
        if observed["observation_date"].dt.strftime("%Y-%m-%d").tolist() != ["2026-11-10", "2026-11-12"]:
            raise AssertionError("Treasury holiday created an observation")
        if observed.attrs["scheduled_non_observation_dates"] != ["2026-11-11"]:
            raise AssertionError("Holiday classification lost its audit dates")
        dot = inputs.normalize_fred(raw.replace(b"2026-11-11,\n", b"2026-11-11,.\n"), series, preserve_missing=True)
        pd.testing.assert_frame_equal(observed, dot)
        aligned = inputs.align_releases(calendar, observed, inputs.fred_available_from(
            observed["observation_date"], "NEXT_BUSINESS_DAY_END_UTC"), preserve_missing=True)
        prior = aligned.loc[pd.Timestamp("2026-11-13")]
        if prior["value"] != 4.1 or prior["source_observation_date"] != pd.Timestamp("2026-11-10") or prior["available_from"] != pd.Timestamp("2026-11-12T23:59:59Z"):
            raise AssertionError("Holiday handling changed an original value or clock")
        if not pd.isna(aligned.loc[pd.Timestamp("2026-11-12"), "value"]) or aligned.loc[pd.Timestamp("2026-11-16"), "value"] != 4.2:
            raise AssertionError("An unavailable next observation leaked into a decision")
        future = inputs.normalize_fred(raw + b"2026-11-13,99\n", series, preserve_missing=True)
        expanded = inputs.align_releases(calendar, future, inputs.fred_available_from(
            future["observation_date"], "NEXT_BUSINESS_DAY_END_UTC"), preserve_missing=True)
        pd.testing.assert_frame_equal(aligned.loc[:"2026-11-13"], expanded.loc[:"2026-11-13"])
        for day, token in (("2026-11-04", "."), ("2026-11-04", ""),
                           ("2026-11-11", "bad"), ("2026-11-11", "NaN"),
                           ("2026-11-11", "NA"), ("2026-11-11", "4.3")):
            check = inputs.normalize_fred(("observation_date," + series + "\n" + day + "," + token + "\n").encode(), series, preserve_missing=True)
            if len(check) != 1 or check.attrs["scheduled_non_observation_dates"]:
                raise AssertionError("Unscheduled holiday rule hid a value or actual missing input")
    other = inputs.normalize_fred(b"observation_date,BAMLH0A0HYM2\n2026-11-11,.\n", "BAMLH0A0HYM2", preserve_missing=True)
    if len(other) != 1 or not pd.isna(other.iloc[0]["value"]):
        raise AssertionError("Treasury holiday handling affected a different provider series")


def test_rrp_reviewed_non_operation_keeps_real_clocks_and_other_gaps_blocking() -> None:
    # Contract fixture reproducing the observed November 26, 2026 marker.
    # It is not a replacement for the retained original or historical PIT.
    raw = (b"observation_date,RRPTSYD\n2026-11-24,0.301\n"
           b"2026-11-25,0.300\n2026-11-26,.\n2026-11-27,0.350\n")
    calendar = pd.DataFrame({
        "decision_date": ["2026-11-27", "2026-11-30", "2026-12-01"],
        "decision_time_utc": ["2026-11-27T18:15:00Z", "2026-11-30T21:15:00Z", "2026-12-01T21:15:00Z"],
    })
    observed = inputs.normalize_fred(raw, "RRPTSYD", preserve_missing=True)
    if observed.attrs["scheduled_non_observation_dates"] != ["2026-11-26"]:
        raise AssertionError("Reviewed RRPTSYD non-operation date was not classified")
    if observed["observation_date"].dt.strftime("%Y-%m-%d").tolist() != ["2026-11-24", "2026-11-25", "2026-11-27"]:
        raise AssertionError("RRPTSYD rule created or removed a real observation")
    def aligned(frame):
        return inputs.align_releases(calendar, frame, inputs.fred_available_from(
            frame["observation_date"], "NEXT_BUSINESS_DAY_END_UTC"), preserve_missing=True)
    result = aligned(observed)
    expected = [
        ("2026-11-27", 0.301, "2026-11-24", "2026-11-25T23:59:59Z"),
        ("2026-11-30", 0.300, "2026-11-25", "2026-11-27T23:59:59Z"),
        ("2026-12-01", 0.350, "2026-11-27", "2026-11-30T23:59:59Z"),
    ]
    for decision, value, observation, available in expected:
        row = result.loc[pd.Timestamp(decision)]
        if row["value"] != value or row["source_observation_date"] != pd.Timestamp(observation) or row["available_from"] != pd.Timestamp(available):
            raise AssertionError("RRPTSYD correction changed real values or original clocks")
    empty = inputs.normalize_fred(raw.replace(b"2026-11-26,.\n", b"2026-11-26,\n"), "RRPTSYD", preserve_missing=True)
    pd.testing.assert_frame_equal(observed, empty)
    future = inputs.normalize_fred(raw + b"2026-11-30,99.0\n", "RRPTSYD", preserve_missing=True)
    pd.testing.assert_frame_equal(result, aligned(future))
    for day, token in [
        ("2026-11-24", "."), ("2026-11-24", ""),
        ("2026-11-26", "NA"), ("2026-11-26", "NaN"), ("2026-11-26", "bad"),
        ("2026-11-26", "0.0"), ("2026-11-26", "0.4"),
        ("2026-07-03", "."), ("2026-11-11", "."), ("2027-11-25", "."),
    ]:
        check = inputs.normalize_fred(("observation_date,RRPTSYD\n" + day + "," + token + "\n").encode(), "RRPTSYD", preserve_missing=True)
        if len(check) != 1 or check.attrs["scheduled_non_observation_dates"]:
            raise AssertionError("RRPTSYD rule hid an unreviewed gap or a finite value")
    for series in ["BAMLH0A0HYM2", "BAMLC0A0CM", "WALCL", "WDTGAL", "RRPONTSYD"]:
        check = inputs.normalize_fred(("observation_date," + series + "\n2026-11-26,.\n").encode(), series, preserve_missing=True)
        if len(check) != 1 or check.attrs["scheduled_non_observation_dates"] or not pd.isna(check.iloc[0]["value"]):
            raise AssertionError("RRPTSYD correction widened to another source series")
    missing_day = inputs.normalize_fred(raw.replace(b"2026-11-25,0.300", b"2026-11-25,."), "RRPTSYD", preserve_missing=True)
    if not pd.isna(aligned(missing_day).loc[pd.Timestamp("2026-11-30"), "value"]):
        raise AssertionError("Ordinary business-day missing observation resurrected an earlier value")
    legacy = inputs.normalize_fred(raw, "RRPTSYD")
    if len(legacy) != 3 or legacy.attrs["scheduled_non_observation_dates"]:
        raise AssertionError("Default legacy reader semantics changed")


def main() -> int:
    test_normalizer_is_free_proxy_report_only_and_fail_closed()
    test_source_identity_date_and_cross_section_guards()
    test_empty_context_header_engine_propagation_and_input_limits()
    test_explicit_missing_release_blocks_prior_value_until_next_release()
    test_vix_timed_capture_collects_only_fresh_exact_session_body()
    test_treasury_holiday_non_observation_keeps_original_clocks_and_business_day_blocks()
    test_rrp_reviewed_non_operation_keeps_real_clocks_and_other_gaps_blocking()
    print("run287_chameleon_macro_inputs_smoke: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
