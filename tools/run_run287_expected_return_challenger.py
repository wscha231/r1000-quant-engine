#!/usr/bin/env python3
"""Train a PIT-purged, proposal-only Run287 expected-return challenger.

The real historical path is fail-closed behind canonical U0-v3 acceptance.
This program never writes target books, creates orders, changes cash, mutates an
operating ledger, promotes a challenger, or runs a full rebuild.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import re
import subprocess
import sys
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd
import pandas_market_calendars as mcal
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.preprocessing import StandardScaler


REPO_ROOT = Path(__file__).resolve().parents[1]
# Direct `python tools/...py` starts on tools/, unlike the imported smoke path.
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
SCHEMA_VERSION = "run287-expected-return-challenger-v1"
READY_STATUS = "READY_EXPECTED_RETURN_FORWARD_REVIEW_ONLY"
BLOCKED_STATUS = "BLOCKED_EXPECTED_RETURN_CHALLENGER"
TARGET_KINDS = ("absolute", "benchmark_excess", "sector_neutral")
HORIZONS = (21, 63, 126)
EXPECTED_CONTRACT_SHA256 = (
    "ef61acafc2c42b86d75d85becea816a4bca8e05fbbc392e77fa92b075c728b63"
)
FORBIDDEN_FEATURE_RE = re.compile(
    r"(^|_)(future|forward|label|target|outcome)(_|$)|"
    r"^r_(1m|3m|6m|12m|24m|36m)$|^bench_(r|ret)_",
    re.IGNORECASE,
)
NYSE = mcal.get_calendar("NYSE")
FULL_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
REPOSITORY = "wscha231/r1000-quant-engine"
PRE_FIT_BINDING_SCHEMA = "run287-stock-leader-pre-fit-binding-v1"
PRE_FIT_ISSUER_BINDING_SCHEMA = "run287-stock-leader-pre-fit-binding-v2"
PRE_FIT_PARTITION_BINDING_SCHEMA = "run287-stock-leader-pre-fit-binding-v3"
PRE_FIT_HISTORICAL_SCHEMAS = {PRE_FIT_ISSUER_BINDING_SCHEMA, PRE_FIT_PARTITION_BINDING_SCHEMA}
PRE_FIT_MAX_FILE = 64 * 1024 * 1024
PRE_FIT_MAX_TOTAL = 128 * 1024 * 1024
PRE_FIT_MAX_FEATURE_STORE = 32 * 1024 * 1024
PRE_FIT_MAX_DECODED = 128 * 1024 * 1024
PRE_FIT_MAX_ROWS = 100000
PRE_FIT_ROLES = {"universe", "decisions", "features", "labels", "reader_requests", "experiment"}
PRE_FIT_DATASETS = {"prices": "ds.us.prices.daily", "financial": "ds.us.financials.sec.companyfacts"}
PRE_FIT_TRAINING_REGISTRY = "data_static/research_dataset_registry_v1.json"
PRE_FIT_FINANCIAL_REVIEW_SCHEMA = "run287-reviewed-historical-training-v1"
PRE_FIT_FINANCIAL_GENERATION_SCHEMA = "run287-as-filed-financial-training-v1"
PRE_FIT_LABEL_REPLAY_SCHEMA = "run287-historical-label-replay-v1"
PRE_FIT_MAX_PRICE_PARTITIONS = 16
PRE_FIT_PRICE_ENCODED_BUDGET = 2 * 1024**3
PRE_FIT_PRICE_READ_LIMIT = 32768
PRE_FIT_PRICE_REQUEST_FIELDS = {
    "role", "dataset_id", "data_generation_id", "instrument_ids", "required_start", "required_end",
    "minimum_rows", "required_sessions", "consumer_id", "expected_row_set_sha256",
}
EX_POST_FEATURE_RE = re.compile(r"(^|_)(onset|peak|phase_offset|event_selected|hold_18m)(_|$)", re.I)


def _binding_need(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError("pre_fit_binding:" + reason)


def _binding_stamp(value: Any) -> pd.Timestamp:
    _binding_need(type(value) is str, "clock_required")
    result = pd.Timestamp(value)
    _binding_need(not pd.isna(result) and result.tzinfo is not None, "aware_clock_required")
    return result.tz_convert("UTC")


def _binding_json(raw: bytes):
    def invalid(value):
        raise ValueError("pre_fit_binding:nonfinite_json_constant")
    return json.loads(raw, object_pairs_hook=reject_duplicate_json_keys, parse_constant=invalid)


def _binding_key(row: Mapping[str, Any]) -> tuple[str, str]:
    _binding_need(type(row) is dict, "row_object")
    ticker = row.get("ticker")
    _binding_need(type(ticker) is str and bool(ticker.strip()), "ticker_required")
    return (pd.Timestamp(row["feature_date"]).date().isoformat(),
            ticker.strip().upper().replace(".", "-"))


def _binding_features(row: Mapping[str, Any], names: list[str]) -> str:
    # The V1's optional 21-session timing columns may be absent. Hash that
    # absence explicitly; required 63/126 inputs still pass prepare_frame.
    return canonical_sha256({name: json_clean(row.get(name)) for name in names})


def _pre_fit_price_partitions(prices):
    _binding_need(2 <= len(prices) <= PRE_FIT_MAX_PRICE_PARTITIONS, "price_partition_count")
    ordered = sorted(prices, key=lambda request: request["data_generation_id"])
    by_instrument = {}
    for request in ordered:
        _binding_need(set(request) == PRE_FIT_PRICE_REQUEST_FIELDS, "price_partition_request_fields")
        sessions = request["required_sessions"]
        _binding_need(type(sessions) is list and bool(sessions) and all(
            type(day) is str and re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) for day in sessions
        ) and sessions == sorted(set(sessions)), "price_partition_sessions")
        for instrument in request["instrument_ids"]:
            _binding_need(instrument not in by_instrument, "price_partition_identity_conflict")
            by_instrument[instrument] = request
    _binding_need(len({r["data_generation_id"] for r in ordered}) == len(ordered), "duplicate_price_generation")
    return ordered, by_instrument


def _pre_fit_source_bindings(requests, universe, schema):
    """Bind metadata to the full denominator before either features or labels are used."""
    scoped = schema in PRE_FIT_HISTORICAL_SCHEMAS
    partitioned = schema == PRE_FIT_PARTITION_BINDING_SCHEMA
    price_limit = PRE_FIT_MAX_PRICE_PARTITIONS if partitioned else 1
    # Metadata is already subject to the reference byte cap, including issuers.
    _binding_need(type(requests) is list and
                  1 <= len(requests) <= (min(len(universe), PRE_FIT_MAX_ROWS) + price_limit if scoped else 8),
                  "reader_requests")
    price_instruments = set()
    issuer_instruments = {}
    instrument_owners = {}
    price_owners = {}
    for (feature_date, ticker), member in universe.items():
        ids = member["reader_instrument_ids"]
        issuer = member["issuer_id"]
        price_instruments.add(ids["prices"])
        issuer_instruments.setdefault(issuer, set()).add(ids["financial"])
        if scoped:
            owner = instrument_owners.setdefault(ids["financial"], issuer)
            _binding_need(owner == issuer, "financial_instrument_issuer_conflict")
            owner = (issuer, ticker if partitioned else None)
            price_owner = price_owners.setdefault((feature_date, ids["prices"]), owner)
            _binding_need(price_owner[0] == issuer, "price_instrument_issuer_conflict")
            _binding_need(price_owner[1] == owner[1], "price_partition_ticker_conflict")

    if scoped:
        _binding_need(len(requests) <= len(issuer_instruments) + price_limit, "reader_requests")
    prices = []
    financial = {}
    generations = set()
    for request in requests:
        _binding_need(type(request) is dict, "reader_request_object")
        role = request.get("role")
        _binding_need(role in ("prices", "financial"), "reader_component_roles")
        _binding_need(request.get("dataset_id") == PRE_FIT_DATASETS[role], "reader_role_dataset_identity")
        for name in ("data_generation_id", "expected_row_set_sha256"):
            _binding_need(type(request.get(name)) is str and SHA256_RE.fullmatch(request[name]) is not None,
                          "reader_original_hash")
        ids = request.get("instrument_ids")
        _binding_need(type(ids) is list and bool(ids) and all(type(v) is str and v for v in ids) and
                      len(ids) == len(set(ids)) and type(request.get("required_sessions")) is list and
                      bool(request["required_sessions"]), "reader_identity_sessions")
        instruments = set(ids)
        if role == "prices":
            _binding_need((partitioned or not prices) and (not scoped or "issuer_id" not in request),
                          "reader_component_roles")
            prices.append(request)
            if not partitioned:
                _binding_need(price_instruments <= instruments, "reader_denominator_identity")
        elif scoped:
            issuer = request.get("issuer_id")
            _binding_need(type(issuer) is str and issuer in issuer_instruments and issuer not in financial,
                          "financial_issuer_request")
            _binding_need(instruments == issuer_instruments[issuer], "reader_denominator_identity")
            generation = request["data_generation_id"]
            _binding_need(generation not in generations, "duplicate_financial_generation")
            generations.add(generation)
            financial[issuer] = (request["expected_row_set_sha256"], generation)
        else:
            _binding_need(not financial, "reader_component_roles")
            _binding_need(all(members <= instruments for members in issuer_instruments.values()),
                          "reader_denominator_identity")
            financial = dict.fromkeys(issuer_instruments, (request["expected_row_set_sha256"], None))
    _binding_need(bool(prices) and financial.keys() == issuer_instruments.keys(),
                  "financial_and_price_origins_required")
    _binding_need(not generations.intersection(r["data_generation_id"] for r in prices),
                  "financial_price_generation_alias")
    if partitioned:
        ordered, by_instrument = _pre_fit_price_partitions(prices)
        _binding_need(by_instrument.keys() == price_instruments, "price_partition_full_denominator")
        sessions = {r["data_generation_id"]: set(r["required_sessions"]) for r in ordered}
        joined = {}
        for key, member in universe.items():
            price = by_instrument[member["reader_instrument_ids"]["prices"]]
            generation = price["data_generation_id"]
            _binding_need(key[0] in sessions[generation], "price_partition_feature_session")
            rows_hash, financial_generation = financial[member["issuer_id"]]
            joined[key] = ({"prices": price["expected_row_set_sha256"], "financial": rows_hash},
                           financial_generation, generation)
        return joined
    return {issuer: ({"prices": prices[0]["expected_row_set_sha256"], "financial": rows_hash}, generation)
            for issuer, (rows_hash, generation) in financial.items()}


def _matches_pre_fit_sources(row, expected):
    hashes, generation, *partition = expected
    return (row.get("source_row_sets") == hashes and
            (generation is None or row.get("financial_generation_id") == generation) and
            (not partition or row.get("price_generation_id") == partition[0]))


def validate_pre_fit_binding(frame: pd.DataFrame, binding: Mapping[str, Any],
                             contract: Mapping[str, Any], *, feature_store_sha256: str,
                             artifact_resolver) -> dict[str, Any]:
    """Offline input integrity, NOT Source authentication or training permission.

    Keep the full as-of denominator, including unselected/blocked/UNKNOWN rows.
    No report timestamp or retrospective winner/event cohort can replace it.
    Actual training additionally replays the existing public Reader in training
    mode and then the unchanged live canonical U0 and V1 model gates.
    """
    validate_contract(contract)  # Immutable V1 bytes/digest and feature roles.
    fields = {"schema", "decision_time", "feature_store_sha256", "contract_sha256", "code_sha", "refs"}
    _binding_need(type(binding) is dict and set(binding) == fields and
                  binding["schema"] in PRE_FIT_HISTORICAL_SCHEMAS | {PRE_FIT_BINDING_SCHEMA}, "schema")
    partitioned = binding["schema"] == PRE_FIT_PARTITION_BINDING_SCHEMA
    _binding_need(binding["feature_store_sha256"] == feature_store_sha256 and
                  SHA256_RE.fullmatch(feature_store_sha256) is not None, "feature_store_hash")
    _binding_need(binding["contract_sha256"] == EXPECTED_CONTRACT_SHA256 and
                  FULL_SHA_RE.fullmatch(binding["code_sha"]) is not None, "code_contract_identity")
    decision = _binding_stamp(binding["decision_time"])
    _binding_need(decision <= pd.Timestamp.now(tz="UTC"), "future_decision")
    _binding_need(type(binding["refs"]) is dict and set(binding["refs"]) == PRE_FIT_ROLES, "reference_roles")
    values, charged, reference_hashes = {}, 0, {}
    for role, ref in binding["refs"].items():
        _binding_need(type(ref) is dict and set(ref) == {"path", "bytes", "sha256"}, "reference_fields")
        _binding_need(type(ref["bytes"]) is int and 0 < ref["bytes"] <= PRE_FIT_MAX_FILE and
                      type(ref["sha256"]) is str and SHA256_RE.fullmatch(ref["sha256"]) is not None,
                      "reference_budget_or_hash")
        raw = artifact_resolver(ref)
        _binding_need(type(raw) is bytes, "reference_bytes:" + role)
        charged += len(raw)
        _binding_need(type(raw) is bytes and len(raw) == ref["bytes"] and
                      charged <= PRE_FIT_MAX_TOTAL and
                      hashlib.sha256(raw).hexdigest() == ref["sha256"], "reference_bytes:" + role)
        values[role] = _binding_json(raw)
        _binding_need(type(values[role]) is dict, "reference_object:" + role)
        reference_hashes[role] = ref["sha256"]
    features = sorted({name for names in contract["features"].values() for name in names})
    _binding_need(not any(FORBIDDEN_FEATURE_RE.search(name) or EX_POST_FEATURE_RE.search(name)
                          for name in features), "ex_post_feature")
    dates = pd.to_datetime(frame["feature_date"], errors="coerce")
    _binding_need(not dates.isna().any(), "feature_date")
    completed = _v2_h1_last_completed_nyse_session(decision)
    asof_frame = frame.loc[dates.dt.normalize() <= completed].copy()
    prepared = prepare_frame(asof_frame, contract)  # Original rules; retain unlabelled latest rows.
    records = {_binding_key(row): row for row in asof_frame.to_dict("records")}
    for spec in contract["horizons"].values():
        if spec["score_weight"] == 0:
            for row in records.values():
                for name in ("stock_return", "benchmark_return", "stock_label_end", "benchmark_label_end"):
                    row.setdefault(spec[name], None)
    _binding_need(len(records) == len(asof_frame) and bool(records), "frame_identity")
    _binding_need(any(key[0] == completed.date().isoformat() for key in records), "latest_prediction_rows_missing")
    def rows_by_key(role):
        rows = values[role].get("rows")
        _binding_need(type(rows) is list, "rows:" + role)
        result = {_binding_key(row): row for row in rows}
        _binding_need(len(result) == len(rows) and set(result) == set(records), "full_denominator:" + role)
        return result
    universe, actions, clocks = (rows_by_key(role) for role in ("universe", "decisions", "features"))
    statuses = {"SELECTED", "UNSELECTED", "BLOCKED", "UNKNOWN"}
    actions_allowed = {"ENTRY", "ADD", "HOLD", "TRIM", "EXIT", "NO_ENTRY", "UNSELECTED", "BLOCKED", "UNKNOWN"}
    counts = {status: 0 for status in sorted(statuses)}
    completed_cache = {}
    for key, row in records.items():
        member, action, clock = universe[key], actions[key], clocks[key]
        _binding_need(member.get("selection_status") in statuses and
                      type(member.get("issuer_id")) is str and bool(member["issuer_id"]) and
                      type(member.get("reader_instrument_ids")) is dict and
                      set(member["reader_instrument_ids"]) == {"prices", "financial"} and
                      all(type(value) is str and bool(value) for value in member["reader_instrument_ids"].values()),
                      "universe_identity")
        counts[member["selection_status"]] += 1
        _binding_need(action.get("selection_status") == member["selection_status"] and
                      action.get("action") in actions_allowed and
                      type(action.get("original_decision_sha256")) is str and
                      SHA256_RE.fullmatch(action["original_decision_sha256"]) is not None, "decision_original")
        if action["action"] == "EXIT":
            _binding_need(action.get("exit_reason") in {"THESIS", "RISK", "REPLACEMENT", "LIFECYCLE"}, "exit_taxonomy")
        original_cutoff = _binding_stamp(clock.get("decision_at"))
        if original_cutoff not in completed_cache:
            completed_cache[original_cutoff] = _v2_h1_last_completed_nyse_session(original_cutoff)
        _binding_need(_binding_stamp(clock.get("available_at")) <= original_cutoff <= decision and
                      completed_cache[original_cutoff] == pd.Timestamp(key[0]),
                      "feature_availability")
        _binding_need(clock.get("feature_sha256") == _binding_features(row, features), "feature_row_hash")
    requests = values["reader_requests"].get("requests")
    sources = _pre_fit_source_bindings(requests, universe, binding["schema"])
    def expected_source(key):
        return sources[key if partitioned else universe[key]["issuer_id"]]

    for key, clock in clocks.items():
        _binding_need(_matches_pre_fit_sources(clock, expected_source(key)), "feature_source_join")
    label_rows = values["labels"].get("rows")
    _binding_need(type(label_rows) is list, "label_rows")
    labels = {(_binding_key(row), row.get("horizon")): row for row in label_rows}
    _binding_need(len(labels) == len(label_rows) and set(labels) ==
                  {(key, horizon) for key in records for horizon in HORIZONS}, "label_denominator")
    mature = {h: [] for h in HORIZONS}
    label_statuses, training_examples, labels_to_replay = [], [], []
    decision_day = completed
    embargo = nyse_embargo_cutoffs([decision_day], contract["purge_and_windows"]["embargo_nyse_sessions"])[decision_day]
    label_closes = {}
    for (key, horizon), label in labels.items():
        row, spec = records[key], contract["horizons"][str(horizon)]
        _binding_need(label.get("benchmark_identity") == contract["data_policy"]["canonical_benchmark"] and
                      label.get("benchmark_source") == contract["data_policy"]["canonical_benchmark_source"] and
                      _matches_pre_fit_sources(label, expected_source(key)), "label_provider_or_source_join")
        required = ("stock_return", "benchmark_return", "stock_label_end", "benchmark_label_end")
        original = {name: json_clean(row[spec[name]]) for name in required}
        _binding_need(all(json_clean(label.get(name)) == original[name] for name in required), "label_original")
        if all(value is not None for value in original.values()):
            available = _binding_stamp(label.get("available_at"))
            end = pd.Timestamp(original["stock_label_end"]).normalize()
            if end not in label_closes:
                schedule = NYSE.schedule(start_date=end, end_date=end)
                _binding_need(not schedule.empty,"label_end_session")
                label_closes[end] = pd.Timestamp(schedule.iloc[0]["market_close"])
            _binding_need(label_closes[end] <= available,
                          "label_availability")
            status = "MATURE" if available < decision else "IMMATURE"
            if status == "MATURE" and binding["schema"] in PRE_FIT_HISTORICAL_SCHEMAS:
                labels_to_replay.append(dict(
                    feature_date=key[0], ticker=key[1], horizon=horizon,
                    security_id=universe[key]["reader_instrument_ids"]["prices"],
                    **original, available_at=available.isoformat()))
                if partitioned:
                    labels_to_replay[-1]["price_generation_id"] = label["price_generation_id"]
        else:
            _binding_need(label.get("available_at") is None, "unknown_label_not_mature")
            status = "UNKNOWN"
        label_statuses.append(dict(feature_date=key[0],ticker=key[1],horizon=horizon,
                                   status=status,training_eligible=False,
                                   available_at=label.get("available_at")))
    # Sector-neutral targets consume peers' returns. Preserve each original
    # clock above, but use the complete date/horizon's latest clock for training
    # just as V1 already does for the exact outcome-session maturity.
    cohort_clocks = {}
    for item in label_statuses:
        if item["available_at"] is not None:
            group = (item["feature_date"], item["horizon"])
            available = _binding_stamp(item["available_at"])
            cohort_clocks[group] = max(cohort_clocks.get(group, available), available)
    for item in label_statuses:
        key, horizon = (item["feature_date"], item["ticker"]), item["horizon"]
        available = cohort_clocks.get((key[0], horizon))
        item["training_available_at"] = available.isoformat() if available is not None else None
        eligible = (item["status"] == "MATURE" and available.tz_localize(None) < decision_day
                    and embargo is not None and pd.Timestamp(key[0]) <= embargo)
        item["training_eligible"] = eligible
        if eligible:
            mature[horizon].append(key[0])
            spec, row = contract["horizons"][str(horizon)], records[key]
            training_examples.append(dict(feature_date=key[0],ticker=key[1],horizon=horizon,
                feature_sha256=clocks[key]["feature_sha256"],
                **{name: json_clean(row[spec[name]]) for name in
                   ("stock_return", "benchmark_return", "stock_label_end", "benchmark_label_end")},
                available_at=item["available_at"], training_available_at=item["training_available_at"]))
    for horizon in (63, 126):
        _binding_need(len(mature[horizon]) >= contract["model"]["minimum_training_rows"] and
                      len(set(mature[horizon])) >= contract["model"]["minimum_training_decision_dates"],
                      "insufficient_mature_training_cohort")
    recent_start = decision_day - pd.DateOffset(months=contract["model"]["recent_history_months"])
    date_floor = recent_start.date().isoformat()
    recent_mature = {h: [date for date in dates if date >= date_floor] for h, dates in mature.items()}
    recent_cohort = {
        str(h): {"rows": len(dates), "decision_dates": len(set(dates))}
        for h, dates in recent_mature.items()
    }
    minimum_rows = contract["model"]["minimum_training_rows"]
    minimum_dates = contract["model"]["minimum_training_decision_dates"]
    recent_blockers = [str(h) for h in (63, 126)
                       if recent_cohort[str(h)]["rows"] < minimum_rows
                       or recent_cohort[str(h)]["decision_dates"] < minimum_dates]
    experiment = values["experiment"]
    _binding_need(type(experiment.get("candidate_id")) is str and bool(experiment["candidate_id"]) and
                  all(type(experiment.get(name)) is str and SHA256_RE.fullmatch(experiment[name]) is not None
                      for name in ("experiment_ledger_sha256", "do_not_repeat_sha256")), "experiment_original_refs")
    latest_feature_date = max(key[0] for key in records)
    financial_rows, partition_features = {}, {}
    if binding["schema"] in PRE_FIT_HISTORICAL_SCHEMAS:
        for key in sorted(records):
            member, stamp = universe[key], clocks[key]
            financial_rows.setdefault(member["issuer_id"], []).append({
                "feature_date": key[0], "ticker": key[1],
                "security_id": member["reader_instrument_ids"]["prices"],
                "financial_instrument_id": member["reader_instrument_ids"]["financial"],
                "decision_at": stamp["decision_at"], "feature_available_at": stamp["available_at"],
                "feature_sha256": stamp["feature_sha256"],
            })
            if partitioned:
                partition_features.setdefault(stamp["price_generation_id"], []).append(
                    {"security_id": member["reader_instrument_ids"]["prices"], "session": key[0],
                     "ticker": key[1], "selection_status": member["selection_status"],
                     "action": actions[key]["action"],
                     "available_at": stamp["available_at"], "decision_at": stamp["decision_at"]})
    training_input = {k: v for k, v in binding.items() if k != "code_sha"}
    partition_metadata = {}
    if partitioned:
        prices, _ = _pre_fit_price_partitions([r for r in requests if r["role"] == "prices"])
        partition_metadata = {"price_partitions_sha256": canonical_sha256(prices),
                              "price_partition_features": partition_features}
        # Retain the exact reference bytes in binding_sha256 and reference_sha256.
        # Release identity depends on request content, not serialization order.
        normalized_requests = sorted(requests, key=lambda r: (r["role"], r["data_generation_id"]))
        training_input["refs"] = dict(training_input["refs"], reader_requests={
            "canonical_sha256": canonical_sha256(normalized_requests)})
    return {"schema": binding["schema"], "status": "PRE_FIT_METADATA_BOUND_NOT_TRAINING_ADMISSION",
            "binding_sha256": canonical_sha256(binding), "decision_time": binding["decision_time"],
            # The registry commit cannot be an input to the approval it contains.
            # The exact execution SHA is still verified by load_pre_fit_binding.
            "training_input_sha256": canonical_sha256(training_input),
            "denominator_rows": len(asof_frame), "outside_decision_prefix_rows": len(frame)-len(asof_frame),
            "selection_counts": counts, "prepared_rows": len(prepared), "labels":label_statuses,
            "training_cohort_sha256":canonical_sha256(sorted(training_examples,key=lambda r:(r["feature_date"],r["ticker"],r["horizon"]))),
            "prediction_keys":[list(key) for key in sorted(records) if key[0]==latest_feature_date],
            "completed_decision_session":completed.date().isoformat(),
            "training_label_cutoff_exclusive": completed.isoformat(),
            "mature_rows": {str(h): len(mature[h]) for h in HORIZONS},
            "recent_mature_cohort": {"start_inclusive": date_floor, "by_horizon": recent_cohort,
                                     "horizons_below_minimum": recent_blockers},
            "reference_sha256": reference_hashes, "reader_requests": requests,
            "financial_feature_rows_sha256": {
                issuer: canonical_sha256(rows) for issuer, rows in financial_rows.items()},
            "label_replay_rows_sha256": canonical_sha256(sorted(
                labels_to_replay, key=lambda r: (r["feature_date"], r["ticker"], r["horizon"]))),
            "source_authentication": "NOT_REPLAYED", "source_admission_granted": False,
            "selection_source_authentication": "HASH_REFERENCES_NOT_REPLAYED",
            "local_bounds": {"per_reference_bytes": PRE_FIT_MAX_FILE,
                             "reference_total_bytes": PRE_FIT_MAX_TOTAL,
                             "feature_encoded_bytes": PRE_FIT_MAX_FEATURE_STORE,
                             "feature_projected_decoded_bytes": PRE_FIT_MAX_DECODED,
                             "feature_max_rows": PRE_FIT_MAX_ROWS},
            "universe_completeness_certified": False,
            "model_fit": False, "learning_eligible": False, "long_hold_252_audit_only": True,
            **partition_metadata}


def _binding_local_file(root: Path, relative: str, limit: int) -> Path:
    _binding_need(type(relative) is str and relative and "\\" not in relative and ":" not in relative,
                  "local_reference_path")
    parts = Path(relative)
    _binding_need(not parts.is_absolute() and all(p not in {".", ".."} for p in parts.parts), "local_reference_path")
    path = root / parts
    _binding_need(not any(p.is_symlink() for p in (path, *path.parents)) and
                  path.resolve(strict=True).is_relative_to(root.resolve(strict=True)) and
                  path.is_file() and 0 < path.stat().st_size <= limit, "local_reference_bounds")
    return path


def validate_pre_fit_feature_path(feature):
    _binding_need(feature.is_file() and not any(p.is_symlink() for p in (feature, *feature.parents)) and
                  0 < feature.stat().st_size <= PRE_FIT_MAX_FEATURE_STORE, "feature_store_bounds")


def read_pre_fit_feature_store(feature, contract, expected_sha256, *, diagnostics_only=False):
    """Verify and project the same bounded Parquet bytes used in pre-fit."""
    validate_pre_fit_feature_path(feature)
    # Compressed length does not bound decoded allocation. Inspect the existing
    # Parquet footer and project only the immutable V1 inputs before reading.
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    with feature.open("rb") as stream:
        feature_raw = stream.read(PRE_FIT_MAX_FEATURE_STORE + 1)
    _binding_need(0 < len(feature_raw) <= PRE_FIT_MAX_FEATURE_STORE and
                  hashlib.sha256(feature_raw).hexdigest() == expected_sha256,
                  "feature_store_hash")
    # Decode exactly the bounded buffer whose hash was checked, not a second
    # mutable pathname read after the footer/row verification.
    parquet = pq.ParquetFile(io.BytesIO(feature_raw))
    try:
        schema, meta = parquet.schema_arrow, parquet.metadata
        # Top-level indices match physical Parquet columns only for a flat
        # schema, including columns we do not project. Never charge a sibling
        # struct leaf in place of the selected string/feature column.
        for field in schema:
            kind = field.type.value_type if pa.types.is_dictionary(field.type) else field.type
            _binding_need(not pa.types.is_nested(kind) and not isinstance(kind, pa.BaseExtensionType),
                          "nested_feature_store_schema")
        economic = {name for names in contract["features"].values() for name in names}
        economic.update(spec[key] for spec in contract["horizons"].values()
                        for key in ("stock_return", "benchmark_return"))
        wanted = set(required_columns(contract)) | economic | {
            spec[key] for spec in contract["horizons"].values()
            for key in ("stock_label_end", "benchmark_label_end")}
        duration_columns = []
        columns = sorted(wanted & set(schema.names))
        text_columns = []
        for name in columns:
            kind = schema.field(name).type
            if pa.types.is_dictionary(kind):
                kind = kind.value_type
            if pa.types.is_string(kind) or pa.types.is_large_string(kind):
                text_columns.append(name)
            elif diagnostics_only and name in economic and pa.types.is_duration(kind):
                duration_columns.append(name)
            else:
                _binding_need(pa.types.is_null(kind) or pa.types.is_boolean(kind) or
                    pa.types.is_integer(kind) or pa.types.is_floating(kind) or
                    pa.types.is_date(kind) or pa.types.is_timestamp(kind), "unsupported_feature_store_type")
        projected = {schema.names.index(name) for name in columns}
        uncompressed = sum(meta.row_group(r).column(c).total_uncompressed_size
            for r in range(meta.num_row_groups) for c in projected)
        strings = sum(str(schema.field(name).type) in {"string", "large_string"} for name in columns)
        _binding_need(0 < meta.num_rows <= PRE_FIT_MAX_ROWS and len(columns) <= 128 and
            uncompressed + meta.num_rows * (len(columns)*16 + strings*64) <= PRE_FIT_MAX_DECODED,
            "decoded_feature_store_budget")
        # Dictionary/RLE page sizes do not bound expanded repeated strings.
        # Keep them encoded while checking exact value lengths and the maximum
        # row expansion; do not expand into pandas objects first.
        parquet.close()
        parquet = pq.ParquetFile(io.BytesIO(feature_raw), read_dictionary=text_columns)
        table = parquet.read(columns=columns)
        _binding_need(table.nbytes <= PRE_FIT_MAX_DECODED, "decoded_feature_store_budget")
        expanded = meta.num_rows * (len(columns) - len(text_columns)) * 16
        for name in text_columns:
            longest = 0
            for chunk in table.column(name).chunks:
                _binding_need(pa.types.is_dictionary(chunk.type), "dictionary_feature_store_required")
                length = pc.max(pc.binary_length(chunk.dictionary)).as_py() or 0
                _binding_need(length <= 256, "feature_store_text_value_budget")
                longest = max(longest, length)
            expanded += meta.num_rows * (longest + 64)
        _binding_need(table.nbytes + expanded <= PRE_FIT_MAX_DECODED, "expanded_feature_store_budget")
        # Preserve the original column and its row count without converting a
        # duration to numeric returns. The strict training reader rejects it above.
        for name in duration_columns:
            table = table.set_column(table.schema.get_field_index(name), name, pa.nulls(table.num_rows))
        frame = table.to_pandas()
    finally:
        parquet.close()
    return frame, hashlib.sha256(feature_raw).hexdigest()


def load_pre_fit_binding(args: argparse.Namespace, contract: Mapping[str, Any]):
    """Only explicit local inputs; validate limits/hashes before decoding."""
    path = repo_path(args.input_binding)
    expected = getattr(args, "expected_input_binding_sha256", None)
    _binding_need(type(expected) is str and SHA256_RE.fullmatch(expected) is not None, "expected_binding_hash_required")
    _binding_need(path.is_file() and not any(p.is_symlink() for p in (path, *path.parents)) and
                  0 < path.stat().st_size <= PRE_FIT_MAX_FILE, "binding_file_bounds")
    raw = path.read_bytes()
    _binding_need(hashlib.sha256(raw).hexdigest() == expected, "binding_hash")
    binding = _binding_json(raw)
    diagnostic_hash = getattr(args, "expected_feature_store_sha256", None)
    if diagnostic_hash is not None:
        _binding_need(binding.get("feature_store_sha256") == diagnostic_hash, "diagnostic_binding_feature_store_mismatch")
    root = repo_path(getattr(args, "input_binding_root", None) or path.parent)
    _binding_need(root.is_dir() and not root.is_symlink(), "binding_root")
    feature = repo_path(args.feature_store)
    validate_pre_fit_feature_path(feature)
    # Check every declared path/budget before reading any referenced body.
    _binding_need(type(binding.get("refs")) is dict and set(binding["refs"]) == PRE_FIT_ROLES, "reference_roles")
    _binding_need(all(type(ref) is dict and type(ref.get("bytes")) is int and
                      0 < ref["bytes"] <= PRE_FIT_MAX_FILE for ref in binding["refs"].values()) and
                  sum(ref["bytes"] for ref in binding["refs"].values()) <= PRE_FIT_MAX_TOTAL, "reference_total_budget")
    paths = {role: _binding_local_file(root, ref["path"], PRE_FIT_MAX_FILE)
             for role, ref in binding["refs"].items()}
    cache = {}
    for role, local in paths.items():
        with local.open("rb") as stream:
            raw = stream.read(PRE_FIT_MAX_FILE + 1)
        _binding_need(len(raw) == binding["refs"][role]["bytes"], "reference_bytes:" + role)
        cache[role] = raw
    resolver = lambda ref: cache[next(role for role, value in binding["refs"].items() if value == ref)]
    frame, feature_sha256 = read_pre_fit_feature_store(feature, contract,
                                                       binding["feature_store_sha256"])
    result = validate_pre_fit_binding(frame, binding, contract,
        feature_store_sha256=feature_sha256, artifact_resolver=resolver)
    _binding_need(binding["code_sha"] == git_head() and
                  Path(__file__).read_bytes() == git_blob_bytes(binding["code_sha"],
                      "tools/run_run287_expected_return_challenger.py"), "consumer_code_identity")
    completed = pd.Timestamp(result["completed_decision_session"])
    prefix = frame.loc[pd.to_datetime(frame["feature_date"]).dt.normalize() <= completed].copy()
    keys = [_binding_key(row) for row in prefix.to_dict("records")]
    immature = {}
    for label in result["labels"]:
        if label["status"] == "IMMATURE":
            immature.setdefault(label["horizon"], set()).add((label["feature_date"],label["ticker"]))
    for horizon, members in immature.items():
        mask = np.fromiter((key in members for key in keys), dtype=bool, count=len(keys))
        spec = contract["horizons"][str(horizon)]
        for name in ("stock_return", "benchmark_return", "stock_label_end", "benchmark_label_end"):
            prefix.loc[mask,spec[name]] = pd.NaT if name.endswith("label_end") else np.nan
    return prefix, result


def apply_pre_fit_label_clocks(prepared: pd.DataFrame, readiness: Mapping[str, Any]) -> None:
    """Preserve actual availability at EVERY historical V1 decision, in place."""
    keys = [_binding_key(row) for row in prepared.to_dict("records")]
    clocks = {}
    for label in readiness["labels"]:
        value = (_binding_stamp(label["training_available_at"]).tz_localize(None)
                 if label["status"] in {"MATURE", "IMMATURE"} else pd.NaT)
        clocks.setdefault(label["horizon"], {})[(label["feature_date"],label["ticker"])] = value
    for horizon, updates in clocks.items():
        mask = np.fromiter((key in updates for key in keys), dtype=bool, count=len(keys))
        if mask.any():
            prepared.loc[mask,f"label_available_at_{horizon}d"] = [updates[key] for key in keys if key in updates]


def replay_pre_fit_price_source(request: Mapping[str, Any], *, decision_time: str,
                                root: str | Path, verify_labels=None, partition_transport=None) -> dict:
    """Reuse the public Reader's actual training admission; never trust a DTO flag.

    No restore, new generation, provider or collector. Research-only financial
    LITE receipts cannot satisfy this call. Source/feature/model/economic scope
    remains distinct even after genuine qualified byte replay succeeds.
    """
    from tools import research_data_access as access
    from tools.macro_research_checkpoint import LocalTransport
    root = Path(root)
    _binding_need(root.is_dir() and not any(p.is_symlink() for p in (root, *root.parents)), "reader_root")
    _binding_need(set(request) == PRE_FIT_PRICE_REQUEST_FIELDS and request["role"] == "prices" and
                  request["dataset_id"] == PRE_FIT_DATASETS["prices"], "reader_role_dataset_identity")
    reader = access.ResearchDataReader(
        LocalTransport(root) if partition_transport is None else partition_transport)
    result = reader.read(request["dataset_id"], request["data_generation_id"],
            decision_time=decision_time, purpose="training",
            instrument_ids=request["instrument_ids"], required_start=request["required_start"],
            required_end=request["required_end"], minimum_rows=request["minimum_rows"],
            required_sessions=request["required_sessions"], consumer_id=request["consumer_id"], restore_to=None)
    receipt = result.receipt
    _binding_need(receipt["data_generation_id"] == receipt["manifest_sha256"] == request["data_generation_id"] and
                      receipt["row_set_sha256"] == request["expected_row_set_sha256"] and
                      list(receipt["instrument_ids"]) == sorted(request["instrument_ids"]) and
                      receipt["purpose"] == "training" and receipt["classification"] == "REAL_SOURCE" and
                      receipt["pit_status"] == "VERIFIED" and receipt["requested_session_coverage_verified"] is True and
                      receipt["required_sessions_sha256"] == access.digest(access.encoded(request["required_sessions"])),
                      "training_reader_original_join")
    if partition_transport is not None:
        _binding_need(_v2_h1_observed_at() <= _binding_stamp(receipt["source_expires_at"]),
                      "price_partition_source_expired")
    if verify_labels is not None:
        manifest = _binding_json(access.read_object(
            reader.transport, f"{access.PREFIX_V1}/generations/{receipt['data_generation_id']}",
            receipt["data_generation_id"], 1024 * 1024))
        selected_ids = set(request["instrument_ids"])
        _binding_need(all(item["instrument"]["adjustment_basis"] == "TOTAL_RETURN"
            for dataset in manifest["datasets"] for item in dataset["files"]
            if item["instrument"]["instrument_id"] in selected_ids), "historical_label_stock_price_basis")
        verify_labels(result.rows)
    summary = dict(role=request["role"], generation=receipt["data_generation_id"],
            row_set_sha256=receipt["row_set_sha256"], receipt_sha256=hashlib.sha256(result.receipt_bytes).hexdigest(),
            consumer_id=receipt["consumer_id"], scope="PUBLIC_READER_TRAINING_BYTES_ONLY")
    if partition_transport is not None:
        summary.update(request_sha256=canonical_sha256(request), rows=receipt["rows"],
                       raw_source_sha256=list(receipt["raw_source_sha256"]),
                       source_receipt_sha256=receipt["source_receipt_sha256"],
                       source_expires_at=receipt["source_expires_at"])
    return summary


def _pre_fit_partition_transport(root):
    from tools.macro_research_checkpoint import LocalTransport, MAX_OBJECT, relative, safe_path
    from tools.research_data_access import check

    class BoundedTransport(LocalTransport):
        """Count actual physical reads, including manifests and pinned Lake metadata."""
        bytes_read = 0
        read_calls = 0

        def read(self, path):
            check(self.read_calls < PRE_FIT_PRICE_READ_LIMIT, "price_cohort_read_budget")
            self.read_calls += 1
            selected = safe_path(self.root / relative(path))
            limit = min(MAX_OBJECT, PRE_FIT_PRICE_ENCODED_BUDGET - self.bytes_read)
            check(selected.is_file(), "price_partition_archive_object_missing")
            size = selected.stat().st_size
            check(0 < size <= limit, "price_cohort_encoded_budget")
            with selected.open("rb") as stream:
                raw = stream.read(min(size + 1, limit))
                check(len(raw) == os.fstat(stream.fileno()).st_size == size, "price_partition_archive_size")
            self.bytes_read += len(raw)
            return raw

    root = Path(root)
    _binding_need(root.is_dir() and not any(p.is_symlink() for p in (root, *root.parents)), "reader_root")
    return BoundedTransport(root)


def _pre_fit_training_review(readiness, prices, financial, read_object):
    """Resolve an exact, independently approved binding from the protected branch."""
    registry_head = git_default_branch_sha()
    registry = _binding_json(git_blob_bytes(registry_head, PRE_FIT_TRAINING_REGISTRY))
    _binding_need(registry["schema"] == "research-dataset-registry-v1" and
                  registry["mode"] == "RESEARCH_ONLY" and registry["eligible_for_selector"] is False,
                  "historical_training_registry")
    binding = readiness["training_input_sha256"]
    entries = registry.get("reviewed_run287_training_releases", [])
    _binding_need(type(entries) is list and len(entries) <= 1024 and all(
        type(entry) is dict and set(entry) == {"schema", "training_input_sha256", "review_sha256"} and
        entry["schema"] == PRE_FIT_FINANCIAL_REVIEW_SCHEMA and
        all(type(entry[k]) is str and SHA256_RE.fullmatch(entry[k]) is not None
            for k in ("training_input_sha256", "review_sha256")) for entry in entries),
        "historical_training_registry_entries")
    _binding_need(len({entry["training_input_sha256"] for entry in entries}) == len(entries),
                  "historical_training_duplicate_registry_binding")
    approved = [entry for entry in entries if entry["training_input_sha256"] == binding]
    _binding_need(len(approved) == 1, "HISTORICAL_FINANCIAL_TRAINING_RELEASE_MISSING")
    _binding_need(git_head() == registry_head, "historical_training_exact_default_branch_required")
    pin = approved[0]["review_sha256"]
    review = _binding_json(read_object("objects", pin))
    partitioned = readiness["schema"] == PRE_FIT_PARTITION_BINDING_SCHEMA
    scope_key = "price_partitions_sha256" if partitioned else "price_generation_id"
    price_scope = canonical_sha256(prices) if partitioned else prices[0]["data_generation_id"]
    if partitioned:
        _binding_need(readiness[scope_key] == price_scope, "price_partition_binding_hash")
    _binding_need(review["schema"] == PRE_FIT_FINANCIAL_REVIEW_SCHEMA and
                  review["training_input_sha256"] == binding and review["purpose"] == "training" and
                  review["runner_sha256"] == git_blob_sha256(registry_head,
                      "tools/run_run287_expected_return_challenger.py") and
                  review["classification"] == "REAL_SOURCE" and review["benchmark_source"] == "YF:SPY" and
                  review[scope_key] == price_scope and review["financial_generations"] ==
                  {r["issuer_id"]: r["data_generation_id"] for r in financial}, "historical_training_review")
    decision = _binding_stamp(readiness["decision_time"])
    observed = _v2_h1_observed_at()
    _binding_need(_binding_stamp(review["reviewed_at"]) <= decision <= observed <
                  _binding_stamp(review["expires_at"]), "historical_training_review_clock")
    rights = _binding_json(read_object("objects", review["training_rights_sha256"]))
    _binding_need(rights["schema"] == "run287-historical-training-rights-v1" and
                  rights["purpose"] == "training" and rights["training_input_sha256"] == binding and
                  rights[scope_key] == price_scope and rights["benchmark_source"] == "YF:SPY" and
                  rights["financial_generations"] == review["financial_generations"] and
                  _binding_stamp(rights["valid_from"]) <= decision <= observed <
                  _binding_stamp(rights["expires_at"]), "historical_training_rights")
    _binding_need(type(rights["original_rights_sha256"]) is dict and
                  set(rights["original_rights_sha256"]) == {"prices", "benchmark", "financial"},
                  "historical_training_rights_coverage")
    rights_pins = rights["original_rights_sha256"]
    evidence_pins = [rights_pins["benchmark"], rights_pins["financial"]]
    if partitioned:
        per_partition = rights_pins["prices"]
        _binding_need(type(per_partition) is dict and per_partition.keys() ==
                      {r["data_generation_id"] for r in prices}, "price_partition_rights_coverage")
        evidence_pins.extend(per_partition.values())
    else:
        evidence_pins.append(rights_pins["prices"])
    for evidence in sorted(set(evidence_pins)):
        read_object("objects", evidence)
    a6 = _binding_json(read_object("objects", review["independent_a6_sha256"]))
    _binding_need(a6["schema"] == "run287-historical-training-a6-v1" and
                  a6["training_input_sha256"] == binding and
                  a6["training_rights_sha256"] == review["training_rights_sha256"] and
                  a6["status"] == "VERIFIED_ORIGINAL_FEATURE_LABEL_REPLAY" and
                  _binding_stamp(a6["reviewed_at"]) <= _binding_stamp(review["reviewed_at"]),
                  "historical_training_independent_replay")
    if partitioned:
        _binding_need(a6[scope_key] == price_scope, "price_partition_independent_replay")
    _binding_need(type(a6["original_replay_sha256"]) is dict and set(a6["original_replay_sha256"]) ==
                  {"financial_features", "security_identity", "label_availability"},
                  "historical_training_independent_provenance")
    proofs = a6["original_replay_sha256"]
    for role in ("financial_features", "security_identity"):
        read_object("objects", proofs[role])
    label_proof = _binding_json(read_object("objects", proofs["label_availability"], PRE_FIT_MAX_FILE))
    _binding_need(label_proof["schema"] == PRE_FIT_LABEL_REPLAY_SCHEMA and
                  label_proof["training_input_sha256"] == binding and
                  label_proof[scope_key] == price_scope and
                  label_proof["benchmark_source"] == "YF:SPY" and
                  label_proof["benchmark_adjustment_basis"] == "TOTAL_RETURN",
                  "historical_label_benchmark_source")
    expires_at = min(_binding_stamp(review["expires_at"]), _binding_stamp(rights["expires_at"]))
    return pin, registry_head, label_proof, expires_at


def _pre_fit_source_observation(proof, source, raw_pin, read_object):
    """Bind the approved clock to the exact version of the provider response."""
    observation = _binding_json(read_object("objects", proof["original_observation_sha256"]))
    _binding_need(observation["schema"] == "run287-historical-original-observation-v1" and
                  observation["source"] == source and observation["raw_source_sha256"] == raw_pin and
                  observation["basis"] == proof["availability_basis"],
                  "historical_original_observation_identity")
    return _binding_stamp(observation["observed_at"])


def _replay_pre_fit_financial_source(request, readiness, read_object, review_pin):
    from zoneinfo import ZoneInfo
    from tools.sec_filing_version_research import _header_value

    issuer, generation = request["issuer_id"], request["data_generation_id"]
    _binding_need(type(request["minimum_rows"]) is int and 0 < request["minimum_rows"] <= PRE_FIT_MAX_ROWS,
                  "historical_financial_minimum_rows")
    packet = _binding_json(read_object("generations", generation))
    _binding_need(packet["schema"] == PRE_FIT_FINANCIAL_GENERATION_SCHEMA and
                  packet["dataset_id"] == PRE_FIT_DATASETS["financial"] and
                  packet["provider"] == "SEC_EDGAR_AS_FILED" and packet["issuer_id"] == issuer and
                  packet["consumer_id"] == request["consumer_id"] and
                  packet["eligible_for_selector"] is False, "historical_financial_generation")
    _binding_need(type(packet["rows"]) is list and type(packet["filings"]) is list and
                  0 < len(packet["rows"]) <= PRE_FIT_MAX_ROWS and
                  0 < len(packet["filings"]) <= PRE_FIT_MAX_ROWS, "historical_financial_row_bounds")
    decision = _binding_stamp(readiness["decision_time"])
    eastern = ZoneInfo("America/New_York")
    filings = {}
    for filing in packet["filings"]:
        accession, cik = filing["accession"], filing["cik"]
        _binding_need(re.fullmatch(r"\d{10}", cik) is not None and issuer == f"CIK:{cik}" and
                      re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession) is not None and
                      accession not in filings, "historical_financial_filing_identity")
        available = _binding_stamp(filing["available_at"])
        accepted = _binding_stamp(filing["accepted_at"])
        _binding_need(filing["availability_basis"] in
                      {"ORIGINAL_DISSEMINATION", "CONTEMPORANEOUS_VERIFIED_CAPTURE"} and
                      accepted <= available <= decision, "historical_financial_filing_clock")
        publication = _binding_json(read_object("objects", filing["availability_proof_sha256"]))
        _binding_need(publication["schema"] == "sec-as-filed-availability-proof-v1" and
                      publication["accession"] == accession and
                      publication["original_sha256"] == filing["original_sha256"] and
                      publication["available_at"] == filing["available_at"] and
                      publication["basis"] == filing["availability_basis"],
                      "historical_financial_publication_proof")
        _binding_need(accepted <= _pre_fit_source_observation(
            dict(publication, availability_basis=publication["basis"]), "SEC_EDGAR_AS_FILED",
            filing["original_sha256"], read_object) <= available, "historical_financial_observation_clock")
        original = read_object("objects", filing["original_sha256"], 8 * 1024 * 1024)
        header, sep, body = original.partition(b"</SEC-HEADER>")
        _binding_need(bool(sep) and len(header) <= 32 * 1024 and b"<DOCUMENT>" in body and
                      _header_value(header, b"ACCESSION NUMBER") == accession and
                      _header_value(header, b"CENTRAL INDEX KEY") == cik and
                      _header_value(header, b"CONFORMED SUBMISSION TYPE") ==
                      filing["form"] in {"10-Q", "10-K", "10-Q/A", "10-K/A"},
                      "historical_financial_original_filing")
        filing_period = _header_value(header, b"CONFORMED PERIOD OF REPORT")
        acceptance = re.findall(rb"^<ACCEPTANCE-DATETIME>(\d{14})\s*$", header, re.M)
        _binding_need(len(acceptance) == 1, "historical_financial_original_acceptance")
        actual_accepted = datetime.strptime(acceptance[0].decode("ascii"), "%Y%m%d%H%M%S")
        _binding_need(actual_accepted.replace(tzinfo=eastern) == accepted,
                      "historical_financial_original_acceptance")
        filing_day = datetime.strptime(_header_value(header, b"FILED AS OF DATE"), "%Y%m%d").date()
        change_day = datetime.strptime(_header_value(header, b"DATE AS OF CHANGE"), "%Y%m%d").date()
        _binding_need(pd.to_datetime(filing_period, format="%Y%m%d").date() <= filing_day and
                      max(filing_day, change_day) <= available.tz_convert(eastern).date(),
                      "historical_financial_original_version_clock")
        filings[accession] = available

    rows, used = [], set()
    for row in packet["rows"]:
        source_accessions = row["source_accessions"]
        _binding_need(type(source_accessions) is list and 0 < len(source_accessions) <= 64 and
                      len(source_accessions) == len(set(source_accessions)) and
                      all(accession in filings for accession in source_accessions),
                      "historical_financial_source_versions")
        available = _binding_stamp(row["feature_available_at"])
        _binding_need(all(filings[accession] <= available for accession in source_accessions) and
                      available <= _binding_stamp(row["decision_at"]) <= decision,
                      "historical_financial_decision_clock")
        used.update(source_accessions)
        rows.append({k: v for k, v in row.items() if k != "source_accessions"})
    _binding_need(used == filings.keys() and
                  {row["financial_instrument_id"] for row in rows} == set(request["instrument_ids"]) and
                  sorted({row["feature_date"] for row in rows}) == request["required_sessions"] and
                  request["required_start"] <= rows[0]["feature_date"] <= rows[-1]["feature_date"] <=
                  request["required_end"] and len(rows) >= request["minimum_rows"] and
                  canonical_sha256(rows) == readiness["financial_feature_rows_sha256"][issuer] and
                  canonical_sha256(packet["rows"]) == request["expected_row_set_sha256"],
                  "historical_financial_feature_join")
    return dict(role="financial", generation=generation, issuer_id=issuer,
                row_set_sha256=request["expected_row_set_sha256"], review_sha256=review_pin,
                scope="PROTECTED_AS_FILED_HISTORICAL_TRAINING_REPLAY")


def _prepare_pre_fit_label_replay(proof, readiness, read_object):
    """Verify the shared benchmark and the exact label denominator once."""
    from zoneinfo import ZoneInfo
    from tools.run_multi_asset_leadership import parse_chart

    labels, benchmark_rows = proof["labels"], proof["benchmark_rows"]
    _binding_need(type(labels) is list and 0 < len(labels) <= len(HORIZONS) * PRE_FIT_MAX_ROWS and
                  type(benchmark_rows) is list and 0 < len(benchmark_rows) <= PRE_FIT_MAX_ROWS,
                  "historical_label_replay_count")
    originals, clock_proofs, benchmark, by_row_hash = {}, {}, {}, {}
    for item in benchmark_rows:
        session, close = item["session_date"], item["close"]
        raw_pin = item["raw_source_sha256"]
        key = (session, raw_pin)
        _binding_need(key not in benchmark and item["source"] == "YF:SPY" and item["ticker"] == "SPY" and
                      item["security_id"] == proof["benchmark_security_id"] and bool(item["security_id"]) and
                      type(close) in (int, float) and math.isfinite(close) and close > 0,
                      "historical_label_benchmark_row")
        benchmark[key] = (item, _binding_stamp(item["available_from"]))
        by_row_hash[canonical_sha256(item)] = benchmark[key]
        originals.setdefault(raw_pin, []).append(session)
        clock_proofs.setdefault(item["availability_proof_sha256"], []).append(key)
    sessions = [session for session, _ in benchmark]
    schedule = NYSE.schedule(start_date=min(sessions), end_date=max(sessions))
    closes = {day.date().isoformat(): pd.Timestamp(row.market_close) for day, row in schedule.iterrows()}
    _binding_need(all(session in closes and closes[session] <= stamp
                      for (session, _), (_, stamp) in benchmark.items()),
                  "historical_label_benchmark_clock")
    asset = {"asset_id": proof["benchmark_security_id"], "symbol": "SPY", "price_unit": "USD"}
    observation_clocks = {}
    for pin, endpoint_keys in clock_proofs.items():
        clock_doc = _binding_json(read_object("objects", pin))
        _binding_need(clock_doc["schema"] == "run287-benchmark-original-availability-v1" and
                      clock_doc["source"] == "YF:SPY" and
                      clock_doc["security_id"] == proof["benchmark_security_id"],
                      "historical_label_benchmark_publication_proof")
        _binding_need(clock_doc["availability_basis"] in
                      {"ORIGINAL_DISSEMINATION", "CONTEMPORANEOUS_VERIFIED_CAPTURE"},
                      "historical_label_benchmark_publication_basis")
        raw_pin = clock_doc["raw_source_sha256"]
        observation = _pre_fit_source_observation(clock_doc, "YF:SPY", raw_pin, read_object)
        selected_observation = observation_clocks.setdefault(raw_pin, observation)
        _binding_need(selected_observation == observation, "historical_label_benchmark_observation_conflict")
        observed = {item["session_date"]: (item["raw_source_sha256"], _binding_stamp(item["available_from"]))
                    for item in clock_doc["rows"]}
        _binding_need(len(observed) == len(clock_doc["rows"]) and all(
            raw_pin == key[1] and observed.get(key[0]) == (raw_pin, benchmark[key][1])
            and observation <= observed[key[0]][1]
            for key in endpoint_keys), "historical_label_benchmark_publication_clock")
    eastern = ZoneInfo("America/New_York")
    for pin, sessions in originals.items():
        raw = read_object("objects", pin, 8 * 1024 * 1024)
        observed = observation_clocks[pin]
        native = parse_chart(raw, asset, observed.isoformat(), {session: closes[session] for session in sessions})
        timestamps = _binding_json(raw)["chart"]["result"][0]["timestamp"]
        last_day = datetime.fromtimestamp(max(timestamps), eastern).date().isoformat()
        if last_day not in closes:
            day = NYSE.schedule(start_date=last_day, end_date=last_day)
            _binding_need(len(day) == 1, "historical_label_benchmark_observation_session")
            closes[last_day] = pd.Timestamp(day.iloc[0]["market_close"])
        _binding_need(closes[last_day] <= observed, "historical_label_benchmark_original_after_observation")
        values = {row["session"]: row["total_return_index"] for row in native}
        _binding_need(all(values.get(session) == benchmark[session, pin][0]["close"] for session in sessions),
                      "historical_label_original_benchmark_close")

    fields = ("feature_date", "ticker", "horizon", "security_id", "stock_return",
              "benchmark_return", "stock_label_end", "benchmark_label_end", "available_at")
    if readiness["schema"] == PRE_FIT_PARTITION_BINDING_SCHEMA:
        fields += ("price_generation_id",)
    keys = [(row["feature_date"], row["ticker"], row["horizon"]) for row in labels]
    _binding_need(keys == sorted(set(keys)) and canonical_sha256([
        {field: row[field] for field in fields} for row in labels]) == readiness["label_replay_rows_sha256"],
        "historical_label_denominator")
    entry_dates = pd.Series(sorted({key[0] for key in keys}))
    entries = dict(zip(entry_dates, expected_nyse_label_ends(entry_dates, 0)))
    return labels, entries, by_row_hash


def _replay_pre_fit_label_endpoints(labels, entries, by_row_hash, stock_rows, decision):
    stock_endpoints = {(r["security_id"], day) for r in labels for day in (
        r["entry_session"], pd.Timestamp(r["stock_label_end"]).date().isoformat())}
    stocks = {}
    for row in stock_rows:
        key = (row["instrument_id"], row["session_date"])
        if key in stock_endpoints:
            _binding_need(key not in stocks, "historical_label_stock_row_conflict")
            stocks[key] = dict(row)
    for row in labels:
        feature, entry = row["feature_date"], row["entry_session"]
        end = pd.Timestamp(row["stock_label_end"]).date().isoformat()
        _binding_need(entries[feature].date().isoformat() == entry and
                      pd.Timestamp(row["benchmark_label_end"]).date().isoformat() == end,
                      "historical_label_session_pair")
        a, b = (stocks.get((row["security_id"], day)) for day in (entry, end))
        _binding_need(a is not None and b is not None, "historical_label_endpoints")
        tickers = [endpoint["ticker"] for endpoint in (a, b)]
        if "price_generation_id" in row:
            tickers = [ticker.strip().upper().replace(".", "-") for ticker in tickers]
        _binding_need(tickers == [row["ticker"]] * 2, "historical_label_endpoints")
        endpoint_hashes = row["endpoint_row_sha256"]
        _binding_need(type(endpoint_hashes) is list and len(endpoint_hashes) == 4 and
                      all(type(pin) is str and SHA256_RE.fullmatch(pin) for pin in endpoint_hashes) and
                      endpoint_hashes[:2] == [canonical_sha256(a), canonical_sha256(b)] and
                      all(pin in by_row_hash for pin in endpoint_hashes[2:]), "historical_label_endpoint_hash")
        (c, c_clock), (d, d_clock) = (by_row_hash[pin] for pin in endpoint_hashes[2:])
        _binding_need(c["session_date"] == entry and d["session_date"] == end,
                      "historical_label_benchmark_session_pair")
        _binding_need(c["raw_source_sha256"] == d["raw_source_sha256"],
                      "historical_label_benchmark_adjustment_vintage")
        # Match the existing V1 producer: stock adjusted opens and SPY adjusted closes.
        # Execution simulation keeps its independent next-close contract.
        _binding_need(math.isclose(b["open"] / a["open"] - 1, row["stock_return"], abs_tol=1e-12, rel_tol=0)
                      and math.isclose(d["close"] / c["close"] - 1, row["benchmark_return"],
                                       abs_tol=1e-12, rel_tol=0), "historical_label_return")
        available = max(_binding_stamp(a["available_from"]), _binding_stamp(b["available_from"]), c_clock, d_clock)
        _binding_need(available == _binding_stamp(row["available_at"]) < decision,
                      "historical_label_actual_availability")


def _replay_pre_fit_label_sources(proof, stock_rows, readiness, read_object):
    labels, entries, by_row_hash = _prepare_pre_fit_label_replay(proof, readiness, read_object)
    _replay_pre_fit_label_endpoints(
        labels, entries, by_row_hash, stock_rows, _binding_stamp(readiness["decision_time"]))


def _replay_pre_fit_price_partitions(prices, readiness, label_proof, root, read_object):
    labels, entries, benchmark = _prepare_pre_fit_label_replay(label_proof, readiness, read_object)
    decision = _binding_stamp(readiness["decision_time"])
    feature_refs = readiness["price_partition_features"]
    generation_ids = {r["data_generation_id"] for r in prices}
    _binding_need(feature_refs.keys() == generation_ids, "price_partition_feature_denominator")
    labels_by_generation = {}
    for label in labels:
        labels_by_generation.setdefault(label["price_generation_id"], []).append(label)
    _binding_need(labels_by_generation.keys() <= generation_ids, "price_partition_label_generation")
    transport = _pre_fit_partition_transport(root)
    receipts, ticker_windows = [], {}
    for request in prices:
        generation = request["data_generation_id"]
        members = set(request["instrument_ids"])
        partition_labels = labels_by_generation.get(generation, [])
        features = feature_refs[generation]
        _binding_need({row["security_id"] for row in features} == members and
                      all(row["security_id"] in members for row in partition_labels),
                      "price_partition_replay_identity")

        def verify_partition(rows):
            pending = {(r["security_id"], r["session"]): r for r in features}
            _binding_need(len(pending) == len(features), "price_partition_feature_identity")
            windows = {}
            for row in rows:
                security, session = row["instrument_id"], row["session_date"]
                ticker = row["ticker"].strip().upper().replace(".", "-")
                features_at_session = pending.pop((security, session), None)
                if features_at_session is not None:
                    _binding_need(ticker == features_at_session["ticker"] and
                                  _binding_stamp(row["available_from"]) <=
                                  _binding_stamp(features_at_session["available_at"]) <=
                                  _binding_stamp(features_at_session["decision_at"]),
                                  "price_partition_feature_source_clock_or_identity")
                start, end = windows.get((ticker, security), (session, session))
                windows[ticker, security] = min(start, session), max(end, session)
            _binding_need(not pending, "price_partition_missing_feature_rows")
            for (ticker, security), (start, end) in windows.items():
                intervals = ticker_windows.setdefault(ticker, [])
                _binding_need(all(other == security or end < left or start > right
                                  for other, left, right in intervals), "price_partition_ticker_overlap")
                intervals.append((security, start, end))
            _replay_pre_fit_label_endpoints(partition_labels, entries, benchmark, rows, decision)

        receipts.append(replay_pre_fit_price_source(
            request, decision_time=readiness["decision_time"], root=root,
            verify_labels=verify_partition, partition_transport=transport))
    return receipts


def replay_pre_fit_training_sources(readiness: Mapping[str, Any], root: str | Path) -> list[dict]:
    requests = readiness["reader_requests"]
    for request in requests:
        _binding_need(request.get("role") in PRE_FIT_DATASETS and
                      request.get("dataset_id") == PRE_FIT_DATASETS[request["role"]], "reader_role_dataset_identity")
    financial = [request for request in requests if request["role"] == "financial"]
    prices = [request for request in requests if request["role"] == "prices"]
    partitioned = readiness.get("schema") == PRE_FIT_PARTITION_BINDING_SCHEMA
    if not financial:
        _binding_need(not partitioned, "financial_and_price_origins_required")
        return [replay_pre_fit_price_source(r, decision_time=readiness["decision_time"], root=root)
                for r in prices]
    # Legacy and research-only CompanyFacts generations are never converted.
    _binding_need(readiness.get("schema") in PRE_FIT_HISTORICAL_SCHEMAS,
                  "FINANCIAL_TRAINING_ADMISSION_UNSUPPORTED")
    if partitioned:
        prices, _ = _pre_fit_price_partitions(prices)
        _binding_need(not {r["data_generation_id"] for r in prices}.intersection(
            r["data_generation_id"] for r in financial), "financial_price_generation_alias")
    else:
        _binding_need(len(prices) == 1, "historical_training_price_request")
    _binding_need(readiness["recent_mature_cohort"]["horizons_below_minimum"] == [],
                  "insufficient_recent_mature_training_cohort")
    total = 0

    def read_object(directory, pin, limit=1024 * 1024):
        nonlocal total
        _binding_need(type(pin) is str and SHA256_RE.fullmatch(pin) is not None,
                      "historical_training_object_pin")
        limit = min(limit, PRE_FIT_MAX_TOTAL - total)
        path = _binding_local_file(Path(root), f"shared-research-v1/{directory}/{pin}", limit)
        with path.open("rb") as stream:
            raw = stream.read(limit + 1)
        _binding_need(0 < len(raw) <= limit and hashlib.sha256(raw).hexdigest() == pin,
                      "historical_training_object_bytes")
        total += len(raw)
        return raw

    review_pin, registry_head, label_proof, expires_at = _pre_fit_training_review(
        readiness, prices, financial, read_object)
    receipts = [_replay_pre_fit_financial_source(r, readiness, read_object, review_pin) for r in financial]
    if partitioned:
        price_receipts = _replay_pre_fit_price_partitions(prices, readiness, label_proof, root, read_object)
        expires_at = min([expires_at, *(_binding_stamp(r["source_expires_at"]) for r in price_receipts)])
        _binding_need(_v2_h1_observed_at() < expires_at, "price_partition_training_expired")
        return [dict(price, training_review_sha256=review_pin, review_registry_head=registry_head,
                     training_expires_at=expires_at.isoformat(),
                     price_partitions_sha256=readiness["price_partitions_sha256"]) for price in price_receipts] + receipts
    def verify_labels(stock_rows):
        _replay_pre_fit_label_sources(label_proof, stock_rows, readiness, read_object)
    price = replay_pre_fit_price_source(
        prices[0], decision_time=readiness["decision_time"], root=root, verify_labels=verify_labels)
    return [dict(price, training_review_sha256=review_pin, review_registry_head=registry_head), *receipts]


def repo_path(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else REPO_ROOT / path


def reject_duplicate_json_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate JSON key:{key}")
        out[key] = value
    return out


def read_json(path: Path) -> Any:
    return json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=reject_duplicate_json_keys,
    )


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fingerprint(path: Path) -> dict[str, Any]:
    return {
        "path": str(path.resolve()) if path.exists() else str(path),
        "exists": path.is_file(),
        "bytes": int(path.stat().st_size) if path.is_file() else 0,
        "sha256": sha256_file(path) if path.is_file() else "",
    }


def git_head() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            text=True,
            timeout=10,
        ).strip()
    except Exception:
        return ""


def git_blob_bytes(commit_sha: str, path: str) -> bytes:
    commit_sha = str(commit_sha or "").lower()
    if not FULL_SHA_RE.fullmatch(commit_sha):
        raise ValueError("Git JSON blob commit identity is invalid")
    if not path or path.startswith(("/", "\\")) or ".." in Path(path).parts:
        raise ValueError("Git JSON blob path is invalid")
    return subprocess.check_output(
        ["git", "show", f"{commit_sha}:{path}"],
        cwd=REPO_ROOT,
        timeout=30,
        stderr=subprocess.DEVNULL,
    )


def git_blob_sha256(commit_sha: str, path: str) -> str:
    return hashlib.sha256(git_blob_bytes(commit_sha, path)).hexdigest()


def git_json_blob_canonical_sha256(commit_sha: str, path: str) -> str:
    raw = git_blob_bytes(commit_sha, path)
    value = json.loads(
        raw.decode("utf-8"), object_pairs_hook=reject_duplicate_json_keys
    )
    return canonical_sha256(value)


def repository_namespace_payload(
    branches: Any,
    pull_requests: Any,
    *,
    live_api_shape: bool,
) -> dict[str, Any]:
    if not isinstance(branches, list) or not isinstance(pull_requests, list):
        raise ValueError("repository namespace collections are missing")
    branch_rows: list[dict[str, Any]] = []
    branch_names: set[str] = set()
    for row in branches:
        if not isinstance(row, dict):
            raise ValueError("repository branch namespace row is malformed")
        name = str(row.get("name") or "")
        head_sha = str(
            ((row.get("commit") or {}).get("sha"))
            if live_api_shape and isinstance(row.get("commit"), dict)
            else row.get("head_sha") or ""
        ).lower()
        if not name or name in branch_names or not FULL_SHA_RE.fullmatch(head_sha):
            raise ValueError("repository branch namespace identity is invalid")
        branch_names.add(name)
        branch_rows.append({"name": name, "head_sha": head_sha})
    pr_rows: list[dict[str, Any]] = []
    pr_numbers: set[int] = set()
    for row in pull_requests:
        if not isinstance(row, dict):
            raise ValueError("repository pull-request namespace row is malformed")
        number = row.get("number")
        if live_api_shape:
            head = row.get("head") if isinstance(row.get("head"), dict) else {}
            base = row.get("base") if isinstance(row.get("base"), dict) else {}
            head_branch = str(head.get("ref") or "")
            head_sha = str(head.get("sha") or "").lower()
            base_sha = str(base.get("sha") or "").lower()
            updated_at = str(row.get("updated_at") or "")
        else:
            head_branch = str(row.get("head_branch") or "")
            head_sha = str(row.get("head_sha") or "").lower()
            base_sha = str(row.get("base_sha") or "").lower()
            updated_at = str(row.get("updated_at") or "")
        if (
            type(number) is not int
            or number <= 0
            or number in pr_numbers
            or not FULL_SHA_RE.fullmatch(head_sha)
            or not FULL_SHA_RE.fullmatch(base_sha)
            or not head_branch
            or not updated_at
        ):
            raise ValueError("repository pull-request namespace identity is invalid")
        pr_numbers.add(number)
        pr_rows.append(
            {
                "number": number,
                "head_branch": head_branch,
                "head_sha": head_sha,
                "base_sha": base_sha,
                "updated_at": updated_at,
            }
        )
    return {
        "branches": sorted(branch_rows, key=lambda row: row["name"]),
        "pull_requests": sorted(pr_rows, key=lambda row: row["number"]),
    }


def source_repository_namespace(source_census: Mapping[str, Any]) -> dict[str, Any]:
    return repository_namespace_payload(
        source_census.get("branches"),
        source_census.get("pull_requests"),
        live_api_shape=False,
    )


def gh_paginated_collection(endpoint: str) -> list[dict[str, Any]]:
    raw = subprocess.check_output(
        ["gh", "api", "--paginate", "--slurp", endpoint],
        cwd=REPO_ROOT,
        timeout=60,
    )
    payload = json.loads(
        raw.decode("utf-8"), object_pairs_hook=reject_duplicate_json_keys
    )
    if not isinstance(payload, list):
        raise ValueError("GitHub namespace response is not a list")
    pages = payload if all(isinstance(item, list) for item in payload) else [payload]
    rows = [item for page in pages for item in page]
    if any(not isinstance(item, dict) for item in rows):
        raise ValueError("GitHub namespace response contains a malformed row")
    return rows


def load_live_repository_namespace() -> dict[str, Any]:
    branches = gh_paginated_collection(
        f"repos/{REPOSITORY}/branches?per_page=100"
    )
    pull_requests = gh_paginated_collection(
        f"repos/{REPOSITORY}/pulls?state=all&per_page=100"
    )
    return repository_namespace_payload(
        branches, pull_requests, live_api_shape=True
    )


def git_is_ancestor(ancestor: str, descendant: str) -> bool:
    if not FULL_SHA_RE.fullmatch(ancestor) or not FULL_SHA_RE.fullmatch(descendant):
        return False
    try:
        result = subprocess.run(
            ["git", "merge-base", "--is-ancestor", ancestor, descendant],
            cwd=REPO_ROOT,
            timeout=10,
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        return False
    return result.returncode == 0


def git_default_branch_sha() -> str:
    event_path = Path(str(os.environ.get("GITHUB_EVENT_PATH") or ""))
    if event_path.is_file():
        try:
            event = read_json(event_path)
            repository = ((event.get("repository") or {}).get("full_name"))
            pull_request = event.get("pull_request") or {}
            base = pull_request.get("base") or {}
            sha = str(base.get("sha") or "").lower()
            if (
                repository == REPOSITORY
                and base.get("ref") == "master"
                and FULL_SHA_RE.fullmatch(sha)
            ):
                return sha
        except Exception:
            pass
    for ref in ("refs/remotes/origin/master", "refs/heads/master"):
        try:
            sha = subprocess.check_output(
                ["git", "rev-parse", "--verify", ref],
                cwd=REPO_ROOT,
                text=True,
                timeout=10,
                stderr=subprocess.DEVNULL,
            ).strip().lower()
        except Exception:
            continue
        if FULL_SHA_RE.fullmatch(sha):
            return sha
    return ""


def load_canonical_u0_artifact(
    artifact_id: int,
    contract: Mapping[str, Any],
) -> dict[str, Any]:
    if type(artifact_id) is not int or artifact_id <= 0:
        raise ValueError("invalid U0 accepted artifact id")
    gate = contract["historical_gate"]
    artifact_raw = subprocess.check_output(
        [
            "gh",
            "api",
            f"repos/{REPOSITORY}/actions/artifacts/{artifact_id}",
        ],
        cwd=REPO_ROOT,
        timeout=30,
    )
    artifact = json.loads(
        artifact_raw.decode("utf-8"),
        object_pairs_hook=reject_duplicate_json_keys,
    )
    workflow_run = artifact.get("workflow_run") or {}
    run_id = workflow_run.get("id")
    if type(run_id) is not int or run_id <= 0:
        raise ValueError("U0 artifact lacks workflow run identity")
    if (
        artifact.get("name") != gate["accepted_artifact_name"]
        or artifact.get("expired") is not False
    ):
        raise ValueError("U0 artifact identity is not accepted")
    run_raw = subprocess.check_output(
        ["gh", "api", f"repos/{REPOSITORY}/actions/runs/{run_id}"],
        cwd=REPO_ROOT,
        timeout=30,
    )
    run = json.loads(
        run_raw.decode("utf-8"),
        object_pairs_hook=reject_duplicate_json_keys,
    )
    if (
        run.get("id") != run_id
        or run.get("path") != gate["accepted_workflow_path"]
        or run.get("event") != "workflow_dispatch"
        or run.get("head_branch") != gate["default_branch"]
        or run.get("status") != "completed"
        or run.get("conclusion") != "success"
    ):
        raise ValueError("U0 artifact workflow run is not canonical")
    zip_bytes = subprocess.check_output(
        [
            "gh",
            "api",
            f"repos/{REPOSITORY}/actions/artifacts/{artifact_id}/zip",
        ],
        cwd=REPO_ROOT,
        timeout=60,
    )
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
        names = archive.namelist()
        source_census_name = gate["accepted_artifact_source_census_file"]
        census_name = gate["accepted_artifact_census_file"]
        evidence_name = gate["accepted_artifact_evidence_file"]
        if (
            names.count(source_census_name) != 1
            or names.count(census_name) != 1
            or names.count(evidence_name) != 1
        ):
            raise ValueError("U0 artifact canonical files are missing or duplicated")
        source_census = json.loads(
            archive.read(source_census_name).decode("utf-8"),
            object_pairs_hook=reject_duplicate_json_keys,
        )
        census = json.loads(
            archive.read(census_name).decode("utf-8"),
            object_pairs_hook=reject_duplicate_json_keys,
        )
        evidence = json.loads(
            archive.read(evidence_name).decode("utf-8"),
            object_pairs_hook=reject_duplicate_json_keys,
        )
    audit_sha = str(census.get("audit_default_branch_sha") or "").lower()
    if (
        str(run.get("head_sha") or "").lower() != audit_sha
        or str(workflow_run.get("head_sha") or "").lower() != audit_sha
        or workflow_run.get("head_branch") != gate["default_branch"]
    ):
        raise ValueError("U0 artifact is not bound to its audited master head")
    source_observed_at = str(source_census.get("generated_at_utc") or "")
    try:
        observed_at = datetime.fromisoformat(
            source_observed_at.replace("Z", "+00:00")
        )
    except ValueError as exc:
        raise ValueError("U0 source census observation time is invalid") from exc
    if observed_at.tzinfo is None or observed_at.utcoffset() is None:
        raise ValueError("U0 source census observation time lacks a timezone")
    expected_namespace_sha256 = canonical_sha256(
        source_repository_namespace(source_census)
    )
    if (
        evidence.get("source_observed_at_utc") != source_observed_at
        or evidence.get("repository_namespace_sha256")
        != expected_namespace_sha256
    ):
        raise ValueError("U0 acceptance does not attest its source observation")
    live_namespace_sha256 = canonical_sha256(load_live_repository_namespace())
    if live_namespace_sha256 != expected_namespace_sha256:
        raise ValueError("U0 source census is stale for the live repository namespace")
    return {
        "verified": True,
        "artifact_id": artifact_id,
        "workflow_run_id": run_id,
        "workflow_path": run["path"],
        "head_sha": audit_sha,
        "artifact_digest": artifact.get("digest"),
        "source_observed_at_utc": source_observed_at,
        "repository_namespace_sha256": expected_namespace_sha256,
        "live_repository_namespace_sha256": live_namespace_sha256,
        "source_census": source_census,
        "census": census,
        "accepted_evidence": evidence,
    }


def finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def json_clean(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): json_clean(nested) for key, nested in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_clean(nested) for nested in value]
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return finite(value)
    if isinstance(value, (pd.Timestamp, datetime)):
        return pd.Timestamp(value).isoformat()
    if value is pd.NaT:
        return None
    return value


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            json_clean(value), indent=2, sort_keys=True, ensure_ascii=False
        )
        + "\n",
        encoding="utf-8",
    )


def validate_contract(contract: Any) -> dict[str, Any]:
    if not isinstance(contract, dict):
        raise ValueError("expected-return contract must be an object")
    if contract.get("schema_version") != (
        "run287-expected-return-challenger-contract-v1"
    ):
        raise ValueError("expected-return contract schema mismatch")
    if contract.get("family_id") != (
        "future_expected_excess_return_multihorizon_v1"
    ):
        raise ValueError("expected-return family identity mismatch")
    horizons = contract.get("horizons")
    features = contract.get("features")
    if not isinstance(horizons, dict) or set(horizons) != {
        "21",
        "63",
        "126",
    }:
        raise ValueError("expected-return horizons must be exactly 21/63/126")
    if not isinstance(features, dict) or set(features) != set(horizons):
        raise ValueError("expected-return feature groups mismatch")
    score_weight = 0.0
    for horizon in HORIZONS:
        spec = horizons[str(horizon)]
        names = features[str(horizon)]
        if not isinstance(spec, dict) or not isinstance(names, list) or not names:
            raise ValueError(f"invalid horizon contract:{horizon}")
        if len(names) != len(set(names)) or any(
            not isinstance(name, str) or not name for name in names
        ):
            raise ValueError(f"invalid feature whitelist:{horizon}")
        forbidden = sorted(name for name in names if FORBIDDEN_FEATURE_RE.search(name))
        if forbidden:
            raise ValueError("future/label columns in feature whitelist:" + ",".join(forbidden))
        for key in (
            "stock_return",
            "benchmark_return",
            "stock_label_end",
            "benchmark_label_end",
        ):
            if not isinstance(spec.get(key), str) or not spec[key]:
                raise ValueError(f"missing horizon label contract:{horizon}:{key}")
        score_weight += float(spec.get("score_weight") or 0.0)
    if abs(score_weight - 1.0) > 1e-12:
        raise ValueError("horizon score weights must sum to one")
    fixed_score_weights = {"21": 0.0, "63": 0.65, "126": 0.35}
    for horizon, expected_weight in fixed_score_weights.items():
        actual_weight = float(horizons[horizon].get("score_weight") or 0.0)
        if not math.isclose(actual_weight, expected_weight, rel_tol=0.0, abs_tol=1e-12):
            raise ValueError(
                f"fixed horizon score weight mismatch:{horizon}:"
                f"expected={expected_weight}:actual={actual_weight}"
            )
    purge_and_windows = contract.get("purge_and_windows") or {}
    embargo_sessions = purge_and_windows.get("embargo_nyse_sessions")
    if type(embargo_sessions) is not int or embargo_sessions != 126:
        raise ValueError("fixed NYSE-session embargo must equal 126")
    alpha_mix = (contract.get("target_contract") or {}).get(
        "benchmark_sector_mix"
    ) or {}
    for key, expected_weight in {
        "benchmark_excess": 0.7,
        "sector_neutral": 0.3,
    }.items():
        actual_weight = float(alpha_mix.get(key) or 0.0)
        if not math.isclose(actual_weight, expected_weight, rel_tol=0.0, abs_tol=1e-12):
            raise ValueError(
                f"fixed alpha target mix mismatch:{key}:"
                f"expected={expected_weight}:actual={actual_weight}"
            )
    model = contract.get("model") or {}
    if (
        model.get("parameter_tuning_allowed") is not False
        or float(model.get("long_history_weight") or 0.0)
        + float(model.get("recent_history_weight") or 0.0)
        != 1.0
    ):
        raise ValueError("fixed model blend contract mismatch")
    safety = contract.get("safety") or {}
    if safety.get("research_only") is not True or any(
        safety.get(key) is not False
        for key in (
            "automatic_promotion_allowed",
            "champion_change_allowed",
            "portfolio_mutation_allowed",
            "target_books_written",
            "orders_generated",
            "operating_ledger_mutated",
            "production_or_live_trading_enabled",
        )
    ):
        raise ValueError("expected-return safety contract mismatch")
    historical_gate = contract.get("historical_gate") or {}
    if (
        historical_gate.get("source_inventory_path")
        != "docs/run287_u0_experiment_inventory.json"
        or historical_gate.get("live_repository_namespace_match_required") is not True
    ):
        raise ValueError("expected-return U0 freshness contract mismatch")
    actual_contract_sha256 = canonical_sha256(contract)
    if actual_contract_sha256 != EXPECTED_CONTRACT_SHA256:
        raise ValueError(
            "expected-return contract hash mismatch:"
            f"expected={EXPECTED_CONTRACT_SHA256}:actual={actual_contract_sha256}"
        )
    return contract


def u0_gate(
    census: Any,
    accepted_evidence: Any,
    canonical_artifact: Any,
    contract: Mapping[str, Any],
) -> list[str]:
    blockers: list[str] = []
    gate = contract["historical_gate"]
    if not isinstance(census, dict):
        return ["u0_census_not_an_object"]
    if census.get("schema_version") != gate["u0_schema_version"]:
        blockers.append("u0_census_schema_mismatch")
    if census.get("repository") != gate["repository"]:
        blockers.append("u0_census_repository_mismatch")
    if census.get("audit_default_branch") != gate["default_branch"]:
        blockers.append("u0_census_default_branch_mismatch")
    if not isinstance(canonical_artifact, dict) or (
        canonical_artifact.get("verified") is not True
    ):
        canonical_artifact = {}
        blockers.append("u0_canonical_artifact_not_verified")
    if canonical_sha256(census) != canonical_sha256(
        canonical_artifact.get("census")
    ):
        blockers.append("u0_census_not_exact_canonical_artifact")
    if canonical_sha256(accepted_evidence) != canonical_sha256(
        canonical_artifact.get("accepted_evidence")
    ):
        blockers.append("u0_evidence_not_exact_canonical_artifact")
    canonical_source = canonical_artifact.get("source_census")
    if not isinstance(canonical_source, dict):
        canonical_source = {}
        blockers.append("u0_canonical_source_census_missing")
    if not isinstance(accepted_evidence, dict):
        accepted_evidence = {}
        blockers.append("u0_accepted_evidence_not_an_object")
    source_observed_at = str(canonical_source.get("generated_at_utc") or "")
    try:
        parsed_observed_at = datetime.fromisoformat(
            source_observed_at.replace("Z", "+00:00")
        )
        if parsed_observed_at.tzinfo is None or parsed_observed_at.utcoffset() is None:
            raise ValueError("timezone missing")
    except ValueError:
        blockers.append("u0_source_census_observation_time_invalid")
    try:
        repository_namespace_sha256 = canonical_sha256(
            source_repository_namespace(canonical_source)
        )
    except Exception:
        repository_namespace_sha256 = ""
        blockers.append("u0_source_census_repository_namespace_invalid")
    if accepted_evidence.get("source_observed_at_utc") != source_observed_at:
        blockers.append("u0_source_observation_not_exact_accepted_artifact")
    if accepted_evidence.get("repository_namespace_sha256") != (
        repository_namespace_sha256
    ):
        blockers.append("u0_repository_namespace_not_exact_accepted_artifact")
    if census.get("source_observed_at_utc") != source_observed_at:
        blockers.append("u0_recovery_source_observation_mismatch")
    if census.get("repository_namespace_sha256") != repository_namespace_sha256:
        blockers.append("u0_recovery_repository_namespace_mismatch")
    if (
        canonical_artifact.get("source_observed_at_utc") != source_observed_at
        or canonical_artifact.get("repository_namespace_sha256")
        != repository_namespace_sha256
        or canonical_artifact.get("live_repository_namespace_sha256")
        != repository_namespace_sha256
    ):
        blockers.append("u0_live_repository_namespace_not_current")
    if (
        accepted_evidence.get("schema_version")
        != gate["accepted_evidence_schema_version"]
    ):
        blockers.append("u0_accepted_evidence_schema_mismatch")
    if accepted_evidence.get("repository") != gate["repository"]:
        blockers.append("u0_accepted_evidence_repository_mismatch")
    if accepted_evidence.get("audit_default_branch") != gate["default_branch"]:
        blockers.append("u0_accepted_evidence_default_branch_mismatch")
    if (
        accepted_evidence.get("workflow_identity")
        != gate["accepted_evidence_workflow_identity"]
    ):
        blockers.append("u0_accepted_evidence_workflow_mismatch")
    if str(accepted_evidence.get("recovery_census_sha256") or "").lower() != (
        canonical_sha256(census)
    ):
        blockers.append("u0_census_not_exact_accepted_artifact")
    source_sha256 = canonical_sha256(canonical_source)
    if str(accepted_evidence.get("source_census_sha256") or "").lower() != (
        source_sha256
    ):
        blockers.append("u0_source_census_not_exact_accepted_artifact")
    if str(census.get("source_census_sha256") or "").lower() != source_sha256:
        blockers.append("u0_recovery_source_census_hash_mismatch")
    for evidence_key, gate_key in (
        ("recovery_contract_sha256", "accepted_u0_recovery_contract_sha256"),
        ("acceptance_contract_sha256", "accepted_u0_acceptance_contract_sha256"),
    ):
        if str(accepted_evidence.get(evidence_key) or "").lower() != str(
            gate.get(gate_key) or ""
        ).lower():
            blockers.append(f"u0_{evidence_key}_mismatch")
    if str(census.get("recovery_contract_sha256") or "").lower() != str(
        gate.get("accepted_u0_recovery_contract_sha256") or ""
    ).lower():
        blockers.append("u0_recovery_contract_hash_mismatch")
    if str(census.get("source_inventory_sha256") or "").lower() != str(
        accepted_evidence.get("source_inventory_sha256") or ""
    ).lower():
        blockers.append("u0_source_inventory_hash_mismatch")
    for key, value in (
        ("source_inventory_sha256", census.get("source_inventory_sha256")),
        ("source_census_sha256", census.get("source_census_sha256")),
        ("recovery_contract_sha256", census.get("recovery_contract_sha256")),
    ):
        if not SHA256_RE.fullmatch(str(value or "").lower()):
            blockers.append(f"u0_recovery_hash_invalid:{key}")
    audit_sha = str(census.get("audit_default_branch_sha") or "").lower()
    if str(accepted_evidence.get("audit_default_branch_sha") or "").lower() != audit_sha:
        blockers.append("u0_accepted_evidence_audit_sha_mismatch")
    current_sha = git_head().lower()
    accepted_default_sha = git_default_branch_sha()
    try:
        current_inventory_sha256 = git_json_blob_canonical_sha256(
            current_sha, gate["source_inventory_path"]
        )
        accepted_inventory_git_blob_sha256 = git_blob_sha256(
            audit_sha, gate["source_inventory_path"]
        )
        current_inventory_git_blob_sha256 = git_blob_sha256(
            current_sha, gate["source_inventory_path"]
        )
    except Exception:
        current_inventory_sha256 = ""
        accepted_inventory_git_blob_sha256 = ""
        current_inventory_git_blob_sha256 = ""
        blockers.append("u0_current_runner_inventory_git_blob_unreadable")
    accepted_inventory_sha256 = str(
        accepted_evidence.get("source_inventory_sha256") or ""
    ).lower()
    if (
        current_inventory_sha256 != accepted_inventory_sha256
        or str(census.get("source_inventory_sha256") or "").lower()
        != current_inventory_sha256
    ):
        blockers.append("u0_source_inventory_not_current_runner_git_blob")
    if current_inventory_git_blob_sha256 != accepted_inventory_git_blob_sha256:
        blockers.append("u0_source_inventory_git_blob_changed_since_acceptance")
    if not FULL_SHA_RE.fullmatch(audit_sha):
        blockers.append("u0_census_audit_sha_invalid")
    else:
        if audit_sha != accepted_default_sha:
            blockers.append("u0_census_audit_sha_not_current_default_branch")
        if not git_is_ancestor(audit_sha, current_sha):
            blockers.append("u0_census_audit_sha_not_ancestor_of_runner")
    if str(canonical_source.get("audit_default_branch_sha") or "").lower() != (
        audit_sha
    ):
        blockers.append("u0_source_census_audit_sha_mismatch")
    if canonical_source.get("schema_version") != "run287-u0-v2-github-census-v1":
        blockers.append("u0_source_census_schema_mismatch")
    source = canonical_source.get("source_contract")
    if not isinstance(source, dict):
        source = {}
        blockers.append("u0_source_census_contract_missing")
    for key in (
        "branch_payload_sha256",
        "pull_request_payload_sha256",
        "normalized_branch_rows_sha256",
        "normalized_pull_request_rows_sha256",
    ):
        if not SHA256_RE.fullmatch(str(source.get(key) or "").lower()):
            blockers.append(f"u0_source_census_hash_invalid:{key}")
    if (
        source.get("metadata_only") is not True
        or source.get("fullrun_executed") is not False
        or source.get("production_or_live_mutated") is not False
        or source.get("champion_changed") is not False
    ):
        blockers.append("u0_source_census_safety_mismatch")
    branches = canonical_source.get("branches")
    pull_requests = canonical_source.get("pull_requests")
    if not isinstance(branches, list) or not isinstance(pull_requests, list):
        blockers.append("u0_source_census_normalized_records_missing")
        branches = []
        pull_requests = []
    if canonical_sha256(branches) != source.get("normalized_branch_rows_sha256"):
        blockers.append("u0_source_census_normalized_branch_hash_mismatch")
    if canonical_sha256(pull_requests) != source.get(
        "normalized_pull_request_rows_sha256"
    ):
        blockers.append("u0_source_census_normalized_pr_hash_mismatch")
    master_rows = [
        row
        for row in branches
        if isinstance(row, dict) and row.get("name") == gate["default_branch"]
    ]
    if (
        len(master_rows) != 1
        or str(master_rows[0].get("head_sha") or "").lower() != audit_sha
        or master_rows[0].get("ancestry") != "IDENTICAL_TO_AUDIT_HEAD"
    ):
        blockers.append("u0_source_census_default_branch_record_mismatch")
    recovery_safety = census.get("safety")
    required_recovery_safety = {
        "metadata_only": True,
        "fullrun_allowed": False,
        "target_order_ledger_mutation_allowed": False,
        "production_or_live_trading_allowed": False,
        "automatic_promotion_allowed": False,
        "acceptance_gate_migration_allowed_by_this_contract": False,
    }
    if recovery_safety != required_recovery_safety:
        blockers.append("u0_recovery_safety_mismatch")
    summary = census.get("summary")
    if not isinstance(summary, dict):
        summary = {}
        blockers.append("u0_census_summary_missing")
    if summary.get("historical_experiment_census_complete") is not True:
        blockers.append("u0_historical_experiment_census_incomplete")
    if summary.get("historical_challenger_preregistration_ready") is not True:
        blockers.append("u0_historical_challenger_preregistration_not_ready")
    if summary.get("historical_challenger_allowed") is not False:
        blockers.append("u0_recovery_prematurely_authorized_challenger")
    if census.get("census_completion_blockers") != []:
        blockers.append("u0_census_completion_blockers_not_empty")
    if sorted(census.get("acceptance_migration_blockers") or []) != sorted(
        gate["required_recovery_migration_blockers"]
    ):
        blockers.append("u0_recovery_migration_blockers_mismatch")
    trial_floor = summary.get("conservative_historical_trial_count_lower_bound")
    if (
        type(trial_floor) is not int
        or trial_floor
        < gate["minimum_conservative_historical_trial_count_lower_bound"]
        or accepted_evidence.get(
            "conservative_historical_trial_count_lower_bound"
        )
        != trial_floor
    ):
        blockers.append("u0_conservative_historical_trial_floor_invalid")
    if (
        accepted_evidence.get("historical_experiment_census_complete") is not True
        or accepted_evidence.get(
            "historical_challenger_preregistration_ready"
        )
        is not True
        or accepted_evidence.get(
            "historical_challenger_research_fit_allowed"
        )
        is not True
        or accepted_evidence.get("historical_broker_backtest_allowed") is not False
        or accepted_evidence.get("legacy_result_promotion_allowed") is not False
        or accepted_evidence.get("promotion_blockers") != []
        or accepted_evidence.get("target_order_ledger_mutation_allowed") is not False
        or accepted_evidence.get("production_or_live_trading_allowed") is not False
        or accepted_evidence.get("automatic_promotion_allowed") is not False
        or accepted_evidence.get("fullrun_allowed") is not False
    ):
        blockers.append("u0_accepted_evidence_not_approved")
    return sorted(set(blockers))


def required_columns(contract: Mapping[str, Any]) -> list[str]:
    required = set(contract["data_policy"]["required_identity_columns"])
    for horizon in HORIZONS:
        spec = contract["horizons"][str(horizon)]
        if float(spec["score_weight"]) > 0.0:
            required.update(contract["features"][str(horizon)])
            required.update(
                spec[key]
                for key in (
                    "stock_return",
                    "benchmark_return",
                    "stock_label_end",
                    "benchmark_label_end",
                )
            )
    return sorted(required)


def input_readiness(frame: pd.DataFrame, contract: Mapping[str, Any]) -> list[str]:
    blockers: list[str] = []
    missing = sorted(set(required_columns(contract)) - set(frame.columns))
    if missing:
        blockers.append("feature_store_missing_required_columns:" + ",".join(missing))
    if frame.empty:
        return ["feature_store_empty"]
    feature_dates = (
        pd.to_datetime(frame["feature_date"], errors="coerce")
        if "feature_date" in frame.columns
        else pd.Series(pd.NaT, index=frame.index, dtype="datetime64[ns]")
    )
    for horizon in HORIZONS:
        spec = contract["horizons"][str(horizon)]
        if float(spec["score_weight"]) <= 0.0:
            continue
        for feature in contract["features"][str(horizon)]:
            if feature in frame.columns:
                numeric = pd.to_numeric(frame[feature], errors="coerce").replace(
                    [np.inf, -np.inf], np.nan
                )
                if numeric.notna().sum() == 0:
                    blockers.append(
                        f"selection_feature_unusable:{horizon}:{feature}"
                    )
                elif (
                    numeric.notna()
                    .groupby(feature_dates)
                    .sum()
                    .eq(0)
                    .any()
                ):
                    blockers.append(
                        f"selection_feature_unusable_on_decision_date:"
                        f"{horizon}:{feature}"
                    )
        for key in (
            "stock_return",
            "benchmark_return",
            "stock_label_end",
            "benchmark_label_end",
        ):
            column = spec[key]
            if column in frame.columns and frame[column].notna().sum() == 0:
                blockers.append(f"label_provenance_empty:{column}")
    return sorted(set(blockers))


def _rank_group(values: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(values, errors="coerce")
    if numeric.notna().sum() < 2 or numeric.nunique(dropna=True) < 2:
        return pd.Series(0.5, index=values.index, dtype=float)
    return numeric.rank(pct=True, method="average").fillna(0.5).clip(0.0, 1.0)


def expected_nyse_label_ends(
    feature_dates: pd.Series, horizon: int
) -> pd.Series:
    dates = pd.to_datetime(feature_dates, errors="coerce").dt.normalize()
    out = pd.Series(pd.NaT, index=feature_dates.index, dtype="datetime64[ns]")
    valid_dates = dates.dropna().drop_duplicates().sort_values()
    if valid_dates.empty:
        return out
    sessions = NYSE.valid_days(
        start_date=valid_dates.min() - pd.Timedelta(days=7),
        end_date=valid_dates.max() + pd.Timedelta(days=max(60, horizon * 3)),
    ).tz_localize(None).normalize()
    mapping: dict[pd.Timestamp, pd.Timestamp] = {}
    for decision in valid_dates:
        future = sessions[sessions > decision]
        if len(future) > horizon:
            # Canonical labels enter on the first session after the decision
            # and measure `horizon` price intervals, ending at future[horizon].
            mapping[pd.Timestamp(decision)] = pd.Timestamp(future[horizon])
    return dates.map(mapping)


def project_price63_next_close_labels(candidates: list[dict], price_sets: list[dict],
                                     *, training_cutoff: str) -> dict[str, Any]:
    """Project supplied close observations into realized 63-interval labels.

    This explicit H1 API never authenticates Source/PIT, fits a model, issues ER,
    or changes the immutable V1 contract. Hashes below are supplied references,
    not a substitute for the public Reader's independent training admission.
    Missing/immature observations retain their candidate and UNKNOWN outcome.
    """
    def need(condition, reason):
        if not condition:
            raise ValueError("price63_h1:" + reason)

    def stamp(value):
        need(type(value) is str and len(value) <= 40, "clock_format")
        return _v2_h1_aware_stamp(value)

    def identity(value):
        return (type(value) is str and len(value) <= 200
                and V2_H1_ID_RE.fullmatch(value) is not None)

    def digest(value):
        return type(value) is str and SHA256_RE.fullmatch(value) is not None

    cutoff = stamp(training_cutoff)
    need(cutoff <= _v2_h1_observed_at(), "future_training_cutoff")
    need(type(candidates) is list and 0 < len(candidates) <= 512, "candidate_budget")
    need(type(price_sets) is list and len(price_sets) <= 64, "price_set_budget")
    kinds = {"SPLIT_ADJUSTED_CLOSE": "PRICE_RETURN",
             "DIVIDEND_REINVESTED_TOTAL_RETURN_INDEX": "TOTAL_RETURN",
             "PROVIDER_ADJUSTED_CLOSE_PROXY": "PROVIDER_CLOSE_PROXY_RETURN"}
    set_fields = {"security_id", "issuer_id", "generation_sha256", "row_set_sha256",
                  "price_basis", "return_kind", "currency", "bars"}
    candidate_fields = {"security_id", "benchmark_security_id", "benchmark_identity", "feature_session",
                        "decision_at", "feature_available_at", "feature_sha256", "selection_status"}
    sources, total_bars, supplied_days = {}, 0, set()
    # Validate complete supplied structures before any outcome is projected.
    for source in price_sets:
        need(type(source) is dict and set(source) == set_fields, "price_set_fields")
        security = source["security_id"]
        need(identity(security) and identity(source["issuer_id"]), "security_identity")
        need(security not in sources, "duplicate_security")
        need(digest(source["generation_sha256"]) and digest(source["row_set_sha256"]), "source_hash")
        need(type(source["price_basis"]) is str and source["price_basis"] in kinds
             and source["return_kind"] == kinds[source["price_basis"]],
             "basis_return_kind")
        need(type(source["currency"]) is str and re.fullmatch(r"[A-Z]{3}", source["currency"]) is not None,
             "currency")
        bars = source["bars"]
        need(type(bars) is list and len(bars) <= 10000, "bar_budget")
        total_bars += len(bars)
        need(total_bars <= 50000, "total_bar_budget")
        indexed, previous = {}, None
        for bar in bars:
            need(type(bar) is dict and set(bar) == {"session", "close", "available_at", "row_sha256"},
                 "bar_fields")
            need(type(bar["session"]) is str and V2_H1_DAY_RE.fullmatch(bar["session"]) is not None,
                 "bar_session_format")
            day = pd.Timestamp(bar["session"])
            need(day.strftime("%Y-%m-%d") == bar["session"], "bar_session_format")
            supplied_days.add(day)
            need(previous is None or day > previous, "bar_grid_order_or_duplicate")
            need(digest(bar["row_sha256"]), "bar_hash")
            # Values remain untrusted until used; a missing close is UNKNOWN,
            # not zero or a reason to delete this security from the denominator.
            value = bar["close"]
            try:
                valid_close = value is None or (type(value) in (int, float)
                                                and math.isfinite(value) and value > 0)
            except OverflowError:
                valid_close = False
            need(valid_close, "nonpositive_or_nonfinite_close")
            available = None if bar["available_at"] is None else stamp(bar["available_at"])
            indexed[day] = (bar, available)
            previous = day
        sources[security] = (source, indexed)

    if supplied_days:
        first_day, last_day = min(supplied_days), max(supplied_days)
        need((last_day - first_day).days <= 10000, "calendar_span_budget")
        valid_days = set(NYSE.valid_days(start_date=first_day, end_date=last_day).tz_localize(None).normalize())
        need(supplied_days <= valid_days, "non_nyse_price_session")

    prepared, seen, close_times = [], set(), {}
    for candidate in candidates:
        need(type(candidate) is dict and set(candidate) == candidate_fields, "candidate_fields")
        security, benchmark = candidate["security_id"], candidate["benchmark_security_id"]
        need(identity(security) and identity(benchmark) and security != benchmark, "candidate_identity")
        need(candidate["benchmark_identity"] == "SPY", "benchmark_identity")
        need(digest(candidate["feature_sha256"]), "feature_hash")
        need(type(candidate["selection_status"]) is str and candidate["selection_status"]
             in ("SELECTED", "NOT_SELECTED", "UNKNOWN"), "selection_status")
        day = _v2_h1_nyse_day(candidate["feature_session"])
        decision, feature_available = stamp(candidate["decision_at"]), stamp(candidate["feature_available_at"])
        need(feature_available <= decision <= cutoff, "feature_availability_or_decision")
        need(_v2_h1_last_completed_nyse_session(decision) == day, "feature_not_completed_decision_session")
        feature_close = pd.Timestamp(NYSE.schedule(start_date=day, end_date=day)["market_close"].iloc[0])
        need(feature_available >= feature_close, "feature_available_before_nyse_close")
        key = (security, day)
        need(key not in seen, "duplicate_candidate")
        seen.add(key)
        end = expected_nyse_label_ends(pd.Series([day]), 63).iloc[0]
        need(pd.notna(end), "exact_end_unavailable")
        schedule = NYSE.schedule(start_date=day + pd.Timedelta(days=1), end_date=end)
        grid = pd.DatetimeIndex(schedule.index).tz_localize(None).normalize()
        need(len(grid) == 64 and grid[-1] == end, "exact_grid_unavailable")
        for session, close in zip(grid, schedule["market_close"]):
            close_times[session] = pd.Timestamp(close).tz_convert("UTC")
        prepared.append((candidate, decision, grid))

    records = []
    for candidate, decision, grid in prepared:
        security, benchmark = candidate["security_id"], candidate["benchmark_security_id"]
        reasons, used, returns, source_refs = [], [], {}, {}
        pair = [sources.get(name) for name in (security, benchmark)]
        if any(item is None for item in pair):
            reasons.append("PRICE_SOURCE_MISSING")
        else:
            first, second = pair[0][0], pair[1][0]
            if any(first[name] != second[name] for name in ("price_basis", "return_kind", "currency")):
                reasons.append("STOCK_BENCHMARK_BASIS_OR_CURRENCY_MISMATCH")
        latest_available, complete_observations = None, 0
        for role, security_id in (("stock", security), ("benchmark", benchmark)):
            item = sources.get(security_id)
            if item is None:
                used.extend(dict(role=role, session=session.date().isoformat(), observation=None) for session in grid)
                continue
            source, indexed = item
            source_refs[role] = {name: source[name] for name in set_fields - {"bars"}}
            prices = []
            for session in grid:
                found = indexed.get(session)
                if found is None:
                    reasons.append(role.upper() + "_REQUIRED_SESSION_MISSING")
                    used.append(dict(role=role, session=session.date().isoformat(), observation=None))
                    continue
                bar, available = found
                used.append(dict(role=role, **bar))
                if bar["close"] is None or available is None:
                    reasons.append(role.upper() + "_OBSERVATION_UNKNOWN")
                    continue
                if available < close_times[session]:
                    reasons.append(role.upper() + "_AVAILABLE_BEFORE_NYSE_CLOSE")
                    continue
                latest_available = max(latest_available or available, available)
                prices.append(bar["close"])
                complete_observations += 1
            if len(prices) == 64:
                value = prices[-1] / prices[0] - 1.0
                if math.isfinite(value):
                    returns[role] = value
                else:
                    reasons.append(role.upper() + "_RETURN_NONFINITE")
        if latest_available is None or latest_available >= cutoff:
            reasons.append("LABEL_NOT_MATURE_STRICTLY_BEFORE_TRAINING_CUTOFF")
        reasons = sorted(set(reasons))
        ready = not reasons and set(returns) == {"stock", "benchmark"}
        records.append(dict(**candidate, entry_session=grid[0].date().isoformat(),
            exit_session=grid[-1].date().isoformat(), horizon_nyse_intervals=63,
            status="SUPPLIED_REALIZED_LABEL_CONSISTENT" if ready else "UNKNOWN_BLOCKED_LABEL",
            blockers=reasons, source_refs=source_refs, used_grid=used,
            used_grid_sha256=canonical_sha256(used),
            label_available_at=(latest_available.isoformat()
                                if complete_observations == 128 and latest_available is not None else None),
            realized_stock_return=returns.get("stock") if ready else None,
            realized_benchmark_return=returns.get("benchmark") if ready else None,
            realized_excess_return=returns["stock"] - returns["benchmark"] if ready else None,
            source_pit_authenticated=False, training_authorized=False, A5_eligible_input=False))
    return dict(schema_version="run287-price63-next-close-supplied-label-v1",
                scope="H1_REALIZED_LABEL_PROJECTION_NOT_SOURCE_OR_TRAINING_ADMISSION",
                training_cutoff=cutoff.isoformat(), denominator_rows=len(records),
                consistent_rows=sum(row["status"] == "SUPPLIED_REALIZED_LABEL_CONSISTENT" for row in records),
                model_fit_allowed=False, validated_er_available=False, A5_eligible_input=False,
                records=records)


# PRICE_ONLY_63_V1 is opt-in through the functions below, never the V1 CLI.
# Literal bytes + digest prevent a caller from silently changing this research arm.
PRICE63_H2_PROFILE_JSON = r'''{"currency":"USD","downside_target":"REALIZED_STOCK_RETURN_LE_ZERO","entry_rule":"NEXT_NYSE_CLOSE","experiment_family":"RUN287_PRICE_ONLY_63_V1_FIXED_R86","feature_clock_policy":{"actual_artifact_clocks":"CREATED_LE_AVAILABLE_LE_OBSERVED_LE_TRAINING_CUTOFF_LE_RUNTIME_OBSERVED","historical_input_available_at":"H1_FEATURE_AVAILABLE_AT_STRICTLY_CAUSAL_SUPPLIED_FIELD_NOT_SOURCE_PIT","modes":["ORIGINAL_ASOF","RECONSTRUCTED_ASOF"],"reconstructed_asof":"EXACT_HISTORICAL_DECISION_RECONSTRUCTION_NOT_HISTORICAL_ARTIFACT_EXISTENCE"},"feature_definitions":{"realized_vol_20s":"sample_std(ddof=1,20 split_close simple daily returns)*sqrt(252)","return_120s":"split_close[t]/split_close[t-120]-1","return_20s":"split_close[t]/split_close[t-20]-1","return_60s":"split_close[t]/split_close[t-60]-1"},"financial_inputs_required":false,"formal_training_admission_issued":false,"horizon_nyse_intervals":63,"internal_validation":{"calibration_produced":false,"comparisons":["EXCESS_MSE_VS_MATURE_TRAIN_ONLY_MEAN","DOWNSIDE_BRIER_VS_MATURE_TRAIN_ONLY_FREQUENCY"],"formal_validation_produced":false,"outcome_selected_windows_allowed":false,"rule":"EXPANDING_WALK_FORWARD_EVERY_DECLARED_DECISION_IN_SUPPLIED_COHORT"},"missing_policy":"RETAIN_UNKNOWN_NO_IMPUTATION","model":{"logistic_c":0.1,"long_history_weight":0.7,"minimum_training_decision_dates":4,"minimum_training_rows":200,"parameter_search_allowed":false,"random_seed":2870805,"recent_history_months":36,"recent_history_weight":0.3,"ridge_alpha":10},"price_basis":"SPLIT_ADJUSTED_CLOSE","profile_id":"PRICE_ONLY_63_V1","purge_and_windows":{"embargo_applies_to":"TRAIN_FEATURE_SESSION_AT_OR_BEFORE_63RD_PRIOR_NYSE_SESSION","embargo_nyse_sessions":63,"label_available_strictly_before_decision":true,"label_exit_session_strictly_before_test_session":true},"schema_version":"run287-price-only-63-profile-v1","scope":"PRIVATE_GROSS_RESEARCH_PROTOTYPE_ONLY","target":"REALIZED_STOCK_RETURN_MINUS_SPY_SAME_64_CLOSE_GRID"}'''
PRICE63_H2_PROFILE_SHA256 = "d810126b3dc65ddda9fd1935ebf5782179fddaf1d54fa06a554fcbb7c0e4c567"
PRICE63_H2_CANDIDATE_FIELDS = (
    "security_id", "benchmark_security_id", "benchmark_identity", "feature_session",
    "decision_at", "feature_available_at", "feature_sha256", "selection_status",
)


def price63_h2_profile() -> dict[str, Any]:
    return validate_price63_h2_profile(json.loads(PRICE63_H2_PROFILE_JSON))


def validate_price63_h2_profile(profile: Mapping[str, Any]) -> dict[str, Any]:
    try:
        valid = isinstance(profile, Mapping) and canonical_sha256(dict(profile)) == PRICE63_H2_PROFILE_SHA256
    except (TypeError, ValueError, OverflowError):
        valid = False
    if not valid:
        raise ValueError("price63_h2:immutable_profile")
    # Return an isolated copy, not a mutable module-global contract.
    return json.loads(PRICE63_H2_PROFILE_JSON)


def bind_price63_h2_inputs(feature_rows: list[dict], price_sets: list[dict], *,
                          training_cutoff: str, profile: Mapping[str, Any]) -> dict[str, Any]:
    """Bind supplied feature values to the H1 projector; authenticate no Source.

    feature_sha256 hashes this supplied values map. The artifact ref retains
    actual immutable bytes and availability; feature_reconstruction separates
    real artifact clocks from supplied historical input availability in H1.
    RECONSTRUCTED_ASOF does not assert the artifact existed at that past time.
    Original price/source refs and actual Source availability are not rewritten;
    formal training still needs independent original-source admission/replay.
    """
    fixed = validate_price63_h2_profile(profile)
    names = list(fixed["feature_definitions"])
    cutoff = _v2_h1_aware_stamp(training_cutoff)
    observed = _v2_h1_observed_at()
    if cutoff > observed:
        raise ValueError("price63_h2:future_training_cutoff")
    if type(feature_rows) is not list or not 0 < len(feature_rows) <= 512:
        raise ValueError("price63_h2:feature_row_budget")
    candidates, values = [], []
    for row in feature_rows:
        if type(row) is not dict or set(row) != set(PRICE63_H2_CANDIDATE_FIELDS) | {
                "features", "feature_artifact_ref", "feature_reconstruction"}:
            raise ValueError("price63_h2:feature_row_fields")
        features, ref = row["features"], row["feature_artifact_ref"]
        if type(features) is not dict or set(features) != set(names):
            raise ValueError("price63_h2:feature_names")
        for value in features.values():
            try:
                finite = value is None or (type(value) in (int, float) and math.isfinite(value))
            except OverflowError:
                finite = False
            if not finite:
                raise ValueError("price63_h2:nonfinite_feature")
        if row["feature_sha256"] != canonical_sha256(features):
            raise ValueError("price63_h2:feature_values_hash")
        if (type(ref) is not dict or set(ref) != {"artifact_id", "sha256", "available_at"}
                or type(ref["artifact_id"]) is not str or not 0 < len(ref["artifact_id"]) <= 512
                or type(ref["sha256"]) is not str or SHA256_RE.fullmatch(ref["sha256"]) is None):
            raise ValueError("price63_h2:feature_artifact_ref")
        lineage = row["feature_reconstruction"]
        if (type(lineage) is not dict or set(lineage) != {"mode", "reconstructed_asof",
                "artifact_created_at", "artifact_observed_at"}
                or lineage["mode"] not in ("ORIGINAL_ASOF", "RECONSTRUCTED_ASOF")):
            raise ValueError("price63_h2:feature_reconstruction_schema")
        created = _v2_h1_aware_stamp(lineage["artifact_created_at"])
        artifact_available = _v2_h1_aware_stamp(ref["available_at"])
        artifact_observed = _v2_h1_aware_stamp(lineage["artifact_observed_at"])
        if not created <= artifact_available <= artifact_observed <= cutoff <= observed:
            raise ValueError("price63_h2:actual_feature_artifact_clock")
        historical_decision = _v2_h1_aware_stamp(row["decision_at"])
        if lineage["mode"] == "RECONSTRUCTED_ASOF":
            if _v2_h1_aware_stamp(lineage["reconstructed_asof"]) != historical_decision:
                raise ValueError("price63_h2:reconstruction_asof_mismatch")
        elif lineage["reconstructed_asof"] is not None or artifact_available > historical_decision:
            raise ValueError("price63_h2:original_feature_not_available_asof")
        candidates.append({name: row[name] for name in PRICE63_H2_CANDIDATE_FIELDS})
        values.append(json.loads(canonical_bytes({"features": features, "feature_artifact_ref": ref,
                                                    "feature_reconstruction": lineage})))
    # Reproject actual supplied observations: caller-supplied label values are
    # not accepted, and the exact original H1 availability/grid checks remain.
    labels = project_price63_next_close_labels(candidates, price_sets, training_cutoff=training_cutoff)
    records = []
    for label, value in zip(labels["records"], values):
        record = dict(label, **value)
        reasons = list(label["blockers"])
        if any(value["features"][name] is None for name in names):
            reasons.append("PRICE_FEATURE_UNKNOWN")
        for ref in label["source_refs"].values():
            if ref["price_basis"] != fixed["price_basis"] or ref["currency"] != fixed["currency"]:
                reasons.append("PROFILE_PRICE_BASIS_OR_CURRENCY")
        record["input_blockers"] = sorted(set(reasons))
        records.append(record)
    return dict(schema_version="run287-price63-h2-bound-inputs-v1",
                profile_sha256=PRICE63_H2_PROFILE_SHA256,
                input_sha256=canonical_sha256(dict(feature_rows=feature_rows, price_sets=price_sets,
                                                   training_cutoff=training_cutoff)),
                training_cutoff=labels["training_cutoff"], denominator_rows=len(records), records=records,
                source_pit_authenticated=False, training_authorized=False, u0_admission_issued=False,
                financial_admission_issued=False, validated_er_available=False, A5_eligible_input=False)


def project_price63_h2_predictions(feature_rows: list[dict], price_sets: list[dict], *,
                                    training_cutoff: str, profile: Mapping[str, Any],
                                    fit_guard=None) -> dict[str, Any]:
    """I/O-free, gross research orchestration, not a formal training entrypoint.

    The external owner must authenticate a separate finite research fit scope.
    A callback here is only a boundary hook, never public Reader/U0 admission.
    Each kernel has at most two fits. The owner must separately account for
    actual fits/failures, enforce process limits, and retain experiment history.
    No label on a prediction's own row is read by its prediction calculation.
    """
    fixed = validate_price63_h2_profile(profile)
    bound = bind_price63_h2_inputs(feature_rows, price_sets, training_cutoff=training_cutoff, profile=fixed)
    if not callable(fit_guard):
        raise ValueError("price63_h2:external_fit_guard_required")
    names = list(fixed["feature_definitions"])
    frame_rows, output = [], []
    for index, row in enumerate(bound["records"]):
        features_complete = all(row["features"][name] is not None for name in names)
        profile_compatible = (set(row["source_refs"]) == {"stock", "benchmark"}
                              and "PROFILE_PRICE_BASIS_OR_CURRENCY" not in row["input_blockers"])
        frame_rows.append(dict(row_index=index, feature_date=pd.Timestamp(row["feature_session"]),
            decision_at=_v2_h1_aware_stamp(row["decision_at"]),
            exit_session=pd.Timestamp(row["exit_session"]),
            label_available_at=(None if row["label_available_at"] is None else
                                _v2_h1_aware_stamp(row["label_available_at"])),
            features_complete=features_complete, profile_compatible=profile_compatible,
            label_ready=row["status"] == "SUPPLIED_REALIZED_LABEL_CONSISTENT",
            y_excess=row["realized_excess_return"],
            y_downside=(None if row["realized_stock_return"] is None else
                        int(row["realized_stock_return"] <= 0)), **row["features"]))
        output.append(dict(security_id=row["security_id"], benchmark_security_id=row["benchmark_security_id"],
            feature_session=row["feature_session"], decision_at=row["decision_at"],
            entry_session=row["entry_session"], exit_session=row["exit_session"],
            selection_status=row["selection_status"], feature_sha256=row["feature_sha256"],
            feature_artifact_ref=row["feature_artifact_ref"],
            feature_reconstruction=row["feature_reconstruction"], used_grid_sha256=row["used_grid_sha256"],
            source_refs=row["source_refs"], input_blockers=row["input_blockers"],
            status="UNKNOWN_PRICE_FEATURE" if not features_complete else "UNKNOWN_TRAINING_HISTORY",
            predicted_gross_excess_return=None, uncalibrated_downside_probability=None))
    frame = pd.DataFrame(frame_rows)
    frame["label_available_at"] = pd.to_datetime(frame["label_available_at"], utc=True)
    dates = sorted(frame["feature_date"].unique())
    cutoffs = nyse_embargo_cutoffs([pd.Timestamp(day) for day in dates], 63)
    audits, kernel_calls, kernel_completed_calls = [], 0, 0

    def training_binding(part, target):
        rows = []
        for index in part["row_index"]:
            row = bound["records"][int(index)]
            rows.append(dict(row_index=int(index), security_id=row["security_id"],
                feature_session=row["feature_session"], decision_at=row["decision_at"],
                feature_available_at=row["feature_available_at"], features=row["features"],
                feature_sha256=row["feature_sha256"], feature_artifact_ref=row["feature_artifact_ref"],
            feature_reconstruction=row["feature_reconstruction"],
                source_refs=row["source_refs"], used_grid_sha256=row["used_grid_sha256"],
                label_available_at=row["label_available_at"], target_column=target,
                target_value=(row["realized_excess_return"] if target == "y_excess" else
                              int(row["realized_stock_return"] <= 0))))
        return dict(input_sha256=bound["input_sha256"], target_column=target, rows=len(rows),
                    decision_sessions=int(part["feature_date"].nunique()),
                    row_indices=[int(index) for index in part["row_index"]],
                    feature_and_label_rows_sha256=canonical_sha256(rows))

    def guard(event, decision_at=None, kind=None, fit_upper_bound=0, **details):
        # The owner must durably retain BEFORE_KERNEL reservations, completed
        # receipts and failures. This hook neither measures estimator fits nor
        # authenticates Source/U0. Isolate callback bytes from the local audit.
        payload = dict(event=event, profile_sha256=PRICE63_H2_PROFILE_SHA256,
                       experiment_family=fixed["experiment_family"], input_sha256=bound["input_sha256"],
                       decision_at=decision_at, kernel=kind, fit_upper_bound=fit_upper_bound, **details)
        if fit_guard(json.loads(canonical_bytes(payload))) is not True:
            raise ValueError("price63_h2:external_fit_scope_refused")

    guard("BEFORE_ANY_FIT")
    for decision_at, group in frame.groupby("decision_at", sort=True):
        day = pd.Timestamp(group["feature_date"].iloc[0])
        cutoff = cutoffs.get(day)
        test = group[group["features_complete"] & group["profile_compatible"]].copy()
        eligible = frame.iloc[0:0].copy()
        if cutoff is not None:
            eligible = frame[frame["features_complete"] & frame["profile_compatible"] & frame["label_ready"]
                & frame["feature_date"].le(cutoff) & frame["exit_session"].lt(day)
                & frame["label_available_at"].notna() & frame["label_available_at"].lt(decision_at)].copy()
        recent = eligible[eligible["feature_date"].ge(
            day - pd.DateOffset(months=fixed["model"]["recent_history_months"]))].copy()
        ready = (not test.empty and all(len(part) >= fixed["model"]["minimum_training_rows"]
            and part["feature_date"].nunique() >= fixed["model"]["minimum_training_decision_dates"]
            and part["y_downside"].nunique() == 2 for part in (eligible, recent)))
        audit = dict(decision_at=decision_at.isoformat(), feature_session=day.date().isoformat(),
            embargo_cutoff=None if cutoff is None else cutoff.date().isoformat(),
            training_rows=len(eligible), recent_training_rows=len(recent), prediction_rows=0,
            training_indices_sha256=canonical_sha256(eligible["row_index"].tolist()),
            max_training_label_available_at=(None if eligible.empty else
                                             eligible["label_available_at"].max().isoformat()),
            status="INSUFFICIENT_MATURE_TRAINING_OR_TWO_CLASSES", kernels={})
        if ready:
            for kernel, target, helper in (("ridge_excess_pair", "y_excess", fit_regression_pair),
                                            ("logistic_downside_pair", "y_downside", fit_classifier_pair)):
                bindings = dict(train=training_binding(eligible, target),
                                recent=training_binding(recent, target))
                test_binding = dict(row_indices=[int(index) for index in test["row_index"]],
                    feature_rows_sha256=canonical_sha256([dict(
                        security_id=bound["records"][int(index)]["security_id"],
                        feature_session=bound["records"][int(index)]["feature_session"],
                        feature_sha256=bound["records"][int(index)]["feature_sha256"],
                        feature_artifact_ref=bound["records"][int(index)]["feature_artifact_ref"],
                        feature_reconstruction=bound["records"][int(index)]["feature_reconstruction"])
                        for index in test["row_index"]]))
                guard("BEFORE_KERNEL", decision_at.isoformat(), kernel, 2,
                      status="RESERVED_BEFORE_KERNEL", training_bindings=bindings,
                      prediction_binding=test_binding)
                kernel_calls += 1
                model_metadata = None
                kernel_stage = "ESTIMATOR_PAIR"
                try:
                    fitted = helper(eligible, recent, test, names, target, fixed)
                    kernel_stage = "RETURN_VALIDATION"
                    if fitted is None:
                        raise ValueError("price63_h2:kernel_readiness_inconsistent")
                    if not isinstance(fitted, tuple) or len(fitted) != 3 or type(fitted[2]) is not dict:
                        raise ValueError("price63_h2:kernel_metadata_required")
                    # Preserve all returned scaler/coefficients/fit provenance;
                    # reject non-JSON/nonfinite metadata rather than erase it.
                    model_metadata = json.loads(json.dumps(fitted[2], allow_nan=False, sort_keys=True))
                    predicted, disagreement = np.asarray(fitted[0], dtype=float), np.asarray(fitted[1], dtype=float)
                    if (predicted.shape != (len(test),) or disagreement.shape != (len(test),)
                            or not np.isfinite(predicted).all() or not np.isfinite(disagreement).all()):
                        raise ValueError("price63_h2:nonfinite_or_misaligned_prediction")
                    if target == "y_downside" and not ((predicted >= 0) & (predicted <= 1)).all():
                        raise ValueError("price63_h2:probability_bounds")
                    receipt = dict(kernel=kernel, status="COMPLETED_UNVALIDATED_RESEARCH_KERNEL",
                        training_bindings=bindings, prediction_binding=test_binding,
                        model_metadata=model_metadata, model_metadata_sha256=canonical_sha256(model_metadata),
                        prediction_values_sha256=canonical_sha256(predicted.tolist()),
                        pair_disagreement=disagreement.tolist(), estimator_fit_attempt_upper_bound=2,
                        actual_estimator_fit_attempts=None, actual_estimator_fit_completions=None)
                    audit["kernels"][kernel] = receipt
                    kernel_completed_calls += 1
                    # Full private receipt, not just its hash: the owner can
                    # preserve parameters even if later output serialization fails.
                    kernel_stage = "AFTER_KERNEL_OWNER_HOOK"
                    guard("AFTER_KERNEL", decision_at.isoformat(), kernel,
                          completed_kernel_receipt=receipt, completed_kernel_sha256=canonical_sha256(receipt))
                except Exception as exc:
                    guard("KERNEL_FAILED", decision_at.isoformat(), kernel,
                          failure_class=type(exc).__name__, failure_stage=kernel_stage,
                          kernel_return_preserved=kernel in audit["kernels"], training_bindings=bindings,
                          prediction_binding=test_binding, retained_model_metadata=model_metadata,
                          completed_kernel_receipt=audit["kernels"].get(kernel),
                          actual_estimator_fit_attempts=None, actual_estimator_fit_completions=None,
                          reservation_retained=True)
                    raise
                field = ("predicted_gross_excess_return" if target == "y_excess" else
                         "uncalibrated_downside_probability")
                for index, value in zip(test["row_index"], predicted):
                    output[index][field] = float(value)
            for index in test["row_index"]:
                output[index]["status"] = "GROSS_RESEARCH_PREDICTION_UNVALIDATED"
            audit.update(prediction_rows=len(test), status="GROSS_RESEARCH_PREDICTION_UNVALIDATED")
        for index in group[~group["profile_compatible"]]["row_index"]:
            output[index]["status"] = "UNKNOWN_PROFILE_PRICE_BASIS"
        audits.append(audit)
    guard("BEFORE_RETURN")
    return dict(schema_version="run287-price63-h2-gross-research-v1", profile=fixed,
                profile_sha256=PRICE63_H2_PROFILE_SHA256, experiment_family=fixed["experiment_family"],
                input_sha256=bound["input_sha256"], training_cutoff=bound["training_cutoff"],
                denominator_rows=len(output), prediction_rows=sum(
                    row["status"] == "GROSS_RESEARCH_PREDICTION_UNVALIDATED" for row in output),
                kernel_calls=kernel_calls, kernel_completed_calls=kernel_completed_calls,
                fit_attempt_upper_bound=2 * kernel_calls, actual_estimator_fit_attempts=None,
                actual_estimator_fit_completions=None, fit_counts_require_external_owner_wrapper=True,
                records=output, audit=audits, gross_only=True, unvalidated=True,
                calibration_produced=False, formal_validation_produced=False, net_costs_applied=False,
                source_pit_authenticated=False, training_authorized=False, u0_admission_issued=False,
                financial_admission_issued=False, formal_A3_complete=False, validated_er_available=False,
                A5_eligible_input=False, accepted_registry_written=False, fullrun_executed=False)


def prepare_frame(frame: pd.DataFrame, contract: Mapping[str, Any]) -> pd.DataFrame:
    blockers = input_readiness(frame, contract)
    if blockers:
        raise ValueError(";".join(blockers))
    out = frame.copy()
    out["feature_date"] = pd.to_datetime(out["feature_date"], errors="coerce").dt.normalize()
    out["rebalance_date"] = pd.to_datetime(out["rebalance_date"], errors="coerce").dt.normalize()
    if out[["feature_date", "rebalance_date"]].isna().any().any():
        raise ValueError("invalid feature or rebalance date")
    if not out["feature_date"].eq(out["rebalance_date"]).all():
        raise ValueError("feature_date and rebalance_date identity mismatch")
    if out["ticker"].isna().any():
        raise ValueError("null ticker in feature store")
    if out["sector"].isna().any():
        raise ValueError("null sector in feature store")
    out["ticker"] = out["ticker"].astype(str).str.strip().str.upper().str.replace(".", "-", regex=False)
    out["sector"] = out["sector"].astype(str).str.strip()
    if out["ticker"].eq("").any():
        raise ValueError("empty ticker in feature store")
    if out["sector"].eq("").any():
        raise ValueError("empty sector in feature store")
    benchmark_identity = out["benchmark_identity"].astype(str).str.strip().str.upper()
    benchmark_source = out["benchmark_source"].astype(str).str.strip().str.upper()
    expected_benchmark = str(contract["data_policy"]["canonical_benchmark"]).upper()
    expected_source = str(
        contract["data_policy"]["canonical_benchmark_source"]
    ).upper()
    if not benchmark_identity.eq(expected_benchmark).all():
        raise ValueError("benchmark identity provenance mismatch")
    if not benchmark_source.eq(expected_source).all():
        raise ValueError("benchmark source provenance mismatch")
    out["benchmark_identity"] = benchmark_identity
    out["benchmark_source"] = benchmark_source
    if out.duplicated(["feature_date", "ticker"]).any():
        raise ValueError("duplicate feature_date/ticker rows")

    all_features = sorted(
        name
        for name in {
            feature
            for horizon in HORIZONS
            for feature in contract["features"][str(horizon)]
        }
        if name in out.columns
        and pd.to_numeric(out[name], errors="coerce")
        .replace([np.inf, -np.inf], np.nan)
        .notna()
        .any()
    )
    for name in all_features:
        out[f"xrank__{name}"] = out.groupby("feature_date", group_keys=False)[name].transform(_rank_group)
    for horizon in HORIZONS:
        spec = contract["horizons"][str(horizon)]
        if float(spec["score_weight"]) <= 0.0:
            for key in ("stock_return", "benchmark_return"):
                if spec[key] not in out.columns:
                    out[spec[key]] = np.nan
            for key in ("stock_label_end", "benchmark_label_end"):
                if spec[key] not in out.columns:
                    out[spec[key]] = pd.NaT
        stock = pd.to_numeric(out[spec["stock_return"]], errors="coerce").replace(
            [np.inf, -np.inf], np.nan
        )
        benchmark = pd.to_numeric(
            out[spec["benchmark_return"]], errors="coerce"
        ).replace([np.inf, -np.inf], np.nan)
        stock_end = pd.to_datetime(out[spec["stock_label_end"]], errors="coerce").dt.normalize()
        benchmark_end = pd.to_datetime(out[spec["benchmark_label_end"]], errors="coerce").dt.normalize()
        if float(spec["score_weight"]) > 0.0:
            raw_columns = [
                out[spec["stock_return"]],
                out[spec["benchmark_return"]],
                out[spec["stock_label_end"]],
                out[spec["benchmark_label_end"]],
            ]
            raw_present = [
                column.notna() & column.astype(str).str.strip().ne("")
                for column in raw_columns
            ]
            parsed_present = [
                stock.notna(),
                benchmark.notna(),
                stock_end.notna(),
                benchmark_end.notna(),
            ]
            if any(
                raw.ne(parsed).any()
                for raw, parsed in zip(raw_present, parsed_present)
            ):
                raise ValueError(f"unparseable required label provenance:{horizon}")
            present_count = sum(mask.astype(int) for mask in parsed_present)
            if present_count.between(1, 3).any():
                raise ValueError(f"partial required label provenance:{horizon}")
        if benchmark.groupby(out["feature_date"]).nunique(dropna=True).gt(1).any():
            raise ValueError(f"benchmark return is not unique by decision:{horizon}")
        if benchmark_end.groupby(out["feature_date"]).nunique(dropna=True).gt(1).any():
            raise ValueError(f"benchmark label end is not unique by decision:{horizon}")
        complete = stock.notna() & benchmark.notna() & stock_end.notna() & benchmark_end.notna()
        if stock_end.loc[complete].ne(benchmark_end.loc[complete]).any():
            raise ValueError(f"stock/benchmark label end mismatch:{horizon}")
        if (
            stock_end.where(complete)
            .groupby(out["feature_date"])
            .nunique(dropna=True)
            .gt(1)
            .any()
        ):
            raise ValueError(f"mixed cross-sectional label end dates:{horizon}")
        expected_end = expected_nyse_label_ends(out["feature_date"], horizon)
        if stock_end.loc[complete].ne(expected_end.loc[complete]).any():
            raise ValueError(f"label end is not exact NYSE horizon:{horizon}")
        row_available = pd.concat([stock_end, benchmark_end], axis=1).max(axis=1).where(complete)
        # All cross-sectional targets for one decision mature together.
        available = row_available.groupby(out["feature_date"]).transform("max").where(complete)
        absolute = stock.where(complete)
        excess = (stock - benchmark).where(complete)
        sector_size = absolute.groupby(
            [out["feature_date"], out["sector"]]
        ).transform("count")
        sector_mean = absolute.groupby([out["feature_date"], out["sector"]]).transform("mean")
        sector_neutral = (absolute - sector_mean).where(
            complete
            & sector_size.ge(int(contract["target_contract"]["minimum_sector_cross_section"]))
        )
        out[f"label_available_at_{horizon}d"] = available
        out[f"y_absolute_{horizon}d"] = absolute
        out[f"y_benchmark_excess_{horizon}d"] = excess
        out[f"y_sector_neutral_{horizon}d"] = sector_neutral
        out[f"y_downside_{horizon}d"] = absolute.le(0.0).where(complete)
        feature_names = contract["features"][str(horizon)]
        available_features = [name for name in feature_names if name in out.columns]
        out[f"feature_coverage_{horizon}d"] = (
            out[available_features].notna().mean(axis=1)
            if len(available_features) == len(feature_names)
            else 0.0
        )
    return out.sort_values(["feature_date", "ticker"]).reset_index(drop=True)


def nyse_embargo_cutoffs(
    decision_dates: list[pd.Timestamp], embargo_sessions: int
) -> dict[pd.Timestamp, pd.Timestamp | None]:
    if not decision_dates:
        return {}
    start = min(decision_dates) - pd.Timedelta(days=max(730, embargo_sessions * 3))
    end = max(decision_dates) + pd.Timedelta(days=7)
    sessions = NYSE.valid_days(start_date=start, end_date=end).tz_localize(None).normalize()
    out: dict[pd.Timestamp, pd.Timestamp | None] = {}
    for raw_date in decision_dates:
        decision = pd.Timestamp(raw_date).normalize()
        prior = sessions[sessions < decision]
        out[decision] = (
            pd.Timestamp(prior[-embargo_sessions]).normalize()
            if len(prior) >= embargo_sessions
            else None
        )
    return out


def _standardize_fit(
    train_x: np.ndarray, test_x: np.ndarray
) -> tuple[np.ndarray, np.ndarray, StandardScaler]:
    scaler = StandardScaler()
    scaled_train = scaler.fit_transform(train_x)
    scaled_test = scaler.transform(test_x)
    return scaled_train, scaled_test, scaler


def fit_regression_pair(
    train: pd.DataFrame,
    recent: pd.DataFrame,
    test: pd.DataFrame,
    feature_columns: list[str],
    target_column: str,
    contract: Mapping[str, Any],
) -> tuple[np.ndarray, np.ndarray, dict[str, Any]] | None:
    minimum_rows = int(contract["model"]["minimum_training_rows"])
    minimum_dates = int(contract["model"]["minimum_training_decision_dates"])
    train = train.dropna(subset=[target_column])
    recent = recent.dropna(subset=[target_column])
    if (
        len(train) < minimum_rows
        or len(recent) < minimum_rows
        or train["feature_date"].nunique() < minimum_dates
        or recent["feature_date"].nunique() < minimum_dates
    ):
        return None

    def one_fit(source: pd.DataFrame) -> tuple[np.ndarray, dict[str, Any]]:
        x = source[feature_columns].to_numpy(dtype=float)
        test_x = test[feature_columns].to_numpy(dtype=float)
        scaled_x, scaled_test, scaler = _standardize_fit(x, test_x)
        model = Ridge(
            alpha=float(contract["model"]["ridge_alpha"]),
            fit_intercept=True,
        )
        model.fit(scaled_x, source[target_column].to_numpy(dtype=float))
        return model.predict(scaled_test), {
            "intercept": float(model.intercept_),
            "coefficients": {
                feature_columns[index]: float(model.coef_[index])
                for index in range(len(feature_columns))
            },
            "scaler_mean": {
                feature_columns[index]: float(scaler.mean_[index])
                for index in range(len(feature_columns))
            },
            "scaler_scale": {
                feature_columns[index]: float(scaler.scale_[index])
                for index in range(len(feature_columns))
            },
            "training_rows": len(source),
            "training_dates": int(source["feature_date"].nunique()),
        }

    long_prediction, long_model = one_fit(train)
    recent_prediction, recent_model = one_fit(recent)
    long_weight = float(contract["model"]["long_history_weight"])
    recent_weight = float(contract["model"]["recent_history_weight"])
    blended = long_weight * long_prediction + recent_weight * recent_prediction
    return blended, np.abs(long_prediction - recent_prediction), {
        "long_history": long_model,
        "recent_36_month": recent_model,
    }


def fit_classifier_pair(
    train: pd.DataFrame,
    recent: pd.DataFrame,
    test: pd.DataFrame,
    feature_columns: list[str],
    target_column: str,
    contract: Mapping[str, Any],
) -> tuple[np.ndarray, np.ndarray, dict[str, Any]] | None:
    minimum_rows = int(contract["model"]["minimum_training_rows"])
    minimum_dates = int(contract["model"]["minimum_training_decision_dates"])
    train = train.dropna(subset=[target_column]).copy()
    recent = recent.dropna(subset=[target_column]).copy()
    if (
        len(train) < minimum_rows
        or len(recent) < minimum_rows
        or train["feature_date"].nunique() < minimum_dates
        or recent["feature_date"].nunique() < minimum_dates
        or train[target_column].nunique() != 2
        or recent[target_column].nunique() != 2
    ):
        return None

    def one_fit(source: pd.DataFrame) -> tuple[np.ndarray, dict[str, Any]]:
        x = source[feature_columns].to_numpy(dtype=float)
        test_x = test[feature_columns].to_numpy(dtype=float)
        scaled_x, scaled_test, scaler = _standardize_fit(x, test_x)
        model = LogisticRegression(
            C=float(contract["model"]["logistic_c"]),
            class_weight="balanced",
            max_iter=1200,
            random_state=int(contract["model"]["random_seed"]),
        )
        model.fit(scaled_x, source[target_column].astype(int).to_numpy())
        return model.predict_proba(scaled_test)[:, 1], {
            "intercept": float(model.intercept_[0]),
            "coefficients": {
                feature_columns[index]: float(model.coef_[0, index])
                for index in range(len(feature_columns))
            },
            "scaler_mean": {
                feature_columns[index]: float(scaler.mean_[index])
                for index in range(len(feature_columns))
            },
            "scaler_scale": {
                feature_columns[index]: float(scaler.scale_[index])
                for index in range(len(feature_columns))
            },
            "training_rows": len(source),
            "training_dates": int(source["feature_date"].nunique()),
        }

    long_prediction, long_model = one_fit(train)
    recent_prediction, recent_model = one_fit(recent)
    long_weight = float(contract["model"]["long_history_weight"])
    recent_weight = float(contract["model"]["recent_history_weight"])
    blended = long_weight * long_prediction + recent_weight * recent_prediction
    return blended, np.abs(long_prediction - recent_prediction), {
        "long_history": long_model,
        "recent_36_month": recent_model,
    }


def walk_forward_predictions(
    prepared: pd.DataFrame,
    contract: Mapping[str, Any],
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    full_start = pd.Timestamp(contract["purge_and_windows"]["full_start"])
    dates = [
        pd.Timestamp(value).normalize()
        for value in sorted(prepared["feature_date"].dropna().unique())
        if pd.Timestamp(value) >= full_start
    ]
    embargo_sessions = int(contract["purge_and_windows"]["embargo_nyse_sessions"])
    cutoffs = nyse_embargo_cutoffs(dates, embargo_sessions)
    prediction_parts: list[pd.DataFrame] = []
    audit_rows: list[dict[str, Any]] = []
    latest_models: dict[str, Any] = {}
    latest_date = max(dates) if dates else None

    for decision in dates:
        test = prepared[prepared["feature_date"].eq(decision)].copy()
        cutoff = cutoffs.get(decision)
        if cutoff is None:
            for horizon in HORIZONS:
                audit_rows.append(
                    {
                        "decision_date": decision,
                        "horizon": horizon,
                        "status": "BLOCKED_EMBARGO_HISTORY",
                        "embargo_cutoff": None,
                        "training_rows": 0,
                    }
                )
            continue
        date_output = test[["feature_date", "rebalance_date", "ticker", "sector"]].copy()
        selection_horizons_ready = True
        selection_candidate_eligible = pd.Series(True, index=test.index, dtype=bool)
        decision_models: dict[str, Any] = {}
        for horizon in HORIZONS:
            selection_required = float(
                contract["horizons"][str(horizon)]["score_weight"]
            ) > 0.0
            scoring_sector_eligible = test.groupby("sector")["ticker"].transform(
                "size"
            ).ge(int(contract["target_contract"]["minimum_sector_cross_section"]))
            if selection_required:
                selection_candidate_eligible &= scoring_sector_eligible
            feature_columns = [
                f"xrank__{name}" for name in contract["features"][str(horizon)]
            ]
            available_col = f"label_available_at_{horizon}d"
            missing_feature_columns = [
                column for column in feature_columns if column not in prepared.columns
            ]
            if missing_feature_columns:
                if selection_required:
                    raise RuntimeError(
                        "required selection rank features missing:"
                        + ",".join(missing_feature_columns)
                    )
                audit_rows.append(
                    {
                        "decision_date": decision,
                        "horizon": horizon,
                        "status": "UNAVAILABLE_TIMING_ONLY_MISSING_FEATURES",
                        "embargo_cutoff": cutoff,
                        "training_rows": 0,
                        "missing_feature_columns": missing_feature_columns,
                        "scoring_sector_eligible_rows": int(scoring_sector_eligible.sum()),
                        "scoring_sector_ineligible_rows": int((~scoring_sector_eligible).sum()),
                    }
                )
                for column in (
                    "expected_absolute",
                    "expected_benchmark_excess",
                    "expected_sector_neutral",
                    "expected_alpha",
                    "downside_probability",
                    "model_disagreement",
                ):
                    date_output[f"{column}_{horizon}d"] = np.nan
                date_output[f"feature_coverage_{horizon}d"] = test[
                    f"feature_coverage_{horizon}d"
                ].to_numpy()
                for target_kind in TARGET_KINDS:
                    date_output[f"realized_{target_kind}_{horizon}d"] = test[
                        f"y_{target_kind}_{horizon}d"
                    ].to_numpy()
                date_output[f"realized_downside_{horizon}d"] = test[
                    f"y_downside_{horizon}d"
                ].to_numpy()
                date_output[f"label_available_at_{horizon}d"] = test[
                    available_col
                ].to_numpy()
                decision_models[str(horizon)] = {
                    "status": "UNAVAILABLE_TIMING_ONLY_MISSING_FEATURES",
                    "missing_feature_columns": missing_feature_columns,
                }
                continue
            eligible = prepared[
                prepared["feature_date"].le(cutoff)
                & prepared[available_col].notna()
                & prepared[available_col].lt(decision)
            ].copy()
            recent_start = decision - pd.DateOffset(
                months=int(contract["model"]["recent_history_months"])
            )
            recent = eligible[eligible["feature_date"].ge(recent_start)].copy()
            models: dict[str, Any] = {}
            target_results: dict[str, tuple[np.ndarray, np.ndarray, dict[str, Any]]] = {}
            horizon_ready = True
            for target_kind in TARGET_KINDS:
                target_column = f"y_{target_kind}_{horizon}d"
                fitted = fit_regression_pair(
                    eligible,
                    recent,
                    test,
                    feature_columns,
                    target_column,
                    contract,
                )
                if fitted is None:
                    horizon_ready = False
                    break
                target_results[target_kind] = fitted
                models[target_kind] = fitted[2]
            classifier = None
            if horizon_ready:
                classifier = fit_classifier_pair(
                    eligible,
                    recent,
                    test,
                    feature_columns,
                    f"y_downside_{horizon}d",
                    contract,
                )
                if classifier is None:
                    horizon_ready = False
            if not horizon_ready or classifier is None:
                audit_rows.append(
                    {
                        "decision_date": decision,
                        "horizon": horizon,
                        "status": (
                            "BLOCKED_INSUFFICIENT_TRAINING"
                            if selection_required
                            else "UNAVAILABLE_TIMING_ONLY_INSUFFICIENT_TRAINING"
                        ),
                        "embargo_cutoff": cutoff,
                        "training_rows": len(eligible),
                        "training_dates": int(eligible["feature_date"].nunique()),
                        "recent_training_rows": len(recent),
                        "max_training_feature_date": eligible["feature_date"].max() if not eligible.empty else None,
                        "max_label_available_at": eligible[available_col].max() if not eligible.empty else None,
                        "scoring_sector_eligible_rows": int(scoring_sector_eligible.sum()),
                        "scoring_sector_ineligible_rows": int((~scoring_sector_eligible).sum()),
                    }
                )
                if selection_required:
                    selection_horizons_ready = False
                    break
                for column in (
                    "expected_absolute",
                    "expected_benchmark_excess",
                    "expected_sector_neutral",
                    "expected_alpha",
                    "downside_probability",
                    "model_disagreement",
                ):
                    date_output[f"{column}_{horizon}d"] = np.nan
                date_output[f"feature_coverage_{horizon}d"] = test[
                    f"feature_coverage_{horizon}d"
                ].to_numpy()
                for target_kind in TARGET_KINDS:
                    date_output[f"realized_{target_kind}_{horizon}d"] = test[
                        f"y_{target_kind}_{horizon}d"
                    ].to_numpy()
                date_output[f"realized_downside_{horizon}d"] = test[
                    f"y_downside_{horizon}d"
                ].to_numpy()
                date_output[f"label_available_at_{horizon}d"] = test[
                    available_col
                ].to_numpy()
                decision_models[str(horizon)] = {
                    "status": "UNAVAILABLE_TIMING_ONLY_INSUFFICIENT_TRAINING",
                    "features": [
                        name.removeprefix("xrank__") for name in feature_columns
                    ],
                }
                continue
            benchmark_mix = float(
                contract["target_contract"]["benchmark_sector_mix"]["benchmark_excess"]
            )
            sector_mix = float(
                contract["target_contract"]["benchmark_sector_mix"]["sector_neutral"]
            )
            expected_alpha = (
                benchmark_mix * target_results["benchmark_excess"][0]
                + sector_mix * target_results["sector_neutral"][0]
            )
            disagreement = (
                benchmark_mix * target_results["benchmark_excess"][1]
                + sector_mix * target_results["sector_neutral"][1]
            )
            downside_probability = classifier[0]
            date_output[f"expected_absolute_{horizon}d"] = target_results["absolute"][0]
            date_output[f"expected_benchmark_excess_{horizon}d"] = target_results["benchmark_excess"][0]
            date_output[f"expected_sector_neutral_{horizon}d"] = target_results["sector_neutral"][0]
            date_output[f"expected_alpha_{horizon}d"] = expected_alpha
            date_output[f"downside_probability_{horizon}d"] = downside_probability
            date_output[f"model_disagreement_{horizon}d"] = disagreement
            date_output[f"feature_coverage_{horizon}d"] = test[f"feature_coverage_{horizon}d"].to_numpy()
            for target_kind in TARGET_KINDS:
                date_output[f"realized_{target_kind}_{horizon}d"] = test[f"y_{target_kind}_{horizon}d"].to_numpy()
            date_output[f"realized_downside_{horizon}d"] = test[f"y_downside_{horizon}d"].to_numpy()
            date_output[f"label_available_at_{horizon}d"] = test[available_col].to_numpy()
            models["downside"] = classifier[2]
            models["features"] = [
                name.removeprefix("xrank__") for name in feature_columns
            ]
            decision_models[str(horizon)] = models
            audit_rows.append(
                {
                    "decision_date": decision,
                    "horizon": horizon,
                    "status": "FIT_PIT_PURGED",
                    "embargo_cutoff": cutoff,
                    "training_rows": len(eligible),
                    "training_dates": int(eligible["feature_date"].nunique()),
                    "recent_training_rows": len(recent),
                    "recent_training_dates": int(recent["feature_date"].nunique()),
                    "max_training_feature_date": eligible["feature_date"].max(),
                    "max_label_available_at": eligible[available_col].max(),
                    "label_strictly_before_decision": bool(eligible[available_col].max() < decision),
                    "training_feature_on_or_before_embargo": bool(eligible["feature_date"].max() <= cutoff),
                    "feature_set_sha256": canonical_sha256(models["features"]),
                    "scoring_sector_eligible_rows": int(scoring_sector_eligible.sum()),
                    "scoring_sector_ineligible_rows": int((~scoring_sector_eligible).sum()),
                }
            )
        if not selection_horizons_ready:
            continue
        date_output = date_output.loc[selection_candidate_eligible].copy()
        if date_output.empty:
            audit_rows.append(
                {
                    "decision_date": decision,
                    "horizon": "selection",
                    "status": "BLOCKED_NO_SECTOR_NEUTRAL_ELIGIBLE_CANDIDATES",
                    "training_rows": 0,
                }
            )
            continue
        selection_horizons = [
            horizon
            for horizon in HORIZONS
            if float(contract["horizons"][str(horizon)]["score_weight"]) > 0.0
        ]
        horizon_alpha = sum(
            float(contract["horizons"][str(horizon)]["score_weight"])
            * date_output[f"expected_alpha_{horizon}d"]
            for horizon in selection_horizons
        )
        downside = sum(
            float(contract["horizons"][str(horizon)]["score_weight"])
            * date_output[f"downside_probability_{horizon}d"]
            for horizon in selection_horizons
        )
        disagreement = sum(
            float(contract["horizons"][str(horizon)]["score_weight"])
            * date_output[f"model_disagreement_{horizon}d"]
            for horizon in selection_horizons
        )
        date_output["expected_alpha_gross"] = horizon_alpha
        date_output["weighted_downside_probability"] = downside
        date_output["weighted_model_disagreement"] = disagreement
        date_output["entry_timing_score"] = (
            date_output["expected_alpha_21d"]
            - float(contract["score"]["downside_probability_penalty"])
            * date_output["downside_probability_21d"]
            - float(contract["score"]["long_recent_disagreement_penalty"])
            * date_output["model_disagreement_21d"]
        )
        date_output["expected_return_score"] = (
            horizon_alpha
            - float(contract["score"]["downside_probability_penalty"]) * downside
            - float(contract["score"]["long_recent_disagreement_penalty"]) * disagreement
        )
        date_output["expected_return_rank"] = date_output["expected_return_score"].rank(
            ascending=False, method="first"
        )
        date_output["research_only"] = True
        prediction_parts.append(date_output)
        if latest_date is not None and decision == latest_date:
            latest_models = {
                "decision_date": decision,
                "horizons": decision_models,
            }
    predictions = (
        pd.concat(prediction_parts, ignore_index=True)
        if prediction_parts
        else pd.DataFrame()
    )
    return predictions, pd.DataFrame(audit_rows), latest_models


def _metric_block(
    frame: pd.DataFrame,
    prediction_column: str,
    realized_column: str,
) -> dict[str, Any]:
    valid = frame.dropna(subset=[prediction_column, realized_column]).copy()
    if valid.empty:
        return {
            "rows": 0,
            "decision_dates": 0,
            "mean_monthly_spearman_ic": None,
            "positive_ic_share": None,
            "top_bottom_realized_spread": None,
            "rmse": None,
            "sign_hit_rate": None,
        }
    monthly_ic: list[float] = []
    spreads: list[float] = []
    for _, group in valid.groupby("feature_date"):
        if len(group) < 10 or group[prediction_column].nunique() < 2:
            continue
        ic = group[prediction_column].corr(group[realized_column], method="spearman")
        if pd.notna(ic):
            monthly_ic.append(float(ic))
        ranks = group[prediction_column].rank(pct=True, method="average")
        top = group.loc[ranks.ge(0.8), realized_column]
        bottom = group.loc[ranks.le(0.2), realized_column]
        if not top.empty and not bottom.empty:
            spreads.append(float(top.mean() - bottom.mean()))
    error = valid[prediction_column] - valid[realized_column]
    return {
        "rows": len(valid),
        "decision_dates": int(valid["feature_date"].nunique()),
        "mean_monthly_spearman_ic": float(np.mean(monthly_ic)) if monthly_ic else None,
        "positive_ic_share": float(np.mean(np.asarray(monthly_ic) > 0.0)) if monthly_ic else None,
        "top_bottom_realized_spread": float(np.mean(spreads)) if spreads else None,
        "rmse": float(np.sqrt(np.mean(np.square(error)))) if len(error) else None,
        "sign_hit_rate": float(
            np.mean(
                np.sign(valid[prediction_column].to_numpy())
                == np.sign(valid[realized_column].to_numpy())
            )
        ),
    }


def evaluate_predictions(
    predictions: pd.DataFrame, contract: Mapping[str, Any]
) -> dict[str, Any]:
    windows = {
        "full": (
            pd.Timestamp(contract["purge_and_windows"]["full_start"]),
            None,
        ),
        "oos2": (
            pd.Timestamp(contract["purge_and_windows"]["oos2_start"]),
            pd.Timestamp(contract["purge_and_windows"]["oos2_end"]),
        ),
        "oos": (
            pd.Timestamp(contract["purge_and_windows"]["oos_start"]),
            None,
        ),
    }
    result: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "metric_semantics": "cross_sectional_expected_return_diagnostics_not_portfolio_performance",
        "windows": {},
    }
    for name, (start, end) in windows.items():
        scoped = predictions[predictions["feature_date"].ge(start)].copy()
        if end is not None:
            scoped = scoped[scoped["feature_date"].le(end)].copy()
        horizon_rows: dict[str, Any] = {}
        for horizon in HORIZONS:
            horizon_rows[str(horizon)] = {
                target_kind: _metric_block(
                    scoped,
                    f"expected_{target_kind}_{horizon}d",
                    f"realized_{target_kind}_{horizon}d",
                )
                for target_kind in TARGET_KINDS
            }
            downside_valid = scoped.dropna(
                subset=[
                    f"downside_probability_{horizon}d",
                    f"realized_downside_{horizon}d",
                ]
            )
            horizon_rows[str(horizon)]["downside"] = {
                "rows": len(downside_valid),
                "brier_score": (
                    float(
                        np.mean(
                            np.square(
                                downside_valid[f"downside_probability_{horizon}d"].to_numpy(dtype=float)
                                - downside_valid[f"realized_downside_{horizon}d"].to_numpy(dtype=float)
                            )
                        )
                    )
                    if not downside_valid.empty
                    else None
                ),
            }
        result["windows"][name] = {
            "start": start,
            "end": end,
            "prediction_rows": len(scoped),
            "prediction_dates": int(scoped["feature_date"].nunique()),
            "horizons": horizon_rows,
            "composite_vs_realized_63d_benchmark_excess": _metric_block(
                scoped,
                "expected_return_score",
                "realized_benchmark_excess_63d",
            ),
        }
    return result


def public_latest_proposal(predictions: pd.DataFrame) -> pd.DataFrame:
    if predictions.empty:
        return pd.DataFrame(
            columns=[
                "feature_date",
                "ticker",
                "sector",
                "expected_return_score",
                "expected_return_rank",
                "expected_alpha_gross",
                "weighted_downside_probability",
                "weighted_model_disagreement",
                "research_only",
            ]
        )
    latest = predictions["feature_date"].max()
    forbidden = re.compile(r"^realized_|^label_available_at_|^y_")
    columns = [column for column in predictions.columns if not forbidden.search(column)]
    proposal = predictions.loc[predictions["feature_date"].eq(latest), columns].copy()
    return proposal.sort_values(
        ["expected_return_score", "ticker"], ascending=[False, True]
    ).reset_index(drop=True)


def blocked_artifacts(
    output_dir: Path,
    *,
    blockers: list[str],
    contract: Mapping[str, Any],
    inputs: Mapping[str, Any],
) -> dict[str, Any]:
    empty_predictions = pd.DataFrame()
    empty_predictions.to_csv(output_dir / "expected_return_predictions.csv", index=False)
    pd.DataFrame().to_csv(output_dir / "training_audit.csv", index=False)
    public_latest_proposal(empty_predictions).to_csv(
        output_dir / "latest_expected_return_proposal.csv", index=False
    )
    write_json(output_dir / "model_coefficients.json", {"status": BLOCKED_STATUS})
    write_json(
        output_dir / "expected_return_metrics.json",
        {
            "status": BLOCKED_STATUS,
            "metric_semantics": "not_computed",
            "blockers": blockers,
        },
    )
    summary = {
        "schema_version": SCHEMA_VERSION,
        "status": BLOCKED_STATUS,
        "family_id": contract["family_id"],
        "blockers": blockers,
        "historical_model_fit_executed": False,
        "historical_backtest_executed": False,
        "fullrun_executed": False,
        "target_books_written": False,
        "orders_generated": False,
        "portfolio_or_ledger_mutated": False,
        "automatic_promotion_allowed": False,
        "production_or_live_trading_enabled": False,
    }
    write_json(output_dir / "summary.json", summary)
    (output_dir / "report.md").write_text(
        "# Run287 expected-return challenger\n\n"
        f"Status: `{BLOCKED_STATUS}`\n\n"
        "Historical fit and backtest were not executed.\n\n"
        "## Blockers\n\n"
        + "\n".join(f"- `{item}`" for item in blockers)
        + "\n",
        encoding="utf-8",
    )
    write_json(
        output_dir / "source_manifest.json",
        {
            "schema_version": SCHEMA_VERSION,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "git_commit_sha": git_head(),
            "contract_sha256": canonical_sha256(contract),
            "inputs": inputs,
            "status": BLOCKED_STATUS,
            "historical_fit_executed": False,
        },
    )
    return summary


def _diagnostic_session_dates(values: pd.Series) -> pd.Series:
    """Read session labels in their recorded calendar, independently of clock offsets."""
    if pd.api.types.is_datetime64_any_dtype(values.dtype):
        return values.dt.tz_localize(None).dt.normalize()

    def session_day(value):
        if isinstance(value, str):
            try:
                return datetime.fromisoformat(value).date()
            except ValueError:
                return None
        if isinstance(value, (date, np.datetime64)) and pd.notna(value):
            return pd.Timestamp(value).date()
        return None

    return pd.to_datetime(values.map(session_day), errors="coerce")


def pre_fit_eligibility_diagnostics(frame, contract, *, decision, binding=None, reader_replay=False):
    """Count overlapping missing evidence on the whole feature-store denominator."""
    index = pd.RangeIndex(len(frame))
    frame = frame.reset_index(drop=True)
    dates = _diagnostic_session_dates(frame["feature_date"])
    frame["feature_date"] = dates
    tickers = frame["ticker"].astype("string").str.strip().str.upper().str.replace(".", "-", regex=False)
    has_key = (tickers.notna() & tickers.ne("") & dates.notna()).fillna(False)
    as_of = _v2_h1_last_completed_nyse_session(decision)
    within_cutoff = dates.le(as_of)
    bound_keys = set()
    if binding:
        bound_keys = {(row["feature_date"], row["ticker"]) for row in binding["labels"]}
    keys = list(zip(dates.dt.strftime("%Y-%m-%d"), tickers.fillna("")))
    bound_rows = pd.Series((key in bound_keys for key in keys), index=index, dtype=bool)
    verified_rows = bound_rows & reader_replay
    # Current V1 proof checks an original decision record, but does not
    # independently certify the complete historical selection universe.
    universe_rows = bound_rows & bool(binding and binding["universe_completeness_certified"])
    # These are coverage diagnostics. Feature nulls still follow the original
    # model's transform/eligibility rules.
    def numeric_values(raw):
        invalid_types = (bool, np.bool_, date, timedelta, np.datetime64, np.timedelta64)
        if pd.api.types.is_datetime64_any_dtype(raw.dtype) or pd.api.types.is_timedelta64_dtype(raw.dtype):
            numeric = pd.Series(np.nan, index=index)
        elif pd.api.types.is_numeric_dtype(raw.dtype) and not pd.api.types.is_bool_dtype(raw.dtype):
            numeric = raw
        else:
            values = raw.mask(raw.map(lambda value: isinstance(value, invalid_types)))
            numeric = pd.to_numeric(values, errors="coerce")
        return numeric.replace([np.inf, -np.inf], np.nan)

    features = {name for group in contract["features"].values() for name in group}
    returns = {spec[key] for spec in contract["horizons"].values() for key in ("stock_return", "benchmark_return")}
    endpoints = {spec[key] for spec in contract["horizons"].values() for key in ("stock_label_end", "benchmark_label_end")}
    for column in (features | returns).intersection(frame.columns):
        numeric = numeric_values(frame[column])
        frame[column] = numeric.where(numeric.ge(-1)) if column in returns else numeric
    for column in endpoints.intersection(frame.columns):
        frame[column] = _diagnostic_session_dates(frame[column])
    missing = pd.Series(False, index=index)

    def observed(column):
        return frame[column].notna() if column in frame else missing

    by_horizon = {}
    for horizon in HORIZONS:
        key = str(horizon)
        spec = contract["horizons"][key]
        missing_columns = [column for column in contract["features"][key] if column not in frame]
        feature_masks = {column: observed(column) for column in contract["features"][key]}
        feature_counts = {column: int(mask.sum()) for column, mask in feature_masks.items()}
        features_observed = pd.DataFrame(feature_masks, index=index).all(axis=1)
        mature = {(row["feature_date"], row["ticker"]) for row in (binding or {}).get("labels", [])
                  if row["horizon"] == horizon and row["training_eligible"]}
        mature_rows = pd.Series((key in mature for key in keys), index=index, dtype=bool)
        stock = observed(spec["stock_return"])
        benchmark = observed(spec["benchmark_return"])
        # A number in a research column is never proof of the required total-return basis.
        stock_end_col, spy_end_col = spec["stock_label_end"], spec["benchmark_label_end"]
        stock_end = observed(stock_end_col)
        spy_end = observed(spy_end_col)
        gates = {
            "security_identity_unverified": ~verified_rows,
            "point_in_time_universe_unverified": ~universe_rows,
            "filing_availability_or_pit_unverified": ~verified_rows,
            "required_feature_value_missing": ~features_observed,
            "stock_total_return_unverified": ~(stock & stock_end & mature_rows & verified_rows),
            "spy_total_return_unverified": ~(benchmark & spy_end & mature_rows & verified_rows),
            # Price endpoint replay does not certify the entire lifecycle history.
            "corporate_actions_or_delisting_unverified": pd.Series(True, index=index),
            "training_rights_unverified": ~verified_rows,
            "binding_or_independent_approval_unverified": ~verified_rows,
            "label_maturity_or_embargo_unverified": ~mature_rows,
            "invalid_or_outside_decision_scope": ~(has_key & within_cutoff),
        }
        matrix = pd.DataFrame(gates, index=index)
        counts = matrix.sum(axis=1)
        categories = list(gates)
        combinations = [{"reasons": [name for name, active in zip(categories, flags) if active],
                         "rows": int(count)}
                        for flags, count in matrix.value_counts(sort=False).items()]
        cohort = dates.loc[mature_rows]
        recent = cohort[cohort >= as_of - pd.DateOffset(months=contract["model"]["recent_history_months"])]
        min_rows = contract["model"]["minimum_training_rows"]
        min_dates = contract["model"]["minimum_training_decision_dates"]
        by_horizon[key] = {
            "rows_by_reason": {name: int(matrix[name].sum()) for name in categories},
            "rows_with_multiple_reasons": int(counts.gt(1).sum()),
            "rows_with_all_evidence": int(counts.eq(0).sum()),
            "rows_passing_pre_fit_checks_except_unsupported_proofs": int(
                (~matrix.drop(columns=["point_in_time_universe_unverified",
                                      "corporate_actions_or_delisting_unverified"]).any(axis=1)).sum()),
            "reason_combinations": combinations,
            "value_coverage": {"feature_nonmissing_rows": feature_counts, "complete_feature_rows": int(features_observed.sum()),
                               "missing_feature_columns": missing_columns,
                               "numeric_stock_return_rows": int(stock.sum()), "stock_endpoint_rows": int((stock & stock_end).sum()),
                               "numeric_spy_return_rows": int(benchmark.sum()), "spy_endpoint_rows": int((benchmark & spy_end).sum())},
            "pre_fit_metadata_maturity": {"rows": len(cohort), "decision_dates": cohort.nunique(),
                                          "recent_rows": len(recent), "recent_decision_dates": recent.nunique(),
                                          "minimum_rows": min_rows, "minimum_decision_dates": min_dates,
                                          "minimum_met": len(cohort) >= min_rows and cohort.nunique() >= min_dates,
                                          "recent_minimum_met": len(recent) >= min_rows and recent.nunique() >= min_dates},
        }
    return {"schema_version": "run287-pre-fit-eligibility-diagnostics-v1",
            "scope": "COVERAGE_AND_EXISTING_PROOF_OBSERVATION_ONLY", "decision_at": decision.isoformat(),
            "decision_session": as_of.date().isoformat(), "denominator_rows": len(frame),
            "distinct_tickers": int(tickers[has_key].nunique()), "distinct_decision_dates": int(dates.nunique()),
            "rows_outside_decision_session": int((dates.notna() & ~within_cutoff).sum()),
            "rows_without_ticker_date": int((~has_key).sum()), "by_horizon": by_horizon,
            "proofs_not_certified_by_current_v1_pre_fit": ["complete_point_in_time_universe",
                                                          "full_corporate_action_and_delisting_history"],
            "input_readiness_blockers": input_readiness(frame, contract),
            "model_fit_executed": False, "training_admission_granted": False}


def run_pre_fit_diagnostics(args, contract):
    decision = _v2_h1_aware_stamp(args.decision_at)
    _binding_need(decision <= _v2_h1_observed_at(), "future_decision")
    frame, checksum = read_pre_fit_feature_store(repo_path(args.feature_store), contract,
                                                 args.expected_feature_store_sha256, diagnostics_only=True)
    _binding_need({"feature_date", "ticker"} <= set(frame.columns), "diagnostic_denominator_keys")
    binding, replay = None, False
    gate = "NO_BINDING_SUPPLIED"
    if args.input_binding:
        try:
            _, binding = load_pre_fit_binding(args, contract)
            _binding_need(_binding_stamp(binding["decision_time"]) == decision, "diagnostic_binding_cutoff_mismatch")
            gate = "METADATA_VERIFIED_READER_NOT_REPLAYED"
        except (OSError, ValueError, KeyError, TypeError, ImportError, RecursionError, OverflowError) as exc:
            binding = None
            gate = "BINDING_BLOCKED:" + re.sub(r"[^A-Za-z0-9_.:,=-]+", "_", str(exc))[:180]
        if binding and args.reader_root:
            try:
                receipts = replay_pre_fit_training_sources(binding, args.reader_root)
                replay = (binding["schema"] in PRE_FIT_HISTORICAL_SCHEMAS and bool(receipts)
                          and bool(receipts[0].get("training_review_sha256")))
                gate = "REVIEWED_READER_REPLAY_VERIFIED" if replay else "NO_HISTORICAL_TRAINING_RELEASE"
            except (OSError, ValueError, KeyError, TypeError, ImportError, RecursionError, OverflowError) as exc:
                gate = "READER_BLOCKED:" + re.sub(r"[^A-Za-z0-9_.:,=-]+", "_", str(exc))[:180]
    result = pre_fit_eligibility_diagnostics(frame, contract, decision=decision, binding=binding, reader_replay=replay)
    result.update(feature_store_sha256=checksum, contract_sha256=EXPECTED_CONTRACT_SHA256,
                  binding_or_reader_result=gate, status="PREFIT_DIAGNOSTICS_COMPLETE")
    output = repo_path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    with (output / "pre_fit_eligibility_diagnostics.json").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n")
    return result


def run(args: argparse.Namespace) -> dict[str, Any]:
    if getattr(args, "calendar_exposure_audit", False):
        return run_calendar_exposure_audit(args)
    if getattr(args, "pre_fit_diagnostics_only", False):
        return run_pre_fit_diagnostics(args, validate_contract(read_json(repo_path(args.contract))))
    output_dir = repo_path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    contract_path = repo_path(args.contract)
    feature_store_path = repo_path(args.feature_store)
    contract = validate_contract(read_json(contract_path))
    bound_frame, binding_readiness = None, None
    binding_path = getattr(args, "input_binding", None)
    stock_family = getattr(args, "stock_leader_family", False)
    pre_fit_only = getattr(args, "pre_fit_only", False)
    if binding_path or stock_family or pre_fit_only:
        try:
            _binding_need(bool(binding_path), "stock_family_binding_required")
            bound_frame, binding_readiness = load_pre_fit_binding(args, contract)
            if pre_fit_only:
                # No GH namespace/U0 lookup, Reader, scaler, fit or predictions.
                write_json(output_dir / "pre_fit_readiness.json", binding_readiness)
                return binding_readiness
            _binding_need(bool(getattr(args, "reader_root", None)), "explicit_training_reader_root_required")
            binding_readiness["training_reader_replay"] = replay_pre_fit_training_sources(
                binding_readiness, args.reader_root)
        except (OSError, ValueError, KeyError, TypeError, ImportError, RecursionError, OverflowError) as exc:
            return blocked_artifacts(output_dir, blockers=["pre_fit_input_binding_blocked:" +
                re.sub(r"[^A-Za-z0-9_.:,=-]+", "_", str(exc))[:240]],
                contract=contract, inputs={"input_binding_scope": "METADATA_OR_TRAINING_REPLAY_REFUSED"})
    census_path = repo_path(args.u0_census)
    accepted_evidence_path = repo_path(getattr(args, "u0_accepted_evidence", ""))
    inputs = {
        "contract": fingerprint(contract_path),
        "u0_census": fingerprint(census_path),
        "u0_accepted_evidence": fingerprint(accepted_evidence_path),
        "feature_store": fingerprint(feature_store_path),
    }
    if binding_readiness is not None:
        inputs["pre_fit_input_binding"] = binding_readiness
    blockers: list[str] = []
    census: Any = None
    accepted_evidence: Any = None
    canonical_artifact: Any = None
    if not census_path.is_file():
        blockers.append("u0_census_missing")
    else:
        try:
            census = read_json(census_path)
        except Exception as exc:
            blockers.append(f"u0_census_unreadable:{type(exc).__name__}")
    if not accepted_evidence_path.is_file():
        blockers.append("u0_accepted_evidence_missing")
    else:
        try:
            accepted_evidence = read_json(accepted_evidence_path)
        except Exception as exc:
            blockers.append(
                f"u0_accepted_evidence_unreadable:{type(exc).__name__}"
            )
    artifact_id = getattr(args, "u0_accepted_artifact_id", None)
    if type(artifact_id) is not int or artifact_id <= 0:
        blockers.append("u0_accepted_artifact_id_missing_or_invalid")
    else:
        try:
            canonical_artifact = load_canonical_u0_artifact(
                artifact_id, contract
            )
            inputs["u0_canonical_artifact"] = {
                key: canonical_artifact.get(key)
                for key in (
                    "artifact_id",
                    "workflow_run_id",
                    "workflow_path",
                    "head_sha",
                    "artifact_digest",
                )
            }
        except Exception as exc:
            blockers.append(
                f"u0_canonical_artifact_unverified:{type(exc).__name__}"
            )
    if binding_readiness is not None and canonical_artifact is not None:
        registry_head = binding_readiness["training_reader_replay"][0].get("review_registry_head")
        if registry_head is not None and registry_head != canonical_artifact.get("head_sha"):
            blockers.append("historical_training_registry_u0_head_mismatch")
    if census is not None and accepted_evidence is not None:
        blockers.extend(
            u0_gate(census, accepted_evidence, canonical_artifact, contract)
        )
    trial_floor = (
        (census.get("summary") or {}).get(
            "conservative_historical_trial_count_lower_bound"
        )
        if isinstance(census, dict)
        else None
    )
    inputs["u0_conservative_historical_trial_count_lower_bound"] = trial_floor
    frame = pd.DataFrame() if bound_frame is None else bound_frame
    if bound_frame is not None:
        blockers.extend(input_readiness(frame, contract))
    elif not feature_store_path.is_file():
        blockers.append("feature_store_missing")
    else:
        try:
            frame = pd.read_parquet(feature_store_path)
            blockers.extend(input_readiness(frame, contract))
        except Exception as exc:
            blockers.append(f"feature_store_unreadable:{type(exc).__name__}")
    blockers = sorted(set(blockers))
    if blockers:
        return blocked_artifacts(
            output_dir,
            blockers=blockers,
            contract=contract,
            inputs=inputs,
        )

    try:
        prepared = prepare_frame(frame, contract)
        if binding_readiness is not None:
            # Use actual original availability, not merely the outcome session's
            # date, in the unchanged purge/embargo comparisons. Never restamp.
            apply_pre_fit_label_clocks(prepared, binding_readiness)
    except Exception as exc:
        detail = re.sub(r"[^A-Za-z0-9_.:,=-]+", "_", str(exc)).strip("_")
        return blocked_artifacts(
            output_dir,
            blockers=[
                f"feature_store_semantic_validation_failed:{type(exc).__name__}:"
                f"{detail[:240]}"
            ],
            contract=contract,
            inputs=inputs,
        )
    if binding_readiness is not None and binding_readiness["schema"] == PRE_FIT_PARTITION_BINDING_SCHEMA:
        expiry = binding_readiness["training_reader_replay"][0]["training_expires_at"]
        if _v2_h1_observed_at() >= _binding_stamp(expiry):
            return blocked_artifacts(output_dir, blockers=["price_partition_training_expired"],
                                     contract=contract, inputs=inputs)
    predictions, audit, latest_models = walk_forward_predictions(prepared, contract)
    if predictions.empty:
        return blocked_artifacts(
            output_dir,
            blockers=["no_pit_purged_walk_forward_predictions"],
            contract=contract,
            inputs=inputs,
        )
    latest_input_date = pd.Timestamp(prepared["feature_date"].max()).normalize()
    latest_scored_date = pd.Timestamp(predictions["feature_date"].max()).normalize()
    if latest_scored_date != latest_input_date:
        return blocked_artifacts(
            output_dir,
            blockers=[
                "latest_input_decision_not_scored:"
                f"input={latest_input_date.date()}:scored={latest_scored_date.date()}"
            ],
            contract=contract,
            inputs=inputs,
        )
    metrics = evaluate_predictions(predictions, contract)
    metrics["multiple_testing_context"] = {
        "conservative_historical_trial_count_lower_bound": trial_floor,
        "source": "canonical_u0_v3_accepted_evidence",
        "used_for_model_or_parameter_tuning": False,
        "required_for_later_dsr_pbo_spa_gate": True,
    }
    proposal = public_latest_proposal(predictions)
    predictions.to_csv(output_dir / "expected_return_predictions.csv", index=False)
    audit.to_csv(output_dir / "training_audit.csv", index=False)
    proposal.to_csv(output_dir / "latest_expected_return_proposal.csv", index=False)
    write_json(output_dir / "expected_return_metrics.json", metrics)
    write_json(output_dir / "model_coefficients.json", latest_models)
    summary = {
        "schema_version": SCHEMA_VERSION,
        "status": READY_STATUS,
        "family_id": contract["family_id"],
        "latest_decision_date": proposal["feature_date"].max() if not proposal.empty else None,
        "prediction_rows": len(predictions),
        "prediction_dates": int(predictions["feature_date"].nunique()),
        "latest_candidate_count": len(proposal),
        "conservative_historical_trial_count_lower_bound": trial_floor,
        "historical_model_fit_executed": True,
        "historical_backtest_executed": False,
        "broker_ledger_metrics_available": False,
        "fullrun_executed": False,
        "target_books_written": False,
        "orders_generated": False,
        "portfolio_or_ledger_mutated": False,
        "automatic_promotion_allowed": False,
        "production_or_live_trading_enabled": False,
    }
    write_json(output_dir / "summary.json", summary)
    (output_dir / "report.md").write_text(
        "# Run287 expected-return challenger\n\n"
        f"Status: `{READY_STATUS}`\n\n"
        f"Predictions: {len(predictions):,} rows across "
        f"{int(predictions['feature_date'].nunique())} decisions.\n\n"
        "These are cross-sectional research diagnostics, not after-cost portfolio performance. "
        "No target book, order, cash change, ledger mutation, fullrun, or promotion occurred.\n",
        encoding="utf-8",
    )
    output_fingerprints = {
        name: fingerprint(output_dir / name)
        for name in contract["outputs"]
        if name != "source_manifest.json" and (output_dir / name).is_file()
    }
    write_json(
        output_dir / "source_manifest.json",
        {
            "schema_version": SCHEMA_VERSION,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "git_commit_sha": git_head(),
            "contract_sha256": canonical_sha256(contract),
            "inputs": inputs,
            "outputs": output_fingerprints,
            "status": READY_STATUS,
            "conservative_historical_trial_count_lower_bound": trial_floor,
            "historical_fit_executed": True,
            "historical_backtest_executed": False,
        },
    )
    return summary


# ER-H1 V2 is a separate opt-in label precheck; the historical V1 model and
# HORIZONS=(21,63,126) remain byte/behavior-compatible by default.
V2_H1_252_CONTRACT_SHA256 = "1937849e03af1c2e2fd4fda42d65dbb1cab657b1d8c41d01980ebd03631250dd"
V2_H1_MAX_ROWS = 10000
V2_H1_ALLOWED_BASES = frozenset(("TOTAL_RETURN", "PROVIDER_ADJUSTED_CLOSE_PROXY"))
V2_H1_TIMESTAMP_RE = re.compile(
    r"\A\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})\Z"
)
V2_H1_DAY_RE = re.compile(r"\A\d{4}-\d{2}-\d{2}\Z")
# Match the existing A3 Candidate Registry identifier grammar; do not trim
# or invent a new security identity from caller-supplied text.
V2_H1_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/+@-]{0,199}\Z")


def validate_v2_h1_252_contract(contract: Any) -> dict[str, Any]:
    """Read-only V2 H1 specification. It cannot be passed to V1 model fit."""
    if not isinstance(contract, dict) or contract.get("schema_version") != (
        "run287-er-v2-h1-252-label-only-v1"
    ):
        raise ValueError("v2_h1_contract_schema")
    if canonical_sha256(contract) != V2_H1_252_CONTRACT_SHA256:
        raise ValueError("v2_h1_contract_hash_mismatch")
    if (contract["family_id"] != "future_expected_excess_return_multihorizon_v1"
        or contract["v1_contract_sha256"] != EXPECTED_CONTRACT_SHA256
        or contract["horizons_nyse_sessions"] != [21, 63, 126, 252]
        or contract["purge_and_windows"]["embargo_nyse_sessions"] != 252
        or contract["safety"]["model_fit_allowed"] is not False
        or contract["safety"]["validated_er_allowed"] is not False
        or contract["safety"]["A5_eligible_input"] is not False):
        raise ValueError("v2_h1_contract_invariant")
    return contract


def _v2_h1_aware_stamp(value: Any) -> pd.Timestamp:
    """Explicit aware timestamps only; never infer a publication clock."""
    if not isinstance(value, str) or V2_H1_TIMESTAMP_RE.fullmatch(value) is None:
        raise ValueError("timestamp_precise_timezone_required")
    try:
        stamp = pd.Timestamp(value)
        if pd.isna(stamp) or stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError("invalid_timestamp")
        return stamp.tz_convert("UTC")
    except (ValueError, OverflowError, TypeError) as exc:
        raise ValueError("invalid_timestamp") from exc


def _v2_h1_nyse_day(value: Any) -> pd.Timestamp:
    if isinstance(value, pd.Timestamp):
        if value.tzinfo is not None or value != value.normalize():
            raise ValueError("not_nyse_day")
        value = value.strftime("%Y-%m-%d")
    if not isinstance(value, str) or V2_H1_DAY_RE.fullmatch(value) is None:
        raise ValueError("not_nyse_day")
    try:
        stamp = pd.Timestamp(value)
        if stamp.strftime("%Y-%m-%d") != value:
            raise ValueError("not_nyse_day")
        sessions = NYSE.valid_days(start_date=stamp, end_date=stamp)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("not_nyse_day") from exc
    if len(sessions) != 1:
        raise ValueError("not_nyse_day")
    return stamp.normalize()


def _v2_h1_last_completed_nyse_session(decision: pd.Timestamp) -> pd.Timestamp:
    """Anchor to the last *completed* U.S. session, not a UTC calendar date.

    UTC midnight, daylight-saving changes, holidays and intraday analysis can
    otherwise select a future U.S. session and weaken the embargo.
    """
    if not isinstance(decision, pd.Timestamp) or decision.tzinfo is None:
        raise ValueError("v2_h1_aware_decision_required")
    try:
        local_date = decision.tz_convert("America/New_York").date()
        last = pd.Timestamp(local_date)
        first = last - pd.Timedelta(days=14)
        session_closes = NYSE.schedule(
            start_date=first.strftime("%Y-%m-%d"),
            end_date=last.strftime("%Y-%m-%d"),
        )["market_close"]
        completed = session_closes[
            pd.DatetimeIndex(session_closes).tz_convert("UTC") <= decision
        ]
        if completed.empty:
            raise ValueError("v2_h1_no_completed_nyse_session")
        session = pd.Timestamp(completed.index[-1])
        if session.tzinfo is not None:
            session = session.tz_localize(None)
        return _v2_h1_nyse_day(session.normalize())
    except (ValueError, TypeError, IndexError, KeyError, OverflowError) as exc:
        raise ValueError("v2_h1_completed_session_unavailable") from exc


def _v2_h1_return(value: Any) -> float:
    """Do not coerce missing, bool, string or nonfinite returns to zero."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(
        value, (int, float, np.integer, np.floating)
    ):
        raise ValueError("return_not_numeric")
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("return_not_finite") from exc
    if not math.isfinite(result) or result < -1.0:
        raise ValueError("return_not_finite_or_below_minus_one")
    return result


