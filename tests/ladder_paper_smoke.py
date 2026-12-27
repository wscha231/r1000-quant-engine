"""Offline checks of the watched Paper account that holds more or less of the market by its state. Run: python tests/ladder_paper_smoke.py"""
import contextlib
import io
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "research" / "qqq_core")]
import exposure_v2  # noqa: E402
import monthly_report as report  # noqa: E402
import paper_core as core  # noqa: E402
import paper_guard as guard  # noqa: E402
import paper_ladder as ladder  # noqa: E402
import scoreboard  # noqa: E402
from copy_paper_smoke import FakeMarket, T, at, by_day, table  # noqa: E402  (it also sets a weekday calendar)
from guard_paper_smoke import CALM, LONG, MONTHS, PATH, WORSE  # noqa: E402



def funds(**moves):
    return {t: table(moves.get(t), days=LONG) for t in ladder.NEEDED}


def run(tables, now, lines=(), jobless=WORSE, start="2026-01-05", upto=None):
    lines = list(lines)
    return lines + list(guard.advance(lines, FakeMarket(tables, upto), lambda: jobless, now, None if lines else T(start), ladder.PLAN))


class Account(unittest.TestCase):
    def test_holds_the_registered_steps(self):
        for step, name in ladder.PLAN.states.items():
            want = dict(zip(("QQQ", "QLD", "BIL"), exposure_v2.weights(step)))
            self.assertEqual(ladder.WEIGHTS[name], {t: w for t, w in want.items() if w})
            self.assertAlmostEqual(sum(w * {"QQQ": 1, "QLD": 2, "BIL": 0}[t] for t, w in ladder.WEIGHTS[name].items()), step)

    def test_moves_with_the_state_at_the_next_close(self):
        n = by_day(run(funds(QQQ=PATH), at("2026-07-10")))
        self.assertEqual({d: (x["decision"]["from"], x["decision"]["to"]) for d, x in n.items() if x["decision"]},
                         {"2026-01-05": (None, "up"), "2026-01-30": ("up", "up"), "2026-02-27": ("up", "warning"), "2026-03-31": ("warning", "warning"),
                          "2026-04-30": ("warning", "early"), "2026-05-29": ("early", "early"), "2026-06-30": ("early", "up")})
        for d, state in (("2026-01-06", "up"), ("2026-03-02", "warning"), ("2026-05-01", "early"), ("2026-07-01", "up")):
            self.assertEqual({t: round(v / n[d]["equity"], 12) for t, v in n[d]["holdings"].items()}, ladder.WEIGHTS[state])
        self.assertEqual({x["state"] for x in run(funds(QQQ=PATH), at("2026-04-02"), jobless=CALM) if x["session"] > "2026-02-27"}, {"normal"})

    def test_restores_the_weights_after_every_month_end(self):
        n = by_day(run(funds(QLD={"2026-01-12": 1.2}), at("2026-02-03")))
        before, after = n["2026-01-30"], n["2026-02-02"]
        self.assertGreater(before["holdings"]["QLD"] / before["equity"], 0.28)
        self.assertAlmostEqual(after["holdings"]["QLD"] / after["equity"], 0.25)
        self.assertEqual([(o["ticker"], o["side"]) for o in after["orders"]], [("QLD", "sell"), ("QQQ", "buy")])
        self.assertAlmostEqual(before["equity"] - after["equity"], after["cost"])
        self.assertAlmostEqual(after["cost"], after["traded"] * 0.0025)
        quiet = by_day(run(funds(), at("2026-02-03")))["2026-02-02"]
        self.assertAlmostEqual(quiet["traded"], 0.0)                                         # nothing moved: nothing to restore
        self.assertEqual(quiet["orders"], [])

    def test_equals_the_registered_calculation(self):
        rng = np.random.default_rng(4)
        one = rng.normal(0.0002, 0.015, len(LONG))
        r = pd.DataFrame({"one": one, "two": 2 * one - 0.0001, "cash": 0.0001}, LONG)
        jobless = pd.Series(4 + rng.normal(0, 0.3, len(MONTHS)).cumsum() / 3, MONTHS)
        tables = {t: table((1 + r[k]).to_dict(), days=LONG) for t, k in (("QQQ", "one"), ("QLD", "two"), ("BIL", "cash"))}
        q = tables["QQQ"]["Adj Close"]
        for jobs in (jobless, CALM):
            paper = run(tables, at("2027-06-30"), jobless=jobs, start="2025-01-31")
            e = exposure_v2.ladder(q.groupby(q.index.to_period("M")).last(), jobs, 1)
            back = {v: k for k, v in ladder.PLAN.states.items()}
            ends = {x["session"][:7]: back[x["state"]] for x in paper if x["month_end"]}
            self.assertEqual(ends, {str(k): v for k, v in e.items() if str(k) in ends})
            self.assertGreaterEqual(len(set(ends.values())), 4 if jobs is jobless else 2)
        # without bills both pay the same costs, so the money must be the same
        value = pd.Series({T(x["session"]): x["equity"] for x in paper})["2025-02-03":]
        test = exposure_v2.account(r["2025-01-31":], e, ladder.PLAN.rules["cost"])["2025-02-03":]
        np.testing.assert_allclose(value / value.iloc[0], test / test.iloc[0], rtol=1e-12)

    def test_catching_up_equals_daily_runs(self):
        tables, lines = funds(QQQ=PATH, QLD={"2026-01-20": 1.1, "2026-06-09": 2.0}), []
        for d in pd.bdate_range("2026-01-05", "2026-07-08"):
            lines = run(tables, at(f"{d:%Y-%m-%d}"), lines, upto=f"{d:%Y-%m-%d}", jobless=WORSE[WORSE.index < d.to_period("M")])
        once = run(tables, at("2026-07-08"))
        self.assertEqual([(x["session"], x["state"]) for x in once], [(x["session"], x["state"]) for x in lines])
        for a, b in zip(lines, once):
            self.assertAlmostEqual(a["equity"], b["equity"], places=6)

    def test_a_missing_price_waits_and_then_blocks(self):
        for t in ladder.NEEDED:
            tables = funds()
            tables[t] = tables[t].loc[:"2026-01-13"]
            lines = run(tables, at("2026-01-15"))
            self.assertEqual(lines[-1]["session"], "2026-01-13")
            with self.assertRaisesRegex(core.Blocked, t):
                run(tables, at("2026-01-16", "05:30"), lines)

    def test_a_plan_must_match_its_funds(self):
        with self.assertRaises(ValueError):
            guard.Plan(ladder.PLAN.rules, ladder.PLAN.states, True, ("QQQ", "BIL"))
        with self.assertRaises(ValueError):
            guard.Plan(guard.RULES, ladder.PLAN.states)

    def test_the_warning_account_keeps_its_rules(self):
        """Its ledger is checked against these rules on every run: a change would stop it."""
        self.assertEqual(guard.GUARD.rules, {
            "schema": "guard_paper_v1", "account": "guard", "cash": 100_000.0, "cost": 0.0025,
            "weights": {"normal": {"QQQ": 1.0}, "warning": {"QQQ": 0.5, "BIL": 0.25, "GLD": 0.25}, "early": {"QQQ": 0.75, "BIL": 0.125, "GLD": 0.125}}})
        self.assertFalse(guard.GUARD.monthly)


