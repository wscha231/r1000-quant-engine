"""AI stock picks: the monthly reading files, the sealed scores, the picks and the grade. RESEARCH ONLY.

Rules: prereg/AI_PICKS_V1.md. Reading files hold Yahoo data and scores are the owner's: both stay in the private store.

  python research/qqq_core/ai_picks.py build --month 2026-12 --dir <private>                    # reading files, 8 companies each
  python research/qqq_core/ai_picks.py list --month 2026-12 --dir <private>                     # the answers so far, best first
  python research/qqq_core/ai_picks.py seal --month 2026-12 --dir <private> --reader <model>    # answers_*.txt -> scores_2026-12.jsonl
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "data_system" / "collectors")]
from common import PUBLIC, get_with_retry, sec_session, security_key  # noqa: E402
from sec_company_profile import ff12  # noqa: E402

GUIDE = HERE / "prereg" / "AI_PICKS_V1.md"
SCHEMA = "ai_picks_v1"
COMPANIES, BATCH = 200, 8                     # companies read each month, companies per reading file
PICKS, KEEP, PER_INDUSTRY = 20, 40, 6         # names held, rank a held name may fall to, names from one industry
IN_TIME = pd.Timedelta(days=10)               # after the month's last close; a month that was missed is not made up later
THIN = 0.1                                    # more companies than this without a last close, estimates or numbers: do not read
PARTS = {"quality": (-2, 2), "direction": (-2, 2), "unnoticed": (-2, 2), "price": (-2, 2), "warning": (-2, 0)}
ANSWER = ["ticker", "p", *PARTS, "why"]
QUARTER, SAME = (75, 125), 6                  # days in one fiscal quarter; dates this close are the same period end
SPLIT = 0.75, 1.35                            # a quarter's share count outside this range of the year's average: a split between two filings
YEAR = pd.Timedelta(days=365)
TAGS = {
    "sales": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "RevenuesNetOfInterestExpense", "SalesRevenueNet",
              "RevenueFromContractWithCustomerIncludingAssessedTax", "RegulatedAndUnregulatedOperatingRevenue"],
    "gross": ["GrossProfit"], "cost": ["CostOfRevenue", "CostOfGoodsAndServicesSold"], "oper": ["OperatingIncomeLoss"],
    "pretax": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
               "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"],
    "tax": ["IncomeTaxExpenseBenefit"],
    "net": ["NetIncomeLoss", "NetIncomeLossAvailableToCommonStockholdersBasic", "ProfitLoss"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets",
              "PaymentsToAcquireOtherPropertyPlantAndEquipment", "PaymentsToAcquireOtherProductiveAssets", "PaymentsForCapitalImprovements"],
    "shares": ["WeightedAverageNumberOfDilutedSharesOutstanding"], "interest": ["InterestIncomeExpenseNet"], "fees": ["NoninterestIncome"],
    # values at one date
    "assets": ["Assets"], "cash": ["CashAndCashEquivalentsAtCarryingValue"], "equity": ["StockholdersEquity"],
    "debt": ["LongTermDebt", "LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations", "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities",
             "LongTermNotesAndLoans", "UnsecuredLongTermDebt", "ConvertibleDebtNoncurrent", "ConvertibleLongTermNotesPayable"],
    "liquid": ["MarketableSecuritiesCurrent", "ShortTermInvestments", "AvailableForSaleSecuritiesDebtSecuritiesCurrent"],
    "stock": ["InventoryNet"], "due": ["AccountsReceivableNetCurrent"], "backlog": ["RevenueRemainingPerformanceObligation"]}
UNITS = {"shares": "shares"}
ITEMS = {"1.01": "material agreement", "1.03": "bankruptcy", "2.01": "acquisition or sale closed", "2.05": "restructuring",
         "2.06": "impairment", "4.01": "auditor change", "4.02": "past statements not reliable", "5.01": "change of control",
         "5.02": "director or officer change", "8.01": "other event"}
RANKED = {"r6": "6-month return", "r12": "12-month return", "revision": "next-year EPS change in 90 days", "pe": "price to next-year earnings",
          "yield": "free cash flow yield", "assets": "return on assets", "growth": "sales growth", "faster": "change in sales growth",
          "margin": "change in margin over a year"}


# ---------------------------------------------------------------- companies
def holdings(session, public: Path = PUBLIC) -> pd.DataFrame:
    """Shares in the newest IWB filing: the repository's copy, or EDGAR's as soon as a newer one is out."""
    import sec_iwb_membership as iwb
    h = pd.read_csv(public / "iwb_membership" / "iwb_nport_holdings.csv.gz", dtype=str).fillna("")
    newest = iwb.list_filings(session, iwb.IWB_SERIES_ID, 1)[0]
    if newest["accession"] in set(h["accession"]):
        h = h[h["as_of_date"] == h["as_of_date"].max()]
    else:
        day, rows = iwb.parse_holdings(get_with_retry(session, newest["doc"]).text, iwb.IWB_SERIES_ID)
        h = pd.DataFrame(rows).assign(as_of_date=day)
    return h[h["asset_cat"] == "EC"]


def companies(h: pd.DataFrame, listed: dict[str, str], count: int, public: Path = PUBLIC, symbols=None) -> pd.DataFrame:
    """The largest `count` companies by index weight, one share class each: ticker, name, cik ('' if unknown), weight."""
    m = pd.read_csv(public / "identifiers" / "cusip_ticker_map.csv", dtype=str).fillna("")
    m = m[(m["status"] == "verified") & (m["ticker"] != "")]
    extra = pd.read_csv(public / "identifiers" / "index_extra_tickers.csv", dtype=str).fillna("")
    known = dict(zip(extra["security_key"], extra["ticker"])) | dict(zip(m["security_key"], m["ticker"]))
    old = pd.read_csv(public / "identifiers" / "sec_company_profile.csv", dtype=str).fillna("").set_index("ticker")["cik"].to_dict()
    d = pd.DataFrame({"key": [security_key(c, i) for c, i in zip(h["cusip"], h["isin"])], "name": h["name"].to_numpy(),
                      "weight": h["pct"].astype(float).to_numpy()}).sort_values(["weight", "key"], ascending=[False, True]).head(2 * count)
    if not set(d["key"]) <= set(known):        # a new listing: the SEC's fails-to-deliver files name its ticker
        if symbols is None:
            from paper_copy import symbols
        known = symbols() | known
    d["ticker"] = d["key"].map(known).fillna("")
    d["cik"] = [listed.get(t) or old.get(t, "") for t in d["ticker"]]
    d = d[(d["ticker"] != "") & ~d["name"].duplicated()]
    return d[~(d["cik"].duplicated() & (d["cik"] != ""))].drop(columns="key").head(count).reset_index(drop=True)


def industry(sic) -> str:
    """The 12 Fama-French industries, with technology and finance split: their parts often move apart."""
    name, code = ff12(sic) or "Other", int(sic) if str(sic or "").isdigit() else 0
    if name == "BusEq":
        return "Software" if code >= 7000 else "Hardware"
    if name == "Money":
        return "Banks" if code < 6200 else "Markets" if code < 6300 else "Insurance" if code < 6500 else "Property"
    return name


# ---------------------------------------------------------------- reported numbers
def flows(facts: dict, line: str) -> pd.Series:
    """The value of each single quarter by period end: as reported, or the difference of two year-to-date values.

    Share counts are averages over time, so theirs is the difference of count times days, over the days of the quarter.
    """
    found = []
    for tag in TAGS[line]:
        newest: dict = {}
        for x in facts.get(tag, {}).get("units", {}).get(UNITS.get(line, "USD"), []):
            if x.get("start"):
                k = date.fromisoformat(x["start"]).toordinal(), date.fromisoformat(x["end"]).toordinal()
                newest[k] = max(newest.get(k, ("", 0.0)), (x["filed"], float(x["val"])))
        last = max((e for _, e in newest), default=0)
        rows = sorted((filed, s, e, v) for (s, e), (filed, v) in newest.items() if e > last - 5.2 * 365)      # a later filing overwrites
        q = {e: v for _, s, e, v in rows if QUARTER[0] <= e - s + 1 <= QUARTER[1]}
        for start in sorted({s for _, s, _, _ in rows}):
            run = {e: v for _, s, e, v in rows if abs(s - start) <= SAME}
            for e0, e1 in zip(sorted(run), sorted(run)[1:]):
                if QUARTER[0] <= e1 - e0 <= QUARTER[1] and not any(abs(e1 - e) <= SAME for e in q):
                    if line != "shares":
                        q[e1] = run[e1] - run[e0]
                    elif SPLIT[0] < ratio(v := (run[e1] * (e1 - start + 1) - run[e0] * (e0 - start + 1)) / (e1 - e0), run[e1]) < SPLIT[1]:
                        q[e1] = v
        if q:
            found.append({e: q[e] for e in sorted(q)})
    if not found:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    # The tag with the newest quarter; for sales the largest of those, because the others are parts of the total.
    found.sort(key=lambda q: (max(q), q[max(q)] if line == "sales" else 0), reverse=True)
    best = found[0]
    for q in found[1:]:
        if all(abs(q[e] - best[e]) <= 0.02 * abs(best[e]) for e in q.keys() & best.keys()):      # the same line under an older tag
            best = q | best
    return pd.Series({pd.Timestamp.fromordinal(e): best[e] for e in sorted(best)}, dtype=float)


def levels(facts: dict, line: str) -> pd.Series:
    """Balance-sheet values by date. Of the tags that are up to date the largest is taken: the others are parts of it."""
    found = []
    for tag in TAGS[line]:
        rows = sorted((x["filed"], x["end"], float(x["val"])) for x in facts.get(tag, {}).get("units", {}).get("USD", []) if not x.get("start"))
        found.append({date.fromisoformat(e): v for _, e, v in rows})
    newest = max((max(at) for at in found if at), default=None)
    best = max((at for at in found if at and (newest - max(at)).days <= 45), key=lambda at: at[max(at)], default={})
    return pd.Series({pd.Timestamp(e): best[e] for e in sorted(best)}, dtype=float, index=pd.DatetimeIndex(sorted(best)))


def near(s: pd.Series, day: pd.Timestamp, slack: int = 12) -> float:
    if not len(s):
        return np.nan
    gap = np.abs((s.index - day).days)
    return float(s.iloc[gap.argmin()]) if gap.min() <= slack else np.nan


def ratio(a: float, b: float) -> float:
    return a / b if np.isfinite(a) and np.isfinite(b) and b > 0 else np.nan


def num(x: float, form: str = "{:+.0%}") -> str:
    return form.format(x) if x is not None and np.isfinite(x) else "-"


def money(x: float) -> str:
    return "-" if not np.isfinite(x) else f"{x / 1e9:.1f}bn" if abs(x) >= 1e10 else f"{x / 1e9:.2f}bn" if abs(x) >= 1e9 else f"{x / 1e6:.0f}m"


def numbers(facts: dict, cap: float = np.nan, reported: str = "", lender: bool = False, quarters: int = 9) -> tuple[list[str], dict]:
    """The last quarters and a few ratios as text lines, and the values that are ranked across companies.

    `reported`: the period of the newest quarterly or annual report; tagged numbers sometimes arrive later.
    `lender`: banks, brokers and insurers; their cash flow holds customers' money and says nothing about earnings.
    """
    q = {k: flows({} if lender and k == "cfo" else facts, k) for k in
         ("sales", "gross", "cost", "oper", "pretax", "tax", "net", "cfo", "capex", "shares", "interest", "fees")}
    q["pretax"] = q["pretax"].combine_first((q["net"] + q["tax"]).dropna())
    sales, bank = q["sales"], (q["interest"] + q["fees"]).dropna()
    if len(bank) and (not len(sales) or bank.index[-1] > sales.index[-1] + QUARTER[0] * YEAR / 365):
        sales = q["sales"] = bank            # a bank that tags no total: net interest income plus other income
    if not len(sales):
        return ["Quarters: no usable numbers"], {}
    end = sales.index[-1]
    profit = "oper" if len(q["oper"]) and q["oper"].index[-1] >= end - pd.Timedelta(days=SAME) else "pretax"
    margin = pd.Series({e: ratio(near(q[profit], e), sales[e]) for e in sales.index})
    growth = pd.Series({e: ratio(sales[e], near(sales, e - YEAR)) - 1 for e in sales.index})
    out = [f"Quarters: end | sales | yoy | gross margin | {'operating' if profit == 'oper' else 'pre-tax'} margin | net income | free cash flow"]
    for e in sales.index[-quarters:]:
        gross = near(q["gross"], e)
        gross = gross if np.isfinite(gross) else sales[e] - near(q["cost"], e)
        out.append(" | ".join([f"{e:%Y-%m}", money(sales[e]), num(growth[e]), num(ratio(gross, sales[e]), "{:.0%}"), num(margin[e], "{:.0%}"),
                               money(near(q["net"], e)), money(near(q["cfo"], e) - near(q["capex"], e))]))
    if reported and pd.Timestamp(reported) > end + QUARTER[0] * YEAR / 365:
        out.append(f"(Tagged numbers stop at {end:%Y-%m}; the quarter to {reported} is only in the release below.)")
    ttm = {k: sum(near(q[k], end - i * YEAR / 4, 25) for i in range(4)) for k in (profit, "net", "cfo", "capex")}
    at = {(k, i): near(levels(facts, k), end - i * YEAR, 20) for i in (0, 1)
          for k in ("assets", "cash", "equity", "debt", "liquid", "stock", "due", "backlog")}
    cash = at["cash", 0] + np.nan_to_num(at["liquid", 0])
    assets = ratio(ttm[profit], at["assets", 0] - np.nan_to_num(cash))
    earned = ratio(ttm["cfo"] - ttm["capex"], cap)
    days = lambda k, i, base: num(ratio(at[k, i], near(q[base], end - i * YEAR)) * 91, "{:.0f}")  # noqa: E731
    parts = [("return on assets without cash, before tax", num(assets, "{:.0%}")), ("return on equity", num(ratio(ttm["net"], at["equity", 0]), "{:.0%}")),
             ("free cash flow yield", num(earned, "{:.1%}")), ("cash", money(cash)), ("long-term debt", money(at["debt", 0])),
             ("diluted shares yoy", num(ratio(near(q["shares"], end), near(q["shares"], end - YEAR)) - 1, "{:+.1%}")),
             ("inventory days", days("stock", 0, "cost")), ("a year ago", days("stock", 1, "cost")),
             ("receivable days", days("due", 0, "sales")), ("a year ago", days("due", 1, "sales")),
             ("contracted backlog", money(at["backlog", 0])), ("backlog yoy", num(ratio(at["backlog", 0], at["backlog", 1]) - 1))]
    out.append("Last four quarters: " + "; ".join(f"{k} {v}" for k, v in parts if v not in ("-", "0")))
    return out, {"yield": earned, "assets": assets, "growth": growth[end], "faster": growth[end] - growth.iloc[-4:-1].mean(),
                 "margin": margin[end] - near(margin, end - YEAR)}


# ---------------------------------------------------------------- earnings release
AHEAD = re.compile(r"(?i)outlook|guidance|expects?\b|expected to|anticipat|full[- ]year|fiscal (year )?20\d\d|backlog|remaining performance"
                   r"|rais(es|ed|ing)|lower(s|ed|ing)? (its|our)|reaffirm")
PLAIN = re.compile(r"(?i)^(exhibit|ex-)\s*99|\.html?$|\bpage \d+$|^document$|^news release$|^[\W_]*(more)?[\W_]*$|@|^for (immediate|further|more) "
                   r"|^tel(ephone)?\b|table of contents|webcast|conference call|dial[- ]in"
                   r"|^(media|investors?|contacts?)\b.{0,60}$|^these (non-gaap|statements)|^certain statements|^in addition to providing"
                   r"|non-gaap (financial )?measures? (is|are|include|exclude|should)")
QUOTE = re.compile(r"[\"“”][^\"“”]{60,}[\"“”]?")        # what managers say about their own quarter
STOP = re.compile(r"(?i)^\W*(cautionary|forward[- ]looking (statements?|information)|safe harbor|about non-gaap|use of non-gaap"
                  r"|non-gaap (financial )?(measures|information)|explanation of non-gaap)")


def plain(page: str) -> list[str]:
    """Readable lines of a filing page. Large tables are left out: the numbers come from the tagged data."""
    def table(m: re.Match) -> str:
        t = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m[0])))
        return "\n" + t + "\n" if len(t) < 700 or (len(t) < 2500 and re.search(r"(?i)outlook|guidance", t)) else "\n"
    page = re.sub(r"(?is)<(script|style|title|ix:header)\b.*?</\1>", " ", page)
    page = re.sub(r"(?i)<(br|/p|/div|/tr|/li|/h\d)[^>]*>", "\n", re.sub(r"(?is)<table\b.*?</table>", table, page))
    lines = (re.sub(r"[ \t\xa0\u200b]+", " ", x).strip() for x in html.unescape(re.sub(r"<[^>]+>", " ", page)).splitlines())
    return [x for x in lines if len(x) > 2]


def release(lines: list[str], head: int = 2400, more: int = 1400, longest: int = 500) -> tuple[list[str], list[str]]:
    """The opening of an earnings release and, from the rest, the paragraphs that look ahead (those with figures first). No quotes."""
    stop = next((i for i, x in enumerate(lines) if i > 8 and STOP.match(x)), len(lines))
    body = [x for x in lines[:stop] if not PLAIN.search(x) and len(QUOTE.sub("", x)) > len(x) / 2]
    first, size = [], 0
    while body and size < head:
        first.append(body.pop(0)[: 2 * longest])
        size += len(first[-1])
    later = [(i, x[:longest]) for i, x in enumerate(body) if len(x) > 40 and AHEAD.search(x)]
    later.sort(key=lambda r: (not re.search(r"\d", r[1]) or not re.search(r"(?i)outlook|guidance|expect", r[1]), r[0]))
    kept, size = [], 0
    for i, x in later:
        if size < more:
            kept.append((i, x))
            size += len(x)
    return first, [x for _, x in sorted(kept)]


def exhibit(index: str) -> str | None:
    """Address of the first Exhibit 99 on a filing's index page."""
    rows = re.findall(r'(?s)href="(?:/ix\?doc=)?(/Archives/[^"]+\.(?:htm|html|txt))"(?:(?!</tr>).)*?<td[^>]*>\s*(EX-99[^<]*?)\s*</td>', index)
    return min(rows, key=lambda r: (r[1] != "EX-99.1", r[1]))[0] if rows else None


