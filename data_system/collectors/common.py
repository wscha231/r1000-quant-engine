"""Shared helpers for the data_system collectors.

Storage rule (see data_system/README.md):
- public/  : committed to this PUBLIC repository. Only public-domain or openly
             licensed data (SEC filings, U.S. government statistics, OpenFIGI).
- private  : licensed or terms-restricted data (Yahoo prices, ICE spreads, VIX).
             Never committed here. Location comes from R1000_PRIVATE_DATA_DIR,
             default data_system/private/ (git-ignored).
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

DS_ROOT = Path(__file__).resolve().parents[1]
PUBLIC = DS_ROOT / "public"
PRIVATE = Path(os.environ.get("R1000_PRIVATE_DATA_DIR") or (DS_ROOT / "private"))
STATUS_PATH = PUBLIC / "status.json"

# SEC fair access asks for a descriptive User-Agent with a contact address.
# Set SEC_USER_AGENT in the environment; the fallback is a generic research
# label so a personal address never ends up in code or logs.
GENERIC_SEC_UA = "r1000-data-system research-bot admin@r1000-research.invalid"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sec_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": os.environ.get("SEC_USER_AGENT") or GENERIC_SEC_UA,
        "Accept-Encoding": "gzip, deflate",
    })
    return s


def get_with_retry(session: requests.Session, url: str, *, throttle_s: float = 0.2,
                   retries: int = 4, timeout: int = 60, **kwargs: Any) -> requests.Response:
    """GET with paced retries. SEC allows at most 10 requests per second."""
    last: Exception | None = None
    for attempt in range(retries):
        try:
            resp = session.get(url, timeout=timeout, **kwargs)
            if resp.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"{resp.status_code} for {url}")
            resp.raise_for_status()
            return resp
        except Exception as exc:  # network or HTTP error
            last = exc
            time.sleep(3 * (attempt + 1))
        finally:
            time.sleep(max(0.0, throttle_s))
    raise RuntimeError(f"GET failed after {retries} attempts: {url}: {last}")


def security_key(cusip: Any, isin: Any) -> str:
    """CUSIP when N-PORT gives a real one, else 'ISIN:<isin>'.

    Foreign-domiciled issuers (Medtronic, Chubb, Aon, ...) are reported with
    CUSIP 000000000 and only an ISIN, so the ISIN is their identifier.
    """
    c = str(cusip or "").strip().upper()
    if len(c) == 9 and c != "000000000":
        return c
    i = str(isin or "").strip().upper()
    return f"ISIN:{i}" if len(i) == 12 else ""


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def record_status(dataset_id: str, **fields: Any) -> None:
    """Merge one dataset's last-collection receipt into public/status.json.

    Receipts for private datasets carry counts and dates only, never values.
    """
    STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
    status = json.loads(STATUS_PATH.read_text(encoding="utf-8")) if STATUS_PATH.exists() else {}
    status[dataset_id] = {"collected_at_utc": utc_now(), **fields}
    STATUS_PATH.write_text(json.dumps(status, indent=2, sort_keys=True) + "\n", encoding="utf-8")
