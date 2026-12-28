"""Offline checks of the watched Paper account of QLD, gold and trend-following. Run: python tests/mix_paper_smoke.py"""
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
import monthly_report as report  # noqa: E402
import paper_core as core  # noqa: E402
import paper_mix as mix  # noqa: E402
import stack_v1  # noqa: E402
from copy_paper_smoke import DAYS, FakeMarket, T, at, by_day, table  # noqa: E402  (it also sets a weekday calendar)

LONG = pd.bdate_range("2025-12-01", "2027-06-30")


def funds(days=DAYS, **moves):
    """Tables of the five funds; unnamed ones stand still."""
    return {t: table(moves.get(t), days=days) for t in mix.NEEDED}


def run(tables, now, lines=(), start="2026-01-05", upto=None):
    lines = list(lines)
    return lines + list(mix.advance(lines, FakeMarket(tables, upto), now, None if lines else T(start)))


class Account(unittest.TestCase):
    def test_opens_then_buys_at_the_next_close_and_follows_total_returns(self):
        n = by_day(run(funds(QLD={"2026-01-06": 1.5, "2026-01-07": 1.10}, DBMF={"2026-01-08": 0.96}, SPY={"2026-01-06": 1.02}, QQQ={"2026-01-08": 1.01}),
                       at("2026-01-08")))
        self.assertEqual((n["2026-01-05"]["equity"], n["2026-01-05"]["holdings"], n["2026-01-05"]["rules"]), (100_000.0, {}, mix.RULES))
        first = n["2026-01-06"]
        self.assertEqual((first["traded"], first["cost"], first["signal"]), (100_000.0, 250.0, "2026-01-05"))
        self.assertEqual(first["holdings"], {"QLD": 49_875.0, "GLD": 24_937.5, "DBMF": 24_937.5})        # that day's jump is not earned
        last = n["2026-01-08"]
        self.assertAlmostEqual(last["equity"], 99_750 * (0.5 * 1.10 + 0.25 + 0.25 * 0.96))
        self.assertAlmostEqual(last["spy_index"], 1.02)
        self.assertAlmostEqual(last["qqq_index"], 1.01)

    def test_weights_are_set_again_only_at_the_first_close_of_a_quarter(self):
        n = by_day(run(funds(QLD={"2026-01-20": 1.4}), at("2026-04-02")))
        self.assertEqual([d for d, x in n.items() if x["decision"]], ["2026-01-05", "2026-03-31"])
        self.assertEqual([d for d, x in n.items() if x.get("traded")], ["2026-01-06", "2026-04-01"])
        self.assertEqual([d for d, x in n.items() if x["month_end"]], ["2026-01-30", "2026-02-27", "2026-03-31"])
        old, new = n["2026-03-31"], n["2026-04-01"]
        traded = sum(abs(w * old["equity"] - old["holdings"][t]) for t, w in mix.RULES["weights"].items())
        self.assertAlmostEqual(new["traded"], traded)
        self.assertAlmostEqual(new["equity"], old["equity"] - 0.0025 * traded)
        for t, w in mix.RULES["weights"].items():
            self.assertAlmostEqual(new["holdings"][t] / new["equity"], w)

    def test_equals_the_calculation_of_the_registered_test(self):
        r = pd.DataFrame(np.random.default_rng(1).normal(0.0005, 0.02, (len(LONG), 3)), LONG, ["two", "gold", "trend"])
        t = {f: table((1 + r[k]).to_dict(), days=LONG) for f, k in (("QLD", "two"), ("GLD", "gold"), ("DBMF", "trend"))}
        paper = run({**funds(LONG), **t}, at("2027-06-30"))
        value = pd.Series({T(x["session"]): x["equity"] for x in paper})
        bought = T(paper[1]["session"])
        test = stack_v1.account(r[r.index > bought], stack_v1.MIX)
        self.assertEqual((len(value[bought:]), mix.standing(paper)["resets"]), (len(test), 5))
        np.testing.assert_allclose(value[bought:] / value[bought], test.to_numpy(), rtol=1e-12)

    def test_catching_up_equals_daily_runs_and_never_looks_ahead(self):
        moves = {f"{d:%Y-%m-%d}": 1 + 0.01 * (-1) ** i for i, d in enumerate(DAYS)}
        tables, lines = funds(QLD=moves, SPY=moves, GLD={"2026-02-05": 0.97}), []
        for d in pd.bdate_range("2026-01-05", "2026-04-08"):
            lines = run(tables, at(f"{d:%Y-%m-%d}"), lines, upto=f"{d:%Y-%m-%d}")
        once = run(tables, at("2026-04-08"))
        self.assertEqual([x["session"] for x in once], [x["session"] for x in lines])
        for a, b in zip(lines, once):
            for k in ("equity", "spy_index", "qqq_index"):
                self.assertAlmostEqual(a[k], b[k], places=6)
        self.assertEqual(run(tables, at("2026-04-09", "12:00"), once), once)                               # an unfinished session

    def test_a_missing_price_waits_and_then_blocks(self):
        for t in mix.NEEDED:
            tables = funds()
            tables[t] = tables[t].loc[:"2026-01-13"]
            lines = run(tables, at("2026-01-15"))
            self.assertEqual(lines[-1]["session"], "2026-01-13")
            with self.assertRaisesRegex(core.Blocked, t):
                run(tables, at("2026-01-16", "05:30"), lines)

    def test_a_late_dividend_is_credited_once_and_reaches_both_indexes(self):
        lines = run(funds(QLD={"2026-01-20": 1.1}), at("2026-01-20"))
        late = {"2026-01-14": 1.01}
        n = run(funds(QLD={"2026-01-20": 1.1}, DBMF=late, SPY=late, QQQ=late), at("2026-01-22"), lines)
        self.assertAlmostEqual(n[-1]["equity"], lines[-1]["equity"] + 24_937.5 * 0.01)
        self.assertAlmostEqual(n[-1]["spy_index"], 1.01)
        self.assertAlmostEqual(n[-1]["qqq_index"], 1.01)
        self.assertEqual(sum("revised" in x for x in n), 1)
        self.assertAlmostEqual(run(funds(QLD={"2026-01-20": 1.1}, DBMF=late, SPY=late, QQQ=late), at("2026-01-23"), n)[-1]["spy_index"], 1.01)

    def test_a_halved_price_waits_for_the_split_and_a_real_crash_is_recorded(self):
        tables = funds()
        tables["QLD"].loc["2026-01-14":, ["Close", "Adj Close"]] /= 2                                      # split day, split not entered yet
        lines = run(tables, at("2026-01-14"))
        self.assertEqual(lines[-1]["session"], "2026-01-13")
        done = funds() | {"QLD": table(splits={"2026-01-14": 2.0})}
        self.assertAlmostEqual(run(done, at("2026-01-15", "05:00"), lines)[-1]["equity"], lines[-1]["equity"])
        real = run(tables, at("2026-01-16", "05:30"), lines)                                               # still there after 36 hours
        self.assertAlmostEqual(real[-1]["equity"], 99_750 * 0.75)
        with self.assertRaisesRegex(core.Blocked, "too large"):                                            # and then Yahoo enters a split after all
            run(done, at("2026-01-20"), real)