def filings(sub: dict) -> pd.DataFrame:
    r = sub["filings"]["recent"]
    return pd.DataFrame({"form": r["form"], "accession": r["accessionNumber"], "period": r["reportDate"], "day": r["filingDate"],
                         "at": pd.to_datetime(r["acceptanceDateTime"], utc=True), "items": r["items"]})


# ---------------------------------------------------------------- prices and estimates
def price_facts(close: pd.DataFrame, market: str = "SPY") -> pd.DataFrame:
    """Past total returns, distance from the year's high, volatility and beta at the last close of every ticker."""
    last = close.ffill(limit=3).iloc[-1]
    r = close.pct_change(fill_method=None).iloc[-252:]
    out = pd.DataFrame({f"r{m}": last / close.ffill(limit=5).iloc[-1 - 21 * m] - 1 if len(close) > 21 * m else np.nan for m in (1, 3, 6, 12, 36)})
    out["high"] = last / close.iloc[-252:].max() - 1
    out["vol"] = r.std() * 252 ** 0.5
    both = r.notna().mul(r[market].notna(), axis=0)
    x = both.mul(r[market], axis=0).where(both)
    out["beta"] = ((r - r.where(both).mean()) * (x - x.mean())).mean() / x.var(ddof=0)
    out.loc[both.sum() < 120, "beta"] = np.nan
    return out


