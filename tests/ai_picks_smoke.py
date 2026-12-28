"""Offline checks of the AI stock picks: reading files, sealed scores, picks, grades and the watched account. Run: python tests/ai_picks_smoke.py"""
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
import ai_picks as ai  # noqa: E402
import monthly_report as report  # noqa: E402
import paper_ai as paper  # noqa: E402
import paper_core as core  # noqa: E402

T = pd.Timestamp


def weekdays(start, end):
    d = pd.bdate_range(start, end)
    return pd.Series([x.tz_localize("America/New_York") + pd.Timedelta("16h") for x in d], index=d)


core.CALENDAR = weekdays
DAYS = pd.bdate_range("2026-11-02", "2027-04-30")


def at(day, hour="18:10"):
    return pd.Timestamp(f"{day} {hour}", tz="America/New_York")


# ---------------------------------------------------------------- reading files
def fact(rows, unit="USD"):
    return {"units": {unit: [dict(zip(("start", "end", "val", "filed"), r)) for r in rows]}}


def year(y, values, filed=None):
    """One fiscal year as companies report it: three quarters, their year-to-date sums and the full year, no fourth quarter."""
    e = [f"{y}-03-31", f"{y}-06-30", f"{y}-09-30", f"{y}-12-31"]
    s = [f"{y}-01-01", f"{y}-04-01", f"{y}-07-01"]
    rows = [(s[i], e[i], values[i], filed or e[i]) for i in range(3)]
    return rows + [(s[0], e[i], sum(values[: i + 1]), filed or e[i]) for i in (1, 2, 3)]


class Numbers(unittest.TestCase):
    def test_fourth_quarter_is_the_year_minus_nine_months(self):
        q = ai.flows({"Revenues": fact(year(2025, [10, 11, 12, 20]))}, "sales")
        self.assertEqual(q.to_dict(), {T("2025-03-31"): 10, T("2025-06-30"): 11, T("2025-09-30"): 12, T("2025-12-31"): 20})

    def test_cash_flow_reported_year_to_date_only(self):
        rows = [("2025-01-01", "2025-03-31", 5, "2025-05-01"), ("2025-01-01", "2025-06-30", 12, "2025-08-01"), ("2025-01-01", "2025-09-30", 21, "2025-11-01")]
        self.assertEqual(list(ai.flows({"NetCashProvidedByUsedInOperatingActivities": fact(rows)}, "cfo")), [5, 7, 9])

    def test_average_share_counts_are_weighted_by_time(self):
        def counts(full):
            rows = [("2025-01-01", "2025-03-31", 100, "2025-05-01"), ("2025-04-01", "2025-06-30", 100, "2025-08-01"), ("2025-07-01", "2025-09-30", 100, "2025-11-01"),
                    ("2025-01-01", "2025-09-30", 100, "2025-11-01"), ("2025-01-01", "2025-12-31", full, "2026-02-01")]
            return ai.flows({"WeightedAverageNumberOfDilutedSharesOutstanding": fact(rows, "shares")}, "shares")
        self.assertEqual(list(counts(100)), [100] * 4)
        self.assertAlmostEqual(counts(105)[T("2025-12-31")], (105 * 365 - 100 * 273) / 92)
        self.assertEqual(counts(1000).index[-1], T("2025-09-30"))               # split ten for one between the two filings: no number

    def test_newest_tag_wins_and_an_older_name_of_the_same_line_fills_history(self):
        old, new = year(2024, [1, 2, 3, 4]) + year(2025, [10, 11, 12, 20]), year(2025, [10, 11, 12, 20]) + [("2026-01-01", "2026-03-31", 14, "2026-05-01")]
        q = ai.flows({"SalesRevenueNet": fact(old), "Revenues": fact(new),
                      "RevenueFromContractWithCustomerExcludingAssessedTax": fact([(s, e, v / 2, f) for s, e, v, f in new])}, "sales")
        self.assertEqual((len(q), q.iloc[0], q.iloc[-1], q[T("2025-12-31")]), (9, 1, 14, 20))

    def test_restated_values_replace_the_first_ones(self):
        rows = [("2025-01-01", "2025-03-31", 5, "2025-05-01"), ("2025-01-01", "2025-03-31", 6, "2026-05-01")]
        self.assertEqual(list(ai.flows({"Revenues": fact(rows)}, "sales")), [6])
        self.assertEqual(list(ai.flows({}, "sales")), [])

    def test_text_and_ranked_values(self):
        sales = year(2024, [100e6] * 4) + year(2025, [110e6, 120e6, 130e6, 150e6])
        facts = {"Revenues": fact(sales), "CostOfRevenue": fact([(s, e, v / 2, f) for s, e, v, f in sales]),
                 "OperatingIncomeLoss": fact(year(2024, [10e6] * 4) + year(2025, [11e6, 12e6, 13e6, 30e6])), "NetIncomeLoss": fact(year(2025, [5e6] * 4)),
                 "NetCashProvidedByUsedInOperatingActivities": fact(year(2025, [9e6] * 4)),
                 "PaymentsToAcquirePropertyPlantAndEquipment": fact(year(2025, [4e6] * 4)),
                 **{k: {"units": {"USD": [{"end": "2025-12-31", "val": v, "filed": "2026-02-01"}]}} for k, v in (
                     ("Assets", 340e6), ("CashAndCashEquivalentsAtCarryingValue", 10e6), ("LongTermDebt", 1e6), ("LongTermDebtAndCapitalLeaseObligations", 90e6))}}
        lines, v = ai.numbers(facts, cap=1e9)
        self.assertEqual(lines[-2], "2025-12 | 150m | +50% | 50% | 20% | 5m | 5m")
        self.assertIn("return on assets without cash, before tax 20%; free cash flow yield 2.0%; cash 10m; long-term debt 90m", lines[-1])
        self.assertNotIn(" -;", lines[-1])                                      # what is missing is left out
        self.assertAlmostEqual(v["growth"], 0.5)
        self.assertAlmostEqual(v["faster"], 0.5 - (0.1 + 0.2 + 0.3) / 3)
        self.assertAlmostEqual(v["margin"], 0.1)
        self.assertEqual(ai.numbers({})[0], ["Quarters: no usable numbers"])
        self.assertNotIn("stop at", "".join(lines))
        self.assertIn("(Tagged numbers stop at 2025-12; the quarter to 2026-03-31 is only in the release below.)", ai.numbers(facts, reported="2026-03-31")[0])

    def test_a_bank_without_a_sales_tag(self):
        facts = {"InterestIncomeExpenseNet": fact(year(2025, [30e6] * 4)), "NoninterestIncome": fact(year(2025, [10e6] * 4)),
                 "Revenues": fact(year(2018, [1e6] * 4)), "NetIncomeLoss": fact(year(2025, [6e6] * 4)), "IncomeTaxExpenseBenefit": fact(year(2025, [2e6] * 4))}
        self.assertIn("2025-12 | 40m | - | - | 20% | 6m | -", ai.numbers(facts)[0])          # no pre-tax tag either: net income plus tax


