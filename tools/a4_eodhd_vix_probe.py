"""Check one EODHD VIX close and its actual observation time without admitting it."""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path

import requests

from tools.free_market_context import strict_json
from tools.probe_earnings_estimate_sources import BoundedSession, ProbeBlocked, eodhd_daily_lower_bound
from tools.run_daily_market_session_gate import evaluate_market_session


ENDPOINT = "https://eodhd.com/api/eod/VIX.INDX"
MAX_BYTES = 64 * 1024


def completed_session(session, at):
    try:
        requested = date.fromisoformat(session)
        if requested.isoformat() != session or not 0 <= (at.date() - requested).days <= 7:
            raise ValueError
        gate = evaluate_market_session(now_utc=at, force=True, session_date=session)
        if not gate["ready"]:
            raise ValueError
        close = datetime.fromisoformat(gate["market_close_utc"])
    except ValueError:
        raise ProbeBlocked("RECENT_COMPLETED_XNYS_SESSION_REQUIRED") from None
    return close, close + timedelta(minutes=15)


def positive_close(value):
    try:
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise InvalidOperation
        result = Decimal(str(value))
        if not result.is_finite() or not Decimal("0") < result <= Decimal("1000"):
            raise InvalidOperation
    except InvalidOperation:
        raise ProbeBlocked("INVALID_CLOSE") from None
    return result


def parse_close(raw, session):
    try:
        rows = strict_json(raw)
    except ValueError:
        raise ProbeBlocked("INVALID_VIX_RESPONSE") from None
    if rows == []:
        raise ProbeBlocked("SESSION_CLOSE_UNAVAILABLE")
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise ProbeBlocked("INVALID_VIX_RESPONSE")
    if rows[0].get("date") != session:
        raise ProbeBlocked("VIX_SESSION_MISMATCH")
    return positive_close(rows[0].get("close"))


def read_vix(transport, token, session):
    response = transport.get(ENDPOINT, params={
        "from": session, "to": session, "period": "d", "fmt": "json", "api_token": token,
    }, timeout=(5, 12), allow_redirects=False, stream=True)
    try:
        if response.status_code in (401, 403):
            raise ProbeBlocked("VIX_ACCESS_DENIED")
        if response.status_code == 429:
            raise ProbeBlocked("PROVIDER_RATE_LIMIT")
        if response.status_code != 200:
            raise ProbeBlocked("VIX_HTTP_FAILURE")
        body = bytearray()
        for chunk in response.iter_content(chunk_size=8192):
            body.extend(chunk)
            if len(body) > MAX_BYTES:
                raise ProbeBlocked("VIX_RESPONSE_TOO_LARGE")
        return bytes(body)
    finally:
        response.close()


def probe(session, token, reference=None, *, transport=None, now=lambda: datetime.now(timezone.utc)):
    """Return metadata only. The provider body and close never leave memory."""
    report = {
        "schema": "a4-eodhd-vix-probe-v1", "provider": "EODHD", "instrument": "VIX.INDX",
        "session": None, "decision_cutoff_utc": None, "response_received_at_utc": None,
        "received_by_cutoff": None, "queried_before_vix_close": None,
        "reference_close_matches": None, "http_attempts": 0,
        "api_units_reserved": 0, "source_admission": False, "historical_pit_verified": False,
    }
    if transport is None:
        with requests.Session() as http:
            http.trust_env = False
            return probe(session, token, reference, transport=http, now=now)
    stage = "PREFLIGHT"
    try:
        _, cutoff = completed_session(session, now())
        report.update(session=session, decision_cutoff_utc=cutoff.isoformat())
        expected_close = None if reference is None else positive_close(reference)
        if not token:
            raise ProbeBlocked("EODHD_KEY_UNAVAILABLE")
        stage = "QUOTA"
        started = now()
        report["http_attempts"] = 1
        account = BoundedSession(1, 0, transport=transport).get(
            "https://eodhd.com/api/user", params={"api_token": token}, timeout=(5, 12),
        ).json()
        if eodhd_daily_lower_bound(account, started, now()) < 1:
            raise ProbeBlocked("EODHD_QUOTA_UNAVAILABLE")
        stage = "VIX"
        request_started = now()
        report["queried_before_vix_close"] = request_started < cutoff
        report.update(http_attempts=2, api_units_reserved=1)
        raw = read_vix(transport, token, session)
        received = now()
        if received < request_started:
            raise ProbeBlocked("INVALID_OBSERVATION_CLOCK")
        report.update(response_received_at_utc=received.isoformat(), received_by_cutoff=received <= cutoff)
        value = parse_close(raw, session)
        if expected_close is not None:
            report["reference_close_matches"] = value == expected_close
            if value != expected_close:
                raise ProbeBlocked("REFERENCE_CLOSE_MISMATCH")
        if request_started < cutoff:
            report["status"] = "CLOSE_FINALITY_UNVERIFIED"
        else:
            report["status"] = "OBSERVED_BY_CUTOFF" if received == cutoff else "OBSERVED_AFTER_CUTOFF"
    except ProbeBlocked as exc:
        report["status"] = str(exc)
    except (requests.RequestException, ValueError):
        # Provider exceptions can include account data and credential-bearing URLs.
        report["status"] = f"{stage}_REQUEST_OR_RESPONSE_FAILED"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", required=True)
    parser.add_argument("--reference-close")
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    report = probe(args.session, os.environ.get("EODHD_API_KEY"), args.reference_close)
    with args.receipt.open("x", encoding="utf-8") as out:
        json.dump(report, out, sort_keys=True, indent=2)
        out.write("\n")
    print(report["status"])
    return 0 if report["status"] in {"OBSERVED_BY_CUTOFF", "OBSERVED_AFTER_CUTOFF"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
