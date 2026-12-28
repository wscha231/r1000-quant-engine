"""Offline checks of the actively managed watched account. Run: python tests/active_paper_smoke.py"""
import contextlib
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "qqq_core"))
import monthly_report as report  # noqa: E402
import paper_active as paper  # noqa: E402
import paper_core as core  # noqa: E402

T = pd.Timestamp


def weekdays(start, end):
    d = pd.bdate_range(start, end)
    return pd.Series([x.tz_localize("America/New_York") + pd.Timedelta("16h") for x in d], index=d)


core.CALENDAR = weekdays
DAYS = pd.bdate_range("2026-11-02", "2027-04-30")
CORE = {"QQQ": 42_000, "QLD": 14_000, "GLD": 14_000}
KEEP = 1 - 0.0025                     # opening costs 0.25% of everything bought


def at(day, hour="18:10"):
    return pd.Timestamp(f"{day} {hour}", tz="America/New_York")


def store(folder, signal, first, when, **change):
    x = {"schema": "active_stocks_v1", "signal": signal, "weights": {f"{first}{i}": 0.125 for i in range(8)}, "names": ["A", "B"]} | change
    p = Path(folder) / f"stocks_{signal}.json"
    p.write_text(json.dumps(x))
    os.utime(p, (at(*when).timestamp(),) * 2)


class FakeMarket(paper.copy.Market):
    def __init__(self, moves=None, gone=None, upto=None):
        super().__init__(DAYS[0])
        self.moves, self.gone, self.upto = moves or {}, gone or {}, T(upto) if upto else DAYS[-1]

    def fetch(self, ticker):
        r = pd.Series(1.0, DAYS)
        for d, v in self.moves.get(ticker, {}).items():
            r[T(d)] = v
        x = pd.DataFrame({"Close": 100 * r.cumprod(), "Adj Close": 100 * r.cumprod(), "Stock Splits": 0.0}).loc[:self.upto]
        return x.drop([T(d) for d in self.gone.get(ticker, []) if T(d) in x.index])