class Release(unittest.TestCase):
    PAGE = ("<html><head><title>x</title></head><body><p>Exhibit 99.1</p><p>Acme raises full-year outlook</p><p>Sales rose 20% to $1.2&nbsp;billion.</p>"
            "<p>&#8220;Our people did an outstanding job this quarter and we could not be prouder of what they built,&#8221; said the chief executive.</p>"
            "<p>- more -</p><p>_______</p><p>Acme Reports Third Quarter Results – Page 2</p><table><tr><td>Sales</td><td>1,200</td></tr></table><table>" + "<tr><td>Item</td><td>1</td></tr>" * 200 + "</table>"
            + "".join(f"<p>Segment {i} did what it did this quarter in every region it serves.</p>" for i in range(60))
            + "<p>Acme now expects sales of $5.0 billion to $5.2 billion for the full year 2026.</p>"
              "<p>Forward-Looking Statements</p><p>Acme expects many things that may not happen in fiscal 2030.</p></body></html>")

    def test_opening_and_outlook_without_large_tables_or_boilerplate(self):
        first, later = ai.release(ai.plain(self.PAGE), head=300)
        self.assertEqual(first[:3], ["Acme raises full-year outlook", "Sales rose 20% to $1.2 billion.", "Sales 1,200"])
        self.assertEqual(later, ["Acme now expects sales of $5.0 billion to $5.2 billion for the full year 2026."])
        self.assertNotIn("Item 1", " ".join(first))

    @staticmethod
    def page(*parts, filler=60):
        """A release: a headline, `filler` paragraphs without figures and then `parts`; those that are not HTML become paragraphs."""
        dull = [f"Segment {i} did what it did this quarter in every region it serves." for i in range(filler)]
        return ai.plain("".join(p if p.startswith("<") else f"<p>{p}</p>" for p in ("Acme reports a good quarter with sales of $5 billion", *dull, *parts)))

    def test_text_laid_out_in_a_table_is_kept(self):
        prose = "<td>Sales rose 9% to $11 billion because people paid more often with cards at home and abroad.</td>"
        lines = ai.plain("<p>Acme</p><table>" + f"<tr>{prose}<td>12%</td></tr>" * 9 + "</table>")
        self.assertEqual(sum("rose 9% to $11 billion" in x for x in lines), 9)

    def test_an_outlook_table_or_list_needs_only_its_heading(self):
        rows = "".join(f"<tr><td>Revenue line {i}</td><td>$15.{i} - $16.{i}</td></tr>" for i in range(30))
        for heading in ("Fourth Quarter Outlook", "Acme provides the following guidance:"):
            _, later = ai.release(self.page(heading, f"<table>{rows}</table>"))
            self.assertIn("Revenue line 0 $15.0 - $16.0 Revenue line 1", later[-1])
            _, later = ai.release(self.page(heading, "&#8226; Tax rate of 11% &#8226; Capital spending of $2 billion", "Nothing else was said."))
            self.assertEqual(later[-2:], ["• Tax rate of 11%", "• Capital spending of $2 billion"])
        _, later = ai.release(self.page("Third Quarter Results", f"<table>{rows}</table>", "Tax rate of 11%"))
        self.assertEqual(later, [])

    def test_a_defined_term_is_not_a_quotation(self):
        text = "Acme Inc. (the “Company”) said that sales rose 9% to $11 billion in the third quarter of 2026 (the “Quarter”), helped by prices."
        said = "“We are proud of the 9% growth that our people reached in this quarter, and there is more to come from them,” said the chief."
        first, _ = ai.release(self.page(text, said, text.replace("“", '"').replace("”", '"'), filler=0))
        self.assertEqual(len(first), 3)

    def test_an_outlook_after_the_legal_part_counts_when_there_is_no_other(self):
        end = ("Non-GAAP Measures", "Acme expects many things that may not happen in fiscal 2030.", "2027 Outlook", "Sales of $6 billion")
        self.assertEqual(ai.release(self.page(*end))[1], ["Sales of $6 billion"])
        self.assertEqual(ai.release(self.page("Outlook", "Sales of $7 billion", *end))[1], ["Sales of $7 billion"])

    def test_an_opening_without_figures_is_followed_by_the_first_part_with_them(self):
        results = [f"Income of unit {i} rose {i}% to $3 billion in the third quarter, more than the $2 billion of a year ago." for i in range(1, 40)]
        first, _ = ai.release(self.page(*results))
        self.assertEqual(first[first.index("[further down]") + 1:][:2], results[:2])
        self.assertLess(sum(map(len, first)), 3000)
        lines = self.page(*results)
        lines.insert(25, "Free cash flow is expected to rise by $1 billion")                  # in the part of the opening that gives way
        self.assertIn(lines[25], ai.release(lines)[1])
        self.assertNotIn("[further down]", ai.release(self.page(*results, filler=0))[0])

    def test_the_figures_of_a_long_paragraph_are_kept(self):
        text = "Our guidance for 2027 is as follows. " + "Demand is hard to foresee and may change with the weather or the mood of travellers. " * 19 + "We expect sales growth of 7% to 9%."
        [got] = ai.release(self.page(text))[1]
        self.assertTrue(got.startswith("Our guidance for 2027 is as follows. Demand is hard") and got.endswith(" We expect sales growth of 7% to 9%."), got)
        self.assertLessEqual(len(got), 900)

    def test_the_first_exhibit_99_is_taken_and_menus_are_not(self):
        row = '<tr><td>{}</td><td><a href="{}">x</a></td><td scope="row">{}</td><td>9</td></tr>'
        page = '<a href="/index.htm">Home</a><table>' + row.format(1, "/ix?doc=/Archives/edgar/data/1/2/k.htm", "8-K") + \
            row.format(3, "/Archives/edgar/data/1/2/b.htm", "EX-99.2") + row.format(2, "/Archives/edgar/data/1/2/a.htm", "EX-99.1") + "</table>"
        self.assertEqual(ai.exhibit(page), "/Archives/edgar/data/1/2/a.htm")
        self.assertIsNone(ai.exhibit("<a href='/index.htm'>Home</a>"))

    def test_reaction_starts_at_the_right_close(self):
        d = pd.bdate_range("2026-11-02", periods=5)
        stock, spy = pd.Series([100, 100, 110, 121, 121.0], d), pd.Series(100.0, d)
        for when, want in (("2026-11-04T12:00Z", (0.10, 0.10)), ("2026-11-03T21:30Z", (0.10, 0.10)), ("2026-11-04T21:30Z", (0.10, 0.0))):
            got = ai.reaction(stock, spy, pd.Timestamp(when))
            self.assertAlmostEqual(got[0], want[0])
            self.assertAlmostEqual(got[1], want[1])


