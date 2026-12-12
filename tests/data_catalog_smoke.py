"""Smoke test for tools/build_data_catalog.py. Builds synthetic datasets in a
temp dir and verifies the inspector classifies missing / empty / stale / ok."""
from __future__ import annotations

import importlib.util
import gzip
import json
import os
import sys
import time
from unittest.mock import patch
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("bdc", str(REPO / "tools" / "build_data_catalog.py"))
bdc = importlib.util.module_from_spec(spec); spec.loader.exec_module(bdc)


def test_missing_dataset() -> None:
    e = bdc.inspect_dataset({"name": "x", "path": "outputs/__nope__.csv", "kind": "csv",
                             "layer": "l", "owner_workflow": "w.yml", "cadence_days": 5})
    assert e["status"] == "missing" and e["exists"] is False, e
    assert "MISSING" in e["action"]
    print("PASS test_missing_dataset")


def test_empty_dataset(tmp: Path) -> None:
    p = tmp / "empty.csv"
    pd.DataFrame(columns=["ticker", "available_from"]).to_csv(p, index=False)
    e = bdc.inspect_dataset({"name": "e", "path": str(p), "kind": "csv", "ticker_col": "ticker",
                             "date_col": "available_from", "layer": "etf", "owner_workflow": "etf.yml", "cadence_days": 40})
    assert e["status"] == "empty", e
    assert e["row_count"] == 0 and "EMPTY" in e["action"]
    print("PASS test_empty_dataset")


def test_ok_dataset_with_dates(tmp: Path) -> None:
    p = tmp / "good.csv"
    pd.DataFrame({"ticker": ["AAA", "BBB", "AAA"], "available_from": ["2020-01-01", "2021-06-01", "2022-03-01"]}).to_csv(p, index=False)
    e = bdc.inspect_dataset({"name": "g", "path": str(p), "kind": "csv", "ticker_col": "ticker",
                             "date_col": "available_from", "layer": "13f", "owner_workflow": "x.yml", "cadence_days": 3650})
    assert e["status"] == "ok", e
    assert e["row_count"] == 3 and e["ticker_count"] == 2, e
    assert e["available_from_min"].startswith("2020-01-01") and e["available_from_max"].startswith("2022-03-01"), e
    assert e["freshness"] == "fresh", e  # cadence 3650d, just written
    print(f"PASS test_ok_dataset_with_dates  tickers={e['ticker_count']} range={e['available_from_min'][:10]}..{e['available_from_max'][:10]}")


def test_stale_dataset(tmp: Path) -> None:
    p = tmp / "stale.csv"
    pd.DataFrame({"ticker": ["AAA"], "available_from": ["2020-01-01"]}).to_csv(p, index=False)
    old = time.time() - 60 * 86400  # 60 days old
    os.utime(p, (old, old))
    e = bdc.inspect_dataset({"name": "s", "path": str(p), "kind": "csv", "ticker_col": "ticker",
                             "date_col": "available_from", "layer": "etf", "owner_workflow": "etf.yml", "cadence_days": 40})
    assert e["status"] == "ok" and e["freshness"] == "STALE", e
    assert e["age_days"] is not None and e["age_days"] > 40
    print(f"PASS test_stale_dataset  age={e['age_days']:.0f}d > cadence 40d -> STALE")


def test_build_catalog_runs() -> None:
    # Against the real (mostly-absent locally) registry — must not crash and
    # must classify everything as missing/ok without raising.
    cat = bdc.build_catalog()
    assert cat["n_datasets"] == len(bdc.DATASETS)
    assert cat["health"] in ("ok", "DEGRADED")
    assert isinstance(cat["layers"], dict) and "etf" in cat["layers"]
    print(f"PASS test_build_catalog_runs  health={cat['health']} datasets={cat['n_datasets']}")


def test_broken_files_and_empty_directory_are_not_healthy(tmp: Path) -> None:
    for kind in ("json", "zip"):
        path = tmp / f"corrupt.{kind}"
        path.write_bytes(b"not valid json or a zip")
        entry = bdc.inspect_dataset({"name": kind, "path": str(path), "kind": kind,
            "layer": "test", "owner_workflow": "existing.yml", "cadence_days": 4})
        assert entry["status"] == "unreadable", entry
    directory = tmp / "empty_directory"
    directory.mkdir()
    entry = bdc.inspect_dataset({"name": "dir", "path": str(directory), "kind": "dir",
        "layer": "test", "owner_workflow": "existing.yml", "cadence_days": 4})
    assert entry["status"] == "empty" and entry["file_count"] == 0, entry


def test_rewritten_file_does_not_certify_data_currentness(tmp: Path) -> None:
    path = tmp / "copied_old.csv"
    pd.DataFrame({"ticker": ["OLD"], "date": ["2016-01-04"]}).to_csv(path, index=False)
    entry = bdc.inspect_dataset({"name": "old", "path": str(path), "kind": "csv",
        "ticker_col": "ticker", "date_col": "date", "layer": "test",
        "owner_workflow": "existing.yml", "cadence_days": 4})
    assert entry["freshness"] == "fresh", entry
    assert entry["freshness_basis"] == "FILESYSTEM_MTIME_ONLY", entry
    assert entry["data_currentness_verified"] is False, entry
    assert entry["observed_coverage"]["end"].startswith("2016-01-04"), entry
    assert entry["observed_coverage"]["internal_gaps"] == "UNKNOWN", entry
    # Sub-minute skew rounds to -0.0 days; compare the clock before rounding.
    future = time.time() + 10
    os.utime(path, (future, future))
    spec = {"name": "future", "path": str(path), "kind": "csv",
        "layer": "test", "owner_workflow": "existing.yml", "cadence_days": 4}
    entry = bdc.inspect_dataset(spec)
    assert entry["freshness"] == "unknown" and entry["clock_issue"] == "FUTURE_FILESYSTEM_MTIME", entry
    with patch.object(bdc, "DATASETS", [spec]):
        catalog = bdc.build_catalog()
    assert catalog["health"] == "DEGRADED" and catalog["clock_issues"] == ["future"], catalog


