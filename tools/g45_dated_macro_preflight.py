"""Replay existing dated macro inputs on the G45 calendar without prices or fit."""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path

from tools import a4_macro_learning as learning
from tools import a4_rtdsm_sources as vintage
from tools.daily_crisis_report_clock import mcal
from tools.macro_history_sources import digest, encoded, exclusive, require, stamp, utc_now


def completed_schedule(start, through, cutoff):
    decision = stamp(cutoff)
    schedule = mcal.get_calendar("NYSE").schedule(
        start_date=start, end_date=min(decision.date().isoformat(), through))
    return schedule[schedule["market_close"] <= decision]


def preflight(transport, generations, *, start, through, decision_cutoff, archive_cutoff):
    """Replay existing dated workbooks on the G45 calendar without price access."""
    generations = tuple(generations)
    require(len(generations) == len(set(generations)) == len(vintage.FEEDS),
            "study_dated_macro_generation_count")
    first, last = date.fromisoformat(start), date.fromisoformat(through)
    require(start == first.isoformat() and through == last.isoformat() and
            date(1964, 1, 1) <= first <= last <= stamp(decision_cutoff).date() and
            stamp(decision_cutoff) <= stamp(archive_cutoff), "study_dated_macro_window")
    schedule = completed_schedule(start, through, decision_cutoff)
    require(2 <= len(schedule) <= 10000, "study_dated_macro_session_budget")
    sessions = [dict(session=day.date().isoformat(), close_utc=close.isoformat())
                for day, close in schedule["market_close"].items()]
    final_close = schedule["market_close"].iloc[-1]

    observations, sources, first_visible_at = [], {}, {}
    for generation in sorted(generations):
        rows, manifest = vintage.read_generation(transport, generation, cutoff=archive_cutoff)
        feed = manifest["feed"]
        require(feed not in sources, "study_dated_macro_duplicate_feed")
        alias = vintage.FEEDS[feed][0]
        logical, *_ = vintage.register()[alias]
        feature = "change_1_month:" + logical
        visible = [row for row in rows if stamp(row["available_at"]) <= final_close]
        require(bool(visible), "study_dated_macro_no_visible_vintage")
        first_visible_at[feature] = min(stamp(row["available_at"]) for row in visible)
        observations.extend(visible)
        sources[feed] = dict(source_id="rtdsm:" + alias, logical_id=logical, feature=feature,
            generation_sha256=generation, visible_archive_rows=len(visible),
            original_sha256=manifest["original_sha256"],
            normalized_object_sha256=manifest["normalized_object_sha256"],
            documentation_sha256=manifest["documentation_sha256"],
            rights_notice_sha256=manifest["rights_notice_sha256"])

    all_features = learning.replay_features(observations, sessions)
    features = {name: all_features[name] for name in first_visible_at}
    for proof in sources.values():
        name = proof["feature"]
        # G45's first visible snapshot seeds the baseline. It is not a new release.
        first_close = schedule["market_close"].searchsorted(first_visible_at[name])
        features[name].iloc[first_close] = float("nan")
        samples = features[name].dropna()
        proof.update(samples=len(samples),
            first_sample_session=samples.index[0].date().isoformat() if len(samples) else None,
            last_sample_session=samples.index[-1].date().isoformat() if len(samples) else None)

    return dict(schema="g45-dated-macro-preflight-v1", decision_cutoff=decision_cutoff,
        archive_cutoff=archive_cutoff, availability_basis="DATE_ARCHIVE_RESEARCH_ONLY",
        sources=sources, feature_history=learning.feature_history(features, sessions),
        calendar_sha256=digest(schedule.to_csv().encode()),
        price_inputs_read=0, model_fit=False, historical_pit_certified=False,
        eligible_for_selector=False, g45_study_completed=False, durable_remote_verified=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Replay pinned RTDSM inputs on the G45 calendar without prices or fit.")
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--generation", action="append", required=True)
    parser.add_argument("--start", required=True)
    parser.add_argument("--through", required=True)
    parser.add_argument("--decision-cutoff", required=True)
    parser.add_argument("--archive-cutoff", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    require(stamp(args.archive_cutoff) <= stamp(utc_now()), "study_dated_macro_future_archive_cutoff")
    result = preflight(vintage.PreparedReader(args.archive), args.generation,
        start=args.start, through=args.through, decision_cutoff=args.decision_cutoff,
        archive_cutoff=args.archive_cutoff)
    exclusive(args.output, encoded(result))
    print(json.dumps({"sessions": result["feature_history"]["sessions"],
        "macro_sample_counts": {k: v["samples"] for k, v in result["sources"].items()},
        "g45_study_completed": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
