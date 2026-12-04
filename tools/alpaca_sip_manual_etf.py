"""Fixed September ETF profile for the existing private Alpaca workflow."""

import csv
import io
import os
import re
import sys
import tempfile
import zipfile
from collections import deque
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlencode

from tools import alpaca_sip_campaign as campaign
from tools import alpaca_sip_private_backfill_v1 as capture
from tools.twelve_private_capture import (
    OwnerDrive, Refused, credential_safe_json, decode, digest, encoded, http, require,
)

SCHEMA = "a1-sip-september-etf-pilot-v1"
NONCE = "a1-etf-sept-202609-v1"
OWNER_TAG = "A1_SIP_SEPTEMBER_ETF_GRANT "
SYMBOLS = ("SPY", "QQQ", "IWM", "XLC")
RAW_SYMBOLS = ("IWM", "XLC")
SESSIONS = tuple(f"2026-09-{day:02d}" for day in (14, 15, 16, 17, 18, 21, 22, 23, 24, 25))
ARCHIVE_SHA = "44c162dbef6334e647ee916fc95e0b94f48247ffb6102a4327b36145609a191b"
ORIGIN = "https://data.alpaca.markets"
BARS = "/v2/stocks/bars"
ACTIONS = "/v1/corporate-actions"
CAPS = dict(provider_gets=5, drive_requests=64, drive_bytes=64 << 20, storage_bytes=8 << 20)
PAGE_BYTES = 1 << 20
RIGHTS_BYTES = 256 << 10
PINS = (*campaign.PINS, campaign.REVISION_MODULE, "tools/alpaca_sip_manual_etf.py")
ACTION_TYPES = {
    "cash_dividends": ("cash_dividend", "symbol"),
    "stock_dividends": ("stock_dividend", "symbol"),
    "capital_gains_distributions": ("capital_gains_distribution", "symbol"),
    "forward_splits": ("forward_split", "symbol"),
    "reverse_splits": ("reverse_split", "symbol"),
    "unit_splits": ("unit_split", "old_symbol"),
    "spin_offs": ("spin_off", "source_symbol"),
}


def is_hex(value, width):
    return isinstance(value, str) and re.fullmatch(rf"[0-9a-f]{{{width}}}", value) is not None