class Goal(unittest.TestCase):
    def test_measured_after_a_year(self):
        self.assertNotIn("meets", mix.standing(run(funds(), at("2026-04-02"))))
        self.assertNotIn("meets", mix.standing(run(funds(LONG), at("2027-01-05"))))                          # 365 days are just short of a year
        up, down, now = {"2026-06-01": 1.3}, {"2026-08-03": 0.8, "2026-09-01": 1.25}, at("2027-01-06")
        s = mix.standing(run(funds(LONG, QLD=up, SPY={"2026-06-01": 1.09}), now))
        yearly = lambda grown: grown ** (365.25 / 366) - 1  # noqa: E731
        self.assertAlmostEqual(s["times_spy"], yearly(0.9975 * 1.15 * (1 - 0.0025 * 0.15 / 1.15)) / yearly(1.09))
        self.assertEqual(s["meets"], {"return": True, "drawdown": True})
        s = mix.standing(run(funds(LONG, QLD=up | down, SPY={"2026-06-01": 1.12}), now))
        self.assertAlmostEqual(s["deeper_than_spy"], 0.1, places=2)
        self.assertEqual(s["meets"], {"return": False, "drawdown": False})
        s = mix.standing(run(funds(LONG, SPY={"2026-06-01": 0.9}), now))                                   # SPY lost: the account must not
        self.assertEqual((s["times_spy"], s["meets"]), (None, {"return": False, "drawdown": True}))


    def test_each_deep_fall_is_shown_beside_spys(self):
        qld = {"2026-02-02": 0.6, "2026-02-10": 2.0, "2026-06-01": 0.9, "2026-08-03": 0.5}
        lines = run(funds(LONG, QLD=qld, SPY={"2026-02-02": 0.9, "2026-02-03": 1.2, "2026-02-04": 0.95, "2026-08-03": 0.92}), at("2026-09-01"))
        first, second = mix.falls(lines)
        self.assertEqual([(x["high"], x["low"], x["regained"]) for x in (first, second)],
                         [("2026-01-05", "2026-02-02", True), ("2026-03-31", "2026-08-03", False)])                 # from the value before the trading cost
        self.assertAlmostEqual(first["account"], 0.9975 * 0.8 - 1)
        self.assertAlmostEqual(first["spy"], -0.1)
        self.assertLess(second["account"], -0.27)
        self.assertAlmostEqual(second["spy"], -0.08)