class Downloads(unittest.TestCase):
    def test_a_new_sec_number_gets_the_quarters_of_the_old_one(self):
        old = {"NetIncomeLoss": fact(year(2023, [1, 2, 3, 4]) + year(2024, [1, 2, 3, 4]) + year(2025, [5, 6, 7, 8]) + year(2022, [1, 2, 3, 4]))}
        new = {"NetIncomeLoss": fact([(s, e, v, "2026-08-01") for s, e, v in (("2025-04-01", "2025-06-30", 6), ("2025-07-01", "2025-09-30", 7),
                                                                              ("2026-04-01", "2026-06-30", 9), ("2026-07-01", "2026-09-30", 10))])}
        other = {"NetIncomeLoss": fact(year(2025, [1, 6, 1, 1]))}                      # the same number by chance in one quarter
        asked = []

        def get(session, url, **_):
            asked.append(url)
            data = ({"data": [{"cik": c, "val": 6} for c in (3, 2, 9)] + [{"cik": 4, "val": 5}]} if "/frames/" in url else {"facts": {"us-gaap": {2: old, 3: other, 9: new}[int(url[-15:-5])]}})
            return mock.Mock(content=json.dumps(data).encode())
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(ai, "get_with_retry", get):
            q = ai.flows(ai.tagged(9, Path(tmp), None), "net")
            self.assertEqual((len(q), q.iloc[0], q.iloc[-1]), (18, 1, 10))
            self.assertIn("https://data.sec.gov/api/xbrl/frames/us-gaap/NetIncomeLoss/USD/CY2025Q2.json", asked)
            asked.clear()
            self.assertEqual(len(ai.flows(ai.tagged(2, Path(tmp), None), "net")), 16)     # on disk, and enough quarters of its own
            self.assertEqual(asked, [])

    def test_a_number_without_tagged_data_does_not_stop_the_month(self):
        def get(session, url, **_):
            raise RuntimeError(f"GET failed after 4 attempts: {url}: {status} Client Error")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(ai, "get_with_retry", get):
            status = 404                                                                # the first weeks of a new holding company
            self.assertEqual(ai.tagged(9, Path(tmp), None), {})
            status = 503                                                                # an outage: build again later
            with self.assertRaises(RuntimeError):
                ai.tagged(8, Path(tmp), None)

    def test_estimates_refused_for_a_while_are_asked_for_again(self):
        asked, stop = [], []

        def get(url, **_):
            asked.append(url.rsplit("/", 1)[1])
            if asked[-1] in stop:
                raise KeyboardInterrupt
            if len(asked) <= 5:                                                         # the largest companies come first
                raise RuntimeError("401")
            return mock.Mock(status_code=200, json=lambda: {"quoteSummary": {"result": [{"price": {"n": asked[-1]}}]}})
        yahoo = {"yfinance": mock.Mock(), "yfinance.data": mock.Mock(YfData=lambda: mock.Mock(get=get))}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(sys.modules, yahoo), mock.patch("time.sleep"):
            path = Path(tmp) / "estimates.json"
            rows = ai.analysts(["NVDA", "AAPL", "KO"], path)
            self.assertEqual((set(rows), json.loads(path.read_text())), ({"NVDA", "AAPL", "KO"}, rows))
            stop.append("GE")
            with self.assertRaises(KeyboardInterrupt):                                  # stopped: what came before is on disk
                ai.analysts(["NVDA", "V", "GE"], path)
            self.assertEqual(set(json.loads(path.read_text())), {"NVDA", "AAPL", "KO", "V"})

    def test_a_failed_price_download_is_repeated_alone(self):
        d, asked = pd.date_range("2026-12-01", periods=3), []

        def load(names, threads, **_):
            asked.append((tuple(names), threads))
            ok = [t for t in names if t != "NO" and (t != "GS" or not threads)]            # GS: "database is locked" among the threads
            return pd.concat({"Adj Close": pd.DataFrame(5.0, d, ok).reindex(columns=names)}, axis=1)
        with mock.patch.dict(sys.modules, {"yfinance": mock.Mock(download=load)}):
            got = ai.download(["SPY", "GS", "NO"])
        self.assertEqual((sorted(got.columns), got["GS"].tolist()), (["GS", "SPY"], [5.0] * 3))
        self.assertEqual(asked, [(("SPY", "GS", "NO"), 4), (("GS",), False), (("NO",), False)])