class Command(unittest.TestCase):
    def test_saves_each_session_and_keeps_values_out_of_the_log(self):
        ledger, out = Path(tempfile.mkdtemp()) / "ladder.jsonl", io.StringIO()
        for now, count in ((at("2026-02-26"), 1), (at("2026-03-03"), 4)):
            with mock.patch.object(guard.copy, "Market", lambda start: FakeMarket(funds(QQQ=PATH))), mock.patch.object(guard, "datetime") as clock, \
                    mock.patch.object(guard, "Jobless", lambda: lambda: WORSE), contextlib.redirect_stdout(out):
                clock.now.return_value = now.to_pydatetime()
                self.assertEqual(ladder.main(["run", "--ledger", str(ledger)]), 0)
            self.assertEqual(len(core.load(ledger, ladder.PLAN.rules)), count)
        self.assertIn("[ladder_paper] new_sessions=3 last=2026-03-03 sessions=4 trades=2", out.getvalue())
        self.assertNotRegex(out.getvalue(), r"\d{5}|\d\.\d")
        with self.assertRaises(core.Blocked):
            core.load(ledger, guard.RULES)                                                    # not the warning account's ledger


class Report(unittest.TestCase):
    def test_says_the_state_and_what_to_do_next(self):
        lines = run(funds(QQQ=PATH), at("2026-07-10"))
        for signal, texts in (("2026-01-30", ("비중 조절 계좌", "판정은 상승입니다", "다음 거래일 종가에 QQQ 75%, QLD 25%로 다시 맞춥니다", "목표 비중에는 넣지 않았습니다")),
                              ("2026-02-27", ("판정은 경고입니다", "다음 거래일 종가에 QQQ 50%, BIL 50%로 바꿉니다")),
                              ("2026-04-30", ("판정은 경고 중 반등입니다", "QQQ 75%, BIL 25%로 바꿉니다", "<td>매도</td><td>QLD</td>"))):
            html = report.laddered(lines, signal)
            for text in texts:
                self.assertIn(text, html)
        self.assertIn("늦어", report.laddered(lines[:-10], "2026-07-31"))
        self.assertEqual(report.laddered([], "2026-01-30"), "")

    def test_is_compared_but_never_promoted(self):
        lines = run(funds(QQQ=PATH), at("2026-07-10"))
        out, shares, _ = scoreboard.rows({"ladder": lines}, "2026-06-30")
        self.assertEqual((out[0][0], shares), ("비중 조절", {}))
        self.assertNotIn("ladder", scoreboard.STOCKS)


class Workflow(unittest.TestCase):
    TEXT = (ROOT / ".github" / "workflows" / "core_paper_daily.yml").read_text(encoding="utf-8")

    def test_a_failure_leaves_the_other_accounts_and_the_report_alone(self):
        steps = {re.match(r"(.*)", s)[1]: s for s in self.TEXT.split("      - name: ")[1:]}
        names, mine = list(steps), "Record the watched account that holds more or less of the market by its state"
        self.assertIn("continue-on-error: true", steps[mine])
        self.assertLess(names.index("Save the ledger"), names.index(mine))
        self.assertLess(names.index(mine), names.index("Store the monthly report as a Google document"))
        self.assertIn("steps.ladder.outcome == 'failure'", steps["Fail if a watched account failed"])
        self.assertIn('--ladder "$LADDER_LEDGER"', steps["Store the monthly report as a Google document"])
        self.assertIn("python tests/ladder_paper_smoke.py", steps["Check the engine on synthetic prices"])

    def test_it_writes_only_its_own_files(self):
        self.assertEqual(sorted(set(re.findall(r'rclone copyto "\$LADDER_LEDGER" "([^"]*)"', self.TEXT))),
                         ["$CORE/history/ladder_$(date -u +%Y-%m).jsonl", "$CORE/ladder.jsonl"])


if __name__ == "__main__":
    unittest.main()
