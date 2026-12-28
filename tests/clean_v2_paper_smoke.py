"""Offline checks for research/clean_v2/paper.py on synthetic prices (no network, no private data).

1. The account rules equal the registered clean_v2 variants (run_bt.py).
2. Month-end picks and stop events equal bt.run's on the same data.
3. One catch-up run equals one run per session (late runs change nothing).
4. Data after a session never changes what was recorded for it.
5. Splits keep the account value continuous; dividends are paid to cash.
6. Uncommitted ledger rows are dropped; a lost state blocks; a half-written genesis restarts.
7. A session counts only after its close; a prolonged quote gap blocks settlement.
8. Prices that skip an NYSE session, or a genesis on stale prices, block without writing.

Run: python tests/clean_v2_paper_smoke.py
"""
from __future__ import annotations

import ast
import json
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "clean_v2"))
import bt  # noqa: E402
import paper  # noqa: E402
import run_exposure as rx  # noqa: E402

GENESIS = pd.Timestamp("2025-01-31")
UTC = "UTC"


def weekday_calendar(start, end) -> pd.Series:
    """Stand-in for the NYSE calendar: the synthetic prices trade every weekday."""
    days = pd.bdate_range(pd.Timestamp(start).normalize(), pd.Timestamp(end).normalize())
    closes = (days.tz_localize(paper.NY) + pd.Timedelta(hours=16)).tz_convert(UTC)
    return pd.Series(list(closes), index=days, dtype=f"datetime64[ns, {UTC}]")


paper.CALENDAR = weekday_calendar


