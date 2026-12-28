"""Every watched account beside QQQ in one table, and the share of real money the registered rule would propose. Rules: prereg/SYSTEM_V1.md.

Nothing here places an order or changes a target: a proposal is shown in the monthly report and the owner decides.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

MONTHS, EDGE, ENTER, MORE, LEAVE = 36, 0.01, 1.0, 1.65, 0.0      # months on record; yearly lead over QQQ; t values
SMALL, LARGE, ALL = 0.10, 0.20, 0.30                             # shares of the money; ALL is the most for stock accounts together
STOCKS = {"active": "능동 운용", "focus": "8종목 이하와 현금", "chosen": "읽고 고른 8종목", "copy": "듀케인 따라 사기", "ai": "AI 종목 선별"}
CORE = {"mix": "QLD·금·추세추종", "guard": "위험 회피", "ladder": "비중 조절"}      # other ways to hold the core: compared, never promoted by this rule
# Changed only with the owner's approval, like paper_core.TARGET: the shares of the money stock accounts really have. A proposal is not an approval.
APPROVED: dict[str, float] = {}
# An account with its own registered verdict gets nothing before it: True once the verdict of PAPER_FOCUS_V1.md or PAPER_CHOSEN_V1.md is a pass.
PASSED = {"focus": False, "chosen": False}


def record(x: np.ndarray) -> dict:
    """Months on record, yearly lead over QQQ and its t value, from monthly returns less QQQ's."""
    n, sd = len(x), float(np.std(x, ddof=1)) if len(x) > 1 else 0.0
    return {"months": n, "per_year": float(np.mean(x) * 12) if n else 0.0, "t": float(np.mean(x) / sd * n ** 0.5) if sd > 1e-9 else 0.0}


def share(x: np.ndarray, before: float) -> float:
    r = record(x)
    if r["months"] < MONTHS:
        return 0.0
    if r["per_year"] >= EDGE and r["t"] >= ENTER:
        return LARGE if r["t"] >= MORE else SMALL
    return SMALL if before > 0 and r["t"] >= LEAVE else 0.0


def shares(history: dict[str, np.ndarray], before: dict[str, float]) -> dict[str, float]:
    """The shares for the coming year, decided after December. Above ALL together, every share is cut alike."""
    s = {k: share(x, before.get(k, 0.0)) for k, x in history.items()}
    total = sum(s.values())
    return {k: v * min(1.0, ALL / total) if total else 0.0 for k, v in s.items()}


# ---- the ledgers
def month_ends(lines: list[dict], signal: str) -> pd.DataFrame:
    """Value of the account and of QQQ at the last session of every month up to `signal`, itself a month-end."""
    seen = [x for x in lines if x["session"] <= signal]
    f = pd.DataFrame([[x["equity"], x["qqq_index"]] for x in seen], pd.DatetimeIndex([x["session"] for x in seen]).to_period("M"),
                     columns=["account", "qqq"], dtype=float)
    f = f.groupby(level=0).last()
    if len(f) > 1 and (f.index[-1] - f.index[0]).n != len(f) - 1:
        raise ValueError("a month-end is missing")
    return f


def lead(f: pd.DataFrame) -> pd.Series:
    r = f.pct_change(fill_method=None).dropna()
    return r["account"] - r["qqq"]


def rows(ledgers: dict[str, list[dict]], signal: str) -> tuple[list[list[str]], dict[str, float], list[str]]:
    """The table of the report, December's shares by the rule, and the accounts that meet it but still lack their own verdict."""
    leads, out, passed = {}, [], {}
    for k, name in {**STOCKS, **CORE}.items():
        lines = [x for x in ledgers.get(k) or [] if x["session"] <= signal]
        if not lines:
            continue
        f = month_ends(lines, signal)
        if lines[-1]["session"] != signal:
            out.append([name, "멈춤" if k == "ai" and verdict(lines) == "fail" else "기록이 늦음", "-", "-", "-", "-"])
            continue
        if k in STOCKS:
            leads[k], passed[k] = lead(f).to_numpy(), verdict(lines) == "pass" if k == "ai" else PASSED.get(k, True)
        r, d = record(lead(f).to_numpy()), pd.DataFrame([[x["equity"], x["qqq_index"]] for x in lines], dtype=float)
        gone, deep = d.iloc[-1] / d.iloc[0] - 1, (d / d.cummax() - 1).min()
        out.append([name, f"{r['months']}개월", f"{(gone[0] - gone[1]) * 100:+.1f}%p", f"{r['per_year'] * 100:+.1f}%p" if r["months"] >= 12 else "-",
                    f"{r['t']:.1f}" if r["months"] >= 12 else "-", f"{deep[0]:.0%} / {deep[1]:.0%}"])
    if pd.Period(signal, "M").month != 12:                              # the only month in which the rule decides
        return out, {}, []
    s = shares({k: x for k, x in leads.items() if passed[k]}, APPROVED)      # an account that may get nothing takes no room under ALL
    return out, {k: s.get(k, 0.0) for k in leads}, [k for k, x in leads.items() if not passed[k] and share(x, 0.0)]


def verdict(lines: list[dict]) -> str:
    from paper_ai import standing
    return standing(lines)[1]


def section(files: dict[str, Path | None], signal: str) -> tuple[str, list[str]]:
    """The report's table and the decisions it asks for. A ledger that cannot be read leaves only its own row out."""
    from monthly_report import table
    ledgers, bad = {}, []
    for k, p in files.items():
        if p and p.exists():
            try:
                x = [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines()]
                rows({k: x}, signal)
                ledgers[k] = x
            except (ValueError, KeyError, TypeError, IndexError, AttributeError):
                bad.append({**STOCKS, **CORE}[k])
    out, s, waiting = rows(ledgers, signal)
    if not out and not bad:
        return "", []
    asked = [f"{STOCKS[k]} 계좌가 승격 기준을 넘었습니다. 돈의 {v:.0%}를 QQQ에서 옮길지 정해 주세요." if not APPROVED.get(k) else
             f"{STOCKS[k]} 계좌에 지금 {APPROVED[k]:.0%}인 비중을 {v:.0%}로 바꿀지 정해 주세요." for k, v in s.items() if abs(v - APPROVED.get(k, 0.0)) > 1e-9]
    text = (f"실제 비중을 받으려면 {MONTHS}개월 이상 기록하고 QQQ보다 연 {EDGE:.0%}p 이상 앞서며 확실한 정도(t값)가 {ENTER:.1f} 이상이어야 합니다. "
            f"해마다 12월 말에 봅니다. " + ("이번에 정할 것이 있습니다." if asked else "이번에 바꿀 것은 없습니다."))
    if waiting:
        text += f" 수익 기준은 넘었지만 등록한 판정이 남아 제안하지 않는 계좌: {', '.join(STOCKS[k] for k in waiting)}."
    return ("<h2>관찰 계좌 한눈에 보기</h2>" + table(["계좌", "기록", "시작 이후 QQQ와 차이", "한 해 평균 차이", "t값", "최대 낙폭 (계좌 / QQQ)"], out)
            + f"<p>{text}</p>" + (f"<p>기록을 읽지 못한 계좌: {', '.join(bad)}</p>" if bad else "")), asked
