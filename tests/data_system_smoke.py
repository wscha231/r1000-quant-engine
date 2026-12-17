"""Offline checks for data_system collectors (no network)."""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DS = ROOT / "data_system"
sys.path.insert(0, str(DS / "collectors"))

import common  # noqa: E402
import openfigi_cusip_map as figi  # noqa: E402
import sec_iwb_membership as sec  # noqa: E402
import verify_identifiers as verify  # noqa: E402

XML = """<edgarSubmission xmlns="http://www.sec.gov/edgar/nport"><formData>
<genInfo><seriesId>S000004347</seriesId><repPdDate>2026-09-30</repPdDate></genInfo>
<invstOrSecs>
<invstOrSec><name>Apple Inc</name><title>APPLE INC</title><cusip>037833100</cusip>
<identifiers><isin value="US0378331005"/></identifiers><balance>100</balance>
<valUSD>25000</valUSD><pctVal>6.5</pctVal><assetCat>EC</assetCat></invstOrSec>
<invstOrSec><name>Medtronic PLC</name><title>MEDTRONIC PLC</title><cusip>000000000</cusip>
<identifiers><isin value="IE00BTN1Y115"/></identifiers><balance>10</balance>
<valUSD>900</valUSD><pctVal>0.4</pctVal><assetCat>EC</assetCat></invstOrSec>
</invstOrSecs></formData></edgarSubmission>"""


def test_security_key() -> None:
    assert common.security_key("037833100", "US0378331005") == "037833100"
    assert common.security_key("000000000", "IE00BTN1Y115") == "ISIN:IE00BTN1Y115"
    assert common.security_key(float("nan"), "IE00BTN1Y115") == "ISIN:IE00BTN1Y115"
    assert common.security_key("N/A", "") == ""


def test_parse_holdings_and_series_guard() -> None:
    rep, rows = sec.parse_holdings(XML, "S000004347")
    assert rep == "2026-09-30" and len(rows) == 2
    assert rows[1]["cusip"] == "000000000" and rows[1]["isin"] == "IE00BTN1Y115"
    try:
        sec.parse_holdings(XML, "S000000001")
    except ValueError:
        pass
    else:
        raise AssertionError("another series must be refused")


def test_acceptance_clock() -> None:
    assert sec.acceptance_et("&lt;ACCEPTANCE-DATETIME&gt;20261123083113") == "2026-11-23T08:31:13-05:00"
    assert sec.acceptance_et("no clock") == ""


def test_ticker_helpers() -> None:
    assert figi.us_root("ABMDEUR") == "ABMD"
    assert figi.us_root("AL1EUR") == "AL"
    assert figi.yahoo_symbol("BRK/B") == "BRK-B"
    assert figi.yahoo_symbol("QRVO*") == "QRVO"


def test_raw_close_undoes_later_splits() -> None:
    idx = pd.date_range("2024-01-01", periods=4, freq="D")
    df = pd.DataFrame({"Close": [10.0, 10.0, 10.0, 10.0], "Stock Splits": [0, 0, 4.0, 0]}, index=idx)
    raw = verify.raw_close(df)
    assert np.allclose(raw.values, [40.0, 40.0, 10.0, 10.0]), raw.values


def test_price_refresh_refetches_when_history_is_rebased() -> None:
    import yahoo_prices
    idx = pd.date_range("2024-01-01", periods=4, freq="D")
    old = pd.DataFrame({"Close": [100.0, 100.0, 100.0, 100.0], "Adj Close": [100.0, 100.0, 100.0, 100.0],
                        "Stock Splits": 0.0}, index=idx)
    same = old.iloc[2:].copy()
    assert not yahoo_prices.needs_full_refetch(old, same)
    # a $1 dividend after the stored window re-bases earlier Adj Close values
    rebased = same.copy(); rebased["Adj Close"] = [99.0, 99.0]
    assert yahoo_prices.needs_full_refetch(old, rebased)
    split = same.copy(); split["Stock Splits"] = [0.0, 2.0]
    assert yahoo_prices.needs_full_refetch(old, split)
    later = pd.DataFrame({"Close": [100.0], "Adj Close": [100.0], "Stock Splits": 0.0},
                         index=[pd.Timestamp("2024-02-01")])
    assert yahoo_prices.needs_full_refetch(old, later), "no overlap: cannot anchor the splice"


