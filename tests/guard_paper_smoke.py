"""Offline checks of the watched Paper account that leaves QQQ in a warning. Run: python tests/guard_paper_smoke.py"""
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
import guard_history as history  # noqa: E402
import monthly_report as report  # noqa: E402
import paper_core as core  # noqa: E402
import paper_guard as guard  # noqa: E402
from copy_paper_smoke import FakeMarket, T, at, by_day, table  # noqa: E402  (it also sets a weekday calendar)

LONG = pd.bdate_range("2024-01-01", "2027-06-30")
MONTHS = pd.period_range("2022-01", "2027-06", freq="M")
WORSE = pd.Series(np.linspace(3.0, 6.0, len(MONTHS)), MONTHS)      # always higher than a year ago
CALM = pd.Series(4.0, MONTHS)
# a fall in February, a bounce in April that stays below the ten-month average, and a new high in June
PATH = {"2026-02-10": 0.7, "2026-04-14": 1.1, "2026-06-09": 1.6}
BOUGHT = ["2026-01-06", "2026-03-02", "2026-05-01", "2026-07-01"]


def funds(**moves):
    return {t: table(moves.get(t), days=LONG) for t in guard.NEEDED}


def run(tables, now, lines=(), jobless=WORSE, start="2026-01-05", upto=None):
    lines = list(lines)
    return lines + list(guard.advance(lines, FakeMarket(tables, upto), lambda: jobless, now, None if lines else T(start)))


