"""Does a new kind of information add anything to the score we already have? Rules: prereg/SELECTION_GATE_V1.md, section 6. RESEARCH ONLY.

  python research/qqq_core/information_gate.py <source name> <private case folder> [--out result.json]

The case folder is the one of selection_gate.py plus signals.csv: date,key,base,new,collected_at (base = the present score, new = the new
information, collected_at = when we stored it). The sources are listed in information_sources.json before their first return is looked at.
A pass allows one new rule to be written down and sent to selection_gate.py. It changes no score, weight or account.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

import selection_gate as gate
from analyst_v1 import tstat

SOURCES = Path(__file__).with_name("information_sources.json")
SHUFFLES, LEVEL, MIN_COVER, MIN_NAMES = 1000, 0.05, 0.60, 50


def left_over(x: np.ndarray, base: np.ndarray, groups: pd.Series) -> np.ndarray:
    """The part of a rank that the present score and the industry do not explain."""
    X = np.column_stack([base, pd.get_dummies(groups).to_numpy(dtype=float)])
    return x - X @ np.linalg.lstsq(X, x, rcond=None)[0]


def rank(x: pd.Series) -> np.ndarray:
    return x.round(12).rank(pct=True).to_numpy()


def outcome(w: gate.World, i: int, codes: pd.Index, days: int) -> pd.Series:
    """Return from the close after the signal over the next sessions. Without both prices it stays missing."""
    a, b, c = i + 1, i + 1 + days, np.array([w.col[x] for x in codes])
    paid = w.last[c] < b                                            # ended before: the final payment is known
    end = np.where(paid, w.filled[b, c], w.P[b, c])
    return pd.Series(end / w.P[a, c] - 1, codes)


def study(w: gate.World, signals: pd.DataFrame, days: int, min_dates: int, level: float, min_names: int = MIN_NAMES) -> dict:
    """Rank correlation of the new part with the later return, date by date, against the same information dealt at random."""
    rows, free, lost, seen = [], -1, 0, 0
    rng = np.random.default_rng(gate.RULES["seed"])
    for d, z in signals.groupby("date"):
        i = w.at[d]
        if i < free or i + 1 + days >= len(w.days):                # no two periods overlap
            continue
        free = i + days
        pool, z = w.pool_at(i), z.set_index("code")
        gate.need(pool is not None and z.index.isin(pool.index).all(), "a signal for a name that is not on the list")
        gate.need(len(z) >= max(min_names, MIN_COVER * len(pool)), "the signal covers too few names")
        y = outcome(w, i, z.index, days)
        seen, lost = seen + len(y), lost + int(y.isna().sum())
        z, y = z[y.notna()], y.dropna()
        g = pool.group.reindex(z.index)
        base, after = rank(z.base), left_over(rank(y), rank(z.base), g)
        own = np.corrcoef(left_over(rank(z.new), base, g), after)[0, 1]
        order = np.arange(len(z))
        blank = []
        for _ in range(SHUFFLES):
            mixed = order.copy()
            for part in g.groupby(g.to_numpy()).indices.values():
                mixed[part] = rng.permutation(part)
            blank.append(np.corrcoef(left_over(rank(z.new)[mixed], base, g), after)[0, 1])
        rows.append((d, own, blank))
    gate.need(lost <= gate.RULES["max_missing"] * max(seen, 1), "later prices are missing for too many names")
    if len(rows) < min_dates:
        return {"status": "WAITING", "dates": len(rows), "needed": min_dates}
    own, blank = np.array([r[1] for r in rows]), np.array([r[2] for r in rows]).mean(axis=0)
    half, p = len(own) // 2, float((1 + (blank >= own.mean()).sum()) / (1 + SHUFFLES))
    passed = p <= level and own[:half].mean() > 0 and own[half:].mean() > 0
    return {"status": "PASS" if passed else "FAIL", "dates": len(own), "mean_rank_correlation": float(own.mean()), "t": tstat(own), "p": p, "level": level,
            "first_half": float(own[:half].mean()), "second_half": float(own[half:].mean()), "names_without_later_price": lost}


def evaluate(source: str, folder: Path, now: pd.Timestamp | None = None, sources: dict | None = None, rules: dict | None = None, min_names: int = MIN_NAMES) -> dict:
    sources = sources or json.loads(SOURCES.read_text(encoding="utf-8"))["sources"]
    now = now or pd.Timestamp(datetime.now(timezone.utc))
    out = {"source": source, "tested_sources": len(sources), "research_only": True, "promotion_allowed": False}
    try:
        gate.need(source in sources, "the source is not registered")
        s = sources[source]
        if now < pd.Timestamp(s["not_before"], tz="UTC"):
            return {**out, "status": "WAITING", "not_before": s["not_before"]}         # nothing is read, so nothing can leak
        w = gate.World(folder, {**gate.RULES, **(rules or {})})
        grade = gate.status(checks := gate.data_stage(w))
        if grade != "PASS":
            return {**out, "status": "BLOCKED", "why": "data", "checks": [k for k, c in checks.items() if not c["ok"]]}
        x = gate.table(w.folder / "signals.csv", ("date", "key", "base", "new", "collected_at"), ("base", "new"))
        gate.need(not x.duplicated(["date", "key"]).any() and x.date.isin(w.days).all() and x.key.isin(w.code).all(), "signals.csv: repeated or unknown rows")
        stored = gate.known(x.collected_at)
        gate.need((stored <= gate.close_of(x.date)).all(), "a value was stored after its signal; later copies are not history")
        gate.need((stored >= pd.Timestamp(s["first_collected"], tz="UTC")).all(), "a value is dated before the collection began")
        x["code"] = x.key.map(w.code)
        return {**out, **study(w, x, s["horizon_sessions"], s["min_dates"], LEVEL / len(sources), min_names)}
    except gate.Blocked as e:
        return {**out, "status": "BLOCKED", "why": str(e)}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("source")
    p.add_argument("folder", type=Path)
    p.add_argument("--out", type=Path)
    a = p.parse_args(argv)
    result = json.dumps(evaluate(a.source, a.folder), ensure_ascii=False, indent=1)
    print(result)
    if a.out:
        with a.out.open("x", encoding="utf-8") as f:
            f.write(result)
    return {"PASS": 0, "FAIL": 1}.get(json.loads(result)["status"], 2)


if __name__ == "__main__":
    raise SystemExit(main())
