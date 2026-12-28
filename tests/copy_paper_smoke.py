"""Offline checks of the watched Paper account that copies 13F filings. Run: python tests/copy_paper_smoke.py"""
import contextlib
import io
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
import paper_copy as copy  # noqa: E402
import paper_core as core  # noqa: E402


def weekdays(start, end):
    d = pd.bdate_range(start, end)
    return pd.Series([x.tz_localize("America/New_York") + pd.Timedelta("16h") for x in d], index=d)


core.CALENDAR = weekdays
DAYS = pd.bdate_range("2025-12-01", "2026-04-10")
T = pd.Timestamp


def at(day, hour="18:10"):
    return pd.Timestamp(f"{day} {hour}", tz="America/New_York")


def table(moves=None, price=100.0, splits=None, days=DAYS):
    """Adjusted close from daily total returns; the close is restated for splits, as Yahoo shows it."""
    r = pd.Series(1.0, days)
    for d, v in (moves or {}).items():
        r[T(d)] = v
    adj, sp = price * r.cumprod(), pd.Series(0.0, days)
    for d, v in (splits or {}).items():
        sp[T(d)] = v
        adj = adj / v if d == max(splits) else adj
    return pd.DataFrame({"Close": adj, "Adj Close": adj, "Stock Splits": sp})


class FakeMarket(copy.Market):
    def __init__(self, tables, upto=None):
        super().__init__(DAYS[0])
        self.tables, self.upto = tables, T(upto) if upto else None

    def fetch(self, ticker):
        x = self.tables.get(ticker, pd.DataFrame())
        return x.loc[:self.upto] if len(x) and self.upto is not None else x


class FakeSource:
    def __init__(self, books, names=None):
        """books: accession -> (period, filed, {cusip: (value, shares)})"""
        self.books = books
        self.names = names or {f"{t:0>9}": t for t in ("AAA", "BBB", "CCC", "DDD", "EEE", "FFF")}

    def filings(self):
        return copy.originals(pd.DataFrame([("13F-HR", k, p, f) for k, (p, f, _) in self.books.items()],
                                           columns=["form", "accession", "period", "filed"]))

    def holdings(self, accession):
        h = {f"{t:0>9}": v for t, v in self.books[accession][2].items()}
        return pd.DataFrame.from_dict(h, orient="index", columns=["value", "shares"]).astype(float)

    def symbols(self):
        return self.names


BOOK = {"q4": ("2025-12-31", "2026-01-02", {"AAA": (600, 6), "BBB": (400, 4)})}      # both at 100 dollars


def run(tables, books, now, lines=(), start="2026-01-05", upto=None):
    lines = list(lines)
    return lines + list(copy.advance(lines, FakeMarket({"QQQ": table(), **tables}, upto), FakeSource(books), now,
                                     None if lines else T(start)))


def by_day(lines):
    return {x["session"]: x for x in lines}


class Filing(unittest.TestCase):
    def test_reads_share_positions_only(self):
        row = ("<ns1:infoTable><ns1:cusip>{}</ns1:cusip><ns1:value>{}</ns1:value><ns1:shrsOrPrnAmt><ns1:sshPrnamt>{}</ns1:sshPrnamt>"
               "<ns1:sshPrnamtType>{}</ns1:sshPrnamtType></ns1:shrsOrPrnAmt>{}</ns1:infoTable>")
        rows = [row.format("00000aaa1", 10, 1, "SH", ""), row.format("00000AAA1", 5, 2, "SH", ""),
                row.format("00000BBB1", 7, 1, "SH", "<ns1:putCall>Call</ns1:putCall>"), row.format("00000CCC1", 7, 1, "PRN", "")]
        text = ("<XML>\n<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<edgarSubmission><tableEntryTotal>4</tableEntryTotal></edgarSubmission>\n</XML>"
                "<XML>\n<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<ns1:informationTable xmlns:ns1=\"http://x\">" + "".join(rows) + "</ns1:informationTable>\n</XML>")
        d = copy.long_shares(text)
        self.assertEqual(d.to_dict("index"), {"00000AAA1": {"value": 15.0, "shares": 3.0}})
        with self.assertRaises(core.Blocked):
            copy.long_shares(text.split("</XML>")[0])

    def test_first_original_filing_of_each_quarter(self):
        d = copy.originals(pd.DataFrame([("13F-HR/A", "a", "2025-12-31", "2026-01-01"), ("13F-HR", "c", "2025-12-31", "2026-02-20"),
                                         ("13F-HR", "b", "2025-12-31", "2026-02-14"), ("13F-NT", "n", "2025-09-30", "2025-11-14")],
                                        columns=["form", "accession", "period", "filed"]))
        self.assertEqual(list(d["accession"]), ["b"])


