"""Offline checks for research/clean_v2/run_cost.py (synthetic data, no network, no private data).

1. Rebuilding a zero-cost bt.run with a flat cost reproduces bt.run's own NAV at that cost.
2. The paper-style Corwin-Schultz estimate shifts a gapped day by the overnight move and equals the
   repository's estimator when there is no gap.
3. The zero-spread floor scales with volatility; a known spread is recovered on simulated bars.
4. Verdict labels, break-even cost and the weighted percentile.
5. The two reporting costs are 25bp and 10bp and rebuild like any flat cost.

Run: python tests/clean_v2_cost_smoke.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "clean_v2"))
import bt  # noqa: E402
import report_costs  # noqa: E402
import run_cost as rc  # noqa: E402
from execution_cost_model import _corwin_schultz_full_spread  # noqa: E402  (path set by run_cost)


def synthetic(seed: int = 3, n: int = 30):
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2023-01-02", "2024-12-31")
    cols = {}
    for k in range(n):
        r = rng.normal(rng.normal(0.0004, 0.001), 0.02, len(days))
        r[rng.integers(300, len(days) - 5)] -= 0.25              # a crash to trigger a stop
        cols[f"T{k:02d}"] = 40 * np.exp(np.cumsum(r))
    C = pd.DataFrame(cols, index=days)
    C["SPY"] = 400 * np.exp(np.cumsum(0.0004 + rng.normal(0, 0.01, len(days))))
    C["BIL"] = 91 * np.exp(np.cumsum(np.full(len(days), 0.00015)))
    C["HYG"] = 75 * np.exp(np.cumsum(rng.normal(0.0001, 0.003, len(days))))
    C["IEF"] = 95 * np.exp(np.cumsum(rng.normal(0.0, 0.003, len(days))))
    C["^VIX"] = 15.0
    V = pd.DataFrame(1_000_000.0, index=days, columns=C.columns)
    h = pd.DataFrame({"ticker": [c for c in cols], "avail": pd.Timestamp("2022-12-01"), "pct": 1.0})
    return h, C.copy(), C, V


def test_rebuild_matches_bt_run() -> None:
    h, A, C, V = synthetic()
    saved = bt.AS_TRADED
    bt.AS_TRADED = C
    try:
        kw = dict(n=5, keep=10, stop=0.15, start="2024-01-31")
        nv0, tr0, lg, _ = bt.run(h, A, C, V, None, cost_stock=0.0, cost_etf=0.0, **kw)
        nv1, tr1, _, _ = bt.run(h, A, C, V, None, cost_stock=0.0025, cost_etf=0.0025, **kw)
    finally:
        bt.AS_TRADED = saved
    assert len(tr0) > 20 and lg.attrs["stops"], "synthetic run should trade and stop"
    assert tr0.reset_index(drop=True).equals(tr1.reset_index(drop=True))
    rebuilt = rc.apply_costs(nv0.nav, tr0, 0.0025)
    assert float((rebuilt / nv1.nav - 1).abs().max()) < 1e-9
    per_trade = pd.Series(0.0025, index=tr0.index)                # a Series gives the same NAV
    assert float((rc.apply_costs(nv0.nav, tr0, per_trade) / rebuilt - 1).abs().max()) < 1e-12


def _cs(h0, l0, h1, l1) -> float:
    k = 3 - 2 * math.sqrt(2)
    b = math.log(h0 / l0) ** 2 + math.log(h1 / l1) ** 2
    g = math.log(max(h0, h1) / min(l0, l1)) ** 2
    a = (math.sqrt(2 * b) - math.sqrt(b)) / k - math.sqrt(g / k)
    return max(2 * (math.exp(a) - 1) / (1 + math.exp(a)), 0.0)


def test_overnight_adjustment() -> None:
    high = pd.Series([101.0, 106.0, 100.0])
    low = pd.Series([99.0, 104.0, 98.5])
    close = pd.Series([100.0, 105.0, 99.0])
    got = rc.cs_two_day(high, low, close)
    assert math.isnan(got.iloc[0])
    # day 1 opened 4 above day 0's close: shift day 1 down by 4 (106/104 -> 102/100)
    assert abs(got.iloc[1] - _cs(101, 99, 102, 100)) < 1e-12
    # day 2's high (100) is below day 1's close (105): shift day 2 up by 5 (105/103.5)
    assert abs(got.iloc[2] - _cs(106, 104, 105, 103.5)) < 1e-12
    b = rc.simulate_bars(0.01, 300, seed=5)          # zero spread: each day opens at the prior close
    repo = _corwin_schultz_full_spread(b.high, b.low)
    assert np.allclose(rc.cs_two_day(b.high, b.low, b.close).to_numpy()[1:], repo.to_numpy()[1:])


def test_floor_and_recovery() -> None:
    f1 = rc.floor_factors(sigma=0.01, days=4000)
    f3 = rc.floor_factors(sigma=0.03, days=4000)
    for k in f1:
        assert f1[k] > 0 and abs(f3[k] / f1[k] - 1) < 0.10, (k, f1, f3)
    b = rc.simulate_bars(0.01, 4000, spread=0.01, seed=11)
    s1 = _corwin_schultz_full_spread(b.high, b.low).to_numpy()[1:]
    s2 = rc.cs_two_day(b.high, b.low, b.close).to_numpy()[1:]
    n = len(s1) // rc.LOOKBACK * rc.LOOKBACK
    med = np.nanmedian(s1[:n].reshape(-1, rc.LOOKBACK), axis=1).mean() / 2
    mean = np.nanmean(s2[:n].reshape(-1, rc.LOOKBACK), axis=1).mean() / 2
    for est in (med, mean):
        assert abs(est / 0.005 - 1) < 0.20, (med, mean)


def test_verdict_breakeven_quantile() -> None:
    assert rc.verdict(0.0020, 0.0005) == "ASSUMPTION_CONSERVATIVE"
    assert rc.verdict(0.0040, 0.0030) == "ASSUMPTION_TOO_LOW"
    assert rc.verdict(0.0030, 0.0010) == "INCONCLUSIVE"
    days = pd.bdate_range("2020-01-01", "2024-12-31")
    nav0 = pd.Series(1.15 ** (np.arange(len(days)) / 252.0), index=days)
    me = pd.Series(days, index=days).groupby([days.year, days.month]).max()
    tr = pd.DataFrame({"date": list(me), "ticker": "X", "w_from": 0.0, "w_to": 1.0})
    target = 0.10
    with np.errstate(divide="ignore"):                          # no drawdown: calmar divides by 0
        c = rc.breakeven(nav0, tr, target)
        none = rc.breakeven(nav0, tr, 0.50)
        got = bt.metrics(rc.apply_costs(nav0, tr, c), {})["cagr"]
    assert c is not None and 0 < c < 0.01 and abs(got - target) < 1e-6
    assert none is None
    x = pd.Series([1.0, 2.0, 3.0, 4.0])
    w = pd.Series([1.0, 1.0, 1.0, 5.0])
    assert rc.wquantile(x, w, 0.5) == 4.0 and rc.wquantile(x, w, 0.1) == 1.0
    assert abs(rc.wmean(x, w) - 26.0 / 8.0) < 1e-12



def test_reporting_costs() -> None:
    assert report_costs.REPORT_COSTS == {"25bp": 0.0025, "10bp": 0.0010}
    days = pd.bdate_range("2021-01-01", "2021-06-30")
    nav0 = pd.Series(np.linspace(1.0, 1.2, len(days)), index=days)
    tr = pd.DataFrame({"date": [days[5], days[50]], "ticker": "X", "w_from": [0.0, 1.0], "w_to": [1.0, 0.4]})
    got = report_costs.at_costs(nav0, tr)
    assert set(got) == {"25bp", "10bp"}
    for k, c in report_costs.REPORT_COSTS.items():
        want = nav0.iloc[-1] * (1 - c * 1.0) * (1 - c * 0.6)
        assert abs(got[k].iloc[-1] - want) < 1e-12, k


TESTS = [test_rebuild_matches_bt_run, test_overnight_adjustment, test_floor_and_recovery,
         test_verdict_breakeven_quantile, test_reporting_costs]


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