class Companies(unittest.TestCase):
    def test_one_share_class_each_and_new_listings_get_a_ticker(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "identifiers"
            p.mkdir()
            (p / "cusip_ticker_map.csv").write_text("security_key,ticker,status\n000000AA1,AA,verified\n000000AA2,AAB,verified\n000000CC1,CC,verified\n")
            (p / "index_extra_tickers.csv").write_text("security_key,ticker,name_word\n")
            (p / "sec_company_profile.csv").write_text("ticker,cik\nCC,3\n")
            h = pd.DataFrame({"cusip": ["000000AA1", "000000AA2", "000000CC1", "000000DD1"], "isin": "", "name": ["ALPHA", "ALPHA", "CEE", "DEE"], "pct": ["3", "2", "1", "4"]})
            d = ai.companies(h, {"AA": "1", "AAB": "1", "DD": "4"}, 3, Path(tmp), symbols=lambda: {"000000DD1": "DD"})
        self.assertEqual(list(zip(d["ticker"], d["cik"])), [("DD", "4"), ("AA", "1"), ("CC", "3")])

    def test_industries(self):
        self.assertEqual([ai.industry(x) for x in ("3674", 7372, "6021", "6211", "6311", "6798", "2834", None)],
                         ["Hardware", "Software", "Banks", "Markets", "Insurance", "Property", "Hlth", "Other"])


# ---------------------------------------------------------------- scores
class Folder(unittest.TestCase):
    def test_only_a_retry_of_the_same_month_reuses_a_folder(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(ai, "sec_session", side_effect=ConnectionError):
            for month, error in (("2026-12", ConnectionError), ("2026-12", ConnectionError), ("2027-01", SystemExit)):
                with self.assertRaises(error):
                    ai.build(month, Path(tmp) / "a")
            (Path(tmp) / "b").mkdir()
            (Path(tmp) / "b" / "answers_01.txt").write_text("AA|61|2|1|0|-1|0|x")
            with self.assertRaises(SystemExit):
                ai.build("2026-12", Path(tmp) / "b")


def scored(n=60, groups=6):
    return pd.DataFrame({"name": "x", "cik": "1", "industry": [f"G{i % groups}" for i in range(n)], "beta": 1.0, "weight": 1.0, "p": [99 - i for i in range(n)],
                         **{k: 0 for k in ai.PARTS}, "why": "이유"}, index=pd.Index([f"T{i:02d}" for i in range(n)], name="ticker"))


def store(folder, month, rows, when, reader="one"):
    head = {"schema": ai.SCHEMA, "month": month, "companies": len(rows), "reader": reader, "sealed_at_utc": "2026-12-01T00:00:00+00:00"}
    path = Path(folder) / f"scores_{month}.jsonl"
    path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in [head, *rows.reset_index().to_dict("records")]) + "\n", encoding="utf-8")
    os.utime(path, (at(*when).timestamp(),) * 2)
    return path