class Command(unittest.TestCase):
    def test_saves_each_session_and_keeps_values_out_of_the_log(self):
        ledger, out = Path(tempfile.mkdtemp()) / "qld_gold_trend.jsonl", io.StringIO()
        gap = funds()
        gap["DBMF"] = gap["DBMF"].loc[:"2026-01-13"]
        for tables, now, code, last, count in ((funds(), at("2026-01-08"), 0, "2026-01-08", 1), (gap, at("2026-01-20"), 2, "2026-01-13", 4)):
            with mock.patch.object(mix.copy, "Market", lambda start: FakeMarket(tables)), mock.patch.object(mix, "datetime") as clock, \
                    contextlib.redirect_stdout(out):
                clock.now.return_value = now.to_pydatetime()
                self.assertEqual(mix.main(["run", "--ledger", str(ledger)]), code)
            kept = core.load(ledger, mix.RULES)
            self.assertEqual((kept[-1]["session"], len(kept)), (last, count))
        self.assertIn("new_sessions=1 last=2026-01-08 sessions=1", out.getvalue())
        self.assertNotRegex(out.getvalue(), r"\d{5}|\d\.\d")
        self.assertTrue(all("recorded_at_utc" in x and "code_sha" in x for x in kept))
        with self.assertRaises(core.Blocked):
            core.load(ledger)                                                                              # not the QQQ account's ledger


class Report(unittest.TestCase):
    def test_shown_against_spy_and_as_watched_only(self):
        lines = run(funds(QLD={"2026-01-20": 1.2}, SPY={"2026-02-03": 1.05}), at("2026-03-03"))
        html = report.mixed(lines, "2026-02-27")
        for text in ("관찰", "SPY (배당 포함)", "QQQ (배당 포함)", "+9.7%", "+5.0%", "QLD 55%, GLD 23%, DBMF 23%", "1년이 지나면", "목표 비중에는 넣지 않았습니다"):
            self.assertIn(text, html)
        self.assertIn("늦어", report.mixed(lines, "2026-03-31"))
        self.assertIn("다음 거래일 종가에 담습니다", report.mixed(lines[:1], "2026-01-05"))
        self.assertEqual(report.mixed([], "2026-01-30"), "")

    def test_the_goal_is_named_after_a_year(self):
        year = lambda **moves: report.mixed(run(funds(LONG, **moves), at("2027-03-01")), "2027-02-26")  # noqa: E731
        good = year(QLD={"2026-06-01": 1.3}, SPY={"2026-06-01": 1.05})
        self.assertRegex(good, r"SPY의 \d\.\d\d배로 이뤘습니다\. 최대 낙폭은 SPY보다 0\.\d%p 깊어 이뤘습니다")
        bad = year(QLD={"2026-06-01": 0.7}, SPY={"2026-06-01": 0.95})
        self.assertRegex(bad, r"SPY가 손실이라 배수로 재지 않고 못 미쳤습니다\. 최대 낙폭은 SPY보다 1\d\.\d%p 깊어 못 지켰습니다")

    def test_an_unreadable_ledger_leaves_the_qqq_report_alone(self):
        folder = Path(tempfile.mkdtemp())
        decision = {"signal": "2026-01-30", "target": {"QQQ": 1.0}}
        lines = [{"session": f"{d:%Y-%m-%d}", "month_end": True, "equity": 100_000.0, "qqq_index": 1.0, "decision": decision if i == 0 else None}
                 for i, d in enumerate(pd.bdate_range("2026-01-30", "2026-02-03"))]
        (folder / "mix.jsonl").write_text('{"session": "2026-01-30"}\n', encoding="utf-8")
        with mock.patch.object(core, "load", lambda path: lines), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(report.main(["--ledger", "x", "--out", str(folder), "--mix", str(folder / "mix.jsonl")]), 0)
        html = next(folder.glob("*.html")).read_text(encoding="utf-8")
        self.assertIn("목표 비중", html)
        self.assertIn("관찰 계좌의 기록을 읽지 못했습니다", html)


class Workflow(unittest.TestCase):
    TEXT = (ROOT / ".github" / "workflows" / "core_paper_daily.yml").read_text(encoding="utf-8")

    def test_a_failure_leaves_the_other_accounts_and_the_report_alone(self):
        steps = {re.match(r"(.*)", s)[1]: s for s in self.TEXT.split("      - name: ")[1:]}
        names, mine, last = list(steps), "Record the watched account of QLD, gold and trend-following", "Fail if a watched account failed"
        self.assertIn("continue-on-error: true", steps[mine])
        self.assertLess(names.index("Save the ledger"), names.index(mine))
        self.assertLess(names.index(mine), names.index("Store the monthly report as a Google document"))
        self.assertEqual(names[-1], last)
        self.assertIn("steps.mix.outcome == 'failure'", steps[last])
        self.assertIn('--mix "$MIX_LEDGER"', steps["Store the monthly report as a Google document"])

    def test_it_writes_only_its_own_files(self):
        self.assertEqual(sorted(set(re.findall(r'rclone copyto "\$MIX_LEDGER" "([^"]*)"', self.TEXT))),
                         ["$CORE/history/qld_gold_trend_$(date -u +%Y-%m).jsonl", "$CORE/qld_gold_trend.jsonl"])


if __name__ == "__main__":
    unittest.main()
