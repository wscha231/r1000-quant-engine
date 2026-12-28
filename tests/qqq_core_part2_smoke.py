"""Offline checks of the part 2 rule code on synthetic data (no market data, no network)."""
import csv
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("R1000_PRIVATE_DATA_DIR", tempfile.mkdtemp())
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "qqq_core"))
import numpy as np
import pandas as pd

import part1
import part2
import part2_data as data

CAL = pd.bdate_range("2006-10-02", "2010-12-31")
NAMES = [f"N{i:02d}" for i in range(38)] + ["GOOG", "GOOGL"]


def fake(seed=1):
    r = np.random.default_rng(seed).normal(0.0004, 0.02, (len(CAL), len(NAMES)))
    T = pd.DataFrame(np.exp(np.cumsum(r, 0)) * 50, index=CAL, columns=NAMES)
    full = pd.DataFrame(True, index=CAL, columns=NAMES)
    D = {"cal": CAL, "tr": T, "pr": T, "traded": T, "live": full, "observed": full, "since": {n: 0 for n in NAMES}}
    size = pd.Series(np.linspace(1, 60, len(NAMES)), index=NAMES)
    return D, T * size


def test_scores_match_clean_v2():
    import bt
    D, _ = fake()
    bt.AS_TRADED = D["traded"]
    volume = pd.DataFrame(1e9, index=CAL, columns=NAMES)
    want = bt.stock_scores(D["tr"], D["traded"], volume, NAMES, CAL[400])
    got = part2.trend_scores(D["tr"].iloc[:401])
    assert len(want) == len(NAMES) and np.allclose(got[want.index], want)


def test_pick_weights_and_filters():
    D, V = fake()
    D["since"]["N05"] = 300
    D["traded"] = D["traded"].copy()
    D["traded"].loc[CAL[400], "N06"] = 4.0
    w, chosen, pool, cw = part2.pick(D, V, 400)
    assert abs(w.sum() - 1) < 1e-12 and len(chosen) == part2.PICKS and not {"N05", "N06"} & set(pool)
    assert "GOOG" not in cw.index and "GOOGL" in cw.index
    top = cw.nlargest(part2.TOP)
    assert "GOOGL" in top.index and abs(w[["GOOG", "GOOGL"]].sum() - cw["GOOGL"]) < 1e-12
    x = w[chosen] / cw[chosen]
    assert np.allclose(x, x.iloc[0]) and x.iloc[0] > 1


def test_pick_ignores_the_future():
    D, V = fake()
    a = part2.pick(D, V, 400)[0]
    D["tr"] = D["tr"].copy()
    D["tr"].iloc[401:] *= 3
    V = V.copy()
    V.iloc[401:] = 1.0
    assert a.equals(part2.pick(D, V, 400)[0])


def test_schedule_replaces_one_third_a_month():
    D, V = fake()
    p = part2.schedule(D, V, 1)
    assert p[0] == (CAL.get_loc("2007-12-31"), None, CAL.get_loc("2007-12-31") - 1)
    assert [k for _, k, _ in p[1:7]] == [0, 1, 2, 0, 1, 2] and all(f == s + 1 for f, _, s in p)
    assert CAL[p[1][2]] == pd.Timestamp("2008-01-31")


def test_account_arithmetic():
    D, _ = fake()
    b = 330
    a, c = pd.Series({"N00": 1.0}), pd.Series({"N01": 1.0})
    nav, traded = part2.simulate(D, [(b, None, 0), (b + 10, 1, 1)], {0: a, 1: c}, 0.01)
    T = D["tr"].to_numpy()
    third = 0.99 / 3
    kept = 2 * third * T[b + 20, 0] / T[b, 0]
    moved = third * T[b + 10, 0] / T[b, 0] * 0.98 * T[b + 20, 1] / T[b + 10, 1]
    assert nav.iloc[0] == 1.0 and abs(nav.iloc[20] - kept - moved) < 1e-12
    assert abs(traded - 1 - 2 / 3) < 0.02


