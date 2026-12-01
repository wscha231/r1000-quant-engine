"""Replay an externally reviewed MCK/SPY retained-price research binding.

This bounded pilot reuses the existing private archive. The caller's reviewed
policy is the trust root; input bytes cannot install their own admission pin.
It does not grant general Source, historical PIT, ER or allocation authority.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import hashlib
import html
import re

from research.a2_research_intake_v1 import MemoryArtifacts
from research.multi_asset_v1.contracts import digest, load_json, require, stamp

_SEAL = object()
_KIND = "RETAINED_PROVIDER_ARCHIVE_RESEARCH_ONLY"
_BASIS = "PROVIDER_ADJUSTED_CLOSE_PROXY"
_ROLES = frozenset({"source_control", "rights", "rights_bundle", "source_manifest",
    "source_checkpoint", "source_execution", "source_replay", "source_price_bundle",
    "original_price_rows", "mck_asset_reference", "spy_asset_reference",
    "sec_current_ticker_map", "sec_mck_filing"})
_CLOSED = frozenset({"historical_pit", "total_return", "training", "backtest",
    "validated_er", "a5_allocation", "source_collection", "broker_trading",
    "commercial_distribution"})


@dataclass(frozen=True)
class RetainedPriceAdmission:
    """Only minted after original bytes and external policy pins are checked."""
    _seal: object
    policy_sha256: str
    registry_sha256: str
    cutoff: str
    row_sha256s: frozenset[str]
    asset_sha256s: tuple[tuple[str, str], ...]
    admission_sha256: str


def retained_price_row_verified(row, policy, cutoff, admission):
    return (type(admission) is RetainedPriceAdmission and admission._seal is _SEAL
        and admission.policy_sha256 == digest(policy)
        and stamp(admission.cutoff) == stamp(cutoff)
        and row.get("source") == "ALPACA_SIP" and row.get("return_basis") == _BASIS
        and row.get("evidence_kind") == _KIND and digest(row) in admission.row_sha256s)


def retained_price_asset_verified(asset, policy, cutoff, admission):
    return (type(admission) is RetainedPriceAdmission and admission._seal is _SEAL
        and admission.policy_sha256 == digest(policy)
        and stamp(admission.cutoff) == stamp(cutoff)
        and (asset.get("asset_id"), digest(asset)) in admission.asset_sha256s)


def verify_price_research_admission(payload, registry, policy, memory, cutoff):
    """Return an opaque seal; original input rows and clocks remain untouched.

