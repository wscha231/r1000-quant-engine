"""One OWNER-bound diagnostic in the existing private SIP worker family."""
from datetime import date, timedelta
import gzip
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import parse_qs, urlencode, urlsplit

from tools import alpaca_sip_campaign as campaign
from tools import alpaca_sip_private_backfill_v1 as capture
from tools.twelve_private_capture import OwnerDrive, Refused, credential_safe_json, decode, digest, encoded, require


NONCE = "r1000-a1-s0-delisted-20261211"
SCHEMA = "a1-sip-delisted-probe-v1"
GRANT_TAG = "A1_SIP_DELISTED_PROBE "
START = "2016-01-04"
SUBJECTS = {
    "CELG": ("NASDAQ", "2019-11-20"), "ESRX": ("NASDAQ", "2018-12-20"),
    "MON": ("NYSE", "2018-06-06"), "TWX": ("NYSE", "2018-06-14"),
    "APC": ("NYSE", "2019-08-08"), "PX": ("NYSE", "2018-10-30"),
    "AGN": ("NYSE", "2020-05-08"), "EMC": ("NYSE", "2016-09-06"),
}
LIMITS = dict(provider_gets=50, drive_requests=6000, drive_bytes=512 * 1024**2, storage_bytes=8 * 1024**2)
PRICE_GETS = 16
MIN_COMPLETE = 6
REVIEWED_ORDERS = [
    "983bf0d534ba794ae46afca7be1e0b66675d00833816c9cd82270a27a1d495c5",
    "608575ff416b5cac321c8f9812abd9a06fc319d20ca29c5ae1bad4e67e33cf1c",
]
PINS = (*campaign.PINS, "tools/alpaca_sip_delisted_probe.py")
DENIALS = {"ASSET_NOT_FOUND", "EXTERNAL_ASSET_IDENTITY", "S0_IDENTITY_UNBOUND",
           "S0_IDENTITY", "S0_PAGE", "RAW_SPLIT_GRID_MISMATCH"}
CLAIM = encoded(dict(schema=SCHEMA, nonce=NONCE, dispatches=1))


def valid_sha(value, length=64):
    return isinstance(value, str) and re.fullmatch(rf"[0-9a-f]{{{length}}}", value) is not None


def event_control(event):
    inputs = event.get("inputs", {})
    require(isinstance(inputs, dict) and inputs.get("campaign_nonce") == NONCE
            and all(inputs.get(k) is True or inputs.get(k) == "true" for k in (
                "private_research_authorized", "noncommercial_terms_acknowledged"))
            and not any(inputs.get(k) for k in (
                "private_root_folder_id", "private_data_folder_id", "resume_file_id", "resume_sha256")),
            "S0_EVENT")
    raw = inputs.get("campaign_control")
    require(isinstance(raw, str) and len(raw) <= 512, "S0_EVENT")
    control = decode(raw)
    require(isinstance(control, dict) and set(control) == {"schema", "control_sha256", "approval_reference"}
            and control["schema"] == SCHEMA and valid_sha(control["control_sha256"])
            and isinstance(control["approval_reference"], str), "S0_EVENT")
    return control


def grant_body(control_sha, master, begins, expires):
    return dict(schema=SCHEMA, nonce=NONCE, control_sha256=control_sha, expected_master=master,
                not_before_utc=begins, expires_at_utc=expires, dispatches=1, additional_usd=0,
                price_gets=PRICE_GETS, limits=LIMITS, transfer_definition=campaign.METRIC,
                required_complete=MIN_COMPLETE, private_noncommercial=True)


def history(master, run_id):
    rows = campaign.campaign_run_pages(campaign)
    recognized = [r for r in rows if r.get("display_title") == "a1-sip " + NONCE]
    require(len(recognized) == 1, "S0_SLOT_USED_OR_UNKNOWN")
    run = recognized[0]
    require(run.get("id") == run_id and run.get("head_sha") == master and run.get("head_branch") == "master"
            and run.get("status") == "in_progress" and run.get("event") == "workflow_dispatch"
            and type(run.get("run_attempt")) is int and run["run_attempt"] == 1, "S0_RUN")
    return run


