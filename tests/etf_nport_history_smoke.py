"""Smoke test for tools/build_etf_nport_history.py — parser + PIT + merge."""
from __future__ import annotations

import importlib.util
import sys
import tempfile
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("benh", str(REPO / "tools" / "build_etf_nport_history.py"))
benh = importlib.util.module_from_spec(spec); spec.loader.exec_module(benh)


# Realistic namespaced N-PORT primary_doc.xml fragment with two equity holdings,
# one duplicated across two lots (must collapse), one with no ticker (must drop).
# repPdEnd is the fund's fiscal year end; repPdDate is the report date.
NPORT_XML = """<?xml version="1.0" encoding="UTF-8"?>
<edgarSubmission xmlns="http://www.sec.gov/edgar/nport">
  <formData>
    <genInfo><repPdEnd>2023-09-30</repPdEnd><repPdDate>2023-03-31</repPdDate></genInfo>
    <invstOrSecs>
      <invstOrSec>
        <name>NVIDIA CORP</name>
        <pctVal>12.50</pctVal>
        <assetCat>EC</assetCat>
        <identifiers><ticker value="NVDA"/></identifiers>
      </invstOrSec>
      <invstOrSec>
        <name>ADVANCED MICRO DEVICES</name>
        <pctVal>5.00</pctVal>
        <assetCat>EC</assetCat>
        <identifiers><ticker value="AMD"/></identifiers>
      </invstOrSec>
      <invstOrSec>
        <name>ADVANCED MICRO DEVICES</name>
        <pctVal>1.50</pctVal>
        <assetCat>EC</assetCat>
        <identifiers><ticker value="AMD"/></identifiers>
      </invstOrSec>
      <invstOrSec>
        <name>SOME CASH SWEEP</name>
        <pctVal>0.30</pctVal>
        <assetCat>EC</assetCat>
        <identifiers><ticker value="N/A"/></identifiers>
      </invstOrSec>
    </invstOrSecs>
  </formData>
</edgarSubmission>"""

SPEC = {"etf_ticker": "SMH", "etf_label": "VanEck Semiconductor ETF", "theme": "semiconductors"}


def test_parse_pit_and_schema() -> None:
    out = benh.parse_nport_holdings(NPORT_XML, spec=SPEC, accepted_ts="2023-05-30T17:02:00.000-04:00")
    assert list(out.columns) == benh.OUTPUT_COLUMNS, out.columns.tolist()
    tickers = set(out["holding_ticker"])
    assert tickers == {"NVDA", "AMD"}, f"expected NVDA+AMD (N/A dropped), got {tickers}"
    # AMD's two lots collapse: 5.00% + 1.50% = 6.50% -> 0.065 fraction
    amd = out[out.holding_ticker.eq("AMD")].iloc[0]
    assert abs(amd["holding_weight"] - 0.065) < 1e-9, amd["holding_weight"]
    nvda = out[out.holding_ticker.eq("NVDA")].iloc[0]
    assert abs(nvda["holding_weight"] - 0.125) < 1e-9, nvda["holding_weight"]
    # PIT: available_from is the accepted timestamp; as_of_date is the report
    # date (repPdDate), never the fiscal year end (repPdEnd = 2023-09-30).
    assert out["available_from"].iloc[0].startswith("2023-05-30"), out["available_from"].iloc[0]
    assert (out["as_of_date"] == "2023-03-31").all(), out["as_of_date"].tolist()
    assert (out["source"] == "sec_nport").all()
    # sorted by weight desc -> NVDA first
    assert out.iloc[0]["holding_ticker"] == "NVDA"
    print(f"PASS test_parse_pit_and_schema  NVDA={nvda['holding_weight']} AMD={amd['holding_weight']} avail={out['available_from'].iloc[0][:10]}")


def test_parse_empty_and_malformed() -> None:
    assert benh.parse_nport_holdings("", spec=SPEC, accepted_ts="x").empty
    assert benh.parse_nport_holdings("<not><closed>", spec=SPEC, accepted_ts="x").empty
    # well-formed but no holdings
    empty = benh.parse_nport_holdings(
        '<edgarSubmission xmlns="http://www.sec.gov/edgar/nport"><formData></formData></edgarSubmission>',
        spec=SPEC, accepted_ts="x")
    assert empty.empty and list(empty.columns) == benh.OUTPUT_COLUMNS
    print("PASS test_parse_empty_and_malformed")


def _has_parquet() -> bool:
    try:
        import pyarrow  # noqa: F401
        return True
    except Exception:
        try:
            import fastparquet  # noqa: F401
            return True
        except Exception:
            return False


