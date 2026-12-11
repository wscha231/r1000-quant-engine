"""Extend the daily free-data job with private, revision-preserving research observations."""
import argparse
import calendar
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

BASELINE = date(2026, 12, 8)
SOURCES = ("nasdaq_ipo", "sec_form25", "alpaca_actions")
ET = ZoneInfo("America/New_York")
# EFTS root-form queries include amendments. Mixing root forms and /A forms
# adds intersecting filters, which can silently exclude all original filings.
SEC_QUERY_CONTRACT = "sec-root-forms-v1"


def get(url, params=None, headers=None, as_text=False):
    for attempt in range(3):
        try:
            response = requests.get(url, params=params, headers=headers, timeout=30)
            if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(2 ** (attempt + 1))
                continue
            response.raise_for_status()
            return response.text if as_text else response.json()
        except (requests.Timeout, requests.ConnectionError):
            if attempt == 2:
                raise
            time.sleep(2 ** (attempt + 1))


def months(start, end):
    cursor = start.replace(day=1)
    while cursor <= end:
        last = calendar.monthrange(cursor.year, cursor.month)[1]
        yield cursor, cursor.replace(day=last)
        cursor = cursor.replace(day=last) + timedelta(days=1)


def iso_day(value):
    for fmt in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except (ValueError, TypeError):
            pass
    raise ValueError("unexpected_date")


def nasdaq(start, end, cutoff):
    for month, _ in months(start, end):
        payload = get("https://api.nasdaq.com/api/ipo/calendar",
                      {"date": month.strftime("%Y-%m")}, {"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
        priced = payload["data"]["priced"]
        if not isinstance(priced, dict) or "rows" not in priced or not isinstance(priced["rows"], list):
            raise ValueError("unverified_priced_calendar")
        for row in priced["rows"]:
            if str(row.get("dealStatus", "")).strip().lower() == "withdrawn":
                continue
            day = iso_day(row.get("pricedDate") or row.get("priced_date") or row.get("date"))
            if start <= day <= end:
                key = row.get("dealID") or row.get("dealId") or row.get("deal_id")
                if not key:
                    raise ValueError("missing_deal_id")
                yield str(key), row


def sec(start, end, cutoff):
    endpoint = "https://efts.sec.gov/LATEST/search-index"
    headers = {"User-Agent": os.environ["SEC_USER_AGENT"]}
    for month, last in months(start, end):
        lower, upper = max(start, month), min(end, last)
        offset = 0
        while True:
            page = get(endpoint, {"forms": "25,25-NSE", "startdt": lower.isoformat(),
                                 "enddt": upper.isoformat(), "from": offset, "size": 100}, headers)
            if page.get("timed_out") or page.get("_shards", {}).get("failed"):
                raise ValueError("incomplete_sec_response")
            data = page["hits"]
            total = data["total"]
            if isinstance(total, dict):
                if total.get("relation") != "eq":
                    raise ValueError("truncated_sec_total")
                total = total["value"]
            hits = data["hits"]
            for hit in hits:
                row = hit["_source"]
                accession = hit["_id"].split(":")[0]
                if not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession):
                    raise ValueError("invalid_accession")
                day = iso_day(row["file_date"])
                if row["form"] not in {"25", "25/A", "25-NSE", "25-NSE/A"} or not lower <= day <= upper:
                    raise ValueError("unexpected_sec_hit")
                if day == cutoff.astimezone(ET).date():
                    # The next run's overlap collects this date in full. A date alone
                    # cannot show that the filing had arrived before the closing bell.
                    cik = str(int(row["ciks"][0]))
                    index = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{accession}-index.htm"
                    page = get(index, headers=headers, as_text=True)
                    match = re.search(r"Accepted</div>\s*<div[^>]*>\s*([\d-]+ [\d:]+)", page, re.I)
                    if not match:
                        raise ValueError("unverified_sec_acceptance")
                    accepted = datetime.fromisoformat(match[1]).replace(tzinfo=ET)
                    if accepted > cutoff:
                        continue
                    row = dict(row, accepted_at=accepted.isoformat())
                    time.sleep(0.2)
                yield accession, row
            offset += len(hits)
            if offset == total:
                break
            if not hits or offset > total:
                raise ValueError("incomplete_sec_page")
            time.sleep(0.2)


def alpaca(start, end, cutoff):
    headers = {"APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"], "APCA-API-SECRET-KEY": os.environ["ALPACA_API_SECRET"]}
    if not all(headers.values()):
        raise ValueError("missing_alpaca_credentials")
    params = {"start": start.isoformat(), "end": end.isoformat(), "limit": 1000}
    tokens = set()
    while True:
        page = get("https://data.alpaca.markets/v1/corporate-actions", params, headers)
        for kind, items in page["corporate_actions"].items():
            for item in items:
                day = iso_day(item["process_date"])
                if not start <= day <= end:
                    raise ValueError("unexpected_process_date")
                yield item["id"], dict(item, action_type=kind)
        token = page.get("next_page_token")
        if not token:
            break
        if token in tokens:
            raise ValueError("repeated_page_token")
        tokens.add(token)
        params["page_token"] = token