def test_ended_series_is_spread_over_the_rest():
    D, _ = fake()
    b = 330
    D["live"] = D["live"].copy()
    D["live"].iloc[b + 6:, 0] = False
    D["tr"] = D["tr"].copy()
    D["tr"].iloc[b + 6:, 0] = D["tr"].iloc[b + 5, 0]
    nav, _ = part2.simulate(D, [(b, None, 0)], {0: pd.Series({"N00": 0.5, "N01": 0.5})}, 0.0)
    T = D["tr"].to_numpy()
    at6 = 0.5 * T[b + 5, 0] / T[b, 0] + 0.5 * T[b + 6, 1] / T[b, 1]
    assert abs(nav.iloc[30] - at6 * T[b + 30, 1] / T[b + 6, 1]) < 1e-12


def test_random_reference_uses_the_same_account():
    D, V = fake()
    plan = part2.schedule(D, V, 1)
    info = {s: part2.pick(D, V, s) for _, _, s in plan}
    nav, _ = part2.simulate(D, plan, {s: x[0] for s, x in info.items()}, 0.0)
    ref = part2.random_picks(D, V, plan, info)
    assert abs(nav.iloc[-1] ** (252 / (len(nav) - 1)) - 1 - ref["strategy_cagr"]) < 1e-9


def test_fails_prices_belong_to_the_day_before():
    rows = {"X": [("2008-01-03", 10.0), ("2008-01-04", 10.2), ("2008-01-07", 1.0), ("2008-01-08", 10.4)]}
    s = data.fails({"X"}, CAL, rows)
    assert list(s.index.strftime("%Y-%m-%d")) == ["2008-01-02", "2008-01-03", "2008-01-07"] and s.iloc[0] == 10.0


def test_index_values_between_reports():
    d = Path(tempfile.mkdtemp())
    old, data.STORE = data.STORE, d
    try:
        T = pd.DataFrame(10.0, index=CAL, columns=["A", "B", "C"])
        T.loc["2008-01-02":, "A"] = 20.0
        put = lambda n, r: csv.writer(open(d / n, "w")).writerows(r)
        put("hold_map.csv", [["2007-09-28", "A", "a", 1, 100], ["2007-09-28", "B", "b", 1, 300],
                             ["2008-09-30", "A", "a", 1, 50], ["2008-09-30", "C", "c", 1, 70]])
        put("scale.csv", [["2007-09-28", 0.01], ["2008-09-30", 0.02]])
        put("shares.csv", [["C", "2008-02-01", 1000]])
        spells = [("A", "A", "2006-01-01", "9999"), ("B", "B", "2006-01-01", "2008-02-01"), ("C", "C", "2008-02-01", "9999")]
        D = {"cal": CAL, "pr": T, "traded": T, "live": T > 0, "spells": spells}
        V = data.index_values(D)
        assert list(V.loc["2007-12-31"]) == [100, 300, 0] and list(V.loc["2008-01-30"]) == [200, 300, 0]
        assert list(V.loc["2008-01-31"]) == [200, 0, 100]          # B leaves and C enters at the next open
        assert list(V.loc["2008-10-01"]) == [50, 0, 70]
    finally:
        data.STORE = old


def test_judge():
    m = lambda c, d: {"cagr": c, "mdd": d}
    q = {k: m(0.10, -0.30) for k in part2.WINDOWS}
    s = {k: m(0.12, -0.32) for k in part2.WINDOWS}
    assert part2.judge(s, q, 0.11, 1.7)["verdict"] == "PASS"
    assert part2.judge(s, q, 0.11, 1.0)["verdict"] == "HOLD" and part2.judge(s, q, 0.11, 0.5)["verdict"] == "FAIL"
    assert part2.judge({**s, "second": m(0.12, -0.34)}, q, 0.11, 1.0)["verdict"] == "FAIL"
    assert part2.judge(s, q, 0.09, 2.0)["verdict"] == "FAIL"


if __name__ == "__main__":
    tests = [(k, v) for k, v in list(globals().items()) if k.startswith("test_")]
    for k, v in tests:
        v()
        print("PASS", k)
    print(f"{len(tests)}/{len(tests)}")