class Scores(unittest.TestCase):
    def seal(self, text, tickers=("AA", "BB")):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "build.json").write_text(json.dumps({"schema": ai.SCHEMA, "month": "2026-12", "companies": len(tickers)}))
            pd.DataFrame({"ticker": tickers, "name": "x", "cik": "0001", "weight": 1.0, "industry": "Hlth", "beta": 1.0, "sha": "00ff", "batch": 1}).to_csv(out / "companies.csv", index=False)
            (out / "answers_01.txt").write_text(text, encoding="utf-8")
            path = ai.seal("2026-12", out, "reader")
            with self.assertRaises(SystemExit):                                  # written once
                ai.seal("2026-12", out, "reader")
            return ai.load_scores(path)

    def test_sealed_file_round_trip(self):
        f = self.seal("BB | 40 | 0 | -1 | 0 | 1 | -2 | 재고가 늘었다\nAA|61|2|1|0|-1|0|수주가 늘었다\n")
        self.assertEqual((f["month"], list(f["rows"].index), list(f["rows"]["p"])), ("2026-12", ["AA", "BB"], [61, 40]))
        self.assertEqual(f["rows"].at["AA", "cik"], "0001")

    def test_incomplete_or_impossible_answers_are_not_sealed(self):
        good = "BB|40|0|-1|0|1|-2|x\n"
        for bad in ("", "AA|61|2|1|0|-1|0|\n", "AA|100|2|1|0|-1|0|x\n", "AA|61|3|1|0|-1|0|x\n", "AA|61|2|1|0|-1|1|x\n", "AA|61.5|2|1|0|-1|0|x\n",
                    "AA|61|2|1|0|-1|0|x\nAA|60|2|1|0|-1|0|x\n", "AA|61|2|1|0|-1|0|x\nCC|60|2|1|0|-1|0|x\n", "AA|61|2|1|0|x\n"):
            with self.assertRaises(SystemExit, msg=bad):
                self.seal(good + bad)

    def test_stored_time_is_never_before_the_seal(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = ai.load_scores(store(tmp, "2026-12", scored(), ("2026-11-01",)))
        self.assertEqual(f["stored"], pd.Timestamp("2026-12-01T00:00Z"))


class Picks(unittest.TestCase):
    def test_best_names_with_equal_weights(self):
        w = ai.choose(scored())
        self.assertEqual(sorted(w), [f"T{i:02d}" for i in range(20)])
        self.assertEqual(set(w.values()), {0.05})

    def test_held_names_stay_until_they_leave_the_first_forty(self):
        w = ai.choose(scored(), ["T39", "T40", "GONE"])
        self.assertEqual(sorted(w), [f"T{i:02d}" for i in range(19)] + ["T39"])

    def test_at_most_six_from_one_industry(self):
        d = scored()
        d.loc[d.index[:10], "industry"] = "One"
        w = ai.choose(d)
        self.assertEqual((len(w), sum(d.at[t, "industry"] == "One" for t in w)), (20, 6))
        self.assertNotIn("T06", w)

    def test_ties_go_to_the_parts_then_to_the_larger_company(self):
        d = scored(3)
        d["p"] = 50
        d.loc["T02", "quality"], d.loc["T01", "weight"] = 1, 2.0
        self.assertEqual(ai.ranking(d), ["T02", "T01", "T00"])


class Grade(unittest.TestCase):
    def test_industry_and_market_moves_are_not_skill(self):
        g = np.random.default_rng(1)
        d = scored(200, 8)
        d["beta"], d["p"] = g.uniform(0.5, 2, 200), g.integers(1, 100, 200)
        d["industry"] = pd.cut(d["p"], 8, labels=[f"G{i}" for i in range(8)]).astype(str)
        luck = d["industry"].map({f"G{i}": i / 100 for i in range(8)}) + 0.05 * d["beta"]           # the better scored industries rose more
        noise = pd.Series(g.normal(0, 0.03, 200), d.index)
        x = ai.grade(d, luck + noise)
        self.assertGreater(x["corr_plain"], 0.4)
        self.assertLess(abs(x["corr"]), 0.2)
        inside = d["p"] - d.groupby("industry")["p"].transform("mean")                          # better names within each industry
        self.assertGreater(ai.grade(d, luck + noise + 0.005 * inside)["corr"], 0.3)

    def test_missing_returns_are_left_out(self):
        d = scored(200, 8)
        r = pd.Series(np.linspace(0.1, -0.1, 200), d.index)
        r.iloc[:5] = np.nan
        x = ai.grade(d, r)
        self.assertEqual(x["names"], 195)
        self.assertGreater(x["top"], x["others"])

    def test_verdict(self):
        good, weak = [0.05, 0.01] * 12, [0.10, -0.09] * 12
        self.assertEqual(ai.verdict(good[:23], {}), "running")
        self.assertEqual(ai.verdict(good, {24: True}), "pass")
        self.assertEqual(ai.verdict(good, {24: False}), "running")                              # behind QQQ: wait for the last look
        self.assertEqual(ai.verdict([-x for x in good], {24: True}), "fail")
        self.assertEqual(ai.verdict(good + good[:12], {24: False, 36: False}), "watch")
        self.assertEqual(ai.verdict(weak + weak[:12], {24: True, 36: True}), "fail")


# ---------------------------------------------------------------- account
class FakeMarket(paper.copy.Market):
    def __init__(self, moves=None, gone=None, upto=None):
        """moves: ticker -> {day: total return}; gone: ticker -> days without a price."""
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
        self.second = scored()
        self.second["p"] = [99 - (i - 30) % 60 for i in range(60)]              # T30 is now first, T00 is 31st
        store(self.tmp.name, "2026-12", scored(), ("2027-01-01", "04:00"))

    def run_to(self, now, lines=(), **market):
        lines = list(lines)
        return lines + list(paper.advance(lines, FakeMarket(**market), paper.score_files(Path(self.tmp.name)), now))

    def test_opens_at_the_last_close_before_the_scores_and_buys_at_the_next(self):
        n = self.run_to(at("2027-01-05"), moves={"T00": {"2027-01-04": 1.5, "2027-01-05": 1.2}, "QQQ": {"2027-01-04": 1.01}})
        self.assertEqual([x["session"] for x in n], ["2026-12-31", "2027-01-01", "2027-01-04", "2027-01-05"])   # weekday calendar: 1 January counts
        self.assertEqual((n[0]["equity"], n[0]["month_end"], n[0]["holdings"]), (100_000.0, True, {}))
        self.assertEqual((n[1]["traded"], n[1]["cost"], len(n[1]["holdings"])), (100_000.0, 250.0, 20))
        self.assertEqual(n[1]["scores"]["month"], "2026-12")
        self.assertAlmostEqual(n[-1]["equity"], 99_750 / 20 * (19 + 1.5 * 1.2))
        self.assertAlmostEqual(n[-1]["qqq_index"], 1.01)

    def test_nothing_happens_without_a_score_file_or_before_the_close(self):
        (Path(self.tmp.name) / "scores_2026-12.jsonl").unlink()
        self.assertEqual(self.run_to(at("2027-01-05")), [])
        store(self.tmp.name, "2026-12", scored(), ("2027-01-04", "16:30"))      # stored after the close: the next close trades
        n = self.run_to(at("2027-01-05"))
        self.assertEqual([(x["session"], "scores" in x) for x in n], [("2027-01-04", False), ("2027-01-05", True)])

    def test_new_scores_switch_the_names_and_grade_the_old_ones(self):
        moves = {f"T{i:02d}": {"2027-01-11": 1.10 - i / 500} for i in range(60)} | {"T05": {"2027-01-11": 1.09, "2027-02-01": 1.3}}
        before = self.run_to(at("2027-01-29"), moves=moves)
        self.assertEqual(sum("scores" in x for x in before), 1)                 # a month-end without new scores changes nothing
        self.assertAlmostEqual(sum(x.get("traded", 0.0) for x in before), 100_000.0)
        store(self.tmp.name, "2027-01", self.second, ("2027-02-01", "04:00"))
        n = self.run_to(at("2027-02-02"), before, moves=moves)
        x = next(y for y in n if y["session"] == "2027-02-01")
        self.assertEqual(sorted(x["holdings"]), sorted({*(f"T{i:02d}" for i in range(10)), *(f"T{i}" for i in range(30, 40))}))
        self.assertGreater(x["cost"], 0)
        self.assertEqual((x["grade"]["month"], x["grade"]["from"], x["grade"]["names"]), ("2026-12", "2027-01-01", 60))
        self.assertGreater(x["grade"]["corr"], 0.8)
        self.assertEqual(paper.standing(n)[1], "running")
        self.assertEqual([y["session"] for y in n if y["month_end"]], ["2026-12-31", "2027-01-29"])

    def test_one_run_equals_daily_runs(self):
        store(self.tmp.name, "2027-01", self.second, ("2027-02-01", "04:00"))
        moves = {f"T{i:02d}": {d: 1 + 0.001 * ((i * 7 + k) % 5 - 2) for k, d in enumerate(DAYS)} for i in range(60)}
        lines = []
        for d in pd.bdate_range("2027-01-01", "2027-02-10"):
            lines = self.run_to(at(f"{d:%Y-%m-%d}"), lines, moves=moves, upto=f"{d:%Y-%m-%d}")
        once = self.run_to(at("2027-02-10"), moves=moves)
        self.assertEqual([x["session"] for x in once], [x["session"] for x in lines])
        for a, b in zip(lines, once):
            self.assertAlmostEqual(a["equity"], b["equity"], places=6)
            self.assertEqual("grade" in a, "grade" in b)

    def test_a_missing_price_waits_and_a_dead_stock_keeps_its_last_price(self):
        store(self.tmp.name, "2027-01", self.second, ("2027-02-01", "04:00"))
        gone = {"T50": pd.bdate_range("2027-01-20", DAYS[-1])}                  # scored, never held
        n = self.run_to(at("2027-02-01"), gone=gone)
        self.assertEqual(n[-1]["session"], "2027-01-29")                        # the grade may still get its price
        n = self.run_to(at("2027-02-03", "08:00"), n, gone=gone)
        self.assertEqual((n[-1]["session"], next(x for x in n if "grade" in x)["grade"]["names"]), ("2027-02-02", 60))

    def test_a_score_file_changed_after_use_blocks(self):
        lines = self.run_to(at("2027-01-05"))
        changed = scored()
        changed.loc["T00", "p"] = 1
        store(self.tmp.name, "2026-12", changed, ("2027-01-01", "04:00"))
        with self.assertRaises(core.Blocked):
            self.run_to(at("2027-01-06"), lines)
        (Path(self.tmp.name) / "scores_2026-12.jsonl").unlink()
        with self.assertRaises(core.Blocked):
            self.run_to(at("2027-01-06"), lines)
        (Path(self.tmp.name) / "scores_2026-12.jsonl").write_text("{}\n")
        with self.assertRaises(core.Blocked):
            paper.score_files(Path(self.tmp.name))

    def test_prices_reach_back_to_the_trade_that_is_still_to_be_graded(self):
        n = self.run_to(at("2027-01-05"))
        self.assertEqual(paper.prices_from([], at("2027-01-05")), T("2027-01-05") - paper.copy.WINDOW)
        self.assertEqual(paper.prices_from(n, at("2027-01-06")), T("2027-01-05") - paper.copy.WINDOW)
        later = [*n, n[-1] | {"session": "2027-12-01"}]                         # eleven months without new scores
        self.assertLess(paper.prices_from(later, at("2027-12-02")), T("2027-01-01"))

    def test_a_failed_test_stops_the_account(self):
        store(self.tmp.name, "2027-01", self.second, ("2027-02-01", "04:00"))
        with mock.patch.object(paper, "verdict", lambda corrs, ahead: "fail" if corrs else "running"):
            n = self.run_to(at("2027-02-10"))
            self.assertEqual((n[-1]["session"], "grade" in n[-1]), ("2027-02-01", True))
            store(self.tmp.name, "2027-02", scored(), ("2027-02-20", "04:00"))
            self.assertEqual(self.run_to(at("2027-02-26"), n), n)
            ledger = Path(self.tmp.name) / "ai_picks.jsonl"
            ledger.write_text("".join(json.dumps(x) + "\n" for x in n), encoding="utf-8")
            text = report.picks_file(ledger, "2027-02-26")
        self.assertIn("2027-02-01 종가에 계좌를 멈췄습니다", text)
        self.assertNotIn("늦어", text)

    def test_logs_hold_no_names(self):
        ledger = Path(self.tmp.name) / "ai_picks.jsonl"
        keep, paper.copy.Market = paper.copy.Market, lambda start: FakeMarket()
        self.addCleanup(setattr, paper.copy, "Market", keep)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = paper.main(["run", "--ledger", str(ledger), "--scores", self.tmp.name])
        self.assertIn("[ai_paper]", out.getvalue())
        self.assertNotRegex(out.getvalue(), r"T\d\d")
        self.assertIn(code, (0, 2))

    def test_the_monthly_report_shows_it_as_watched_only(self):
        store(self.tmp.name, "2027-01", self.second, ("2027-02-01", "04:00"), "two")
        n = self.run_to(at("2027-02-26"), moves={"T00": {"2027-01-20": 2.0}, "QQQ": {"2027-01-20": 1.01}})
        ledger = Path(self.tmp.name) / "ai_picks.jsonl"
        ledger.write_text("".join(json.dumps(x) + "\n" for x in n), encoding="utf-8")
        first, second = report.picks_file(ledger, "2027-01-29"), report.picks_file(ledger, "2027-02-26")
        for text in ("관찰만 하는 AI 종목 선별", "+4.7%", "+1.0%", "2027-01-01 종가에 고른 20종목입니다: T00, T01", "첫 채점은", "목표 비중에는 넣지 않았습니다"):
            self.assertIn(text, first)
        self.assertNotRegex(first, "새로 담은|모델이")
        for text in ("2027-02-01 종가에 고른 20종목", "새로 담은 종목은 T30, T31", "뺀 종목은 T10, T11", "채점은 1번 했고", "모델이 one에서 two로", "24번째와 36번째"):
            self.assertIn(text, second)
        self.assertEqual(report.picks_file(ledger, "2026-11-30"), "")
        self.assertIn("늦어", report.picks_file(ledger, "2027-03-31"))
        self.assertIn("다음 종가에", report.picks_file(ledger, "2026-12-31"))
        ledger.write_text('{"session": "2027', encoding="utf-8")
        self.assertIn("기록을 읽지 못했습니다", report.picks_file(ledger, "2027-01-29"))


class Workflow(unittest.TestCase):
    TEXT = (ROOT / ".github" / "workflows" / "core_paper_daily.yml").read_text(encoding="utf-8")

    def test_a_failure_leaves_the_other_accounts_and_the_report_alone(self):
        steps = {re.match(r"(.*)", s)[1]: s for s in self.TEXT.split("      - name: ")[1:]}
        names, mine, last = list(steps), "Record the watched account of AI picks", "Fail if a watched account failed"
        self.assertIn("continue-on-error: true", steps[mine])
        self.assertLess(names.index("Save the ledger"), names.index(mine))
        self.assertLess(names.index(mine), names.index("Store the monthly report as a Google document"))
        self.assertEqual(names[-1], last)
        self.assertIn("steps.ai.outcome == 'failure'", steps[last])
        self.assertIn('--ai "$AI_LEDGER"', steps["Store the monthly report as a Google document"])

    def test_scores_are_only_read(self):
        self.assertEqual(re.findall(r'rclone copy "([^"]*)" "(\$AI_[^"]*)"(.*)', self.TEXT),
                         [("$CORE/ai_picks", "$AI_SCORES", " --include 'scores_*.jsonl' --drive-use-created-date || exit 1")])      # not the uploader's file time


if __name__ == "__main__":
    unittest.main(verbosity=1)
