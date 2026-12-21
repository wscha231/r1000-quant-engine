"""Offline checks for research/clean_v2/ext2016.py and run_extend.py (synthetic data, no network).

1. A ticker passes the identity check only when its as-traded close is within 5% of IWB value /
   shares on at least 80% of priced quarter ends; a later split is undone before comparing.
2. Among passing candidates the one with more matched quarters wins, then the earlier one.
3. Two CUSIPs on one ticker in one list keep only the one with more matched quarters.
4. The verdict table: FAIL beyond -30% MDD, then CONSISTENT / UNCERTAIN / WEAK against SPY and bias.
5. PCW holds IWB weights of priced names and resets only when a new list becomes available.
6. No result without S1 provenance: a missing, incomplete or empty S1 folder blocks the run.

Run: python tests/clean_v2_extend_smoke.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "clean_v2"))
import ext2016 as ex  # noqa: E402
import run_extend as rx  # noqa: E402

T = pd.Timestamp


def _quarters(implied: list[float]) -> pd.DataFrame:
    ends = pd.to_datetime(["2016-03-31", "2016-06-30", "2016-09-30", "2016-12-30", "2017-03-31"])
    return pd.DataFrame({"as_of": ends[: len(implied)], "implied": implied})


def _raw(values: dict[str, float], split_on: str | None = None, ratio: float = 1.0) -> pd.Series:
    idx = pd.bdate_range("2016-01-01", "2017-12-29")
    close = pd.Series(np.nan, index=idx)
    for d, v in values.items():
        close[T(d):] = v
    df = pd.DataFrame({"Close": close.ffill(), "Stock Splits": 0.0})
    if split_on:
        df.loc[T(split_on), "Stock Splits"] = ratio
        df.loc[: T(split_on) - pd.Timedelta(days=1), "Close"] /= ratio   # Yahoo shows split-adjusted closes
    return ex.raw_close(df)


def test_identity_check_tolerance_and_split() -> None:
    g = _quarters([100.0, 100.0, 100.0, 100.0, 100.0])
    # 104 is 4% off (match), 106 is 6% off (miss); the 2-for-1 split in 2017-06 is undone first
    s = _raw({"2016-01-01": 100.0, "2016-09-01": 104.0, "2017-03-01": 106.0}, split_on="2017-06-01", ratio=2.0)
    matched, priced, _ = ex.check(g, s)
    assert (matched, priced) == (4, 5), (matched, priced)
    best = ex.choose(g, ["X"], lambda t: s)
    assert best["ticker"] == "X" and best["matched"] == 4       # 4/5 = 80%: passes
    bad = _raw({"2016-01-01": 100.0, "2016-06-01": 120.0})
    assert ex.choose(g, ["Y"], lambda t: bad)["ticker"] == ""   # 1/5 within 5%: fails
    assert ex.choose(g, ["Z"], lambda t: None)["ticker"] == ""  # no price file


def test_candidate_order_and_matches() -> None:
    g = _quarters([50.0, 50.0, 50.0, 50.0, 50.0])
    good = _raw({"2016-01-01": 50.0})
    most = _raw({"2016-01-01": 50.0, "2017-03-01": 60.0})       # 4/5 matched
    series = {"A": most, "B": good, "C": good}.get
    assert ex.choose(g, ["A", "B", "C"], series)["ticker"] == "B"   # 5 matched beats 4
    assert ex.choose(g, ["C", "B"], series)["ticker"] == "C"        # tie: earlier candidate


def test_ticker_clash_keeps_better_cusip() -> None:
    rows = pd.DataFrame({"asof": ["2016-03-31"] * 3, "ticker": ["AAA", "AAA", "BBB"],
                         "cusip": ["c1", "c2", "c3"], "matched": [3, 5, 1], "value": [9.0, 1.0, 2.0]})
    out = ex.resolve_clashes(rows)
    assert sorted(out.cusip) == ["c2", "c3"], out


def test_verdict_table() -> None:
    assert rx.verdict({"cagr": 0.30, "mdd": -0.31}, 0.10, 0.0) == "FAIL"
    assert rx.verdict({"cagr": 0.15, "mdd": -0.20}, 0.10, 0.02) == "CONSISTENT"
    assert rx.verdict({"cagr": 0.11, "mdd": -0.20}, 0.10, 0.02) == "UNCERTAIN"
    assert rx.verdict({"cagr": 0.11, "mdd": -0.20}, 0.10, -0.02) == "CONSISTENT"   # negative bias not added
    assert rx.verdict({"cagr": 0.09, "mdd": -0.20}, 0.10, 0.0) == "WEAK"


def test_pcw_drift_and_reset() -> None:
    idx = pd.bdate_range("2016-03-01", periods=6)
    A = pd.DataFrame({"AAA": [10, 11, 11, 11, 11, 11], "BBB": [10, 10, 10, 12, 12, 12],
                      "CCC": [np.nan, np.nan, 5, 5, 5, 10]}, index=idx, dtype=float)
    h = pd.DataFrame({"ticker": ["AAA", "BBB", "CCC", "BBB", "CCC"],
                      "avail": [idx[0], idx[0], idx[0], idx[3], idx[3]],
                      "pct": [1.0, 1.0, 2.0, 1.0, 1.0]})
    nav = rx.pcw(h, A, str(idx[0].date()), str(idx[-1].date()))
    # day 0: CCC has no price, so AAA/BBB 50/50; day 1: AAA +10% -> 1.05; day 3: BBB +20%
    assert abs(nav.iloc[1] - 1.05) < 1e-12
    w_bbb = 0.5 / 1.05
    assert abs(nav.iloc[3] - 1.05 * (1 + 0.2 * w_bbb)) < 1e-12
    # reset on day 3 to BBB/CCC 50/50; day 5: CCC doubles
    assert abs(nav.iloc[5] / nav.iloc[4] - 1.5) < 1e-12


def test_s1_provenance_fails_closed() -> None:
    import os
    import tempfile
    saved = os.environ.pop("EXT2016_S1", None)
    try:
        for args in ((), ("",)):
            try:
                rx.s1_hash(*args)
                raise AssertionError("no S1 folder must block")
            except SystemExit as e:
                assert "BLOCKED" in str(e)
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for name in rx.S1_LISTS[:-1]:
                (d / f"{name}.csv").write_text("cusip,value\n1,2\n")
            for setup in ("missing", "empty"):
                if setup == "empty":
                    (d / f"{rx.S1_LISTS[-1]}.csv").write_text("")
                try:
                    rx.s1_hash(tmp)
                    raise AssertionError(f"{setup} list must block")
                except SystemExit as e:
                    assert "BLOCKED" in str(e)
            (d / f"{rx.S1_LISTS[-1]}.csv").write_text("cusip,value\n3,4\n")
            import hashlib
            from unittest.mock import patch
            files = sorted(d.glob("*.csv"))
            files[0].write_bytes(b"cusip,value\n1,2\n3,4\n")
            files[1].write_bytes(b"cusip,value\n5,6\n")
            raws = [f.read_bytes() for f in files]
            entries = tuple((f.name, len(r), hashlib.sha256(r).hexdigest()) for f, r in zip(files, raws))
            frozen = hashlib.sha256(b"".join(raws)).hexdigest()
            mdig = hashlib.sha256(rx.s1_manifest_text(entries).encode()).hexdigest()
            # Same 14-file byte stream, but row "3,4" moves from the first quarter into the second;
            # both files still parse with holdings rows, so only the per-quarter manifest sees it.
            shifted = {0: b"cusip,value\n1,2\n", 1: b"3,4\ncusip,value\n5,6\n"}
            assert shifted[0] + shifted[1] == raws[0] + raws[1]
            cases = [{0: b"cusip,value\n"}, {0: b"\xff"}, {0: b"cusip,value\n1,3\n3,4\n"}, shifted]
            with patch.multiple(rx, S1_DIGEST=frozen, S1_MANIFEST=entries, S1_MANIFEST_DIGEST=mdig):
                assert rx.s1_hash(tmp) == frozen
                for case in cases:
                    for f, r in zip(files, raws):
                        f.write_bytes(r)
                    for i, r in case.items():
                        files[i].write_bytes(r)
                    with patch.dict(os.environ, {"EXT2016_S1": tmp}), patch.object(
                            rx.ex, "load", side_effect=AssertionError("derived data opened before S1 check")) as loader:
                        try:
                            rx.main()
                            raise AssertionError("modified S1 reached publication")
                        except SystemExit as exc:
                            assert "BLOCKED" in str(exc)
                            if case is shifted:
                                assert "manifest" in str(exc) and files[0].name in str(exc), exc
                        loader.assert_not_called()
                for f, r in zip(files, raws):
                    f.write_bytes(r)
                assert rx.s1_hash(tmp) == frozen
                edited = (entries[0][:2] + ("0" * 64,),) + entries[1:]
                with patch.object(rx, "S1_MANIFEST", edited):
                    try:
                        rx.s1_hash(tmp)
                        raise AssertionError("an edited pinned manifest must block")
                    except SystemExit as exc:
                        assert "recorded digest" in str(exc)
    finally:
        if saved is not None:
            os.environ["EXT2016_S1"] = saved
    assert len(rx.S1_LISTS) == 14 and rx.S1_LISTS[0] == "2015-12-31" and rx.S1_LISTS[-1] == "2019-03-31"
    import hashlib
    assert [e[0] for e in rx.S1_MANIFEST] == [f"{q}.csv" for q in rx.S1_LISTS]
    assert all(size > 0 and len(sha) == 64 for _, size, sha in rx.S1_MANIFEST)
    assert hashlib.sha256(rx.s1_manifest_text(rx.S1_MANIFEST).encode()).hexdigest() == rx.S1_MANIFEST_DIGEST


TESTS = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]


def main() -> int:
    failed = 0
    for t in TESTS:
        try:
            t()
            print(f"PASS {t.__name__}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"FAIL {t.__name__}: {type(exc).__name__}: {exc}")
    print(f"{len(TESTS) - failed}/{len(TESTS)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
