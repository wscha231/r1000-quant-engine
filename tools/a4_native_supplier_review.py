"""Check an owner-reviewed decision for the exact A4 Source packet."""
from __future__ import annotations

from datetime import date
from pathlib import Path
import re

from tools import a4_liquidity_analysis as liquidity, market_analysis_engine as market
from tools.build_run287_chameleon_macro_inputs import VIX_CAPTURE_LINEAGE_KEY, VIX_CAPTURE_SCHEMA
from tools.macro_history_sources import digest


SCHEMA = "a4-native-supplier-review-v1"
AUTHORITIES = frozenset({"CBOE", "ICE", "FRED"})
SCOPES = frozenset({"CURRENT_PRIVATE_RESEARCH", "AUTOMATED_COLLECTION", "PRIVATE_CLOUD_RETENTION"})
DECISIONS = ("DENIED", "CONDITIONAL", "PENDING", "APPROVED")
COMPONENTS = {
    "vix": ("Cboe historical index close", "vix_level"),
    "hy_oas": ("FRED graph current vintage", "hy_oas_level"),
    "ig_oas": ("FRED graph current vintage", "ig_oas_level"),
}
SIDECARS = {"fred:BAMLH0A0HYM2": "hy_oas", "fred:BAMLC0A0CM": "ig_oas"}
EVIDENCE_LIMIT = 256 * 1024
UNAVAILABLE = frozenset({
    "NATIVE_HANDOFF_SUPPLIER_DENIED", "NATIVE_HANDOFF_SUPPLIER_CONDITIONAL",
    "NATIVE_HANDOFF_SUPPLIER_PENDING", "NATIVE_HANDOFF_SUPPLIER_EXPIRED",
    "NATIVE_HANDOFF_SUPPLIER_RELEASE_LATE", "NATIVE_HANDOFF_SUPPLIER_PUBLICATION_REQUIRED",
    "NATIVE_HANDOFF_SUPPLIER_CANDIDATE_NOT_REVIEWED", "NATIVE_HANDOFF_SUPPLIER_NOT_EFFECTIVE",
})


def is_hash(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value) is not None


def document(value, fields, reason):
    market.need(type(value) is dict and set(value) == fields, reason)
    return value


