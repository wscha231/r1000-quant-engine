"""Consume a frozen WATCH price observation without authorizing a model label."""
from collections import defaultdict
from datetime import datetime, timezone
from math import isclose, isfinite
from zoneinfo import ZoneInfo

from research.a2_research_intake_v1 import decode, digest, need, stamp, validate_cohort
from tools.run_autolearning_winner_challenger import return_stats


def consume_watch_prices(frozen, sidecar, bars, sessions, receipt, *, pins, cutoff,
                         identities, artifact_resolver, target_calendar):
    inputs = dict(frozen=frozen, sidecar=sidecar, bars=bars, sessions=sessions,
                  receipt=receipt, identities=identities, calendar=target_calendar)
    need({k: digest(v) for k, v in inputs.items()} == pins, "OBSERVATION_PINS")
    native = validate_cohort(frozen, cutoff=cutoff, identities=identities,
                             artifact_resolver=artifact_resolver)
    need(not native["learning_eligible"], "OBSERVATION_SCOPE")
    supplied, market, provenance = map(decode, (sidecar, bars, receipt))
    targets = decode(target_calendar)["targets"]
    received = datetime.strptime(provenance["received_at_utc"], "%Y-%m-%d %H:%M:%S UTC").replace(
        tzinfo=timezone.utc)
    need(received <= stamp(cutoff), "RECEIVED_AFTER_CUTOFF")
    need(provenance["feed"] == "SIP" and market["request"]["feed"] == "sip"
         and market["request"]["timeframe"] == "1Day" and market["request"]["currency"] == "USD"
         and provenance["return_basis"] == "GROSS_PRICE_ONLY_DIAGNOSTIC", "PRICE_SCOPE")
    need(sorted((s["sha256"], s["bytes"]) for s in provenance["sources"]) ==
         sorted((digest(x), len(x)) for x in (bars, sessions)), "BAR_LINEAGE")
    need(supplied["source_cohort_sha256"] == pins["frozen"] and supplied["research_only"] is True
         and supplied["learning_eligible"] is False, "SIDECAR_SCOPE")
    et = ZoneInfo("America/New_York")
    closes = {}
    for s in decode(sessions)["calendar"]:
        dt = datetime.fromisoformat(s["close"])
        need(dt.date().isoformat() == s["date"] and dt.tzinfo is None and s["date"] not in closes,
             "SESSION_DUPLICATE_OR_CLOCK")
        closes[s["date"]] = dt.replace(tzinfo=et).astimezone(timezone.utc)
    prices = {}
    for ticker, records in market["bars"].items():
        for r in records:
            day = stamp(r["timestamp"]).astimezone(et).date().isoformat()
            value = r["close"]
            need(day in closes and ticker == r["symbol"] and (ticker, day) not in prices and
                 type(value) in (float, int) and isfinite(value) and value > 0, "INVALID_BAR")
            prices[ticker, day] = value
    by_key = {(s["decision_id"], s["horizon"]): s for s in supplied["rows"]}
    need(len(by_key) == len(supplied["rows"]) == native["denominator_count"], "DENOMINATOR")
    counts, rows = defaultdict(list), []
    for r in native["rows"]:
        k = (r["decision_id"], r["horizon"])
        s = by_key.get(k)
        need(s is not None and r["status"] == "UNRESOLVED" and r["selection_status"] == "WATCH"
             and all(s[x] == r[x] for x in ("event_id", "cohort_id", "asset_id", "security_id",
                     "issuer_id", "benchmark_id", "decision_at", "selection_status", "target_session"))
             and r["target_calendar_sha256"] == pins["calendar"]
             and s["source_cohort_sha256"] == pins["frozen"] and s["include_in_denominator"] is True
             and s["research_only"] is True and s["original_status"] == r["status"]
             and all(s[x] is False for x in ("learning_eligible", "actual_execution_verified",
                                             "formal_outcome_admitted")), "WATCH_BINDING")
        target = r["target_session"]
        due = stamp(targets[":".join(k)]["close_at"])
        entry = s["entry_session"]
        symbol = r["asset_id"].removeprefix("US:")
        need(s["symbol"] == symbol and r["benchmark_id"] == "US:SPY" and
             stamp(s["observed_at"]) == received and stamp(s["target_close_at"]) == due
             and closes.get(entry) == stamp(s["entry_close_at"]) and
             stamp(r["decision_at"]).astimezone(et).date().isoformat() == entry and
             stamp(r["decision_at"]) < closes[entry] <= received and closes[entry] < due, "CLOCK")
        observed = None
        fields = ("gross_price_return", "benchmark_gross_price_return", "excess_price_return")
        if due > received:
            need(s["diagnostic_status"] == "IMMATURE" and s["target_close"] is None and
                 all(s[x] is None for x in fields), "IMMATURE_VALUE")
            state = "IMMATURE"
        else:
            need(closes.get(target) == due, "EXACT_CLOSE")
            keys = [(t, d) for t in (symbol, "SPY") for d in (entry, target)]
            if any(key not in prices for key in keys):
                need(s["diagnostic_status"] == "MISSING_EXACT_PRICE" and s["target_close"] is None
                     and all(s[x] is None for x in fields), "MISSING_VALUE")
                state = "MISSING_EXACT_PRICE"
            else:
                p, q, b, c = [prices[key] for key in keys]
                a, bench = q / p - 1, c / b - 1
                state = "PRICE_ONLY_OBSERVED_NOT_ADMITTED"
                need(s["diagnostic_status"] == state and (p, q) == (s["entry_close"], s["target_close"])
                     and all(type(s[x]) in (int, float) and isclose(s[x], v, rel_tol=0, abs_tol=1e-12)
                             for x, v in zip(fields, (a, bench, a - bench))), "RETURN_MISMATCH")
                observed = a - bench
        counts[k[1]].append(observed)
        rows.append(dict(decision_id=k[0], horizon=k[1], target_session=target, status=state,
                         gross_price_excess=observed, economic_eligible=False, used_in_training=False))
    return dict(input_hashes=pins, cutoff=cutoff, rows=rows, learning_eligible=False,
                maturity_candidate=native["maturity_candidate"], admission="NOT_VERIFIED",
                by_horizon={k: dict(denominator=len(v), excess=return_stats([x for x in v if x is not None]))
                            for k, v in counts.items()})
