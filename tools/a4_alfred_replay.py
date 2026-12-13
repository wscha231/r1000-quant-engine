"""Read-only A4 date-archive replay. Never emits an approved Native input.

Use the existing Lake with an explicitly pinned, verified execution. The
calendar and release lags are the ones used by the Native builder. A decision
can use only the designated period, never an older substitute for a gap.
ALFRED dates do not authenticate original publication, receipt or rights.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
import hashlib
import json
import math

import pandas as pd

from tools import build_run287_chameleon_macro_inputs as native
from tools import build_run287_chameleon_macro_risk as risk
from tools.long_history_lake import project_alfred_versions


# Period cadence, existing component name, lookback in NYSE sessions.
_COMPONENTS = {
    "WALCL": ("W-WED", "fed_assets_contraction", 20),
    "ICSA": ("W-SAT", "initial_claims_stress", 20),
    "NFCI": ("W-FRI", "nfci_stress", 0),
    "UNRATE": ("MS", "employment_stress", 63),
    "PAYEMS": ("MS", "economic_diffusion_stress", 63),
}


def _require(ok, code):
    if not ok:
        raise ValueError(code)


def _legs(calendar, series, rows, through, policy):
    """Freeze each operand at its own cutoff, before taking differences."""
    # Verify even unselected versions before grouping the immutable rows.
    _require(all(r.get("series") == series for r in rows), "alfred_wrong_series")
    project_alfred_versions(rows, calendar["decision_time_utc"].iloc[-1], through)
    by_date = defaultdict(list)
    for row in rows:
        by_date[row["observation_date"]].append(row)

    # Compute expected periods independently of which rows happened to arrive.
    # A later archive adding a missing observation must not move this schedule.
    freq = _COMPONENTS[series][0]
    periods = pd.Series(pd.date_range(
        pd.Timestamp(calendar["decision_date"].iloc[0]) - pd.Timedelta(days=120),
        calendar["decision_date"].iloc[-1], freq=freq,
    ))
    times = native.fred_available_from(periods, policy)
    legs = []
    for cutoff in calendar["decision_time_utc"]:
        at = pd.Timestamp(cutoff)
        pos = int(times.searchsorted(at, side="right")) - 1
        _require(pos >= 0, "alfred_period_schedule")
        period = periods.iloc[pos].date().isoformat()
        candidates = by_date.get(period)
        leg = {"decision_at": cutoff, "period": period, "value": None,
               "vintage": None, "available_from": None}
        if candidates:
            records = project_alfred_versions(candidates, cutoff, through)["records"]
            if records:
                record = records[0]
                when = max(pd.Timestamp(record["available_at"]), times.iloc[pos])
                _require(when <= at, "alfred_future_leg")
                leg.update(value=record["value"], vintage=record["vintage_date"],
                           available_from=when.isoformat())
        legs.append(leg)
    return legs


def _component(series, current, past):
    value = current["value"]
    if value is None:
        return None
    if series == "NFCI":
        return value
    if past is None or past["value"] is None:
        return None
    base = past["value"]
    if series == "UNRATE":
        result = value - base
    else:
        if base == 0:
            return None
        result = value / base - 1
        if series in ("PAYEMS", "WALCL"):
            result = -result
    return result if math.isfinite(result) else None


def _series_rows(calendar, series, rows, through, policy):
    legs = _legs(calendar, series, rows, through, policy)
    _, component, lag = _COMPONENTS[series]
    for i, current in enumerate(legs):
        past = legs[i - lag] if lag and i >= lag else None
        yield {"series": series, "component": component,
               "session": calendar["decision_date"].iloc[i],
               "current": current, "prior": past,
               "diagnostic_value": _component(series, current, past)}


def _readiness(calendar, records, as_of, records_sha):
    """Use the existing risk reader, without building or publishing a report."""
    config = risk.load_contract()
    registry = risk.component_registry(config)
    raw = calendar.to_csv(index=False, lineterminator="\n").encode()
    calendar_sha = hashlib.sha256(raw).hexdigest()
    validated = risk.validate_calendar(calendar, calendar_sha)
    ordinals = dict(zip(calendar.decision_date, calendar.nyse_session_ordinal))
    # Reserve a common warm-up for all components, including the 63-session
    # changes. The reader still rejects gaps anywhere in the evaluated span.
    warmup = max(spec[2] for spec in _COMPONENTS.values())
    rows = []
    for record in records:
        if ordinals[record["session"]] < warmup:
            continue
        if record["diagnostic_value"] is None:
            continue
        leg, prior = record["current"], record["prior"]
        axis, direction = registry[record["component"]]
        available = pd.Timestamp(leg["available_from"])
        if prior is not None:
            available = max(available, pd.Timestamp(prior["available_from"]))
        rows.append(dict(
            decision_date=record["session"], decision_time_utc=leg["decision_at"],
            nyse_session_ordinal=ordinals[record["session"]],
            calendar_source_sha256=calendar_sha, axis=axis, component=record["component"],
            raw_value=record["diagnostic_value"], risk_direction=direction,
            source_observation_date=leg["period"], available_from=available.isoformat(),
            source_kind="ALFRED_DATE_ARCHIVE_DIAGNOSTIC", source_sha256=records_sha,
            truth_class="FREE_PROXY",
        ))
    if not any(r["decision_date"] == as_of for r in rows):
        return {"status": "NO_CURRENT_COMPONENTS", "ready_components": []}
    _require(len({r["decision_date"] for r in rows}) == len(calendar) - warmup,
             "alfred_incomplete_session_span")
    metrics = risk.validate_metrics(pd.DataFrame(rows), config, pd.Timestamp(as_of), validated)
    scores = risk.compute_component_percentiles(metrics, config)
    today = scores[scores.decision_date == pd.Timestamp(as_of)]
    axes = risk.aggregate_axes(today, config)
    return {
        "status": "ISOLATED_COMPONENT_DIAGNOSTIC", "validated_metric_rows": len(metrics),
        "warmup_sessions": warmup, "evaluated_sessions": len(calendar) - warmup,
        "ready_components": sorted(today.loc[today.component_ready, "component"]),
        "axes_meeting_count_in_subset": sorted(axes.loc[axes.axis_ready, "axis"]),
    }


def replay(lake, as_of, *, commit_sha256, catalog_sha256, execution_receipt_sha256):
    """Return private diagnostics for five series. No publication or fit."""
    _require(type(as_of) is str and date.fromisoformat(as_of).isoformat() == as_of,
             "alfred_as_of")
    _require(lake.parent == commit_sha256 and not lake.pending and lake.catalog == lake.before,
             "alfred_unverified_head")
    receipt = lake.verified_execution()
    _require(receipt["execution_receipt_sha256"] == execution_receipt_sha256
             and receipt["catalog_sha256"] == catalog_sha256
             and receipt["commit_sha256"] == commit_sha256
             and receipt["study_recomputed_from_drive"] is True,
             "alfred_execution_mismatch")
    contract = native.load_contract(native.DEFAULT_CONTRACT)
    calendar = native.build_calendar(pd.Timestamp(as_of), contract)
    _require(calendar["decision_date"].iloc[-1] == as_of, "alfred_non_session")
    policies = {s["series_id"]: s["availability"] for s in contract["fred"].values()}
    records, sources = [], {}
    for series in _COMPONENTS:
        key = "alfred/" + series
        entry = lake.catalog["datasets"].get(key, {})
        _require(entry.get("status") in ("COLLECTED", "UNCHANGED")
                 and entry.get("evidence") == "alfred_date_archive"
                 and entry.get("series") == series, "alfred_source_unavailable")
        rows = lake.get_records(key)
        _require(len(rows) == entry["rows"], "alfred_row_count")
        sources[series] = entry["normalized"]
        records.extend(_series_rows(calendar, series, rows, entry["requested_through"],
                                    policies[series]))
        del rows
    encoded = json.dumps(records, sort_keys=True, separators=(",", ":"), allow_nan=False)
    digest = hashlib.sha256(encoded.encode()).hexdigest()
    return {"schema": "a4-alfred-date-replay-v1", "as_of": as_of,
            "mode": "DATE_ARCHIVE_RESEARCH_ONLY", "historical_pit_certified": False,
            "eligible_for_selector": False, "risk_admitted": False,
            "training_allowed": False, "orders_allowed": False,
            "commit_sha256": commit_sha256, "catalog_sha256": catalog_sha256,
            "execution_receipt_sha256": execution_receipt_sha256,
            "quality": receipt["quality_status"], "normalized_sources": sources,
            "records_sha256": digest,
            "diagnostic": _readiness(calendar, records, as_of, digest),
            "records": records}
