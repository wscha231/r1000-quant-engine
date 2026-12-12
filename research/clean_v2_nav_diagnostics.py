"""Audit paired, frozen research NAVs. Never issues promotion evidence."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pandas_market_calendars as calendars

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import run_run287_multiple_testing_gate as gate

CONTROL = "off_0_0"
BOOKS = ("main", "conc")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def read_books(directory: Path, manifest_sha: str) -> dict[str, pd.DataFrame]:
    raw = (directory / "manifest.json").read_bytes()
    require(sha(raw) == manifest_sha, "manifest hash mismatch")
    manifest = json.loads(raw)
    books = {}
    for book in BOOKS:
        key = f"{book}/nav.csv"
        data = (directory / key).read_bytes()
        require(sha(data) == manifest[key], "unverified NAV")
        header = next(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
        require(len(set(header)) == len(header) and all(header), "duplicate or empty label")
        nav = pd.read_csv(io.BytesIO(data), index_col="date", parse_dates=["date"],
                          float_precision="round_trip")
        require(isinstance(nav.index, pd.DatetimeIndex) and nav.index.is_unique, "invalid dates")
        require(len(nav) > 1 and nav.index.is_monotonic_increasing, "unordered dates")
        dates = calendars.get_calendar("NYSE").valid_days(nav.index[0], nav.index[-1])
        require(nav.index.equals(dates.tz_localize(None)), "missing NYSE close")
        require(np.isfinite(nav.to_numpy()).all() and (nav > 0).all().all(), "invalid NAV")
        require((nav.iloc[0] == 100000).all(), "initial capital mismatch")
        require(CONTROL in nav and "SPY" in nav, "missing control or benchmark")
        books[book] = nav
    require(books["main"].SPY.equals(books["conc"].SPY), "benchmark or calendar mismatch")
    require(books["main"].columns.equals(books["conc"].columns), "trial mapping mismatch")
    return books


def matrix_hash(frame: pd.DataFrame) -> str:
    raw = frame.to_csv(float_format="%.17g", lineterminator="\n").encode()
    return sha(raw)


def evaluate_family(returns: pd.DataFrame, differences: pd.DataFrame) -> dict:
    thresholds = gate.CANONICAL_THRESHOLDS
    trim = len(returns) % thresholds["cscv_contiguous_blocks"]
    trimmed = returns.iloc[trim:]
    require(len(trimmed) >= thresholds["minimum_synchronous_observations"], "PBO sample too short")
    require(returns.index.equals(differences.index) and returns.index.is_unique
            and returns.index.is_monotonic_increasing, "misaligned alternatives")
    for frame in (returns, differences):
        require(frame.shape[1] >= thresholds["minimum_trials"], "too few trials")
        require(np.isfinite(frame.to_numpy()).all(), "nonfinite daily return")
        require((frame.std() > 0).all(), "constant trial")
        require(not frame.T.duplicated().any() and frame.columns.is_unique, "duplicate trial")
    columns = list(returns.columns)
    matrix = returns.to_numpy()
    probabilities = {}
    for idx, label in enumerate(columns):
        stats = gate.deflated_sharpe(matrix, columns, idx)
        probabilities[label] = {k: stats[k] for k in ("probability", "annualized_sharpe", "passed")}
    pbo, _ = gate.cscv_pbo(trimmed.to_numpy(), columns)
    wrc = gate.white_reality_check(differences.to_numpy(), list(differences.columns))
    wrc["null_hypothesis"] = "No alternative has positive expected daily return over its own book control"
    return {
        "trials": len(columns), "comparisons": differences.shape[1],
        "dsr_rf_zero": probabilities,
        "pbo_sharpe_selection": pbo, "white_rc": wrc,
        "pbo_excluded_dates": list(returns.index[:trim].strftime("%Y-%m-%d")),
        "returns_sha256": matrix_hash(returns),
        "pbo_returns_sha256": matrix_hash(trimmed),
        "differences_sha256": matrix_hash(differences),
    }


def diagnostic(directory: Path, manifest_sha: str) -> dict:
    require(not gate.validate_contract(json.loads(gate.DEFAULT_CONTRACT.read_bytes())), "contract drift")
    books = read_books(directory, manifest_sha)
    dates = books["main"].index
    years = (dates[-1] - dates[0]).days / 365.25
    families = {}
    accounts = {}
    absolute, relative = [], []
    for book, nav in books.items():
        returns = nav.drop(columns="SPY").pct_change(fill_method=None).iloc[1:]
        delta = returns.drop(columns=CONTROL).sub(returns[CONTROL], axis=0)
        absolute.append(returns.add_prefix(book + "/"))
        relative.append(delta.add_prefix(book + "/"))
        families[book] = evaluate_family(absolute[-1], relative[-1])
        baseline = (nav[CONTROL].iloc[-1] / nav[CONTROL].iloc[0]) ** (1 / years) - 1
        for column in returns.columns:
            series = nav[column]
            label = book + "/" + column
            cagr = (series.iloc[-1] / series.iloc[0]) ** (1 / years) - 1
            mdd = (series / series.cummax() - 1).min()
            accounts[label] = {
                "cagr": float(cagr), "delta": float(cagr - baseline),
                "mdd": float(mdd), "risk30": bool(mdd >= -.30),
                "dsr_given_observed_trials": families[book]["dsr_rf_zero"][label]["probability"],
                "family_reference": book, "history_confirmation": "NOT_VERIFIED",
                "forward_evidence": "NOT_VERIFIED", "adoption_status": "BLOCKED",
            }
    families["combined"] = evaluate_family(pd.concat(absolute, axis=1), pd.concat(relative, axis=1))
    return {
        "scope": "NON_CANONICAL_DIAGNOSTIC", "full_search_correction": "NOT_VERIFIED",
        "source_manifest_sha256": manifest_sha, "thresholds": gate.CANONICAL_THRESHOLDS,
        "module_sha256": sha(Path(gate.__file__).read_bytes().replace(b"\r\n", b"\n")),
        "contract_sha256": sha(gate.DEFAULT_CONTRACT.read_bytes().replace(b"\r\n", b"\n")),
        "selection_metric": "absolute Sharpe, rf=0 (not CAGR under an MDD constraint)",
        "wrapper_sha256": sha(Path(__file__).read_bytes().replace(b"\r\n", b"\n")),
        "benchmark": {book: book + "/" + CONTROL for book in BOOKS},
        "anchor": str(dates[0].date()), "first_return": str(dates[1].date()),
        "end": str(dates[-1].date()), "nav_points": len(dates), "daily_returns": len(dates)-1,
        "accounts": accounts, "families": families,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True)
    options = parser.parse_args()
    print(json.dumps(diagnostic(options.input, options.manifest_sha256),
                     indent=2, sort_keys=True, allow_nan=False))