def remote(*args):
    return subprocess.run(["rclone", "--drive-root-folder-id", "1fVkWRxugaKDqrUVT1na8CgKvBMapVbJf", *args],
                          capture_output=True, check=True).stdout


def archive(source, start, end, cutoff, folder, tag, work):
    records = {}
    fetcher = {"nasdaq_ipo": nasdaq, "sec_form25": sec, "alpaca_actions": alpaca}[source]
    for key, row in fetcher(start, end, cutoff):
        if key in records and records[key] != row:
            raise ValueError("conflicting_source_id")
        records[key] = row
    records = {key: dict(row, asof_return_eligible=False,
                         publication_time_status="SEC_ACCEPTANCE_VERIFIED" if source == "sec_form25"
                         and row.get("accepted_at") else "UNKNOWN_AT_MARKET_CLOSE")
               for key, row in records.items()}
    payload = {"source": source, "from": start.isoformat(), "through": end.isoformat(),
               "cutoff": cutoff.isoformat(), "retrieved_at": datetime.now(timezone.utc).isoformat(),
               "use": "retrospective_reference_only", "records": records}
    query_suffix = ""
    if source == "sec_form25":
        payload["query_contract"] = SEC_QUERY_CONTRACT
        payload["request_forms"] = ["25", "25-NSE"]
        query_suffix = "_" + SEC_QUERY_CONTRACT
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    digest = hashlib.sha256(raw).hexdigest()
    md5 = hashlib.md5(raw, usedforsecurity=False).hexdigest()
    name = f"{start}_{end}_{tag}{query_suffix}_{digest}_{md5}.json"
    path = work / name
    path.write_bytes(raw)
    target = f"{folder}/{name}"
    remote("copyto", "--immutable", str(path), target)
    if hashlib.sha256(remote("cat", target)).hexdigest() != digest:
        raise ValueError("drive_readback_mismatch")
    # A separate commit marker is written only after verifying the payload.
    marker = work / (name + ".ok")
    binding = f"{source}/{name}".encode("ascii")
    marker.write_bytes(binding)
    remote("copyto", "--immutable", str(marker), target + ".ok")
    if remote("cat", target + ".ok") != binding:
        raise ValueError("drive_marker_mismatch")
    return {"rows": len(records), "from": start.isoformat(), "through": end.isoformat(), "sha256": digest}