def test_price_refresh_keeps_history_when_replacement_is_short() -> None:
    import yahoo_prices
    idx = pd.bdate_range("2019-01-01", periods=100)
    old = pd.DataFrame({"Close": 10.0, "Adj Close": 10.0, "Stock Splits": 0.0}, index=idx)
    assert yahoo_prices.replacement_problem(old, old.copy()) == ""
    assert yahoo_prices.replacement_problem(old, None) == "empty_replacement"
    two_rows = old.iloc[-2:].copy()                      # what Yahoo returns for some delisted names
    assert yahoo_prices.replacement_problem(old, two_rows).startswith("starts_late")
    holed = old.drop(old.index[10:20])
    assert yahoo_prices.replacement_problem(old, holed).startswith("missing_sessions")
    assert yahoo_prices.replacement_problem(old, old.iloc[:-5]).startswith("ends_early")
    blank = old.copy(); blank.loc[blank.index[1:-1], ["Close", "Adj Close"]] = np.nan   # rows kept, quotes gone
    assert yahoo_prices.replacement_problem(old, blank).startswith("missing_sessions")


def test_price_refresh_requires_full_history_to_match_the_fresh_tail() -> None:
    import yahoo_prices
    idx = pd.bdate_range("2024-01-01", periods=25)
    full = pd.DataFrame({"Close": 10.0, "Adj Close": 9.0}, index=idx)
    old = full.iloc[:-2]
    tail = full.iloc[-4:].copy()
    assert yahoo_prices.replacement_problem(old, full, tail) == ""
    for column in ["Close", "Adj Close"]:
        mismatched = tail.copy()
        mismatched[column] *= 1.01
        assert yahoo_prices.replacement_problem(old, full, mismatched) == f"replacement_tail_price_basis_mismatch:{column}"
    assert yahoo_prices.replacement_problem(old, full, tail.set_axis(idx[-4:] + pd.Timedelta(days=30))) == "replacement_tail_no_quoted_overlap"
    assert yahoo_prices.replacement_problem(old, full.iloc[:-1], tail) == "replacement_missing_tail_sessions:1"
    for invalid in (0.0, -1.0, np.inf):
        unquoted = tail.assign(**{"Adj Close": invalid})
        assert yahoo_prices.quoted(unquoted).empty


def test_public_refresh_skips_private_fred_series() -> None:
    import fred_macro
    import refresh_all
    pub = fred_macro.selected_series(True)
    assert pub and all(cls == "public" for _, cls in pub.values())
    assert "VIXCLS" not in pub and "BAMLH0A0HYM2" not in pub
    assert fred_macro.selected_series(False) == fred_macro.SERIES
    public_plan = dict(refresh_all.plan(True))
    assert public_plan["fred_macro.py"] == ["--public-only"]
    assert not set(public_plan) & set(refresh_all.PRIVATE_STEPS)
    assert dict(refresh_all.plan(False))["fred_macro.py"] == []


def test_backtest_exposure_threshold_tolerates_float_error() -> None:
    assert abs(0.8 - 1.0) < 0.2, "the float error this guards against"
    src = (ROOT / "research" / "clean_v2" / "bt.py").read_text(encoding="utf-8")
    assert "abs(e_new - exp_cur) >= min_change - 1e-9" in src
    assert abs(0.8 - 1.0) >= 0.2 - 1e-9


def test_backtest_stops_track_only_held_names() -> None:
    src = (ROOT / "research" / "clean_v2" / "bt.py").read_text(encoding="utf-8")
    assert "held_now = [tk for tk in settled.index if tk not in ETFS and settled[tk] > 1e-12]" in src
    assert "if tk not in held_now: peak.pop(tk)" in src


def test_sortino_uses_downside_deviation() -> None:
    bt = _backtest_module()
    idx = pd.bdate_range("2020-01-01", periods=200)
    r = pd.Series([0.25, -0.125] * 100, index=idx)
    nav = (1 + r).cumprod()
    m = bt.metrics(nav, {})
    x = nav.pct_change().dropna()
    want = x.mean() * 252 / (np.sqrt((np.minimum(x, 0) ** 2).mean()) * np.sqrt(252))   # about 11
    assert np.isfinite(m["sortino"]) and abs(m["sortino"] - want) < 1e-9 and 10.5 < want < 11.5, m["sortino"]