class Decision(unittest.TestCase):
    def decide(self, tables, books, day="2026-01-30", names=None, checked=None):
        return copy.decide(T(day), FakeSource(books, names), FakeMarket(tables), checked)

    def test_newest_quarter_filed_before_the_day(self):
        books = {**BOOK, "q1": ("2026-01-15", "2026-01-30", {"BBB": (100, 1)})}
        two = {"AAA": table(), "BBB": table()}
        self.assertEqual(self.decide(two, books)[0]["accession"], "q4")                  # filed that day: not yet
        self.assertEqual(self.decide(two, books, "2026-02-02")[0]["weights"], {"BBB": 1.0})

    def test_weights_move_with_the_price_since_the_quarter(self):
        d, missing = self.decide({"AAA": table({"2026-01-12": 2.0}), "BBB": table()}, BOOK)
        self.assertEqual(missing, [])
        self.assertAlmostEqual(d["weights"]["AAA"], 1200 / 1600)
        self.assertEqual((d["reported"], d["cover"], d["period"], d["filed"]), (2, 1.0, "2025-12-31", "2026-01-02"))

    def test_thousands_and_later_splits_still_match(self):
        books = {"q4": ("2025-12-31", "2026-01-02", {"AAA": (0.6, 6), "BBB": (0.4, 4)})}
        d, _ = self.decide({"AAA": table(splits={"2026-01-12": 2.0}), "BBB": table()}, books)
        self.assertAlmostEqual(d["weights"]["AAA"], 0.6)

    def test_unidentified_names_are_left_out_and_too_many_block(self):
        books = {"q4": ("2025-12-31", "2026-01-02", {"AAA": (850, 8.5), "BBB": (150, 3)})}   # BBB: 50 reported, 100 on Yahoo
        d, _ = self.decide({"AAA": table(), "BBB": table()}, books)
        self.assertEqual((d["weights"], round(d["cover"], 2)), ({"AAA": 1.0}, 0.85))
        with self.assertRaises(core.Blocked):
            self.decide({"AAA": table(), "BBB": table()}, BOOK, names={"000000AAA": "AAA"})
        d, _ = self.decide({"AAA": table(), "BBB": table()}, BOOK, names={"000000AAA": "AAA"}, checked="q4")
        self.assertEqual(d["weights"], {"AAA": 1.0})                                      # the filing was checked before

    def test_a_manager_that_stopped_filing_blocks(self):
        with self.assertRaises(core.Blocked):
            self.decide({"AAA": table(), "BBB": table()}, {"q2": ("2025-06-30", "2025-08-14", BOOK["q4"][2])})