def test_merge_pit_dedup() -> None:
    if not _has_parquet():
        print("SKIP test_merge_pit_dedup (no parquet engine in this env; covered in CI)")
        return
    tmp = Path(tempfile.mkdtemp())
    existing_path = tmp / "etf_holdings.parquet"
    # Existing single today-stamped snapshot row (the old broken behaviour).
    pd.DataFrame([{
        "etf_ticker": "SMH", "etf_label": "x", "theme": "semiconductors",
        "holding_ticker": "NVDA", "holding_name": "NVIDIA", "holding_weight": 0.13,
        "source": "yfinance", "as_of_date": "2026-06-01", "available_from": "2026-06-01",
    }]).to_parquet(existing_path, index=False)
    history = benh.parse_nport_holdings(NPORT_XML, spec=SPEC, accepted_ts="2023-05-30T17:02:00-04:00")
    merged = benh.merge_with_existing(history, existing_path)
    # The historical 2023 rows are added alongside the 2026 snapshot -> distinct
    # available_from values, so NVDA now has TWO PIT rows (2023 + 2026).
    nvda_rows = merged[merged.holding_ticker.eq("NVDA")]
    avail = set(pd.to_datetime(nvda_rows["available_from"], utc=True).dt.year)
    assert avail == {2023, 2026}, f"expected both PIT years, got {avail}"
    assert len(merged) == 3, f"NVDA(2023)+AMD(2023)+NVDA(2026)=3, got {len(merged)}"
    print(f"PASS test_merge_pit_dedup  rows={len(merged)} nvda_years={sorted(avail)}")


def _nport_doc(series_id: str, holdings: list[tuple[str, ...]], header_series_id: str = "") -> str:
    # holdings: (ticker, pctVal) or (ticker, pctVal, assetCat); assetCat defaults to EC.
    rows = "".join(
        f"<invstOrSec><name>{h[0] or 'UNNAMED'}</name><pctVal>{h[1]}</pctVal>"
        f"<assetCat>{h[2] if len(h) > 2 else 'EC'}</assetCat>"
        f"<identifiers><ticker value=\"{h[0]}\"/></identifiers></invstOrSec>"
        for h in holdings
    )
    header = (
        "<headerData><filerInfo><seriesClassInfo>"
        f"<seriesId>{header_series_id}</seriesId>"
        "</seriesClassInfo></filerInfo></headerData>"
        if header_series_id else ""
    )
    return (
        f'<edgarSubmission xmlns="http://www.sec.gov/edgar/nport">{header}<formData>'
        f"<genInfo><seriesId>{series_id}</seriesId><repPdEnd>2025-04-30</repPdEnd>"
        "<repPdDate>2024-06-30</repPdDate></genInfo>"
        f"<invstOrSecs>{rows}</invstOrSecs></formData></edgarSubmission>"
    )


def test_pctval_is_always_a_percent() -> None:
    # N-PORT pctVal is a percent of net assets at every magnitude. A broad index
    # ETF holds hundreds of names below 1%; 0.53 means 0.53%, never 53%.
    xml = _nport_doc("S000000001", [("AAA", "12.50"), ("BBB", "1.00"), ("CCC", "0.53"), ("DDD", "-0.20")])
    out = benh.parse_nport_holdings(xml, spec=SPEC, accepted_ts="2024-08-27T16:32:10-04:00")
    w = dict(zip(out["holding_ticker"], out["holding_weight"]))
    assert abs(w["AAA"] - 0.125) < 1e-12, w
    assert abs(w["BBB"] - 0.01) < 1e-12, w
    assert abs(w["CCC"] - 0.0053) < 1e-12, w
    assert w["DDD"] == 0.0, w  # short/negative exposure never becomes a long weight
    assert list(out["holding_ticker"][:3]) == ["AAA", "BBB", "CCC"], out["holding_ticker"].tolist()
    print(f"PASS test_pctval_is_always_a_percent  {w}")


MF_PAYLOAD = {
    "fields": ["cik", "seriesId", "classId", "symbol"],
    "data": [
        [1100663, "S000004347", "C000012067", "IWB"],
        [1100663, "S000004347", "C000012067", "iwb"],      # duplicate row, same series
        [1137360, "S000020000", "C000030000", "SMH"],
        [1111111, "S000000111", "C000000111", "DUP"],
        [2222222, "S000000222", "C000000222", "DUP"],      # one symbol, two series -> ambiguous
        [3333333, "", "C000000333", "NOSER"],             # no series id -> unusable
    ],
}


