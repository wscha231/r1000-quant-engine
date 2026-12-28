"""Daily OHLCV + splits/dividends from Yahoo Finance (yfinance). PRIVATE output.

Yahoo data is for personal research use and must not be redistributed, so it
is written under R1000_PRIVATE_DATA_DIR (default data_system/private/, which is
git-ignored) and never committed to this public repository. Only a receipt
(ticker counts and date range) goes to public/status.json.

Columns kept exactly as served (auto_adjust=False): Open, High, Low, Close
(split-adjusted, not dividend-adjusted), Adj Close (split+dividend adjusted),
Volume, Dividends, Stock Splits. A backtest that needs the price a trader saw
on day t must undo later splits (see verify_identifiers.raw_close).

Run:  python data_system/collectors/yahoo_prices.py [--start 2018-12-01] [--refresh-days 7] [--new-only] [--fill-through 2026-12-23]
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import alpaca_closes  # noqa: E402
from common import PRIVATE, PUBLIC, record_status  # noqa: E402

PRICES = PRIVATE / "prices_yahoo"
CANDIDATES = PUBLIC / "identifiers" / "cusip_candidates.csv"
VERIFIED = PUBLIC / "identifiers" / "cusip_ticker_map.csv"
# Benchmarks, sector/factor ETFs, rates/credit/commodity ETFs and indices used
# by the regime layer. ^VIX and other Cboe indices are research-only.
BENCHMARKS = ["SPY", "QQQ", "RSP", "IWB", "IWM", "DIA", "MTUM", "QUAL", "USMV", "VLUE",
              "XLK", "XLF", "XLE", "XLV", "XLY", "XLP", "XLI", "XLB", "XLU", "XLRE", "XLC", "SMH",
              "HYG", "LQD", "IEF", "TLT", "SHY", "BIL", "TIP", "GLD", "USO", "UUP", "EEM", "EFA",
              "^VIX", "^VIX3M", "^TNX", "^IRX"]


def universe() -> list[str]:
    names = set(BENCHMARKS)
    for path in (VERIFIED, CANDIDATES):
        if path.exists():
            df = pd.read_csv(path, dtype=str).fillna("")
            col = "ticker" if "ticker" in df.columns else "candidates"
            for v in df[col]:
                names.update(t for t in v.split("|") if t)
    return sorted(names)


def download(tickers: list[str], start: str, end: str) -> dict[str, pd.DataFrame]:
    import yfinance as yf  # imported lazily: optional dependency
    out: dict[str, pd.DataFrame] = {}
    for i in range(0, len(tickers), 40):
        batch = tickers[i:i + 40]
        for attempt in range(3):
            try:
                df = yf.download(batch, start=start, end=end, auto_adjust=False, actions=True,
                                 group_by="ticker", threads=True, progress=False)
                break
            except Exception:
                time.sleep(30 * (attempt + 1))
        else:
            continue
        for t in batch:
            if isinstance(df.columns, pd.MultiIndex):
                if t not in df.columns.get_level_values(0):
                    continue
                sub = df[t]
            else:
                sub = df
            sub = sub.dropna(how="all")
            if not sub.empty and "Close" in sub.columns and sub["Close"].notna().any():
                sub.index = pd.to_datetime(sub.index).tz_localize(None).normalize()
                out[t] = sub
        time.sleep(1.5)
    return out


def quoted(df: pd.DataFrame) -> pd.Index:
    """Sessions with a usable price (Close and Adj Close both present), not just a dated row."""
    ok = df["Close"].notna()
    if "Adj Close" in df:
        ok &= df["Adj Close"].notna()
    return df.index[ok]


def splice_tail(old: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """Merge a recent-days refresh into the stored history.

    Fresh rows win on shared days, except a fresh row without a price never
    overwrites a stored day that has one. Stored days the refresh did not return
    are kept.
    """
    blank_over_quote = new.index.difference(quoted(new)).intersection(quoted(old))
    new = new.drop(index=blank_over_quote)
    return pd.concat([old[~old.index.isin(new.index)], new]).sort_index()


def needs_full_refetch(old: pd.DataFrame, new: pd.DataFrame, tol: float = 1e-5) -> bool:
    """A split or dividend in the new window re-bases Yahoo's whole adjusted history.

    Compare the overlapping days: if the stored Adj Close (or Close) no longer matches
    the fresh download, splicing would put a fictitious return at the seam.
    """
    if new["Stock Splits"].fillna(0).ne(0).any():
        return True
    overlap = old.index.intersection(new.index)
    if len(overlap) == 0:
        return True                      # nothing to anchor the splice on
    for col in ("Adj Close", "Close"):
        a, b = old.loc[overlap, col].astype(float), new.loc[overlap, col].astype(float)
        both = a.notna() & b.notna()
        if not both.any():
            return True
        if ((b[both] / a[both] - 1).abs() > tol).any():
            return True
    return False


def replacement_problem(old: pd.DataFrame, new: pd.DataFrame | None) -> str:
    """Why a full-history download must not overwrite the stored file ('' if it may).

    Yahoo sometimes returns only a row or two for a ticker (delisted issuers). A
    replacement must reach back to the stored start, run at least to the stored end
    and keep nearly every stored session; otherwise the old file stays.
    """
    if new is None or new.empty or "Close" not in new or new["Close"].notna().sum() == 0:
        return "empty_replacement"
    first, last = old.index.min(), old.index.max()
    if new.index.min() > first + pd.Timedelta(days=7):
        return f"starts_late:{new.index.min().date()}>{first.date()}"
    if new.index.max() < last:
        return f"ends_early:{new.index.max().date()}<{last.date()}"
    kept = quoted(new).intersection(quoted(old))
    need = len(quoted(old))
    if len(kept) < 0.98 * need:
        return f"missing_sessions:{need - len(kept)}_of_{need}"
    return ""


def refresh_symbols(ledger: Path | None, now: pd.Timestamp) -> tuple[list[str], set[str]]:
    names = set(universe())
    extra: set[str] = set()
    if ledger is not None:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "research" / "clean_v2"))
        from paper import reviewed_child_quotes
        extra = reviewed_child_quotes(ledger, now) - names
    return sorted(names | extra), extra


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2018-12-01")
    ap.add_argument("--refresh-days", type=int, default=7,
                    help="re-download this many recent days for tickers already stored")
    ap.add_argument("--new-only", action="store_true", help="only fetch tickers not stored yet")
    ap.add_argument("--fill-through", type=pd.Timestamp,
                    help="completed session: closes Yahoo still leaves blank up to it come from Alpaca")
    ap.add_argument("--paper-ledger", type=Path,
                    help="also refresh eligible reviewed children for Paper valuation")
    args = ap.parse_args()
    PRICES.mkdir(parents=True, exist_ok=True)
    end = (date.today() + timedelta(days=1)).isoformat()
    tickers, extra = refresh_symbols(args.paper_ledger, pd.Timestamp.now(tz="UTC"))
    fresh = [t for t in tickers if not (PRICES / f"{t}.parquet").exists()]
    stale = [t for t in tickers if t not in fresh]
    got = download(fresh, args.start, end)
    tail_start = (date.today() - timedelta(days=args.refresh_days)).isoformat()
    rejected = {}
    for t, new in ({} if args.new_only else download(stale, tail_start, end)).items():
        old = pd.read_parquet(PRICES / f"{t}.parquet")
        if needs_full_refetch(old, new):
            full = download([t], args.start, end).get(t)
            problem = replacement_problem(old, full)
            if problem:
                rejected[t] = problem        # keep the stored history; report the ticker
            else:
                got[t] = full
            continue
        got[t] = splice_tail(old, new)
    # Keep valuation-only additions outside the existing fallback request scope.
    regular = {t: df for t, df in got.items() if t not in extra}
    lent = alpaca_closes.fill(regular, args.fill_through) if args.fill_through is not None else None
    got.update(regular)
    for t, df in got.items():
        df.to_parquet(PRICES / f"{t}.parquet")
    stored = sorted(p.stem for p in PRICES.glob("*.parquet"))
    missing = sorted(set(tickers) - set(stored))
    record_status("yahoo_prices_private", tickers_requested=len(tickers), tickers_stored=len(stored),
                  updated_now=len(got), missing_count=len(missing), missing_sample=[t for t in missing if t not in extra][:50],
                  refetch_rejected_count=len(rejected), refetch_rejected=dict(sorted((t, v) for t, v in rejected.items() if t not in extra)[:50]),
                  closes_from_alpaca=dict(lent or {}), storage="private (not in git)")
    print(f"requested={len(tickers)} stored={len(stored)} updated={len(got)} missing={len(missing)} "
          f"refetch_rejected={len(rejected)} closes_from_alpaca={dict(lent or {})}")
    for t, why in sorted(rejected.items()):
        if t in extra:
            continue
        print(f"  kept stored history for {t}: {why}", file=sys.stderr)
    return 1 if rejected else 0


if __name__ == "__main__":
    raise SystemExit(main())
