"""Post-run diagnostics for clean_v2. Never trade, collect, or accept an event here."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import sys
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

ACCOUNTS = ("main", "concentrated", "conc_x80")
FOLDER = "gdrive:updates/daily/alpaca_actions"
NAME = re.compile(r"(\d{4}-\d\d-\d\d)_(\d{4}-\d\d-\d\d)_(\d+)-(\d+)_([a-f0-9]{64})_[a-f0-9]{32}\.json")
MAX_BYTES = 32 * 1024 * 1024


def day(value):
    if date.fromisoformat(value).isoformat() != value:
        raise ValueError("invalid date")
    return value


def lifecycle(read, now):
    """Read only the newest committed daily payload. Never use a stale fallback on corruption."""
    items = json.loads(read("lsjson", "--files-only", FOLDER))
    names = Counter(item["Name"] for item in items)
    found = []
    for name in names:
        if not name.endswith(".json.ok"):
            continue
        m = NAME.fullmatch(name[:-3])
        if not m:
            raise ValueError("unrecognized action marker")
        found.append(((day(m[2]), int(m[3]), int(m[4])), m))
    if not found:
        raise ValueError("no committed actions")
    key, m = max(found, key=lambda row: row[0])
    if sum(k == key for k, _ in found) != 1:
        raise ValueError("conflicting receipts")
    name = m[0]
    if names[name] != 1 or names[name + ".ok"] != 1:
        raise ValueError("ambiguous payload or marker")
    sizes = {i["Name"]: i["Size"] for i in items if i["Name"] in (name, name + ".ok")}
    binding = ("alpaca_actions/" + name).encode("ascii")
    if sizes[name + ".ok"] != len(binding) or not 0 < sizes[name] <= MAX_BYTES:
        raise ValueError("size mismatch")
    if read("cat", FOLDER + "/" + name + ".ok") != binding:
        raise ValueError("marker mismatch")
    data = read("cat", FOLDER + "/" + name)
    if len(data) != sizes[name] or hashlib.sha256(data).hexdigest() != m[5]:
        raise ValueError("payload mismatch")
    payload = json.loads(data)
    stamp = datetime.fromisoformat(payload["retrieved_at"].replace("Z", "+00:00"))
    if (payload["source"] != "alpaca_actions" or payload["use"] != "retrospective_reference_only"
            or payload["from"] != day(m[1]) or payload["through"] != day(m[2]) or m[1] > m[2]
            or stamp > now or stamp.date().isoformat() < m[2]):
        raise ValueError("unexpected payload")
    return payload, m[5]


def action_watch(read, now, watched, start, target):
    """Ticker matches are alerts, not proof of identity, terms, entitlement, or timing."""
    payload, digest = lifecycle(read, now)
    candidates = []
    for event_id, r in payload["records"].items():
        process = day(r["process_date"])
        if (r["id"] != event_id or r["asof_return_eligible"] is not False
                or not payload["from"] <= process <= payload["through"]):
            raise ValueError("invalid record")
        symbols = {v for k, v in r.items() if k == "symbol" or k.endswith("_symbol")}
        matched = sorted(symbols & watched)
        if not matched:
            continue
        field = next((k for k in ("ex_date", "effective_date") if r.get(k)), None)
        candidates.append(dict(symbols=matched, kind=r["action_type"], process_date=process,
                               event_date=day(r[field]) if field else None,
                               event_key=hashlib.sha256(event_id.encode()).hexdigest()))
    gaps = []
    if payload["through"] < target:
        gaps.append("FEED_BEHIND")
    if start and payload["from"] > start:
        gaps.append("WINDOW_GAP")
    return dict(source_sha256=digest, window_start=payload["from"], through=payload["through"],
                received=payload["retrieved_at"], gaps=gaps, candidates=candidates,
                usage="review_only", event_count=len(payload["records"]))


def account_snapshot(root):
    snapshot = {}
    for a in ACCOUNTS:
        path = root / a / "state.json"
        if not path.exists():
            continue
        state = json.loads(path.read_bytes())
        if state["account"] != a:
            raise ValueError("account mismatch")
        snapshot[a] = dict(session=day(state["last_session"]), held=list(state["shares"]))
    return snapshot


def price_events(directory, watched, start, target):
    """Independent ex-day hints from the already restored Yahoo store."""
    if not directory.is_dir():
        return {"status": "NOT_RESTORED", "candidates": None}
    import pandas_market_calendars as mcal
    required = mcal.get_calendar("NYSE").schedule(day(start), day(target)).index
    if required.empty or required[-1] != pd.Timestamp(target):
        return {"status": "UNKNOWN", "candidates": None}
    found, incomplete = [], 0
    fields = ("Stock Splits", "Dividends")
    for symbol in sorted(watched):
        try:
            if not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,15}", symbol):
                raise ValueError("invalid symbol")
            df = pd.read_parquet(directory / (symbol + ".parquet"), columns=list(fields))
            if not df.index.is_unique or not isinstance(df.index, pd.DatetimeIndex):
                raise ValueError("ambiguous prices")
            window = df.reindex(required)
            bad = window.isna().any().any()
            hints = []
            for field in fields:
                for stamp in window.index[window[field].fillna(0).ne(0)]:
                    hints.append({"symbols": [symbol], "kind": field, "event_date": str(stamp.date())})
            found.extend(hints)
            if bad:
                incomplete += 1
        except Exception:
            incomplete += 1
    return dict(status="PARTIAL" if incomplete else "OBSERVED", incomplete=incomplete,
                candidates=found, usage="review_only")


def compare(before, after, target, probe, coverage):
    day(target)
    reasons = []
    if not probe or not re.fullmatch(r"\d{4}-\d\d-\d\d", probe):
        reasons.append("SPY_PROBE_UNAVAILABLE")
    elif day(probe) < target:
        reasons.append("SPY_PROBE_BEHIND")
    if coverage is not None:
        last = coverage["stored_spy"]
        if not last or day(last) < target:
            reasons.append("STORED_SPY_BEHIND")
        elif target not in coverage["rows"]:
            reasons.append("SESSION_GAP")
        else:
            both, prior = coverage["rows"][target]
            if not prior:
                reasons.append("NO_PRIOR_COVERAGE")
            elif 100 * both < 95 * prior:
                reasons.append("COVERAGE_BELOW_95")
    sessions = {}
    for a in ACCOUNTS:
        first = before.get(a, {}).get("session")
        last = after.get(a, {}).get("session")
        sessions[a] = dict(before=first, after=last)
        if not last:
            reasons.append("MISSING_ACCOUNT")
        elif last > target or (first and last < first):
            reasons.append("SESSION_CONFLICT")
        elif last < target:
            reasons.append("NO_PROGRESS" if first == last else "PARTIAL_PROGRESS")
    return dict(target=target, probe=probe, sessions=sessions,
                current="SESSION_CONFLICT" not in reasons and all(r["after"] == target for r in sessions.values()),
                reasons=sorted(set(reasons)), coverage=coverage)


def observe(tmp, root, now, probe, read, directory):
    initial = json.loads((tmp / "paper_open.json").read_bytes())
    before = initial["accounts"]
    target = initial["target"]
    after = account_snapshot(root)
    path = tmp / "paper_coverage.json"
    prices = json.loads(path.read_bytes()) if path.exists() else None
    report = compare(before, after, target, probe, prices)
    try:
        watch = {t for a in [*before.values(), *after.values()] for t in a["held"]}
        start = min((v["session"] for v in before.values()), default=target)
        for a in ACCOUNTS:
            orders = root / a / "orders.csv"
            if orders.exists():
                with orders.open(encoding="utf-8-sig", newline="") as stream:
                    watch.update(r["ticker"] for r in csv.DictReader(stream) if r["session"] >= start)
        report["prices"] = price_events(directory, watch, start, target)
        report["actions"] = action_watch(read, now, watch, start, target)
    except Exception:
        report.setdefault("prices", {"status": "UNKNOWN", "candidates": None})
        report["actions"] = dict(gaps=["ACTIONS_UNVERIFIED"], candidates=None, usage="review_only")
    return report


def receipt_status(original, report):
    # Never hide an upstream error or a failed save. "current" covers local
    # account dates, not a verified readback of the published Drive files.
    if original not in ("success", "nothing_new"):
        return original
    if report is None:
        return "monitor_unavailable"
    if "SESSION_CONFLICT" in report["reasons"]:
        return "session_conflict"
    if not report["current"]:
        return "session_behind"
    return original


def annotate(receipt, report):
    original = receipt["status"]
    receipt["status"] = receipt_status(original, report)
    receipt["monitor"] = report
    if not report:
        print("::warning::Paper monitor unavailable")
        return
    reasons = report["reasons"] + report["actions"]["gaps"]
    candidates = report["actions"]["candidates"]
    if report["prices"]["status"] in ("PARTIAL", "UNKNOWN") or (
            report["prices"]["status"] == "NOT_RESTORED" and original == "success"):
        reasons.append("PRICE_ACTIONS_INCOMPLETE")
    if candidates or report["prices"]["candidates"]:
        reasons.append("ACTION_REVIEW")
    if reasons:
        print("::warning::Paper " + ", ".join(reasons))
    hints = report["prices"]["candidates"]
    print("[paper] calendar=" + report["target"] + " candidates=" +
          ("unknown" if candidates is None else str(len(candidates))) +
          " price_status=" + report["prices"]["status"] +
          " price_events=" + ("unknown" if hints is None else str(len(hints))))


def main():
    tmp = Path(os.environ["RUNNER_TEMP"])
    root = Path(os.environ["PAPER_DIR"])
    now = datetime.now(timezone.utc)
    if sys.argv[1] == "open":
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "clean_v2"))
        from paper import latest_completed_session
        target = latest_completed_session(pd.Timestamp(now))
        data = dict(accounts=account_snapshot(root), target=target.date().isoformat())
        (tmp / "paper_open.json").write_text(json.dumps(data), encoding="utf8")
        return
    from us_lifecycle_refresh import remote
    path = tmp / "LAST_RUN.json"
    receipt = json.loads(path.read_bytes())
    try:
        report = observe(tmp, root, now, os.environ.get("PROBE_DATE", ""), remote,
                         Path(os.environ["R1000_PRIVATE_DATA_DIR"]) / "prices_yahoo")
    except Exception:
        report = None
    annotate(receipt, report)
    path.write_text(json.dumps(receipt, indent=1), encoding="utf8")


if __name__ == "__main__":
    main()