def test_mf_ticker_map_resolves_trust_cik_and_series() -> None:
    m = benh.parse_mf_ticker_map(MF_PAYLOAD)
    assert m["IWB"] == {"cik": "0001100663", "series_id": "S000004347"}, m.get("IWB")
    assert m["SMH"] == {"cik": "0001137360", "series_id": "S000020000"}, m.get("SMH")
    assert "DUP" not in m, "ambiguous symbol must not resolve to an arbitrary series"
    assert "NOSER" not in m, "a symbol without a series id cannot select N-PORT filings"
    assert benh.parse_mf_ticker_map({"fields": ["symbol"], "data": [["IWB"]]}) == {}
    print(f"PASS test_mf_ticker_map_resolves_trust_cik_and_series  n={len(m)}")


def test_series_identity_gates_each_filing() -> None:
    # One trust CIK files N-PORT for hundreds of series. A filing whose genInfo
    # seriesId differs from the requested ETF's series must never be attributed.
    own = _nport_doc("S000004347", [("AAPL", "6.10")])
    other = _nport_doc("S000099999", [("TSLA", "9.00")])
    assert benh.nport_series_id(own) == "S000004347"
    assert benh.nport_series_id("") == "" and benh.nport_series_id("<bad") == ""
    assert benh.filing_matches_series(own, "S000004347") is True
    assert benh.filing_matches_series(other, "S000004347") is False
    assert benh.filing_matches_series(_nport_doc("", [("X", "1")]), "S000004347") is False
    # The id is repeated in headerData/seriesClassInfo; every copy must agree.
    agree = _nport_doc("S000004347", [("AAPL", "6.10")], header_series_id="S000004347")
    clash = _nport_doc("S000004347", [("AAPL", "6.10")], header_series_id="S000099999")
    assert benh.filing_matches_series(agree, "S000004347") is True
    assert benh.nport_series_id(clash) == "", "disagreeing seriesId copies name no single series"
    assert benh.filing_matches_series(clash, "S000004347") is False
    print("PASS test_series_identity_gates_each_filing")


SERIES_FEED = """<?xml version="1.0" encoding="ISO-8859-1" ?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <category label="form type" scheme="https://www.sec.gov/" term="NPORT-P" />
    <content type="text/xml">
      <accession-number>0001752724-24-191234</accession-number>
      <filing-date>2024-08-27</filing-date>
      <filing-href>https://www.sec.gov/Archives/edgar/data/1100663/000175272424191234/0001752724-24-191234-index.htm</filing-href>
      <filing-type>NPORT-P</filing-type>
      <report-date>2024-06-30</report-date>
    </content>
    <updated>2024-08-27T16:32:10-04:00</updated>
  </entry>
  <entry>
    <content type="text/xml">
      <accession-number>0001752724-24-111111</accession-number>
      <filing-date>2024-05-29</filing-date>
      <filing-href>https://www.sec.gov/Archives/edgar/data/1100663/000175272424111111/0001752724-24-111111-index.htm</filing-href>
      <filing-type>N-CSRS</filing-type>
    </content>
  </entry>
  <entry>
    <content type="text/xml">
      <accession-number>0001752724-24-099999</accession-number>
      <filing-date>2024-05-28</filing-date>
      <filing-href>https://www.sec.gov/Archives/edgar/data/1100663/000175272424099999/0001752724-24-099999-index.htm</filing-href>
      <filing-type>NPORT-P/A</filing-type>
      <report-date>2024-03-31</report-date>
    </content>
  </entry>
  <entry>
    <content type="text/xml">
      <accession-number>0001752724-24-077777</accession-number>
      <filing-href>https://www.sec.gov/Archives/edgar/data/1100663/000175272424077778/0001752724-24-077778-index.htm</filing-href>
      <filing-type>NPORT-P</filing-type>
    </content>
  </entry>
  <entry>
    <category label="form type" scheme="https://www.sec.gov/" term="NPORT-P" />
    <content type="text/xml">
      <filing-date>2023-11-28</filing-date>
      <filing-href>https://www.sec.gov/Archives/edgar/data/1100663/000175272423088888/0001752724-23-088888-index.htm</filing-href>
      <report-date>2023-09-30</report-date>
    </content>
  </entry>
</feed>"""


