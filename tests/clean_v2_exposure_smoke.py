"""Offline checks for research/clean_v2/run_exposure.py (synthetic prices, no network).

1. With a fixed exposure, every month-end trade sets stocks to that share and BIL to the rest.
2. The exposure does not change which names are picked.
3. The override is undone after the run.

Run: python tests/clean_v2_exposure_smoke.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "clean_v2"))
sys.path.insert(0, str(ROOT / "tests"))
import bt  # noqa: E402
import run_exposure as rx  # noqa: E402
from clean_v2_paper_smoke import GENESIS, synthetic  # noqa: E402


def runs(level):
    A, C, V, P, h = synthetic()
    saved = bt.AS_TRADED
    bt.AS_TRADED = P
    try:
        with rx.fixed_exposure(level):
            return bt.run(h, A, C, V, None, start=str(GENESIS.date()), n=8, keep=15, stop=None,
                          cost_stock=0.0025, cost_etf=0.0025)
    finally:
        bt.AS_TRADED = saved


def test_month_end_trades_hit_the_target_exposure():
    nv, tr, lg, _ = runs(0.8)
    assert len(lg) >= 10
    for d in sorted(tr.date.unique()):
        held = tr[tr.date <= d].groupby("ticker").w_to.last()   # weights right after the trade
        stocks = held.drop("BIL", errors="ignore")
        assert abs(held.get("BIL", 0.0) - 0.2) < 1e-9, (d, held.get("BIL"))
        assert abs(stocks.sum() - 0.8) < 1e-9, (d, stocks.sum())
    assert (nv.exposure.iloc[1:] == 0.8).all()


def test_exposure_does_not_change_picks():
    _, _, lg80, _ = runs(0.8)
    _, _, lg100, _ = runs(None)
    assert list(lg80.picks) == list(lg100.picks)


def test_override_is_restored():
    before = (bt.Regime.exposure, bt.defensive_pick)
    runs(0.7)
    assert (bt.Regime.exposure, bt.defensive_pick) == before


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