def synthetic(seed: int = 7, n: int = 40) -> tuple[pd.DataFrame, ...]:
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2024-01-01", "2025-12-31")
    cols = {}
    for k in range(n):
        drift = rng.normal(0.0004, 0.0012)
        shift = rng.normal(0.0, 0.0015)          # leadership changes half way through
        mu = np.where(np.arange(len(days)) < len(days) // 2, drift, drift + shift)
        r = mu + rng.normal(0, 0.018, len(days))
        for _ in range(2):                        # a few crashes to trigger stops
            at = rng.integers(300, len(days) - 5)
            r[at] -= rng.uniform(0.0, 0.30)
        cols[f"T{k:02d}"] = 40 * np.exp(np.cumsum(r))
    C = pd.DataFrame(cols, index=days)
    C["SPY"] = 400 * np.exp(np.cumsum(0.0004 + rng.normal(0, 0.01, len(days))))
    C["BIL"] = 91 * np.exp(np.cumsum(np.full(len(days), 0.00015)))
    C["HYG"] = 75 * np.exp(np.cumsum(rng.normal(0.0001, 0.003, len(days))))
    C["IEF"] = 95 * np.exp(np.cumsum(rng.normal(0.0, 0.003, len(days))))
    C["^VIX"] = 15.0
    A = C.copy()
    P = C.copy()
    V = pd.DataFrame(1_000_000.0, index=days, columns=C.columns)
    stocks = [c for c in C.columns if c.startswith("T")]
    h1 = pd.DataFrame({"ticker": stocks[:36], "avail": pd.Timestamp("2023-12-01"), "pct": 1.0})
    h2 = pd.DataFrame({"ticker": stocks[4:], "avail": pd.Timestamp("2025-06-02"), "pct": 1.0})
    h = pd.concat([h1, h2], ignore_index=True)
    return A, C, V, P, h


def sectors_for(cols) -> dict:
    return {t: f"S{int(t[1:]) % 3}" for t in cols if t.startswith("T")}


def market(A, C, V, P, h, end=None) -> paper.Market:
    cut = (lambda x: x.loc[:end]) if end is not None else (lambda x: x)
    return paper.Market(A=cut(A), C=cut(C), V=cut(V), P=cut(P), h=h, sector_of=sectors_for(A.columns))


def after_close(d) -> pd.Timestamp:
    return (pd.Timestamp(d) + pd.Timedelta(days=1)).tz_localize(UTC) + pd.Timedelta(hours=3)


def ledger(root: Path, name: str) -> dict[str, str]:
    return {f: (root / name / f).read_text() for f in
            ("state.json", "nav.csv", "orders.csv", "events.csv", "picks.csv")}


def run_catchup(root: Path, frames, end=None) -> None:
    A, C, V, P, h = frames
    paper.run(root, market(A, C, V, P, h, GENESIS), after_close(GENESIS), "t")
    last = A.index[-1] if end is None else pd.Timestamp(end)
    paper.run(root, market(A, C, V, P, h, last), after_close(last), "t")


# ---------------------------------------------------------------- tests
def test_rules_match_registered_variants():
    tree = ast.parse((ROOT / "research/clean_v2/run_bt.py").read_text())
    node = next(n.value for n in ast.walk(tree)
                if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "VARIANTS")
    variants = eval(compile(ast.Expression(node), "run_bt.py", "eval"), {"__builtins__": {}, "dict": dict})
    for name, acct in paper.ACCOUNTS.items():
        if "exposure" in acct:                    # registered in run_exposure.py, not run_bt.py
            rules = rx.ACCOUNTS["concentrated"]["rules"]
            assert acct["exposure"] == rx.ARMS["X80"] and acct["stop"] is None, (name, acct)
            assert {k: acct[k] for k in ("n", "keep", "sector_cap")} == rules, (name, acct)
            continue
        v = variants[acct["variant"]]
        got = {k: acct[k] for k in ("n", "keep", "stop", "sector_cap")}
        want = {"n": v["n"], "keep": v["keep"], "stop": v.get("stop"), "sector_cap": v.get("sector_cap")}
        assert got == want, (name, got, want)
        assert set(v) <= {"n", "keep", "stop", "sector_cap"}, (name, v)   # no regime, equal weight


def test_decisions_match_bt_run():
    frames = synthetic()
    A, C, V, P, h = frames
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        run_catchup(root, frames)
        last = A.index[-1]
        saved_sectors, saved_traded = bt.sectors, bt.AS_TRADED
        bt.sectors = lambda: sectors_for(A.columns)
        bt.AS_TRADED = P
        try:
            for name, acct in paper.ACCOUNTS.items():
                kw = {k: acct[k] for k in ("n", "keep", "stop", "sector_cap")}
                with rx.fixed_exposure(acct.get("exposure")):
                    nv, tr, lg, _ = bt.run(h, A, C, V, None, start=str(GENESIS.date()), **kw)
                want_picks = {pd.Timestamp(r.date): set(r.picks.split(",")) for r in lg.itertuples()}
                pk = pd.read_csv(root / name / "picks.csv")
                pk = pk[pk.selected]
                got_picks = {pd.Timestamp(s): set(g.ticker) for s, g in pk.groupby("signal_session")}
                want_picks = {d: p for d, p in want_picks.items() if d < last}
                assert got_picks == want_picks, (name, sorted(set(got_picks) ^ set(want_picks)))
                want_stops = {(pd.Timestamp(d), t) for d, t in lg.attrs["stops"]}
                ev = pd.read_csv(root / name / "events.csv")
                got_stops = {(pd.Timestamp(r.session), r.ticker) for r in ev[ev.type == "stop"].itertuples()}
                got_stops = {x for x in got_stops if x[0] < last}
                assert got_stops == want_stops, (name, sorted(got_stops ^ want_stops)[:5])
                if acct["stop"]:
                    assert len(want_stops) > 0, "synthetic data should trigger stops"
                else:
                    assert not want_stops and not got_stops, name
                assert len(want_picks) >= 10
        finally:
            bt.sectors, bt.AS_TRADED = saved_sectors, saved_traded


def test_catchup_equals_daily_runs():
    frames = synthetic(seed=11)
    A, C, V, P, h = frames
    end = pd.Timestamp("2025-04-30")
    with tempfile.TemporaryDirectory() as tmp:
        one, daily = Path(tmp) / "one", Path(tmp) / "daily"
        run_catchup(one, frames, end)
        paper.run(daily, market(A, C, V, P, h, GENESIS), after_close(GENESIS), "t")
        for d in A.index[(A.index > GENESIS) & (A.index <= end)]:
            paper.run(daily, market(A, C, V, P, h, d), after_close(d), "t")
            paper.run(daily, market(A, C, V, P, h, d), after_close(d), "t")   # a repeat run is a no-op
        for name in paper.ACCOUNTS:
            assert ledger(one, name) == ledger(daily, name), name


def test_later_data_never_changes_recorded_sessions():
    frames = synthetic(seed=5)
    A, C, V, P, h = frames
    cut = pd.Timestamp("2025-06-13")
    bent = [x.copy() for x in (A, C, P)]
    later = A.index > cut
    for x in bent:
        x.loc[later, [c for c in x.columns if c.startswith("T")]] *= 0.5   # crash after the cut
    with tempfile.TemporaryDirectory() as tmp:
        a, b = Path(tmp) / "a", Path(tmp) / "b"
        run_catchup(a, frames)
        run_catchup(b, (bent[0], bent[1], V, bent[2], h))
        for name in paper.ACCOUNTS:
            for f in ("nav", "orders", "events", "picks"):
                x = pd.read_csv(a / name / f"{f}.csv", dtype={"session": str})
                y = pd.read_csv(b / name / f"{f}.csv", dtype={"session": str})
                x, y = x[x.session <= str(cut.date())], y[y.session <= str(cut.date())]
                pd.testing.assert_frame_equal(x.reset_index(drop=True), y.reset_index(drop=True))
            ya = pd.read_csv(b / name / "nav.csv")
            assert ya.equity.iloc[-1] < pd.read_csv(a / name / "nav.csv").equity.iloc[-1]


def _one_name_account(tmp: Path, mk: paper.Market, shares: int) -> paper.Account:
    acc = paper.Account(tmp, "main")
    acc.load()
    d0 = mk.A.index[0]
    acc.state = {"schema": paper.SCHEMA, "account": "main", "rules": dict(paper.ACCOUNTS["main"]),
                 "genesis": {"signal_session": str(d0.date())}, "last_session": str(d0.date()),
                 "last_selection_session": str(d0.date()), "cash": 0.0, "shares": {"X": shares},
                 "picks_w": {"X": 1.0}, "stopped": [], "fresh_stops": [], "trackers": {},
                 "no_quote": {}, "pending": False, "pending_reason": "", "spy_index": 1.0,
                 "rows": {k: 0 for k in paper.LEDGER_FILES}}
    return acc


def test_split_and_dividend():
    days = pd.bdate_range("2025-03-03", periods=4)
    C = pd.DataFrame({"X": [50.0, 51.0, 51.0, 52.0], "SPY": 400.0, "BIL": 91.0}, index=days)
    P = C.copy()
    P.loc[days[0], "X"] = 100.0                    # as traded before a 2:1 split on day 1
    A = C.copy()
    A["X"] = C["X"] * np.array([1.0, 1.0, 1.01, 1.01])   # ex-dividend on day 2
    mk = paper.Market(A=A, C=C, V=C, P=P, h=pd.DataFrame())
    mk.actions["X"] = pd.DataFrame({"Stock Splits": [0., 2., 0., 0.],
                                    "Dividends": [0., 0., 51 * (1 - 1 / 1.01), 0.]}, index=days)
    with tempfile.TemporaryDirectory() as tmp:
        acc = _one_name_account(Path(tmp), mk, 10)
        acc.step(mk, days[1], days[0])
        assert acc.state["shares"] == {"X": 20}, acc.state["shares"]
        assert abs(acc.rows["nav"][-1]["equity"] - 20 * 51.0) < 1e-9
        acc.step(mk, days[2], days[1])
        dps = 51.0 * (1 - 1 / 1.01)
        assert abs(acc.state["cash"] - 20 * dps) < 1e-9, acc.state["cash"]
        kinds = [e["type"] for e in acc.rows["events"]]
        assert kinds == ["split", "dividend"], kinds


def test_stale_holding_is_not_a_merger_settlement():
    days = pd.bdate_range("2025-03-03", periods=paper.STALE_EXIT_SESSIONS + 1)
    C = pd.DataFrame({"X": 50.0, "SPY": 400.0, "BIL": 91.0}, index=days)
    C.loc[days[1]:, "X"] = np.nan
    mk = paper.Market(A=C, C=C, V=C, P=C, h=pd.DataFrame())
    with tempfile.TemporaryDirectory() as tmp:
        acc = _one_name_account(Path(tmp), mk, 10)
        for prev, d in zip(days[:-2], days[1:-1]):
            acc.step(mk, d, prev)
        _blocked(acc.step, mk, days[-1], days[-2])
        assert acc.state["shares"] == {"X": 10} and not acc.rows["orders"]


def _blocked(fn, *args):
    try:
        fn(*args)
    except paper.Blocked:
        return
    raise AssertionError("expected blocked")


def _actions(prices, adjusted=False):
    days = pd.bdate_range("2025-03-03", periods=3)
    p = pd.DataFrame({"X": prices, "Y": [20., 25., 35.], "SPY": 400., "BIL": 91.}, index=days)
    a = p.copy()
    if adjusted:
        a.loc[days[0], "X"] = 75.
    h = pd.DataFrame({"ticker": ["X"], "security_key": ["old"], "avail": [days[0]]})
    return paper.Market(A=a, C=p.copy(), V=p, P=p, h=h), days


def _terms(root, mk, kind="spin_off", **updates):
    import hashlib
    from unittest.mock import patch
    import paper_actions as pa
    d = mk.P.index[1]
    r = dict(schema="clean_v2_action_v1", session=str(d.date()), kind=kind,
             evidence_status="verified", review_status="approved", source_sha256="a" * 64,
             available_utc="2025-03-03T12:00Z", received_utc="2025-03-03T13:00Z",
             approved_utc="2025-03-03T14:00Z", parent="X", child="Y",
             parent_key="old", child_key="new", numerator=1, denominator=1,
             usd_per_old_share="0", usd_per_fractional_share=None, currency="USD")
    r.update(updates)
    raw = json.dumps(r).encode()
    sha = hashlib.sha256(raw).hexdigest()
    path = root / "actions" / (sha + ".json")
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(raw)
    with patch.dict(pa.PINS, {(str(d.date()), "X"): sha}):
        mk.terms = pa.read_terms(root, mk.h, weekday_calendar, d)


def test_spin_off_two_price_conventions_and_next_close():
    for adjusted in (False, True):
        mk, days = _actions([100., 75., 75.], adjusted)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _terms(root, mk)
            for name in paper.ACCOUNTS:
                acc = _one_name_account(root, mk, 10)
                acc.acct = paper.ACCOUNTS[name]
                acc.state["trackers"]["X"] = dict(level=1., peak=1., since=str(days[0].date()))
                acc.step(mk, days[1], days[0])
                assert acc.state["shares"] == {"X": 10, "Y": 10}
                assert not acc.state["stopped"] and acc.state["cash"] == 0
                assert acc.rows["nav"][-1]["equity"] == 1000
                acc.step(mk, days[2], days[1])
                assert acc.rows["nav"][-1]["equity"] == 1100
                assert [e["type"] for e in acc.rows["events"]] == ["spin_off", "action_bindings"]


def test_mergers_settle_opening_lots_no_phantom_sale():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for stock in (False, True):
            mk, days = _actions([100., np.nan, np.nan])
            acc = _one_name_account(root, mk, 11)
            acc.state["shares"]["Y"] = 3
            if stock:
                _terms(root, mk, "stock_merger", denominator=2, usd_per_old_share="3.05",
                       usd_per_fractional_share="24")
            else:
                _terms(root, mk, "cash_merger", child="", child_key="", numerator=0,
                       usd_per_old_share="95.125")
            acc.step(mk, days[1], days[0])
            assert acc.state["shares"] == {"Y": 8 if stock else 3}
            assert abs(acc.state["cash"] - (45.55 if stock else 1046.375)) < 1e-9
            assert "X" not in acc.state["picks_w"] and not acc.rows["orders"]


def test_action_evidence_blocks_before_commit():
    from unittest.mock import patch
    import paper_actions as pa
    mk, days = _actions([100., 75., 75.], True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for kw in (dict(approved_utc="2025-03-04T21:01Z"), dict(parent_key="reused"),
                   dict(review_status="pending"), dict(denominator=0), dict(currency="EUR")):
            _blocked(lambda: _terms(root, mk, **kw))
        with patch.dict(pa.PINS, {("2025-03-04", "X"): "b" * 64}):
            _blocked(pa.read_terms, root, mk.h, weekday_calendar, days[1])
        acc = _one_name_account(root, mk, 11)
        _blocked(acc.step, mk, days[1], days[0])    # unknown adjustment cannot become cash
        _terms(root, mk, denominator=2)
        _blocked(acc.step, mk, days[1], days[0])    # no fractional settlement
        mk.P.loc[days[1], "Y"] = np.nan
        _blocked(acc.step, mk, days[1], days[0])


def test_reverse_split_fraction_and_parquet():
    mk, days = _actions([10., 40., 42.])
    mk.C.loc[days[0], "X"] = mk.A.loc[days[0], "X"] = 40.
    mk.__post_init__()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        mk.price_dir = root
        pd.DataFrame({"Stock Splits": [0., .25, 0.], "Dividends": 0.},
                     index=days).to_parquet(root / "X.parquet")
        acc = _one_name_account(root, mk, 11)
        _blocked(acc.step, mk, days[1], days[0])
        _terms(root, mk, "split", child="", child_key="", denominator=4,
               usd_per_fractional_share="38")
        acc.step(mk, days[1], days[0])
        assert acc.state["shares"] == {"X": 2} and acc.state["cash"] == 28.5
        assert acc.rows["nav"][-1]["equity"] == 108.5


def test_incoming_security_with_concurrent_split_blocks():
    for kind in ("spin_off", "stock_merger"):
        ex = 75. if kind == "spin_off" else np.nan
        mk, days = _actions([100., ex, ex])
        mk.P.loc[days[0], "Y"] = 40.
        mk.__post_init__()
        mk.actions["Y"] = pd.DataFrame({"Stock Splits": [0., 2., 0.], "Dividends": 0.}, index=days)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _terms(root, mk, kind)
            acc = _one_name_account(root, mk, 10)
            acc.save()
            before = ledger(root, "main")
            _blocked(paper.run, root, mk, after_close(days[-1]), "test", ["main"])
            assert before == ledger(root, "main")


def test_child_identity_and_pin_must_survive_restart():
    mk, days = _actions([100., 75., 75.])
    mk.h.loc[1] = ["Y", "new", days[0]]
    mk.h.loc[2] = ["Y", "reused", days[2]]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _terms(root, mk)
        acc = _one_name_account(root, mk, 10)
        acc.step(mk, days[1], days[0])
        acc.save()
        before = ledger(root, "main")
        _blocked(paper.run, root, mk, after_close(days[-1]), "test", ["main"])
        assert before == ledger(root, "main")
        mk.h = mk.h.iloc[:2]
        mk.terms.clear()
        _blocked(paper.run, root, mk, after_close(days[-1]), "test", ["main"])
        assert before == ledger(root, "main")


def test_missing_or_altered_bindings_cannot_restart():
    mk, days = _actions([100., 75., 75.])
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _terms(root, mk)
        acc = _one_name_account(root, mk, 10)
        acc.step(mk, days[1], days[0])
        acc.save()
        path = root / "main" / "state.json"
        original = path.read_text()
        for change in ("all", "child", "key", "digest"):
            state = json.loads(original)
            if change == "all":
                del state["action_bindings"]
            elif change == "child":
                del state["action_bindings"]["Y"]
            else:
                state["action_bindings"]["Y"][change] = "different"
            path.write_text(json.dumps(state))
            before = ledger(root, "main")
            _blocked(paper.run, root, mk, after_close(days[-1]), "test", ["main"])
            assert before == ledger(root, "main")


def test_action_restart_and_blocked_run_preserve_ledger():
    mk, days = _actions([100., 75., 75.], True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        acc = _one_name_account(root, mk, 10)
        acc.save()
        before = ledger(root, "main")
        _blocked(paper.run, root, mk, after_close(days[-1]), "test", ["main"])
        assert before == ledger(root, "main")
        _terms(root, mk)
        paper.run(root, mk, after_close(days[-1]), "test", ["main"])
        first = ledger(root, "main")
        paper.run(root, mk, after_close(days[-1]), "test", ["main"])
        assert first == ledger(root, "main")
        restored = paper.Account(root, "main")
        restored.load()
        assert restored.state["shares"] == {"X": 10, "Y": 10}
        assert list(restored.ledger["events"]["type"]) == ["spin_off", "action_bindings"]


def test_commit_marker_and_guards():
    frames = synthetic(seed=3)
    A, C, V, P, h = frames
    end = pd.Timestamp("2025-03-14")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "s"
        run_catchup(root, frames, end)
        before = ledger(root, "main")
        with open(root / "main" / "nav.csv", "a") as fh:          # a row whose state never committed
            fh.write("2025-03-17,1,1,0,0,0,1,False\n")
        res = paper.run(root, market(A, C, V, P, h, end), after_close(end), "t")
        assert {r["account"]: r["dropped_uncommitted"] for r in res}["main"] == 1
        assert ledger(root, "main") == before

        (root / "main" / "state.json").unlink()                    # lost state after genesis
        try:
            paper.run(root, market(A, C, V, P, h, end), after_close(end), "t")
        except paper.Blocked:
            pass
        else:
            raise AssertionError("missing state with a recorded genesis must block")

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "g"
        paper.run(root, market(A, C, V, P, h, GENESIS), after_close(GENESIS), "t")
        (root / "concentrated" / "state.json").unlink()            # first upload half done
        (root / paper.GENESIS_FILE).unlink()
        paper.run(root, market(A, C, V, P, h, GENESIS), after_close(GENESIS), "t")
        assert (root / "concentrated" / "state.json").exists() and (root / paper.GENESIS_FILE).exists()

        d = A.index[A.index > GENESIS][3]
        paper.run(root, market(A, C, V, P, h, d), after_close(d), "t")
        (root / "concentrated" / "state.json").unlink()
        (root / paper.GENESIS_FILE).unlink()
        try:
            paper.run(root, market(A, C, V, P, h, d), after_close(d), "t")
        except paper.Blocked:
            pass
        else:
            raise AssertionError("a lost state after sessions were processed must block")


def test_exposure_account_holds_the_bil_share():
    frames = synthetic(seed=5)
    A, C, V, P, h = frames
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        run_catchup(root, frames)
        orders = pd.read_csv(root / "conc_x80" / "orders.csv")
        nav = pd.read_csv(root / "conc_x80" / "nav.csv", dtype={"session": str}).set_index("session")
        assert len(orders.session.unique()) >= 10
        for d in orders.session.unique():               # right after each rebalance
            o = orders[orders.session <= d]
            bil = (o.shares.where(o.side == "BUY", -o.shares))[o.ticker == "BIL"].sum()
            share = bil * P.at[pd.Timestamp(d), "BIL"] / nav.at[d, "equity"]
            assert abs(share - 0.20) < 0.01, (d, share)
        ev = pd.read_csv(root / "conc_x80" / "events.csv")
        assert not (ev.type == "stop").any()


def test_account_added_after_genesis():
    frames = synthetic(seed=11)
    A, C, V, P, h = frames
    old = ["main", "concentrated"]
    d1 = A.index[A.index > GENESIS][5]
    d2 = A.index[A.index > GENESIS][9]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        paper.run(root, market(A, C, V, P, h, GENESIS), after_close(GENESIS), "t", names=old)
        paper.run(root, market(A, C, V, P, h, d1), after_close(d1), "t", names=old)
        before = {a: ledger(root, a) for a in old}
        created = json.loads((root / paper.GENESIS_FILE).read_text())["created_utc"]

        # prices stop at d1 but a later session has closed: the new account waits,
        # the others still advance (here: nothing new) and nothing about them changes
        late = after_close(d1) + pd.Timedelta(days=3)
        res = {r["account"]: r for r in paper.run(root, market(A, C, V, P, h, d1), late, "t")}
        assert "waiting" in res["conc_x80"] and not (root / "conc_x80" / "state.json").exists()
        assert "conc_x80" not in paper.recorded_genesis(root)
        assert {a: ledger(root, a) for a in old} == before

        # with prices through the latest session it starts; the old accounts catch up
        res = {r["account"]: r for r in paper.run(root, market(A, C, V, P, h, d2), after_close(d2), "t")}
        assert res["conc_x80"]["genesis"] and res["main"]["processed"] == 4
        rec = json.loads((root / paper.GENESIS_FILE).read_text())
        assert rec["created_utc"] == created and set(rec["accounts"]) == set(paper.ACCOUNTS)
        assert rec["accounts"]["conc_x80"]["signal_session"] == str(d2.date())
        for a in old:
            assert ledger(root, a)["nav.csv"].startswith(before[a]["nav.csv"])

        (root / "conc_x80" / "state.json").unlink()      # now recorded: a lost state blocks
        try:
            paper.run(root, market(A, C, V, P, h, d2), after_close(d2), "t")
        except paper.Blocked:
            pass
        else:
            raise AssertionError("a recorded account without state must block")


def test_session_counts_only_after_close():
    idx = pd.DatetimeIndex(["2025-03-03", "2025-03-04"])
    before = pd.Timestamp("2025-03-04 15:00", tz=paper.NY).tz_convert(UTC)
    after = pd.Timestamp("2025-03-04 16:31", tz=paper.NY).tz_convert(UTC)
    assert list(paper.completed_sessions(idx, before)) == [pd.Timestamp("2025-03-03")]
    assert list(paper.completed_sessions(idx, after)) == list(idx)


def test_genesis_trades_only_after_creation():
    frames = synthetic(seed=9)
    A, C, V, P, h = frames
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        run_catchup(root, frames, "2025-02-07")
        st = json.loads((root / "main" / "state.json").read_text())
        created = pd.Timestamp(st["genesis"]["created_utc"])
        orders = pd.read_csv(root / "main" / "orders.csv")
        first = pd.Timestamp(orders.session.min()).tz_localize(paper.NY) + pd.Timedelta(hours=16)
        assert first > created, (first, created)          # the first fill price did not exist yet
        assert st["genesis"]["signal_session"] == str(GENESIS.date())


def test_session_gap_blocks():
    frames = synthetic(seed=13)
    A, C, V, P, h = frames
    end, hole = pd.Timestamp("2025-02-14"), pd.Timestamp("2025-02-11")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        paper.run(root, market(A, C, V, P, h, GENESIS), after_close(GENESIS), "t")
        before = {n: ledger(root, n) for n in paper.ACCOUNTS}
        holed = [x.drop(index=hole) for x in (A, C, V, P)]
        try:
            paper.run(root, market(*holed, h, end), after_close(end), "t")
        except paper.Blocked as exc:
            assert "missing 1 from 2025-02-11" in str(exc), exc
        else:
            raise AssertionError("prices without an NYSE session must block")
        assert {n: ledger(root, n) for n in paper.ACCOUNTS} == before
        paper.run(root, market(A, C, V, P, h, end), after_close(end), "t")   # the bar arrived
        for n in paper.ACCOUNTS:
            assert json.loads((root / n / "state.json").read_text())["last_session"] == str(end.date())


def test_stale_genesis_blocks():
    frames = synthetic(seed=17)
    A, C, V, P, h = frames
    later = A.index[A.index > GENESIS][2]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        try:
            paper.run(root, market(A, C, V, P, h, GENESIS), after_close(later), "t")
        except paper.Blocked as exc:
            assert "genesis needs prices through the latest completed session" in str(exc), exc
        else:
            raise AssertionError("a genesis on stale prices must block")
        assert not (root / paper.GENESIS_FILE).exists()
        assert not any((root / n / "state.json").exists() for n in paper.ACCOUNTS)


def test_first_fill_closes_after_creation():
    frames = synthetic(seed=19)
    A, C, V, P, h = frames
    nxt = A.index[A.index > GENESIS][0]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        paper.run(root, market(A, C, V, P, h, GENESIS), after_close(GENESIS), "t")
        sp = root / "main" / "state.json"
        st = json.loads(sp.read_text())
        st["genesis"]["created_utc"] = after_close(nxt).strftime("%Y-%m-%dT%H:%M:%SZ")
        sp.write_text(json.dumps(st))
        try:
            paper.run(root, market(A, C, V, P, h, nxt), after_close(nxt), "t")
        except paper.Blocked as exc:
            assert "closed before the account was created" in str(exc), exc
        else:
            raise AssertionError("a fill at a close before creation must block")


def test_nyse_calendar_closes():
    cal = paper.nyse_calendar(pd.Timestamp("2025-12-22"), pd.Timestamp("2025-12-29"))
    assert [str(d.date()) for d in cal.index] == [
        "2025-12-22", "2025-12-23", "2025-12-24", "2025-12-26", "2025-12-29"], list(cal.index)
    assert cal.loc["2025-12-23"] == pd.Timestamp("2025-12-23 21:00", tz=UTC)
    assert cal.loc["2025-12-24"] == pd.Timestamp("2025-12-24 18:00", tz=UTC)   # early close


def test_reviewed_child_price_refresh_without_selection():
    from unittest.mock import patch
    import paper_actions as pa
    sys.path.insert(0, str(ROOT / "data_system" / "collectors"))
    import yahoo_prices as prices
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        mk, days = _actions([100., 75., 80.])
        _terms(root, mk)
        digest = next(iter(mk.terms.values())).digest
        state = root / next(iter(paper.ACCOUNTS)) / "state.json"
        state.parent.mkdir()
        now = pd.Timestamp("2025-03-04T23:00Z")
        state.write_text(json.dumps({"shares": {"X": 4}, "last_session": "2025-03-03"}))
        with patch.dict(pa.PINS, {("2025-03-04", "X"): digest}), patch.object(
                bt, "load", return_value=(mk.h, None, None, None)), patch.object(
                prices, "universe", return_value=["X"]):
            assert paper.reviewed_child_quotes(root, now - pd.Timedelta(days=1)) == set()
            assert prices.refresh_symbols(root, now) == (["X", "Y"], {"Y"})
            assert prices.refresh_symbols(None, now) == (["X"], set())
            assert set(mk.h.ticker) == {"X"}
            state.write_text(json.dumps({"shares": {"Y": 4}, "last_session": "2025-03-04"}))
            assert prices.refresh_symbols(root, now + pd.Timedelta(days=1))[1] == {"Y"}
            state.write_text(json.dumps({"shares": {"Z": 4}, "last_session": "2025-03-04"}))
            assert prices.refresh_symbols(root, now)[1] == set()
            (root / "actions" / (digest + ".json")).write_bytes(b"{}")
            _blocked(prices.refresh_symbols, root, now)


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
