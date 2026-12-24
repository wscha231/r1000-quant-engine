"""Watched Paper account that holds the AI's monthly stock picks. It places no orders and never changes the target.

Rules are in prereg/AI_PICKS_V1.md. The ledger works like paper_copy.py's: one JSON line per NYSE session, written once,
positions moved by the change of Yahoo's adjusted close. The account opens when the first score file is stored, trades at
the first close after a newer file was stored, and grades the file it held until then at the same close.
Logs carry dates and counts only; names, scores and values stay in the private store.

Run:  python research/qqq_core/paper_ai.py run --ledger <ai_picks.jsonl> --scores <folder> [--code-sha SHA]
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paper_copy as copy  # noqa: E402
import paper_core as core  # noqa: E402
from ai_picks import KEEP, PER_INDUSTRY, PICKS, choose, grade, load_scores, verdict  # noqa: E402
from paper_core import Blocked, completed_sessions  # noqa: E402

RULES = {"schema": "ai_paper_v1", "account": "ai_picks", "cash": 100_000.0, "cost": copy.RULES["cost"],
         "picks": PICKS, "keep": KEEP, "per_industry": PER_INDUSTRY}
MIN_GRADED = 0.9          # share of the scored companies that must have a return


def score_files(folder: Path) -> list[dict]:
    try:
        return sorted((load_scores(p) for p in folder.glob("scores_????-??.jsonl")), key=lambda f: f["month"])
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        raise Blocked(f"a score file cannot be read: {type(exc).__name__}") from exc


def in_use(lines: list[dict], files: list[dict]) -> dict | None:
    """The file of the last trade. Every file that was traded must still be there, byte for byte."""
    have, last = {f["month"]: f for f in files}, None
    for x in (x["scores"] for x in lines if "scores" in x):
        last = have.get(x["month"])
        if last is None or last["sha256"] != x["sha256"]:
            raise Blocked(f"the score file of {x['month']} is gone or was changed after it was used")
    return last


def growth(mk: copy.Market, ticker: str, day: pd.Timestamp, before: pd.Timestamp) -> float | None:
    """Total return between two closes; a stock that stopped trading in between keeps its last price."""
    x = mk.table(ticker)
    if not len(x) or not len(x.loc[:before]):
        return None
    return float(x.loc[:day, "Adj Close"].iloc[-1] / x.loc[:before, "Adj Close"].iloc[-1])


def advance(lines: list[dict], mk: copy.Market, files: list[dict], now: pd.Timestamp):
    """Yield the line of every completed session after the last one, in order; stop where a price may still arrive."""
    if not files:
        if lines:
            raise Blocked("the score files are gone")
        return
    today = now.tz_convert("America/New_York").tz_localize(None).normalize()
    first = pd.Timestamp(lines[-1]["session"]) if lines else files[0]["stored"].tz_localize(None).normalize() - pd.Timedelta(days=10)
    closes = core.CALENDAR(first, today + pd.Timedelta(days=10))
    cal = pd.DatetimeIndex(closes.index)
    done = completed_sessions(cal, now)
    late = lambda d: now - closes[d] > core.LATE  # noqa: E731
    lines, last = list(lines), in_use(lines, files)
    # The account opens at the last close before the first file was stored.
    todo = [d for d in done if d > first] if lines else [d for d in done if d >= max(c for c in done if closes[c] <= files[0]["stored"])]
    revised = copy.revisions(lines, mk) if lines and todo else {}        # what this run records cannot differ within the run
    for d in todo:
        if standing(lines)[1] == "fail":       # the rules end the account there
            return
        if not mk.has("QQQ", d):
            if late(d):
                raise Blocked(f"no QQQ price for {d:%Y-%m-%d} long after its close")
            return
        if not lines:
            line = {"session": f"{d:%Y-%m-%d}", "rules": RULES, "holdings": {}, "cash": RULES["cash"], "equity": RULES["cash"], "qqq_index": 1.0}
        else:
            new = next((f for f in reversed(files) if f["stored"] < closes[d] and (last is None or f["month"] > last["month"])), None)
            prev = lines[-1] | {"decision": new and {"signal": new["month"], "weights": choose(new["rows"], list(lines[-1]["holdings"]))}}
            odd = copy.unsettled(prev, d, mk)
            unpriced = [t for t in last["rows"].index if not mk.has(t, d)] if new and last else []
            if (odd or unpriced) and not late(d):
                return
            gone = sum(not mk.has(t, d) for t in odd)
            if gone > PICKS / 4:
                raise Blocked(f"{gone} names have no price for {d:%Y-%m-%d}")
            extra = {}
            if new and last:
                since = next(x["session"] for x in reversed(lines) if "scores" in x)
                ret = pd.Series({t: growth(mk, t, d, pd.Timestamp(since)) for t in last["rows"].index}, dtype=float) - 1
                if ret.notna().mean() < MIN_GRADED:
                    raise Blocked(f"only {ret.notna().mean():.0%} of the scored companies have a return")
                extra["grade"] = {"month": last["month"], "from": since} | grade(last["rows"], ret)
            money, index = copy.corrected(lines, revised)
            if abs(money) > copy.MAX_REVISION * prev["equity"]:
                raise Blocked("later price corrections are too large to accept unseen")
            line, revised = copy.step(prev, d, mk, money, index, revised) | extra, {}
            if new:
                line["scores"] = {k: new[k] for k in ("month", "reader", "sha256")} | {"stored_at_utc": new["stored"].isoformat(timespec="seconds")}
                last = new
        line |= {"decision": None, "month_end": bool(cal[cal > d][0].month != d.month)}
        lines.append(line)
        yield line


def prices_from(lines: list[dict], now: pd.Timestamp) -> pd.Timestamp:
    """The first day whose prices a run needs. The scores of the last trade are still to be graded, however long ago it was."""
    if not lines:
        return now.tz_localize(None).normalize() - copy.WINDOW
    traded = [pd.Timestamp(x["session"]) - pd.Timedelta(days=10) for x in lines if "scores" in x]
    return min([pd.Timestamp(lines[-1]["session"]) - copy.WINDOW, *traded[-1:]])


def standing(lines: list[dict]) -> tuple[list[float], str]:
    """The grades so far and the state of the test under the registered rule."""
    corrs, ahead = [], {}
    for x in lines:
        if "grade" in x:
            corrs.append(x["grade"]["corr"])
            ahead[len(corrs)] = x["equity"] / RULES["cash"] > x["qqq_index"]
    return corrs, verdict(corrs, ahead)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["run"])
    ap.add_argument("--ledger", type=Path, required=True)
    ap.add_argument("--scores", type=Path, required=True)
    ap.add_argument("--code-sha", default=os.environ.get("GITHUB_SHA", "local"))
    a = ap.parse_args(argv)
    now = pd.Timestamp(datetime.now(timezone.utc))
    try:
        lines, files, new = core.load(a.ledger, RULES), score_files(a.scores), 0
        mk = copy.Market(prices_from(lines, now))
        for x in advance(lines, mk, files, now):      # saved one by one: a later stop keeps them
            core.append(a.ledger, [x | {"recorded_at_utc": now.isoformat(timespec="seconds"), "code_sha": a.code_sha}])
            new += 1
        lines = core.load(a.ledger, RULES)
        corrs, state = standing(lines)
        print(f"[ai_paper] new_sessions={new} last={lines[-1]['session'] if lines else 'none'} sessions={len(lines)} score_files={len(files)} "
              f"trades={sum('scores' in x for x in lines)} graded={len(corrs)} state={state} closes_from_alpaca={mk.lent}")
    except Blocked as exc:
        print(f"::error::[ai_paper] BLOCKED {exc}")
        return 2
    except Exception as exc:      # noqa: BLE001 - a traceback could print names; the type and line are enough to look
        tb = exc.__traceback__
        while tb.tb_next and tb.tb_next.tb_frame.f_code.co_filename == __file__:
            tb = tb.tb_next
        print(f"::error::[ai_paper] {type(exc).__name__} at line {tb.tb_lineno}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