class Review:
    """An explicitly pinned private review, with no automatic interpretation of replies."""

    def __init__(self, root, pin, cutoff, read):
        self.root = Path(root)
        self.pin = pin
        self.read = read
        self.checked_at = market.clock.stamp(cutoff)
        self.evidence = set()
        market.need(is_hash(pin), "NATIVE_HANDOFF_SUPPLIER_REVIEW_PIN")
        try:
            raw = self.read(self.root, "review.json", EVIDENCE_LIMIT)
        except FileNotFoundError:
            raise ValueError("NATIVE_HANDOFF_SUPPLIER_REVIEW_MISSING") from None
        market.need(digest(raw) == pin, "NATIVE_HANDOFF_SUPPLIER_REVIEW_HASH")
        spec = document(market.free.strict_json(raw), {"schema", "purpose", "reviewed_at", "candidates"},
                        "NATIVE_HANDOFF_SUPPLIER_REVIEW_SCHEMA")
        market.need(spec["schema"] == SCHEMA and spec["purpose"] == "PRIVATE_RESEARCH_ONLY",
                    "NATIVE_HANDOFF_SUPPLIER_REVIEW_SCOPE")
        self.reviewed_at = market.clock.stamp(spec["reviewed_at"])
        market.need(self.reviewed_at <= self.checked_at, "NATIVE_HANDOFF_SUPPLIER_FUTURE_REVIEW")
        candidates = spec["candidates"]
        market.need(type(candidates) is list and 1 <= len(candidates) <= 2,
                    "NATIVE_HANDOFF_SUPPLIER_CANDIDATE_COUNT")
        self.candidates = {}
        by_evidence = {}
        for item in candidates:
            candidate = document(item, {"manifest_sha256", "credit_request_sha256", "decisions", "publication"},
                                 "NATIVE_HANDOFF_SUPPLIER_CANDIDATE_SCHEMA")
            native, credit = candidate["manifest_sha256"], candidate["credit_request_sha256"]
            market.need(is_hash(native) and (credit is None or is_hash(credit)) and
                        (native, credit) not in self.candidates, "NATIVE_HANDOFF_SUPPLIER_CANDIDATE_BINDING")
            self.validate_decisions(candidate["decisions"])
            for authority, grant in candidate["decisions"].items():
                if grant["evidence_sha256"] is not None:
                    key = authority, grant["evidence_sha256"]
                    market.need(by_evidence.setdefault(key, grant) == grant,
                                "NATIVE_HANDOFF_SUPPLIER_CONFLICTING_DECISIONS")
            self.validate_publication(candidate["publication"])
            self.candidates[native, credit] = candidate

    def check_evidence(self, pin):
        market.need(is_hash(pin), "NATIVE_HANDOFF_SUPPLIER_EVIDENCE_PIN")
        try:
            body = self.read(self.root, "objects/" + pin, EVIDENCE_LIMIT)
        except FileNotFoundError:
            raise ValueError("NATIVE_HANDOFF_SUPPLIER_EVIDENCE_MISSING") from None
        market.need(bool(body) and digest(body) == pin, "NATIVE_HANDOFF_SUPPLIER_EVIDENCE_HASH")
        return body

    def bind_evidence(self, pin):
        if is_hash(pin) and pin in self.evidence:
            return
        self.check_evidence(pin)
        self.evidence.add(pin)

    def validate_decisions(self, rights):
        document(rights, AUTHORITIES, "NATIVE_HANDOFF_SUPPLIER_AUTHORITIES")
        for grant in rights.values():
            document(grant, {"decision", "scopes", "evidence_sha256", "effective_at", "expires_at"},
                     "NATIVE_HANDOFF_SUPPLIER_RIGHTS_SCHEMA")
            decision, scopes = grant["decision"], grant["scopes"]
            market.need(decision in DECISIONS and type(scopes) is list and
                        all(isinstance(s, str) and s in SCOPES for s in scopes) and
                        len(scopes) == len(set(scopes)), "NATIVE_HANDOFF_SUPPLIER_RIGHTS_SCOPE")
            if decision == "APPROVED":
                market.need(set(scopes) == SCOPES and
                            market.clock.stamp(grant["effective_at"]) < market.clock.stamp(grant["expires_at"]),
                            "NATIVE_HANDOFF_SUPPLIER_APPROVAL_SCOPE")
            else:
                market.need(not scopes and grant["effective_at"] is None and grant["expires_at"] is None,
                            "NATIVE_HANDOFF_SUPPLIER_UNCONFIRMED_SCOPE")
            if decision != "PENDING" or grant["evidence_sha256"] is not None:
                self.bind_evidence(grant["evidence_sha256"])

    def validate_publication(self, publications):
        slots = {*COMPONENTS, *SIDECARS}
        market.need(type(publications) is dict and publications.keys() <= slots,
                    "NATIVE_HANDOFF_SUPPLIER_PUBLICATION_SCHEMA")
        for proof in publications.values():
            document(proof, {"original_sha256", "observation_date", "available_at", "method", "evidence_sha256"},
                     "NATIVE_HANDOFF_SUPPLIER_PUBLICATION_SCHEMA")
            market.need(is_hash(proof["original_sha256"]) and
                        proof["method"] in ("PROVIDER_TIMESTAMP", "TIMED_CAPTURE"),
                        "NATIVE_HANDOFF_SUPPLIER_PUBLICATION_IDENTITY")
            day = date.fromisoformat(proof["observation_date"])
            available = market.clock.stamp(proof["available_at"])
            market.need(day.isoformat() == proof["observation_date"] and
                        day <= available.date() and available <= self.reviewed_at,
                        "NATIVE_HANDOFF_SUPPLIER_PUBLICATION_CLOCK")
            self.bind_evidence(proof["evidence_sha256"])

    def require_publication(self, files, pin, day, claimed_time, decision_time):
        if files is None:
            return "NATIVE_HANDOFF_SUPPLIER_PUBLICATION_REQUIRED"
        market.need(files["original_sha256"] == pin and files["observation_date"] == day,
                    "NATIVE_HANDOFF_SUPPLIER_PUBLICATION_BINDING")
        observed = market.clock.stamp(files["available_at"])
        market.need(observed <= claimed_time, "NATIVE_HANDOFF_SUPPLIER_BACKDATED_CLOCK")
        return "NATIVE_HANDOFF_SUPPLIER_RELEASE_LATE" if observed > decision_time else None

    def vix_capture_time(self, proof, pin):
        reason = "NATIVE_HANDOFF_SUPPLIER_VIX_CAPTURE_BINDING"
        if pin is None:
            if proof["method"] == "TIMED_CAPTURE":
                raw = self.check_evidence(proof["evidence_sha256"])
                try:
                    witness = market.free.strict_json(raw)
                except ValueError:
                    return None
                market.need(not isinstance(witness, dict) or witness.get("schema") != VIX_CAPTURE_SCHEMA, reason)
            return None
        market.need(proof["method"] == "TIMED_CAPTURE" and proof["evidence_sha256"] == pin, reason)
        witness = document(market.free.strict_json(self.check_evidence(pin)),
            {"schema", "original_sha256", "observation_date", "body_received_at_utc"}, reason)
        received = market.clock.stamp(witness["body_received_at_utc"])
        market.need(witness["schema"] == VIX_CAPTURE_SCHEMA
                    and witness["original_sha256"] == proof["original_sha256"]
                    and witness["observation_date"] == proof["observation_date"]
                    and received == market.clock.stamp(proof["available_at"]), reason)
        return received

    def require_candidate(self, manifest_pin, credit_pin, *,
                          lineage, metrics, credit_request, credit, session, cutoff):
        candidate = self.candidates.get((manifest_pin, credit_pin))
        market.need(candidate is not None, "NATIVE_HANDOFF_SUPPLIER_CANDIDATE_NOT_REVIEWED")
        proofs = candidate["publication"]
        source_rows = lineage.get("sources", [])
        market.need(isinstance(source_rows, list), "NATIVE_HANDOFF_SUPPLIER_LINEAGE")
        selected = metrics.loc[metrics["decision_date"].astype(str).eq(session)]
        blockers = []
        if VIX_CAPTURE_LINEAGE_KEY in lineage and lineage[VIX_CAPTURE_LINEAGE_KEY] is None:
            blockers.append("NATIVE_HANDOFF_SUPPLIER_PUBLICATION_REQUIRED")
        for name, (provider, component) in COMPONENTS.items():
            if name not in proofs:
                blockers.append("NATIVE_HANDOFF_SUPPLIER_PUBLICATION_REQUIRED")
                continue
            sources = [item for item in source_rows if isinstance(item, dict) and item.get("name") == name]
            market.need(len(sources) == 1 and sources[0].get("status") == "ready" and
                        sources[0].get("provider") == provider and is_hash(sources[0].get("source_sha256")),
                        "NATIVE_HANDOFF_SUPPLIER_LINEAGE")
            rows = selected.loc[selected["component"].eq(component)]
            market.need(len(rows) == 1, "NATIVE_HANDOFF_SUPPLIER_CURRENT_LEVEL_REQUIRED")
            row = rows.iloc[0]
            decision = market.clock.stamp(str(row["decision_time_utc"]))
            if name == "vix":
                proof = proofs[name]
                captured_at = self.vix_capture_time(proof, lineage.get(VIX_CAPTURE_LINEAGE_KEY))
                if captured_at is not None:
                    market.need(proof["original_sha256"] == sources[0]["source_sha256"]
                                and proof["observation_date"] == str(row["source_observation_date"]) == session,
                                "NATIVE_HANDOFF_SUPPLIER_PUBLICATION_BINDING")
                    times = market.clock.session_times(session)
                    market.need(times is not None and captured_at >= times["close"],
                                "NATIVE_HANDOFF_SUPPLIER_VIX_CAPTURE_BEFORE_CLOSE")
                    if captured_at > decision:
                        blockers.append("NATIVE_HANDOFF_SUPPLIER_RELEASE_LATE")
                        continue
            blockers.append(self.require_publication(proofs[name], sources[0]["source_sha256"],
                str(row["source_observation_date"]), market.clock.stamp(str(row["available_from"])), decision))
        credit_proofs = proofs.keys() - COMPONENTS.keys()
        market.need(credit_pin is not None or not credit_proofs,
                    "NATIVE_HANDOFF_SUPPLIER_PUBLICATION_BINDING")
        if credit_request is not None:
            supplied = market.free.strict_json(credit_request)["inputs"]
            expected = {spec["source_id"]: spec["sha256"] for spec in supplied
                        if spec["kind"] in {"macro", "macro_v2"} and spec.get("source_id") in SIDECARS}
            market.need(all(expected.get(key) == proofs[key]["original_sha256"] for key in credit_proofs),
                        "NATIVE_HANDOFF_SUPPLIER_PUBLICATION_BINDING")
        credit_ids = {spec["source_id"] for spec, _ in credit}
        if credit_pin is not None and credit_ids != SIDECARS.keys():
            blockers.append("NATIVE_HANDOFF_SUPPLIER_PUBLICATION_REQUIRED")
        for spec, body in credit:
            latest = liquidity.summarize(liquidity.parse_original(body, spec), cutoff)
            blockers.append(self.require_publication(proofs.get(spec["source_id"]), spec["sha256"],
                latest["observation_date"], market.clock.stamp(spec["collected_at"]), self.checked_at))
        # A recoverable refusal must not hide a changed original or invented
        # clock on another present member of the same candidate.
        grants = candidate["decisions"].values()
        for state in DECISIONS[:-1]:
            market.need(all(g["decision"] != state for g in grants), f"NATIVE_HANDOFF_SUPPLIER_{state}")
        market.need(all(market.clock.stamp(g["effective_at"]) <= self.checked_at for g in grants),
                    "NATIVE_HANDOFF_SUPPLIER_NOT_EFFECTIVE")
        expires = min(market.clock.stamp(g["expires_at"]) for g in grants)
        market.need(expires > self.checked_at, "NATIVE_HANDOFF_SUPPLIER_EXPIRED")
        for reason in blockers:
            if reason is not None:
                raise ValueError(reason)
        return expires

    def verify_unchanged(self):
        market.need(digest(self.read(self.root, "review.json", EVIDENCE_LIMIT)) == self.pin,
                    "NATIVE_HANDOFF_SUPPLIER_REVIEW_CHANGED")
        for pin in sorted(self.evidence):
            self.check_evidence(pin)