class Account(unittest.TestCase):
    TWO = {"AAA": table({"2026-01-07": 1.10}), "BBB": table({"2026-01-06": 5.0, "2026-01-08": 0.9})}

    def test_buys_at_the_next_close_and_follows_total_returns(self):
        n = by_day(run({**self.TWO, "QQQ": table({"2026-01-06": 1.02, "2026-01-08": 1.01})}, BOOK, at("2026-01-08")))
        self.assertEqual((n["2026-01-05"]["equity"], n["2026-01-05"]["holdings"]), (100_000.0, {}))
        self.assertEqual((n["2026-01-06"]["traded"], n["2026-01-06"]["cost"]), (100_000.0, 250.0))
        for t, v in {"AAA": 0.6 * 99_750, "BBB": 0.4 * 99_750}.items():                    # that day's jump is not earned
            self.assertAlmostEqual(n["2026-01-06"]["holdings"][t], v)
        self.assertAlmostEqual(n["2026-01-08"]["equity"], 99_750 * (0.6 * 1.1 + 0.4 * 0.9))
        self.assertAlmostEqual(n["2026-01-08"]["qqq_index"], 1.02 * 1.01)

    def test_no_trade_without_a_new_filing_and_a_full_switch_with_one(self):
        books = {**BOOK, "q1": ("2026-02-10", "2026-02-20", {"AAA": (110, 1), "CCC": (100, 1)})}
        tables = {"AAA": table({"2026-01-07": 1.10}), "BBB": table(), "CCC": table()}
        n = by_day(run(tables, books, at("2026-03-03")))
        self.assertAlmostEqual(n["2026-02-02"]["traded"], 0.0, places=6)
        old, new = n["2026-02-27"]["holdings"], n["2026-03-02"]
        total = sum(old.values())
        traded = abs(total * 110 / 210 - old["AAA"]) + old["BBB"] + total * 100 / 210
        self.assertAlmostEqual(new["traded"], traded)
        self.assertAlmostEqual(new["equity"], total - 0.0025 * traded)
        self.assertEqual(sorted(new["holdings"]), ["AAA", "CCC"])
        self.assertEqual([d for d, x in n.items() if x["decision"]], ["2026-01-05", "2026-01-30", "2026-02-27"])

    def test_catching_up_equals_daily_runs_and_never_looks_ahead(self):
        books = {**BOOK, "q1": ("2026-02-10", "2026-02-20", {"AAA": (110, 1), "CCC": (100, 1)})}
        tables = {"AAA": table({d: 1.001 for d in DAYS}, price=100 / 1.001 ** 23), "BBB": table({"2026-02-05": 0.97}), "CCC": table()}
        books["q1"][2]["AAA"] = (tables["AAA"].at[T("2026-02-10"), "Close"], 1)
        lines = []
        for d in pd.bdate_range("2026-01-05", "2026-03-10"):
            lines = run(tables, books, at(f"{d:%Y-%m-%d}"), lines, upto=f"{d:%Y-%m-%d}")
        once = run(tables, books, at("2026-03-10"))
        self.assertEqual([x["session"] for x in once], [x["session"] for x in lines])
        for a, b in zip(lines, once):
            self.assertAlmostEqual(a["equity"], b["equity"], places=6)
        self.assertEqual(run(tables, books, at("2026-03-11", "12:00"), once), once)       # an unfinished session

    def test_missing_price_waits_then_freezes_until_the_next_decision(self):
        books = {"q4": ("2025-12-31", "2026-01-02", {"AAA": (900, 9), "BBB": (100, 1)})}
        tables = {"AAA": table(), "BBB": table().loc[:"2026-01-13"]}                        # BBB stops trading
        lines = run(tables, books, at("2026-01-14"))
        self.assertEqual(lines[-1]["session"], "2026-01-13")
        lines = run(tables, books, at("2026-01-16", "08:00"), lines)
        self.assertEqual((lines[-1]["session"], lines[-1]["stale"]), ("2026-01-15", ["BBB"]))   # known: no second wait
        n = by_day(run(tables, books, at("2026-02-02"), lines))
        self.assertAlmostEqual(n["2026-01-30"]["holdings"]["BBB"], n["2026-01-13"]["holdings"]["BBB"])
        self.assertEqual(sorted(n["2026-02-02"]["holdings"]), ["AAA"])

    def test_a_price_that_arrives_after_freezing_is_credited_once(self):
        late = table({"2026-01-14": 1.2, "2026-01-15": 1.1})
        gap = {"AAA": table(), "BBB": late.drop(T("2026-01-14"))}
        lines = run(gap, BOOK, at("2026-01-16", "05:30"))[:-1]
        self.assertEqual((lines[-1]["session"], lines[-1]["stale"]), ("2026-01-14", ["BBB"]))
        n = run({"AAA": table(), "BBB": late}, BOOK, at("2026-01-20"), lines)
        before = lines[-1]["holdings"]["BBB"]
        x = by_day(n)["2026-01-15"]
        self.assertAlmostEqual(x["revision"], before * 0.2)
        self.assertEqual(sum("revised" in y for y in n), 1)

    def test_a_gap_filled_after_the_next_session_changes_nothing(self):
        whole = table({"2026-01-14": 1.2, "2026-01-15": 1.1})
        with_gap = {"AAA": table(), "BBB": whole.drop(T("2026-01-14"))}
        lines = run(with_gap, BOOK, at("2026-01-16", "05:30"))
        self.assertEqual(lines[-1]["session"], "2026-01-15")                              # its move already spans the gap
        n = run({"AAA": table(), "BBB": whole}, BOOK, at("2026-01-20"), lines)
        never = run({"AAA": table(), "BBB": whole}, BOOK, at("2026-01-20"))
        self.assertAlmostEqual(n[-1]["equity"], lines[-1]["equity"])
        self.assertAlmostEqual(n[-1]["equity"], never[-1]["equity"])

    def test_a_late_dividend_is_worth_what_it_grew_to_and_stops_at_a_sale(self):
        books = {**BOOK, "q1": ("2026-02-10", "2026-02-20", {"BBB": (100, 1)})}
        moves = {"2026-01-20": 1.1, "2026-03-04": 1.5}                                     # AAA is sold on 2026-03-02
        lines = run({"AAA": table(moves), "BBB": table()}, books, at("2026-01-22"))
        n = run({"AAA": table({**moves, "2026-01-14": 1.01}), "BBB": table()}, books, at("2026-01-23"), lines)
        start = lines[1]["holdings"]["AAA"]
        self.assertAlmostEqual(n[-1]["revision"], start * 1.1 * 0.01)
        sold = run({"AAA": table(moves), "BBB": table()}, books, at("2026-03-05"))
        m = run({"AAA": table({"2026-01-20": 1.1, "2026-02-26": 1.01, "2026-03-04": 1.5}), "BBB": table()}, books, at("2026-03-06"), sold)
        held = next(x for x in sold if x["session"] == "2026-02-25")["holdings"]["AAA"]
        self.assertAlmostEqual(m[-1]["revision"], held * 0.01)                            # nothing from the days after the sale

    def test_late_dividend_is_credited_once_and_reaches_the_index(self):
        without = {"AAA": table(), "BBB": table()}
        full = {"AAA": table({"2026-01-14": 1.01}), "BBB": table(), "QQQ": table({"2026-01-14": 1.002})}
        lines = run(without, BOOK, at("2026-01-15"))
        n = run(full, BOOK, at("2026-01-20"), lines)
        self.assertAlmostEqual(n[-1]["equity"], lines[-1]["equity"] + lines[-1]["holdings"]["AAA"] * 0.01)
        self.assertAlmostEqual(n[-1]["qqq_index"], 1.002)
        self.assertEqual(sum("revised" in x for x in n), 1)

    def test_a_halved_price_waits_for_the_split(self):
        half = table()
        half.loc["2026-01-14":, ["Close", "Adj Close"]] /= 2                              # split day, split not entered yet
        lines = run({"AAA": half, "BBB": table()}, BOOK, at("2026-01-14"))
        self.assertEqual(lines[-1]["session"], "2026-01-13")
        n = run({"AAA": table(splits={"2026-01-14": 2.0}), "BBB": table()}, BOOK, at("2026-01-15", "05:00"), lines)
        self.assertAlmostEqual(n[-1]["equity"], lines[-1]["equity"])

    def test_an_outage_or_a_huge_correction_blocks(self):
        five = ("AAA", "BBB", "CCC", "DDD", "EEE")
        books = {"q4": ("2025-12-31", "2026-01-02", {t: (100, 1) for t in five})}
        with self.assertRaises(core.Blocked):
            run({t: table().loc[:"2026-01-13"] if t != "AAA" else table() for t in five}, books, at("2026-01-20"))
        lines = run({"AAA": table(), "BBB": table()}, BOOK, at("2026-01-15"))
        with self.assertRaises(core.Blocked):
            run({"AAA": table({"2026-01-14": 1.4}), "BBB": table()}, BOOK, at("2026-01-16"), lines)
        with self.assertRaises(core.Blocked):
            run({"AAA": table(), "BBB": table(), "QQQ": table().loc[:"2026-01-13"]}, BOOK, at("2026-01-20"), lines[:3])