def reaction(close: pd.Series, spy: pd.Series, at: pd.Timestamp) -> tuple[float, float]:
    """Return relative to SPY on the first session after a release, and from that close to now. Sessions close at 16:00 New York time."""
    local = at.tz_convert("America/New_York")
    day = local.normalize().tz_localize(None) + pd.Timedelta(days=int(local.hour >= 16))
    both = (close / spy).dropna()
    old, new = both[both.index < day], both[both.index >= day]
    return (float(new.iloc[0] / old.iloc[-1] - 1), float(new.iloc[-1] / new.iloc[0] - 1)) if len(old) and len(new) else (np.nan, np.nan)


def estimates(data: dict | None) -> tuple[list[str], dict]:
    """Analyst estimates and valuation from one Yahoo record, and the values that are ranked across companies."""
    data = data or {}
    val = lambda d, k: v.get("raw") if isinstance(v := (d or {}).get(k), dict) else v  # noqa: E731
    f = lambda d, k: float(x) if isinstance(x := val(d, k), (int, float)) else np.nan  # noqa: E731
    s, p = data.get("defaultKeyStatistics") or {}, data.get("price") or {}
    cap, last, change = f(p, "marketCap"), f(p, "regularMarketPrice"), np.nan
    pe = ratio(last, f(s, "forwardEps"))
    out = [f"Value: market value {money(cap)}; price to next-year earnings {num(pe, '{:.0f}')}, to past-year earnings {num(ratio(last, f(s, 'trailingEps')), '{:.0f}')}; "
           f"enterprise value to sales {num(f(s, 'enterpriseToRevenue'), '{:.1f}')}, to EBITDA {num(f(s, 'enterpriseToEbitda'), '{:.0f}')}; "
           f"short interest {num(f(s, 'shortPercentOfFloat'), '{:.1%}')} of float"]
    parts = []
    for t in (data.get("earningsTrend") or {}).get("trend") or []:
        label = {"0q": "this quarter", "+1q": "next quarter", "0y": "this year", "+1y": "next year"}.get(t.get("period"))
        if label:
            now, was = f(t.get("epsTrend"), "current"), f(t.get("epsTrend"), "90daysAgo")
            up, down = f(t.get("epsRevisions"), "upLast30days"), f(t.get("epsRevisions"), "downLast30days")
            change = (now - was) / abs(was) if was else np.nan
            parts.append(f"{label} EPS {num(now, '{:.2f}')} ({num(change)} in 90 days, {num(up, '{:.0f}')} up {num(down, '{:.0f}')} down in 30 days), "
                         f"growth {num(f(t.get('earningsEstimate'), 'growth'))}, sales growth {num(f(t.get('revenueEstimate'), 'growth'))}")
    past = [num(f(x, "surprisePercent"), "{:+.1%}") for x in (data.get("earningsHistory") or {}).get("history") or []]
    when = val((data.get("calendarEvents") or {}).get("earnings"), "earningsDate") or []
    when = when[0].get("raw") if when and isinstance(when[0], dict) else when[0] if when else None
    out.append("Estimates: " + ("; ".join(parts) or "none"))
    out.append(f"Past surprises (old to new): {' '.join(past) or '-'}" + (f"; next report {datetime.fromtimestamp(when, timezone.utc):%Y-%m-%d}" if when else ""))
    return out, {"cap": cap, "pe": pe, "revision": change}