def _v2_h1_observed_at() -> pd.Timestamp:
    """One runtime UTC snapshot; never supplied by the label caller."""
    return pd.Timestamp(datetime.now(timezone.utc))


def audit_v2_h1_252_labels(
    frame: pd.DataFrame, contract: Mapping[str, Any], *, decision_at: str
) -> dict[str, Any]:
    """Supplied-input 252-session *realized-label* precheck; never ER.

    Not independent source/PIT authentication; no fit, prediction, publication
    or authority. Retains every security/feature-date row, even blocked ones.
    """
    observed_at = _v2_h1_observed_at()
    cfg = validate_v2_h1_252_contract(contract)
    decision = _v2_h1_aware_stamp(decision_at)
    if decision > observed_at:
        raise ValueError("v2_h1_future_decision")
    decision_day = _v2_h1_last_completed_nyse_session(decision)
    if type(frame) is not pd.DataFrame or len(frame) > V2_H1_MAX_ROWS:
        raise ValueError("v2_h1_invalid_or_excessive_input_rows")
    required_identity = ("asset_id", "issuer_id", "feature_date")
    missing = [name for name in required_identity if name not in frame.columns]
    if missing:
        raise ValueError("v2_h1_missing_identity:" + ",".join(missing))
    fields = cfg["fields"]
    seen: set[tuple[str, str]] = set()
    rows: list[dict[str, Any]] = []
    embargo_cutoff = nyse_embargo_cutoffs([decision_day], 252)[decision_day]
    if embargo_cutoff is None:
        raise ValueError("v2_h1_insufficient_embargo_calendar")

    # Validate identities and gather the whole supplied cohort before any
    # row can pass: a later conflicting SPY value invalidates earlier rows.
    prepared_rows = []
    benchmark_values: dict[pd.Timestamp, set[float]] = {}
    for _, item in frame.iterrows():
        asset = item.get("asset_id")
        issuer = item.get("issuer_id")
        if any(not isinstance(value, str) or value != value.strip()
               or V2_H1_ID_RE.fullmatch(value) is None
               for value in (asset, issuer)):
            raise ValueError("v2_h1_noncanonical_security_identity")
        feature_day = _v2_h1_nyse_day(item["feature_date"])
        identity = (asset, feature_day.strftime("%Y-%m-%d"))
        if identity in seen:
            raise ValueError("v2_h1_duplicate_asset_decision")
        seen.add(identity)
        prepared_rows.append((item, asset, issuer, feature_day))
        try:
            benchmark_value = _v2_h1_return(item.get(fields["benchmark_return"]))
        except ValueError:
            pass  # The row retains its existing invalid-return blocker.
        else:
            benchmark_values.setdefault(feature_day, set()).add(benchmark_value)

    for item, asset, issuer, feature_day in prepared_rows:
        reasons: list[str] = []
        if len(benchmark_values.get(feature_day, set())) > 1:
            reasons.append("BENCHMARK_RETURN_CONFLICT_FOR_FEATURE_DATE")
        expected_end = expected_nyse_label_ends(
            pd.Series([feature_day], dtype="datetime64[ns]"), 252
        ).iloc[0]
        # NYSE controls the exact entry/end sessions. Never replace with an
        # available later bar, 365 calendar days or 2x a 126-session label.
        if pd.isna(expected_end):
            reasons.append("EXACT_252_END_NOT_RESOLVED")
        for which in ("stock_label_end", "benchmark_label_end"):
            value = item.get(fields[which])
            if value is None or (isinstance(value, (float, np.floating))
                                 and math.isnan(float(value))):
                reasons.append(which.upper() + "_MISSING")
                continue
            if not isinstance(value, (str, pd.Timestamp)):
                reasons.append(which.upper() + "_INVALID")
                continue
            try:
                day = _v2_h1_nyse_day(value)
                if pd.isna(expected_end) or day != expected_end:
                    reasons.append(which.upper() + "_NOT_EXACT_252")
            except (TypeError, ValueError):
                reasons.append(which.upper() + "_INVALID")
        if item.get(fields["benchmark_identity"]) != cfg["benchmark"]["identity"]:
            reasons.append("BENCHMARK_IDENTITY_MISMATCH")
        if item.get(fields["benchmark_source"]) != cfg["benchmark"]["source"]:
            reasons.append("BENCHMARK_SOURCE_MISMATCH")
        basis1, basis2 = (item.get(fields["stock_return_basis"]),
                           item.get(fields["benchmark_return_basis"]))
        if (not isinstance(basis1, str) or not isinstance(basis2, str)
            or basis1 not in V2_H1_ALLOWED_BASES or basis1 != basis2):
            reasons.append("RETURN_BASIS_MISMATCH_OR_UNKNOWN")

        values: dict[str, float] = {}
        for which in ("stock_return", "benchmark_return"):
            try:
                values[which] = _v2_h1_return(item.get(fields[which]))
            except ValueError:
                reasons.append(which.upper() + "_INVALID_OR_MISSING")

        try:
            available = _v2_h1_aware_stamp(item.get(fields["label_available_at"]))
            if pd.notna(expected_end):
                close = NYSE.schedule(
                    start_date=expected_end, end_date=expected_end
                )["market_close"].iloc[0]
                if available < pd.Timestamp(close).tz_convert("UTC"):
                    reasons.append("LABEL_AVAILABLE_BEFORE_ACTUAL_NYSE_CLOSE")
            if available >= decision:
                reasons.append("LABEL_NOT_MATURE_STRICTLY_BEFORE_DECISION")
        except (ValueError, TypeError, KeyError, IndexError):
            reasons.append("LABEL_AVAILABILITY_MISSING_OR_UNVERIFIED_CLOCK")
        if feature_day > embargo_cutoff:
            reasons.append("FEATURE_WITHIN_252_SESSION_EMBARGO")

        lifecycle = item.get(fields["security_lifecycle_status"])
        if not isinstance(lifecycle, str) or lifecycle not in cfg["lifecycle"]["values"]:
            reasons.append("LIFECYCLE_UNKNOWN")
        elif lifecycle != "ACTIVE":
            # Even a supplied receipt SHA is not independently authenticated
            # terminal cash proceeds. Retain the row and block this H1 gate.
            reasons.append("TERMINAL_PROCEEDS_A1_ADMISSION_REQUIRED")

        passed = not reasons
        rows.append({
            "asset_id": asset,
            "issuer_id": issuer,
            "feature_date": feature_day.strftime("%Y-%m-%d"),
            "expected_exact_label_end": (None if pd.isna(expected_end)
                                         else expected_end.strftime("%Y-%m-%d")),
            "precheck_status": ("SUPPLIED_LABEL_CONSISTENT_RESEARCH_ONLY" if passed
                                else "BLOCKED_LABEL_EVIDENCE"),
            "blockers": reasons,
            "observed_stock_return": values.get("stock_return") if passed else None,
            "observed_spy_return": values.get("benchmark_return") if passed else None,
            "observed_excess_return": (values["stock_return"] - values["benchmark_return"]
                                       if passed else None),
            "source_pit_authenticated": False,
            "training_authorized": False,
            "gross_expected_return_12m": None,
            "net_expected_return_12m": None,
            "downside_probability": None,
            "expected_drawdown": None,
            "A5_eligible_input": False,
        })
    return {
        "schema_version": cfg["schema_version"],
        "contract_sha256": V2_H1_252_CONTRACT_SHA256,
        "scope": "SUPPLIED_LABEL_PREFLIGHT_NOT_SOURCE_OR_ECONOMIC_ADMISSION",
        "decision_at": decision.isoformat(),
        "observed_at": observed_at.isoformat(),
        "decision_completed_nyse_session": decision_day.strftime("%Y-%m-%d"),
        "embargo_cutoff_nyse_session": embargo_cutoff.strftime("%Y-%m-%d"),
        "cohort_denominator": len(rows),
        "precheck_consistent_rows": sum(
            row["precheck_status"] == "SUPPLIED_LABEL_CONSISTENT_RESEARCH_ONLY"
            for row in rows
        ),
        "model_fit_allowed": False,
        "validated_er_available": False,
        "A5_eligible_input": False,
        "records": rows,
    }