def test_series_feed_lists_only_nport_filings_with_archive_paths() -> None:
    rows = benh.parse_series_filing_feed(SERIES_FEED)
    # N-CSRS is not N-PORT; an accession element that disagrees with its archive
    # folder is dropped; an entry with neither accession element nor filing-type
    # takes its accession from the folder and its form from the category term.
    assert [r["accession"] for r in rows] == [
        "0001752724-24-191234", "0001752724-24-099999", "0001752724-23-088888"], rows
    first = rows[0]
    assert first["form"] == "NPORT-P" and first["report_date"] == "2024-06-30", first
    assert first["primary_doc_url"].endswith("/data/1100663/000175272424191234/primary_doc.xml"), first
    assert first["header_url"].endswith(
        "/data/1100663/000175272424191234/0001752724-24-191234-index-headers.html"), first
    assert rows[1]["form"] == "NPORT-P/A"
    assert rows[2]["form"] == "NPORT-P" and rows[2]["report_date"] == "2023-09-30", rows[2]
    assert rows[2]["header_url"].endswith("/000175272423088888/0001752724-23-088888-index-headers.html"), rows[2]
    assert benh.parse_series_filing_feed("") == [] and benh.parse_series_filing_feed("<x") == []
    print(f"PASS test_series_feed_lists_only_nport_filings_with_archive_paths  n={len(rows)}")


def test_acceptance_comes_from_the_filing_header_in_eastern_time() -> None:
    summer = "<SEC-HEADER>\n<ACCEPTANCE-DATETIME>20240827163210\nACCESSION NUMBER: x\n"
    winter = "&lt;ACCEPTANCE-DATETIME&gt;20240227170201"
    assert benh.parse_acceptance_datetime(summer) == "2024-08-27T16:32:10-04:00"
    assert benh.parse_acceptance_datetime(winter) == "2024-02-27T17:02:01-05:00"
    # No header clock -> no filing date guess and no feed 'updated' substitute.
    assert benh.parse_acceptance_datetime("FILED AS OF DATE: 20240827") == ""
    assert benh.parse_acceptance_datetime("<ACCEPTANCE-DATETIME>20241399999999") == ""
    print("PASS test_acceptance_comes_from_the_filing_header_in_eastern_time")


def test_only_equity_positions_are_holdings() -> None:
    # Live run 47734428315: the only ticker-bearing rows of ITA, PAVE, ROBO, BOTZ
    # and URA filings were futures, money-market funds and repo counterparties.
    xml = _nport_doc("S000004347", [
        ("ARKB", "4.00"),               # common equity -> kept
        ("PFD", "1.00", "EP"),          # preferred equity -> kept
        ("AIXZ26", "0.01", "DE"),       # equity index future -> dropped
        ("FRGXX", "2.00", "STIV"),      # money-market vehicle -> dropped
        ("BNYREPOS", "3.00", "RA"),     # repurchase agreement -> dropped
    ])
    out = benh.parse_nport_holdings(xml, spec=SPEC, accepted_ts="2024-08-27T16:32:10-04:00")
    assert sorted(out["holding_ticker"]) == ["ARKB", "PFD"], out["holding_ticker"].tolist()
    assert (out["as_of_date"] == "2024-06-30").all(), "as_of_date must be repPdDate, not repPdEnd 2025-04-30"
    junk_only = _nport_doc("S000004347", [("AIXZ26", "0.01", "DE"), ("BNYREPOS", "3.00", "RA")])
    assert benh.parse_nport_holdings(junk_only, spec=SPEC, accepted_ts="x").empty
    print("PASS test_only_equity_positions_are_holdings")


def test_ticker_coverage_gates_partially_identified_filings() -> None:
    full = _nport_doc("S000004347", [("NVDA", "9.0"), ("AMD", "8.0"), ("MU", "1.0")])
    assert abs(benh.nport_ticker_coverage(full, max_holdings=25) - 1.0) < 1e-12
    # Top holdings identified only by CUSIP/ISIN: the ticker rows are not the
    # ETF's top holdings, so coverage falls far below the default threshold.
    partial = _nport_doc("S000004347", [("", "9.0"), ("", "8.0"), ("NVDA", "1.0")])
    cov = benh.nport_ticker_coverage(partial, max_holdings=25)
    assert abs(cov - 1.0 / 18.0) < 1e-12, cov
    assert cov < benh.DEFAULT_MIN_TICKER_COVERAGE
    # Coverage is measured over the top-N only: an untickered tail outside it
    # does not count against the filing.
    tail = _nport_doc("S000004347", [("NVDA", "9.0"), ("AMD", "8.0"), ("", "0.5")])
    assert abs(benh.nport_ticker_coverage(tail, max_holdings=2) - 1.0) < 1e-12
    no_equity = _nport_doc("S000004347", [("BNYREPOS", "3.0", "RA")])
    assert benh.nport_ticker_coverage(no_equity, max_holdings=25) == 0.0
    assert benh.nport_ticker_coverage("", max_holdings=25) == 0.0
    assert benh.nport_ticker_coverage("<bad", max_holdings=25) == 0.0
    assert 0.0 < benh.DEFAULT_MIN_TICKER_COVERAGE <= 1.0
    print(f"PASS test_ticker_coverage_gates_partially_identified_filings  partial={cov:.4f}")