class Account(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        store(self.tmp.name, "2026-12-21", "S", ("2026-12-26", "05:00"))
        self.asked = []

    def run_to(self, now, lines=(), risk=None, **market):
        def warning(day, stocks):
            self.asked.append((f"{day:%Y-%m-%d}", stocks["signal"]))
            return (risk or {}).get(f"{day:%Y-%m-%d}", 1.0)
        lines = list(lines)
        return lines + list(paper.advance(lines, FakeMarket(**market), paper.stock_lists(Path(self.tmp.name)), warning, now))

    def test_opens_before_the_list_and_buys_at_the_next_close(self):
        n = self.run_to(at("2026-12-29"), moves={"S0": {"2026-12-28": 1.4, "2026-12-29": 1.2}, "GLD": {"2026-12-29": 1.1}})
        self.assertEqual([x["session"] for x in n], ["2026-12-25", "2026-12-28", "2026-12-29"])      # weekday calendar: Christmas counts
        self.assertEqual((n[0]["equity"], n[0]["holdings"]), (100_000.0, {}))
        self.assertEqual((n[1]["cost"], n[1]["list"]["signal"]), (250.0, "2026-12-21"))
        self.assertAlmostEqual(n[1]["cash"], 0.0)
        for t, v in CORE.items():
            self.assertAlmostEqual(n[1]["holdings"][t], v * KEEP)
        self.assertAlmostEqual(n[1]["holdings"]["S7"], 30_000 / 8 * KEEP)                               # a move before the purchase earns nothing
        self.assertAlmostEqual(n[2]["parts"]["core"], KEEP * (1 + 0.1 * 14 / 70))
        self.assertAlmostEqual(n[2]["parts"]["stocks"], KEEP * (1 + 0.2 / 8))
        self.assertAlmostEqual(n[2]["equity"], 70_000 * n[2]["parts"]["core"] + 30_000 * n[2]["parts"]["stocks"])
        self.assertEqual(n[2]["traded"], 0.0)                                                           # nothing changed, nothing traded

    def test_a_warning_moves_half_of_the_stocks_to_cash_one_close_later(self):
        risk = {"2027-01-11": 0.5, "2027-01-12": 0.5}
        n = {x["session"]: x for x in self.run_to(at("2027-01-15"), risk=risk, moves={"S0": {"2027-01-13": 1.1}})}
        self.assertEqual((n["2027-01-11"]["traded"], n["2027-01-11"]["risk"]), (0.0, 1.0))
        on, off = n["2027-01-12"], n["2027-01-14"]
        self.assertAlmostEqual(on["traded"], 15_000 * KEEP, delta=1)
        self.assertAlmostEqual(on["cash"], 15_000 * KEEP, delta=10)
        self.assertAlmostEqual(on["holdings"]["QQQ"], CORE["QQQ"] * KEEP, delta=20)                     # only its share of the cost
        self.assertEqual((n["2027-01-13"]["traded"], n["2027-01-13"]["risk"]), (0.0, 0.5))
        self.assertAlmostEqual(off["cash"], 0.0, places=6)                                             # back after the warning ended
        self.assertEqual((off["risk"], n["2027-01-15"]["traded"]), (1.0, 0.0))

    def test_a_new_list_changes_only_the_names_inside_the_stock_part(self):
        moves = {"QQQ": {"2027-01-20": 1.2}, "S0": {"2027-01-20": 1.4}}
        store(self.tmp.name, "2027-02-24", "N", ("2027-02-25", "02:00"))
        n = {x["session"]: x for x in self.run_to(at("2027-02-26"), moves=moves)}
        was, now = n["2027-02-24"], n["2027-02-25"]
        self.assertEqual(sorted(paper.split(now["holdings"])[1]), [f"N{i}" for i in range(8)])
        self.assertAlmostEqual(sum(paper.split(now["holdings"])[1].values()), sum(paper.split(was["holdings"])[1].values()), delta=200)
        self.assertAlmostEqual(now["holdings"]["QQQ"], was["holdings"]["QQQ"], delta=150)
        self.assertEqual(self.asked[-2:], [("2027-02-24", "2027-02-24"), ("2027-02-25", "2027-02-24")])

    def test_the_mix_returns_to_its_weights_only_after_a_year_end(self):
        moves = {"QQQ": {"2026-12-30": 1.3}}
        n = {x["session"]: x for x in self.run_to(at("2027-01-29"), moves=moves)}
        self.assertEqual(n["2026-12-31"]["traded"], 0.0)
        new = n["2027-01-01"]
        self.assertAlmostEqual(new["holdings"]["QQQ"] / new["equity"], 0.42)
        self.assertAlmostEqual(sum(paper.split(new["holdings"])[1].values()) / new["equity"], 0.30)
        self.assertAlmostEqual(sum(x["traded"] for x in n.values() if x["session"] > "2027-01-01"), 0.0)

    def test_one_run_equals_daily_runs(self):
        store(self.tmp.name, "2027-01-08", "N", ("2027-01-09", "02:00"))
        moves = {t: {d: 1 + 0.002 * ((i * 7 + k) % 5 - 2) for k, d in enumerate(DAYS)} for i, t in enumerate(["QQQ", "GLD", "S0", "S3", "N1", "N5"])}
        risk, lines = {"2027-01-14": 0.5, "2027-01-15": 0.5}, []
        for d in pd.bdate_range("2026-12-28", "2027-01-22"):
            lines = self.run_to(at(f"{d:%Y-%m-%d}"), lines, risk, moves=moves, upto=f"{d:%Y-%m-%d}")
        once = self.run_to(at("2027-01-22"), risk=risk, moves=moves)
        self.assertEqual([x["session"] for x in once], [x["session"] for x in lines])
        for a, b in zip(lines, once):
            self.assertAlmostEqual(a["equity"], b["equity"], places=6)
            self.assertAlmostEqual(a["parts"]["stocks"], b["parts"]["stocks"], places=9)

    def test_missing_market_data_wait_and_then_block(self):
        n = self.run_to(at("2026-12-29"))
        with mock.patch.object(paper, "decide", side_effect=AssertionError("must not decide without the data")):
            self.assertEqual(self.run_to(at("2026-12-30"), n, {"2026-12-29": None}), n)
            with self.assertRaises(core.Blocked):
                self.run_to(at("2027-01-01", "08:00"), n, {"2026-12-29": None})

    def test_a_stock_without_a_price_waits_then_keeps_its_last_one(self):
        gone = {"S1": pd.bdate_range("2027-01-12", DAYS[-1])}
        self.assertEqual(self.run_to(at("2027-01-12"), gone=gone)[-1]["session"], "2027-01-11")
        n = self.run_to(at("2027-01-14", "08:00"), gone=gone)
        self.assertEqual((n[-1]["session"], n[-1]["stale"]), ("2027-01-13", ["S1"]))
        for lost in ({"GLD": gone["S1"]}, {f"S{i}": gone["S1"] for i in range(3)}):
            with self.assertRaises(core.Blocked):
                self.run_to(at("2027-01-14", "08:00"), gone=lost)

    def test_a_stock_event_leaves_the_etfs_alone_on_a_day_they_move(self):
        moves = {"QQQ": {"2027-01-12": 1.1}, "S0": {"2027-01-12": 1.2}}
        n = {x["session"]: x for x in self.run_to(at("2027-01-12"), risk={"2027-01-11": 0.5}, moves=moves)}
        was, on = n["2027-01-11"], n["2027-01-12"]
        stocks = 1.025 * sum(paper.split(was["holdings"])[1].values())
        self.assertAlmostEqual(on["traded"], stocks / 2, places=4)                                      # half of the stocks at that close, no ETF
        left = 1 - on["cost"] / (on["equity"] + on["cost"])
        for t, r in {"QQQ": 1.1, "QLD": 1.0, "GLD": 1.0}.items():
            self.assertAlmostEqual(on["holdings"][t], was["holdings"][t] * r * left, places=4)
        self.assertAlmostEqual(on["holdings"]["S0"] / on["holdings"]["S1"], 1.2)                        # the winner stays larger
        self.assertAlmostEqual(on["cash"], stocks / 2 * left, places=4)

    def test_a_later_price_correction_reaches_the_part_it_belongs_to(self):
        n = self.run_to(at("2027-01-05"), upto="2027-01-05")
        moves = {"S0": {"2027-01-04": 1.08}, "GLD": {"2027-01-05": 1.05}, "QQQ": {"2027-01-06": 1.02}}
        late, right = self.run_to(at("2027-01-07"), n, moves=moves)[-1], self.run_to(at("2027-01-07"), moves=moves)[-1]
        self.assertAlmostEqual(late["equity"], right["equity"], places=4)
        for k in ("core", "stocks"):
            self.assertAlmostEqual(late["parts"][k], right["parts"][k], places=9)
        for t, v in right["holdings"].items():
            self.assertAlmostEqual(late["holdings"][t], v, places=4)
        self.assertAlmostEqual(late["cash"], 0.0, places=6)

    def test_prices_lost_one_after_the_other_still_stop_the_account(self):
        gone = {f"S{i}": pd.bdate_range(f"2027-01-{12 + i}", DAYS[-1]) for i in range(3)}
        n = self.run_to(at("2027-01-15", "08:00"), gone={k: gone[k] for k in ("S0", "S1")})
        self.assertEqual(n[-1]["stale"], ["S0", "S1"])
        with self.assertRaises(core.Blocked):
            self.run_to(at("2027-01-18", "08:00"), gone=gone)

    def test_a_used_list_must_stay_and_a_wrong_one_is_refused(self):
        n = self.run_to(at("2026-12-29"))
        store(self.tmp.name, "2026-12-21", "X", ("2026-12-26", "05:00"))
        with self.assertRaises(core.Blocked):
            self.run_to(at("2026-12-30"), n)
        w = {f"S{i}": 0.125 for i in range(8)}
        for bad in ({"weights": w | {"S0": 0.2}}, {"weights": {"S0": 1.0}}, {"weights": {**{k: 0.1 for k in w}, "S0": 0.3}}, {"schema": "x"},
                    {"weights": {("QQQ" if k == "S0" else k): v for k, v in w.items()}}, {"names": []}, {"weights": None}):
            store(self.tmp.name, "2026-12-21", "S", ("2026-12-26", "05:00"), **bad)
            with self.assertRaises(core.Blocked):
                paper.stock_lists(Path(self.tmp.name))
        store(self.tmp.name, "2026-12-21", "S", ("2026-12-20", "05:00"))
        with self.assertRaises(core.Blocked):                                                          # stored before its own date
            paper.stock_lists(Path(self.tmp.name))

    def test_logs_hold_no_names(self):
        out, ledger = io.StringIO(), Path(self.tmp.name) / "active.jsonl"
        with mock.patch.object(paper.copy, "Market", lambda start: FakeMarket()), contextlib.redirect_stdout(out):
            code = paper.main(["run", "--ledger", str(ledger), "--inputs", self.tmp.name])
        self.assertEqual(code, 2)                                                                      # no warning rule in the folder
        self.assertIn("BLOCKED the warning rule", out.getvalue())
        self.assertNotRegex(out.getvalue(), r"\bS\d")

    def test_the_monthly_report_shows_it_as_watched_only(self):
        n = self.run_to(at("2027-01-29"), risk={d: 0.5 for d in ("2027-01-27", "2027-01-28", "2027-01-29")}, moves={"S0": {"2027-01-20": 1.4}})
        ledger = Path(self.tmp.name) / "active.jsonl"
        ledger.write_text("".join(json.dumps(x) + "\n" for x in n), encoding="utf-8")
        text = report.active_file(ledger, "2027-01-29")
        for part in ("관찰만 하는 능동 운용", "종목 부분은 +4.", "ETF 부분은 -0.", "2026-12-21 자료로 골라 2026-12-28 종가", "절반을 현금", "목표 비중에는 넣지 않았습니다"):
            self.assertIn(part, text)
        self.assertEqual(report.active_file(ledger, "2026-11-30"), "")
        self.assertIn("늦어", report.active_file(ledger, "2027-02-26"))


class Rule(unittest.TestCase):
    CODE = ('INPUTS = {"yahoo": {"I": "^I"}, "fred": ["R"], "days": 30, "average": 3, "name_days": 20}\n'
            "def risk(x, fred, breadth):\n    assert len(fred) == 1\n    return (breadth > .5).map({True: 1.0, False: 0.5})\n")

    def make(self, code=None):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        p = Path(folder.name) / "warning_v1.py"
        p.write_text(code or self.CODE)
        with mock.patch.dict(paper.RULES, warning_sha256=hashlib.sha256(self.CODE.encode()).hexdigest()):
            return paper.MarketWarning(p, at("2026-12-29"))

    def test_only_the_registered_rule_runs(self):
        with self.assertRaises(core.Blocked):
            self.make("raise SystemExit('must never run')")
        self.make()

    def test_breadth_and_missing_data(self):
        w, d = self.make(), DAYS[:6]
        table = {"^I": [1, 1, 1, None, 1, 1], "A": [1, 2, 3, 4, 1, 1], "B": [1, 2, 3, 4, 5, None], "C": [3, 2, 1, 3, 1, None]}
        w.closes = lambda names, days: pd.DataFrame({k: pd.Series(table[k], d, dtype=float) for k in names})
        w.rates = lambda ids: pd.DataFrame({"R": [1.0]})
        got = [w(x, {"signal": "s", "names": ["A", "B", "C"]}) for x in d]
        self.assertEqual(got, [None, None, 1.0, None, 0.5, None])       # no average yet; index missing; one above of three; two names unpriced


class Workflow(unittest.TestCase):
    TEXT = (ROOT / ".github" / "workflows" / "core_paper_daily.yml").read_text(encoding="utf-8")

    def test_a_failure_leaves_the_other_accounts_and_the_report_alone(self):
        steps = {re.match(r"(.*)", s)[1]: s for s in self.TEXT.split("      - name: ")[1:]}
        names, mine, last = list(steps), "Record the watched account that is managed actively", "Fail if a watched account failed"
        self.assertIn("continue-on-error: true", steps[mine])
        self.assertLess(names.index("Record the watched account of AI picks"), names.index(mine))
        self.assertLess(names.index(mine), names.index("Store the monthly report as a Google document"))
        self.assertIn("steps.active.outcome == 'failure'", steps[last])
        self.assertIn('--active "$ACTIVE_LEDGER"', steps["Store the monthly report as a Google document"])
        self.assertEqual(re.findall(r'rclone copy "([^"]*)" "\$ACTIVE_INPUTS"(.*)', steps[mine]),
                         [("$CORE/active", " --include 'stocks_*.json' --include 'warning_v1.py' --drive-use-created-date || exit 1")])


if __name__ == "__main__":
    unittest.main(verbosity=1)