# ---------------------------------------------------------------- reading files
def describe(row: dict, px: pd.Series, close: pd.DataFrame, record: dict | None, found: tuple, since: str) -> tuple[list[str], list[str], dict]:
    """What the reader sees about one company, before and after the line of ranks, and the values to rank."""
    sub, facts, text = found
    f, spy = filings(sub), close["SPY"]
    report = f[f["form"].isin(["10-Q", "10-K", "20-F", "40-F"])].head(1)
    value, stats = estimates(record)
    quarters, more = numbers(facts, stats["cap"], "".join(report["period"]), row["industry"] in ("Banks", "Markets", "Insurance"))
    top = [f"### {row['ticker']} | {row['name']} | {sub.get('sicDescription') or '-'} (group {row['industry']}) | index weight {row['weight']:.2f}%",
           f"Total return: {' '.join(f'{m}m ' + num(px[f'r{m}']) for m in (1, 3, 6, 12, 36))}; from the year's high {num(px['high'])}; "
           f"volatility {num(px['vol'], '{:.0%}')}, beta {num(px['beta'], '{:.1f}')}", *value]
    events = f[(f["form"] == "8-K") & (f["day"] >= since)]
    events = [f"{d} {', '.join(ITEMS[i] for i in x.split(',') if i in ITEMS)}" for d, x in zip(events["day"], events["items"]) if set(x.split(",")) & set(ITEMS)]
    rest = [*quarters, "Filings: " + "; ".join([*(f"{a} filed {d} for {p}" for a, d, p in zip(report["form"], report["day"], report["period"])), *events[:8]])]
    if text is None:
        rest.append("Earnings release: none found")
    else:
        at = f[(f["form"] == "8-K") & f["items"].str.contains("2.02")].iloc[0]
        first, now = reaction(close[row["ticker"]], spy, at["at"])
        opening, later = release(plain(text))
        rest += [f"Earnings release of {at['day']} (stock against SPY: {num(first, '{:+.1%}')} in the first session, {num(now, '{:+.1%}')} since):", *opening,
                 *(["[further down]", *later] if later else [])]
    return top, rest, stats | more | {"r6": px["r6"], "r12": px["r12"]}


