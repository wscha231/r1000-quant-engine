"""Offline checks of the core Paper account and its monthly report. Run: python tests/core_paper_smoke.py"""
import json
import re
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "qqq_core"))
import monthly_report as report  # noqa: E402
import paper_core as core  # noqa: E402


def weekdays(start, end):
    d = pd.bdate_range(start, end)
    return pd.Series([x.tz_localize("America/New_York") + pd.Timedelta("16h") for x in d], index=d)


core.CALENDAR = weekdays
DAYS = pd.bdate_range("2026-01-05", "2026-03-10")


def raw(close=None, dividends=None, split=None, days=DAYS):
    """A Yahoo-style table: closes and dividends restated for later splits, adjusted close consistent with both."""
    px = pd.Series(100.0, days) if close is None else pd.Series(close, days, dtype=float)
    div = pd.Series(0.0, days)
    for d, v in (dividends or {}).items():
        div[pd.Timestamp(d)] = v
    sp = pd.Series(0.0, days)
    if split:
        sp[pd.Timestamp(split[0])] = split[1]
        div[days < pd.Timestamp(split[0])] /= split[1]
        px[days < pd.Timestamp(split[0])] /= split[1]
    adj = ((px + div) / px.shift()).fillna(1).cumprod()
    return pd.DataFrame({"Close": px, "Adj Close": adj, "Dividends": div, "Stock Splits": sp})


def at(day, hour="18:10"):
    return pd.Timestamp(f"{day} {hour}", tz="America/New_York")


def daily(table, first, last, seen=lambda t, d: t[t.index <= d]):
    lines = []
    for d in pd.bdate_range(first, last):
        lines += core.advance(lines, core.as_traded(seen(table, d)), at(f"{d:%Y-%m-%d}"))[0]
    return lines


