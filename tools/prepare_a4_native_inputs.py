"""Package an explicitly pinned native Source result for the existing A4 reader.

Offline format handoff only. The Source owner must qualify the originals and
their research-use rights before publication. Hash replay here neither reviews
supplier rights nor certifies Source/PIT, training, or an accepted risk policy.
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta
import re
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import build_run287_chameleon_macro_inputs as producer
from tools import market_analysis_engine as market
from tools import collect_a4_primary_data as collector, a4_liquidity_analysis as liquidity
from tools import a4_native_supplier_review as supplier
from tools.macro_history_sources import digest, encoded, exclusive

FILES = {
    "calendar": ("xnys_calendar.csv", "risk_calendar", market.MAX_FILE_BYTES),
    "metrics": ("input_metrics.csv", "risk_metrics", market.MAX_NATIVE_METRIC_BYTES),
    "context": ("input_context.csv", "risk_context", market.MAX_FILE_BYTES),
    "source_audit": ("source_audit.csv", None, market.MAX_FILE_BYTES),
    "source_lineage": ("source_lineage.json", None, market.MAX_FILE_BYTES),
}
SAFETY = dict(source_admission_allowed=False, historical_pit_certified=False,
    supplier_rights_certified=False, training_allowed=False, backtest_executed=False,
    fullrun_executed=False, accepted_state_changed=False, a3_a5_executed=False,
    ledger_mutated=False, orders_generated=False, provider_requests=0)
FALLBACK_REASONS = supplier.UNAVAILABLE | frozenset({
    'NATIVE_HANDOFF_MANIFEST_UNAVAILABLE', 'NATIVE_HANDOFF_OUTPUT_UNAVAILABLE',
    'NATIVE_HANDOFF_SESSION_NOT_CURRENT',
    'NATIVE_HANDOFF_TEN_AXIS_NOT_READY', 'NATIVE_HANDOFF_CREDIT_UNAVAILABLE',
    'NATIVE_HANDOFF_CREDIT_EXPIRED', 'NATIVE_HANDOFF_CREDIT_NOT_CURRENT',
    'REQUEST_SESSION_NOT_CURRENT',
})


def read_local(root, name, limit):
    path = root/name
    market.need(not any(p.is_symlink() for p in (path, *path.parents)), "NATIVE_HANDOFF_SYMLINK")
    return market.bounded(path, limit)


def read_vix_original(root, remaining):
    try:
        return read_local(root, producer.VIX_CAPTURE_ORIGINAL, min(market.MAX_FILE_BYTES, remaining))
    except FileNotFoundError:
        return None


def implementation_identity():
    identity = market.implementation_identity()
    identity[Path(__file__).name] = digest(Path(__file__).read_bytes())
    identity[Path(collector.__file__).name] = digest(Path(collector.__file__).read_bytes().replace(b'\r\n',b'\n'))
    identity[Path(supplier.__file__).name] = digest(Path(supplier.__file__).read_bytes().replace(b'\r\n',b'\n'))
    return identity


def verify_credit_request(raw, pin, cutoff, session):
    try:
        return market.verify_request(raw, pin, cutoff, session)
    except ValueError as exc:
        reason = str(exc)
        if reason not in {'REQUEST_SESSION_NOT_CURRENT', 'REQUEST_CLOCK_OR_EXPIRY'}:
            raise
        request = market.free.strict_json(raw)
        market.need(date.fromisoformat(request['session']) <= date.fromisoformat(session),
            'NATIVE_HANDOFF_FUTURE_CREDIT_SESSION')
        if reason == 'REQUEST_SESSION_NOT_CURRENT':
            raise
        start = market.clock.stamp(request['available_at'])
        end = market.clock.stamp(request['expires_at'])
        if timedelta(0) < end - start <= timedelta(days=4) and end <= market.clock.stamp(cutoff):
            raise ValueError('NATIVE_HANDOFF_CREDIT_EXPIRED') from exc
        raise


def read_credit(root, pin, cutoff, session, dest):
    market.need(type(pin) is str and re.fullmatch('[a-f0-9]{64}', pin),
        'NATIVE_HANDOFF_CREDIT_REQUEST_PIN')
    market.need(not (root.resolve().is_relative_to(dest) or dest.is_relative_to(root.resolve())),
        'NATIVE_HANDOFF_PATH_OVERLAP')
    try:
        raw = read_local(root, 'request.json', 256*1024)
    except FileNotFoundError:
        return None, [], 'NATIVE_HANDOFF_CREDIT_UNAVAILABLE'
    unavailable = None
    try:
        supplied = verify_credit_request(raw, pin, cutoff, session)
    except ValueError as exc:
        if str(exc) not in {'NATIVE_HANDOFF_CREDIT_EXPIRED', 'REQUEST_SESSION_NOT_CURRENT'}:
            raise
        unavailable = str(exc)
        supplied = market.free.strict_json(raw)
    credit = []
    for spec in supplied['inputs']:
        if not collector.credit_source_input(spec):
            continue
        try:
            body = read_local(root, market.safe_path(spec['path']), market.input_limit(spec))
        except FileNotFoundError:
            unavailable = unavailable or 'NATIVE_HANDOFF_CREDIT_UNAVAILABLE'
            continue
        market.need(digest(body) == spec['sha256'], 'NATIVE_HANDOFF_CREDIT_ORIGINAL_HASH')
        rows = liquidity.parse_original(body, spec)
        if liquidity.summarize(rows, cutoff)['status'] != 'OBSERVED':
            unavailable = unavailable or 'NATIVE_HANDOFF_CREDIT_NOT_CURRENT'
        credit.append((spec, body))
        market.need(sum(len(b) for _,b in credit) <= market.MAX_TOTAL_BYTES,
            'NATIVE_HANDOFF_TOTAL_BYTES')
    return raw, credit, unavailable


def prepare(source_root, expected_manifest_sha256, *, cutoff, output_dir,
            current_credit_input_root=None, current_credit_request_sha256=None,
            primary_unavailable_reason=None, supplier_review=None):
    """Revalidate native readiness and optional pinned current credit originals."""
    identity = implementation_identity()
    market.need((current_credit_input_root is None) == (current_credit_request_sha256 is None),
        'NATIVE_HANDOFF_CREDIT_ARGUMENT_PAIR')
    root, dest = Path(source_root).resolve(), Path(output_dir).resolve()
    market.need(not (dest.is_relative_to(root) or root.is_relative_to(dest)), "NATIVE_HANDOFF_PATH_OVERLAP")
    market.need(not any(p.is_symlink() for p in (Path(source_root), *Path(source_root).parents,
        Path(output_dir), *Path(output_dir).parents)), "NATIVE_HANDOFF_SYMLINK")
    market.need(type(expected_manifest_sha256) is str and
        re.fullmatch("[a-f0-9]{64}", expected_manifest_sha256), "NATIVE_HANDOFF_MANIFEST_PIN")
    session = market.current_session(cutoff)
    credit_root = Path(current_credit_input_root) if current_credit_input_root is not None else None
    credit_request, credit, credit_unavailable = (None, [], None) if credit_root is None else read_credit(
        credit_root, current_credit_request_sha256, cutoff, session, dest)
    try:
        raw = read_local(root, "manifest.json", 256*1024)
    except FileNotFoundError as exc:
        market.need(read_vix_original(root, market.MAX_TOTAL_BYTES) is None, "NATIVE_HANDOFF_SUPPLIER_LINEAGE")
        raise ValueError('NATIVE_HANDOFF_MANIFEST_UNAVAILABLE') from exc
    market.need(digest(raw) == expected_manifest_sha256, "NATIVE_HANDOFF_MANIFEST_HASH")
    manifest = market.free.strict_json(raw)
    market.need(type(manifest) is dict and type(manifest.get("outputs")) is dict, "NATIVE_HANDOFF_MANIFEST_SCHEMA")
    market.need(manifest.get("schema_version") == producer.SCHEMA_VERSION and
        manifest.get("status") == producer.READY_STATUS, "NATIVE_HANDOFF_PRODUCER_NOT_READY")
    producer.load_contract(producer.DEFAULT_CONTRACT)
    market.need(manifest.get("contract_semantic_sha256") == producer.CANONICAL_CONTRACT_SEMANTIC_SHA256 and
        manifest.get("builder_sha256") == digest(Path(producer.__file__).read_bytes()), "NATIVE_HANDOFF_PRODUCER_IDENTITY")
    market.need(type(manifest.get("git_head")) is str and re.fullmatch("[a-f0-9]{40}", manifest["git_head"]),
        "NATIVE_HANDOFF_PRODUCER_CODE_PIN")
    market.need(manifest.get("truth_class") == "FREE_PROXY" and manifest.get("historical_ab_allowed") is False,
        "NATIVE_HANDOFF_TRUTH_SCOPE")
    market.need(all(manifest.get(k) is v for k, v in producer.SAFETY.items()), "NATIVE_HANDOFF_UNSAFE_PRODUCER")
    source_session = manifest.get('resolved_as_of')
    market.need(type(source_session) is str and re.fullmatch(r'\d{4}-\d{2}-\d{2}', source_session)
        and manifest.get('requested_as_of') == source_session, 'NATIVE_HANDOFF_MANIFEST_SESSION')
    market.need(date.fromisoformat(source_session) <= date.fromisoformat(session), 'NATIVE_HANDOFF_FUTURE_SESSION')
    bodies, pins = {"manifest.json": raw}, {}
    credit_bytes = sum(len(body) for _, body in credit)
    for key, (name, kind, limit) in FILES.items():
        spec = manifest.get("outputs", {}).get(key)
        market.need(type(spec) is dict and type(spec.get("sha256")) is str and
            re.fullmatch("[a-f0-9]{64}", spec["sha256"]), "NATIVE_HANDOFF_OUTPUT_PIN")
        # Producer paths may come from Linux. Resolve only these fixed members
        # under the supplied archive root; never follow the stored absolute path.
        market.need(type(spec.get("path")) is str and
            spec["path"].replace("\\", "/").split("/")[-1] == name, "NATIVE_HANDOFF_OUTPUT_NAME")
        remaining = market.MAX_TOTAL_BYTES-credit_bytes-sum(map(len, bodies.values()))
        market.need(remaining > 0, "NATIVE_HANDOFF_TOTAL_BYTES")
        try:
            body = read_local(root, name, min(limit, remaining))
        except FileNotFoundError:
            continue
        market.need(digest(body) == spec["sha256"], "NATIVE_HANDOFF_OUTPUT_HASH")
        bodies[name] = body
        pins[key] = spec["sha256"]
        market.need(credit_bytes + sum(map(len, bodies.values())) <= market.MAX_TOTAL_BYTES,
            "NATIVE_HANDOFF_TOTAL_BYTES")
    if not pins:
        market.need(read_vix_original(root, market.MAX_TOTAL_BYTES) is None, "NATIVE_HANDOFF_SUPPLIER_LINEAGE")
        raise ValueError("NATIVE_HANDOFF_OUTPUT_UNAVAILABLE")
    market.need(set(FILES) - {'source_audit'} <= pins.keys(), 'NATIVE_HANDOFF_PARTIAL_OPERANDS_UNVERIFIABLE')
    lineage = market.free.strict_json(bodies["source_lineage.json"])
    market.need(type(lineage) is dict and lineage.get("schema_version") == "run287-chameleon-source-lineage-v1" and
        lineage.get("contract_semantic_sha256") == producer.CANONICAL_CONTRACT_SEMANTIC_SHA256 and
        lineage.get("calendar_sha256") == pins["calendar"] and
        lineage.get("resolved_as_of") == lineage.get("requested_as_of") == source_session and
        lineage.get("truth_class") == "FREE_PROXY" and lineage.get("historical_ab_allowed") is False,
        "NATIVE_HANDOFF_LINEAGE_BINDING")
    has_vix_capture = producer.VIX_CAPTURE_LINEAGE_KEY in lineage
    market.need(not has_vix_capture or supplier_review is not None, "NATIVE_HANDOFF_SUPPLIER_REVIEW_MISSING")
    blobs = {kind: bodies[name] for name, kind, _ in FILES.values() if kind is not None}
    reviewed_metrics = None
    for kind in ("risk_metrics", "risk_context"):
        table = market.clock.table(blobs[kind])
        if kind == "risk_metrics" and supplier_review is not None:
            reviewed_metrics = table
        market.need(table.empty or (table["source_sha256"].eq(pins["source_lineage"]).all() and
            table["truth_class"].eq("FREE_PROXY").all()), "NATIVE_HANDOFF_ROW_LINEAGE_OR_TRUTH")
    assessment = market.native_risk(blobs, source_session, cutoff)
    supplier_end, supplier_unavailable = None, None
    if supplier_review is not None:
        try:
            supplier_end = supplier_review.require_candidate(expected_manifest_sha256,
                current_credit_request_sha256, lineage=lineage, metrics=reviewed_metrics,
                credit_request=credit_request, credit=credit, session=source_session, cutoff=cutoff)
        except ValueError as exc:
            if str(exc) not in supplier.UNAVAILABLE:
                raise
            supplier_unavailable = str(exc)
    # A preserved original is bound by the lineage even if no timed receipt was issued.
    remaining = market.MAX_TOTAL_BYTES - credit_bytes - sum(map(len, bodies.values()))
    original = read_vix_original(root, remaining)
    if original is not None:
        sources = lineage.get("sources")
        market.need(isinstance(sources, list), "NATIVE_HANDOFF_SUPPLIER_LINEAGE")
        vix = [item for item in sources if isinstance(item, dict) and item.get("name") == "vix"]
        market.need(len(vix) == 1 and supplier.is_hash(vix[0].get("source_sha256")),
                    "NATIVE_HANDOFF_SUPPLIER_LINEAGE")
        market.need(digest(original) == vix[0]["source_sha256"], "NATIVE_HANDOFF_SUPPLIER_VIX_ORIGINAL_HASH")
        bodies[producer.VIX_CAPTURE_ORIGINAL] = original
        if lineage.get(producer.VIX_CAPTURE_LINEAGE_KEY) is not None:
            try:
                observations = producer.normalize_cboe(original, "VIX", strict_close=True)
            except ValueError as exc:
                raise ValueError("NATIVE_HANDOFF_SUPPLIER_VIX_ORIGINAL_FORMAT") from exc
            market.need(not observations.empty, "NATIVE_HANDOFF_SUPPLIER_VIX_ORIGINAL_EMPTY")
            market.need(observations.iloc[-1]["date"].date().isoformat() == source_session,
                        "NATIVE_HANDOFF_SUPPLIER_VIX_ORIGINAL_SESSION")
            current_level = reviewed_metrics.loc[
                reviewed_metrics["decision_date"].astype(str).eq(source_session)
                & reviewed_metrics["component"].eq(supplier.COMPONENTS["vix"][1]), "raw_value"
            ]
            market.need(len(current_level) == 1, "NATIVE_HANDOFF_SUPPLIER_CURRENT_LEVEL_REQUIRED")
            close = float(observations.iloc[-1]["value"])
            market.need(close > 0 and close == float(current_level.item()), "NATIVE_HANDOFF_SUPPLIER_VIX_ORIGINAL_CLOSE")
    market.need('source_audit' in pins, 'NATIVE_HANDOFF_OUTPUT_UNAVAILABLE')
    market.need(source_session == session, 'NATIVE_HANDOFF_SESSION_NOT_CURRENT')
    if credit_unavailable:
        raise ValueError(credit_unavailable)
    if credit_root is not None:
        market.need(credit, 'NATIVE_HANDOFF_CREDIT_ORIGINAL_REQUIRED')
        if primary_unavailable_reason is not None:
            market.need({spec['source_id'] for spec, _ in credit} == collector.CREDIT_SOURCES,
                'NATIVE_HANDOFF_FALLBACK_CREDIT_INCOMPLETE')
    market.need(assessment["status"] == "READY_RESEARCH_ONLY", "NATIVE_HANDOFF_TEN_AXIS_NOT_READY")
    if supplier_unavailable is not None:
        raise ValueError(supplier_unavailable)
    if has_vix_capture:
        market.need(producer.VIX_CAPTURE_ORIGINAL in bodies, "NATIVE_HANDOFF_SUPPLIER_VIX_ORIGINAL_MISSING")
    entries, objects = [], {}
    for name, kind, _ in FILES.values():
        if kind is None:
            continue
        body = bodies[name]
        path = "native/"+digest(body)
        objects[path] = body
        entries.append(dict(kind=kind, path=path, sha256=digest(body), status="COLLECTED", collected_at=cutoff,
            native_source_manifest_sha256=expected_manifest_sha256,
            native_source_lineage_sha256=pins["source_lineage"]))
    for spec, body in credit:
        path = 'native/'+spec['sha256']
        objects[path] = body
        entries.append(dict(spec, path=path))
    if supplier_end is not None:
        for entry in entries:
            entry["native_supplier_review_sha256"] = supplier_review.pin
            entry["native_supplier_expires_at"] = supplier_end.isoformat()
    request = dict(schema=market.REQUEST_SCHEMA_V2, market="US", session=session,
        available_at=cutoff, expires_at=market.current_request_expiry(entries, cutoff), inputs=entries)
    request_raw = encoded(request)
    market.verify_request(request_raw, digest(request_raw), cutoff, session)
    receipt = dict(schema="a4-native-input-preparation-v1", status="PREPARED_LOCAL_RESEARCH_HANDOFF",
        session=session, prepared_at=cutoff, request_sha256=digest(request_raw),
        source_manifest_sha256=expected_manifest_sha256, source_code_sha=manifest.get("git_head"),
        source_output_sha256s=pins, implementation=identity,
        native_ready_axes=assessment["ready_axis_count"], native_required_axes_ready=assessment["required_axes_ready"],
        source_originals_independently_replayed=False, upstream_rights_review_required=True,
        current_credit_request_sha256=current_credit_request_sha256,
        current_credit_original_sha256s=[spec['sha256'] for spec,_ in credit],
        request_collection_clock="DERIVED_PACKET_PREPARATION_ONLY_ORIGINAL_ROW_CLOCKS_UNCHANGED", **SAFETY)
    if primary_unavailable_reason is not None:
        receipt['primary_unavailable_reason'] = primary_unavailable_reason
    if supplier_review is not None:
        receipt["supplier_review_sha256"] = supplier_review.pin
        receipt["supplier_expires_at"] = supplier_end.isoformat()
    # Check every consumed file again after native replay, before any write.
    for name, body in bodies.items():
        market.need(read_local(root, name, len(body)+1) == body, "NATIVE_HANDOFF_SOURCE_CHANGED")
    if credit_request is not None:
        market.need(read_local(credit_root, 'request.json', len(credit_request)+1) == credit_request,
            'NATIVE_HANDOFF_CREDIT_CHANGED')
        for spec, body in credit:
            market.need(read_local(credit_root, market.safe_path(spec['path']), len(body)+1) == body,
                'NATIVE_HANDOFF_CREDIT_CHANGED')
    if supplier_review is not None:
        supplier_review.verify_unchanged()
    current = implementation_identity()
    market.need(current == identity, "NATIVE_HANDOFF_CODE_CHANGED")
    # The hash file is the existing consumer's commit marker. Write it only
    # after the objects, request and preparation receipt are complete.
    output = {**objects, "request.json": request_raw, "native-preparation.json": encoded(receipt),
        "request.sha256": digest(request_raw).encode("ascii")}
    # Preflight the full destination before writes; a conflicting old attempt
    # must not leave a new request beside a prior receipt.
    for name, body in output.items():
        path = dest/name
        market.need(not any(p.is_symlink() for p in (path, *path.parents)), "NATIVE_HANDOFF_SYMLINK")
        if path.exists():
            market.need(path.is_file() and market.bounded(path, len(body)+1) == body, "NATIVE_HANDOFF_DESTINATION_CONFLICT")
    for name, body in output.items():
        exclusive(dest/name, body)
    return receipt


def prepare_with_fallback(source_root, manifest_pin, *, cutoff, output_dir,
                          credit_root=None, credit_pin=None, fallback_root=None,
                          fallback_pin=None, fallback_credit_root=None, fallback_credit_pin=None,
                          supplier_review_root=None, supplier_review_pin=None):
    """Select an independently pinned whole handoff, preserving original row clocks."""
    has_fallback = fallback_root is not None
    market.need(has_fallback == (fallback_pin is not None), 'NATIVE_HANDOFF_FALLBACK_ARGUMENT_PAIR')
    if has_fallback:
        market.need(type(manifest_pin) is str and re.fullmatch('[a-f0-9]{64}', manifest_pin)
            and type(fallback_pin) is str and re.fullmatch('[a-f0-9]{64}', fallback_pin)
            and fallback_pin != manifest_pin and Path(source_root).resolve() != Path(fallback_root).resolve(),
            'NATIVE_HANDOFF_FALLBACK_IDENTITY')
        market.need((credit_root is not None) == (fallback_credit_root is not None) and
            (fallback_credit_root is not None) == (fallback_credit_pin is not None),
            'NATIVE_HANDOFF_FALLBACK_CREDIT_PAIR')
    else:
        market.need(fallback_credit_root is None and fallback_credit_pin is None,
            'NATIVE_HANDOFF_FALLBACK_CREDIT_PAIR')
    market.need((supplier_review_root is None) == (supplier_review_pin is None),
                'NATIVE_HANDOFF_SUPPLIER_REVIEW_ARGUMENT_PAIR')
    review = None
    if supplier_review_root is not None:
        review_path, dest = Path(supplier_review_root).resolve(), Path(output_dir).resolve()
        market.need(not (review_path.is_relative_to(dest) or dest.is_relative_to(review_path)),
                    "NATIVE_HANDOFF_PATH_OVERLAP")
        review = supplier.Review(supplier_review_root, supplier_review_pin, cutoff, read_local)
    try:
        return prepare(source_root, manifest_pin, cutoff=cutoff, output_dir=output_dir,
            current_credit_input_root=credit_root, current_credit_request_sha256=credit_pin,
            supplier_review=review)
    except ValueError as exc:
        reason = str(exc)
        if not has_fallback or reason not in FALLBACK_REASONS:
            raise
    return prepare(fallback_root, fallback_pin, cutoff=cutoff, output_dir=output_dir,
        current_credit_input_root=fallback_credit_root, current_credit_request_sha256=fallback_credit_pin,
        primary_unavailable_reason=reason, supplier_review=review)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", required=True)
    parser.add_argument("--manifest-sha256", required=True, help="Exact original Source manifest pin, supplied independently")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument('--current-credit-input-root', help='Optional current Source request with separately qualified HY/IG originals')
    parser.add_argument('--current-credit-request-sha256', help='Independent original request hash, required with the credit root')
    parser.add_argument('--fallback-source-root', help='Independently qualified alternate Source directory')
    parser.add_argument('--fallback-manifest-sha256', help='Independent pin of the alternate Source manifest')
    parser.add_argument('--fallback-credit-input-root', help='Separately qualified alternate credit request directory')
    parser.add_argument('--fallback-credit-request-sha256', help='Independent pin of the alternate credit request')
    parser.add_argument('--supplier-review-root', help='Private reviewed supplier decisions and publication evidence')
    parser.add_argument('--supplier-review-sha256', help='Independent pin of the supplier review')
    args = parser.parse_args()
    try:
        result = prepare_with_fallback(args.source_root, args.manifest_sha256,
            cutoff=market.clock.trusted_now().isoformat(), output_dir=args.output_dir,
            credit_root=args.current_credit_input_root, credit_pin=args.current_credit_request_sha256,
            fallback_root=args.fallback_source_root, fallback_pin=args.fallback_manifest_sha256,
            fallback_credit_root=args.fallback_credit_input_root,
            fallback_credit_pin=args.fallback_credit_request_sha256,
            supplier_review_root=args.supplier_review_root, supplier_review_pin=args.supplier_review_sha256)
    except (ValueError, OSError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        message = str(exc)
        blocker = message if re.fullmatch("NATIVE_HANDOFF_[A-Z_]+", message) else "INVALID_OR_UNAVAILABLE_NATIVE_SOURCE"
        print(encoded(dict(status="BLOCKED_NATIVE_INPUT_PREPARATION", blocker=blocker,
            accepted_state_changed=False)).decode(), end="")
        return 2
    print(encoded(result).decode(), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
