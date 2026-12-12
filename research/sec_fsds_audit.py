"""Offline FSDS coverage audit. Never prepares or replaces an operating cache.

A filing-quarter archive can include a submission accepted on the preceding
quarter's last evening. Preserve the source and both clocks. Run the existing
strict reader on temporary 10-Q/K partitions by actual acceptance quarter.
No partition survives this call. The result cannot authorize trading or training.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.prepare_sec_financial_caches import inspect_fsds, regular_path, require, sha

FORMS = frozenset({"10-K", "10-K/A", "10-Q", "10-Q/A"})


def _quarter(dt):
    return dt.year * 4 + (dt.month - 1) // 3


def _date(text, fmt):
    value = datetime.strptime(text, fmt)
    require(value.strftime(fmt) == text, "invalid_date_format")
    return value


def _submissions(stream, requested, now):
    records = _records(stream)
    header, _ = next(records)
    require(len(header) == len(set(header)), "duplicate_fields")
    indexes = [header.index(k) for k in ("adsh", "form", "filed", "accepted", "period")]
    rows, excluded, inverted = {}, Counter(), 0
    for fields, _ in records:
        require(len(fields) == len(header), "submission_shape")
        key, form, filed, accepted, period = (fields[i].encode("ascii") for i in indexes)
        require(re.fullmatch(rb"\d{10}-\d{2}-\d{6}", key) and key not in rows, "invalid_accession")
        posted = _date(filed.decode("ascii"), "%Y%m%d")
        require(_quarter(posted) == requested and posted.date() <= now.date(), "filing_quarter")
        if form.decode("ascii") not in FORMS:
            excluded["outside_forms"] += 1
            excluded["outside_forms_missing_period"] += int(not period)
            rows[key] = None
            continue
        require(period and re.fullmatch(rb"\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d(?:\.\d+)?", accepted),
                "invalid_in_scope_clock")
        stamp = datetime.fromisoformat(accepted.decode("ascii"))
        q = _quarter(stamp)
        require(q in {requested - 1, requested}, "unexpected_acceptance_quarter")
        # Preserve date inversions for explicit review. Do not infer publication.
        inverted += int(stamp.date() > posted.date())
        rows[key] = q
    return rows, excluded, inverted


def _records(stream):
    """Validate complete logical TSV records, preserving original bytes for the reader."""
    physical = []

    def lines():
        for raw in stream:
            physical.append(raw)
            yield raw.decode("utf-8")

    try:
        for fields in csv.reader(lines(), delimiter="\t", strict=True):
            raw = b"".join(physical)
            physical.clear()
            yield fields, raw
    except csv.Error as exc:
        raise ValueError("invalid_tsv") from exc


def _copy(stream, tables, rows, counts):
    records = _records(stream)
    columns, header = next(records)
    require(columns and columns[0] == "adsh" and len(columns) == len(set(columns)), "unexpected_table_header")
    for target in tables.values():
        target.write(header)
    for fields, line in records:
        require(len(fields) == len(columns), "table_row_shape")
        key = fields[0].encode("ascii")
        require(key in rows, "orphan_accession")
        q = rows[key]
        counts[q] += 1
        if q is not None:
            tables[q].write(line)


def audit(path, digest):
    from contextlib import ExitStack

    path = regular_path(path)
    match = re.fullmatch(r"(\d{4})q([1-4])\.zip", path.name)
    require(match and re.fullmatch(r"[0-9a-f]{64}", digest), "source_identity")
    # The ZIP reader must consume exactly the bytes whose digest we checked.
    snapshot = path.read_bytes()
    require(hashlib.sha256(snapshot).hexdigest() == digest, "source_identity")
    year, quarter = map(int, match.groups())
    requested = year * 4 + quarter - 1
    now = datetime.now(timezone.utc)
    parts = []
    totals = {}
    with tempfile.TemporaryDirectory() as scratch, zipfile.ZipFile(io.BytesIO(snapshot)) as original:
        names = original.namelist()
        require(len(set(names)) == len(names) and {"sub.txt", "num.txt"} <= set(names), "source_members")
        require(original.testzip() is None, "source_crc")
        with original.open("sub.txt") as stream:
            rows, excluded, inverted = _submissions(stream, requested, now)
        quarters = sorted(set(rows.values()) - {None})
        require(requested in quarters, "empty_in_scope_quarter")
        with ExitStack() as stack:
            archives = {q: stack.enter_context(zipfile.ZipFile(Path(scratch) / f"{q}.zip", "x"))
                        for q in quarters}
            for table in ("sub", "num"):
                name = table + ".txt"
                counts = Counter()
                with ExitStack() as files:
                    outputs = {q: files.enter_context(a.open(name, "w", force_zip64=True))
                               for q, a in archives.items()}
                    with original.open(name) as stream:
                        _copy(stream, outputs, rows, counts)
                totals[table] = counts
        for q in quarters:
            y, offset = divmod(q, 4)
            info = inspect_fsds(Path(scratch) / f"{q}.zip", y, offset + 1, now)
            for table in totals:
                require(info[table + "_rows"] == totals[table][q], "partition_count_mismatch")
            parts.append({"acceptance_quarter": f"{y}q{offset+1}", "filings": info["sub_rows"],
                          "numeric_rows": info["num_rows"], "partition_sha256": info["sha256"]})
    require(sha(path) == digest, "source_changed")
    return {"schema": "sec-fsds-research-audit-v1", "source_sha256": digest,
            "filing_quarter": path.stem, "all_filings": len(rows), "excluded": dict(excluded),
            "outside_numeric": totals["num"][None], "all_numeric": sum(totals["num"].values()),
            "accepted_after_filed_date": inverted, "partitions": parts,
            "historical_pit_certified": False, "training_allowed": False,
            "canonical_cache_updated": False, "production_activation_allowed": False}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    cli.add_argument("--sha256", required=True)
    args = cli.parse_args()
    print(json.dumps(audit(args.archive, args.sha256), indent=2))