def test_price_refresh_splice_keeps_days_the_refresh_missed() -> None:
    import yahoo_prices
    src = (DS / "collectors" / "yahoo_prices.py").read_text(encoding="utf-8")
    assert "got[t] = splice_tail(old, new)" in src
    idx = pd.date_range("2024-01-01", periods=10, freq="D")
    old = pd.DataFrame({"Close": [float(v) for v in range(10)],
                        "Adj Close": [float(v) for v in range(10)]}, index=idx)
    new = old.iloc[[5, 6, 7]].copy()                     # refresh stops before the stored end
    new["Close"] = [50.0, 60.0, 70.0]
    out = yahoo_prices.splice_tail(old, new)
    assert out.index.equals(old.index)
    assert list(out["Close"].iloc[5:8]) == [50.0, 60.0, 70.0], "fresh quotes win on shared days"


def test_price_refresh_splice_keeps_stored_quote_over_blank_row() -> None:
    import yahoo_prices
    idx = pd.date_range("2024-01-01", periods=10, freq="D")
    old = pd.DataFrame({"Close": [float(v) for v in range(10)],
                        "Adj Close": [float(v) for v in range(10)]}, index=idx)
    nxt = pd.date_range("2024-01-08", periods=5, freq="D")   # 3 shared days + 2 new
    new = pd.DataFrame({"Close": [7.0, np.nan, 9.0, 10.0, np.nan],
                        "Adj Close": [7.0, 8.0, np.nan, 10.0, np.nan]}, index=nxt)
    out = yahoo_prices.splice_tail(old, new)
    assert out.loc["2024-01-09", "Close"] == 8.0 and out.loc["2024-01-10", "Adj Close"] == 9.0
    assert out.loc["2024-01-11", "Close"] == 10.0
    assert pd.Timestamp("2024-01-12") in out.index           # a new blank day is still recorded
    assert len(yahoo_prices.quoted(out)) == 10  # The synthetic first row has a zero price.


def _backtest_module():
    import os
    import tempfile
    os.environ.setdefault("CLEAN_V2_OUT", tempfile.mkdtemp())
    sys.path.insert(0, str(ROOT / "research" / "clean_v2"))
    import bt
    return bt


def test_backtest_breadth_uses_point_in_time_membership() -> None:
    bt = _backtest_module()
    idx = pd.bdate_range("2020-01-01", periods=260)
    up = pd.Series(np.linspace(100, 200, len(idx)), index=idx)
    down = pd.Series(np.linspace(200, 100, len(idx)), index=idx)
    h = pd.DataFrame({"ticker": ["AAA", "AAA", "BBB"],
                      "avail": [idx[0], idx[-10], idx[-10]]})
    mask = bt.membership_mask(h, idx, ["AAA", "BBB"])
    assert mask.loc[idx[-11], "AAA"] and not mask.loc[idx[-11], "BBB"]
    assert mask.loc[idx[-1], "BBB"]
    A = pd.DataFrame({"AAA": up, "BBB": down, "SPY": up, "HYG": up, "IEF": up})
    C = A.copy(); C["^VIX"] = 15.0; C["^VIX3M"] = 16.0
    dgs10 = pd.Series(2.0, index=idx)
    reg = bt.regime_table(A, C, ["AAA", "BBB"], dgs10, mask)
    # before BBB joins, only AAA (rising) counts: breadth 100%; a future member must not lower it
    assert reg.breadth_raw.loc[idx[-11]] == 1.0
    assert reg.breadth_raw.loc[idx[-1]] == 0.5
    A.loc[idx[-1], ["AAA", "BBB"]] = [0.0, -1.0]
    unavailable = bt.regime_table(A, C, ["AAA", "BBB"], dgs10, mask)
    assert unavailable.loc[idx[-1], ["breadth_raw", "breadth", "score"]].isna().all()


def test_backtest_keeps_the_move_across_a_missing_price() -> None:
    A = pd.DataFrame({"X": [100.0, np.nan, 80.0]})
    r = A.ffill().pct_change(fill_method=None)["X"].fillna(0.0)
    assert abs((1 + r).prod() - 0.8) < 1e-12
    src = (ROOT / "research" / "clean_v2" / "bt.py").read_text(encoding="utf-8")
    assert "R = A.ffill().pct_change(fill_method=None)" in src
    assert 'm = m[m.status == "verified"]' in src, "partial mappings must stay out of the universe"
    assert "AS_TRADED.reindex(columns=cols)" in src, "$5 filter must use as-traded prices"