def drive_id(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{10,100}", value) is not None


def check_ref(ref, limit):
    require(isinstance(ref, dict) and set(ref) == {"file_id", "sha256", "bytes"}
            and drive_id(ref["file_id"]) and is_hex(ref["sha256"], 64)
            and type(ref["bytes"]) is int and 0 < ref["bytes"] <= limit, "ETF_OBJECT_REF")


def validate(control):
    require(isinstance(control, dict) and set(control) == {"schema", "nonce", "authorization", "grant_reference"}
            and control["schema"] == SCHEMA and control["nonce"] == NONCE, "ETF_CONTROL")
    auth = control["authorization"]
    require(isinstance(auth, dict) and set(auth) == {
        "expected_master", "deployment", "code_pins", "not_before_utc", "expires_at_utc",
        "root_folder", "evidence_folder", "archive_folder", "archive_ref", "rights_ref",
        "owner_sha256", "meter_caps",
    }, "ETF_AUTH")
    deployment = auth["deployment"]
    require(is_hex(auth["expected_master"], 40) and isinstance(deployment, dict)
            and set(deployment) == {"pull_request", "reviewed_head"}
            and type(deployment["pull_request"]) is int and deployment["pull_request"] > 0
            and is_hex(deployment["reviewed_head"], 40), "ETF_DEPLOYMENT")
    require(isinstance(auth["code_pins"], dict) and set(auth["code_pins"]) == set(PINS)
            and all(is_hex(pin, 64) for pin in auth["code_pins"].values()), "ETF_PINS")
    require(all(drive_id(auth[field]) for field in ("root_folder", "evidence_folder", "archive_folder"))
            and is_hex(auth["owner_sha256"], 64) and isinstance(auth["meter_caps"], dict)
            and set(auth["meter_caps"]) == set(CAPS)
            and all(type(auth["meter_caps"][key]) is int and auth["meter_caps"][key] == cap
                    for key, cap in CAPS.items()), "ETF_BOUNDS")
    check_ref(auth["rights_ref"], RIGHTS_BYTES)
    check_ref(auth["archive_ref"], PAGE_BYTES)
    require(auth["archive_ref"]["sha256"] == ARCHIVE_SHA, "ETF_ARCHIVE_PIN")
    require(all(isinstance(auth[key], str) for key in ("not_before_utc", "expires_at_utc"))
            and campaign.utc(auth["not_before_utc"]) < campaign.utc(auth["expires_at_utc"]),
            "ETF_APPROVAL_WINDOW")
    require(isinstance(control["grant_reference"], str), "ETF_GRANT_REFERENCE")
    return auth


def event_control():
    event_path = os.environ.get("GITHUB_EVENT_PATH", "")
    require(event_path and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
            and all(not os.environ.get(name) for name in (
                "INPUT_CAMPAIGN_CONTROL", "INPUT_PRIVATE_ROOT_FOLDER_ID", "INPUT_PRIVATE_DATA_FOLDER_ID",
                "INPUT_RESUME_FILE_ID", "INPUT_RESUME_SHA256")), "ETF_PRIVATE_EVENT")
    event = campaign.bounded_json(event_path, 65536)
    inputs = event.get("inputs") if isinstance(event, dict) else None
    require(isinstance(inputs, dict) and all(inputs.get(name) == value for name, value in {
        "campaign_nonce": NONCE, "private_root_folder_id": "PRIVATE_CONTROL",
        "private_data_folder_id": "PRIVATE_CONTROL", "end_date": "2026-09-26",
        "max_new_symbols": "4", "private_research_authorized": "true",
        "noncommercial_terms_acknowledged": "true",
    }.items()) and all(not inputs.get(name) for name in ("resume_file_id", "resume_sha256")),
            "ETF_EVENT_SCOPE")
    raw = inputs.get("campaign_control")
    require(isinstance(raw, str) and 0 < len(raw.encode()) <= 16384, "ETF_EVENT_SIZE")
    control = decode(raw)
    validate(control)
    return control


def grant_terms(auth):
    return dict(schema=SCHEMA, nonce=NONCE, authorization_sha256=digest(encoded(auth)),
                expected_master=auth["expected_master"], rights_sha256=auth["rights_ref"]["sha256"],
                expires_at_utc=auth["expires_at_utc"], dispatches=1, retries=0, incremental_cost_usd=0,
                private_noncommercial=True, source_admission=False, economic_authority=False)


def approve_run(control, auth, run_id):
    now = campaign.utc()
    start, expiry = campaign.utc(auth["not_before_utc"]), campaign.utc(auth["expires_at_utc"])
    require(start <= now < expiry, "ETF_APPROVAL_WINDOW")
    require(os.environ.get("GITHUB_REPOSITORY") == campaign.REPO
            and os.environ.get("GITHUB_REF") == "refs/heads/master"
            and os.environ.get("GITHUB_SHA") == auth["expected_master"]
            and os.environ.get("GITHUB_RUN_ATTEMPT") == "1"
            and os.environ.get("INPUT_CAMPAIGN_NONCE") == NONCE, "ETF_WORKER_CONTEXT")
    rows = campaign.campaign_run_pages(campaign)
    slot = [row for row in rows if row.get("display_title") == "a1-sip " + NONCE]
    require(len(slot) == 1 and slot[0]["id"] == run_id, "ETF_SLOT_ALREADY_USED_OR_UNKNOWN")
    run = slot[0]
    require(run.get("run_attempt") == 1 and run.get("head_sha") == auth["expected_master"]
            and run.get("head_branch") == "master" and run.get("event") == "workflow_dispatch"
            and run.get("status") == "in_progress", "ETF_CURRENT_RUN")
    require(all(row.get("status") == "completed" for row in rows
                if row["id"] != run_id and row.get("event") == "workflow_dispatch"),
            "ETF_OTHER_SOURCE_RUN")
    created = campaign.utc(run["created_at"])
    require(start <= created <= now, "ETF_RUN_CLOCK")
    capture._new3_source(campaign, auth, gate_profile=campaign._revision_module().BRIDGE_CURRENT_GATE_PROFILE)
    pr = campaign.gh_json(f"repos/{campaign.REPO}/pulls/{auth['deployment']['pull_request']}")
    require(campaign.utc(pr["merged_at"]) <= start, "ETF_DEPLOYMENT_CLOCK")
    grant = capture._fixed_spy_owner_record(campaign, control["grant_reference"], OWNER_TAG,
                                            window=(auth["not_before_utc"], created.isoformat()))
    require(encoded(grant) == encoded(grant_terms(auth)), "ETF_OWNER_GRANT")
    deadline = campaign.worker_deadline(run_id, created, expiry)
    require(campaign.utc() < deadline, "ETF_RUN_CLOCK")
    return deadline


def check_archive(raw):
    require(digest(raw) == ARCHIVE_SHA, "ETF_ARCHIVE_PIN")
    with zipfile.ZipFile(io.BytesIO(raw)) as pack:
        data = pack.read("benchmark_replay.private.csv").decode("utf-8-sig")
    seen = set()
    for row in csv.DictReader(io.StringIO(data)):
        day = row["session"]
        if day not in SESSIONS:
            continue
        prices = (Decimal(row["SPY_CLOSE"]), Decimal(row["QQQ_CLOSE"]))
        require(day not in seen and all(price.is_finite() and price > 0 for price in prices),
                "ETF_ARCHIVE_COVERAGE")
        seen.add(day)
    require(seen == set(SESSIONS), "ETF_ARCHIVE_COVERAGE")


def verify_private_inputs(drive, auth, key, secret):
    require(digest(drive.owner.encode()) == auth["owner_sha256"], "ETF_DRIVE_OWNER")
    drive.check(drive.root_id)
    folder = auth["evidence_folder"]
    drive.check(folder, drive.root_id)
    drive.check(auth["archive_folder"])
    rights = decode(capture._private_object(drive, folder, auth["rights_ref"], RIGHTS_BYTES))
    require(isinstance(rights, dict) and rights.get("schema") == "a1-reviewed-account-rights-v1"
            and rights.get("provider") == "alpaca" and rights.get("purpose") == "PRIVATE_NONCOMMERCIAL_RESEARCH"
            and rights.get("historical_sip_allowed") is True and rights.get("corporate_actions_allowed") is True
            and rights.get("private_retention_allowed") is True and rights.get("zero_incremental_cost") is True
            and rights.get("credential_binding") == digest((key + "\0" + secret).encode())
            and type(rights.get("provider_gets_available")) is int and rights["provider_gets_available"] >= 5
            and isinstance(rights.get("supplier_expiry"), str)
            and campaign.utc(rights["supplier_expiry"]) >= campaign.utc(auth["expires_at_utc"]),
            "ETF_RIGHTS_OR_ACCOUNT")
    documents = rights.get("source_documents")
    require(isinstance(documents, list) and 0 < len(documents) <= 4, "ETF_RIGHTS_DOCUMENTS")
    for ref in documents:
        check_ref(ref, RIGHTS_BYTES)
        capture._private_object(drive, folder, ref, RIGHTS_BYTES)
    check_archive(capture._private_object(drive, auth["archive_folder"], auth["archive_ref"], PAGE_BYTES))


def provider_get(mode, query, meter, credentials):
    headers = dict(zip(("APCA-API-KEY-ID", "APCA-API-SECRET-KEY"), credentials))
    if mode == "actions":
        meter.debit({"provider_gets": 1})
        raw = http(ORIGIN + ACTIONS + "?" + urlencode(query), headers=headers,
                   credentials=credentials, limit=PAGE_BYTES)
        meter.remaining_seconds()
        return raw
    return meter.perform(ORIGIN + BARS + "?" + urlencode(query), headers=headers,
                         credentials=credentials, limit=PAGE_BYTES)


def validate_actions(rows):
    require(isinstance(rows, dict) and rows.keys() <= ACTION_TYPES.keys(), "ETF_ACTION_TYPE")
    for category, events in rows.items():
        require(isinstance(events, list), "ETF_ACTION_TYPE")
        _, ticker_field = ACTION_TYPES[category]
        for event in events:
            require(isinstance(event, dict) and event.get(ticker_field) in SYMBOLS
                    and isinstance(event.get("process_date"), str)
                    and re.fullmatch(r"2026-09-(?:0[1-9]|[12][0-9]|30)", event["process_date"]),
                    "ETF_ACTION_SCOPE")
    return sum(map(len, rows.values()))


def collect(drive, folder, meter, credentials):
    # Reuse the previously verified SPY and QQQ research closes by reference.
    price = dict(timeframe="1Day", currency="USD", feed="sip", limit=1000,
                 start=SESSIONS[0] + "T00:00:00Z", end=SESSIONS[-1] + "T23:59:59Z", asof=SESSIONS[-1])
    pending = deque([
        ("raw", RAW_SYMBOLS, dict(price, adjustment="raw")),
        ("all", SYMBOLS, dict(price, adjustment="all")),
        ("actions", SYMBOLS, dict(start="2026-09-01", end="2026-09-30", region="us", limit=100,
                                  data_quality="complete", types=",".join(t for t, _ in ACTION_TYPES.values()))),
    ])
    seen_tokens = {mode: set() for mode, _, _ in pending}
    days = {(mode, ticker): set() for mode, tickers, _ in pending if mode != "actions" for ticker in tickers}
    page_refs, normalized = [], []
    action_count = 0
    while pending:
        mode, tickers, query = pending.popleft()
        raw = provider_get(mode, dict(query, symbols=",".join(tickers)), meter, credentials)
        received = campaign.utc().isoformat()
        payload = credential_safe_json(raw, credentials)
        require(isinstance(payload, dict), "ETF_REPLY")
        token = payload.get("next_page_token")
        if token is not None:
            require(isinstance(token, str) and 0 < len(token) <= 4096
                    and token not in seen_tokens[mode], "ETF_PAGE_TOKEN")
            seen_tokens[mode].add(token)
            pending.append((mode, tickers, dict(query, page_token=token)))
        if mode == "actions":
            action_count += validate_actions(payload.get("corporate_actions"))
        else:
            rows = payload.get("bars")
            require(isinstance(rows, dict) and rows.keys() <= set(tickers), "ETF_SYMBOL_SCOPE")
            raw_sha = digest(raw)
            for ticker, bars in rows.items():
                values = capture.normalize(bars, ticker, mode, SESSIONS[0], "2026-09-26")
                dates = {value["date"] for value in values}
                seen = days[mode, ticker]
                require(dates <= set(SESSIONS) and not dates.intersection(seen), "ETF_SESSION_SCOPE")
                seen.update(dates)
                normalized.extend(dict(value, retrieved_at_utc=received, source_sha256=raw_sha)
                                  for value in values)
        ref = capture.persist_object(drive, folder, raw, ".json")
        page_refs.append(dict(ref=ref, kind=mode, retrieved_at_utc=received))
    require(all(dates == set(SESSIONS) for dates in days.values()), "ETF_PRICE_COVERAGE")
    norm = capture.persist_object(drive, folder, encoded(normalized), ".json")
    return dict(pages=page_refs, normalized=norm, price_rows=len(normalized), action_rows=action_count)


def run(control_path, journal):
    control = campaign.bounded_json(control_path, 16384)
    require(control == event_control(), "ETF_CONTROL_EVENT_MISMATCH")
    auth = validate(control)
    run_id = int(os.environ.get("GITHUB_RUN_ID", "0"))
    require(run_id > 0, "ETF_RUN_ID")
    deadline = approve_run(control, auth, run_id)
    grant = grant_terms(auth)
    meter = campaign.RuntimeMeter(CAPS, journal, deadline.isoformat(), dict(
        schema_profile=SCHEMA, source_sha=auth["expected_master"], run_id=run_id, run_attempt=1,
        authorization_sha256=grant["authorization_sha256"], grant_sha256=digest(encoded(grant)),
        nonce=NONCE, parent_checkpoint_sha256=None, examined_before=0,
    ))
    try:
        with meter.process_deadline(), tempfile.TemporaryDirectory(prefix="a1-etf-") as temp:
            credentials = tuple(os.environ.get(var, "").strip() for var in ("ALPACA_API_KEY", "ALPACA_API_SECRET"))
            require(all(credentials), "ETF_CREDENTIALS")
            drive = OwnerDrive(auth["root_folder"], temp, meter=meter)
            verify_private_inputs(drive, auth, *credentials)
            branch = campaign.gh_json(f"repos/{campaign.REPO}/branches/master")
            require(branch.get("protected") is True and branch.get("commit", {}).get("sha")
                    == auth["expected_master"], "ETF_MASTER_DRIFT")
            result = collect(drive, auth["evidence_folder"], meter, credentials)
            receipt = capture.persist_object(drive, auth["evidence_folder"], encoded(dict(
                result, schema=SCHEMA, run_id=run_id, run_attempt=1, source_sha=auth["expected_master"],
                authorization_sha256=grant["authorization_sha256"], rights=auth["rights_ref"],
                retained_research_closes=auth["archive_ref"], retained_research_close_rows=20,
                price_sessions=SESSIONS, pit_verified=False, source_admission=False, economic_authority=False,
            )), ".json")
            meter.checkpoint_sha = receipt["sha256"]
            meter.rows = result["price_rows"]
            meter.examined = len(SYMBOLS)
            meter.finish("COMPLETE")
    except BaseException as error:
        code = str(error) if isinstance(error, Refused) else ""
        meter.finish("BLOCKED", code if re.fullmatch(r"[A-Z_]{1,80}", code) else "ETF_CAPTURE_FAILED")
        raise


def main():
    try:
        require(len(sys.argv) == 2, "ETF_ARGUMENTS")
        run(sys.argv[1], Path(os.environ["RUNNER_TEMP"]) / "campaign_meter.json")
    except Refused as exc:
        code = str(exc)
        print(encoded(dict(status="BLOCKED", code=code if re.fullmatch(r"[A-Z_]{1,80}", code)
                           else "ETF_CAPTURE_FAILED")).decode())
        return 2
    except Exception:
        print('{"status":"BLOCKED_INTERNAL","code":"ETF_CAPTURE_FAILED"}')
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
