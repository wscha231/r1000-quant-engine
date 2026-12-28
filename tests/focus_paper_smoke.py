"""Offline checks of the watched account of at most eight stocks and bills. Run: python tests/focus_paper_smoke.py"""
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "qqq_core"))
import focus  # noqa: E402
import monthly_report as report  # noqa: E402
import paper_core as core  # noqa: E402
import paper_focus as paper  # noqa: E402

T = pd.Timestamp


def weekdays(start, end):
    d = pd.bdate_range(start, end)
    return pd.Series([x.tz_localize("America/New_York") + pd.Timedelta("16h") for x in d], index=d)


core.CALENDAR = weekdays
DAYS = pd.bdate_range("2026-11-02", "2027-04-30")
FEE = 0.0025


def at(day, hour="18:10"):
    return pd.Timestamp(f"{day} {hour}", tz="America/New_York")


def candidates(low):
    """The names a test cares about and enough others, which no opinion likes."""
    return low | {f"Z{i}": 0.1 for i in range(paper.CANDIDATES - len(low))}


def store(folder, day, low, when, **change):
    p = Path(folder) / f"focus_{day}.json"
    p.write_text(json.dumps({"schema": "focus_list_v1", "signal": day, "lowest": candidates(low)} | change))
    os.utime(p, (at(*when).timestamp(),) * 2)


class FakeMarket(paper.copy.Market):
    def __init__(self, moves=None, gone=None, upto=None, days=DAYS):
        super().__init__(days[0])
        self.days, self.moves, self.gone, self.upto = days, moves or {}, gone or {}, T(upto) if upto else days[-1]

    def fetch(self, ticker):
        r = pd.Series(1.0, self.days)
        for d, v in self.moves.get(ticker, {}).items():
            r[T(d)] = v
        x = pd.DataFrame({"Close": 100 * r.cumprod(), "Adj Close": 100 * r.cumprod(), "Stock Splits": 0.0}).loc[:self.upto]
        return x.drop([T(d) for d in self.gone.get(ticker, []) if T(d) in x.index])