def test_backtest_waits_for_an_execution_quote() -> None:
    bt = _backtest_module()
    idx = pd.bdate_range("2020-01-01", periods=300)
    up = np.linspace(50, 100, len(idx))
    A = pd.DataFrame({t: up for t in ["SPY", "BIL", "IEF", "GLD", "HYG", "X", "Y"]}, index=idx)
    A["X"] = np.linspace(50, 150, len(idx))            # X ranks first
    sig = next(d for d in idx[260:] if d.month != (d + pd.offsets.BDay(1)).month)   # first signal
    exe = idx[idx.get_loc(sig) + 1]
    A.loc[exe, "X"] = np.nan                            # no quote on the execution day
    C = A.copy(); C["^VIX"] = 15.0; C["^VIX3M"] = 16.0
    V = pd.DataFrame(1e7, index=idx, columns=A.columns)
    no_volume = idx[idx.get_loc(exe) + 1]
    bad_close = idx[idx.get_loc(exe) + 2]
    V.loc[no_volume, "X"] = 0.0
    C.loc[bad_close, "X"] = 0.0
    bt.AS_TRADED = C
    h = pd.DataFrame({"ticker": ["X", "Y"], "avail": [idx[0], idx[0]], "pct": [1.0, 1.0]})
    nv, tr, lg, _ = bt.run(h, A, C, V, pd.Series(2.0, index=idx), n=2, keep=4, start=str(idx[250].date()))
    x_buys = tr[(tr.ticker == "X") & (tr.w_to > tr.w_from)]
    assert len(x_buys) and x_buys.date.min() > bad_close, x_buys
    assert {(d, "X") for d in (exe, no_volume, bad_close)} <= set(lg.attrs["deferred"])


def test_backtest_defer_freezes_every_unquoted_holding() -> None:
    bt = _backtest_module()
    w = pd.Series({"X": 0.5, "Y": 0.5})
    tgt = pd.Series({"X": 0.5, "Z": 0.5})              # X unchanged, Y -> Z
    out, wait = bt.defer_unquoted(tgt, w, quoted={"Z"})  # X and Y have no quote today
    assert wait == ["Y"]
    assert out["X"] == 0.5 and out["Y"] == 0.5, out      # X is not sold without a price
    assert out.get("Z", 0.0) == 0.0 and out.sum() <= 1.0 + 1e-12
    out2, wait2 = bt.defer_unquoted(tgt, w, quoted={"X", "Y", "Z"})
    assert wait2 == [] and out2.equals(tgt)
    out3, _ = bt.defer_unquoted(pd.Series({"X": 0.3, "Z": 0.7}), pd.Series({"X": 0.5, "Y": 0.5}), quoted={"Y", "Z"})
    assert out3["X"] == 0.5 and "Y" not in out3 and abs(out3["Z"] - 0.5) < 1e-12   # X waits; Z fills the rest
    no_trade, wait = bt.defer_unquoted(tgt, w, quoted={"Y", "Z"})
    assert not wait
    post_fee, ratio, moves = bt.settle_rebalance(w, no_trade, {"Y", "Z"}, 0.001, 0.0003)
    assert abs(post_fee["X"] * ratio - w["X"]) < 1e-12
    assert "X" not in moves and moves["Y"] == -0.5 and 0 < moves["Z"] < 0.5
    assert abs((1 - ratio) - 0.001 * moves.abs().sum()) < 1e-12
    assert post_fee.sum() <= 1.0 + 1e-12


def test_backtest_cost_and_fill_reconciliation() -> None:
    bt = _backtest_module()
    for start, target, quoted in [
        ({}, {"X": 1.0}, {"X"}),
        ({"X": 1.0}, {"Y": 0.5, "Z": 0.5}, {"X", "Y", "Z"}),
        ({"X": 0.5, "Y": 0.5}, {"X": 0.5, "BIL": 0.5}, {"Y", "BIL"}),
        ({"X": 0.5}, {"X": 0.25, "BIL": 0.35}, {"X", "BIL"}),
        ({"X": 1.0}, {}, {"X"}),
    ]:
        before, goal = (pd.Series(x, dtype=float) for x in (start, target))
        after, ratio, moves = bt.settle_rebalance(before, goal, quoted, 0.001, 0.0003)
        fee = sum(abs(move) * (0.0003 if tk == "BIL" else 0.001) for tk, move in moves.items())
        assert abs(1 - fee - ratio) < 1e-12
        for tk in set(start) | set(target):
            assert abs(start.get(tk, 0) + moves.get(tk, 0) - ratio * after.get(tk, 0)) < 1e-12
        cash = 1 - before.sum() - moves.sum() - fee
        assert cash >= -1e-12 and abs(cash - ratio * (1 - after.sum())) < 1e-12


