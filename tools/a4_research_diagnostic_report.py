"""Attach a separately pinned A4 research diagnostic to the private daily report."""
from datetime import date, timedelta
import math
from pathlib import Path

from tools import daily_crisis_report_clock as clock, free_market_context as free
from tools.macro_history_sources import digest


def benchmark(row):
    # Incomplete windows retain their denominator and have no estimated value.
    result = {}
    for window in (20, 63):
        value, count = row[f"rv{window}"], row[f"valid_returns_{window}"]
        clock.need(type(count) is int and 0 <= count <= window and
                   ((count < window and value is None) or
                    (count == window and type(value) in (int, float) and
                     math.isfinite(value) and value >= 0)), "RESEARCH_VOLATILITY_WINDOW")
        result[str(window)] = dict(value=value, valid_returns=count, required_returns=window)
    return result


def load(path, pin, *, expected_session, now, output_dir):
    """Project only the dated, numeric context. Approval and source admission are separate."""
    blocked = dict(status="BLOCKED", blocker="RESEARCH_DIAGNOSTIC_INVALID",
                   native_risk_input=False, a5_policy_input=False)
    try:
        clock.sha(pin)
        path = Path(path)
        clock.need(not path.resolve().is_relative_to(output_dir.resolve()), "RESEARCH_DIAGNOSTIC_PATH")
        clock.need(not any(parent.is_symlink() for parent in path.parents), "RESEARCH_DIAGNOSTIC_PATH")
        raw = clock.bounded(path, 64 * 1024)
        clock.need(digest(raw) == pin, "RESEARCH_DIAGNOSTIC_HASH")
        doc = free.strict_json(raw)
        clock.need(doc["schema"] == "a4-private-realized-risk-research-v1"
                   and doc["scope"] == "PRIVATE_RESEARCH_ONLY"
                   and doc["status"] == "RETROSPECTIVE_PARTIAL_RESEARCH_ONLY", "RESEARCH_DIAGNOSTIC_SCOPE")
        session = doc["market_session"]
        if session != expected_session:
            return dict(blocked, blocker="RESEARCH_DIAGNOSTIC_SESSION_MISMATCH")
        times = clock.session_times(session)
        original_cutoff = clock.stamp(doc["decision_cutoff_utc"])
        replay = doc["retrospective"]
        price_available = clock.stamp(replay["price_reconstructed_as_of_utc"])
        ofr = replay["reference_ofr"]
        ofr_received = clock.stamp(ofr["original_r1000_read_utc"])
        observed = date.fromisoformat(ofr["observation_date"])
        target = date.fromisoformat(session)
        now = clock.stamp(now)
        clock.need(times and original_cutoff == times["close"] + timedelta(minutes=15)
                   and original_cutoff < price_available <= now
                   and original_cutoff < ofr_received <= now
                   and observed.isoformat() == ofr["observation_date"]
                   and 0 < (target - observed).days <= 14
                   and ofr["market_cutoff_eligible"] is False, "RESEARCH_DIAGNOSTIC_CLOCK")
        schedule = clock.mcal.get_calendar("NYSE").schedule(start_date=observed + timedelta(days=1),
                                                             end_date=target)
        lag = len(schedule)
        clock.need(lag == ofr["lag_vs_target_nyse_sessions"], "RESEARCH_OFR_OBSERVATION_LAG")
        credit, funding = ofr["credit_index_points"], ofr["funding_index_points"]
        clock.need(all(type(value) in (int, float) and math.isfinite(value)
                       for value in (credit, funding)), "RESEARCH_OFR_VALUES")
        audit = doc["price_audit"]
        breadth = audit["vol20_over_vol63_gt_one"]
        count, total = breadth["numerator"], breadth["denominator"]
        clock.need(audit["benchmark_common_session"] == session
                   and audit["benchmark_lag_sessions"] == {"SPY": 0, "QQQ": 0}
                   and audit["price_basis"] == "ALPACA_SIP_SPLIT_ADJUSTED_USD"
                   and type(count) is int and type(total) is int and 0 <= count <= total <= 606 and total > 0,
                   "RESEARCH_PRICE_OBSERVATION")
        boundary = doc["operational"]
        clock.need(all(boundary[key] is False for key in
                       ("native_axes_admitted", "historical_pit_certified", "model_fit", "a5_policy_input")),
                   "RESEARCH_DIAGNOSTIC_AUTHORITY")
        return dict(status="ATTACHED_RETROSPECTIVE_RESEARCH", session=session, diagnostic_sha256=pin,
                    decision_cutoff_utc=original_cutoff.isoformat(), price_available_at_utc=price_available.isoformat(),
                    price_bundle_sha256=clock.sha(doc["identities"]["price_bundle"]["sha256"]),
                    annualized_realized_volatility={ticker: benchmark(audit[ticker]) for ticker in ("SPY", "QQQ")},
                    short_volatility_above_long=dict(numerator=count, denominator=total),
                    ofr=dict(observation_date=observed.isoformat(), received_at_utc=ofr_received.isoformat(),
                             original_sha256=clock.sha(ofr["official_sha256"]),
                             lag_nyse_sessions=lag, credit_index_points=credit, funding_index_points=funding,
                             used_at_original_cutoff=False, independent_native_risk_vote=False),
                    native_risk_input=False, a5_policy_input=False)
    except (OSError, TypeError, ValueError, AttributeError, KeyError, OverflowError, RuntimeError):
        return blocked


def render(context):
    heading = ["", "## Retrospective A4 research diagnostic", "", f"- `{context['status']}`"]
    if context["status"] == "BLOCKED":
        return heading + [f"- Reason code `{context['blocker']}`"]
    ofr = context["ofr"]
    lines = heading + [
        f"- Prices for {context['session']} became available at {context['price_available_at_utc']}.",
        f"- The original cutoff was {context['decision_cutoff_utc']}.",
        f"- The OFR observation for {ofr['observation_date']} was received at {ofr['received_at_utc']}. "
        f"Its observation date is {ofr['lag_nyse_sessions']} NYSE sessions behind the price session.",
        f"- OFR credit and funding contributions were {ofr['credit_index_points']:.3f} and "
        f"{ofr['funding_index_points']:.3f} index points.",
        "- Report context only. Native risk inputs and A5 policy are separate.",
        "",
        "| Benchmark | 20 sessions | 63 sessions |",
        "| --- | ---: | ---: |",
    ]
    for ticker, windows in context["annualized_realized_volatility"].items():
        values = []
        for window in ("20", "63"):
            row = windows[window]
            value = "Missing" if row["value"] is None else f"{row['value']:.2%}"
            values.append(f"{value} ({row['valid_returns']}/{row['required_returns']})")
        lines.append(f"| {ticker} | {' | '.join(values)} |")
    breadth = context["short_volatility_above_long"]
    return lines + [f"- For {breadth['numerator']} of {breadth['denominator']} eligible equities, "
                    "20-session volatility exceeded 63-session volatility."]