The runtime must invoke this before admit_prices and pass the returned seal to
metadata only for retained ALPACA_SIP price rows. All original source/range/
return-basis/clock/freshness checks remain in place. Absence is not permission.
"""
    require(type(memory) is MemoryArtifacts, "retained_price_memory_required")
    ref = payload.get("price_research_admission_ref")
    require(type(ref) is dict and set(ref) == {"artifact_id", "sha256", "bytes"},
            "retained_price_admission_ref")

    def read(ref):
        require(type(ref) is dict and set(ref) == {"artifact_id", "sha256", "bytes"},
                "retained_price_evidence_ref")
        require(type(ref["bytes"]) is int and 0 < ref["bytes"] <= 8 * 1024**2,
                "retained_price_evidence_budget")
        raw = memory.read(ref["artifact_id"], ref["sha256"])
        require(len(raw) == ref["bytes"], "retained_price_evidence_size")
        return raw

    raw = read(ref)
    require(len(raw) <= 65536, "retained_price_admission_size")
    admission = load_json(raw)
    require(type(admission) is dict and set(admission) == {"schema", "purpose", "source",
        "available_at", "expires_at", "asset_bindings", "evidence_refs",
        "credential_binding", "authority"}, "retained_price_admission_shape")
    require(digest(admission) in policy.get("reviewed_pins", {}).get("price_research_admission", []),
            "unreviewed_retained_price_admission")
    require(admission["schema"] == "retained-price-research-admission-v1"
        and admission["purpose"] == "PRIVATE_NONCOMMERCIAL_RESEARCH"
        and admission["source"] == "ALPACA_SIP", "retained_price_scope")
    require(stamp(admission["available_at"]) <= stamp(cutoff) < stamp(admission["expires_at"]),
            "retained_price_admission_expired_or_future")
    require(type(admission["authority"]) is dict and set(admission["authority"]) == _CLOSED
        and all(value is False for value in admission["authority"].values()),
            "retained_price_authority_escalation")
    source_policy = policy["sources"].get("ALPACA_SIP", {})
    require(source_policy.get("required_price_research_admission") is True
        and source_policy.get("kinds") == ["price"]
        and source_policy.get("return_bases") == [_BASIS], "retained_price_policy_scope")
    evidence = admission["evidence_refs"]
    require(type(evidence) is dict and set(evidence) == _ROLES, "retained_price_evidence_roles")
    require(sum(ref["bytes"] for ref in evidence.values()) <= 16 * 1024**2,
            "retained_price_total_evidence_budget")
    objects = {role: read(ref) for role, ref in evidence.items()}
    parsed = {role: load_json(raw) for role, raw in objects.items()
              if role not in {"rights_bundle", "sec_mck_filing"}}
    control, rights = parsed["source_control"], parsed["rights"]
    require(rights.get("schema") == "a1-reviewed-account-rights-v1"
        and rights.get("provider") == "alpaca"
        and rights.get("purpose") == "PRIVATE_NONCOMMERCIAL_RESEARCH"
        and rights.get("historical_sip_allowed") is True
        and rights.get("private_retention_allowed") is True,
            "retained_price_rights_scope")
    require(control.get("credential_binding") == rights.get("credential_binding")
        == admission["credential_binding"] and re.fullmatch(r"[a-f0-9]{64}", admission["credential_binding"]),
            "retained_price_account_binding")
    require(control.get("private_noncommercial") is True and control.get("source_admission") is False
        and control.get("rights_ref", {}).get("sha256") == evidence["rights"]["sha256"],
            "retained_price_control_rights_binding")
    require(stamp(admission["expires_at"]) <= stamp(control["expires_at"]),
            "retained_price_review_outlives_source_control")
    docs = rights.get("source_documents", [])
    require(any(r.get("sha256") == evidence["rights_bundle"]["sha256"]
        and r.get("bytes") == evidence["rights_bundle"]["bytes"] for r in docs),
            "retained_price_rights_original_binding")
    # The exact original rights bundle is externally reviewed and pinned. It is
    # read and SHA/size verified above; no untrusted archive decompression occurs
    # in the consumer. Semantic purpose/account/retention fields are checked on
    # the independently bound rights record and actual source control.
    cp, manifest, execution, replay = (parsed[k] for k in
        ("source_checkpoint", "source_manifest", "source_execution", "source_replay"))
    require(cp.get("state") == "COMPLETE" and cp.get("held") == {}
        and cp.get("run_id") == manifest.get("run_id") == execution.get("source_run_id") == replay.get("source_run_id"),
            "retained_price_source_run_binding")
    require(cp.get("control_sha256") == evidence["source_control"]["sha256"],
            "retained_price_source_control_binding")
    require(cp.get("source_sha") == manifest.get("source_code_sha") == execution.get("source_code_sha"),
            "retained_price_source_code_binding")
    require(manifest.get("checkpoint", {}).get("sha256") == evidence["source_checkpoint"]["sha256"]
        and execution.get("source_operand_manifest", {}).get("sha256") == evidence["source_manifest"]["sha256"]
        and execution.get("current_261_bundle", {}).get("sha256") == evidence["source_price_bundle"]["sha256"],
            "retained_price_source_graph_binding")
    require(replay.get("status") == "PASS" and replay.get("current_source_groups_verified") == 4
        and replay.get("older_source_groups_verified") == 2 and replay.get("exact_nyse_sessions") == 261
        and replay.get("historical_pit") is False and replay.get("total_return_verified") is False,
            "retained_price_original_replay")
    require(stamp(execution["reviewed_at"]) <= stamp(admission["available_at"])
        and stamp(replay["verified_at"]) <= stamp(admission["available_at"]),
            "retained_price_evidence_available_after_review")
    bundle, original = parsed["source_price_bundle"], parsed["original_price_rows"]
    require(original.get("source_admission") is False and original.get("historical_pit_certified") is False
        and original.get("total_return_verified") is False, "retained_price_original_scope")
    require(digest(payload.get("prices")) == digest(original.get("prices")), "retained_price_original_rows_changed")
    rows = payload["prices"]
    require(type(rows) is list and len(rows) == 522 and set(r.get("asset_id") for r in rows) == {"US:MCK", "US:SPY"},
            "retained_price_cohort")
    bindings = admission["asset_bindings"]
    require(type(bindings) is list and len(bindings) == 2
        and {b.get("asset_id") for b in bindings} == {"US:MCK", "US:SPY"}, "retained_price_bindings")
    assets = {a["asset_id"]: a for a in registry["assets"]}
    tickers = parsed["sec_current_ticker_map"]
    require(tickers.get("fields") == ["cik", "name", "ticker", "exchange"], "retained_price_sec_map_schema")
    for binding in bindings:
        require(set(binding) == {"asset_id", "rowset_sha256", "registry_asset_sha256", "row_count", "first_session", "last_session"},
                "retained_price_asset_binding_shape")
        aid = binding["asset_id"]
        asset = assets.get(aid)
        require(asset is not None and asset.get("research_only") is True and asset.get("tradable") is False,
                "retained_price_registry_scope")
        require(digest(asset) == binding["registry_asset_sha256"], "retained_price_registry_changed")
        symbol = aid.split(":")[1]
        reference = parsed["mck_asset_reference" if symbol == "MCK" else "spy_asset_reference"]
        require(reference.get("symbol") == symbol and reference.get("asset_class") == "us_equity"
            and reference.get("status") == "active" and reference.get("tradable") is True,
                "retained_price_provider_identity")
        if symbol == "MCK":
            require(stamp(asset["identity_checked_at"]) <= stamp(admission["available_at"]),
                    "retained_price_identity_after_review")
            require(asset.get("provider_asset_id") == reference.get("id") and asset.get("issuer_id") == "CIK:0000927653"
                and reference.get("exchange") == "NYSE" and asset.get("exchange") == "XNYS"
                and asset.get("vehicle_type") == "COMMON", "retained_price_mck_identity")
            require(any(r[0] == 927653 and r[2] == symbol and r[3] == "NYSE" for r in tickers["data"]),
                    "retained_price_mck_sec_identity")
            cover = " ".join(html.unescape(re.sub(r"<[^>]+>", " ",
                objects["sec_mck_filing"].decode("utf-8"))).split())
            require("Common stock, $0.01 par value MCK New York Stock Exchange" in cover,
                    "retained_price_mck_share_class")
        else:
            require(reference.get("exchange") == "ARCA"
                and any(r[0] == 884394 and r[2] == symbol for r in tickers["data"]),
                    "retained_price_spy_identity")
        selected = [r for r in rows if r["asset_id"] == aid]
        require(len(selected) == binding["row_count"] == 261
            and digest(selected) == binding["rowset_sha256"]
            and [r["session"] for r in selected] == bundle["sessions"]
            and selected[0]["session"] == binding["first_session"]
            and selected[-1]["session"] == binding["last_session"] == cp["session"],
                "retained_price_rowset_binding")
        for i, row in enumerate(selected):
            require(row.get("source") == "ALPACA_SIP" and row.get("return_basis") == _BASIS
                and row.get("evidence_kind") == _KIND and row.get("raw_sha256") == evidence["source_price_bundle"]["sha256"],
                    "retained_price_row_scope")
            require(Decimal(str(row["price"])) == Decimal(bundle["prices"][symbol]["raw_close"][i])
                and Decimal(str(row["total_return_index"])) == Decimal(bundle["prices"][symbol]["split_close"][i]),
                    "retained_price_values_not_original")
            require(stamp(row["observed_at"]) <= stamp(row["available_at"]) <= stamp(row["collected_at"])
                <= stamp(admission["available_at"]), "retained_price_original_clocks")
    return RetainedPriceAdmission(_SEAL, digest(policy), digest(registry), cutoff,
        frozenset(digest(r) for r in rows),
        tuple(sorted((b["asset_id"], b["registry_asset_sha256"]) for b in bindings)),
        digest(admission))
