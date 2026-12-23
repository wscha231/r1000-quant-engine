"""Freshness and retention rules of the private Drive vault (data_vault/). Logs carry names and dates only.

  python data_system/vault.py check <listing.txt> --last-run LAST_RUN.json --macro <macro_fred dir>
  python data_system/vault.py expired <listing.txt>     # price-store copies beyond the newest KEEP_PRICES

<listing.txt> is the output of `rclone lsf -R --files-only gdrive:.../data_vault`.
"""
from __future__ import annotations

import argparse
import calendar
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path

KEEP_PRICES = 4
RULES = {  # dataset: (path pattern, days its newest file may lag)
    "estimates": (r"estimates/estimates_(\d{8})(?:T\d{4}Z)?\.jsonl\.gz", 9),
    "macro": (r"macro/macro_(\d{8})\.tar\.gz", 9),
    "prices": (r"prices/private_store_(\d{8})\.tar", 9),
    "sec_fails": (r"sec_fails/cnsfails(\d{6}[ab])\.zip", 48),  # published 2-4 weeks after each half month
}
PAPER_DAYS, RATE_DAYS = 5, 10


def as_date(s: str) -> date:
    y, m = int(s[:4]), int(s[4:6])
    if s[6] in "ab":
        return date(y, m, 15 if s[6] == "a" else calendar.monthrange(y, m)[1])
    return date(y, m, int(s[6:8]))


def newest(names: list[str]) -> dict[str, date | None]:
    return {k: max((as_date(m[1]) for n in names if (m := re.fullmatch(p, n.strip()))), default=None)
            for k, (p, _) in RULES.items()}


def problems(names: list[str], today: date, last_run: dict | None, rate_date: date | None) -> list[str]:
    out = []
    for k, d in newest(names).items():
        if d is None:
            out.append(f"{k}: nothing stored")
        elif (today - d).days > RULES[k][1]:
            out.append(f"{k}: newest is {d}, limit {RULES[k][1]} days")
    # A copy of a store that stopped updating would look new, so check the source as well.
    ran = (last_run or {}).get("finished_utc", "")[:10]
    ok = (last_run or {}).get("status") in ("success", "nothing_new")
    if not ran or not ok or (today - date.fromisoformat(ran)).days > PAPER_DAYS:
        out.append(f"price store source: last paper run {ran or 'unknown'}, status {(last_run or {}).get('status')}")
    if rate_date is None or (today - rate_date).days > RATE_DAYS:
        out.append(f"macro: newest 10-year yield is {rate_date}")
    return out


def expired(names: list[str]) -> list[str]:
    copies = sorted(n.strip() for n in names if re.fullmatch(RULES["prices"][0], n.strip()))
    return copies[:-KEEP_PRICES]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["check", "expired"])
    ap.add_argument("listing", type=Path)
    ap.add_argument("--last-run", type=Path)
    ap.add_argument("--macro", type=Path)
    a = ap.parse_args(argv)
    names = a.listing.read_text().splitlines()
    if a.command == "expired":
        print("\n".join(expired(names)))
        return 0
    last = json.loads(a.last_run.read_text()) if a.last_run and a.last_run.exists() else None
    f = a.macro / "DGS10.csv" if a.macro else None
    rate = date.fromisoformat(f.read_text().split()[-1].split(",")[0]) if f and f.exists() else None
    for k, d in newest(names).items():
        print(f"[vault] {k}: newest {d}")
    bad = problems(names, datetime.now(timezone.utc).date(), last, rate)
    for p in bad:
        print(f"::error::[vault] {p}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