CALENDAR_EXPOSURE_CONTRACT = "docs/run287_calendar_exposure_audit_contract.json"
CALENDAR_EXPOSURE_CONTRACT_SHA256 = "25fc096b9979fdd76de9bfd75b045189aeb9edb192f22c533664d198f36aecb6"


def audit_calendar_12m_exposure(*, decision_at: str, contract: Mapping[str, Any]) -> dict[str, Any]:
    """Compare the actual A5 clock to a proposed executable exposure window.

    This resolves calendar metadata only. No prices, outcomes, source admission,
    fit or default A5 clock changes; a consistent calendar is never an ER label.
    """
    if not isinstance(contract, dict) or canonical_sha256(contract) != CALENDAR_EXPOSURE_CONTRACT_SHA256:
        raise ValueError("calendar_exposure_contract_changed")
    observed = _v2_h1_observed_at()
    decision = _v2_h1_aware_stamp(decision_at)
    if decision > observed or decision.year < 1990:
        raise ValueError("calendar_exposure_decision_out_of_range")
    session = _v2_h1_last_completed_nyse_session(decision)
    from research.multi_asset_v1.decisions import stock_decision_clock
    baseline = stock_decision_clock(decision.isoformat(), {"cadence": "MONTHLY"}, {}, [])
    if baseline["decision_session"] != session.date().isoformat():
        raise ValueError("calendar_exposure_completed_session_disagreement")
    anniversary = session + pd.DateOffset(months=12)
    schedule = NYSE.schedule(start_date=session + pd.Timedelta(days=1), end_date=anniversary)
    if len(schedule) < 2:
        raise ValueError("calendar_exposure_insufficient_sessions")
    entry, mark = schedule.index[0], schedule.index[-1]
    entry_at, mark_at = schedule["market_close"].iloc[0], schedule["market_close"].iloc[-1]
    if (pd.Timestamp(baseline["earliest_fill_at"]) != entry_at
            or baseline["horizon_end"] != anniversary.date().isoformat()
            or baseline["fill_mode"] != "NEXT_NYSE_CLOSE"
            or baseline["horizon"] != "12_CALENDAR_MONTHS"):
        raise ValueError("calendar_exposure_native_clock_disagreement")
    if any(type(baseline[key]) is not int for key in ("covariance_scale_sessions", "carry_calendar_days")):
        raise ValueError("calendar_exposure_native_counts_invalid")
    held_intervals, target_cash_days = len(schedule) - 1, (mark.date() - entry.date()).days
    covariance_gap = baseline["covariance_scale_sessions"] - held_intervals
    cash_gap = baseline["carry_calendar_days"] - target_cash_days
    blockers = ["AUTHENTIC_ER_ENTRY_MARK_BINDING_REQUIRED"]
    if covariance_gap:
        blockers.append("A5_COVARIANCE_DIFFERS_FROM_PROPOSED_EXECUTABLE_WINDOW")
    if cash_gap:
        blockers.append("A5_CASH_DIFFERS_FROM_PROPOSED_EXECUTABLE_WINDOW")
    return {
        "schema_version": contract["schema_version"],
        "contract_sha256": CALENDAR_EXPOSURE_CONTRACT_SHA256,
        "scope": "CALENDAR_METADATA_ONLY_NOT_A_FINANCIAL_LABEL",
        "status": "BLOCKED_CALENDAR_ER_EXPOSURE_CONTRACT",
        "audit_completed": True,
        "decision_at": decision.isoformat(), "observed_at": observed.isoformat(),
        "decision_completed_nyse_session": session.date().isoformat(),
        "calendar_schedule_is_assumption_not_future_price_evidence": True,
        "actual_a5_clock": baseline,
        "proposed_executable_window": {
            "entry_session": entry.date().isoformat(), "entry_at": entry_at.isoformat(),
            "calendar_anniversary": anniversary.date().isoformat(),
            "mark_session": mark.date().isoformat(), "mark_at": mark_at.isoformat(),
            "held_price_intervals": held_intervals, "target_cash_calendar_days": target_cash_days,
            "pre_entry_incumbent_exposure_is_separate": True,
        },
        "comparison": {"covariance_interval_difference": covariance_gap,
                       "target_cash_day_difference": cash_gap},
        "blockers": blockers,
        "baseline_a5_clock_changed": False,
        "source_data_read": False, "source_pit_authenticated": False,
        "model_fit_allowed": False, "validated_er_available": False,
        "A5_eligible_input": False, "fullrun_executed": False,
        "portfolio_or_ledger_mutated": False, "orders_generated": False,
        "production_or_live_trading_enabled": False,
    }