def authority(carrier, master, run):
    require(valid_sha(master, 40), "S0_SOURCE")
    grant = capture._fixed_spy_owner_record(campaign, carrier["approval_reference"], GRANT_TAG)
    require(isinstance(grant, dict) and encoded(grant) == encoded(grant_body(
        carrier["control_sha256"], master, grant.get("not_before_utc"), grant.get("expires_at_utc"))), "S0_OWNER")
    require(all(isinstance(grant[k], str) and re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", grant[k])
        for k in ("not_before_utc", "expires_at_utc")), "S0_WINDOW")
    begins, expires = (campaign.utc(grant[k]) for k in ("not_before_utc", "expires_at_utc"))
    now = campaign.utc()
    require(timedelta(0) < expires - begins <= timedelta(hours=24)
            and begins <= campaign.utc(run["created_at"]) <= campaign.utc(run["run_started_at"]) <= now < expires,
            "S0_WINDOW")
    # Read the comment under its own tighter approved clock as well.
    require(capture._fixed_spy_owner_record(campaign, carrier["approval_reference"], GRANT_TAG,
            window=(grant["not_before_utc"], run["created_at"])) == grant, "S0_OWNER")
    verify_tip(master)
    return grant, min(expires, campaign.utc(run["run_started_at"]) + timedelta(minutes=20))


def verify_tip(master):
    branch = campaign.gh_json(f"repos/{campaign.REPO}/branches/master")
    require(branch.get("protected") is True and branch.get("commit", {}).get("sha") == master, "S0_SOURCE")


def validate_control(value, grant):
    require(isinstance(value, dict) and set(value) == {
        "schema", "expected_master", "not_before_utc", "expires_at_utc", "code_pins",
        "owner_sha256", "data_folder_id", "rights_ref", "orders", "subjects",
    } and all(value[k] == grant[k] for k in ("schema", "expected_master", "not_before_utc", "expires_at_utc"))
            and valid_sha(value["owner_sha256"]), "S0_CONTROL")
    pins = value["code_pins"]
    require(isinstance(pins, dict) and set(pins) == set(PINS)
            and all(pins[p] == digest(campaign.bounded_bytes(campaign.ROOT / p, 524288)) for p in PINS), "S0_PINS")
    require(isinstance(value["orders"], list) and len(value["orders"]) == 2
            and [r.get("sha256") for r in value["orders"] if isinstance(r, dict)] == REVIEWED_ORDERS, "S0_ORDERS")
    subjects = value["subjects"]
    require(isinstance(subjects, dict) and set(subjects) == set(SUBJECTS), "S0_SUBJECTS")
    for symbol, (exchange, last) in SUBJECTS.items():
        row = subjects[symbol]
        require(isinstance(row, dict) and set(row) == {"exchange", "first", "last", "cusip", "identity_refs", "binding_ref"}
                and (row["exchange"], row["first"], row["last"]) == (exchange, START, last)
                and isinstance(row["cusip"], str) and re.fullmatch("[A-Z0-9]{9}", row["cusip"])
                and isinstance(row["identity_refs"], list) and 1 <= len(row["identity_refs"]) <= 4, "S0_SUBJECT")
    require(len({r["cusip"] for r in subjects.values()}) == len(SUBJECTS), "S0_ID_COLLISION")
    return value


def drive_items(drive, parent, name):
    require(re.fullmatch(r"[A-Za-z0-9_-]{10,100}", parent or "")
            and re.fullmatch(r"[A-Za-z0-9_.-]+", name), "S0_DRIVE_PATH")
    query = f"name = '{name}' and '{parent}' in parents and trashed = false"
    params = urlencode(dict(q=query, pageSize=2, fields="nextPageToken,files(id,name,parents,size)"))
    response = credential_safe_json(drive.request("https://www.googleapis.com/drive/v3/files?" + params,
                                                 limit=65536), (drive.token,))
    rows = response.get("files")
    require(isinstance(rows, list) and len(rows) <= 1 and response.get("nextPageToken") is None
            and all(r.get("name") == name and r.get("parents") == [parent] for r in rows), "S0_DRIVE_PATH")
    return rows


