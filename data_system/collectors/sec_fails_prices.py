"""New half-month SEC fails-to-deliver files, kept as published. Public domain (SEC).

Each row carries the closing price of the trading day before its settlement date. It is the only free price
left for issuers that Yahoo drops after delisting. Prices are raw: no split, spin-off or dividend adjustment.

Run:  python data_system/collectors/sec_fails_prices.py --out <dir> --have <listing.txt> [--since 202611]
"""
from __future__ import annotations

import argparse
import io
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import get_with_retry, sec_session  # noqa: E402

PAGE = "https://www.sec.gov/data-research/sec-markets-data/fails-deliver-data"
HEADER = ["SETTLEMENT DATE", "CUSIP", "SYMBOL", "QUANTITY (FAILS)", "DESCRIPTION", "PRICE"]
MIN_ROWS = 10_000


def published(html: str) -> dict[str, str]:
    """File name -> address of every half-month file linked on the SEC page."""
    links = re.findall(r'href="([^"]*/(cnsfails\d{6}[ab])[^"/]*\.zip)"', html)
    return {f"{stem}.zip": (u if u.startswith("http") else "https://www.sec.gov" + u) for u, stem in links}


def due(links: dict[str, str], have: set[str], since: str) -> list[str]:
    return sorted(n for n in links if n not in have and n[8:14] >= since)


def check(blob: bytes) -> int:
    """Rows in the file; raises if it is not a complete fails file."""
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        lines = z.read(z.namelist()[0]).decode("latin1").splitlines()
    if [c.strip().upper() for c in lines[0].split("|")] != HEADER:
        raise ValueError("unexpected header")
    n = sum(1 for line in lines[1:] if re.match(r"\d{8}\|", line))
    if n < MIN_ROWS:
        raise ValueError(f"only {n} rows")
    return n


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--have", type=Path, required=True, help="text file with the names already stored")
    ap.add_argument("--since", default="202611")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    s = sec_session()
    links = published(get_with_retry(s, PAGE).text)
    if not links:
        print("[sec_fails] no files found on the SEC page")
        return 1
    have = {Path(x.strip()).name for x in a.have.read_text().splitlines()}
    for name in due(links, have, a.since):
        blob = get_with_retry(s, links[name]).content
        rows = check(blob)
        (a.out / name).write_bytes(blob)
        print(f"[sec_fails] {name} rows {rows}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