def committed_dates(folder, *, verify_latest=False):
    remote("mkdir", folder)
    inventory = json.loads(remote("lsjson", "--files-only", "--hash", folder))
    checksums = {entry["Name"]: {algo.lower(): value for algo, value in
                 (entry.get("Hashes") or {}).items()}.get("md5") for entry in inventory}
    source = folder.rsplit("/", 1)[-1]
    # Preserve the old bytes, but do not let an incomplete query's valid
    # checksum mark a historical month or daily frontier complete. This
    # source-specific suffix needs no extra remote reads and leaves other
    # collectors' checkpoint contracts unchanged.
    query_suffix = re.escape("_" + SEC_QUERY_CONTRACT) if source == "sec_form25" else ""
    verified = []
    for marker in checksums:
        name = marker.removesuffix(".ok")
        match = re.fullmatch(r"(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})_\d+-\d+"
                            + query_suffix + r"_([0-9a-f]{64})_([0-9a-f]{32})\.json", name)
        if name == marker or not match:
            continue
        first, last, digest, md5 = match.groups()
        binding = f"{source}/{name}".encode("ascii")
        if (checksums.get(name) != md5 or
                checksums[marker] != hashlib.md5(binding, usedforsecurity=False).hexdigest()):
            continue
        start, end = iso_day(first), iso_day(last)
        if start > end:
            continue
        if not verify_latest:
            first_day = max(date(2016, 12, 9), end.replace(day=1))
            last_day = min(BASELINE, end.replace(day=calendar.monthrange(end.year, end.month)[1]))
            if (start, end) != (first_day, last_day):
                continue
        verified.append((end, name, digest))
    if not verify_latest:
        return {end for end, _, _ in verified}
    for end, name, digest in sorted(verified, reverse=True):
        if hashlib.sha256(remote("cat", folder + "/" + name)).hexdigest() == digest:
            return {end}
    return set()


def next_historical_month(done):
    # Front-load the provider's known 2018 merger gap, then cover the rest of
    # the frozen ten-year baseline. Daily overlap handles later observations.
    windows = list(months(date(2016, 12, 9), BASELINE))
    windows.sort(key=lambda window: (window[0].year != 2018, window[0]))
    for first, last in windows:
        end = min(last, BASELINE)
        if end not in done:
            return max(first, date(2016, 12, 9)), end
    return None


def run(gate, root, work, tag):
    if gate.get("ready") is not True or gate.get("calendar") != "NYSE":
        raise ValueError("invalid_session_gate")
    cutoff = datetime.fromisoformat(gate["market_close_utc"].replace("Z", "+00:00"))
    end = iso_day(gate["session_date"])
    if cutoff.tzinfo is None or cutoff.astimezone(ET).date() != end or gate["latest_completed_session_date"] != end.isoformat():
        raise ValueError("session_clock_mismatch")
    if not re.fullmatch(r"\d+-\d+", tag) or end < BASELINE:
        raise ValueError("invalid_run")
    work.mkdir(parents=True, exist_ok=True)
    status = {}
    for source in SOURCES:
        folder = f"{root}/daily/{source}"
        try:
            previous = max(committed_dates(folder, verify_latest=True), default=BASELINE)
            # Up to two months of corrections on Fridays. Cover outages from
            # the last committed date, even if they exceed the overlap window.
            start = min(previous + timedelta(days=1), end - timedelta(days=60 if end.weekday() == 4 else 7))
            status[source] = archive(source, start, end, cutoff, folder, tag, work)
        except Exception as exc:
            status[source] = {"error": type(exc).__name__}
    for source in SOURCES:
        if "error" in status[source]:
            continue
        try:
            folder = f"{root}/historical/{source}"
            window = next_historical_month(committed_dates(folder))
            if window:
                status[source + "_historical"] = archive(source, *window, cutoff, folder, tag, work)
        except Exception as exc:
            status[source + "_historical"] = {"error": type(exc).__name__}
    return status


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--gate", type=Path, required=True)
    parser.add_argument("--root", required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    tag = os.environ["GITHUB_RUN_ID"] + "-" + os.environ["GITHUB_RUN_ATTEMPT"]
    result = run(json.loads(args.gate.read_text()), args.root, args.work, tag)
    args.receipt.write_text(json.dumps(result, indent=2) + "\n")
    sys.exit(int(any("error" in item for item in result.values())))