def read_control(drive, folder, sha):
    rows = drive_items(drive, folder, sha + ".json")
    require(len(rows) == 1, "S0_CONTROL_MISSING")
    item = rows[0]
    require(isinstance(item.get("size"), str) and re.fullmatch(r"[1-9][0-9]{0,5}", item["size"]), "S0_CONTROL")
    return decode(capture._private_object(drive, folder, dict(
        file_id=item["id"], sha256=sha, bytes=int(item["size"])), 65536))


def check_rights_and_evidence(drive, folder, control, key, secret):
    read = capture._private_object
    for ref in control["orders"]:
        read(drive, folder, ref, 262144)
    rights = decode(read(drive, folder, control["rights_ref"], 262144))
    require(rights.get("schema") == "a1-reviewed-account-rights-v1" and rights.get("provider") == "alpaca"
            and rights.get("purpose") == "PRIVATE_NONCOMMERCIAL_RESEARCH"
            and rights.get("historical_sip_allowed") is True and rights.get("private_retention_allowed") is True
            and rights.get("credential_binding") == digest((key + "\0" + secret).encode()), "S0_RIGHTS")
    expiry = rights.get("supplier_expiry")
    require(expiry is None or campaign.utc(expiry) >= campaign.utc(control["expires_at_utc"]), "S0_RIGHTS")
    docs = rights.get("source_documents")
    require(isinstance(docs, list) and 1 <= len(docs) <= 8, "S0_RIGHTS")
    for ref in docs:
        read(drive, folder, ref, 262144)
    verified = {}
    for symbol, row in control["subjects"].items():
        for ref in row["identity_refs"]:
            read(drive, folder, ref, 16_000_000)
        if row["binding_ref"] is None:
            continue
        binding = decode(read(drive, folder, row["binding_ref"], 65536))
        require(isinstance(binding, dict) and set(binding) == {
            "schema", "provider", "symbol", "exchange", "cusip", "first", "last",
            "asset_id", "symbol_fallback_excluded", "provider_evidence",
        } and binding["schema"] == "a1-sip-historical-asset-binding-v1"
                and binding["provider"] == "alpaca" and binding["symbol"] == symbol
                and binding["symbol_fallback_excluded"] is True
                and all(binding[k] == row[k] for k in ("exchange", "cusip", "first", "last"))
                and isinstance(binding["asset_id"], str) and re.fullmatch(
                    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", binding["asset_id"]),
                "S0_HISTORICAL_BINDING")
        read(drive, folder, binding["provider_evidence"], 262144)
        verified[symbol] = binding["asset_id"]
    require(len(set(verified.values())) == len(verified), "S0_ID_COLLISION")
    return verified


def historical_asset(raw, symbol, row):
    asset = capture.asset_record(raw, symbol)
    require(asset.get("cusip") == row["cusip"] and asset["exchange"] == row["exchange"]
            and isinstance(asset.get("name"), str) and bool(asset["name"]), "S0_IDENTITY")
    return asset["id"]


def guarded_prices(meter, symbol, last, credentials, observed):
    queries = {"symbols": [symbol], "timeframe": ["1Day"], "start": [START + "T00:00:00Z"],
               "end": [last + "T23:59:59Z"], "feed": ["sip"], "limit": ["10000"], "sort": ["asc"], "asof": [last]}
    pending = {"raw", "split"}

    def get(url, **kwargs):
        endpoint = urlsplit(url)
        query = parse_qs(endpoint.query, strict_parsing=True, keep_blank_values=True)
        basis = query.pop("adjustment", [])
        require(endpoint.netloc == "data.alpaca.markets" and endpoint.path == "/v2/stocks/bars"
                and not endpoint.fragment and query == queries and len(basis) == 1 and basis[0] in pending, "S0_PRICE_SCOPE")
        require(meter.identity["price_gets"] < PRICE_GETS, "S0_PRICE_BUDGET")
        pending.remove(basis[0])
        meter.identity["price_gets"] += 1
        raw = meter.perform(url, **kwargs)
        body = credential_safe_json(raw, credentials)
        require(isinstance(body, dict) and body.get("next_page_token") is None, "S0_PAGE")
        observed[basis[0]] = campaign.utc().isoformat()
        return raw

    return get


def collect(drive, control, meter, key, secret, sessions, verified):
    folder, master = control["data_folder_id"], control["expected_master"]
    credentials = (key, secret)
    headers = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}
    receipts = []
    assets = set()
    for symbol, row in control["subjects"].items():
        last = row["last"]
        end = (date.fromisoformat(last) + timedelta(days=1)).isoformat()
        result = dict(symbol=symbol, first=START, last=last, asof=last)
        try:
            expected_asset = verified.get(symbol)
            require(expected_asset is not None, "S0_IDENTITY_UNBOUND")
            meter.asset_symbols = (row["cusip"],)
            raw = meter.perform("https://paper-api.alpaca.markets/v2/assets/" + row["cusip"],
                                headers=headers, credentials=credentials, limit=65536)
            asset = historical_asset(encoded(credential_safe_json(raw, credentials)), symbol, row)
            require(asset not in assets, "S0_ID_COLLISION")
            assets.add(asset)
            result.update(asset_id=asset, asset_observed_at_utc=campaign.utc().isoformat(),
                          asset_ref=capture.persist_object(drive, folder, raw, ".json"))
            require(asset == expected_asset, "S0_IDENTITY")
            observed = {}
            get = guarded_prices(meter, symbol, last, credentials, observed)
            objects, _, _, count = capture.capture_one_group(drive, folder, [symbol], START, end, key, secret,
                                                             meter.identity["auth_sha256"], master, get=get)
            original, normalized, receipt = [capture._private_object(drive, folder, ref) for ref in objects]
            capture.verify_archived_group(original, normalized, decode(receipt))
            stored = [decode(line) for line in gzip.decompress(normalized).splitlines()]
            expected = {(day, basis) for day in sessions if day <= last for basis in ("raw", "split")}
            actual = {(bar["date"], bar["adjustment"]) for bar in stored}
            require(len(actual) == count and actual <= expected, "S0_PRICE_GRID")
            terminal = [bar for bar in stored if bar["date"] == last]
            complete = actual == expected and len(terminal) == 2 and all(int(bar["volume"]) > 0 for bar in terminal)
            result.update(status="VERIFIED_RAW_SPLIT" if complete else "INCOMPLETE_RAW_SPLIT",
                          objects=objects, rows=count, missing_cells=len(expected - actual), received_at_utc=observed)
            meter.rows += count
        except Refused as exc:
            if str(exc) not in DENIALS:
                raise
            result["status"] = str(exc)
        receipts.append(result)
        complete = sum(r["status"] == "VERIFIED_RAW_SPLIT" for r in receipts)
        summary = dict(schema=SCHEMA, run_id=meter.identity["run_id"], run_attempt=1, source_sha=master,
                       control_sha256=meter.identity["auth_sha256"], subjects=receipts, qualified=complete,
                       source_admission=False, pit_verified=False, economic_authority=False)
        ref = capture.persist_object(drive, folder, encoded(summary), ".json")
        require(capture._private_object(drive, folder, ref) == encoded(summary), "S0_CHECKPOINT")
        meter.checkpoint_sha, meter.examined = ref["sha256"], len(receipts)
        meter.states.update(VALID_COLLECTED=complete, QUARANTINED=len(receipts) - complete)
        meter.save()
    return complete >= MIN_COMPLETE


