"""Run the data_system collectors in dependency order.

    python data_system/collectors/refresh_all.py            # everything
    python data_system/collectors/refresh_all.py --public   # public sources only (no Yahoo)

Steps: SEC IWB membership -> OpenFIGI candidates -> FRED macro ->
Yahoo prices (private) -> price-verified ticker map -> SEC SIC sectors. Each step records its
receipt in public/status.json; a failed step is reported, and later steps
still run on the last good inputs.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PUBLIC_STEPS = ["sec_iwb_membership.py", "openfigi_cusip_map.py", "fred_macro.py"]
PRIVATE_STEPS = ["yahoo_prices.py", "verify_identifiers.py", "sec_company_profile.py"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--public", action="store_true", help="skip licensed (private) sources")
    args = ap.parse_args()
    steps = PUBLIC_STEPS + ([] if args.public else PRIVATE_STEPS)
    failed = []
    for step in steps:
        print(f"== {step}", flush=True)
        if subprocess.run([sys.executable, str(HERE / step)]).returncode != 0:
            failed.append(step)
    print("failed:", failed or "none")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