def test_date_encoding_requires_explicit_recipe(tmp: Path) -> None:
    path = tmp / "numeric_dates.csv"
    pd.DataFrame({"ticker": ["A", None], "date": [20200101, 20200102]}).to_csv(path, index=False)
    spec = {"name": "dates", "path": str(path), "kind": "csv", "ticker_col": "ticker",
        "date_col": "date", "layer": "test", "owner_workflow": "existing.yml", "cadence_days": 4}
    unknown = bdc.inspect_dataset(spec)
    assert unknown["observed_coverage"]["state"] == "UNKNOWN", unknown
    assert unknown["ticker_count"] == 1, unknown
    explicit = bdc.inspect_dataset(dict(spec, date_format="%Y%m%d"))
    assert explicit["observed_coverage"]["start"].startswith("2020-01-01"), explicit
    assert explicit["observed_coverage"]["missing_identity_rows"] == 1, explicit


def test_normalized_prices_preserve_entity_and_adjustment_ranges(tmp: Path) -> None:
    path = tmp / "normalized.jsonl.gz"
    rows = [{"ticker": "A", "adjustment": "raw", "date": "2016-01-04"},
            {"ticker": "A", "adjustment": "raw", "date": "2026-10-13"},
            {"ticker": "A", "adjustment": "split", "date": "2026-10-13"},
            {"ticker": "B", "adjustment": "raw", "date": "2024-05-01"}]
    with gzip.open(path, "wt", encoding="utf-8") as output:
        output.write("\n".join(json.dumps(row) for row in rows))
    entry = bdc.inspect_dataset({"name": "prices", "path": str(path), "kind": "jsonl_gzip",
        "ticker_col": "ticker", "identity_cols": ["ticker", "adjustment"], "date_col": "date",
        "date_role": "OBSERVATION_SESSION", "layer": "test", "owner_workflow": "existing.yml", "cadence_days": 4})
    coverage = entry["observed_coverage"]
    assert entry["status"] == "ok" and entry["row_count"] == 4, entry
    assert coverage["identity_count"] == 3 and not coverage["entities_truncated"], entry
    assert coverage["expected_sessions_verified"] is False, entry
    starts = {(item["identity"]["ticker"], item["identity"]["adjustment"]): item["start"][:10]
              for item in coverage["entities"]}
    assert starts == {("A", "raw"): "2016-01-04", ("A", "split"): "2026-10-13", ("B", "raw"): "2024-05-01"}, starts


def test_io_failure_isolated_and_stale_catalog_degraded(tmp: Path) -> None:
    specs = [{"name": name, "path": str(tmp / f"{name}.json"), "kind": "json",
              "layer": "test", "owner_workflow": "existing.yml", "cadence_days": 4}
             for name in ("broken", "retained")]
    Path(specs[1]["path"]).write_text('{"end": "2020-01-01"}', encoding="utf-8")
    original = bdc.repo_path
    def isolated_path(value):
        if str(value) == specs[0]["path"]:
            raise PermissionError("private failure details must not be logged")
        return original(value)
    with patch.object(bdc, "DATASETS", specs), patch.object(bdc, "repo_path", isolated_path):
        catalog = bdc.build_catalog()
    assert catalog["unreadable"] == ["broken"], catalog
    assert catalog["datasets"][1]["status"] == "ok", catalog
    assert "private failure" not in json.dumps(catalog), catalog
    old = time.time() - 60 * 86400
    os.utime(specs[1]["path"], (old, old))
    with patch.object(bdc, "DATASETS", specs[1:]):
        catalog = bdc.build_catalog()
    assert catalog["health"] == "DEGRADED" and catalog["stale"] == ["retained"], catalog


def main() -> int:
    import subprocess
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    tests = [
        (test_missing_dataset, ()),
        (test_empty_dataset, (tmp,)),
        (test_ok_dataset_with_dates, (tmp,)),
        (test_stale_dataset, (tmp,)),
        (test_build_catalog_runs, ()),
        (test_broken_files_and_empty_directory_are_not_healthy, (tmp,)),
        (test_rewritten_file_does_not_certify_data_currentness, (tmp,)),
        (test_date_encoding_requires_explicit_recipe, (tmp,)),
        (test_normalized_prices_preserve_entity_and_adjustment_ranges, (tmp,)),
        (test_io_failure_isolated_and_stale_catalog_degraded, (tmp,)),
    ]
    failed = 0
    for t, args in tests:
        try:
            t(*args)
        except AssertionError as exc:
            print(f"FAIL {t.__name__}: {exc}"); failed += 1
        except Exception as exc:
            print(f"ERROR {t.__name__}: {exc!r}"); failed += 1
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    learning = subprocess.run([sys.executable, str(REPO / "tests/learning_data_catalog_smoke.py")],
                              cwd=REPO, check=False)
    return 1 if failed or learning.returncode else 0


if __name__ == "__main__":
    sys.exit(main())