class Account(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        store(self.tmp.name, "2026-12-31", {"A": 0.95, "B": 0.9, "C": 0.8, "D": 0.79}, ("2026-12-31", "18:00"))

    def run_to(self, now, lines=(), **market):
        lines = list(lines)
        return lines + list(paper.advance(lines, FakeMarket(**market), paper.lists(Path(self.tmp.name)), now))

    def test_opens_before_the_first_list_and_buys_at_the_next_close(self):
        moves = {"A": {"2027-01-01": 1.4, "2027-01-04": 1.2}, "BIL": {"2027-01-04": 1.01}}
        n = self.run_to(at("2027-01-04"), moves=moves)
        self.assertEqual([x["session"] for x in n], ["2026-12-31", "2027-01-01", "2027-01-04"])         # weekday calendar: New Year's Day counts
        self.assertEqual((n[0]["equity"], n[0]["holdings"]), (100_000.0, {}))
        buy = n[1]
        self.assertEqual((buy["bought"], buy["sold"], buy["passed"]), (["A", "B", "C"], [], 3))          # .79 is not enough
        for t in "ABC":
            self.assertAlmostEqual(buy["holdings"][t], 12_500)                                          # a move before the purchase earns nothing
        self.assertAlmostEqual(buy["cost"], 37_500 * FEE)
        self.assertAlmostEqual(buy["holdings"]["BIL"], 62_500 - 37_500 * FEE)                            # bills are bought without a cost
        self.assertAlmostEqual(n[2]["equity"], 25_000 + 12_500 * 1.2 + 1.01 * buy["holdings"]["BIL"])
        self.assertEqual(n[2]["traded"], 0.0)

    def test_a_name_stays_until_an_opinion_falls_and_winners_are_not_cut(self):
        store(self.tmp.name, "2027-01-29", {"A": 0.5, "B": 0.49, "D": 0.85, "E": 0.79}, ("2027-01-30", "09:00"))      # C is no candidate any more
        n = {x["session"]: x for x in self.run_to(at("2027-02-02"), moves={"A": {"2027-01-13": 1.4, "2027-01-14": 1.4}})}
        was, now = n["2027-01-29"], n["2027-02-01"]
        self.assertEqual((now["sold"], now["bought"], now["list"]["signal"]), (["B", "C"], ["D"], "2027-01-29"))
        self.assertEqual(now["holdings"]["A"], was["holdings"]["A"])
        self.assertAlmostEqual(now["holdings"]["D"], was["equity"] / 8)
        self.assertAlmostEqual(now["traded"], 25_000 + was["equity"] / 8)
        self.assertAlmostEqual(now["equity"], was["equity"] - now["cost"])
        self.assertEqual(n["2027-02-02"]["traded"], 0.0)

    def test_it_trades_as_the_registered_account_does(self):
        """Sixteen months of random opinions and returns: the paper account must earn what focus.account earns."""
        rng, months = np.random.default_rng(7), [str(m) for m in pd.period_range("2024-06", "2025-10", freq="M")]
        days = pd.bdate_range("2024-06-03", "2025-11-28")
        stocks = [f"S{i:02d}" for i in range(paper.CANDIDATES)]
        v = rng.beta(3, 1.2, (len(months), len(stocks)))
        R, spare = np.exp(rng.normal(0.01, 0.1, v.shape)) - 1, pd.Series(rng.uniform(0, 0.005, len(months)), months)
        want, facts = focus.account({"months": months, "ids": np.array(stocks), "R": R}, v, months[1], spare)
        moves = {t: {f"{pd.bdate_range(m, periods=10)[-1]:%Y-%m-%d}": 1 + R[k, i] for k, m in enumerate(months) if k} for i, t in enumerate(stocks)}
        moves["BIL"] = {f"{pd.bdate_range(m, periods=10)[-1]:%Y-%m-%d}": 1 + spare[m] for m in months[1:]}
        for p in Path(self.tmp.name).glob("*.json"):
            p.unlink()
        for k, m in enumerate(months):
            end = f"{days[days.strftime('%Y-%m') == m][-1]:%Y-%m-%d}"
            store(self.tmp.name, end, {t: float(x) for t, x in zip(stocks, v[k])}, (end, "20:00"))
        with mock.patch.object(paper.copy, "JUMP", 9):
            n = self.run_to(at("2025-10-31"), days=days, moves=moves)
        got = pd.Series({x["session"][:7]: x["equity"] for x in n}) / 100_000        # the last line of every month
        for k, m in enumerate(months[1:]):
            self.assertAlmostEqual(got[m], (1 + want).cumprod()[m], places=9)
        self.assertGreater(facts["turnover_a_year"], 1)

    def test_one_run_equals_daily_runs(self):
        store(self.tmp.name, "2027-01-29", {"A": 0.9, "D": 0.85}, ("2027-01-30", "09:00"))
        moves = {t: {d: 1 + 0.002 * ((i * 7 + k) % 5 - 2) for k, d in enumerate(DAYS)} for i, t in enumerate(["QQQ", "BIL", "A", "B", "C", "D"])}
        lines = []
        for d in pd.bdate_range("2027-01-01", "2027-02-05"):
            lines = self.run_to(at(f"{d:%Y-%m-%d}"), lines, moves=moves, upto=f"{d:%Y-%m-%d}")
        once = self.run_to(at("2027-02-05"), moves=moves)
        self.assertEqual([x["session"] for x in once], [x["session"] for x in lines])
        for a, b in zip(lines, once):
            self.assertAlmostEqual(a["equity"], b["equity"], places=6)

    def test_a_list_counts_only_from_the_first_close_after_it_was_stored(self):
        store(self.tmp.name, "2027-01-29", {"A": 0.9, "D": 0.85}, ("2027-02-03", "16:30"))
        n = {x["session"]: x for x in self.run_to(at("2027-02-04"))}
        self.assertNotIn("list", n["2027-02-03"])
        self.assertEqual(n["2027-02-04"]["bought"], ["D"])

    def test_no_more_than_eight_and_a_month_without_any(self):
        store(self.tmp.name, "2027-01-29", {f"N{i}": 0.99 - i / 100 for i in range(12)}, ("2027-01-30", "09:00"))
        store(self.tmp.name, "2027-02-26", {"X": 0.79}, ("2027-02-27", "09:00"))
        n = {x["session"]: x for x in self.run_to(at("2027-03-01"))}
        full, none = n["2027-02-01"], n["2027-03-01"]
        self.assertEqual((full["bought"], full["passed"]), ([f"N{i}" for i in range(8)], 12))
        self.assertAlmostEqual(full["holdings"]["BIL"], 0.0, places=6)                                  # paid from the money itself, never on credit
        self.assertEqual((list(none["holdings"]), none["bought"]), (["BIL"], []))

    def test_missing_prices(self):
        gone = {"B": pd.bdate_range("2027-01-12", DAYS[-1])}
        self.assertEqual(self.run_to(at("2027-01-12"), gone=gone)[-1]["session"], "2027-01-11")          # it waits a day
        n = self.run_to(at("2027-01-14", "08:00"), gone=gone)
        self.assertEqual((n[-1]["session"], n[-1]["stale"], n[-1]["holdings"]["B"]), ("2027-01-13", ["B"], 12_500))
        for lost in ({"BIL": gone["B"]}, {"QQQ": gone["B"]}, {t: gone["B"] for t in "ABC"}):
            with self.assertRaises(core.Blocked):
                self.run_to(at("2027-01-14", "08:00"), gone=lost)
        first = {"A": DAYS[DAYS >= T("2027-01-01")]}                                                    # no price on the day it should be bought
        self.assertEqual(self.run_to(at("2027-01-01"), gone=first)[-1]["session"], "2026-12-31")
        self.assertEqual(self.run_to(at("2027-01-04", "08:00"), gone=first)[-1]["bought"], ["B", "C"])

    def test_a_later_price_correction_reaches_the_account(self):
        n = self.run_to(at("2027-01-05"), upto="2027-01-05")
        moves = {"A": {"2027-01-04": 1.08}, "BIL": {"2027-01-05": 1.001}, "QQQ": {"2027-01-05": 1.02}}
        late, right = self.run_to(at("2027-01-06"), n, moves=moves)[-1], self.run_to(at("2027-01-06"), moves=moves)[-1]
        self.assertAlmostEqual(late["equity"], right["equity"], places=4)
        self.assertAlmostEqual(late["qqq_index"], right["qqq_index"], places=9)
        self.assertAlmostEqual(late["holdings"]["A"], right["holdings"]["A"], places=4)

    def test_a_used_list_must_stay_and_a_wrong_one_is_refused(self):
        n = self.run_to(at("2027-01-05"))
        store(self.tmp.name, "2026-12-31", {"A": 0.96}, ("2026-12-31", "18:00"))
        with self.assertRaises(core.Blocked):
            self.run_to(at("2027-01-06"), n)
        good = candidates({"A": 0.9})
        for bad in ({"lowest": good | {"A": 1.2}}, {"lowest": {"A": 0.9}}, {"lowest": good | {"A": None}}, {"schema": "x"}, {"lowest": None},
                    {"lowest": {("QQQ" if t == "A" else t): v for t, v in good.items()}}, {"signal": "2026-12-30"}):
            store(self.tmp.name, "2026-12-31", {}, ("2026-12-31", "18:00"), **bad)
            with self.assertRaises(core.Blocked):
                paper.lists(Path(self.tmp.name))
        store(self.tmp.name, "2026-12-31", {}, ("2026-12-31", "15:59"))                                 # stored before the close it is made from
        with self.assertRaises(core.Blocked):
            paper.lists(Path(self.tmp.name))
        store(self.tmp.name, "2026-12-31", {}, ("2026-12-31", "18:00"))
        store(self.tmp.name, "2027-01-15", {}, ("2027-01-15", "18:00"))                                 # not a month's last session
        with self.assertRaises(core.Blocked):
            paper.lists(Path(self.tmp.name))

    def test_logs_hold_no_names(self):
        out, ledger = io.StringIO(), Path(self.tmp.name) / "focus.jsonl"
        fake = FakeMarket(gone={t: DAYS for t in "ABC"})
        with mock.patch.object(paper.copy, "Market", lambda start: fake), mock.patch.object(paper, "datetime") as clock, contextlib.redirect_stdout(out):
            clock.now.return_value = at("2027-01-04", "08:00").to_pydatetime()
            blocked = paper.main(["run", "--ledger", str(ledger), "--inputs", self.tmp.name])
            fake.gone, fake.kept = {}, {}
            clock.now.return_value = at("2027-01-05").to_pydatetime()
            code = paper.main(["run", "--ledger", str(ledger), "--inputs", self.tmp.name])
        self.assertEqual((blocked, code), (2, 0))
        self.assertIn("3 names have no price", out.getvalue())
        self.assertIn("new_sessions=3 last=2027-01-05 sessions=4 lists=1 used=1", out.getvalue())
        self.assertNotRegex(out.getvalue(), r"\b[A-DZ]\d*\b(?!LOCKED)")

    def test_without_a_list_the_account_does_not_open(self):
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(list(paper.advance([], None, paper.lists(Path(empty)), at("2027-01-05"))), [])

    def test_the_monthly_report_shows_it_as_watched_only(self):
        n = self.run_to(at("2027-01-29"), moves={"A": {"2027-01-20": 1.4}})
        ledger = Path(self.tmp.name) / "focus.jsonl"
        ledger.write_text("".join(json.dumps(x) + "\n" for x in n), encoding="utf-8")
        text = report.focused_file(ledger, "2027-01-29")
        for part in ("관찰만 하는 8종목 이하와 현금", "A 17%, B 12%, C 12%", "단기국채는 59%", "2026-12-31 종가로 만든 목록을 2027-01-01 종가에", "산 종목은 A, B, C이고 판 종목은 없습니다",
                     "불합격", "2029년 12월", "목표 비중에는 넣지 않았습니다"):
            self.assertIn(part, text)
        self.assertEqual(report.focused_file(ledger, "2026-11-30"), "")
        self.assertIn("늦어", report.focused_file(ledger, "2027-02-26"))


class Workflow(unittest.TestCase):
    TEXT = (ROOT / ".github" / "workflows" / "core_paper_daily.yml").read_text(encoding="utf-8")

    def test_a_failure_leaves_the_other_accounts_and_the_report_alone(self):
        steps = {re.match(r"(.*)", s)[1]: s for s in self.TEXT.split("      - name: ")[1:]}
        names, mine, last = list(steps), "Record the watched account of at most eight stocks and bills", "Fail if a watched account failed"
        self.assertIn("continue-on-error: true", steps[mine])
        self.assertLess(names.index("Save the ledger"), names.index(mine))
        self.assertLess(names.index(mine), names.index("Store the monthly report as a Google document"))
        self.assertIn("steps.focus.outcome == 'failure'", steps[last])
        self.assertIn('--focus "$FOCUS_LEDGER"', steps["Store the monthly report as a Google document"])
        self.assertIn("python tests/focus_paper_smoke.py", steps["Check the engine on synthetic prices"])
        self.assertEqual(re.findall(r'rclone copy "([^"]*)" "\$FOCUS_INPUTS"(.*)', steps[mine]),
                         [("$CORE/focus", " --include 'focus_*.json' --drive-use-created-date || exit 1")])


if __name__ == "__main__":
    unittest.main(verbosity=1)