def run_calendar_exposure_audit(args: argparse.Namespace) -> dict[str, Any]:
    # This branch precedes normal feature-store/U0 I/O. It cannot replay Source,
    # train a model or use calendar consistency to open any existing gate.
    disallowed = ("feature_store", "u0_census", "u0_accepted_evidence", "u0_accepted_artifact_id",
                  "input_binding", "expected_input_binding_sha256", "input_binding_root", "reader_root",
                  "stock_leader_family", "pre_fit_only", "pre_fit_diagnostics_only", "expected_feature_store_sha256")
    if any(getattr(args, key, None) for key in disallowed):
        raise ValueError("calendar_exposure_audit_excludes_training_inputs")
    result = audit_calendar_12m_exposure(
        decision_at=args.decision_at,
        contract=read_json(REPO_ROOT / CALENDAR_EXPOSURE_CONTRACT),
    )
    output = repo_path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    # Create-only diagnostics: never replace an earlier result or accepted state.
    with (output / "calendar_exposure_audit.json").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n")
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--contract",
        default="docs/run287_expected_return_challenger_contract.json",
    )
    parser.add_argument("--u0-census")
    parser.add_argument("--u0-accepted-evidence")
    parser.add_argument("--u0-accepted-artifact-id", type=int)
    parser.add_argument("--feature-store")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--input-binding", help="Exact local stock-leader input binding; no source self-approval")
    parser.add_argument("--expected-input-binding-sha256")
    parser.add_argument("--input-binding-root", help="Explicit bounded local metadata directory")
    parser.add_argument("--reader-root", help="Existing local immutable Source transport; training replay only")
    parser.add_argument("--stock-leader-family", action="store_true", help="Require binding/hash before the existing V1 gates")
    parser.add_argument("--pre-fit-only", action="store_true", help="Offline metadata binding only: no GH/Reader/fit")
    parser.add_argument("--pre-fit-diagnostics-only", action="store_true",
                        help="Read-only per-horizon coverage and proof diagnostics, no fitting")
    parser.add_argument("--expected-feature-store-sha256", help="Exact Parquet hash for diagnostics-only mode")
    parser.add_argument("--calendar-exposure-audit", action="store_true", help="Calendar-only A5/ER period comparison; no data or fit")
    parser.add_argument("--decision-at", help="Explicit aware cutoff for calendar or eligibility diagnostics")
    args = parser.parse_args()
    if args.calendar_exposure_audit:
        if not args.decision_at or args.contract != "docs/run287_expected_return_challenger_contract.json":
            parser.error("calendar audit requires --decision-at and uses its own pinned contract")
        if any(getattr(args, key) for key in ("feature_store", "u0_census", "u0_accepted_evidence",
                "u0_accepted_artifact_id", "input_binding", "expected_input_binding_sha256",
                "input_binding_root", "reader_root", "stock_leader_family", "pre_fit_only",
                "pre_fit_diagnostics_only", "expected_feature_store_sha256")):
            parser.error("calendar audit excludes all feature/Source/training inputs")
        return args
    if args.pre_fit_diagnostics_only:
        if (not args.feature_store or not args.decision_at or
                not SHA256_RE.fullmatch(args.expected_feature_store_sha256 or "")
                or any((args.u0_census, args.u0_accepted_evidence, args.u0_accepted_artifact_id,
                        args.stock_leader_family, args.pre_fit_only))
                or bool(args.input_binding) != bool(args.expected_input_binding_sha256)
                or (args.reader_root or args.input_binding_root) and not args.input_binding):
            parser.error("eligibility diagnostics require feature store, SHA-256 and cutoff; optional exact binding")
        return args
    if not args.feature_store or args.decision_at or args.expected_feature_store_sha256:
        parser.error("normal/pre-fit mode requires --feature-store; --decision-at is calendar-audit only")
    if (args.stock_leader_family or args.pre_fit_only or args.input_binding) and not (
            args.input_binding and args.expected_input_binding_sha256):
        parser.error("stock-leader inputs require --input-binding and --expected-input-binding-sha256")
    if not args.pre_fit_only and not all((args.u0_census,args.u0_accepted_evidence,args.u0_accepted_artifact_id)):
        parser.error("normal fitting requires all original canonical U0 arguments")
    return args


def main() -> int:
    summary = run(parse_args())
    print(json.dumps(json_clean(summary), sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
