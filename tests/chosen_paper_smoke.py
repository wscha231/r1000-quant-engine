"""Offline checks of the watched account of stocks chosen by reading. Run: python tests/chosen_paper_smoke.py"""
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

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "research" / "qqq_core"), str(ROOT / "tests")]
import monthly_report as report  # noqa: E402
import paper_chosen as paper  # noqa: E402
import paper_core as core  # noqa: E402
import paper_focus as engine  # noqa: E402
from focus_paper_smoke import DAYS, FEE, FakeMarket, at, weekdays  # noqa: E402

core.CALENDAR = weekdays
NAMES = list("ABCDEFGH")
FULL = dict(zip(NAMES, paper.LADDER))


def store(folder, day, listed, when, **change):
    p = Path(folder) / f"chosen_{day}.json"
    p.write_text(json.dumps({"schema": "chosen_list_v1", "signal": day, "weights": listed} | change))
    os.utime(p, (at(*when).timestamp(),) * 2)


class Trade(unittest.TestCase):
    def test_nothing_moves_while_names_stay_and_weights_are_near(self):
        held = {t: 100_000 * w for t, w in FULL.items()} | {"A": 22_000, "B": 13_000}
        self.assertEqual(paper.trade(held, 10.0, FULL), (held, 10.0, 0.0))

    def test_a_swap_touches_the_others_only_for_the_difference(self):
        held = {t: 100_000 * w for t, w in FULL.items()} | {"H": 9_500, "A": 19_500, "B": 13_500}      # H has grown, B has fallen
        want = {t: w for t, w in FULL.items() if t != "H"} | {"X": 0.075}
        now, idle, traded = paper.trade(held, 0.0, want)
        self.assertNotIn("H", now)
        for t in "ACDEFG":                                                                            # nothing is sold for it
            self.assertAlmostEqual(now[t], held[t])
        self.assertAlmostEqual(now["X"] + now["B"] - held["B"], 9_500 * (1 - FEE) / (1 + FEE))
        self.assertAlmostEqual(now["X"], 7_500, delta=50)
        self.assertAlmostEqual(idle, 0.0, places=6)
        self.assertAlmostEqual(sum(now.values()), 100_000 - FEE * traded)

    def test_a_name_far_off_its_target_goes_back(self):
        held = {t: 100_000 * w for t, w in FULL.items()} | {"A": 24_000, "B": 11_000}                   # both more than five points off
        now, idle, _ = paper.trade(held, 0.0, FULL)
        self.assertAlmostEqual(now["A"], 17_500)
        self.assertAlmostEqual(now["B"], 17_500, delta=60)
        for t in "CDEFGH":
            self.assertAlmostEqual(now[t], held[t])

    def test_an_empty_place_is_bills(self):
        now, idle, _ = paper.trade({}, 100_000.0, dict(zip(NAMES, paper.LADDER[:6])))
        self.assertAlmostEqual(sum(now.values()), 85_000)
        self.assertAlmostEqual(idle, 15_000 - 85_000 * FEE)
        self.assertEqual(paper.trade({"A": 50_000.0}, 50_000.0, {})[0], {})

    def test_money_is_neither_made_nor_borrowed(self):
        rng = np.random.default_rng(3)
        for _ in range(3000):
            old, new = (rng.choice(list("ABCDEFGHIJKL"), rng.integers(0, 9), replace=False) for _ in range(2))
            held = {t: float(v) for t, v in zip(old, rng.uniform(2_000, 30_000, len(old)))}
            idle, want = float(rng.uniform(0, 30_000)), dict(zip(new, paper.LADDER))
            total = idle + sum(held.values())
            if not total:
                continue
            now, left, traded = paper.trade(held, idle, want)
            self.assertAlmostEqual(sum(now.values()) + left, total - FEE * traded, places=5)
            self.assertAlmostEqual(traded, sum(abs(now.get(t, 0) - held.get(t, 0)) for t in {*now, *held}), places=5)
            self.assertGreaterEqual(min([left, *now.values()]), 0)
            self.assertEqual(set(now), set(want) if traded else set(held))
            for t, w in want.items():
                self.assertLess(abs(now[t] / total - w), paper.RULES["band"] + 0.01 if traded else 0.0501)