def gather(row: dict, raw: Path, session) -> tuple[dict, dict, str | None]:
    """Filing index, tagged numbers and the newest earnings release of one company, kept on disk so a stopped build can go on."""
    def get(name: str, url: str, keep=lambda b: b) -> bytes:
        p = raw / name
        if not p.exists():
            p.write_bytes(keep(get_with_retry(session, url, throttle_s=0.35).content))
        return p.read_bytes()

    def used(b: bytes) -> bytes:        # a few of several hundred tags: the whole files would not fit in memory
        tags = json.loads(b).get("facts", {}).get("us-gaap", {})
        return json.dumps({t: tags[t] for names in TAGS.values() for t in names if t in tags}).encode()
    t, c = row["ticker"], int(row["cik"])
    sub = json.loads(get(f"{t}_filings.json", f"https://data.sec.gov/submissions/CIK{c:010d}.json"))
    facts = json.loads(get(f"{t}_facts.json", f"https://data.sec.gov/api/xbrl/companyfacts/CIK{c:010d}.json", used))
    f = filings(sub)
    for a in f[(f["form"] == "8-K") & f["items"].str.contains("2.02")]["accession"].head(1):
        where = exhibit(get(f"{t}_index.htm", f"https://www.sec.gov/Archives/edgar/data/{c}/{a.replace('-', '')}/{a}-index.htm").decode("utf-8", "replace"))
        if where:
            return sub, facts, get(f"{t}_release.htm", "https://www.sec.gov" + where).decode("utf-8", "replace")
    return sub, facts, None