def test_backtest_first_trade_uses_prefee_nav_units() -> None:
    bt = _backtest_module()
    idx = pd.bdate_range("2020-01-01", periods=300)
    a = pd.DataFrame({t: np.linspace(50, 100, len(idx))
                      for t in ["SPY", "BIL", "IEF", "GLD", "HYG", "X", "Y"]}, index=idx)
    a["X"] = np.linspace(50, 150, len(idx))
    c = a.copy()
    c["^VIX"], c["^VIX3M"] = 15.0, 16.0
    h = pd.DataFrame({"ticker": ["X", "Y"], "avail": [idx[0]] * 2, "pct": [1.0] * 2})
    bt.AS_TRADED = c
    nav, trades, _, _ = bt.run(h, a, c, a * 1e7, pd.Series(2.0, index=idx),
                               n=1, keep=1, start=str(idx[250].date()), cost_stock=0.001)
    first = trades.iloc[0]
    assert first.ticker == "X" and first.w_from == 0
    assert abs(first.w_to - 1 / 1.001) < 1e-12
    assert abs(first.w_to - nav.loc[first.date, "nav"] * nav.loc[first.date, "gross"]) < 1e-12


def test_backtest_month_end_stop_still_sells() -> None:
    bt = _backtest_module()
    idx = pd.bdate_range("2020-01-01", periods=320)
    A = pd.DataFrame({t: np.linspace(50, 100, len(idx)) for t in ["SPY", "BIL", "IEF", "GLD", "HYG", "X", "Y"]},
                     index=idx)
    A["X"] = np.linspace(50, 400, len(idx))             # X ranks first by a wide margin
    ends = [d for d in idx[262:] if d.month != (d + pd.offsets.BDay(1)).month]
    sig = ends[1]                                       # X is held since the first signal
    exe = idx[idx.get_loc(sig) + 1]
    bad_bar = idx[idx.get_loc(ends[0]) + 2]
    A.loc[bad_bar, "X"] = 0.0
    A.loc[sig:, "X"] = A.loc[idx[idx.get_loc(sig) - 1], "X"] * 0.7   # -30% at the month-end close
    C = A.copy(); C["^VIX"] = 15.0; C["^VIX3M"] = 16.0
    V = pd.DataFrame(1e7, index=idx, columns=A.columns)
    bt.AS_TRADED = C
    h = pd.DataFrame({"ticker": ["X", "Y"], "avail": [idx[0], idx[0]], "pct": [1.0, 1.0]})
    nv, tr, lg, _ = bt.run(h, A, C, V, pd.Series(2.0, index=idx), n=1, keep=2, stop=0.2,
                           start=str(idx[255].date()))
    assert (sig, "X") in lg.attrs["stops"], lg.attrs["stops"]
    assert (bad_bar, "X") not in lg.attrs["stops"]
    assert nv.loc[bad_bar, "valuation_status"] == "STALE_HELD"
    assert np.isfinite(nv.nav).all()
    sold = tr[(tr.date == exe) & (tr.ticker == "X") & (tr.w_to < tr.w_from)]
    assert len(sold) and sold.w_to.iloc[0] == 0.0, tr[tr.date == exe]


def test_public_files_are_small_and_documented() -> None:
    catalog = json.loads((DS / "catalog.json").read_text(encoding="utf-8"))
    ids = {d["id"] for d in catalog["datasets"]}
    assert {"sec_iwb_nport_membership", "yahoo_prices_private", "fred_macro"} <= ids
    for path in (DS / "public").rglob("*"):
        if path.is_file():
            assert path.stat().st_size < 2 * 1024 * 1024, path
    import fred_macro
    licensed = {sid for sid, (_, cls) in fred_macro.SERIES.items() if cls == "private"}
    public_files = {p.stem for p in (DS / "public" / "macro_fred").glob("*.csv")}
    assert not (licensed & public_files), licensed & public_files
    assert not list((DS / "public").rglob("*.parquet")), "price files must stay private"
    holdings = DS / "public" / "iwb_membership" / "iwb_nport_holdings.csv.gz"
    if holdings.exists():
        with gzip.open(holdings, "rt", encoding="utf-8") as fh:
            assert fh.readline().startswith("available_from_et,as_of_date,accession")


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"{len(tests)} passed")