def run():
    env = os.environ
    require(env.get("GITHUB_REPOSITORY") == campaign.REPO and env.get("GITHUB_REF") == "refs/heads/master"
            and env.get("GITHUB_EVENT_NAME") == "workflow_dispatch" and env.get("GITHUB_RUN_ATTEMPT") == "1"
            and re.fullmatch(r"[1-9][0-9]*", env.get("GITHUB_RUN_ID", "")), "S0_CONTEXT")
    master, run_id = env["GITHUB_SHA"], int(env["GITHUB_RUN_ID"])
    carrier = event_control(campaign.bounded_json(env["GITHUB_EVENT_PATH"], 65536))
    grant, deadline = authority(carrier, master, history(master, run_id))
    root = decode(env.get("S0_EXISTING_ROOT_CONTROL", "")).get("private_root_folder_id")
    key, secret = env.get("ALPACA_API_KEY", ""), env.get("ALPACA_API_SECRET", "")
    require(key and secret, "S0_CREDENTIALS")
    meter = campaign.RuntimeMeter(LIMITS, Path(env["RUNNER_TEMP"]) / "campaign_meter.json", deadline.isoformat(),
        dict(task_key=NONCE, run_id=run_id, run_attempt=1, source_sha=master, auth_sha256=carrier["control_sha256"],
             nonce=NONCE, price_gets=0, parent_checkpoint_sha256=None, examined_before=0))
    try:
        with meter.process_deadline(), tempfile.TemporaryDirectory(prefix="a1-delisted-") as tmp:
            drive = OwnerDrive(root, tmp, meter=meter)
            folders = drive_items(drive, root, "00-control")
            require(len(folders) == 1, "S0_CONTROL_FOLDER")
            folder = folders[0]["id"]
            drive.check(folder, root)
            control = validate_control(read_control(drive, folder, carrier["control_sha256"]), grant)
            archive = drive_items(drive, root, "alpaca_sip_historical_research_v1")
            require(digest(drive.owner.encode()) == control["owner_sha256"] and len(archive) == 1
                    and control["data_folder_id"] == archive[0]["id"], "S0_DRIVE_OWNER")
            drive.check(control["data_folder_id"], root)
            verified = check_rights_and_evidence(drive, folder, control, key, secret)
            require(len(verified) >= MIN_COMPLETE, "S0_HISTORICAL_BINDING_COUNT")
            import pandas_market_calendars
            calendar = pandas_market_calendars.get_calendar("NYSE")
            sessions = {d.date().isoformat() for d in calendar.valid_days(START, max(d for _, d in SUBJECTS.values()))}
            require(all(d in sessions for _, d in SUBJECTS.values()), "S0_CALENDAR")
            history(master, run_id)
            verify_tip(master)
            require(not drive_items(drive, folder, digest(CLAIM) + ".json"), "S0_SLOT_CONSUMED")
            claim = drive.write(folder, CLAIM, ".json")
            require(capture._private_object(drive, folder, claim) == CLAIM, "S0_CLAIM_READBACK")
            verify_tip(master)
            passed = collect(drive, control, meter, key, secret, sessions, verified)
        meter.finish("COMPLETE" if passed else "BLOCKED", None if passed else "S_ZERO_BELOW_THRESHOLD")
        return 0 if passed else 2
    except BaseException as exc:
        reason = str(exc).replace("S0_", "S_ZERO_", 1) if isinstance(exc, Refused) else ""
        meter.finish("BLOCKED", reason if re.fullmatch(r"[A-Z_]{1,80}", reason) else "S_ZERO_INTERNAL")
        raise


if __name__ == "__main__":
    try:
        status = run()
    except Refused as exc:
        code = str(exc)
        print(json.dumps({"status": "BLOCKED", "code": code if re.fullmatch(r"[A-Z0-9_]{1,80}", code) else "S0_INTERNAL"}))
        status = 2
    except Exception:
        print('{"status":"BLOCKED","code":"S0_INTERNAL"}')
        status = 3
    raise SystemExit(status)