def download(tickers: list[str]) -> pd.DataFrame:
    """Adjusted closes of a little over three years."""
    import yfinance as yf
    parts = [yf.download(tickers[i:i + 50], period="1150d", auto_adjust=False, progress=False, threads=4)["Adj Close"] for i in range(0, len(tickers), 50)]
    d = pd.concat(parts, axis=1)
    d.index = pd.DatetimeIndex(d.index).tz_localize(None).normalize()
    return d[d["SPY"].notna()].dropna(axis=1, how="all")


def analysts(tickers: list[str], path: Path) -> dict[str, dict]:
    from yahoo_estimates import fetch
    rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    missing = [t for t in tickers if t not in rows]
    if missing:
        from yfinance.data import YfData
        get = YfData().get
        for t in missing:
            data = fetch(get, t)[1]
            if data:
                rows[t] = data
            time.sleep(0.2)
        path.write_text(json.dumps(rows), encoding="utf-8")
    return rows


def write(month: str, out: Path, d: pd.DataFrame, close: pd.DataFrame, records: dict, found: list[tuple], since: str) -> list[str]:
    """Industry, beta, the text and its hash for every company; the files mix the companies anew every month."""
    px = price_facts(close)
    d["industry"], d["beta"] = [industry(s.get("sic")) for s, _, _ in found], d["ticker"].map(px["beta"]).round(4)
    made = [describe(r, px.loc[r["ticker"]], close, records.get(r["ticker"]), f, since) for r, f in zip(d.to_dict("records"), found)]
    rank = pd.DataFrame([m[2] for m in made]).reindex(columns=list(RANKED)).astype(float).rank(pct=True) * 100
    pages = []
    for i, (top, rest, _) in enumerate(made):
        line = f"Rank among the {len(d)} companies (100 = highest): " + "; ".join(f"{v} {num(rank.at[i, k], '{:.0f}')}" for k, v in RANKED.items())
        pages.append("\n".join([*top, line, *rest]) + "\n")
    d["sha"] = [hashlib.sha256(p.encode()).hexdigest()[:16] for p in pages]
    d["batch"] = pd.Series(np.arange(len(d)) // BATCH + 1, np.random.default_rng(int(month.replace("-", ""))).permutation(len(d)))
    market = " ".join(f"{m}m {num(px.at['SPY', f'r{m}'])}" for m in (1, 3, 6, 12, 36))
    for b, g in d.groupby("batch"):
        (out / f"read_{b:02d}.md").write_text(f"# {month}, file {b} of {d['batch'].max()}. Prices through {close.index[-1]:%Y-%m-%d}. SPY total return: {market}\n\n"
                                              + "\n".join(pages[i] for i in g.index), encoding="utf-8")
    d.to_csv(out / "companies.csv", index=False)
    return pages


def build(month: str, out: Path, count: int = COMPANIES) -> dict:
    """The reading files of the month. A stopped build goes on in its own folder, which is why each month needs a new one."""
    from paper_core import CALENDAR
    raw, mark = out / "raw", out / "month.txt"
    if out.exists() and any(out.iterdir()) and not (mark.exists() and mark.read_text() == month):
        raise SystemExit("the folder holds the files of another month: use a new one")
    raw.mkdir(parents=True, exist_ok=True)
    mark.write_text(month)
    built, session = datetime.now(timezone.utc), sec_session()
    listed = {str(v["ticker"]).upper().replace(".", "-"): str(v["cik_str"]) for v in
              get_with_retry(session, "https://www.sec.gov/files/company_tickers.json").json().values()}
    h = holdings(session)
    d = companies(h, listed, count + 20)
    close = download(["SPY", *d["ticker"]])
    last = CALENDAR(pd.Timestamp(month), pd.Period(month).end_time.normalize()).index[-1]
    if count == COMPANIES and not last <= close.index[-1] <= last + IN_TIME:
        raise SystemExit(f"{month} is not over, its last close is missing, or it is too late to read it")
    fresh = set(close.columns[close.iloc[-4:].notna().any()])
    ok = np.array([t in fresh and c != "" for t, c in zip(d["ticker"], d["cik"])])
    left = d["ticker"][~ok].tolist()
    d = d[ok].head(count).reset_index(drop=True)
    records = analysts(d["ticker"].tolist(), out / "estimates.json")
    with ThreadPoolExecutor(2) as pool:
        found = list(pool.map(lambda r: gather(r, raw, session), d.to_dict("records")))
    pages = write(month, out, d, close, records, found, f"{built - pd.Timedelta(days=95):%Y-%m-%d}")
    info = {"schema": SCHEMA if count == COMPANIES else "rehearsal", "month": month, "built_at_utc": built.isoformat(timespec="seconds"), "prices_through": f"{close.index[-1]:%Y-%m-%d}",
            "membership_as_of": h["as_of_date"].iloc[0], "companies": len(d), "left_out": left}
    gaps = {"no_last_close": int(close[d["ticker"]].iloc[-1].isna().sum()), "no_estimates": sum("Estimates: none" in p for p in pages),
            "no_numbers": sum("no usable numbers" in p for p in pages), "no_release": sum(x[2] is None for x in found)}
    if max(list(gaps.values())[:3]) > THIN * len(d):
        raise SystemExit(f"too much is missing to read, build again later: {gaps}")
    (out / "build.json").write_text(json.dumps(info), encoding="utf-8")
    return info | gaps | {"files": int(d["batch"].max()), "characters": sum(map(len, pages))}


# ---------------------------------------------------------------- scores
def answers(out: Path, tickers: list[str] | None) -> pd.DataFrame:
    """The reader's lines `ticker|p|quality|direction|unnoticed|price|warning|why`: each value in range, and with `tickers` every company once."""
    rows = [[v.strip() for v in x.split("|")] for f in sorted(out.glob("answers_*.txt")) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
    wrong = [r[0] for r in rows if len(r) != len(ANSWER) or not r[-1]]
    a = pd.DataFrame([r for r in rows if len(r) == len(ANSWER)], columns=ANSWER)
    for k, (lo, hi) in {"p": (1, 99), **PARTS}.items():
        a[k] = pd.to_numeric(a[k], errors="coerce")
        wrong += a["ticker"][~(a[k].between(lo, hi) & (a[k] % 1 == 0))].tolist()
    wrong += [*(set(tickers) ^ set(a["ticker"]) if tickers is not None else ()), *a["ticker"][a["ticker"].duplicated()]]
    if wrong:
        raise SystemExit(f"look again at: {', '.join(sorted(set(wrong)))}")
    return a.astype({k: int for k in ["p", *PARTS]})


def seal(month: str, out: Path, reader: str) -> Path:
    """One file with the scores of the month. It is written once; the account checks its hash from then on."""
    info = json.loads((out / "build.json").read_text(encoding="utf-8"))
    path = out / f"scores_{month}.jsonl"
    if info["month"] != month or path.exists():
        raise SystemExit("other month, or already sealed")
    d = pd.read_csv(out / "companies.csv", dtype={"cik": str, "sha": str})
    d = d.merge(answers(out, d["ticker"].tolist()), on="ticker", validate="one_to_one").sort_values("ticker")
    head = info | {"reader": reader, "guide_sha256": hashlib.sha256(GUIDE.read_bytes()).hexdigest(),
                   "sealed_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    rows = json.loads(d.drop(columns="batch").to_json(orient="records", force_ascii=False))
    path.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in [head, *rows]), encoding="utf-8")
    return path


def load_scores(path: Path) -> dict:
    """A sealed file: month, reader, sha256, the time it was stored (never earlier than it says it was sealed) and its rows by ticker."""
    data = path.read_bytes()
    head, *rows = [json.loads(x) for x in data.decode("utf-8").splitlines()]
    if head["schema"] != SCHEMA or head["month"] != path.stem.removeprefix("scores_") or len(rows) != head["companies"]:
        raise ValueError("not a sealed score file")
    stored = max(pd.Timestamp(path.stat().st_mtime, unit="s", tz="UTC"), pd.Timestamp(head["sealed_at_utc"]))
    return {"month": head["month"], "reader": head["reader"], "sha256": hashlib.sha256(data).hexdigest(), "stored": stored,
            "rows": pd.DataFrame(rows).set_index("ticker")}


def ranking(rows: pd.DataFrame) -> list[str]:
    """Best first: by p, then by the sum of the five parts, then the larger company."""
    d = rows.assign(parts=rows[list(PARTS)].sum(axis=1)).reset_index()
    return d.sort_values(["p", "parts", "weight", "ticker"], ascending=[False, False, False, True])["ticker"].tolist()


def choose(rows: pd.DataFrame, held: list[str] = ()) -> dict[str, float]:
    """Held names still in the first KEEP places stay; the best others fill up to PICKS, at most PER_INDUSTRY from one industry. Equal weights."""
    order = ranking(rows)
    first = [t for t in order[:KEEP] if t in set(held)]
    taken, count = [], {}
    for t in [*first, *(t for t in order if t not in first)]:
        k = rows.at[t, "industry"]
        if len(taken) < PICKS and count.get(k, 0) < PER_INDUSTRY:
            taken.append(t)
            count[k] = count.get(k, 0) + 1
    return {t: 1 / len(taken) for t in sorted(taken)}


# ---------------------------------------------------------------- grade
def grade(rows: pd.DataFrame, ret: pd.Series) -> dict:
    """Rank correlation between p and the returns after industry and beta are taken out of both; the rest is described only."""
    d = rows.assign(ret=ret).dropna(subset=["ret"])
    beta = d["beta"].astype(float)
    x = pd.get_dummies(d["industry"], dtype=float).assign(beta=beta.fillna(beta.median())).to_numpy()
    left = lambda y: y - x @ np.linalg.lstsq(x, y.to_numpy(float), rcond=None)[0]  # noqa: E731
    corr = lambda a, b: float(np.corrcoef(a.rank(), b.rank())[0, 1])  # noqa: E731
    top = d.index.isin(ranking(rows)[:PICKS])
    return {"names": len(d), "corr": corr(left(d["p"]), left(d["ret"])), "corr_plain": corr(d["p"], d["ret"]),
            "top": float(d["ret"][top].mean()), "others": float(d["ret"][~top].mean())}


def t_value(corrs: list[float]) -> float:
    x = np.asarray(corrs, float)
    return float(x.mean() / x.std(ddof=1) * len(x) ** 0.5) if len(x) > 1 and x.std() > 0 else np.nan


def verdict(corrs: list[float], ahead: dict[int, bool]) -> str:
    """'running', 'pass', 'watch' or 'fail'. `ahead`: was the account ahead of QQQ after costs at the 24th and the 36th grade."""
    if len(corrs) >= 24:
        t = t_value(corrs[:24])
        if t <= 0:
            return "fail"
        if t >= 2.5 and ahead[24]:
            return "pass"
    if len(corrs) >= 36:
        t = t_value(corrs[:36])
        return "fail" if t < 1 else "pass" if t >= 2 and ahead[36] else "watch"
    return "running"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["build", "list", "seal"])
    ap.add_argument("--month", required=True, help="the month whose last close comes before the reading, YYYY-MM")
    ap.add_argument("--dir", type=Path, required=True)
    ap.add_argument("--reader", help="model that read the files (seal)")
    ap.add_argument("--companies", type=int, default=COMPANIES, help="fewer for a rehearsal")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        print(json.dumps(build(a.month, a.dir, a.companies)))
        return 0
    if a.cmd == "list":
        d = pd.read_csv(a.dir / "companies.csv").merge(answers(a.dir, None), on="ticker", how="left").set_index("ticker")
        for t in ranking(d[d["p"].notna()]):
            x = d.loc[t]
            print(f"{t}|{x['p']:.0f}|{sum(x[k] for k in PARTS):+.0f}|{x['industry']}|{x['why']}")
        print("files without answers:", sorted(d.loc[d["p"].isna(), "batch"].unique().tolist()))
        return 0
    if not a.reader:
        ap.error("--reader is needed")
    path = seal(a.month, a.dir, a.reader)
    print(path.name, path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