def test_merge_keeps_columns_and_replaces_reread_filings() -> None:
    if not _has_parquet():
        print("SKIP test_merge_keeps_columns_and_replaces_reread_filings (no parquet engine; covered in CI)")
        return
    tmp = Path(tempfile.mkdtemp())
    existing_path = tmp / "etf_holdings.parquet"
    base = {"etf_label": "x", "theme": "t", "holding_name": "n", "holding_weight": 0.05}
    t1, t2, t3 = "2026-09-29T20:30:44Z", "2026-06-26T17:12:18Z", "2026-03-31T21:13:27Z"
    pd.DataFrame([
        # Snapshot row written by run_etf_holdings_refresh.py with its extra columns.
        {**base, "etf_ticker": "ARKK", "holding_ticker": "TSLA", "source": "yfinance",
         "as_of_date": "2026-12-02", "available_from": "2026-12-02T00:00:00Z",
         "source_weight_unit": "fraction", "coverage_kind": "TOP_ONLY"},
        # Rows an earlier, defective N-PORT parse wrote for three filings.
        {**base, "etf_ticker": "ARKK", "holding_ticker": "BNYREPOS", "source": "sec_nport",
         "as_of_date": "2027-07-31", "available_from": t1},
        {**base, "etf_ticker": "ARKK", "holding_ticker": "TSLA", "source": "sec_nport",
         "as_of_date": "2027-07-31", "available_from": t1},
        {**base, "etf_ticker": "ARKK", "holding_ticker": "AIXZ26", "source": "sec_nport",
         "as_of_date": "2027-07-31", "available_from": t2},
        {**base, "etf_ticker": "ARKK", "holding_ticker": "ROKU", "source": "sec_nport",
         "as_of_date": "2026-01-31", "available_from": t3},
    ]).to_parquet(existing_path, index=False)
    history = pd.DataFrame([{**base, "etf_ticker": "ARKK", "etf_label": "x", "theme": "t",
                             "holding_ticker": "TSLA", "holding_weight": 0.11, "source": "sec_nport",
                             "as_of_date": "2026-07-31", "available_from": "2026-09-29T16:30:44-04:00"}])
    history = history[benh.OUTPUT_COLUMNS]
    # t1 re-read and kept, t2 re-read and now skipped, t3 not re-read this run.
    merged = benh.merge_with_existing(history, existing_path,
                                      replace_filings={("ARKK", t1), ("ARKK", t2)})
    assert {"source_weight_unit", "coverage_kind"} <= set(merged.columns), merged.columns.tolist()
    snap = merged[merged.source.eq("yfinance")].iloc[0]
    assert snap["coverage_kind"] == "TOP_ONLY" and snap["source_weight_unit"] == "fraction", snap.to_dict()
    nport = merged[merged.source.eq("sec_nport")]
    by_filing = {k: sorted(g.holding_ticker) for k, g in nport.groupby("available_from")}
    assert by_filing == {t1: ["TSLA"], t3: ["ROKU"]}, by_filing
    tsla = nport[nport.available_from.eq(t1)].iloc[0]
    assert tsla["as_of_date"] == "2026-07-31" and abs(tsla["holding_weight"] - 0.11) < 1e-12, tsla.to_dict()
    # Without replace_filings the merge stays additive (earlier contract).
    additive = benh.merge_with_existing(history, existing_path)
    assert len(additive) == 5 and "BNYREPOS" in set(additive.holding_ticker), additive.holding_ticker.tolist()
    print(f"PASS test_merge_keeps_columns_and_replaces_reread_filings  rows={len(merged)} cols={len(merged.columns)}")


def main() -> int:
    tests = [test_parse_pit_and_schema, test_parse_empty_and_malformed, test_merge_pit_dedup,
             test_only_equity_positions_are_holdings,
             test_ticker_coverage_gates_partially_identified_filings,
             test_merge_keeps_columns_and_replaces_reread_filings,
             test_pctval_is_always_a_percent, test_mf_ticker_map_resolves_trust_cik_and_series,
             test_series_identity_gates_each_filing,
             test_series_feed_lists_only_nport_filings_with_archive_paths,
             test_acceptance_comes_from_the_filing_header_in_eastern_time]
    failed = 0
    for t in tests:
        try:
            t()
        except AssertionError as exc:
            print(f"FAIL {t.__name__}: {exc}"); failed += 1
        except Exception as exc:
            print(f"ERROR {t.__name__}: {exc!r}"); failed += 1
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
