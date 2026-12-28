#!/usr/bin/env python3
"""The verification gate on made-up markets: it must pass skill, fail luck, and stop when the data cannot tell."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "research" / "qqq_core")]
import selection_gate as g  # noqa: E402
from tools.execution_cost_model import liquidity_snapshot  # noqa: E402
from tools.run_broker_ledger_replay import cash_valuation_dates  # noqa: E402
from tools.run_weekly_evaluation import px_cache_name  # noqa: E402

DAYS = pd.DatetimeIndex(cash_valuation_dates(pd.Timestamp("2019-01-02"), pd.Timestamp("2022-08-31")))
SEEN, UNSEEN, FORWARD = (30, 545), (545, 805), 805
STEP, SHIFTS = 21, {"a": 30, "b": 35, "c": 40}       # prices start before the first trade
FAST = {"draws": 10, "min_pool": 30, "min_train": 250, "test": 100, "min_unseen_sessions": 230, "min_forward_sessions": 90}
GOOD, NAMES = 8, 48
ENDS = {"N10": 200, "N15": 420, "N20": 640, "N25": 860}                # bought by another company, one in every year


def iso(i: int) -> str:
    return DAYS[i].date().isoformat()


def write_price(folder: Path, name: str, close: pd.Series, volume: float = 5e6) -> None:
    pd.DataFrame({"Open": close, "High": close * 1.004, "Low": close * 0.996, "Close": close, "Adj Close": close, "Volume": volume}).to_parquet(folder / "prices" / px_cache_name(name))


def market(folder: Path, skill: bool = True, seed: int = 3) -> dict:
    """48 stocks in 6 groups; the first 8 rise faster. The rule holds four of them, or four at random."""
    rng = np.random.default_rng(seed)
    (folder / "prices").mkdir(parents=True)
    (folder / "cuts").mkdir()
    names = [f"N{i:02d}" for i in range(NAMES)]
    volume = dict(zip(names, rng.permutation(np.geomspace(3e5, 6e6, NAMES))))
    common, paid = rng.normal(0.0003, 0.006, len(DAYS)), {}
    moves = {n: common + rng.normal(0.0015 if i < GOOD else -0.0001, 0.008, len(DAYS)) for i, n in enumerate(names)}
    for i, n in enumerate(names):
        c = pd.Series(40 * np.exp(np.cumsum(moves[n])), DAYS)
        write_price(folder, n, c.iloc[: ENDS[n] + 1] if n in ENDS else c, volume[n])
        if n in ENDS:
            paid[n] = float(c.iloc[ENDS[n]] * 1.01)
    write_price(folder, "MKT", pd.Series(100 * np.exp(np.cumsum(common)), DAYS))
    pd.DataFrame([(n, iso(i), paid[n], "tender offer document") for n, i in ENDS.items()],
                 columns=["key", "last_session", "terminal_price", "source"]).to_csv(folder / "events.csv", index=False)
    pool, books = [], []
    for cal, shift in SHIFTS.items():
        held: list = []
        for i in range(shift, len(DAYS) - 2, STEP):
            alive = [n for n in names if ENDS.get(n, 10**6) > i]
            pool += [(iso(i), n, names.index(n) % 6, 40 * volume[n], iso(i - 1)) for n in alive]
            kept = [n for n in held if n in alive][:3]
            source = names[:GOOD] if skill else alive
            held = kept + [str(x) for x in rng.permutation([n for n in source if n in alive and n not in kept])[: 4 - len(kept)]]
            books += [(cal, iso(i), n, 0.25) for n in held]
    pd.DataFrame(pool, columns=["date", "key", "group", "dollar_volume", "public_at"]).to_csv(folder / "pool.csv", index=False)
    b = pd.DataFrame(books, columns=["calendar", "date", "key", "weight"])
    b.to_csv(folder / "books.csv", index=False)
    for i in (300, 700):
        b[b.date <= iso(i)].to_csv(folder / "cuts" / f"{iso(i)}.csv", index=False)
    noise = [(d.date().isoformat(), f"t{k}", x) for k in range(3) for d, x in zip(DAYS, common + rng.normal(0, 0.004, len(DAYS)))]
    pd.DataFrame(noise, columns=["date", "trial", "ret"]).to_csv(folder / "trials.csv", index=False)
    (folder / "case.json").write_text(json.dumps({
        "candidate": "made up", "rule_sha256": "a" * 64, "registered_at": f"{iso(FORWARD)}T12:00:00Z", "data_through": iso(len(DAYS) - 1), "benchmark": "MKT",
        "capital_usd": 100000, "universe": "rule", "trials_declared": 4,
        "periods": {"seen": [iso(SEEN[0]), iso(SEEN[1])], "unseen": {"dates": [iso(UNSEEN[0]), iso(UNSEEN[1])], "used_before": False}, "forward_from": iso(FORWARD)}}))
    return paid


class Gate(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = Path(tempfile.mkdtemp())
        cls.paid = market(cls.root / "skill")
        market(cls.root / "luck", skill=False, seed=11)
        with ThreadPoolExecutor(2) as t:
            cls.good, cls.luck = t.map(lambda a: g.evaluate(cls.root / a[0], cls.root / a[1], workers=2, rules=FAST), [("skill", "looks.jsonl"), ("luck", "luck.jsonl")])

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.root)

    def copy(self, name: str) -> Path:
        shutil.copytree(self.root / "skill", self.root / name)
        return self.root / name

    def grade(self, folder: Path) -> dict:
        checks = g.data_stage(g.World(folder, {**g.RULES, **FAST}))
        return {"status": g.status(checks), "checks": checks}

    def edit(self, folder: Path, name: str, change) -> None:
        x = pd.read_csv(folder / name, dtype=str, keep_default_na=False)
        change(x).to_csv(folder / name, index=False)

    def price(self, folder: Path, name: str, change) -> None:
        f = folder / "prices" / px_cache_name(name)
        change(pd.read_parquet(f)).to_parquet(f)

    # ---- grades
    def test_skill_passes_every_automatic_grade_and_the_last_one_stays_with_a_person(self) -> None:
        self.assertEqual({k: v["status"] for k, v in self.good["grades"].items()},
                         {"data": "PASS", "economic": "PASS", "independent": "PASS", "forward": "PASS", "live": "HUMAN_DECISION"}, json.dumps(self.good["grades"], default=str)[:3000])
        self.assertFalse(self.good["promotion_allowed"] or self.good["orders_allowed"])

    def test_luck_fails_and_the_unseen_years_stay_closed(self) -> None:
        s = {k: v["status"] for k, v in self.luck["grades"].items()}
        self.assertEqual((s["data"], s["economic"], s["independent"], s["forward"], s["live"]), ("PASS", "FAIL", "NOT_OPENED", "NOT_OPENED", "NOT_OPENED"))
        self.assertFalse((self.root / "luck.jsonl").exists())

    def test_no_name_in_the_result(self) -> None:
        text = json.dumps(self.good, default=str)
        self.assertFalse([n for n in ("N00", "N10", "MKT", "K000") if n in text])

    def test_another_rule_cannot_use_the_same_unseen_years(self) -> None:
        f = self.copy("second")
        c = json.loads((f / "case.json").read_text())
        (f / "case.json").write_text(json.dumps({**c, "rule_sha256": "b" * 64}))
        looks = self.root / "looks.jsonl"
        self.assertEqual(len(looks.read_text().splitlines()), 1)
        w = g.World(f, {**g.RULES, **FAST})
        self.assertIn("another rule", g.first_look(w, looks))
        self.assertIsNone(g.first_look(g.World(self.root / "skill", {**g.RULES, **FAST}), looks))      # the same rule may be recalculated
        self.assertEqual(len(looks.read_text().splitlines()), 1)

    # ---- data
    def test_information_from_after_the_signal(self) -> None:
        f = self.copy("late")
        self.edit(f, "pool.csv", lambda x: x.assign(public_at=x.date.where(x.index == 100, x.public_at)))         # a bare date is known only after that day
        self.assertFalse(self.grade(f)["checks"]["public_before_signal"]["ok"])

    def test_time_of_day_counts(self) -> None:
        got = g.known(pd.Series(["2024-03-01T20:59:00Z", "2024-03-01T21:01:00Z", "2024-03-01", "2024-02-29"])) <= g.close_of(pd.Series(pd.to_datetime(["2024-03-01"] * 4)))
        self.assertEqual(list(got), [True, False, False, True])

    def test_books_that_change_when_later_data_is_removed(self) -> None:
        f = self.copy("peek")
        self.edit(f / "cuts", f"{iso(300)}.csv", lambda x: x.assign(key=x.key.where(x.index != 5, "N30")))
        self.assertFalse(self.grade(f)["checks"]["same_books_without_later_data"]["ok"])

    def test_without_the_later_data_test_there_is_no_verdict(self) -> None:
        f = self.copy("nocut")
        shutil.rmtree(f / "cuts")
        got = self.grade(f)
        self.assertEqual((got["status"], got["checks"]["same_books_without_later_data"]["ok"]), ("BLOCKED", None))

    def test_a_list_of_survivors(self) -> None:
        f = self.copy("survivors")
        self.edit(f, "pool.csv", lambda x: x[~x.key.isin(list(ENDS))])
        self.assertFalse(self.grade(f)["checks"]["names_that_ended_are_included"]["ok"])

    def test_a_price_that_stops_without_a_final_payment(self) -> None:
        f = self.copy("stops")
        self.edit(f, "events.csv", lambda x: x[x.key != "N10"])
        self.assertIsNone(self.grade(f)["checks"]["final_payment_known"]["ok"])

    def test_missing_prices_block_and_filled_prices_fail(self) -> None:
        def drop(x: pd.DataFrame) -> pd.DataFrame:
            return x.drop(x.index[60:260])
        f, h = self.copy("gaps"), self.copy("filled")
        for n in ("N30", "N31", "N32"):
            self.price(f, n, drop)
            self.price(h, n, lambda x: drop(x).reindex(x.index).ffill())
        self.assertIsNone(self.grade(f)["checks"]["prices_present"]["ok"])
        got = self.grade(h)["checks"]
        self.assertEqual((got["prices_present"]["ok"], got["no_filled_prices"]["ok"]), (True, False))

    def test_one_missing_day_of_an_own_holding_blocks(self) -> None:
        f = self.copy("hole")
        name = pd.read_csv(f / "books.csv").key[0]
        self.price(f, name, lambda x: x.drop(x.index[45]))
        got = self.grade(f)["checks"]["prices_present"]
        self.assertEqual((got["ok"], got["own_missing_days"] > 0), (None, True))

    def test_every_year_needs_names_that_ended(self) -> None:
        f = self.copy("one_year")
        self.edit(f, "pool.csv", lambda x: x[x.key != "N15"])               # the other three years still have theirs
        got = self.grade(f)["checks"]["names_that_ended_are_included"]
        self.assertEqual((got["ok"], got["lowest_year"]), (False, 0.0))

    def test_buying_more_of_a_name_that_left_the_list(self) -> None:
        w = g.World(self.root / "skill", {**g.RULES, **FAST})
        a, first, second = w.code["N40"], *w.pool_days[:2]
        w.pools[second] = w.pools[second].drop(a)
        drift = w.filled[second, w.col[a]] / w.filled[first + 1, w.col[a]]
        for weight, ok in ((1.0, False), (0.1 * drift / (0.9 + 0.1 * drift), True), (0.05, True)):       # more, untouched, less
            w.plans = {"a": [(int(first), {a: 0.1}), (int(second), {a: weight})]}
            self.assertIs(g.data_stage(w)["bought_from_the_list"]["ok"], ok, weight)

    def test_membership_has_to_cover_the_names_and_dates_of_the_list(self) -> None:
        f = self.copy("members")
        c = json.loads((f / "case.json").read_text())
        (f / "case.json").write_text(json.dumps({**c, "universe": "membership"}))
        pool = pd.read_csv(f / "pool.csv", dtype=str)
        more = pd.DataFrame([(d, f"X{i:03d}") for d in pool.date.unique() for i in range(400)], columns=["date", "key"])
        m = pd.concat([pool[["date", "key"]], more]).rename(columns={"date": "rebalance_date", "key": "ticker"})
        m = m.assign(membership_source="historical_membership_file", membership_available_from="2018-12-31", universe_label="historical_membership_file",
                     official_r1000_membership_proven="false", proxy_universe_flag="false", survivorship_status="clean", delisted_coverage_status="clean",
                     ticker_change_coverage_status="clean", membership_pit_status="clean", source_provenance_status="reviewed")
        got = {}
        for name, x in {"all": m, "other names": m[m.ticker != "N30"], "other dates": m[m.rebalance_date <= iso(300)]}.items():
            x.to_csv(f / "membership.csv", index=False)
            got[name] = self.grade(f)["checks"]["index_membership"]["ok"]
        self.assertEqual(got, {"all": True, "other names": False, "other dates": None})

    def test_a_cut_that_removes_nothing_is_no_test(self) -> None:
        f = self.copy("late_cuts")
        for i, d in ((300, "2030-01-02"), (700, "2030-02-01")):
            (f / "cuts" / f"{iso(i)}.csv").unlink()
            shutil.copyfile(f / "books.csv", f / "cuts" / f"{d}.csv")
        got = self.grade(f)["checks"]["same_books_without_later_data"]
        self.assertEqual((got["ok"], got["cuts"]), (None, 0))

    def test_an_account_that_starts_late_is_a_short_record(self) -> None:
        f = self.copy("short")
        self.edit(f, "books.csv", lambda x: x[~((x.date >= iso(545)) & (x.date < iso(780))) & ~((x.date >= iso(805)) & (x.date < iso(890)))])
        looks = self.root / "short.jsonl"
        with mock.patch.object(g, "data_stage", return_value={}), mock.patch.object(g, "period", return_value=({}, {})):
            got = g.evaluate(f, looks, workers=1, rules=FAST)["grades"]
            self.assertEqual((got["economic"]["status"], got["independent"]["status"], looks.exists()), ("PASS", "BLOCKED", False))
            got = g.evaluate(f, looks, workers=1, rules={**FAST, "min_unseen_sessions": 5})["grades"]
            self.assertEqual((got["independent"]["status"], got["forward"]["status"]), ("PASS", "WAITING"))

    # ---- accounts
    def test_a_missing_day_is_left_out_not_zero(self) -> None:
        f = self.copy("stale")
        self.price(f, "N40", lambda x: x.drop(DAYS[60]))
        w = g.World(f, {**g.RULES, **FAST})
        with tempfile.TemporaryDirectory() as t:
            run = g.Runner(w, Path(t), 1)
            a, b, i = w.code["N40"], w.code["N41"], w.at[DAYS[60]]
            x = run.run([run.job([(i - 10, {a: 0.5, b: 0.25}), (i + 10, {})], i + 30, 25.0, full=True)])[0]
            run.pool.shutdown()
        self.assertEqual(x["stale_days"], 1)
        self.assertNotIn(DAYS[60], x["days"])
        up = w.P[i + 1] / w.P[i - 9] - 1
        self.assertAlmostEqual(x["line"][list(x["days"]).index(DAYS[61])], 1 + 0.5 * up[w.col[a]] + 0.25 * up[w.col[b]] - 0.75 * 0.0025, places=3)

    def test_the_final_payment_reaches_the_account(self) -> None:
        w = g.World(self.root / "skill", {**g.RULES, **FAST})
        code, end = w.code["N10"], w.at[DAYS[ENDS["N10"]]]
        book = [(end - 10, {code: 0.5, w.code["N11"]: 0.5})]
        plan = g.settle(book, w, end + 30)
        self.assertEqual([i for i, _ in plan], [end - 10, end])
        self.assertNotIn(code, plan[1][1])
        with tempfile.TemporaryDirectory() as t:
            run = g.Runner(w, Path(t), 1)
            x = run.run([run.job(book, end + 30, 0.0, full=True)])[0]
            run.pool.shutdown()
        sale = x["trades"][(x["trades"].ticker == code) & (x["trades"].side == "SELL")]
        self.assertEqual((list(sale.date), round(sale.fill_price.iloc[0], 6)), ([iso(ENDS["N10"] + 1)], round(self.paid["N10"], 6)))
        self.assertEqual(len(x["trades"][x["trades"].date == iso(ENDS["N10"] + 1)]), 1)              # the other name is not traded

    def test_random_books_copy_dates_weights_trades_and_trading_volume(self) -> None:
        w = g.World(self.root / "skill", {**g.RULES, **FAST})
        plan = w.plans["a"]
        other = g.stand_ins(plan, w, np.random.default_rng(1), g.per_group(plan, w))
        self.assertEqual([(i, sorted(x.values())) for i, x in plan], [(i, sorted(x.values())) for i, x in other])
        self.assertLessEqual(len(g.purchases(plan)), len(g.purchases(other)))
        self.assertLessEqual(len(g.purchases(other)) - len(g.purchases(plan)), len(ENDS))    # one more only where the stand-in ended
        i, x = plan[0]
        self.assertEqual(sorted(w.pool_at(i).bucket[list(x)]), sorted(w.pool_at(i).bucket[list(other[0][1])]))
        self.assertTrue(all(c in w.pool_at(i).index for i, c in g.purchases(other)))

    # ---- what decides and what does not
    def test_best_names_and_the_volume_line_only_report(self) -> None:
        e = self.good["grades"]["economic"]
        for k in ("without_best_names", "volume_line", "winners"):
            self.assertIs(e["report"][k]["gate"], False)
            self.assertNotIn(k, e["checks"])
        self.assertLess(e["report"]["without_best_names"][5]["cagr"], e["report"]["without_best_names"][1]["cagr"])
        self.assertIsNotNone(e["report"]["without_best_names"][3]["random_beaten"])
        self.assertGreater(e["report"]["winners"]["winners_found"], e["report"]["winners"]["winners_found_random"])

    def test_one_deep_calendar_is_enough_to_fail(self) -> None:
        self.assertEqual(len(self.good["grades"]["economic"]["checks"]["drawdown_every_calendar"]["all"]), 3)
        self.assertEqual([g.deepest([-0.10, x, -0.05], 0.25)["ok"] for x in (-0.2501, -0.25)], [False, True])

    def test_the_middle_calendar_is_judged_not_the_lucky_one(self) -> None:
        c = self.good["grades"]["economic"]["checks"]["ahead_of_benchmark"]
        self.assertEqual((len(set(c["leads"])), c["lead"]), (3, c["leads"][1]))
        self.assertAlmostEqual(c["cagr"] - c["benchmark"], c["lead"], places=12)           # both over the same days

    def test_the_benchmark_pays_for_its_purchase_too(self) -> None:
        flat = {"days": DAYS[:300], "line": np.full(300, 0.9975)}               # bought once at 25bp, the price never moves
        own = g.path(flat["days"], flat["line"])["cagr"]
        self.assertLess(own, 0)
        self.assertAlmostEqual(g.benchmark_cagr(flat, DAYS[0]), own, places=12)
        self.assertAlmostEqual(g.benchmark_cagr(flat, DAYS[40]), g.path(DAYS[40:300], flat["line"][40:])["cagr"], places=12)

    def test_untold_trials_block(self) -> None:
        w = g.World(self.root / "skill", {**g.RULES, **FAST})
        w.trials_declared = 40
        days = DAYS[:520]
        line = {"days": days, "line": np.linspace(1, 2, 520)}
        a, b = g.overfitting(w, line, {"days": days, "line": np.linspace(1, 1.2, 520)})
        self.assertEqual((a["ok"], a["declared"], a["found"], b["ok"]), (None, 40, 4, None))

    def test_position_too_big_to_sell(self) -> None:
        x = self.good["grades"]["economic"]["checks"]["can_be_sold"]
        self.assertTrue(x["ok"] and x["days_to_sell_longest"] < 1 and x["largest_order_of_daily_volume"] > 0)
        self.assertLess(x["cagr_at_10x_capital"], x["cagr_with_spread_and_impact"])

    def test_volume_that_dries_up_while_a_name_is_held(self) -> None:
        f = self.copy("dry")
        self.price(f, "N40", lambda x: x.assign(Volume=x.Volume.where(x.index < DAYS[80], 100.0)))
        got = {}
        for name, folder in (("wet", self.root / "skill"), ("dry", f)):
            w = g.World(folder, {**g.RULES, **FAST})
            plan = [(60, {w.code["N40"]: 1.0})]
            with tempfile.TemporaryDirectory() as t:
                run = g.Runner(w, Path(t), 1)
                got[name] = g.liquidity(w, run, plan, 150, run.run([run.job(plan, 150, 25.0, full=True)])[0])[0]
                run.pool.shutdown()
        self.assertEqual((got["wet"]["ok"], got["dry"]["ok"]), (True, False))

    def test_the_usual_volume_is_the_one_of_the_cost_model(self) -> None:
        config, days = g.ExecutionCostConfig(mode=g.EXECUTION_COST_MODE_SPREAD_ADV_IMPACT), DAYS[:120]
        close, rng = pd.Series(np.linspace(20, 30, 120), days), np.random.default_rng(2)
        x = pd.DataFrame({"close": close, "high": close * 1.01, "low": close * 0.99, "volume": rng.uniform(1e5, 1e6, 120)})
        x.loc[days[[50, 51, 70]], "volume"] = 0.0
        x["dollar_volume"] = x.close * x.volume
        fast, seen = g.usual_volume(x, config), 0
        for d in days[1:]:
            s = liquidity_snapshot(x, d, config)
            if s.status == "complete":
                seen += 1
                self.assertAlmostEqual(fast[d] / s.adv20_usd, 1.0, places=9)
        self.assertGreater(seen, 100)
        self.assertTrue(fast.iloc[:12].isna().all())

    def test_a_trial_equal_to_the_benchmark_blocks_instead_of_crashing(self) -> None:
        f, days = self.copy("control"), DAYS[:520]
        own = np.cumprod(np.r_[1.0, 1 + np.random.default_rng(6).normal(0.0008, 0.01, 519)])
        moving = np.cumprod(np.r_[1.0, 1 + np.random.default_rng(5).normal(0.0004, 0.01, 519)])
        half = np.r_[np.ones(260), moving[1:261]]
        for line, same in ((moving, moving), (np.ones(520), np.ones(520)), (np.ones(520), half)):           # equal, equal without rounding, equal for a while
            ret = pd.Series(same, days).pct_change().fillna(0.0)
            self.edit(f, "trials.csv", lambda x: x.assign(ret=[repr(float(ret.get(pd.Timestamp(d), 0.0))) if k == "t0" else r for d, k, r in zip(x.date, x.trial, x.ret)]))
            a, b = g.overfitting(g.World(f, {**g.RULES, **FAST}), {"days": days, "line": own}, {"days": days, "line": line})
            self.assertEqual((a["ok"], b["ok"]), (None, None))
            self.assertIn("undefined", a["why"])

    def test_output_is_never_replaced(self) -> None:
        out = self.root / "kept.json"
        out.write_text("{}")
        with self.assertRaises(SystemExit):
            g.main([str(self.root / "skill"), "--out", str(out)])
        self.assertEqual(out.read_text(), "{}")


if __name__ == "__main__":
    unittest.main()
