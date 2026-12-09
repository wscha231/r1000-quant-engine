#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from mission_contract import mission_identity
from r1000_config import PORTFOLIO_MISSION_TARGETS
from run_local import parse_args, print_verdict
from tools.run_portfolio_system_guard import portfolio_status


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(path, index=False)


def main() -> int:
    args = parse_args()
    assert args.gate_mode == "broker"

    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        out = base / "outputs"
        write_json(out / "backtest_metrics.json", {"cagr": 0.99, "max_dd": -0.01, "sharpe": 9.0})
        write_csv(out / "scored_latest.csv", [{"ticker": "AAA", "portfolio_sleeve_label": "core_compounder"}])
        write_json(
            out / "weights_latest.json",
            {
                "sleeve_target_weights": {"core_compounder": 1.0},
                "sleeve_actual_weights": {"core_compounder": 1.0},
                "sleeve_selected_counts": {"early_scout": 4},
            },
        )
        write_csv(out / "portfolio_latest.csv", [{"ticker": "AAA", "weight": 1.0}])

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = print_verdict(base, gate_mode="broker")
        text = buffer.getvalue()
        # As of 20fcb818: when broker evidence is missing the verdict
        # returns 0 with a DEFERRED banner so the workflow's pre-sidecar
        # Verdict step (which intentionally runs before broker_replay is
        # written) does not misclassify a healthy pipeline as failed_runs.
        # The sidecar-produced verdict.log written after broker_replay
        # exists remains authoritative for SHIP/DO_NOT_USE decisions.
        assert code == 0
        assert "DEFERRED" in text
        assert "PENDING" in text
        assert "the official sidecar verdict is the source of truth" in text

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            target_code = print_verdict(base, gate_mode="target")
        target_text = buffer.getvalue()
        assert target_code == 0
        assert "DEPRECATED TARGET-WEIGHT RESEARCH VERDICT" in target_text
        assert "Production SHIP still requires --gate-mode broker" in target_text

    legacy_status = portfolio_status(
        "main",
        {"_metric_source": "legacy_weight_backtest", "valid_for_production": False, "cagr": 0.99, "max_dd": -0.01},
        0.30,
        -0.25,
    )
    assert legacy_status["official_source_pass"] is False
    assert legacy_status["target_pass"] is False

    broker_metrics = {
        "_metric_source": "broker_ledger_next_close",
        "metric_mode": "broker_ledger_next_close",
        "status": "completed",
        "valid_for_production": True,
        "cagr": 0.36,
        "max_dd": -0.24,
    }
    unbound_status = portfolio_status("main", broker_metrics, 0.30, -0.25)
    assert unbound_status["official_source_pass"] is False
    assert unbound_status["target_pass"] is False

    bound_metrics = {**broker_metrics, **mission_identity(PORTFOLIO_MISSION_TARGETS)}
    broker_status = portfolio_status("main", bound_metrics, 0.30, -0.25)
    assert broker_status["official_source_pass"] is True
    assert broker_status["target_pass"] is True

    print("broker_gate_contract_smoke: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