class Account(unittest.TestCase):
    def test_trades_only_when_the_state_changes_and_at_the_next_close(self):
        n = by_day(run(funds(QQQ=PATH), at("2026-07-10")))
        self.assertEqual([d for d, x in n.items() if x.get("traded")], BOUGHT)
        self.assertEqual({d: x["decision"]["to"] for d, x in n.items() if x["decision"]},
                         {"2026-01-05": "normal", "2026-02-27": "warning", "2026-04-30": "early", "2026-06-30": "normal"})
        for d, state in zip(BOUGHT, ("normal", "warning", "early", "normal")):
            x = n[d]
            self.assertEqual(set(x["holdings"]), set(guard.WEIGHTS[state]))
            for t, w in guard.WEIGHTS[state].items():
                self.assertAlmostEqual(x["holdings"][t] / x["equity"], w)
        self.assertEqual([d for d, x in n.items() if "check" in x][1:], [d for d, x in n.items() if x["month_end"]])

    def test_the_orders_are_exact(self):
        n = by_day(run(funds(QQQ=PATH, GLD={"2026-03-02": 1.05}), at("2026-03-03")))
        first, sold = n["2026-01-06"], n["2026-03-02"]
        self.assertEqual(first["orders"], [{"ticker": "QQQ", "side": "buy", "shares": 997.5, "price": 100.0, "dollars": 99_750.0}])
        before = 99_750 * 0.7
        cost = 0.0025 * before                                      # half sold and half bought: the whole account is traded once
        self.assertAlmostEqual(sold["cost"], cost)
        self.assertAlmostEqual(sold["equity"], before - cost)
        self.assertEqual([(o["ticker"], o["side"]) for o in sold["orders"]], [("QQQ", "sell"), ("BIL", "buy"), ("GLD", "buy")])
        qqq, bil, gld = sold["orders"]
        self.assertAlmostEqual(qqq["shares"], (before - (before - cost) / 2) / 70)
        self.assertAlmostEqual(bil["shares"], (before - cost) / 4 / 100)
        self.assertAlmostEqual(gld["shares"], (before - cost) / 4 / 105)
        self.assertAlmostEqual(qqq["dollars"] - bil["dollars"] - gld["dollars"], cost)

    def test_no_warning_without_rising_unemployment(self):
        self.assertEqual([d for d, x in by_day(run(funds(QQQ=PATH), at("2026-07-10"), jobless=CALM)).items() if x.get("traded")], ["2026-01-06"])

    def test_a_month_end_knows_only_the_figures_of_earlier_months(self):
        jump = CALM.copy()
        jump["2026-02":] = 5.0                                      # the February figure comes out in March
        n = by_day(run(funds(QQQ=PATH), at("2026-07-10"), jobless=jump))
        self.assertEqual((n["2026-02-27"]["state"], n["2026-02-27"]["check"]["jobless_month"]), ("normal", "2026-01"))
        self.assertEqual((n["2026-03-31"]["state"], n["2026-03-31"]["check"]["jobless"]), ("warning", 5.0))
        gap = WORSE.copy()
        gap["2026-01"] = np.nan                                      # never published: the last comparison stays
        self.assertEqual(by_day(run(funds(QQQ=PATH), at("2026-03-03"), jobless=gap))["2026-02-27"]["state"], "warning")

    def test_equals_the_registered_rule_and_the_history_calculation(self):
        rng = np.random.default_rng(4)
        r = pd.DataFrame(rng.normal(0.0, 0.015, (len(LONG), 3)), LONG, ["one", "cash", "gold"])
        jobless = pd.Series(4 + rng.normal(0, 0.3, len(MONTHS)).cumsum() / 3, MONTHS)
        tables = {t: table((1 + r[k]).to_dict(), days=LONG) for t, k in (("QQQ", "one"), ("BIL", "cash"), ("GLD", "gold"))}
        paper = run(tables, at("2027-06-30"), jobless=jobless, start="2025-01-31")
        q = tables["QQQ"]["Adj Close"]
        share = exposure_v2.ladder(q.groupby(q.index.to_period("M")).last(), jobless, 1).clip(upper=1.0)
        ends = {x["session"][:7]: guard.WEIGHTS[x["state"]]["QQQ"] for x in paper if x["month_end"]}
        self.assertEqual(ends, {str(k): v for k, v in share["2025-01":"2027-06"].items() if str(k) in ends})
        self.assertGreaterEqual(len(set(ends.values())), 3)
        value = pd.Series({T(x["session"]): x["equity"] for x in paper})
        begin = next(T(x["session"]) for x in paper if "orders" in x and x["state"] == "normal")
        test, trades = history.account(r[begin:], share)
        self.assertEqual([f"{t[0]:%Y-%m-%d}" for t in trades], [x["session"] for x in paper if "orders" in x and T(x["session"]) > begin])
        np.testing.assert_allclose(value[begin:].iloc[1:] / value[begin], test.iloc[1:] / (1 - guard.RULES["cost"]), rtol=1e-12)      # both paid to buy

    def test_catching_up_equals_daily_runs_and_never_looks_ahead(self):
        moves, lines = PATH | {f"{d:%Y-%m-%d}": 1 + 0.01 * (-1) ** i for i, d in enumerate(LONG[::3]) if f"{d:%Y-%m-%d}" not in PATH}, []
        tables = funds(QQQ=moves, GLD={"2026-04-20": 0.95})
        for d in pd.bdate_range("2026-01-05", "2026-07-08"):
            day, known = f"{d:%Y-%m-%d}", WORSE[WORSE.index < d.to_period("M")]
            lines = run(tables, at(day), lines, upto=day, jobless=known)
        once = run(tables, at("2026-07-08"))
        self.assertEqual([(x["session"], x["state"]) for x in once], [(x["session"], x["state"]) for x in lines])
        for a, b in zip(lines, once):
            self.assertAlmostEqual(a["equity"], b["equity"], places=6)
        self.assertEqual(run(tables, at("2026-07-09", "12:00"), once), once)

    def test_missing_data_wait_and_then_block(self):
        for t in guard.NEEDED:
            tables = funds()
            tables[t] = tables[t].loc[:"2026-01-13"]
            lines = run(tables, at("2026-01-15"))
            self.assertEqual(lines[-1]["session"], "2026-01-13")
            with self.assertRaisesRegex(core.Blocked, t):
                run(tables, at("2026-01-16", "05:30"), lines)
        lines, old = run(funds(), at("2026-01-29")), WORSE[:"2025-09"]
        self.assertEqual(run(funds(), at("2026-01-30"), lines, jobless=old), lines)                       # the month-end waits
        with self.assertRaisesRegex(core.Blocked, "too old"):
            run(funds(), at("2026-02-02", "18:10"), lines, jobless=old)

        def down():
            raise RuntimeError("no answer")
        self.assertEqual(list(guard.advance(lines, FakeMarket(funds()), down, at("2026-01-30"))), [])
        with self.assertRaisesRegex(core.Blocked, "cannot be read: RuntimeError"):
            list(guard.advance(lines, FakeMarket(funds()), down, at("2026-02-02", "18:10")))

    def test_a_late_dividend_is_credited_once(self):
        lines = run(funds(), at("2026-01-20"))
        late = funds(QQQ={"2026-01-14": 1.01})
        n = run(late, at("2026-01-22"), lines)
        self.assertAlmostEqual(n[-1]["equity"], 99_750 * 1.01)
        self.assertAlmostEqual(n[-1]["qqq_index"], 1.01)
        self.assertEqual(sum("revised" in x for x in n), 1)