class Account(unittest.TestCase):
    def test_opens_then_buys_whole_shares_at_the_next_close(self):
        n = daily(raw(close=[100 + i for i in range(len(DAYS))]), "2026-01-05", "2026-01-07")
        self.assertEqual((n[0]["shares"], n[0]["cash"]), (0, 100_000.0))
        shares = int(100_000 // (101 * 1.0025))
        self.assertEqual((n[1]["bought"], n[1]["price"], n[1]["signal"]), (shares, 101.0, "2026-01-05"))
        self.assertAlmostEqual(n[1]["cash"], 100_000 - shares * 101 * 1.0025)
        self.assertAlmostEqual(n[2]["equity"], n[1]["cash"] + shares * 102)
        self.assertEqual(n[2]["bought"], 0)

    def test_dividend_is_cash_until_the_session_after_month_end(self):
        n = {x["session"]: x for x in daily(raw(dividends={"2026-01-20": 5.0}), "2026-01-05", "2026-02-03")}
        held = n["2026-01-19"]["shares"]
        self.assertAlmostEqual(n["2026-01-20"]["cash"] - n["2026-01-19"]["cash"], held * 5.0)
        self.assertEqual(n["2026-01-30"]["decision"], {"signal": "2026-01-30", "target": {"QQQ": 1.0}})
        self.assertEqual([d for d, x in n.items() if x.get("bought")], ["2026-01-06", "2026-02-02"])
        self.assertGreaterEqual(n["2026-02-02"]["cash"], 0)
        self.assertAlmostEqual(n["2026-02-03"]["qqq_index"], 1.05)

    def test_split_keeps_the_value(self):
        close = [100.0] * 10 + [50.0] * (len(DAYS) - 10)
        table = raw(close=close, dividends={"2026-01-08": 2.0}, split=(DAYS[10], 2.0))
        # What Yahoo showed before the split day was not yet restated.
        before = raw(dividends={"2026-01-08": 2.0})
        n = daily(None, "2026-01-05", "2026-01-21", lambda _, d: (table if d >= DAYS[10] else before).loc[:d])
        a, b = n[9], n[10]
        self.assertEqual(b["shares"], a["shares"] * 2)
        self.assertAlmostEqual(b["equity"], a["equity"])
        self.assertAlmostEqual(b["qqq_index"], a["qqq_index"])
        self.assertEqual(n, core.advance([], core.as_traded(table), at("2026-01-21"), DAYS[0])[0])

    def test_catching_up_gives_the_same_ledger_as_daily_runs(self):
        table = raw(close=[100 + i % 7 for i in range(len(DAYS))], dividends={"2026-02-10": 0.8})
        lines = daily(table, "2026-01-05", "2026-01-14")
        more, waiting = core.advance(lines, core.as_traded(table), at("2026-03-05"))
        self.assertEqual((lines + more, waiting), (daily(table, "2026-01-05", "2026-03-05"), []))

    def test_never_uses_an_unfinished_or_future_session(self):
        px = core.as_traded(raw())
        lines = core.advance([], px, at("2026-01-06", "12:00"))[0]
        self.assertEqual([x["session"] for x in lines], ["2026-01-05"])
        self.assertEqual(core.advance(lines, px, at("2026-01-06", "16:10")), ([], []))
        self.assertEqual(core.advance(lines, px, at("2026-01-06", "16:31"))[0][0]["session"], "2026-01-06")

    def test_missing_price_stops_there_and_is_filled_later(self):
        table = raw()
        lines = daily(table, "2026-01-05", "2026-01-07")
        gap = table.copy()
        gap.loc["2026-01-09", "Close"] = float("nan")
        new, waiting = core.advance(lines, core.as_traded(gap), at("2026-01-12"))
        self.assertEqual([x["session"] for x in new], ["2026-01-08"])
        self.assertEqual(waiting, [pd.Timestamp("2026-01-09"), pd.Timestamp("2026-01-12")])
        rest = core.advance(lines + new, core.as_traded(table), at("2026-01-12"))[0]
        self.assertEqual([x["session"] for x in rest], ["2026-01-09", "2026-01-12"])

    def test_late_dividend_is_credited_once(self):
        full, without = raw(dividends={"2026-01-20": 5.0}), raw()
        n = daily(None, "2026-01-05", "2026-01-23",
                  lambda _, d: (without if d <= pd.Timestamp("2026-01-21") else full).loc[:d])
        by = {x["session"]: x for x in n}
        self.assertEqual(by["2026-01-22"]["late_dividends"], {"2026-01-20": 5.0})
        self.assertNotIn("late_dividends", by["2026-01-23"])
        self.assertAlmostEqual(n[-1]["equity"], daily(full, "2026-01-05", "2026-01-23")[-1]["equity"])
        self.assertAlmostEqual(n[-1]["qqq_index"], 1.05)
        until = [x for x in n if x["session"] <= "2026-01-21"]     # the same after two missed days
        self.assertEqual(until + core.advance(until, core.as_traded(full), at("2026-01-23"))[0], n)

    def test_changed_or_inconsistent_prices_block(self):
        lines = daily(raw(), "2026-01-05", "2026-01-07")
        with self.assertRaises(core.Blocked):
            core.advance(lines, core.as_traded(raw(close=[101.0] * len(DAYS))), at("2026-01-08"))
        older = raw()                              # an earlier recorded close changes, the last one does not
        older.loc["2026-01-06", ["Close", "Adj Close"]] = [102.0, 1.02]
        with self.assertRaises(core.Blocked):
            core.advance(lines, core.as_traded(older), at("2026-01-08"))
        bad = raw(dividends={"2026-01-20": 5.0})
        bad["Dividends"] = 0.0
        with self.assertRaises(core.Blocked):
            core.as_traded(bad)


    def test_a_close_without_its_adjusted_close_waits(self):
        lines, table = daily(raw(), "2026-01-05", "2026-01-07"), raw()
        table.loc["2026-01-08":, "Adj Close"] = float("nan")
        self.assertEqual(core.advance(lines, core.as_traded(table), at("2026-01-08")), ([], [pd.Timestamp("2026-01-08")]))
        table = raw()
        table.loc["2026-01-08", "Dividends"] = float("nan")
        with self.assertRaises(core.Blocked):
            core.as_traded(table)

    def test_late_dividend_gives_the_same_benchmark_when_prices_moved(self):
        close = [100.0] * 11 + [95.0] + [190.0] * (len(DAYS) - 12)        # 5 dollars go ex on 2026-01-20
        full, without = raw(close=close, dividends={"2026-01-20": 5.0}), raw(close=close)
        n = daily(None, "2026-01-05", "2026-01-23",
                  lambda _, d: (without if d <= pd.Timestamp("2026-01-21") else full).loc[:d])
        self.assertAlmostEqual(n[-1]["qqq_index"], 2.0)
        self.assertAlmostEqual(n[-1]["qqq_index"], daily(full, "2026-01-05", "2026-01-23")[-1]["qqq_index"])


class Ledger(unittest.TestCase):
    def test_old_lines_are_kept_and_an_interrupted_write_changes_nothing(self):
        p = Path(tempfile.mkdtemp()) / "x" / "qqq100.jsonl"
        lines = daily(raw(), "2026-01-05", "2026-01-09")
        core.append(p, lines[:3])
        first = p.read_bytes()
        p.with_name(p.name + ".tmp").write_text("half a li")       # a run that died before the swap
        self.assertEqual(core.load(p), lines[:3])
        core.append(p, lines[3:])
        self.assertTrue(p.read_bytes().startswith(first))
        self.assertEqual(core.load(p), lines)

    def test_damaged_or_foreign_ledger_blocks(self):
        d = Path(tempfile.mkdtemp())
        lines = daily(raw(), "2026-01-05", "2026-01-08")
        other = [{**lines[0], "rules": {**core.RULES, "cost": 0.0}}] + lines[1:]
        for i, bad in enumerate((lines[::-1], lines + lines[-1:], other, [])):
            p = d / f"{i}.jsonl"
            p.write_text("".join(json.dumps(x) + "\n" for x in bad))
            with self.assertRaises(core.Blocked):
                core.load(p)
        (d / "cut.jsonl").write_text(json.dumps(lines[0]) + "\n" + json.dumps(lines[1])[:40])
        with self.assertRaises(core.Blocked):
            core.load(d / "cut.jsonl")


class Report(unittest.TestCase):
    STATE = [["거시·금리", "2026-01-31", "정상"]]

    def test_follows_month_end_decisions_only(self):
        lines = daily(raw(dividends={"2026-01-20": 5.0}), "2026-01-05", "2026-02-04")
        self.assertIsNone(report.latest(lines[:5]))
        self.assertEqual(report.latest(lines), ("2026-02", {"QQQ": 1.0}, {"QQQ": 1.0}, "2026-01-30"))
        self.assertEqual(report.month_after("2026-12-31"), "2027-01")
        html = report.build("2026-02", {"QQQ": 1.0}, {"QQQ": 1.0}, lines, "2026-01-30", None, self.STATE)
        for text in ("2026년 2월", "목표는 QQQ 100%입니다", "바꿀 종목은 없습니다", "+5.0%", "<p>없습니다.</p>"):
            self.assertIn(text, html)

    def test_account_opened_on_a_month_end_gets_that_report(self):
        lines = daily(raw(), "2026-01-30", "2026-02-04")
        self.assertEqual(report.latest(lines), ("2026-02", {"QQQ": 1.0}, {}, "2026-01-30"))
        self.assertIn("바꿀 종목은 QQQ입니다", report.build(*report.latest(lines)[:3], lines, "2026-01-30", None, self.STATE))

    def test_command_before_and_after_the_first_record(self):
        d = Path(tempfile.mkdtemp())
        ledger, run = d / "qqq100.jsonl", ["--ledger", str(d / "qqq100.jsonl"), "--out", str(d / "report")]
        self.assertEqual(report.main(run), 0)            # the account has not opened yet
        for last, files in (("2026-01-05", []), ("2026-02-04", ["target_2026-02.json", "월간보고서_2026-02.html"])):
            ledger.unlink(missing_ok=True)
            core.append(ledger, daily(raw(), "2026-01-05", last))
            self.assertEqual(report.main(run), 0)
            self.assertEqual(sorted(p.name for p in (d / "report").glob("*")), files)

    def test_changes_and_stale_data_are_named(self):
        stocks = [{"account": "main", "genesis_signal_session": "2026-12-18", "return_since_start": -0.0024}]
        state = report.data_state(["macro/macro_20260101.tar.gz", "prices/private_store_20260130.tar",
                                   "sec_fails/cnsfails202601a.zip"], None, date(2026, 2, 2))
        self.assertEqual([r[2] for r in state], ["없음", "오래됨", "정상", "정상", "확인 필요"])
        html = report.build("2026-02", {"QQQ": 0.6, "A&B": 0.4}, {"QQQ": 1.0}, [], "2026-01-30", stocks, state)
        for text in ("바꿀 종목은 QQQ, A&amp;B입니다", "늘리기", "줄이기", "Main (20종목)", "-0.2%",
                     "자료 확인: 이익 추정치 (없음, 마지막 없음)"):
            self.assertIn(text, html)


class Workflow(unittest.TestCase):
    def test_writes_only_to_its_own_folder(self):
        text = (ROOT / ".github" / "workflows" / "core_paper_daily.yml").read_text(encoding="utf-8")
        self.assertIn("github.ref == 'refs/heads/master'", text)
        targets = re.findall(r'rclone copyto (?:"\$\{asdoc\[@\]\}" )?"[^"]*" "([^"\s]*)', text)
        self.assertEqual(len(targets), 33)
        for t in targets:
            self.assertTrue(t.startswith(("$CORE/", "$RUNNER_TEMP/", "$LEDGER", "$MIX_LEDGER", "$COPY_LEDGER", "$AI_LEDGER", "$ACTIVE_LEDGER",
                                          "$GUARD_LEDGER", "$LADDER_LEDGER", "$FOCUS_LEDGER", "$CHOSEN_LEDGER")), t)
        self.assertEqual(set(re.findall(r"rclone (delete\w*|purge|sync|move\w*)", text)), set())


if __name__ == "__main__":
    unittest.main()
