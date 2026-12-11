"""M0 diagnostics. All session clocks and equity denominators must be frozen upstream."""
from decimal import Decimal
from research.a2_research_intake_v1 import stamp


def joint_coverage(equities, identified, priced):
    """One filing vintage, including every unpriced common-equity row."""
    if isinstance(identified, (dict, str, bytes)) or isinstance(priced, (dict, str, bytes)):
        raise ValueError("expected iterables of eligible row IDs")
    identified, priced = set(identified), set(priced)
    if not equities or not (identified | priced) <= set(equities):
        raise ValueError("universe mismatch")
    values = {k: Decimal(str(v)) for k, v in equities.items()}
    if any(not v.is_finite() or v <= 0 for v in values.values()):
        raise ValueError("invalid common-equity value")
    total = sum(values.values())
    covered = sum(v for k, v in values.items() if k in identified and k in priced)
    return dict(denominator=str(total), paired=str(covered), fraction=float(covered / total),
                identity_fraction=float(sum(values[k] for k in identified) / total),
                price_fraction=float(sum(values[k] for k in priced) / total),
                passes=covered >= Decimal(".98") * total)


def peak_loss63(calendar, prices, *, cutoff):
    """Entry and 63 following NYSE closes. Missing paths remain unresolved."""
    if len(calendar) != 64 or any(stamp(a) >= stamp(b) for a, b in zip(calendar, calendar[1:])):
        raise ValueError("expected entry and 63 ordered session closes")
    import pandas_market_calendars as mcal
    sequence = [stamp(t) for t in calendar]
    if (sequence[-1] - sequence[0]).days > 150:
        raise ValueError("invalid session span")
    exact = mcal.get_calendar("NYSE").schedule(
        start_date=sequence[0].date(), end_date=sequence[-1].date())
    if list(exact.market_close) != sequence:
        raise ValueError("NYSE session substitution")
    limit = stamp(cutoff)
    if stamp(calendar[-1]) > limit:
        return None
    peak, hit = Decimal(0), False
    for close in calendar:
        if close not in prices:
            return None
        value, available = prices[close]
        if not stamp(close) <= stamp(available) <= limit:
            return None
        amount = Decimal(str(value))
        if not amount.is_finite() or amount <= 0:
            return None
        peak = max(peak, amount)
        hit |= amount < Decimal(".80") * peak
    return hit
