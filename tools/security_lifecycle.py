#!/usr/bin/env python3
"""Point-in-time security lifecycle contract shared by Run287 consumers.

The component deliberately separates issuer/security identity from a trading
symbol.  It never removes an economic security merely because a quote is
missing.  A terminal event becomes actionable only after its effective date,
its exact public availability time, and an approved evidence review all agree.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import pandas as pd


SCHEMA_VERSION = "run287-security-lifecycle-v1"
BLOCKED_STATUS = "BLOCKED_LIFECYCLE_EVIDENCE"
BLOCKED_NON_USD_LIFECYCLE_PROCEEDS = "BLOCKED_NON_USD_LIFECYCLE_PROCEEDS"
TERMINAL_EVENT_TYPES = {"cash_merger", "liquidation", "bankruptcy", "delisting"}
IDENTITY_EVENT_TYPES = {"ticker_change", "security_successor"}
EVENT_TYPES = TERMINAL_EVENT_TYPES | IDENTITY_EVENT_TYPES
REQUIRED_COLUMNS = {
    "stable_security_id",
    "stable_issuer_id",
    "ticker",
    "aliases",
    "event_type",
    "available_from",
    "effective_date",
    "last_trading_date",
    "predecessor_security_id",
    "successor_security_id",
    "successor_ticker",
    "cash_consideration",
    "delisting_proceeds",
    "currency",
    "source_url",
    "accession_number",
    "stable_event_id",
    "source_sha256",
    "exact_available_from",
    "evidence_status",
    "review_status",
    "notes",
}
VERIFIED_EVIDENCE = {"verified"}
APPROVED_REVIEW = {"approved"}
TRUE_VALUES = {"1", "true", "yes", "y"}
STABLE_ID_RE = re.compile(r"^[A-Z][A-Z0-9_.:-]{2,127}$")
TICKER_RE = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,14}$")


class SecurityLifecycleError(ValueError):
    """Fail-closed lifecycle contract error with a machine-readable status."""

    def __init__(self, reason: str, *, status: str = BLOCKED_STATUS) -> None:
        super().__init__(f"{status}:{reason}")
        self.status = status
        self.reason = reason


def _ticker(value: Any) -> str:
    text = str(value or "").strip().upper()
    return "" if text in {"", "NAN", "NONE"} else text


def _bool(value: Any) -> bool:
    return str(value or "").strip().lower() in TRUE_VALUES


def _aliases(value: Any, ticker: str) -> tuple[str, ...]:
    values = {_ticker(item) for item in str(value or "").split("|")}
    values.add(ticker)
    return tuple(sorted(item for item in values if item))


def _utc(value: Any) -> pd.Timestamp:
    parsed = pd.to_datetime(value, errors="coerce", utc=True)
    if pd.isna(parsed):
        raise SecurityLifecycleError("invalid_available_from")
    return pd.Timestamp(parsed)


def _date(value: Any, *, field: str, required: bool = True) -> pd.Timestamp | None:
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed):
        if required:
            raise SecurityLifecycleError(f"invalid_{field}")
        return None
    return pd.Timestamp(parsed).normalize()


def _number(value: Any) -> float | None:
    text = "" if value is None else str(value).strip()
    if not text:
        return None
    # Preserve the exact float encoded by the reviewed decimal. Never
    # conflate an invalid or underflowing amount with verified zero.
    if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", text):
        return None
    parsed = float(text)
    if not math.isfinite(parsed) or (parsed == 0 and re.search("[1-9]", text.lower().split("e")[0])):
        return None
    return parsed


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_hash(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class SecurityLifecycleSnapshot:
    source_path: Path | None
    source_sha256: str
    session_date: str
    decision_time_utc: str
    applicable_events: pd.DataFrame
    terminal_events: pd.DataFrame
    identity_events: pd.DataFrame
    terminal_tickers: frozenset[str]
    provider_symbol_overrides: dict[str, str]
    provider_symbol_links: dict[str, dict[str, Any]]
    snapshot_hash: str
    settlement_payload: dict[str, Any] | None = None

    def audit(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "source_path": str(self.source_path) if self.source_path is not None else "",
            "source_sha256": self.source_sha256,
            "session_date": self.session_date,
            "decision_time_utc": self.decision_time_utc,
            "applicable_event_count": int(len(self.applicable_events)),
            "terminal_event_count": int(len(self.terminal_events)),
            "identity_event_count": int(len(self.identity_events)),
            "terminal_tickers": sorted(self.terminal_tickers),
            "provider_symbol_overrides": dict(sorted(self.provider_symbol_overrides.items())),
            "provider_symbol_links": {
                key: dict(sorted(value.items()))
                for key, value in sorted(self.provider_symbol_links.items())
            },
            "snapshot_hash": self.snapshot_hash,
            "pit_universe_label_clean": False,
            "survivorship_coverage_claimed": False,
        }


def empty_snapshot(
    *, session_date: pd.Timestamp, decision_time_utc: pd.Timestamp
) -> SecurityLifecycleSnapshot:
    columns = sorted(REQUIRED_COLUMNS)
    empty = pd.DataFrame(columns=columns)
    session = pd.Timestamp(session_date).normalize().date().isoformat()
    decision = _utc(decision_time_utc).isoformat()
    payload = {
        "schema_version": SCHEMA_VERSION,
        "session_date": session,
        "events": [],
    }
    return SecurityLifecycleSnapshot(
        source_path=None,
        source_sha256="",
        session_date=session,
        decision_time_utc=decision,
        applicable_events=empty.copy(),
        terminal_events=empty.copy(),
        identity_events=empty.copy(),
        terminal_tickers=frozenset(),
        provider_symbol_overrides={},
        provider_symbol_links={},
        snapshot_hash=canonical_hash(payload),
    )


def load_security_lifecycle(path: Path) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(f"security_lifecycle_events_missing:{path}")
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = sorted(REQUIRED_COLUMNS - set(frame.columns))
    if missing:
        raise SecurityLifecycleError("columns_missing:" + ",".join(missing))
    if frame.empty:
        return frame.reindex(columns=sorted(REQUIRED_COLUMNS))

    out = frame.copy()
    out["ticker"] = out["ticker"].map(_ticker)
    out["successor_ticker"] = out["successor_ticker"].map(_ticker)
    for column in (
        "stable_security_id",
        "stable_issuer_id",
        "predecessor_security_id",
        "successor_security_id",
        "stable_event_id",
    ):
        out[column] = out[column].astype(str).str.strip().str.upper()
    out["event_type"] = out["event_type"].astype(str).str.strip().str.lower()
    out["evidence_status"] = out["evidence_status"].astype(str).str.strip().str.lower()
    out["review_status"] = out["review_status"].astype(str).str.strip().str.lower()
    out["currency"] = out["currency"].astype(str).str.strip().str.upper()
    out["exact_available_from"] = out["exact_available_from"].map(_bool)
    out["available_from"] = pd.to_datetime(out["available_from"], errors="coerce", utc=True)
    out["effective_date"] = pd.to_datetime(out["effective_date"], errors="coerce").dt.normalize()
    out["last_trading_date"] = pd.to_datetime(
        out["last_trading_date"], errors="coerce"
    ).dt.normalize()
    out["cash_consideration"] = out["cash_consideration"].map(_number)
    out["delisting_proceeds"] = out["delisting_proceeds"].map(_number)
    out["aliases_normalized"] = ["|".join(_aliases(value, ticker)) for value, ticker in zip(out["aliases"], out["ticker"])]

    stable_ok = out["stable_security_id"].str.fullmatch(STABLE_ID_RE)
    issuer_ok = out["stable_issuer_id"].str.fullmatch(STABLE_ID_RE)
    event_id_ok = out["stable_event_id"].str.fullmatch(STABLE_ID_RE)
    ticker_ok = out["ticker"].str.fullmatch(TICKER_RE)
    sha_ok = out["source_sha256"].astype(str).str.fullmatch(r"[0-9a-fA-F]{64}")
    url_ok = out["source_url"].astype(str).str.startswith("https://")
    structural_bad = (
        ~stable_ok
        | ~issuer_ok
        | ~event_id_ok
        | ~ticker_ok
        | ~out["event_type"].isin(EVENT_TYPES)
        | out["available_from"].isna()
        | out["effective_date"].isna()
        | ~sha_ok
        | ~url_ok
    )
    if structural_bad.any():
        ids = out.loc[structural_bad, "stable_event_id"].replace("", "<blank>").tolist()
        raise SecurityLifecycleError("invalid_rows:" + ",".join(ids))

    for row in out.itertuples(index=False):
        aliases = set(str(row.aliases_normalized).split("|"))
        if any(not TICKER_RE.fullmatch(alias) for alias in aliases if alias):
            raise SecurityLifecycleError(f"invalid_alias:{row.stable_event_id}")
        if row.event_type in TERMINAL_EVENT_TYPES and pd.isna(row.last_trading_date):
            raise SecurityLifecycleError(f"missing_last_trading_date:{row.stable_event_id}")
        if row.event_type in IDENTITY_EVENT_TYPES:
            if pd.isna(row.last_trading_date):
                raise SecurityLifecycleError(f"missing_last_trading_date:{row.stable_event_id}")
            if pd.Timestamp(row.last_trading_date) >= pd.Timestamp(row.effective_date):
                raise SecurityLifecycleError(
                    f"identity_cutover_not_after_last_trade:{row.stable_event_id}"
                )
            if not row.successor_ticker or not TICKER_RE.fullmatch(row.successor_ticker):
                raise SecurityLifecycleError(f"missing_successor_ticker:{row.stable_event_id}")
            if not STABLE_ID_RE.fullmatch(row.predecessor_security_id or ""):
                raise SecurityLifecycleError(f"invalid_predecessor_security_id:{row.stable_event_id}")
            if not STABLE_ID_RE.fullmatch(row.successor_security_id or ""):
                raise SecurityLifecycleError(f"invalid_successor_security_id:{row.stable_event_id}")
            if row.event_type == "ticker_change" and not (
                row.stable_security_id
                == row.predecessor_security_id
                == row.successor_security_id
            ):
                raise SecurityLifecycleError(f"ticker_change_security_mismatch:{row.stable_event_id}")
    return out.sort_values(["available_from", "stable_event_id"]).reset_index(drop=True)


def _event_is_verified(row: Any) -> bool:
    return bool(
        row.exact_available_from
        and row.evidence_status in VERIFIED_EVIDENCE
        and row.review_status in APPROVED_REVIEW
    )


def _terminal_proceeds(row: Any) -> float | None:
    if row.event_type == "cash_merger":
        value = _number(row.cash_consideration)
        return value if value is not None and value > 0 else None
    value = _number(row.delisting_proceeds)
    return value if value is not None and value >= 0 else None


def _policy_reserve(row: dict, symbol: str) -> bool:
    """A materialized cash reserve has no equity ID to inherit."""
    from tools.reserve_asset_policy import RESERVE_MODES, resolve_reserve_asset_policy

    mode = str(row.get("reserve_asset_mode", ""))
    for name in RESERVE_MODES:
        policy = resolve_reserve_asset_policy(name)
        if policy.tradeable and policy.asset_ticker == symbol:
            return mode == policy.mode or _bool(row.get("reserve_asset"))
    return False


def security_bindings(*frames: pd.DataFrame) -> dict[str, str]:
    """Consistent security IDs from the already selected, dated input rows.

    Do not infer an ID for a held or pending position from a different target.
    Legacy symbol-only inputs stay separate from explicit security bindings.
    """
    bindings: dict[str, str] = {}
    unbound = set()
    for frame in frames:
        if frame is None or frame.empty or "ticker" not in frame:
            continue
        for row in frame.to_dict("records"):
            symbol = _ticker(row["ticker"])
            if symbol in {"", "CASH", "__CASH__"}:
                continue
            if "stable_security_id" not in row:
                unbound.add(symbol)
                continue
            raw = row["stable_security_id"]
            sid = "" if pd.isna(raw) else _ticker(raw)
            if not sid and _policy_reserve(row, symbol):
                unbound.add(symbol)
                continue
            if not STABLE_ID_RE.fullmatch(sid):
                raise SecurityLifecycleError(f"invalid_security_binding:{symbol}")
            if bindings.setdefault(symbol, sid) != sid:
                raise SecurityLifecycleError(f"conflicting_security_binding:{symbol}")
    if unbound.intersection(bindings):
        raise SecurityLifecycleError("mixed_bound_and_unbound_security")
    return bindings


def _matches_id(candidate: str, expected: str) -> bool:
    # A different ID namespace is not evidence of a different security.
    if (candidate != expected and (":" not in candidate or ":" not in expected
            or candidate.partition(":")[0] != expected.partition(":")[0])):
        raise SecurityLifecycleError("incomparable_security_ids")
    return candidate == expected


def _relevant_events(known: pd.DataFrame, active: set[str] | None,
                     bindings: dict[str, str], *, scoring: bool, economic: bool) -> pd.DataFrame:
    selected = set()
    ids = set()
    identities = {}
    for index, row in known.iterrows():
        aliases = set(row.aliases_normalized.split("|")) | {row.successor_ticker}
        candidates = aliases - {""} if active is None else aliases & active
        if (candidates and row.event_type == "security_successor"
                and row.predecessor_security_id != row.successor_security_id
                and (scoring or economic)):
            successor = row.successor_ticker
            if successor == row.ticker and scoring:
                raise SecurityLifecycleError(f"reused_symbol_price_history_unverified:{successor}")
            if candidates == {successor} and bindings.get(successor) == row.successor_security_id:
                # A directly identified successor has its own chain. Following
                # the predecessor would import an unrelated issuer and history.
                continue
            raise SecurityLifecycleError("successor_requires_economic_terms")
        for symbol in candidates:
            expected = (row.successor_security_id if symbol == row.successor_ticker
                        else row.stable_security_id)
            if symbol not in bindings or _matches_id(bindings[symbol], expected):
                if identities.setdefault(symbol, expected) != expected:
                    raise SecurityLifecycleError(f"ambiguous_symbol_identity:{symbol}")
                selected.add(index)
                ids.add(row.stable_security_id)
            elif scoring:
                # A bound current ID proves the old event belongs elsewhere.
                # A symbol-only cache still lacks a verified history start.
                raise SecurityLifecycleError(f"reused_symbol_price_history_unverified:{symbol}")
    for symbol, sid in bindings.items():
        if sid in set(known.stable_security_id) and symbol not in identities:
            raise SecurityLifecycleError(f"unverified_alias_for_security:{symbol}")
    # Only a continuous identity can extend a chain. Never follow a symbol
    # across issuers or turn a stock acquisition into an implicit 1:1 swap.
    relevant = known.loc[known.index.isin(selected) | known.stable_security_id.isin(ids)].copy()
    for index, row in relevant.iterrows():
        aliases = set(row.aliases_normalized.split("|"))
        if row.event_type in TERMINAL_EVENT_TYPES:
            same = relevant.loc[(relevant.stable_security_id == row.stable_security_id)
                                & (relevant.event_type == "ticker_change")]
            for change in same.itertuples(index=False):
                if (change.stable_issuer_id != row.stable_issuer_id
                        or change.effective_date > row.last_trading_date):
                    raise SecurityLifecycleError("invalid_terminal_identity_chain")
                aliases.update(change.aliases_normalized.split("|"))
                aliases.add(change.successor_ticker)
        for symbol in aliases.intersection(bindings):
            expected = (row.successor_security_id if symbol == row.successor_ticker
                        else row.stable_security_id)
            if not _matches_id(bindings[symbol], expected):
                raise SecurityLifecycleError(f"ambiguous_active_alias:{symbol}")
        relevant.at[index, "aliases_normalized"] = "|".join(sorted(aliases))
    return relevant


def _resolve_cutovers(identity: pd.DataFrame) -> tuple[dict, dict]:
    direct = {}
    for row in identity.itertuples(index=False):
        successor = row.successor_ticker
        for alias in row.aliases_normalized.split("|"):
            if not alias or alias == successor:
                continue
            if alias in direct:
                raise SecurityLifecycleError(f"conflicting_successor:{alias}")
            direct[alias] = row
    links = {}
    for first in direct:
        current = first
        seen = set()
        steps = []
        while current in direct:
            if current in seen:
                raise SecurityLifecycleError(f"cyclic_successor:{first}")
            seen.add(current)
            row = direct[current]
            if steps:
                initial = direct[first]
                if (row.event_type != "ticker_change" or initial.event_type != "ticker_change"
                        or row.stable_security_id != initial.stable_security_id
                        or row.stable_issuer_id != initial.stable_issuer_id
                        or row.last_trading_date < pd.Timestamp(steps[-1]["effective_date"])):
                    raise SecurityLifecycleError(f"invalid_successor_chain:{first}")
            steps.append({
                "stable_event_id": str(row.stable_event_id),
                "predecessor_ticker": current,
                "successor_ticker": row.successor_ticker,
                "effective_date": row.effective_date.date().isoformat(),
                "last_trading_date": row.last_trading_date.date().isoformat(),
            })
            current = row.successor_ticker
        link = steps[0].copy()
        if len(steps) > 1:
            link.update(successor_ticker=current, effective_date=steps[-1]["effective_date"],
                        cutovers=steps)
        links[first] = link
    return {key: link["successor_ticker"] for key, link in links.items()}, links


def symbol_link_at(link: dict, day: pd.Timestamp) -> dict:
    """Select the effective leg, including the non-trading gap before it."""
    steps = link.get("cutovers") or [link]
    day = pd.Timestamp(day).normalize()
    for step in reversed(steps):
        if day >= pd.Timestamp(step["effective_date"]):
            return step
        if day > pd.Timestamp(step["last_trading_date"]):
            raise SecurityLifecycleError("symbol_in_cutover_gap")
    return steps[0]


def intermediate_history(link: dict, read) -> list[pd.DataFrame]:
    """Do not splice a final symbol backwards through an intermediate name."""
    steps = link.get("cutovers", [])
    pieces = []
    if not steps:
        return pieces
    import pandas_market_calendars as mcal

    calendar = mcal.get_calendar("NYSE")
    for left, right in zip(steps, steps[1:]):
        start = pd.Timestamp(left["effective_date"])
        end = pd.Timestamp(right["last_trading_date"])
        frame = read(left["successor_ticker"]) if read else None
        if frame is None or frame.empty:
            raise SecurityLifecycleError("missing_intermediate_prices")
        dates = pd.to_datetime(frame.index, utc=True).tz_localize(None).normalize()
        block = frame.copy()
        block.index = dates
        block = block.loc[(dates >= start) & (dates <= end)]
        sessions = calendar.valid_days(start, end).tz_localize(None)
        if not block.index.equals(sessions):
            raise SecurityLifecycleError("intermediate_session_mismatch")
        close = "Close" if "Close" in block else "close"
        if (close not in block or not pd.to_numeric(block[close], errors="coerce").between(
                0, float("inf"), inclusive="neither").all()):
            raise SecurityLifecycleError("invalid_intermediate_prices")
        if block.empty:
            raise SecurityLifecycleError("incomplete_intermediate_prices")
        pieces.append(block)
    return pieces


def resolve_security_lifecycle(
    path: Path | None,
    *,
    session_date: pd.Timestamp,
    decision_time_utc: pd.Timestamp,
    active_tickers: Iterable[str] | None = None,
    active_security_ids: dict[str, str] | None = None,
    require_bound_price_history: bool = False,
    require_economic_continuity: bool = False,
) -> SecurityLifecycleSnapshot:
    session = pd.Timestamp(session_date).normalize()
    decision = _utc(decision_time_utc)
    if path is None:
        return empty_snapshot(session_date=session, decision_time_utc=decision)
    source = Path(path)
    frame = load_security_lifecycle(source)
    known = frame.loc[
        frame["effective_date"].le(session) & frame["available_from"].le(decision)
    ].copy()
    if known.empty:
        base = empty_snapshot(session_date=session, decision_time_utc=decision)
        return SecurityLifecycleSnapshot(
            **{**base.__dict__, "source_path": source, "source_sha256": file_sha256(source)}
        )

    active = None if active_tickers is None else {_ticker(value) for value in active_tickers}
    bindings = active_security_ids or {}
    for symbol, sid in bindings.items():
        if (not TICKER_RE.fullmatch(symbol) or not STABLE_ID_RE.fullmatch(sid)
                or (active is not None and symbol not in active)):
            raise SecurityLifecycleError("invalid_active_security_ids")
    terminals = known.loc[known["event_type"].isin(TERMINAL_EVENT_TYPES)].copy()
    duplicate_ids = terminals.loc[
        terminals["stable_security_id"].duplicated(False), "stable_security_id"
    ].unique()
    if len(duplicate_ids):
        raise SecurityLifecycleError(
            "duplicate_active_terminal_events:" + ",".join(sorted(map(str, duplicate_ids)))
        )

    relevant = _relevant_events(
        known, active, bindings, scoring=require_bound_price_history,
        economic=require_economic_continuity,
    )
    if relevant.empty:
        base = empty_snapshot(session_date=session, decision_time_utc=decision)
        return SecurityLifecycleSnapshot(
            **{**base.__dict__, "source_path": source, "source_sha256": file_sha256(source),
               "snapshot_hash": canonical_hash([base.snapshot_hash, bindings]) if bindings else base.snapshot_hash}
        )

    unverified = relevant.loc[
        ~relevant.apply(lambda row: _event_is_verified(row), axis=1)
    ]
    if not unverified.empty:
        raise SecurityLifecycleError(
            "unverified_active_events:" + ",".join(unverified["stable_event_id"].tolist())
        )

    relevant_terminals = relevant.loc[
        relevant["event_type"].isin(TERMINAL_EVENT_TYPES)
    ].copy()
    missing_proceeds: list[str] = []
    proceeds: list[float] = []
    for row in relevant_terminals.itertuples(index=False):
        value = _terminal_proceeds(row)
        if value is None:
            missing_proceeds.append(str(row.stable_event_id))
            proceeds.append(float("nan"))
        else:
            proceeds.append(value)
    if missing_proceeds:
        raise SecurityLifecycleError("missing_verified_proceeds:" + ",".join(missing_proceeds))
    if not relevant_terminals.empty:
        non_usd = relevant_terminals.loc[
            relevant_terminals["currency"].ne("USD"), "stable_event_id"
        ].tolist()
        if non_usd:
            raise SecurityLifecycleError(
                "non_usd_terminal_proceeds:" + ",".join(map(str, non_usd)),
                status=BLOCKED_NON_USD_LIFECYCLE_PROCEEDS,
            )
        relevant_terminals["verified_proceeds"] = proceeds
        if (relevant_terminals["last_trading_date"] > relevant_terminals["effective_date"]).any():
            bad = relevant_terminals.loc[
                relevant_terminals["last_trading_date"] > relevant_terminals["effective_date"],
                "stable_event_id",
            ].tolist()
            raise SecurityLifecycleError("last_trade_after_effective_date:" + ",".join(bad))
    proceeds_by_event = {
        str(row.stable_event_id): float(row.verified_proceeds)
        for row in relevant_terminals.itertuples(index=False)
    }

    identity = relevant.loc[relevant["event_type"].isin(IDENTITY_EVENT_TYPES)].copy()
    if require_economic_continuity or require_bound_price_history:
        for row in identity.itertuples(index=False):
            if row.event_type != "security_successor":
                continue
            if not (row.predecessor_security_id == row.stable_security_id == row.successor_security_id):
                # The approved mapping is evidence of a successor, not an
                # exchange ratio, a cash settlement or an instruction to buy.
                raise SecurityLifecycleError("successor_requires_economic_terms")
    overrides, links = _resolve_cutovers(identity)

    terminal_tickers: set[str] = set()
    for row in relevant_terminals.itertuples(index=False):
        terminal_tickers.update(_aliases(row.aliases_normalized, _ticker(row.ticker)))

    audit_rows = []
    for row in relevant.to_dict("records"):
        audit_rows.append(
            {
                "stable_event_id": row["stable_event_id"],
                "stable_security_id": row["stable_security_id"],
                "ticker": row["ticker"],
                "event_type": row["event_type"],
                "available_from": pd.Timestamp(row["available_from"]).isoformat(),
                "effective_date": pd.Timestamp(row["effective_date"]).date().isoformat(),
                "last_trading_date": (
                    pd.Timestamp(row["last_trading_date"]).date().isoformat()
                    if pd.notna(row["last_trading_date"])
                    else None
                ),
                "predecessor_security_id": row["predecessor_security_id"],
                "successor_security_id": row["successor_security_id"],
                "successor_ticker": row["successor_ticker"],
                "aliases_normalized": row["aliases_normalized"],
                "currency": row["currency"],
                "verified_proceeds": (
                    proceeds_by_event.get(str(row["stable_event_id"]))
                ),
                "source_sha256": row["source_sha256"],
            }
        )
    payload = {
        "schema_version": SCHEMA_VERSION,
        "session_date": session.date().isoformat(),
        "events": audit_rows,
        **({"active_security_ids": bindings} if bindings else {}),
    }
    snapshot_hash = canonical_hash(payload)
    return SecurityLifecycleSnapshot(
        source_path=source,
        source_sha256=file_sha256(source),
        session_date=session.date().isoformat(),
        decision_time_utc=decision.isoformat(),
        applicable_events=relevant.reset_index(drop=True),
        terminal_events=relevant_terminals.reset_index(drop=True),
        identity_events=identity.reset_index(drop=True),
        terminal_tickers=frozenset(terminal_tickers),
        provider_symbol_overrides=overrides,
        provider_symbol_links=links,
        snapshot_hash=snapshot_hash,
        settlement_payload=payload if not relevant_terminals.empty else None,
    )


def filter_terminal_tickers(
    frame: pd.DataFrame,
    snapshot: SecurityLifecycleSnapshot,
    *,
    ticker_column: str = "ticker",
) -> pd.DataFrame:
    if frame.empty or not snapshot.terminal_tickers:
        return frame.copy()
    tickers = frame[ticker_column].map(_ticker)
    if "stable_security_id" not in frame:
        return frame.loc[~tickers.isin(snapshot.terminal_tickers)].copy()
    terminated = set(snapshot.terminal_events["stable_security_id"])
    keep = []
    for ticker, row in zip(tickers, frame.to_dict("records")):
        raw = row["stable_security_id"]
        if ticker in {"CASH", "__CASH__"}:
            keep.append(True)
            continue
        sid = "" if pd.isna(raw) else _ticker(raw)
        if not sid and _policy_reserve(row, ticker):
            keep.append(ticker not in snapshot.terminal_tickers)
            continue
        if not STABLE_ID_RE.fullmatch(sid):
            raise SecurityLifecycleError(f"invalid_security_binding:{ticker}")
        if ticker in snapshot.terminal_tickers and sid not in terminated:
            for row in snapshot.terminal_events.itertuples(index=False):
                if ticker in row.aliases_normalized.split("|"):
                    _matches_id(sid, row.stable_security_id)
        keep.append(sid not in terminated)
    return frame.loc[keep].copy()


def verified_settlement_by_ticker(
    snapshot: SecurityLifecycleSnapshot,
) -> dict[str, dict[str, Any]]:
    settlements: dict[str, dict[str, Any]] = {}
    for row in snapshot.terminal_events.to_dict("records"):
        payload = {
            **row,
            "verified_proceeds": float(row["verified_proceeds"]),
        }
        for alias in _aliases(row.get("aliases_normalized"), _ticker(row.get("ticker"))):
            if alias in settlements:
                raise SecurityLifecycleError(f"duplicate_terminal_alias:{alias}")
            settlements[alias] = payload
    return settlements
