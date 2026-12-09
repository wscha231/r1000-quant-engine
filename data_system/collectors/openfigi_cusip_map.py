"""Security (CUSIP, or ISIN for foreign issuers) -> candidate ticker via OpenFIGI (free, no key needed at low volume).

Writes public/identifiers/openfigi_cusip_raw.json (cache, append-only) and
public/identifiers/cusip_candidates.csv. A candidate is only a guess: the
verified mapping comes from verify_identifiers.py, which checks the ticker's
price against the price implied by the N-PORT holding (value / shares).

Delisted issuers often lose their U.S. listing in OpenFIGI and only keep
foreign listings such as ABMDEUR; the U.S. root (ABMD) is recovered by
stripping the currency suffix and must then pass the price check.

Run:  python data_system/collectors/openfigi_cusip_map.py
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import PUBLIC, record_status, security_key  # noqa: E402

HOLDINGS = PUBLIC / "iwb_membership" / "iwb_nport_holdings.csv.gz"
RAW = PUBLIC / "identifiers" / "openfigi_cusip_raw.json"
OUT = PUBLIC / "identifiers" / "cusip_candidates.csv"
CURRENCIES = ("USD", "EUR", "GBP", "GBX", "CHF", "CAD", "MXN", "BRL", "JPY", "AUD", "SEK",
              "NOK", "DKK", "PLN", "CZK", "HUF", "ZAR", "SGD", "HKD", "ILS", "CLP", "ARS")


def yahoo_symbol(t: str) -> str:
    return t.replace("/", "-").replace(" ", "-").replace("*", "").strip("-")


def us_root(t: str) -> str:
    for c in CURRENCIES:
        if t.endswith(c) and len(t) > len(c):
            t = t[: -len(c)]
            break
    return re.sub(r"(?<=[A-Z])\d$", "", t)  # AL1 -> AL


def fetch(cusips: list[str], cache: dict) -> dict:
    headers = {"Content-Type": "application/json"}
    if os.environ.get("OPENFIGI_API_KEY"):
        headers["X-OPENFIGI-APIKEY"] = os.environ["OPENFIGI_API_KEY"]
    todo = [c for c in cusips if c not in cache]
    for i in range(0, len(todo), 10):
        batch = todo[i:i + 10]
        for _ in range(6):
            jobs = [{"idType": "ID_ISIN", "idValue": c[5:]} if c.startswith("ISIN:")
                    else {"idType": "ID_CUSIP", "idValue": c} for c in batch]
            r = requests.post("https://api.openfigi.com/v3/mapping", headers=headers, timeout=60, json=jobs)
            if r.status_code == 429:
                time.sleep(20)
                continue
            r.raise_for_status()
            break
        for c, res in zip(batch, r.json()):
            rows = res.get("data") or []
            us = [x for x in rows if x.get("exchCode") == "US"] or rows
            cache[c] = ([{k: x.get(k) for k in ("ticker", "name", "exchCode", "securityType", "compositeFIGI")}
                         for x in us[:3]] if us else {"error": res.get("error") or res.get("warning", "no_match")})
        RAW.write_text(json.dumps(cache, indent=0, sort_keys=True), encoding="utf-8")
        time.sleep(2.6)  # anonymous limit: 25 requests per minute
    return cache


def candidates(cache: dict) -> pd.DataFrame:
    rows = []
    for c, v in sorted(cache.items()):
        if not isinstance(v, list) or not v:
            rows.append({"security_key": c, "source": "unmapped", "candidates": "", "figi_name": "",
                         "security_type": "", "composite_figi": ""})
            continue
        us = [yahoo_symbol(x["ticker"]) for x in v if x.get("exchCode") == "US" and x.get("ticker")]
        if us:
            src, cands = "figi_us", us
        else:
            src, cands = "figi_foreign_root", [yahoo_symbol(us_root(x["ticker"])) for x in v if x.get("ticker")]
        rows.append({"security_key": c, "source": src, "candidates": "|".join(dict.fromkeys(cands)),
                     "figi_name": v[0].get("name") or "", "security_type": v[0].get("securityType") or "",
                     "composite_figi": v[0].get("compositeFIGI") or ""})
    return pd.DataFrame(rows)


def main() -> int:
    df = pd.read_csv(HOLDINGS, dtype=str)
    eq = df[df["asset_cat"] == "EC"]
    cusips = sorted({k for k in map(security_key, eq["cusip"], eq["isin"]) if k})
    RAW.parent.mkdir(parents=True, exist_ok=True)
    cache = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
    cache = fetch(cusips, cache)
    out = candidates({c: cache[c] for c in cusips})
    out.to_csv(OUT, index=False)
    counts = out["source"].value_counts().to_dict()
    record_status("openfigi_cusip_candidates", securities=len(out), by_source=counts)
    print(counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