class Command(unittest.TestCase):
    def test_saves_each_session_and_hides_names_in_the_log(self):
        ledger = Path(tempfile.mkdtemp()) / "duquesne.jsonl"
        tables = {"AAA": table(), "BBB": table(), "QQQ": table()}
        lines = run(tables, BOOK, at("2026-01-08"))
        core.append(ledger, lines)
        for source, code, sessions in ((FakeSource(BOOK), 0, True), (None, 2, True)):
            out = io.StringIO()
            with mock.patch.object(copy, "Market", lambda start: FakeMarket(tables)), mock.patch.object(copy, "Source", lambda: source), \
                    mock.patch.object(copy, "datetime") as clock, contextlib.redirect_stdout(out):
                clock.now.return_value = (at("2026-01-15") if code == 0 else at("2026-02-03")).to_pydatetime()
                self.assertEqual(copy.main(["run", "--ledger", str(ledger)]), code)
            self.assertNotRegex(out.getvalue(), "AAA|BBB")
        kept = core.load(ledger, copy.RULES)
        self.assertEqual(kept[-1]["session"], "2026-01-29")        # the decision failed on the 30th; the days before stay
        with self.assertRaises(core.Blocked):
            core.load(ledger)                                      # not the QQQ account's ledger


class Report(unittest.TestCase):
    def test_shown_as_watched_only(self):
        lines = run({"AAA": table({"2026-01-20": 1.1}), "BBB": table()}, BOOK, at("2026-02-03"))
        html = report.watched(lines, "2026-01-30")
        for text in ("관찰", "목표 비중에는 넣지 않았습니다", "2025-12-31", "2종목", "AAA 62%", "+5.7%"):
            self.assertIn(text, html)
        self.assertIn("늦어", report.watched(lines, "2026-02-27"))
        self.assertEqual(report.watched([], "2026-01-30"), "")


    def test_an_unreadable_copy_ledger_leaves_the_qqq_report_alone(self):
        folder = Path(tempfile.mkdtemp())
        decision = {"signal": "2026-01-30", "target": {"QQQ": 1.0}}
        lines = [{"session": f"{d:%Y-%m-%d}", "month_end": True, "equity": 100_000.0, "qqq_index": 1.0, "decision": decision if i == 0 else None}
                 for i, d in enumerate(pd.bdate_range("2026-01-30", "2026-02-03"))]
        for k, text in enumerate(('{"session": "2026-01', '{"session": "2026-01-30"}\n', "[1]\n", "\xff\xfe")):
            (folder / "copy.jsonl").write_bytes(text.encode("latin-1"))
            with mock.patch.object(core, "load", lambda path: lines), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(report.main(["--ledger", "x", "--out", str(folder / str(k)), "--copy", str(folder / "copy.jsonl")]), 0)
            html = next((folder / str(k)).glob("*.html")).read_text(encoding="utf-8")
            self.assertIn("목표 비중", html)
            self.assertIn("관찰 계좌의 기록을 읽지 못했습니다", html)