class Result(unittest.TestCase):
    def test_each_stay_is_compared_with_qqq(self):
        s = guard.standing(run(funds(QQQ=PATH, GLD={"2026-03-10": 1.2}), at("2026-07-10")))
        self.assertEqual([(x["session"], x["state"]) for x in s["trades"]], list(zip(BOUGHT, ("normal", "warning", "early", "normal"))))
        warning = s["trades"][1]
        self.assertAlmostEqual(warning["qqq"], 0.1)
        self.assertGreater(warning["account"], 0.09)
        self.assertLess(warning["account"], 0.1)
        self.assertAlmostEqual(s["qqq"]["mdd"], -0.3)

    def test_the_history_file_is_in_step_with_the_rule(self):
        import json
        h = json.loads((ROOT / "research" / "qqq_core" / "results" / "guard_history.json").read_text(encoding="utf-8"))
        self.assertEqual({t["qqq_to"] for t in h["trades"]}, {w["QQQ"] for w in guard.WEIGHTS.values()})
        self.assertEqual([t["qqq_from"] for t in h["trades"][1:]], [t["qqq_to"] for t in h["trades"][:-1]])
        self.assertNotIn("price", json.dumps(h))


class Command(unittest.TestCase):
    def test_saves_each_session_and_keeps_values_out_of_the_log(self):
        ledger, out = Path(tempfile.mkdtemp()) / "guard.jsonl", io.StringIO()
        for now, count in ((at("2026-02-26"), 1), (at("2026-03-03"), 4)):
            with mock.patch.object(guard.copy, "Market", lambda start: FakeMarket(funds(QQQ=PATH))), mock.patch.object(guard, "datetime") as clock, \
                    mock.patch.object(guard, "Jobless", lambda: lambda: WORSE), contextlib.redirect_stdout(out):
                clock.now.return_value = now.to_pydatetime()
                self.assertEqual(guard.main(["run", "--ledger", str(ledger)]), 0)
            self.assertEqual(len(core.load(ledger, guard.RULES)), count)
        self.assertIn("new_sessions=3 last=2026-03-03 sessions=4 trades=2", out.getvalue())
        self.assertNotRegex(out.getvalue(), r"\d{5}|\d\.\d")
        with self.assertRaises(core.Blocked):
            core.load(ledger)                                                                              # not the QQQ account's ledger


class Report(unittest.TestCase):
    def test_says_what_to_do_next_and_what_was_traded(self):
        lines = run(funds(QQQ=PATH), at("2026-04-02"))
        html = report.guarded(lines, "2026-02-27")
        for text in ("판정은 경보입니다", "다음 거래일 종가에 QQQ 50%, BIL 25%, GLD 25%로 바꿉니다", "2026-01 실업률", "목표 비중에는 넣지 않았습니다"):
            self.assertIn(text, html)
        self.assertNotIn("2026-03-02", html)
        html = report.guarded(lines, "2026-03-31")
        for text in ("사고팔 것은 없습니다. 지금 비중은 QQQ 50%, BIL 25%, GLD 25%", "<td>2026-03-02</td><td>매도</td><td>QQQ</td><td>500.00</td><td>70.00</td>",
                     "<td>매수</td><td>GLD</td>"):
            self.assertIn(text, html)
        self.assertIn("늦어", report.guarded(lines, "2026-04-30"))
        self.assertEqual(report.guarded([], "2026-01-30"), "")


class Workflow(unittest.TestCase):
    TEXT = (ROOT / ".github" / "workflows" / "core_paper_daily.yml").read_text(encoding="utf-8")

    def test_a_failure_leaves_the_other_accounts_and_the_report_alone(self):
        steps = {re.match(r"(.*)", s)[1]: s for s in self.TEXT.split("      - name: ")[1:]}
        names, mine, last = list(steps), "Record the watched account that leaves QQQ in a warning", "Fail if a watched account failed"
        self.assertIn("continue-on-error: true", steps[mine])
        self.assertLess(names.index("Save the ledger"), names.index(mine))
        self.assertLess(names.index(mine), names.index("Store the monthly report as a Google document"))
        self.assertIn("steps.guard.outcome == 'failure'", steps[last])
        self.assertIn('--guard "$GUARD_LEDGER"', steps["Store the monthly report as a Google document"])
        self.assertIn("python tests/guard_paper_smoke.py", steps["Check the engine on synthetic prices"])

    def test_it_writes_only_its_own_files(self):
        self.assertEqual(sorted(set(re.findall(r'rclone copyto "\$GUARD_LEDGER" "([^"]*)"', self.TEXT))),
                         ["$CORE/guard.jsonl", "$CORE/history/guard_$(date -u +%Y-%m).jsonl"])


if __name__ == "__main__":
    unittest.main()
