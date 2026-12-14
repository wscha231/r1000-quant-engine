"""Attribute sale proceeds to a same-close buy basket for a fixed 21-session test."""
import math
import pandas as pd


def compare_exits(events, exits, adjusted):
    """Diagnostic pro-rata pooling. No lot matching, future trades, or terminal fills."""
    if not adjusted.index.is_unique or not adjusted.index.is_monotonic_increasing:
        raise ValueError("invalid session index")
    if events.duplicated(["date", "ticker"]).any() or exits.duplicated(["exit_date", "ticker"]).any():
        raise ValueError("duplicate fill or exit")
    output, allocations = [], []
    groups = {d: g.set_index("ticker") for d, g in events.groupby("date")}
    for exit_row in exits.itertuples():
        d, ticker = exit_row.exit_date, exit_row.ticker
        fills = groups[d]
        sale = fills.loc[ticker]
        buys = fills.loc[fills.move > 0]
        sales = fills.loc[fills.move < 0]
        budget = float(-sales.move.sum() - sales.cost.sum())
        spent = float(buys.move.sum() + buys.cost.sum())
        if (sale.move >= 0 or abs(sale.after) > 1e-10 or not budget > 0 or spent <= 0
                or not math.isclose(budget, spent, abs_tol=1e-9) or (fills.cost < 0).any()):
            raise ValueError("exit funding does not reconcile")
        net = -sale.move - sale.cost
        share = net / spent
        row = dict(date=d, ticker=ticker, cause=exit_row.cause_class, sale=-sale.move,
                   sale_cost=sale.cost, buy_cost=share * buys.cost.sum(), status="IMMATURE")
        output.append(row)
        for name, buy in buys.iterrows():
            allocations.append(dict(date=d, ticker=ticker, replacement=name,
                                    notional=share * buy.move, fee=share * buy.cost))
        end = adjusted.index.get_loc(d) + 21
        if end >= len(adjusted):
            continue
        path = adjusted.loc[d:adjusted.index[end], [ticker, *buys.index]]
        if not (path.gt(0) & path.lt(float("inf"))).all().all():
            row["status"] = "MISSING_PATH"
            continue
        gains = path.iloc[-1] / path.iloc[0] - 1
        hold = gains[ticker]
        if (str(adjusted.index[end].date()) != exit_row.horizon_end or
                not math.isclose(hold, exit_row.stock_total_return_21, abs_tol=1e-9)):
            raise ValueError("frozen horizon mismatch")
        replace = float(buys.move @ (1 + gains.loc[buys.index])) * share / (-sale.move) - 1
        row.update(status="OBSERVED", hold=hold, replace=replace, difference=replace-hold,
                   horizon_end=adjusted.index[end], tax=None)
        for rate in (.10, .20):
            row[f"gain_haircut_{int(rate*100)}"] = replace-hold-rate*(max(0, replace)-max(0, hold))
    return pd.DataFrame(output), pd.DataFrame(allocations)