class Fallback(unittest.TestCase):
    """Alpaca's close stands in for a last close that Yahoo still leaves blank; tests/data_system_smoke.py checks which ones are accepted."""
    BLANK, NEXT = T("2026-01-07"), T("2026-01-08")

    def setUp(self):
        self.start = run({"AAA": table(), "BBB": table()}, BOOK, at("2026-01-06"))      # both bought at this close

    def market(self, upto, close=None, lends=True):
        full = table({"2026-01-07": 1.02, "2026-01-08": 1.01})
        mk = FakeMarket({"QQQ": table().loc[:upto], "AAA": full.loc[:upto].drop(self.BLANK) if upto == self.BLANK else full.loc[:upto],
                         "BBB": table().loc[:upto]})
        mk.last, self.asked = upto, []

        def fill(tables, day):
            (ticker, x), = tables.items()
            self.asked.append(ticker)
            if not lends:
                return None
            if day in x.index:
                return {}
            tables[ticker] = pd.concat([x, x.iloc[-1:].set_axis([day]).assign(**{"Close": close, "Adj Close": close})])
            return {"filled": 1}
        return mk, mock.patch.object(copy.alpaca_closes, "fill", fill)

    def test_the_session_is_recorded_at_once_and_corrected_when_yahoo_differs(self):
        mk, patch = self.market(self.BLANK, close=102.5)
        with patch:
            lines = self.start + list(copy.advance(self.start, mk, FakeSource(BOOK), at("2026-01-07")))
        self.assertEqual((lines[-1]["session"], lines[-1]["ratio"]["AAA"], mk.lent), ("2026-01-07", 1.025, 1))
        mk, patch = self.market(self.NEXT)
        with patch:
            new = list(copy.advance(lines, mk, FakeSource(BOOK), at("2026-01-08")))
        self.assertEqual([x["session"] for x in new], ["2026-01-08"])
        self.assertAlmostEqual(new[0]["revised"]["2026-01-07"]["AAA"], 1.02)
        held = by_day(lines)["2026-01-06"]["holdings"]
        self.assertAlmostEqual(new[0]["equity"], lines[-1]["cash"] + held["AAA"] * (1.025 * 1.01 - 0.005) + held["BBB"])

    def test_an_event_that_yahoo_names_without_a_close_is_seen(self):
        x = table().loc[:self.BLANK]
        x.loc[self.BLANK, ["Close", "Adj Close", "Stock Splits"]] = float("nan"), float("nan"), 2.0
        mk, seen = FakeMarket({"AAA": x}), []
        mk.last = self.BLANK
        with mock.patch.object(copy.alpaca_closes, "fill", lambda tables, day: seen.append(tables["AAA"].at[day, "Stock Splits"]) or {"wait": 1}):
            self.assertFalse(mk.has("AAA", self.BLANK))
        self.assertEqual((seen, mk.lent), ([2.0], 0))

    def test_without_alpaca_the_session_waits_and_it_is_asked_once(self):
        mk, patch = self.market(self.BLANK, lends=False)
        with patch:
            self.assertEqual(list(copy.advance(self.start, mk, FakeSource(BOOK), at("2026-01-07"))), [])
        self.assertEqual((len(self.asked), mk.lent), (1, 0))


