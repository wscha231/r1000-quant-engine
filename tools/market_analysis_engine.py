"""Unified US market research: native ten-axis risk + free context, offline.

Only this request's pinned inputs are consumed. No implicit latest cache, network,
portfolio effects, or historical PIT promotion. Current vintage is descriptive.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
from datetime import timedelta

import pandas as pd

from tools import free_market_context as free
from tools import chameleon_market_context_v2 as context
from tools import build_run287_chameleon_macro_risk as risk
from tools import daily_crisis_report_clock as clock

SCHEMA = "market-analysis-report-v1"
REQUEST_SCHEMA = "market-analysis-request-v1"
REQUEST_SCHEMA_V2 = "market-analysis-request-v2"
CONTRACT_PATH = Path(__file__).resolve().parents[1] / "docs/market_analysis_contract_v1.json"
SAFETY = {**context.SAFETY, "source_admission_allowed": False,
          "portfolio_overlay_allowed": False, "policy_handoff_implemented": False,
          "notification_enabled": False, "ledger_mutation_allowed": False,
          "order_generation_allowed": False, "target_book_write_allowed": False}
MAX_TOTAL_BYTES = 64 * 1024**2
MAX_FILE_BYTES = 8 * 1024**2
MAX_NATIVE_METRIC_BYTES = 32 * 1024**2
MAX_INPUTS = 40
NATIVE_KINDS = frozenset({"risk_metrics", "risk_calendar", "risk_context"})
CREDIT_SOURCE_IDS = frozenset({"fred:BAMLH0A0HYM2", "fred:BAMLC0A0CM"})


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def need(condition, code):
    free.require(condition, code)


def safe_path(name):
    need(type(name) is str and 0 < len(name) <= 200 and "\\" not in name,
         "INPUT_PATH")
    p = PurePosixPath(name)
    need(not p.is_absolute() and all(x not in {"", ".", ".."} for x in name.split("/"))
         and all(re.fullmatch(r"[A-Za-z0-9_.-]+", x) for x in p.parts)
         and all(x.split(".")[0].upper() not in
                 {"CON", "PRN", "AUX", "NUL", *("COM"+str(n) for n in range(1,10)),
                  *("LPT"+str(n) for n in range(1,10))} for x in p.parts), "INPUT_PATH")
    return p


def bounded(path, limit):
    # Reject special files before opening: a FIFO may otherwise block forever.
    info = path.lstat()
    need(stat.S_ISREG(info.st_mode) and not path.is_symlink() and info.st_size <= limit,
         "INPUT_TYPE_OR_SIZE")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    descriptor = os.open(path, flags)
    with os.fdopen(descriptor, "rb") as handle:
        before = os.fstat(handle.fileno())
        need(stat.S_ISREG(before.st_mode) and before.st_size <= limit, "INPUT_TYPE_OR_SIZE")
        raw = handle.read(limit+1)
        after = os.fstat(handle.fileno())
    current = path.lstat()
    key = lambda s: (s.st_ino, s.st_size, s.st_mtime_ns)
    need(len(raw) <= limit and len(raw) == before.st_size and key(info) == key(before) == key(after) == key(current),
         "INPUT_CHANGED")
    return raw


def current_session(cutoff):
    # Reuse the actual XNYS close calendar, including DST and early closes.
    now = clock.stamp(cutoff)
    schedule = clock.mcal.get_calendar("NYSE").schedule(
        start_date=(now.date()-timedelta(days=14)).isoformat(), end_date=now.date().isoformat())
    eligible = schedule[schedule["market_close"] + pd.Timedelta(minutes=15) <= pd.Timestamp(now)]
    need(not eligible.empty, "COMPLETED_SESSION_REQUIRED")
    return eligible.index[-1].date().isoformat()


def native_supplier_expiry(inputs):
    """Read the common supplier grant carried by an entire retained packet."""
    pin_key, expiry_key = "native_supplier_review_sha256", "native_supplier_expires_at"
    reviewed = [spec for spec in inputs if pin_key in spec or expiry_key in spec]
    if not reviewed:
        return None
    packet = [spec for spec in inputs if spec["kind"] in NATIVE_KINDS or
              (spec["kind"] in {"macro", "macro_v2"} and spec.get("source_id") in CREDIT_SOURCE_IDS)]
    need(reviewed == packet and NATIVE_KINDS <= {spec["kind"] for spec in packet},
         "NATIVE_SUPPLIER_PACKET_BINDING")
    pins = set()
    for spec in reviewed:
        pin = spec.get(pin_key)
        need(isinstance(pin, str) and re.fullmatch(r"[a-f0-9]{64}", pin), "NATIVE_SUPPLIER_REVIEW_PIN")
        pins.add((pin, clock.stamp(spec.get(expiry_key))))
    need(len(pins) == 1, "NATIVE_SUPPLIER_PACKET_BINDING")
    return next(iter(pins))[1]


def current_request_expiry(inputs, cutoff):
    ordinary = clock.stamp(cutoff) + timedelta(days=1)
    supplier_end = native_supplier_expiry(inputs)
    return (ordinary if supplier_end is None else min(ordinary, supplier_end)).isoformat()


def verify_request(raw, expected_sha, cutoff, session):
    need(type(expected_sha) is str and re.fullmatch(r"[0-9a-f]{64}", expected_sha)
         and sha(raw) == expected_sha, "REQUEST_HASH_REQUIRED")
    need(len(raw) <= 256*1024, "REQUEST_SIZE")
    request = free.strict_json(raw)
    need(type(request) is dict and request.get("schema") in {REQUEST_SCHEMA, REQUEST_SCHEMA_V2}
         and request.get("market") == "US", "REQUEST_SCHEMA_OR_MARKET")
    now = clock.stamp(cutoff)
    available, expires = clock.stamp(request.get("available_at")), clock.stamp(request.get("expires_at"))
    entries = request.get("inputs")
    v2 = request["schema"] == REQUEST_SCHEMA_V2
    need(type(entries) is list and len(entries) <= (64 if v2 else MAX_INPUTS), "INPUT_COUNT")
    names, roles = set(), set()
    for spec in entries:
        need(type(spec) is dict, "INPUT_SPEC")
        kind = spec.get("kind")
        if kind in {"macro", "macro_v2"}:
            need(type(spec.get("source_id")) is str, "MACRO_SOURCE_ID_REQUIRED")
        kinds = {"macro", "cot_tff", "price_context", "sce_export", "risk_metrics", "risk_calendar", "risk_context"}
        need(kind in kinds or (v2 and kind in {"macro_v2", "macro_primary", "financing_primary", "valuation_cape",
                                               "learning_release", "learning_original", "cboe_put_call"}), "INPUT_KIND")
        if kind == "cboe_put_call":
            need(spec.get("universe") in {"EQUITY", "INDEX", "TOTAL"}
                 and spec.get("format") == "CBOE_LEGACY_DAILY_CSV", "CBOE_INPUT_IDENTITY")
        if kind == "valuation_cape":
            need(spec.get("source_id") == "shiller:ie_data", "CAPE_SOURCE_IDENTITY")
        if kind == 'financing_primary':
            from tools.a4_financing_sources import FEEDS as FINANCING_FEEDS
            need(spec.get('feed') in FINANCING_FEEDS and type(spec.get('observation_through')) is str,
                 'FINANCING_FEED_WINDOW')
        if kind == "macro_primary":
            from tools.a4_primary_sources import FEEDS
            from tools.a4_primary_macro_sources import FEEDS as ECONOMIC_FEEDS
            need(spec.get("feed") in {*FEEDS,*ECONOMIC_FEEDS} and type(spec.get("observation_start")) is str
                 and type(spec.get("observation_through")) is str, "PRIMARY_FEED_WINDOW")
        if kind == "learning_release":
            need(type(spec.get("policy_sha256")) is str and re.fullmatch(r"[a-f0-9]{64}",spec["policy_sha256"]),
                 "LEARNING_POLICY_PIN_REQUIRED")
            if 'forward_policy_sha256' in spec:
                need(type(spec['forward_policy_sha256']) is str and re.fullmatch('[a-f0-9]{64}',spec['forward_policy_sha256']),
                     'FORWARD_POLICY_PIN_REQUIRED')
        role = ("macro" if kind == "macro_v2" else kind, spec.get("feed") if kind in {"macro_primary",'financing_primary'} else
                spec.get("source_id") if kind in {"macro", "macro_v2"} else
                spec.get("universe") if kind == "cboe_put_call" else spec.get('sha256') if kind=='learning_original' else None)
        need(role not in roles, "DUPLICATE_INPUT_ROLE"); roles.add(role)
        path = spec.get("path"); safe_path(path)
        need(path not in names, "DUPLICATE_INPUT_PATH"); names.add(path)
        need(type(spec.get("sha256")) is str and re.fullmatch(r"[0-9a-f]{64}", spec["sha256"]), "INPUT_HASH_REQUIRED")
        need(spec.get("status") in {"COLLECTED", "UNCHANGED"}, "SOURCE_NOT_CONSUMABLE")
        collected = clock.stamp(spec.get("collected_at"))
        need(collected <= available, "SOURCE_AFTER_REQUEST")
    supplier_end = native_supplier_expiry(entries)
    if supplier_end is not None:
        need(now < supplier_end, "NATIVE_SUPPLIER_AUTHORIZATION_EXPIRED")
        need(expires <= supplier_end, "NATIVE_SUPPLIER_REQUEST_EXPIRY")
    # Selection may recover an expired or stale packet. Validate its structure
    # and original source clocks before returning either recoverable reason.
    need(available <= now < expires and available < expires
         and expires-available <= timedelta(days=4), "REQUEST_CLOCK_OR_EXPIRY")
    need(request.get("session") == session == current_session(cutoff), "REQUEST_SESSION_NOT_CURRENT")
    return request


def sce_rows(raw, collected_at, cutoff):
    """Explicit standardized export. Does not claim native workbook conversion.

    Values are means of subjective probabilities, not AAII bullish fractions.
    Native original/conversion verification is a separate Source dependency.
    """
    records = free.csv_records(raw)
    need(bool(records) and len(records) <= 1000, "SCE_ROW_COUNT")
    need(set(records[0]) == {"month", "mean_probability_stock_prices_higher_12m_percent"}, "SCE_COLUMNS")
    meta = free.provenance(raw, provider="NYFED_SCE", dataset="STANDARDIZED_EXPORT_NOT_NATIVE_WORKBOOK",
                           collected_at=collected_at, cutoff=cutoff)
    result, seen = [], set()
    for r in records:
        month = r["month"]
        need(type(month) is str and re.fullmatch(r"[0-9]{4}-[0-9]{2}", month), "SCE_MONTH")
        day = free.iso_date(month+"-01").isoformat()
        need(month not in seen, "SCE_DUPLICATE_MONTH"); seen.add(month)
        text = r["mean_probability_stock_prices_higher_12m_percent"]
        value = None if text in {"", ".", "NA", "N/A"} else free.number(text)
        need(value is None or 0 <= value <= 100, "SCE_PROBABILITY_RANGE")
        result.append(free.record(meta, "US_HOUSEHOLD_HEADS", day,
            "mean_probability_stock_prices_higher_12m", None if value is None else value/100,
            "fraction", original_workbook_verified=False, conversion_verified=False))
    return result


def native_sentiment(row, ready):
    """Expose the incumbent overlay without presenting retained greed as current."""
    greed_ready = ready and bool(row.get("greed_conditions_ready"))
    guards_ready = ready and bool(row.get("fear_recovery_pause_guards_ready"))
    label = row.get("sentiment_overlay") if ready else None
    if ((label in {"NONE", "EXTREME_GREED"} and not greed_ready)
            or (label == "FEAR_RECOVERY" and not guards_ready)):
        label = None
    conditions = ("vix_lower_10pct", "hy_and_ig_spreads_lower_10pct",
                  "spy_ma200_distance_upper_10pct", "equity_put_call_lower_10pct",
                  "index_high_breadth_narrowing")
    return dict(schema="a4-native-sentiment-context-v1", basis="INCUMBENT_SENTIMENT_OVERLAY",
        status="OBSERVED" if ready and greed_ready and guards_ready else "PARTIAL" if ready else "DATA_BLOCKED",
        state=label, score=None, cnn_fear_greed_index=False,
        greed_conditions_ready=greed_ready,
        greed_condition_count=int(row["greed_condition_count"]) if greed_ready else None,
        extreme_greed_active=bool(row["extreme_greed_active"]) if greed_ready else None,
        greed_conditions={key: row.get(key) if ready else None for key in conditions},
        fear_episode_active=bool(row["fear_episode_active"]) if ready else None,
        fear_recovery_stage=int(row["fear_recovery_stage"]) if ready else None,
        fear_recovery_guards_ready=guards_ready,
        fear_recovery_paused=bool(row["fear_recovery_paused"]) if guards_ready else None,
        overlaps_with=["PRICE_BREADTH", "OPTION_VARIANCE", "PUT_CALL_ACTIVITY", "CREDIT"],
        independent_risk_vote=False, automatic_trade_signal=False)


def native_risk(blobs, session, cutoff, *, include_review_timing=False):
    """Compute with the incumbent contract; no new risk model or thresholds."""
    if "risk_metrics" not in blobs or "risk_calendar" not in blobs:
        return {"status": "DATA_BLOCKED", "blockers": ["NATIVE_RISK_METRICS_AND_CALENDAR_REQUIRED"],
                "state": None, "risk_score": None, "axes": [], "ready_axis_count": 0,
                "required_axes_ready": False, "fear_recovery_stage": None,
                "sentiment_context": native_sentiment({}, False)}
    cfg = risk.load_contract()
    calendar_raw = blobs["risk_calendar"]
    calendar = risk.validate_calendar(clock.table(calendar_raw), sha(calendar_raw))
    metrics = risk.validate_metrics(clock.table(blobs["risk_metrics"]), cfg, pd.Timestamp(session), calendar)
    need(not metrics.empty and metrics["decision_date"].max().date().isoformat() == session,
         "NATIVE_RISK_SESSION_MISMATCH")
    need(metrics["decision_time_utc"].max() <= pd.Timestamp(clock.stamp(cutoff)), "NATIVE_RISK_FUTURE_DECISION")
    decisions = {d: g["decision_time_utc"].iloc[0] for d,g in metrics.groupby("decision_date")}
    sessions = {d: (int(g["nyse_session_ordinal"].iloc[0]), str(g["calendar_source_sha256"].iloc[0]))
                for d,g in metrics.groupby("decision_date")}
    raw_context = clock.context_table(blobs["risk_context"]) if "risk_context" in blobs else None
    ctx = risk.validate_context(raw_context, cfg, pd.Timestamp(session), decisions, sessions, calendar)
    components = risk.compute_component_percentiles(metrics, cfg)
    axes = risk.aggregate_axes(components, cfg)
    daily = risk.build_daily_risk(axes, ctx, cfg)
    sentiment = risk.build_sentiment_history(daily, components, ctx, cfg)
    latest = daily.iloc[-1]
    ready = bool(latest["state_change_allowed"])
    latest_axes = axes[axes["decision_date"] == pd.Timestamp(session)].to_dict(orient="records")
    # A previously effective state is never advertised as a fresh current state
    # while the incumbent readiness gate is closed.
    result = {"status": "READY_RESEARCH_ONLY" if ready else "DATA_BLOCKED",
        "blockers": [] if ready else ["INCUMBENT_TEN_AXIS_READINESS_NOT_MET"],
        "state": latest["effective_state"] if ready else None,
        "observed_state": latest["observed_state"] if ready else None,
        "risk_score": latest["risk_score"] if ready else None,
        "ready_axis_count": int(latest["ready_axis_count"]),
        "required_axes_ready": bool(latest["required_axes_ready"]), "axes": latest_axes,
        "fear_recovery_stage": sentiment.iloc[-1]["fear_recovery_stage"] if ready else None,
        "sentiment_context": native_sentiment(sentiment.iloc[-1].to_dict(), ready),
        "declared_input_truth_class": risk._worst_truth(list(metrics["truth_class"]), cfg),
        "contract_sha256": sha(risk.DEFAULT_CONTRACT.read_bytes()),
        "calibration_or_economic_approval": False}
    if include_review_timing and ready:
        from tools.a4_macro_diagnosis import native_review_timing
        result["review_timing"] = native_review_timing(
            daily, sentiment.iloc[-1], cfg["state_machine"]["states_in_severity_order"])
    return risk.json_safe(result)


def input_limit(spec):
    if spec['kind'] == 'valuation_cape':
        return 4 * 1024**2
    if spec['kind']=='financing_primary':
        from tools.a4_financing_sources import input_limit as financing_limit
        return financing_limit(spec['feed'])
    # Full six-year native metric panels exceed the ordinary source-file cap.
    # Match the incumbent report reader's32MiB metric bound, not its risk policy.
    if spec["kind"] == "macro_primary":
        from tools.a4_primary_sources import MAX_ORIGINAL
        return MAX_ORIGINAL
    return MAX_NATIVE_METRIC_BYTES if spec["kind"] in {"risk_metrics", "learning_release", "learning_original"} else MAX_FILE_BYTES


def analyze(raw_request, supplied, *, expected_sha, cutoff, session):
    req = verify_request(raw_request, expected_sha, cutoff, session)
    need(type(supplied) is dict and set(supplied) == {s["path"] for s in req["inputs"]}, "INPUT_SET")
    macro, public, prices, surveys, native, receipts = [], [], [], [], {}, []
    enhanced_originals = []
    primary_rows = []
    financing_rows = []
    learning_release, cape = None, None
    treasury_3m = []
    need(all(type(x) is bytes for x in supplied.values()), "INPUT_BYTES_TYPE")
    need(sum(len(x) for x in supplied.values()) <= MAX_TOTAL_BYTES, "TOTAL_INPUT_BUDGET")
    for spec in req["inputs"]:
        raw = supplied[spec["path"]]
        need(type(raw) is bytes and 0 < len(raw) <= input_limit(spec) and sha(raw) == spec["sha256"], "INPUT_BYTES_HASH")
        kind, collected = spec["kind"], spec["collected_at"]
        receipts.append({k: spec[k] for k in ("kind", "path", "sha256", "status", "collected_at")})
        if kind == "cboe_put_call":
            receipts[-1].update(universe=spec["universe"], format=spec["format"])
        if req["schema"] == REQUEST_SCHEMA_V2 and kind in {"macro", "macro_v2"}:
            from tools import a4_liquidity_analysis as enhanced
            if spec.get("source_id", "").partition(":")[2] in enhanced.SERIES:
                enhanced_originals.append((raw, spec))
        if kind == "macro":
            macro.extend(context.macro_source_rows(raw, source_id=spec.get("source_id"), collected_at=collected, cutoff=cutoff))
        elif kind == "macro_v2":
            need(bool(enhanced_originals) and enhanced_originals[-1][1] is spec, "A4_UNREGISTERED_SOURCE")
        elif kind == "macro_primary":
            from tools import a4_primary_sources as primary
            from tools import a4_primary_macro_sources as economic
            adapter=economic if spec['feed'] in economic.FEEDS else primary
            normalize=adapter.normalize
            parameters=dict(request_year=spec.get('source_request_year')) if adapter is economic else {}
            records, _ = normalize(raw, spec["feed"], collected_at=collected,
                start=spec["observation_start"], through=spec["observation_through"],**parameters)
            if spec['feed'] == 'ust_nominal':
                from tools.a4_regime_context import treasury_three_month
                treasury_3m = treasury_three_month(raw, collected_at=collected,
                    start=spec['observation_start'], through=spec['observation_through'])
            need(len(primary_rows)+len(financing_rows)+len(records) <= 150000, "A4_OBSERVATION_BUDGET")
            primary_rows.extend(records)
        elif kind == 'financing_primary':
            from tools import a4_financing_sources as financing
            records,proof=financing.normalize(raw,spec['feed'],collected_at=collected,
                through=spec['observation_through'],period=spec.get('source_period'))
            receipts[-1].update(feed=spec['feed'],source_uri=proof['source_uri'],source_period=proof['period'])
            need(len(primary_rows)+len(financing_rows)+len(records)<=150000,'A4_OBSERVATION_BUDGET')
            financing_rows.extend(records)
        elif kind == "learning_release":
            learning_release = (raw, spec)
        elif kind == "valuation_cape":
            from tools.a4_regime_context import shiller_workbook
            cape = shiller_workbook(raw, collected_at=collected, cutoff=cutoff)
        elif kind == 'learning_original':
            pass  # Hash-bound original only; never a current risk operand.
        elif kind == "cot_tff":
            public.extend(free.cot_observations(raw, report_kind="TFF_FUTURES", collected_at=collected, cutoff=cutoff))
        elif kind == "cboe_put_call":
            records = free.cboe_observations(raw, universe=spec["universe"],
                collected_at=collected, cutoff=cutoff)
            need(bool(records), "CBOE_EMPTY_SOURCE")
            need(all(r["observation_date"] <= session for r in records), "CBOE_AFTER_DECISION_SESSION")
            public.extend(records)
        elif kind == "price_context":
            prices = free.strict_json(raw)
            need(type(prices) is list, "PRICE_CONTEXT_TYPE")
            for row in prices:
                need(type(row) is dict, "PRICE_CONTEXT_ROW_TYPE")
                need(clock.stamp(row.get("collected_at")) <= clock.stamp(collected), "PRICE_AFTER_SOURCE")
        elif kind == "sce_export":
            surveys = sce_rows(raw, collected, cutoff)
        else:
            native[kind] = raw
    composed = context.build_context(macro_rows=macro, public_rows=public, price_rows=prices,
        calendar_result=None, security_map=None, security_map_available_at=None,
        cutoff=cutoff, expected_session=session)
    survey_panel = free.trailing_context(surveys, cutoff=cutoff, max_age_days=75, lookback=120, minimum=24)
    if req["schema"] == REQUEST_SCHEMA_V2:
        model = native_risk(native, session, cutoff, include_review_timing=True)
    else:
        model = native_risk(native, session, cutoff)
    reassessment = reassessment_snapshot(composed, survey_panel, cutoff=cutoff, expires_at=req["expires_at"])
    from tools.candidate_reassessment_bridge import CLOSED as review_authority
    result = {"schema": SCHEMA, "status": model["status"], "market": "US", "session": session,
        "cutoff": cutoff, "request_sha256": expected_sha,
        "market_assessment": model, "existing_market_context": composed,
        "household_expectations": survey_panel,
        "candidate_reassessment_snapshot": reassessment,
        "candidate_reassessment_authority": dict(review_authority),
        "source_receipts": receipts, "network_requests_executed": 0,
        "input_producer_authenticated": False,
        "source_and_pit_admission": False,
        "missing_optional_sources": (["NYFED_SCE_NATIVE_WORKBOOK_AND_CONVERSION"] if
            not survey_panel else ["SCE_EXPORT_ORIGINAL_AND_CONVERSION_UNVERIFIED"]) +
            (["CFTC_TFF"] if not any(r["provider"] == "CFTC" for r in public) else []) +
            (["CBOE_PUT_CALL_ORIGINAL"] if req["schema"] == REQUEST_SCHEMA_V2 and
             not any(r["provider"] == "CBOE" for r in public) else []),
        "consumer_handoff": {"A4": "MARKET_RESEARCH_CONTEXT", "A2_A3": "THESIS_CONTEXT_ONLY",
            "A5": "RESEARCH_CONTEXT_ONLY_NO_PORTFOLIO_EFFECT", "A8": "FORWARD_OBSERVATION_ONLY"},
        "known_overlap": composed["known_overlap"] + [
            "Survey beliefs, futures positions, financial conditions and prices are different measurements",
            "SCE 12-month mean probability cannot be spliced into AAII bullish share",
            "TFF net position is not a one-way market bet; retain market code and participant class"],
        **SAFETY}
    if req["schema"] == REQUEST_SCHEMA_V2:
        from tools.a4_liquidity_analysis import enrich
        enrich(result, enhanced_originals, primary_rows=primary_rows)
        from tools import a4_financing_analysis
        result['financing_conditions']=a4_financing_analysis.analyze(financing_rows,cutoff=cutoff)
        if primary_rows:
            from tools.a4_primary_sources import notices
            result['primary_source_notices'] = notices()
            if any(r['source_id'].startswith('bls:') for r in primary_rows):
                result['primary_source_notices'].append('Source: U.S. Bureau of Labor Statistics; retrieval times are in observation provenance. BLS.gov cannot vouch for the data or analyses derived from these data after the data have been retrieved from BLS.gov.')
            if any(r['source_id'].startswith('ust:') for r in primary_rows):
                result['primary_source_notices'].append('Source: U.S. Department of the Treasury; downloaded current-vintage par-yield data, not original historical releases.')
        release_expires_at = None
        if learning_release is not None:
            from tools import a4_macro_learning as learning
            body, spec = learning_release
            release = clock.decode(body)
            base={'trial','policy'};forward={'forward_inputs','forward_policy'}
            need(type(release) is dict and set(release) in (base,base|forward), "LEARNING_RELEASE_SCHEMA")
            options={}
            if set(release)==base|forward:
                need('forward_policy_sha256' in spec,'FORWARD_POLICY_PIN_REQUIRED')
                originals={sha(value):value for value in supplied.values()}
                options=dict(forward_inputs=release['forward_inputs'],forward_policy=release['forward_policy'],
                    forward_policy_sha256=spec['forward_policy_sha256'],artifact_resolver=originals.__getitem__)
            learning.forecast_release(result, release["trial"], release["policy"], spec["policy_sha256"],**options)
            release_expires_at = release["policy"]["expires_at"]
            result.pop("content_sha256", None)
        from tools.a4_macro_diagnosis import diagnose, recession_watch, review_handoff, composite_review_context
        diagnose(result)
        decision = free.iso_date(session)
        schedule = clock.mcal.get_calendar("NYSE").schedule(
            start_date=decision-timedelta(days=120), end_date=decision+timedelta(days=14))
        current = schedule.loc[:session]
        following = schedule.loc[schedule.index > pd.Timestamp(decision)]
        need(not current.empty and current.index[-1].date() == decision and not following.empty,
             "A4_REVIEW_ENTRY_CALENDAR")
        result["recession_watch"] = recession_watch(result, primary_rows=[*primary_rows,*treasury_3m], cape=cape,
            sessions=current.index.strftime("%Y-%m-%d").tolist())
        result["composite_review_context"] = composite_review_context(result, public_rows=public,
            sessions=current.index.strftime("%Y-%m-%d").tolist())
        result["review_handoff"] = review_handoff(result, expires_at=req["expires_at"],
            entry_close_at=following.market_close.iloc[0].isoformat(), release_expires_at=release_expires_at)
    result["content_sha256"] = context.digest(result)
    return result


def blocked(code, *, cutoff, session):
    result = {"schema": SCHEMA, "status": "DATA_BLOCKED", "market": "US", "session": session,
              "cutoff": cutoff, "blockers": [code], "market_assessment": {
                  "state": None, "risk_score": None}, "network_requests_executed": 0, **SAFETY}
    result["content_sha256"] = context.digest(result)
    return result


def reassessment_snapshot(composed, survey_panel, *, cutoff, expires_at):
    # Use the existing typed candidate-review consumer without Registry writes.
    from tools import candidate_reassessment_bridge as bridge
    rows = bridge.macro_rows_from_context(composed, observed_at=cutoff)
    for r in [*composed["public"], *survey_panel]:
        rows.append(dict(family="POSITIONING" if r["provider"] == "CFTC" else
                        "OPTIONS" if r["provider"] == "CBOE" else "SENTIMENT",
            provider=r["provider"], entity_kind="MARKET", entity_id=r["entity_id"],
            metric=r["metric"], fiscal_period=None, observation_period=r["observation_date"],
            identity={"unit":r["unit"], "dataset":r["dataset"]}, values={"value":r["current_value"]},
            status=r["status"], available_at=r["available_at"], collected_at=r["collected_at"],
            revision_id="market-context-observation", source_sha256=r["source_sha256"], causal_event_id=None))
    # plan_reassessment reconstructs this exact native observation schema.
    # Review-plan authority belongs on the enclosing market report.
    return bridge.snapshot(rows, scope_id="US_MARKET_CONTEXT", cutoff=cutoff, expires_at=expires_at)


def implementation_identity():
    paths = [Path(__file__), Path(context.__file__), Path(free.__file__), Path(risk.__file__),
             Path(clock.__file__), risk.DEFAULT_CONTRACT, CONTRACT_PATH]
    from tools import build_run287_chameleon_macro_inputs as normalizer
    from tools import candidate_reassessment_bridge as bridge
    paths.extend([Path(normalizer.__file__), Path(bridge.__file__)])
    from tools import a4_liquidity_analysis, a4_macro_bridge
    paths.extend([Path(a4_liquidity_analysis.__file__), Path(a4_macro_bridge.__file__),
                  CONTRACT_PATH.with_name("market_analysis_contract_v2.json")])
    from tools import a4_macro_learning, macro_technical_study
    paths.extend([Path(a4_macro_learning.__file__),Path(macro_technical_study.__file__)])
    from tools import a4_primary_sources
    paths.append(Path(a4_primary_sources.__file__))
    from tools import a4_primary_macro_sources
    paths.append(Path(a4_primary_macro_sources.__file__))
    from tools import a4_financing_sources,a4_financing_analysis
    paths.extend([Path(a4_financing_sources.__file__),Path(a4_financing_analysis.__file__)])
    from tools import a4_macro_diagnosis, a4_regime_context, a4_regime_features
    paths.extend(Path(module.__file__) for module in (a4_macro_diagnosis, a4_regime_context, a4_regime_features))
    paths.append(CONTRACT_PATH.with_name('A4_MACRO_CONDITION_DIAGNOSIS_V1.md'))
    paths.append(CONTRACT_PATH.with_name('A4_REGIME_RESEARCH_V1.md'))
    return {p.name: sha(bounded(p, MAX_FILE_BYTES)) for p in paths}


def load_report(request_path, source_root, expected_sha, *, cutoff, session=None):
    """A pinned request and each original are read once, bounded and in-root.

    Failure replaces this invocation's assessment, with no last-good fallback.
    """
    try:
        session = session or current_session(cutoff)
        need(request_path is not None and source_root is not None, "REQUEST_NOT_CONNECTED")
        root = Path(source_root).resolve(strict=True)
        raw = bounded(Path(request_path), 256*1024)
        req = verify_request(raw, expected_sha, cutoff, session)
        supplied = {}
        remaining = MAX_TOTAL_BYTES
        identity = implementation_identity()
        for spec in req["inputs"]:
            relative = safe_path(spec["path"])
            path = root.joinpath(*relative.parts)
            need(path.resolve(strict=True).is_relative_to(root), "INPUT_OUTSIDE_ROOT")
            for parent in [path, *path.parents]:
                if parent == root: break
                need(not parent.is_symlink(), "INPUT_SYMLINK")
            supplied[spec["path"]] = bounded(path, min(input_limit(spec), remaining))
            remaining -= len(supplied[spec["path"]])
        result = analyze(raw, supplied, expected_sha=expected_sha, cutoff=cutoff, session=session)
        need(identity == implementation_identity(), "IMPLEMENTATION_CHANGED")
        result.pop("content_sha256")
        result["implementation"] = identity
        result["content_sha256"] = context.digest(result)
        return result
    except (ValueError, OSError, KeyError, TypeError, OverflowError, RecursionError, csv.Error):
        # Never expose untrusted filenames, original payloads or upstream errors.
        return blocked("MARKET_INPUT_UNAVAILABLE_INVALID_OR_EXPIRED", cutoff=cutoff, session=session)


def render_report(value):
    model = value["market_assessment"]
    lines = ["# Unified Market Analysis", "", f"Status: {value['status']}",
             f"US session: {value['session']}", f"Decision cutoff: {value['cutoff']}", "",
             f"Market risk state: {model.get('state')}", f"Risk score: {model.get('risk_score')}",
             f"Ready risk axes: {model.get('ready_axis_count', 0)}/10", "",
             "Research context only; Source/PIT, portfolio and trading authority remain closed.", "",
             "| Risk axis | Ready | Score |", "| --- | --- | --- |"]
    for a in model.get("axes", []):
        lines.append(f"| {a.get('axis')} | {a.get('axis_ready')} | {a.get('axis_score')} |")
    ctx = value.get("existing_market_context", {})
    lines += ["", "| Source measurement | Observation | Value | Status |", "| --- | --- | --- | --- |"]
    for key, record in ctx.get("macro", {}).items():
        lines.append(f"| {key} | {record['observation_date']} | {record['value']} | {record['status']} |")
    for r in [*ctx.get("public", []), *value.get("household_expectations", [])]:
        lines.append(f"| {r['provider']} / {r['entity_id']} / {r['metric']} | {r['observation_date']} | {r['current_value']} | {r['status']} |")
    if value.get("schema") == "market-analysis-report-v2":
        composite = value.get('composite_review_context')
        if composite:
            lines += ['', '## Composite market review', '',
                'Native risk, macro, options and sentiment retain their separate evidence and missing inputs. No additional risk score is calculated.', '',
                '| Evidence family | Status |', '| --- | --- |']
            for name, family in composite['families'].items():
                lines.append(f"| {name} | {family['status']} |")
            sentiment = composite['families']['sentiment'].get('native') or {}
            options = composite['families']['options']
            lines += ['', 'Native fear/greed state: '+str(sentiment.get('state')),
                'Native greed conditions ready: '+str(sentiment.get('greed_conditions_ready')),
                'Dealer gamma: '+options['gamma_status'], '',
                '| Put/call universe | Observation | Ratio | Mean 5 sessions | Change 5 sessions | Prior-only midrank | Status |',
                '| --- | --- | ---: | ---: | ---: | ---: | --- |']
            for universe, row in options['put_call'].items():
                lines.append(f"| {universe} | {row['observation_date']} | {row['value']} | {row['mean_5_sessions']} | {row['change_5_sessions']} | {row['prior_only_midrank']} | {row['status']} |")
            lines += ['', 'Put/call measures activity; implied-volatility horizons are not a futures curve. Sentiment overlaps price, breadth, options and credit.',
                'Holding, selective reduction, thesis exit and cost-aware replacement require original A3/A5 security evidence.', '']
        lines += ["", "## Funding spreads", "", "| Spread | bp | Observation | Status |", "| --- | ---: | --- | --- |"]
        for key, row in value["funding"]["spreads"].items():
            lines.append(f"| {key} | {row['value']} | {row['observation_date']} | {row['status']} |")
        lines += ["", "## Bank balances", "", "Balance changes do not identify transfers from stocks or MMFs.",
                  "", "| Series | Observation date | Level | Unit | 1 week change | 4 week change | 13 week change | Status |",
                  "| --- | --- | ---: | --- | ---: | ---: | ---: | --- |"]
        for key, row in {**value["bank_credit"]["series"], **value["bank_credit"].get("additional_scoped_series",{})}.items():
            if row is None: lines.append(f"| {key} | | | | | | | MISSING |")
            else:
                changes = [row["changes"].get(str(n), {}).get("value") for n in (1, 4, 13)]
                lines.append(f"| {key} | {row['observation_date']} | {row['value']} | {row['unit']} | {changes[0]} | {changes[1]} | {changes[2]} | {row['status']} |")
        lines += ["", "## Liquidity balances", "", "| Series | Level | Unit | Basis | Observation | Status |",
                  "| --- | ---: | --- | --- | --- | --- |"]
        for key, row in value['liquidity']['series'].items():
            lines.append(f"| {key} | {row['value']} | {row['unit']} | {row['measurement_basis']} | {row['observation_date']} | {row['status']} |")
        extra=value.get('financing_conditions',{})
        if extra:
            lines += ['', '## Treasury auction demand', '', '| Security | Issuance | Auction date | High yield % | BTC | Prior six same-term BTC | Prior six same-issuance BTC | Cohort comparison |',
                '| --- | --- | --- | ---: | ---: | ---: | ---: | --- |']
            for item in extra['treasury_auctions']:
                r=item['latest'];baseline=item['prior_six_same_original_term_btc_mean']
                display=f'{baseline:.2f}' if baseline is not None else 'INSUFFICIENT_EVIDENCE'
                same=item['prior_six_same_issuance_type_btc_mean']
                same_display=f'{same:.2f}' if same is not None else 'INSUFFICIENT_EVIDENCE'
                issuance='Reopening' if r['reopening'] else 'New issue'
                lines.append(f"| {r['security_type']} {r['original_term_years']}y | {issuance} | {r['observation_date']} | {r['high_yield_percent']:.3f} | {r['bid_to_cover']:.2f} | {display} | {same_display} | {item['cohort_comparison']} |")
            lines += ['', 'Peer cohorts preserve original term and report reopening status separately. Auction tail requires a verified when-issued quote.',
                '', '## Bank lending survey', '', 'Survey period: '+str(extra['lending_standards']['survey_period']),
                '', '| Sector | Measure | Net percent | Respondents |', '| --- | --- | ---: | ---: |']
            for r in extra['lending_standards']['series']:
                lines.append(f"| {r['sector']} | {r['measure']} | {r['value']:.2f} | {r['respondents']} |")
            lines += ['', 'Survey respondent groups are distinct from H.8 aggregates; each question retains its own denominator.',
                '', 'CCC/HY licensed comparison: '+extra['credit_fragility']['status'],
                'ICI ETF/MMF data: '+extra['fund_flows']['status'],
                'Term premium: '+extra['term_premium']['status']+'; daily original: '+extra['term_premium']['daily_status'],
                'FINRA leverage: '+extra['leverage']['status']]
            term=extra['term_premium'];latest=term['latest']
            if latest is not None:
                display=lambda key: 'MISSING' if latest.get(key) is None else f'{latest[key]:.3f}'
                lines += ['', '| ACM observation | Frequency | 10y premium (percentage points) | Fitted 10y yield % | Expected short-rate component % |',
                    '| --- | --- | ---: | ---: | ---: |',
                    f"| {latest['observation_date']} | {latest['frequency']} | {display('term_premium_10y_percent')} | {display('fitted_yield_10y_percent')} | {display('expected_short_rate_10y_percent')} |",
                    '', term['caveat']]
        diagnosis=value.get('macro_diagnosis')
        if diagnosis:
            lines += ['', '## Observed macro conditions', '',
                'Current descriptive pressures; future return direction still requires reviewed historical evidence.',
                '', '| Lookback | Family | Observed condition | Coverage |', '| --- | --- | --- | --- |']
            for window,entry in diagnosis['windows'].items():
                for family in entry['families']:
                    lines.append(f"| {window} | {family['family']} | {family['observed_condition']} | {family['status']} |")
            lines += ['']+[family['family']+': '+family['caveat'] for family in diagnosis['windows']['SHORT']['families']]
            lines += ['', '| Series | Window | Change | Unit | Observation |', '| --- | --- | ---: | --- | --- |']
            for family in diagnosis['windows']['SHORT']['families']:
                for measure in family['measures']:
                    dates=', '.join(sorted({r['observation_date'] for r in measure.get('evidence',[])}))
                    lines.append(f"| {measure['series']} | {measure.get('window')} {measure.get('window_unit','')} | {measure.get('change')} | {measure.get('change_unit')} | {dates} |")
            lines += ['', 'Diagnosis only; calibrated forecasts: '+str(diagnosis['return_forecast_calibrated']),
                'Completion blockers: '+', '.join(r['code'] for r in diagnosis['completion_blockers'])]
        lines += ["", "## Horizon outlook", "", "| Sessions | Direction |", "| ---: | --- |"]
        lines += [f"| {r['horizon_sessions']} | {r['direction']} |" for r in value["horizon_outlook"]]
        if review := value.get('review_handoff'):
            lines += ['', '## Market review handoff', '',
                f"Status `{review['status']}`. Expires at {review['expires_at']}.",
                'Candidate '+review['candidate'] if review['candidate'] else 'No current review candidate.',
                '', '| Sessions | Research role | SPY | QQQ |', '| ---: | --- | --- | --- |']
            for row in review['horizons']:
                spy, qqq = (row['benchmarks'][target] for target in ('SPY', 'QQQ'))
                lines.append(f"| {row['horizon_sessions']} | {row['role']} | "
                             f"{spy['direction'] or spy['status']} | {qqq['direction'] or qqq['status']} |")
        if watch := value.get('recession_watch'):
            lines += ['', '## Recession and market-risk observations', '',
                '| Indicator group | Coverage | Open evidence requirements |', '| --- | --- | --- |']
            for name, family in watch['groups'].items():
                blockers = ', '.join(row['blocker'] for row in family['components'].values() if row['blocker'])
                lines.append(f"| {name} | {family['status']} | {blockers} |")
            cape = watch['groups']['valuation_earnings']['components']['cape']['evidence']
            if cape is not None:
                lines += ['', f"Shiller CAPE {cape['value']:.2f} for {cape['observation_month']}.",
                          'Actual capture '+cape['available_at']+'.']
        if value.get('benchmark_outlook'):
            lines += ['', '## Benchmark direction research', '',
                'SPY proxies the S&P 500; QQQ proxies the Nasdaq-100, not the Nasdaq Composite.',
                'Direction is agreement of reviewed return-estimate signs. Macro contribution is relative to the training mean; neither is an up probability.', '',
                '| Target | Sessions | Return direction | Macro contribution | Released estimates |',
                '| --- | ---: | --- | --- | ---: |']
            for row in value['benchmark_outlook']:
                lines.append(f"| {row['target']} | {row['horizon_sessions']} | {row['direction']} | {row['macro_contribution_direction']} | {len(row['evidence'])} |")
            lines += ['', '| Target | Sessions | Feature | OOS hit rate | Training-mean baseline hit rate | Hit-rate improvement | BY q | Independent windows |',
                '| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |']
            for row in value['benchmark_outlook']:
                for evidence in row['evidence']:
                    lines.append(f"| {row['target']} | {row['horizon_sessions']} | {evidence['feature']} | {evidence['oos_direction_accuracy']} | {evidence['baseline_direction_accuracy']} | {evidence['direction_accuracy_improvement']} | {evidence['family_q_value']} | {evidence['nonoverlap_windows']} |")
        if value.get('qe_assessment'):
            qe=value['qe_assessment']
            lines += ['', '## QE research context', '',
                'Status: '+qe['status']+'; official policy: '+qe['policy_state'],
                'QE-start probability: not estimated. Balance growth, reserve increases, QT cessation and rate cuts alone do not verify QE.',
                'Reviewed policy episodes and dated official announcements are required before QE likelihood training.']
            lines += ['', '| Observed driver | Level | Level unit | Change | Change unit | Observation |',
                '| --- | ---: | --- | ---: | --- | --- |']
            for driver in qe['observed_drivers']:
                dates=', '.join(sorted({r['observation_date'] for r in driver['evidence']}))
                lines.append(f"| {driver['series']} | {driver['value']} | {driver['value_unit']} | {driver['change']} | {driver['change_unit']} | {dates} |")
    for notice in value.get('primary_source_notices', []):
        lines.extend(['', notice])
    lines += ["", "Missing optional: " + ", ".join(value.get("missing_optional_sources", [])),
              "Blockers: " + ", ".join(value.get("blockers", model.get("blockers", []))), ""]
    return "\n".join(lines)
