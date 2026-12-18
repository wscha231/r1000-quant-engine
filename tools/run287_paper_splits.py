"""Share-unit conversion for the chronological Paper capture and ledger."""
from __future__ import annotations

import math
from typing import Any

import pandas as pd


AS_TRADED_CLOSE_BASIS = "AS_TRADED_SHARE_UNITS"
SPLIT_COLUMN = "Stock Splits"


def split_ratio(value: Any) -> float:
    """Read a provider ratio, with zero denoting no event."""
    if isinstance(value, bool):
        raise ValueError("invalid stock split ratio")
    try:
        ratio = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("invalid stock split ratio") from exc
    if not math.isfinite(ratio) or ratio < 0 or ratio == 1:
        raise ValueError("invalid stock split ratio")
    return ratio


def yahoo_as_traded_prices(frame: pd.DataFrame) -> pd.DataFrame:
    """Undo later splits on Yahoo OHLC without undoing the split at today's open."""
    price_columns = ["Open", "High", "Low", "Close"]
    if SPLIT_COLUMN not in frame or not set(price_columns).issubset(frame):
        raise ValueError("missing Yahoo split history or OHLC")
    if not isinstance(frame.index, pd.DatetimeIndex) or frame.index.hasnans:
        raise ValueError("invalid Yahoo split session date")
    sessions = frame.index.normalize()
    if not sessions.is_unique or not sessions.is_monotonic_increasing:
        raise ValueError("Yahoo split history sessions must be ordered and unique")
    ratios = frame[SPLIT_COLUMN].map(split_ratio).replace(0, 1)
    later_splits = ratios.iloc[::-1].cumprod().iloc[::-1].shift(-1, fill_value=1)
    if not later_splits.map(math.isfinite).all() or not later_splits.gt(0).all():
        raise ValueError("invalid cumulative stock split ratio")
    result = frame.copy()
    result[price_columns] = result[price_columns].mul(later_splits, axis=0)
    # Paper uses both close columns as execution/mark inputs. Keep the as-traded
    # units in both so the shared reader cannot select a total-return series.
    result["Adj Close"] = result["Close"]
    return result


def verified_share_splits(
    basis: Any, allowed_tickers: set[str]
) -> dict[str, float]:
    if (
        not isinstance(basis, dict)
        or set(basis) != {"close_basis", "effective_ratios"}
        or basis["close_basis"] != AS_TRADED_CLOSE_BASIS
        or not isinstance(basis["effective_ratios"], dict)
    ):
        raise ValueError("invalid paper share basis")
    ratios = {}
    for ticker, value in basis["effective_ratios"].items():
        if ticker not in allowed_tickers or not isinstance(value, (int, float)):
            raise ValueError("invalid paper split ticker or ratio")
        ratio = split_ratio(value)
        if not ratio:
            raise ValueError("zero paper split ratio")
        ratios[ticker] = ratio
    return ratios
