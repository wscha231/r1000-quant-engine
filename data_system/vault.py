"""Freshness and retention rules of the private Drive vault (data_vault/). Logs carry names and dates only.

  python data_system/vault.py check <listing.txt> --store-saved "2026-12-26 04:00:00" --macro <macro_fred dir>
  python data_system/vault.py expired <listing.txt>     # price-store copies beyond the newest KEEP_PRICES

<listing.txt> is the output of `rclone lsf -R --files-only gdrive:.../data_vault`.
"""
from __future__ import annotations

import argparse
import calendar
import re
from datetime import date, datetime, timezone
from pathlib import Path

KEEP_PRICES = 4
RULES = {  # dataset: (path pattern, days its newest file may lag)
    "estimates": (r"estimates/estimates_(\d{8})(?:T\d{4}Z)?\.jsonl\.gz", 9),
    "macro": (r"macro/macro_(\d{8})\.tar\.gz", 9),
    "prices": (r"prices/private_store_(\d{8})\.tar", 9),
    "sec_fails": (r"sec_fails/cnsfails(\d{6}[ab])\.zip", 48),  # published 2-4 weeks after each half month
    "fund_shares": (r"fund_files/fund_shares_(\d{8})T\d{4}Z\.csv\.gz", 9),
    "fund_holdings": (r"fund_files/fund_holdings_(\d{8})T\d{4}Z\.tar\.gz", 9),
    "nport": (r"nport/nport_(\d{8})T\d{4}Z\.jsonl\.gz", 9),
    "form13f": (r"form13f/form13f_(\d{8})_v2\.csv\.gz", 130),  # each covers three months of filings
}
STORE_DAYS, RATE_DAYS = 5, 10


def as_date(s: str) -> date:
    y, m = int(s[:4]), int(s[4:6])
    if s[6] in "ab":
        return date(y, m, 15 if s[6] == "a" else calendar.monthrange(y, m)[1])
    return date(y, m, int(s[6:8]))


def newest(names: list[str]) -> dict[str, date | None]:
    return {k: max((as_date(m[1]) for n in names if (m := re.fullmatch(p, n.strip()))), default=None)
            for k, (p, _) in RULES.items()}


def problems(names: list[str], today: date, store_saved: date | None, rate_date: date | None) -> list[str]:
    out = []
    for k, d in newest(names).items():
        if d is None:
            out.append(f"{k}: nothing stored")
        elif (today - d).days > RULES[k][1]:
            out.append(f"{k}: newest is {d}, limit {RULES[k][1]} days")
    # A copy of a store that stopped updating would look new, so check when the paper run last saved the store itself.
    if store_saved is None or (today - store_saved).days > STORE_DAYS:
        out.append(f"price store source: last saved {store_saved}, limit {STORE_DAYS} days")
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
    ap.add_argument("--store-saved", default="")
    ap.add_argument("--macro", type=Path)
    a = ap.parse_args(argv)
    names = a.listing.read_text().splitlines()
    if a.command == "expired":
        print("\n".join(expired(names)))
        return 0
    saved = date.fromisoformat(a.store_saved[:10]) if a.store_saved else None
    f = a.macro / "DGS10.csv" if a.macro else None
    rate = date.fromisoformat(f.read_text().split()[-1].split(",")[0]) if f and f.exists() else None
    for k, d in newest(names).items():
        print(f"[vault] {k}: newest {d}")
    bad = problems(names, datetime.now(timezone.utc).date(), saved, rate)
    for p in bad:
        print(f"::error::[vault] {p}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