class Workflow(unittest.TestCase):
    def test_only_the_watched_accounts_get_the_alpaca_key(self):
        text = (ROOT / ".github" / "workflows" / "core_paper_daily.yml").read_text(encoding="utf-8")
        steps = {s.split("\n")[0]: s for s in text.split("      - name: ")[1:]}
        self.assertEqual([n for n, s in steps.items() if "secrets.ALPACA" in s],
                         ["Record the watched account of QLD, gold and trend-following", "Record the watched copy account",
                          "Record the watched account of AI picks", "Record the watched account that is managed actively",
                          "Record the watched account that leaves QQQ in a warning",
                          "Record the watched account that holds more or less of the market by its state", "Record the watched account of at most eight stocks and bills",
                          "Record the watched account of stocks chosen by reading",
                          "Store prices of the private watch list"])

    def test_a_failure_leaves_the_qqq_account_and_the_report_alone(self):
        text = (ROOT / ".github" / "workflows" / "core_paper_daily.yml").read_text(encoding="utf-8")
        steps = {re.match(r"(.*)", s)[1]: s for s in text.split("      - name: ")[1:]}
        names = list(steps)
        watched, last = "Record the watched copy account", "Fail if a watched account failed"
        self.assertIn("continue-on-error: true", steps[watched])
        self.assertLess(names.index("Save the ledger"), names.index(watched))
        self.assertLess(names.index(watched), names.index("Store the monthly report as a Google document"))
        self.assertEqual(names[-1], last)
        self.assertIn("steps.copy.outcome == 'failure'", steps[last])


if __name__ == "__main__":
    unittest.main()