class Account(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        store(self.tmp.name, "2026-12-24", FULL, ("2026-12-27", "10:00"))       # read over a weekend, in the middle of a month

    def run_to(self, now, lines=(), **market):
        lines = list(lines)
        return lines + list(paper.engine.advance(lines, FakeMarket(**market), paper.lists(Path(self.tmp.name)), now, paper.RULES, paper.plan, paper.wanted))

    def test_opens_at_the_last_close_before_the_list_and_buys_at_the_next(self):
        moves = {"A": {"2026-12-28": 1.4, "2026-12-29": 1.2}, "QQQ": {"2026-12-28": 1.02}}
        n = self.run_to(at("2026-12-29"), moves=moves)
        self.assertEqual([x["session"] for x in n], ["2026-12-25", "2026-12-28", "2026-12-29"])          # weekday calendar: Christmas counts
        self.assertEqual((n[0]["equity"], n[0]["holdings"], n[0]["rules"]), (100_000.0, {}, paper.RULES))
        buy = n[1]
        self.assertEqual((buy["bought"], buy["sold"], buy["list"]["signal"]), (NAMES, [], "2026-12-24"))
        for t, w in FULL.items():                                                                      # a move before the purchase earns nothing
            self.assertAlmostEqual(buy["holdings"][t], 100_000 * w / (1 + FEE))
        self.assertAlmostEqual(buy["holdings"]["BIL"], 0.0, places=6)
        self.assertAlmostEqual(buy["equity"], 100_000 / (1 + FEE))
        self.assertAlmostEqual(n[2]["equity"], buy["equity"] + 0.2 * buy["holdings"]["A"])
        self.assertEqual(n[2]["traded"], 0.0)

    def test_the_monthly_list(self):
        store(self.tmp.name, "2027-01-29", FULL, ("2027-01-30", "09:00"))                               # nothing to change
        store(self.tmp.name, "2027-02-10", dict(zip(["A", "X", *"CDEFG"], paper.LADDER)), ("2027-02-10", "20:00"))      # B, H out at once
        n = {x["session"]: x for x in self.run_to(at("2027-02-12"))}
        self.assertEqual((n["2027-02-01"]["traded"], n["2027-02-01"]["list"]["signal"], n["2027-02-01"]["bought"]), (0.0, "2027-01-29", []))
        x = n["2027-02-11"]
        self.assertEqual((x["bought"], x["sold"]), (["X"], ["B", "H"]))
        self.assertAlmostEqual(x["holdings"]["BIL"] / x["equity"], 0.075, delta=0.002)                   # seven names: one place is empty
        self.assertEqual(n["2027-02-12"]["traded"], 0.0)

    def test_one_run_equals_daily_runs_and_later_corrections_arrive(self):
        store(self.tmp.name, "2027-01-15", dict(zip([*"ABCDEFG", "X"], paper.LADDER)), ("2027-01-15", "19:00"))
        moves = {t: {d: 1 + 0.002 * ((i * 7 + k) % 5 - 2) for k, d in enumerate(DAYS)} for i, t in enumerate(["QQQ", "BIL", *NAMES, "X"])}
        lines = []
        for d in pd.bdate_range("2026-12-28", "2027-01-22"):
            lines = self.run_to(at(f"{d:%Y-%m-%d}"), lines, moves=moves, upto=f"{d:%Y-%m-%d}")
        once = self.run_to(at("2027-01-22"), moves=moves)
        self.assertEqual([x["session"] for x in once], [x["session"] for x in lines])
        for a, b in zip(lines, once):
            self.assertAlmostEqual(a["equity"], b["equity"], places=6)
        moves["A"]["2027-01-20"] = 1.08
        late, right = self.run_to(at("2027-01-25"), lines, moves=moves)[-1], self.run_to(at("2027-01-25"), moves=moves)[-1]
        self.assertAlmostEqual(late["equity"], right["equity"], places=4)

    def test_missing_prices(self):
        first = {"A": DAYS[DAYS >= pd.Timestamp("2026-12-28")]}
        self.assertEqual(self.run_to(at("2026-12-28"), gone=first)[-1]["session"], "2026-12-25")          # it waits a day
        late = self.run_to(at("2026-12-29", "12:00"), gone=first)
        self.assertEqual(late[-1]["session"], "2026-12-25")
        late = self.run_to(at("2026-12-30", "08:00"), gone=first)[1]                                    # then buys the others
        self.assertEqual(late["bought"], NAMES[1:])
        self.assertAlmostEqual(late["holdings"]["BIL"] / late["equity"], 0.175, delta=0.003)
        with self.assertRaises(core.Blocked):
            self.run_to(at("2026-12-30", "08:00"), gone={t: first["A"] for t in "ABC"})

    def test_a_used_list_must_stay_and_a_wrong_one_is_refused(self):
        n = self.run_to(at("2026-12-29"))
        store(self.tmp.name, "2026-12-24", dict(zip([*"ABCDEFG", "X"], paper.LADDER)), ("2026-12-27", "10:00"))
        with self.assertRaises(core.Blocked):
            self.run_to(at("2026-12-30"), n)
        for bad in ({"weights": FULL | {"A": 0.2}}, {"weights": FULL | {"I": 0.05}}, {"weights": {"A": 0.125}}, {"weights": {**FULL, "A": None}},
                    {"weights": None}, {"schema": "x"}, {"signal": "2026-12-23"}, {"weights": {("QQQ" if t == "A" else t): w for t, w in FULL.items()}}):
            store(self.tmp.name, "2026-12-24", FULL, ("2026-12-27", "10:00"), **bad)
            with self.assertRaises(core.Blocked):
                paper.lists(Path(self.tmp.name))
        store(self.tmp.name, "2026-12-24", FULL, ("2026-12-24", "15:59"))                               # stored before the close it is made from
        with self.assertRaises(core.Blocked):
            paper.lists(Path(self.tmp.name))
        store(self.tmp.name, "2026-12-24", FULL, ("2026-12-27", "10:00"))
        store(self.tmp.name, "2026-12-26", FULL, ("2026-12-27", "10:00"))                               # a Saturday
        with self.assertRaises(core.Blocked):
            paper.lists(Path(self.tmp.name))

    def test_a_deep_fall_since_the_purchase_is_counted(self):
        n = self.run_to(at("2027-01-05"), moves={"A": {"2026-12-28": 0.7, "2026-12-30": 0.9, "2027-01-04": 0.84}, "B": {"2027-01-04": 0.76}})
        self.assertEqual([paper.fallen(n[:k]) for k in range(1, len(n) + 1)][-3:], [0, 0, 0])             # .9 x .84 = .756; the fall before it does not count
        n = self.run_to(at("2027-01-05"), moves={"A": {"2026-12-30": 0.9, "2027-01-04": 0.83}})
        self.assertEqual(paper.fallen(n), 1)
        self.assertIn("::warning::", paper.note(n))
        for first, right, count in ((0.8, 0.7, 1), (0.7, 0.8, 0)):                                      # a later price correction counts, both ways
            n = self.run_to(at("2027-01-05"), moves={"A": {"2027-01-04": first}})
            self.assertEqual(paper.fallen(n), 1 - count)
            self.assertEqual(paper.fallen(self.run_to(at("2027-01-06"), n, moves={"A": {"2027-01-04": right}})), count)

    def test_logs_hold_no_names(self):
        out, ledger, fake = io.StringIO(), Path(self.tmp.name) / "chosen.jsonl", FakeMarket(moves={"A": {"2026-12-29": 0.7}})
        with mock.patch.object(paper.copy, "Market", lambda start: fake), mock.patch.object(engine, "datetime") as clock, contextlib.redirect_stdout(out):
            clock.now.return_value = at("2026-12-29").to_pydatetime()
            code = paper.main(["run", "--ledger", str(ledger), "--inputs", self.tmp.name])
        self.assertEqual(code, 0)
        self.assertIn("[chosen_paper] new_sessions=3 last=2026-12-29 sessions=3 lists=1 used=1 closes_from_alpaca=0 read_again=1", out.getvalue())
        self.assertNotRegex(out.getvalue(), r"\b[A-HX]\b")

    def test_the_monthly_report_shows_it_as_watched_only(self):
        ledger = Path(self.tmp.name) / "chosen.jsonl"
        ledger.write_text("".join(json.dumps(x) + "\n" for x in self.run_to(at("2027-01-29"))), encoding="utf-8")
        text = report.chosen_file(ledger, "2027-01-29")
        for part in ("관찰만 하는 읽고 고른 8종목 계좌", "단기국채는 0%", "2026-12-24 종가로 만든 목록을 2026-12-28 종가에", "읽고 내린 판단", "2029년 12월", "목표 비중에는 넣지 않았습니다"):
            self.assertIn(part, text)
        self.assertNotIn("불합격", text)
        self.assertEqual(report.chosen_file(ledger, "2026-11-30"), "")


class Target(unittest.TestCase):
    """The monthly report's target: the owner's share of the stored list, the rest QQQ."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        (self.dir / "lists").mkdir()
        x = [{"session": d, "rules": core.RULES, "equity": 100_000.0, "qqq_index": 1.0, "month_end": e,
              "decision": {"signal": d, "target": {"QQQ": 1.0}} if e or i == 0 else None}
             for i, (d, e) in enumerate((("2026-12-23", False), ("2026-12-31", True), ("2027-01-29", True)))]
        self.lines = [json.dumps(y) + "\n" for y in x]
        store(self.dir / "lists", "2026-12-24", FULL, ("2026-12-27",))
        self.share([{"from": "2026-12-28", "chosen": 1.0}])
        (self.dir / "targets").mkdir()
        (self.dir / "reports.txt").write_text("월간보고서_2027-01.html\n", encoding="utf-8")
        self.ledger(self.account())

    def ledger(self, lines):
        (self.dir / "chosen.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))

    def share(self, rows):
        (self.dir / "approved.json").write_text(json.dumps(rows))

    def report(self, sessions, now, *more, stored=True):
        (self.dir / "qqq100.jsonl").write_text("".join(self.lines[:sessions]))
        out = Path(tempfile.mkdtemp(dir=self.dir))
        with contextlib.redirect_stdout(io.StringIO()) as said:
            code = report.main(["--ledger", str(self.dir / "qqq100.jsonl"), "--out", str(out), "--approved", str(self.dir / "approved.json"),
                                "--lists", str(self.dir / "lists"), "--chosen", str(self.dir / "chosen.jsonl"), "--targets", str(self.dir / "targets"),
                                "--reports", str(self.dir / "reports.txt"), *(["--chosen-stored"] if stored else []), *more], now)
        self.kept = {p.name: p.read_text(encoding="utf-8") for p in out.glob("target_*.json")}
        self.assertNotRegex(said.getvalue(), r"\b[A-HX]\b")                # no name in the public log
        text = "".join(p.read_text(encoding="utf-8") for p in out.glob("*.html"))
        return code, text, said.getvalue()

    def test_the_whole_money_follows_the_list(self):
        code, text, _ = self.report(2, at("2027-01-01", "00:10"))
        self.assertEqual(code, 0)
        for part in ("목표는 A 17.5%, B 17.5%, C 12.5%", "<td>QQQ</td><td>100%</td><td>0%</td><td>줄이기</td>", "<td>H</td><td>0%</td><td>7.5%</td><td>늘리기</td>",
                     "2026-12-24 종가로 만든 목록", "시험을 통과한 규칙이 아니라 소유자가 정한 비중", "비교용 QQQ 100% 계좌"):
            self.assertIn(part, text)
        self.assertNotIn("새 목록을 확인해", text)

    def test_a_part_of_the_money(self):
        self.share([{"from": "2026-12-28", "chosen": 0.3}])
        store(self.dir / "lists", "2026-12-24", dict(zip("ABCDEFG", paper.LADDER)), ("2026-12-27",))      # one empty place
        self.ledger(self.account())
        text = self.report(2, at("2027-01-01", "00:10"))[1]
        self.assertIn("목표는 QQQ 70%, A 5.25%, B 5.25%, C 3.75%, D 3.75%, E 3.75%, F 3.75%, BIL 2.25%, G 2.25%입니다", text)
        self.assertIn(f"목표에서 {30 * paper.RULES['band']:.4g}%p 넘게", text)       # the account's band, on its part of the money

    def test_shares_hold_from_their_day(self):
        self.share([{"from": "2027-01-04", "chosen": 1.0}])
        self.assertIn("목표는 QQQ 100%입니다", self.report(2, at("2027-01-01", "00:10"))[1])
        store(self.dir / "lists", "2027-01-29", {t: w for t, w in FULL.items() if t != "H"} | {"X": 0.075}, ("2027-01-29", "18:00"))
        text = self.report(3, at("2027-01-29"))[1]                              # last month QQQ, now the new list
        self.assertIn("<td>X</td><td>0%</td><td>7.5%</td><td>늘리기</td>", text)
        self.assertIn("<td>QQQ</td><td>100%</td><td>0%</td><td>줄이기</td>", text)
        self.share([{"from": "2026-12-28", "chosen": 1.0}])
        text = self.report(3, at("2027-01-29"))[1]                              # last month the old list
        self.assertIn("바꿀 종목은 X, H입니다", text)
        self.assertNotIn("QQQ</td>", text)

    def test_waits_for_the_list_of_the_month_and_then_says_it_is_missing(self):
        code, text, said = self.report(3, at("2027-01-29"))
        self.assertEqual((code, text), (0, ""))
        self.assertIn("waiting for this month's stock list", said)
        text = self.report(3, at("2027-01-30", "00:10"))[1]
        self.assertIn("이번 달 종목 목록이 아직 없어 2026-12-24 목록을 그대로 썼습니다", text.split("결정할 일")[1])

    def test_never_falls_back_to_qqq_by_itself(self):
        now = at("2027-01-01", "00:10")
        for bad in ([], [{"from": "2026-12-28"}], [{"from": "2026-12-28", "chosen": 1.2}], [{"from": "x", "chosen": 1}], {"chosen": 1},
                    [{"from": "2026-12-29", "chosen": 1}, {"from": "2026-12-28", "chosen": 0}]):
            self.share(bad)
            self.assertEqual(self.report(2, now)[:2], (2, ""), bad)
        (self.dir / "approved.json").unlink()
        self.assertEqual(self.report(2, now)[:2], (2, ""))
        self.share([{"from": "2026-12-28", "chosen": 1.0}])
        (self.dir / "lists" / "chosen_2026-12-24.json").unlink()
        self.assertEqual(self.report(2, now)[:2], (2, ""))
        self.share([{"from": "2026-12-28", "chosen": 0}])                        # the owner went back to QQQ: no list is needed or read
        (self.dir / "lists" / "chosen_2026-12-24.json").write_text("{")
        self.assertIn("목표는 QQQ 100%입니다", self.report(2, now)[1])

    def test_the_account_is_shown_as_the_target_not_as_watched(self):
        self.ledger([x | {"month_end": x["session"] == "2026-12-31"} for x in self.account()])
        text = self.report(2, at("2027-01-01", "00:10"))[1]
        self.assertIn("목표를 따라가는 읽고 고른 8종목 계좌", text)
        self.assertIn("목표 비중의 100%가 이 목록을 따릅니다", text)
        self.assertEqual(text.count("읽고 고른 8종목 계좌"), 1)
        self.assertLess(text.index("목표를 따라가는"), text.index("비교용 QQQ 100% 계좌"))

    def test_a_used_list_that_was_changed_or_cannot_be_checked_stops_the_report(self):
        now = at("2027-01-01", "00:10")
        store(self.dir / "lists", "2026-12-24", dict(zip(reversed(NAMES), paper.LADDER)), ("2026-12-27",))      # still a valid list
        self.assertEqual(self.report(2, now)[:2], (2, ""))
        store(self.dir / "lists", "2026-12-24", FULL, ("2026-12-27",))
        self.assertEqual(self.report(2, now)[0], 0)
        (self.dir / "chosen.jsonl").unlink()                                      # the account that used the list is gone
        self.assertEqual(self.report(2, now)[:2], (2, ""))
        self.share([{"from": "2026-12-28", "chosen": 0}])                         # QQQ only: the lists do not matter
        self.assertIn("목표는 QQQ 100%입니다", self.report(2, now)[1])

    def test_the_account_must_be_stored_before_a_target_is_given(self):
        now = at("2027-01-01", "00:10")
        code, text, said = self.report(2, now, stored=False)
        self.assertEqual((code, text, self.kept), (2, "", {}))
        self.assertIn("BLOCKED the account that follows the stock lists was not stored", said)
        self.share([{"from": "2026-12-28", "chosen": 0}])                         # QQQ only: the account is only watched
        self.assertIn("목표는 QQQ 100%입니다", self.report(2, now, stored=False)[1])

    def test_a_target_whose_report_was_never_stored_does_not_count(self):
        (self.dir / "targets" / "target_2027-01.json").write_text(json.dumps({"month": "2027-01", "target": {"X": 1.0}}))
        store(self.dir / "lists", "2027-01-29", FULL, ("2027-01-29", "18:00"))
        text = self.report(3, at("2027-01-29"))[1]
        self.assertIn("<td>X</td><td>100%</td><td>0%</td><td>줄이기</td>", text)
        (self.dir / "reports.txt").write_text("월간보고서_2026-12.html\n", encoding="utf-8")
        text = self.report(3, at("2027-01-29"))[1]
        self.assertNotIn("<td>X</td>", text)
        self.assertIn("지난달 보고서의 목표 기록이 없어", text.split("결정할 일")[1])
        (self.dir / "reports.txt").unlink()                                       # the stored reports are not known
        self.assertNotIn("<td>X</td>", self.report(3, at("2027-01-29"))[1])

    def test_last_month_is_what_its_report_said(self):
        january = self.report(2, at("2027-01-01", "00:10"))[1]                    # written with the old list
        self.assertIn("목표는 A 17.5%", january)
        self.assertEqual(set(self.kept), {"target_2027-01.json"})
        record = self.kept["target_2027-01.json"]
        new = {t: w for t, w in FULL.items() if t != "H"} | {"X": 0.075}
        store(self.dir / "lists", "2026-12-31", new, ("2027-01-02",))             # the list of the month came after the report
        store(self.dir / "lists", "2027-01-29", new, ("2027-01-29", "18:00"))
        text = self.report(3, at("2027-01-29"))[1]                                # no record: worked out again, and said so
        self.assertIn("지난달 보고서의 목표 기록이 없어", text.split("결정할 일")[1])
        (self.dir / "targets" / "target_2027-01.json").write_text(record, encoding="utf-8")
        text = self.report(3, at("2027-01-29"))[1]
        self.assertIn("바꿀 종목은 X, H입니다", text)
        self.assertNotIn("목표 기록이 없어", text)
        for bad in ("{", json.dumps({"month": "2027-02", "target": {"A": 1.0}}), json.dumps({"month": "2027-01", "target": {"A": 0.9}})):
            (self.dir / "targets" / "target_2027-01.json").write_text(bad)
            self.assertEqual(self.report(3, at("2027-01-29"))[:2], (2, ""), bad)

    def account(self):
        sha = hashlib.sha256((self.dir / "lists" / "chosen_2026-12-24.json").read_bytes()).hexdigest()
        held = {t: 100_000 * w for t, w in FULL.items()} | {"BIL": 0.0}
        first = {"session": "2026-12-24", "rules": paper.RULES, "holdings": {}, "cash": 100_000.0, "equity": 100_000.0, "qqq_index": 1.0, "decision": None}
        buy = {"signal": "2026-12-24", "list": {"signal": "2026-12-24", "sha256": sha}, "bought": sorted(FULL), "sold": []}
        return [first, first | {"session": "2026-12-28", "holdings": held, "cash": 0.0} | buy, first | {"session": "2026-12-31", "holdings": held, "cash": 0.0}]


class Workflow(unittest.TestCase):
    TEXT = (ROOT / ".github" / "workflows" / "core_paper_daily.yml").read_text(encoding="utf-8")

    def test_a_failure_leaves_the_other_accounts_and_the_report_alone(self):
        steps = {re.match(r"(.*)", s)[1]: s for s in self.TEXT.split("      - name: ")[1:]}
        names, mine, last = list(steps), "Record the watched account of stocks chosen by reading", "Fail if a watched account failed"
        self.assertIn("continue-on-error: true", steps[mine])
        self.assertLess(names.index("Save the ledger"), names.index(mine))
        self.assertLess(names.index(mine), names.index("Store the monthly report as a Google document"))
        self.assertIn("steps.chosen.outcome == 'failure'", steps[last])
        self.assertIn('--chosen "$CHOSEN_LEDGER"', steps["Store the monthly report as a Google document"])
        self.assertIn('--approved "$RUNNER_TEMP/approved.json" --lists "$CHOSEN_INPUTS"', steps["Store the monthly report as a Google document"])
        self.assertRegex(steps["Store the monthly report as a Google document"], r'rclone copyto "\$CORE/approved_shares.json" "\$RUNNER_TEMP/approved.json"\n')
        stores = steps["Store the monthly report as a Google document"]             # the target is kept before its report, and read back next month
        self.assertIn('--targets "$RUNNER_TEMP/targets"', stores)
        self.assertLess(stores.index('"$CORE/targets/target_$month.json"'), stores.index('"$CORE/reports/$name"'))
        self.assertLess(stores.index('rclone copy "$CORE/targets" "$RUNNER_TEMP/targets"'), stores.index("monthly_report.py"))
        self.assertLess(stores.index('> "$RUNNER_TEMP/reports.txt"'), stores.index("monthly_report.py"))        # a record counts only with its report
        self.assertIn('--reports "$RUNNER_TEMP/reports.txt"', stores)
        self.assertIn("CHOSEN_OUTCOME: ${{ steps.chosen.outcome }}", stores)        # no target from an account that was not stored
        self.assertRegex(stores, r'stored=\(\)\n +if \[ "\$CHOSEN_OUTCOME" = success \]; then stored=\(--chosen-stored\); fi\n')
        self.assertRegex(stores, r'monthly_report\.py "\$\{stored\[@\]\}" ')
        self.assertIn("python tests/chosen_paper_smoke.py", steps["Check the engine on synthetic prices"])
        self.assertEqual(re.findall(r'rclone copy "([^"]*)" "\$CHOSEN_INPUTS"(.*)', steps[mine]),
                         [("$CORE/chosen", " --include 'chosen_*.json' --drive-use-created-date || exit 1")])


if __name__ == "__main__":
    unittest.main(verbosity=1)
