"""Offline checks of the common backtest and the scoreboard. Run: python tests/system_smoke.py"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "qqq_core"))
import exposure_v2 as ex  # noqa: E402
import monthly_report as report  # noqa: E402
import paper_core as core  # noqa: E402
import scoreboard as board  # noqa: E402
import stack_v1 as st  # noqa: E402
import system_v1 as system  # noqa: E402

P = pd.Period


def made_up(seed=0, start="2001-01-02", end="2009-12-31"):
    days = pd.bdate_range(start, end)
    r = np.random.default_rng(seed).normal(0.0003, 0.01, (len(days), 5)) * [1, 2, .8, .5, 0] + [0, 0, 0, 0, 0.0001]
    return pd.DataFrame(r, days, system.ASSETS)


def fixed(w, when="never"):
    return {s: w for s in (ex.UP, ex.NORMAL, ex.WARNING, ex.EARLY)}, when


def calm(d):
    m = d.index.to_period("M").unique()
    return pd.Series(ex.NORMAL, m)


class Account(unittest.TestCase):
    def test_quarterly_mix_equals_the_registered_stack_account(self):
        d = made_up()
        for w in ({"two": .5, "gold": .25, "trend": .25}, {"two": .5, "gold": .25, "cash": .25}):
            a, b = system.account(d, fixed(w, "quarter"), calm(d)), st.account(d, w)
            paid = sum(v for k, v in w.items() if k != "cash")
            pd.testing.assert_series_equal(a.iloc[1:] / (1 - .0025 * paid), b.iloc[1:], check_names=False)     # it charges the first purchase, the other does not

    def test_ladder_equals_the_registered_exposure_account(self):
        d = made_up(1)
        m = d.index.to_period("M").unique()
        e = pd.Series(np.random.default_rng(2).choice([ex.UP, ex.NORMAL, ex.WARNING, ex.EARLY], len(m)), m)
        for late in (0, 1):
            a = system.account(d, system.PLANS["ladder"], e, late=late)
            b = ex.account(d.rename(columns={"qqq": "one"}), e, .0025, late)            # that one starts at the first close
            x, y = a.pct_change().iloc[3:], b.pct_change().iloc[2:]             # that one books the first cost a day later
            np.testing.assert_allclose(x, y, atol=1e-12)

    def test_a_state_is_traded_at_the_close_after_the_month_end(self):
        d = made_up(3, "2001-01-02", "2001-03-30") * 0.0
        s = pd.Series({P("2001-01", "M"): ex.WARNING, P("2001-02", "M"): ex.WARNING})
        v = system.account(d, system.PLANS["guard"], s)
        cost = v.pct_change()[lambda x: x < -1e-9]
        self.assertEqual([f"{x:%Y-%m-%d}" for x in cost.index], ["2001-01-02", "2001-02-01"])
        self.assertAlmostEqual(cost.iloc[1], -.0025 * .75)          # half of QQQ sold, a quarter of the money into gold; bills are free
        late = system.account(d, system.PLANS["guard"], s, late=1).pct_change()[lambda x: x < -1e-9]
        self.assertEqual(f"{late.index[1]:%Y-%m-%d}", "2001-03-01")

    def test_tax_of_a_holder_is_paid_once_at_the_end(self):
        d = made_up(4)
        a, b = system.account(d, system.PLANS["qqq"], calm(d), side=0.0), system.account(d, system.PLANS["qqq"], calm(d), side=0.0, tax=.22)
        self.assertAlmostEqual(b.iloc[-2], a.iloc[-2])
        self.assertAlmostEqual(b.iloc[-1], a.iloc[-1] - .22 * max(a.iloc[-1] - 1, 0))

    def test_tax_on_a_sale_by_hand(self):
        d = made_up(5, "2001-01-02", "2001-12-31") * 0.0
        d.loc["2001-01-10", "qqq"] = 1.0                            # 1.0 -> 2.0; half is sold in February with a gain of 0.5
        plan = ({ex.NORMAL: {"qqq": 1.0}, ex.WARNING: {"qqq": .5, "cash": .5}}, "never")
        s = pd.Series({P("2001-01", "M"): ex.WARNING}).reindex(d.index.to_period("M").unique()).fillna(ex.WARNING)
        v = system.account(d, plan, s, side=0.0, tax=.2)
        self.assertAlmostEqual(v.iloc[-1], 2 - .2 * 1.0)            # everything is taxed in the end, once
        self.assertAlmostEqual(v.iloc[-2], 2.0)

    def test_the_future_does_not_change_the_past(self):
        d = made_up(6)
        jobs = pd.Series(np.random.default_rng(7).normal(5, 1, 130), pd.period_range("2000-01", periods=130, freq="M"))
        cut = d.loc[:"2006-06-30"]
        full, part = system.states(d["qqq"], jobs), system.states(cut["qqq"], jobs[jobs.index < P("2006-06", "M")])
        pd.testing.assert_series_equal(full[part.index], part)
        a = system.account(d, system.PLANS["mix_and_guard"], full).loc[:"2006-06-30"]
        pd.testing.assert_series_equal(a, system.account(cut, system.PLANS["mix_and_guard"], part))

    def foreign(self, plan, months=60):
        """One made-up market, always in the normal state: (yearly lead of the plan, monthly returns of the market, the bill rate)."""
        m = pd.period_range("2001-01", periods=months, freq="M")
        own = np.random.default_rng(8).normal(0.01, 0.06, months)
        made = {"SPASTT01": pd.Series(np.cumprod(1 + own), m), "LRHUTTTT": pd.Series(5.0, pd.period_range("1999-01", periods=months + 24, freq="M")),
                "IR3TIB01": pd.Series(3.0, m)}
        d = pd.DataFrame(0.0, pd.bdate_range("2001-01-01", m[-1].to_timestamp(how="E").normalize()), system.ASSETS)
        with mock.patch.object(ex, "fred", lambda sid: made[sid[:8]]), mock.patch.object(ex, "MARKETS", ["XX"]), mock.patch.object(ex, "MIN_MARKETS", 1):
            return system.abroad(d, plan)["excess_per_year"], own[1:] + system.DIVIDEND / 12, 3.0 / 1200

    def test_the_foreign_test_restores_weights_only_when_the_plan_does(self):
        w = {"qqq": .5, "cash": .5}
        lead = lambda got, own: float(np.mean(np.log1p(got) - np.log1p(own)) * 12)      # noqa: E731
        a, own, rate = self.foreign(fixed(w, "month"))
        self.assertAlmostEqual(a, lead(.5 * own + .5 * rate, own), places=12)
        a, own, rate = self.foreign(fixed(w, "never"))
        held = .5 * np.cumprod(np.r_[1, 1 + own]) + .5 * (1 + rate) ** np.arange(len(own) + 1)
        self.assertAlmostEqual(a, lead(held[1:] / held[:-1] - 1, own), places=12)
        a, own, rate = self.foreign(fixed(w, "quarter"))
        h, got = np.array([.5, .5]), []
        for i, r in enumerate(own):                                      # own[0] runs from January's average to February's
            if i % 3 == 0:
                h = np.array([.5, .5]) * h.sum()                         # bought at the averages of January, April, July and October
            new = h * [1 + r, 1 + rate]
            got.append(new.sum() / h.sum() - 1)
            h = new
        self.assertAlmostEqual(a, lead(np.array(got), own), places=12)

    def test_the_manifest_names_every_stock_file(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(system.os.environ, {"ELITE_DIR": t}), mock.patch.object(st, "RAW", Path(t) / "a" / "b" / "c"):
            files = system.stock_files()
            self.assertEqual(len(files), 6)
            for f, *_ in files.values():
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text("one")
            a = system.stock_hashes()
            files["elite_20"][0].write_text("two")
            b = system.stock_hashes()
        self.assertEqual(len(a), 6)                                      # two of the files share the name nav.csv
        self.assertEqual([k for k in a if a[k] != b[k]], ["stock_tests/elite_20/elite_nav.csv"])

    def test_luck(self):
        rng = np.random.default_rng(0)
        self.assertEqual(system.luck(np.full(600, .001), rng), 1.0)
        self.assertAlmostEqual(system.luck(np.random.default_rng(1).permutation(np.r_[np.full(300, .01), np.full(300, -.01)]), rng), .5, delta=.12)

    def test_every_gate_can_fail(self):
        s = {"cagr": .11, "qqq": .10, "drop": -.5, "qqq_drop": -.5}
        good = {"whole": s, "spans": [s] * 4, "late": s, "after_tax": [s, s], "abroad": {"excess_per_year": .01, "ahead": 15}, "ahead_after_20_years": .95}
        self.assertEqual(system.judge(good)["verdict"], "PASS")
        bad = {"cagr": .08, "qqq": .10, "drop": -.6, "qqq_drop": -.5}
        for k, v, verdict in (("whole", bad, "FAIL"), ("spans", [s, s, bad, s], "FAIL"), ("late", bad, "WATCH"), ("after_tax", [s, bad], "WATCH"),
                              ("abroad", {"excess_per_year": .01, "ahead": 11}, "WATCH"), ("ahead_after_20_years", .8, "WATCH")):
            self.assertEqual(system.judge(good | {k: v})["verdict"], verdict, k)


def noisy(mean, n, seed=0, sd=.02):
    x = np.random.default_rng(seed).normal(0, 1, n)
    return (x - x.mean()) / x.std(ddof=1) * sd + mean


class Rule(unittest.TestCase):
    def test_shares(self):
        t = lambda want, n=36: noisy(want * .02 / n ** .5, n)      # noqa: E731 - a record with this t value
        self.assertEqual(board.share(t(3)[:35], 0.0), 0.0)
        self.assertEqual([board.share(t(k), 0.0) for k in (.9, 1.1, 1.7)], [0.0, .1, .2])
        self.assertEqual([board.share(t(k), .1) for k in (-.1, .1, 1.7)], [0.0, .1, .2])
        self.assertEqual(board.share(noisy(.0005, 400, sd=.001), 0.0), 0.0)        # certain, but under one point a year
        s = board.shares({"a": t(2), "b": t(2), "c": t(1.2)}, {})
        self.assertAlmostEqual(sum(s.values()), .3)
        self.assertAlmostEqual(s["a"], 2 * s["c"])

    def test_the_backtest_uses_only_earlier_months(self):
        m = pd.period_range("2001-01", "2010-12", freq="M")
        q, x = pd.Series(0.005, m), pd.Series(np.log1p(.005 + noisy(.01, len(m))), m)
        a, late = system.promoted({"x": x}, q), x.copy()
        late[late.index.year >= 2008] = -0.05
        b = system.promoted({"x": late}, q)
        self.assertEqual([h for h in a["shares"] if h["year"] <= 2008], [h for h in b["shares"] if h["year"] <= 2008])
        self.assertEqual(a["shares"][3], {"year": 2004, "x": .2})
        self.assertNotIn("x", a["shares"][2])

    def ledger(self, excess, start="2027-01"):
        out, a, q = [], 1.0, 1.0
        for i, x in enumerate([0.0, *excess]):
            a, q = a * (1 + .01 + x), q * 1.01
            day = (P(start, "M") + i).to_timestamp(how="E")
            out.append({"session": f"{day:%Y-%m-%d}", "equity": a * 1e5, "qqq_index": q})
        return out

    def test_report_section(self):
        with tempfile.TemporaryDirectory() as t:
            files = {}
            for k, x in {"focus": noisy(.02, 35), "copy": noisy(-.01, 47), "guard": noisy(0, 20)}.items():
                start = "2027-01" if k != "copy" else "2026-01"
                files[k] = Path(t) / f"{k}.jsonl"
                files[k].write_text("\n".join(json.dumps(z) for z in self.ledger(x, start)))
            (Path(t) / "ai.jsonl").write_text('{"x": 1}')
            files |= {"ai": Path(t) / "ai.jsonl", "mix": Path(t) / "none.jsonl", "active": None}
            html, asked = board.section(files, "2029-12-31")
            self.assertEqual(asked, [])                                  # 35 full months are not enough
            self.assertIn("35개월", html)
            self.assertIn("기록이 늦음", html)
            self.assertIn("기록을 읽지 못한 계좌: AI 종목 선별", html)
            files["focus"].write_text("\n".join(json.dumps(z) for z in self.ledger(noisy(.02, 36), "2026-12")))
            html, asked = board.section(files, "2029-12-31")
            self.assertEqual(asked, [])                                  # its own registered verdict is still missing
            self.assertIn("등록한 판정이 남아 제안하지 않는 계좌: 8종목 이하와 현금", html)
            with mock.patch.dict(board.PASSED, {"focus": True}):
                html, asked = board.section(files, "2029-12-31")
            self.assertEqual(len(asked), 1)
            self.assertIn("8종목 이하와 현금 계좌가 승격 기준을 넘었습니다. 돈의 20%", asked[0])
            self.assertNotIn("등록한 판정이 남아", html)
            self.assertEqual(board.section(files, "2029-11-30")[1], [])   # only a December decides
            self.assertEqual(board.section({}, "2029-12-31"), ("", []))

    def test_only_money_the_owner_approved_counts_as_received(self):
        weak = self.ledger(noisy(.02 * .2 / 48 ** .5, 48), "2026-12")    # t 0.2: enough to keep a share, not to get one
        self.assertEqual(board.rows({"copy": weak}, "2030-12-31")[1], {"copy": 0.0})
        with mock.patch.dict(board.APPROVED, {"copy": .1}):
            self.assertEqual(board.rows({"copy": weak}, "2030-12-31")[1], {"copy": .1})
            with tempfile.TemporaryDirectory() as t:
                f = Path(t) / "copy.jsonl"
                f.write_text("\n".join(json.dumps(z) for z in weak))
                self.assertEqual(board.section({"copy": f}, "2030-12-31")[1], [])                      # nothing to change
                f.write_text("\n".join(json.dumps(z) for z in self.ledger(noisy(-.01, 48), "2026-12")))
                asked = board.section({"copy": f}, "2030-12-31")[1]
        self.assertEqual(len(asked), 1)
        self.assertIn("지금 10%인 비중을 0%로", asked[0])

    def test_a_past_proposal_is_not_an_approval(self):
        """The same ledger met the bar one December and only the lower one the next: without approval it gets nothing."""
        path = np.r_[noisy(.02, 36), np.full(12, -.055)]
        lines = self.ledger(path, "2026-12")
        r = board.record(path)
        self.assertTrue(0 < r["t"] < board.ENTER)
        self.assertEqual([board.rows({"copy": lines}, f"{y}-12-31")[1]["copy"] for y in (2029, 2030)], [.2, 0.0])

    def test_an_account_without_its_verdict_takes_no_room_under_the_cap(self):
        x = self.ledger(noisy(.02, 36), "2026-12")
        with mock.patch.object(board, "verdict", lambda lines: "running"):
            _, s, waiting = board.rows({"active": x, "copy": x, "ai": x}, "2029-12-31")
        self.assertEqual(({k: round(v, 12) for k, v in s.items()}, waiting), ({"active": .15, "copy": .15, "ai": 0.0}, ["ai"]))
        with mock.patch.object(board, "verdict", lambda lines: "pass"):
            s = board.rows({"active": x, "copy": x, "ai": x}, "2029-12-31")[1]
        self.assertEqual({round(v, 12) for v in s.values()}, {.1})

    def test_the_report_holds_the_table_and_the_question(self):
        with tempfile.TemporaryDirectory() as t:
            qqq = [x | {"rules": core.RULES, "decision": {"signal": x["session"], "target": {"QQQ": 1.0}}} for x in self.ledger([0.0] * 36, "2026-12")]
            for name, x in (("qqq", qqq), ("copy", [y | {"decision": None} for y in self.ledger(noisy(.02, 36), "2026-12")])):
                (Path(t) / f"{name}.jsonl").write_text("\n".join(json.dumps(y) for y in x))
            self.assertEqual(report.main(["--ledger", f"{t}/qqq.jsonl", "--out", t, "--copy", f"{t}/copy.jsonl"]), 0)
            html = (Path(t) / "월간보고서_2030-01.html").read_text(encoding="utf-8")
        self.assertIn("관찰 계좌 한눈에 보기", html)
        self.assertIn("듀케인 따라 사기 계좌가 승격 기준을 넘었습니다", html.split("결정할 일")[1])
        self.assertIn("목표는 QQQ 100%입니다", html)                      # a proposal changes no target

    def test_the_daily_job_runs_these_checks(self):
        job = (ROOT / ".github" / "workflows" / "core_paper_daily.yml").read_text(encoding="utf-8")
        self.assertIn("python tests/system_smoke.py", job)

    def test_a_month_counts_from_close_to_close(self):
        x = [{"session": d, "equity": a, "qqq_index": q} for d, a, q in (("2027-01-15", 100, 1.0), ("2027-01-29", 110, 1.0), ("2027-02-10", 200, 1.5),
                                                                         ("2027-02-26", 121, 1.05), ("2027-03-01", 300, 1.0))]
        r = board.lead(board.month_ends(x, "2027-02-26"))
        self.assertEqual(len(r), 1)                                       # the opening part of January is no full month
        self.assertAlmostEqual(r.iloc[0], .05)

    def test_a_missing_month_is_refused(self):
        x = self.ledger([0.0] * 5)
        with self.assertRaises(ValueError):
            board.month_ends(x[:2] + x[3:], "2029-12-31")


if __name__ == "__main__":
    unittest.main(verbosity=1)
