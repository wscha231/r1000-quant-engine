"""One-page monthly report (Korean, HTML; the workflow stores it in Drive as a private Google document).

The report is named after the month the target applies to: the decision made at the last close of December is
the January report. It holds target weights, not orders. The QQQ account is what everything is compared with; the share of
the money that follows the stocks chosen by reading comes from a private file of the owner (PAPER_CORE_V1.md). Run:
    python research/qqq_core/monthly_report.py --ledger <qqq100.jsonl> --out <dir> [--approved <shares.json> --lists <folder>] \
        [--chosen-stored] [--targets <earlier targets> --reports <names of the stored reports>] [--mix <qld_gold_trend.jsonl>] [--copy <duquesne.jsonl>] [--ai <ai_picks.jsonl>] [--active <active.jsonl>] \
        [--guard <guard.jsonl>] [--ladder <ladder.jsonl>] [--focus <focus.jsonl>] \
        [--chosen <chosen.jsonl>] [--stocks summary.json] [--stocks-run LAST_RUN.json] [--vault listing.txt]
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import date
from html import escape
from pathlib import Path

import pandas as pd

NAMES = {"main": "Main (20종목)", "concentrated": "Concentrated (8종목)", "conc_x80": "Concentrated 80% + 단기국채 20%"}
VAULT = {"estimates": ("이익 추정치", 9), "macro": ("거시·금리", 9), "prices": ("종목 가격 사본", 9),
         "sec_fails": ("SEC 결제 실패 파일", 48)}   # days a dataset may lag, as in data_system/vault.py
STOCKS_DAYS = 5
WAIT = pd.Timedelta("6h")        # after the last close of a month its new stock list may still come: the next run writes the report


def weight(x: float) -> str:
    return f"{x * 100:.4g}%"


def pct(x: float | None) -> str:
    return "-" if x is None else f"{x * 100:+.1f}%"


def table(head: list[str], rows: list[list[str]]) -> str:
    tr = lambda cells, tag: "<tr>" + "".join(f"<{tag}>{escape(str(c))}</{tag}>" for c in cells) + "</tr>"  # noqa: E731
    return '<table border="1" cellpadding="5">' + tr(head, "th") + "".join(tr(r, "td") for r in rows) + "</table>"


def file_day(name: str) -> date:
    m = re.search(r"(\d{4})(\d{2})(\d{2}|[ab])", name)
    y, mo, d = int(m[1]), int(m[2]), m[3]
    return date(y, mo, {"a": 15, "b": 28}.get(d) or int(d))


def data_state(listing: list[str] | None, stocks_run: dict | None, today: date) -> list[list[str]]:
    """[dataset, newest date, state] rows; anything but '정상' needs a look."""
    rows = []
    for k, (label, limit) in VAULT.items():
        days = [file_day(n) for n in listing or [] if n.startswith(k + "/") and re.search(r"\d{6}[ab\d]", n)]
        newest = max(days, default=None)
        rows.append([label, str(newest or "없음"),
                     "없음" if newest is None else "정상" if (today - newest).days <= limit else "오래됨"])
    ran = (stocks_run or {}).get("finished_utc", "")[:10]
    ok = (stocks_run or {}).get("status") in ("success", "nothing_new")
    fresh = bool(ran) and (today - date.fromisoformat(ran)).days <= STOCKS_DAYS
    return rows + [["종목 계좌 갱신", ran or "없음", "정상" if ok and fresh else "확인 필요"]]


def performance(lines: list[dict], name: str = "Paper 계좌") -> str:
    ends = [i for i, x in enumerate(lines) if x["decision"]]
    if len(lines) < 2 or len(ends) < 2:
        return "<p>Paper 계좌 기록이 아직 한 달이 되지 않았습니다.</p>"
    at, before = ends[-1], ends[-2]
    shown = {"equity": name, "spy_index": "SPY (배당 포함)", "qqq_index": "QQQ (배당 포함)"}
    f = pd.DataFrame({k: [x[k] for x in lines[: at + 1]] for k in shown if k in lines[0]})      # only one account follows SPY
    f /= f.iloc[0]
    dd = (f / f.cummax() - 1).min()
    rows = [["지난 한 달", *(pct(f[k].iloc[-1] / f[k].iloc[before] - 1) for k in f)],
            ["시작 이후", *(pct(f[k].iloc[-1] - 1) for k in f)], ["최대 낙폭", *(pct(dd[k]) for k in f)]]
    return (table(["", *(shown[k] for k in f)], rows)
            + f"<p>{lines[0]['session']}에 10만 달러로 시작했습니다. 비용은 사고팔 때마다 0.25%입니다.</p>")


def approved(path: Path | None, day: str) -> float:
    """The share of the money the owner gave the stocks chosen by reading, as of a day. The file is private: [{"from": day, "chosen": share}, ...]"""
    from paper_core import Blocked
    if path is None:
        return 0.0
    try:
        x = [(str(date.fromisoformat(r["from"])), float(r["chosen"])) for r in json.loads(path.read_text(encoding="utf-8"))]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise Blocked(f"the approved shares cannot be read: {type(exc).__name__}") from exc
    if not x or [d for d, _ in x] != sorted({d for d, _ in x}) or not all(0 <= v <= 1 for _, v in x):
        raise Blocked("the approved shares are not valid")
    return next((v for d, v in reversed(x) if d <= day), 0.0)


def with_stocks(rest: dict, share: float, lists: list[dict], day: str) -> tuple[dict, str]:
    """The target of a month-end and the day of its stock list: the newest list up to that day gets `share`, the present target the rest."""
    from paper_chosen import IDLE
    from paper_core import Blocked
    if not share:
        return dict(rest), ""
    used = [x for x in lists if x["signal"] <= day]
    if not used:
        raise Blocked("there is no stock list for the approved share")
    w = used[-1]["weights"]
    out = {t: share * v for t, v in w.items()} | {IDLE: round(share * (1 - sum(w.values())), 9)}      # an empty place is bills
    for t, v in rest.items():
        out[t] = out.get(t, 0.0) + (1 - share) * v
    return {t: v for t, v in out.items() if v > 0}, used[-1]["signal"]


def checked_lists(folder: Path | None, ledger: Path | None, stored: bool) -> list[dict]:
    """The stock lists, once the account that follows them is stored and confirms that no list it used was changed or removed."""
    import paper_chosen
    from paper_active import in_use
    from paper_core import Blocked, load
    if not stored:
        raise Blocked("the account that follows the stock lists was not stored in this run")
    used = load(ledger, paper_chosen.RULES) if ledger else []
    if not used or folder is None:
        raise Blocked("the stock lists cannot be checked: the account that follows them has no ledger")
    lists = paper_chosen.lists(folder)
    in_use(used, lists)
    return lists


def report_name(month: str) -> str:
    return f"월간보고서_{month}.html"


def told(folder: Path | None, month: str, reports: Path | None) -> dict | None:
    """The target that the report of a month gave the owner; None without a record of it.

    The record is stored just before its report, so it counts only when that report is among the stored ones.
    """
    from paper_core import Blocked
    path = folder / f"target_{month}.json" if folder else None
    given = reports.read_text(encoding="utf-8").splitlines() if reports and reports.exists() else []
    if path is None or not path.exists() or report_name(month) not in given:
        return None
    try:
        x = json.loads(path.read_text(encoding="utf-8"))
        target = {str(t): float(w) for t, w in x["target"].items()}
        good = x["month"] == month and min(target.values()) > 0 and abs(sum(target.values()) - 1) < 1e-6
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise Blocked(f"last month's target cannot be read: {type(exc).__name__}") from exc
    if not good:
        raise Blocked("last month's target is not valid")
    return target


def mixed(lines: list[dict], signal: str) -> str:
    """The account that holds QLD, gold and trend-following, against the owner's goal; empty before it opens."""
    from paper_mix import GOAL_NEAR, GOAL_TIMES, RULES, standing
    lines, head = [x for x in lines if x["session"] <= signal], "<h2>관찰만 하는 QLD·금·추세추종 계좌</h2>"
    if not lines:
        return ""
    if lines[-1]["session"] != signal:
        return head + "<p>월말 기록이 늦어 이번 보고서에서는 성과를 뺐습니다.</p>"
    last, s = lines[-1], standing(lines)
    if not last["holdings"]:
        return head + "<p>계좌를 열었습니다. 다음 거래일 종가에 담습니다.</p>"
    held = ", ".join(f"{t} {last['holdings'][t] / last['equity']:.0%}" for t in RULES["weights"])
    goal = f"우선 목표는 연 수익 SPY의 {GOAL_TIMES}배 이상, 최대 낙폭은 SPY보다 {GOAL_NEAR * 100:.0f}%p 넘게 깊지 않은 것입니다. "
    if "meets" not in s:
        goal += "시작하고 1년이 지나면 목표와 비교합니다."
    else:
        times = "SPY가 손실이라 배수로 재지 않고" if s["times_spy"] is None else f"연 수익은 SPY의 {s['times_spy']:.2f}배로"
        deep = s["deeper_than_spy"]
        goal += (f"{times} {'이뤘습니다' if s['meets']['return'] else '못 미쳤습니다'}. 최대 낙폭은 SPY보다 {abs(deep) * 100:.1f}%p "
                 f"{'깊어' if deep > 0 else '얕아'} {'이뤘습니다' if s['meets']['drawdown'] else '못 지켰습니다'}.")
    return head + performance([x | {"decision": x["month_end"]} for x in lines], "QLD·금·추세추종") + "".join(f"<p>{escape(p)}</p>" for p in (
        f"지금 비중은 {held}입니다. 분기마다 첫 거래일 종가에 50·25·25로 다시 맞춥니다.", goal, "관찰용이라 목표 비중에는 넣지 않았습니다."))


def watched(lines: list[dict], signal: str) -> str:
    """The account that copies Duquesne's filings, as of the same month-end as the report; empty before it opens."""
    made = [x["decision"] for x in lines if x["decision"]]
    if not made:
        return ""
    d, head = made[-1], "<h2>관찰만 하는 듀케인 따라 사기 계좌</h2>"
    if d["signal"] != signal:
        return head + "<p>월말 기록이 늦어 이번 보고서에서는 성과를 뺐습니다.</p>"
    top = ", ".join(f"{t} {w:.0%}" for t, w in sorted(d["weights"].items(), key=lambda x: -x[1])[:5])
    return head + performance(lines, "듀케인 따라 사기") + (
        f"<p>{d['period']} 기준 공시({d['filed']} 접수)의 {len(d['weights'])}종목을 따라 담습니다. 큰 순서로 {escape(top)}입니다. "
        "관찰용이라 목표 비중에는 넣지 않았습니다.</p>")


def picks(lines: list[dict], signal: str) -> str:
    """The account that holds the AI's picks, as of the same month-end as the report; empty before it opens."""
    from ai_picks import t_value
    from paper_ai import standing
    lines, head = [x for x in lines if x["session"] <= signal], "<h2>관찰만 하는 AI 종목 선별 계좌</h2>"
    if not lines:
        return ""
    corrs, state = standing(lines)
    if lines[-1]["session"] != signal and state != "fail":
        return head + "<p>월말 기록이 늦어 이번 보고서에서는 성과를 뺐습니다.</p>"
    trades = [x for x in lines if "scores" in x]
    if not trades:
        return head + "<p>계좌를 열었습니다. 다음 종가에 첫 종목을 담습니다.</p>"
    now, before = trades[-1], set(trades[-2]["holdings"]) if len(trades) > 1 else set()
    new, gone = sorted(set(now["holdings"]) - before), sorted(before - set(now["holdings"]))
    moved = f" 새로 담은 종목은 {', '.join(new) or '없고'}, 뺀 종목은 {', '.join(gone) or '없습니다'}." if before else ""
    graded = (f"채점은 {len(corrs)}번 했고, 점수 순위와 실제 수익 순위의 상관은 평균 {sum(corrs) / len(corrs):+.3f}입니다(0이면 실력 없음"
              + (f", t값 {t_value(corrs):.1f}" if len(corrs) > 1 else "") + ").") if corrs else "첫 채점은 다음 점수로 바꾸는 날에 합니다."
    readers = [x["scores"]["reader"] for x in trades]
    if readers[-1] != readers[-2:][0]:
        graded += f" 이번 점수부터 읽은 모델이 {readers[-2]}에서 {readers[-1]}로 바뀌었습니다."
    result = {"running": "판정은 24번째와 36번째 채점 뒤에 합니다.", "pass": "등록한 기준을 통과했습니다.", "watch": "36번째 채점에서 관찰로 판정했습니다.",
              "fail": f"등록한 기준에 미치지 못해 {lines[-1]['session']} 종가에 계좌를 멈췄습니다."}[state]
    return head + performance([x | {"decision": x["month_end"]} for x in lines], "AI 종목 선별") + "".join(f"<p>{escape(p)}</p>" for p in (
        f"{now['session']} 종가에 고른 {len(now['holdings'])}종목입니다: {', '.join(sorted(now['holdings']))}.{moved}",
        f"{graded} {result}", "관찰용이라 목표 비중에는 넣지 않았습니다."))


def active(lines: list[dict], signal: str) -> str:
    """The actively managed account, as of the same month-end as the report; empty before it opens."""
    from paper_active import split
    lines, head = [x for x in lines if x["session"] <= signal], "<h2>관찰만 하는 능동 운용 계좌</h2>"
    if not lines:
        return ""
    if lines[-1]["session"] != signal:
        return head + "<p>월말 기록이 늦어 이번 보고서에서는 성과를 뺐습니다.</p>"
    now, lists = lines[-1], [x for x in lines if "list" in x]
    if not lists:
        return head + "<p>계좌를 열었습니다. 다음 종가에 첫 매매를 합니다.</p>"
    share = lambda held: ", ".join(f"{t} {v / now['equity']:.0%}" for t, v in sorted(held.items(), key=lambda x: -x[1]))  # noqa: E731
    etfs, stocks = split(now["holdings"])
    return head + performance([x | {"decision": x["month_end"]} for x in lines], "능동 운용") + "".join(f"<p>{escape(p)}</p>" for p in (
        f"시작 이후 ETF 부분은 {pct(now['parts']['core'] - 1)}, 종목 부분은 {pct(now['parts']['stocks'] - 1)}, QQQ는 {pct(now['qqq_index'] - 1)}입니다.",
        f"지금 비중은 {share(etfs)}이고 종목은 {share(stocks)}, 현금은 {now['cash'] / now['equity']:.0%}입니다.",
        f"종목은 {lists[-1]['list']['signal']} 자료로 골라 {lists[-1]['session']} 종가에 담았습니다. "
        + ("위기 경보가 켜져 종목의 절반을 현금으로 두었습니다." if now["risk"] < 1 else "위기 경보는 꺼져 있습니다."),
        "관찰용이라 목표 비중에는 넣지 않았습니다."))


def guarded(lines: list[dict], signal: str) -> str:
    """The account that moves part of QQQ to bills and gold in a warning; empty before it opens."""
    from paper_guard import GUARD
    return by_state(lines, signal, GUARD, "위험 회피", {"normal": "평소", "warning": "경보", "early": "경보 중 반등"})


def laddered(lines: list[dict], signal: str) -> str:
    """The account that holds 125, 100, 75 or 50% of the market by its state; empty before it opens."""
    from paper_ladder import PLAN
    return by_state(lines, signal, PLAN, "비중 조절", {"up": "상승", "normal": "보통", "warning": "경고", "early": "경고 중 반등"})


def by_state(lines: list[dict], signal: str, plan, title: str, label: dict[str, str]) -> str:
    """An account of paper_guard.py's engine: its state, what it does next and its trades."""
    lines, head = [x for x in lines if x["session"] <= signal], f"<h2>관찰만 하는 {title} 계좌</h2>"
    if not lines:
        return ""
    now = lines[-1]
    if now["session"] != signal:
        return head + "<p>월말 기록이 늦어 이번 보고서에서는 성과를 뺐습니다.</p>"
    mix = lambda w: ", ".join(f"{t} {w[t]:.4g}%" for t in plan.needed if w.get(t))  # noqa: E731
    want = {t: v * 100 for t, v in plan.rules["weights"][now["state"]].items()}
    c, text = now["check"], []
    jobs = "1년 전 값은 없습니다" if c["jobless_year_ago"] is None else f"1년 전에는 {c['jobless_year_ago']:.1f}%였습니다"
    text.append(f"판정은 {label[now['state']]}입니다. QQQ는 10개월 평균보다 {pct(c['price'] / c['average_10'] - 1)}이고, "
                f"{c['jobless_month']} 실업률은 {c['jobless']:.1f}%입니다({jobs}).")
    if now["decision"]:
        text.append(f"다음 거래일 종가에 {mix(want)}로 {'바꿉니다' if now['decision']['from'] != now['state'] else '다시 맞춥니다'}.")
    else:
        text.append(f"다음 거래일에 사고팔 것은 없습니다. 지금 비중은 {mix({t: round(v / now['equity'] * 100, 1) for t, v in now['holdings'].items()})}입니다.")
    made = [[x["session"], "매수" if o["side"] == "buy" else "매도", o["ticker"], f"{o['shares']:.2f}", f"{o['price']:.2f}", f"{o['dollars']:,.0f}"]
            for x in lines for o in x.get("orders", [])]
    return (head + performance([x | {"decision": x["month_end"]} for x in lines], title) + "".join(f"<p>{escape(p)}</p>" for p in text)
            + (table(["체결일 종가", "구분", "종목", "주식 수", "가격(달러)", "금액(달러)"], made[-9:]) if made else "")
            + "<p>관찰용이라 목표 비중에는 넣지 않았습니다.</p>")


def focused(lines: list[dict], signal: str) -> str:
    return listed(lines, signal, "8종목 이하와 현금", "과거 시험에서 불합격한 규칙이라 기록만 봅니다.")


def chosen(lines: list[dict], signal: str, share: float = 0.0) -> str:
    why = "시험으로 검증한 규칙이 아니라 실적과 공시를 읽고 내린 판단"
    return listed(lines, signal, "읽고 고른 8종목", f"{why}입니다." if share else f"{why}이라 기록만 봅니다.", share)


def listed(lines: list[dict], signal: str, title: str, why: str, share: float = 0.0) -> str:
    """An account of at most eight stocks and bills, as of the same month-end as the report; empty before it opens."""
    from paper_focus import IDLE
    lines, head = [x for x in lines if x["session"] <= signal], f"<h2>{'목표를 따라가는' if share else '관찰만 하는'} {title} 계좌</h2>"
    if not lines:
        return ""
    if lines[-1]["session"] != signal:
        return head + "<p>월말 기록이 늦어 이번 보고서에서는 성과를 뺐습니다.</p>"
    now, used = lines[-1], [x for x in lines if "list" in x]
    if not used:
        return head + "<p>계좌를 열었습니다. 다음 종가에 첫 목록대로 삽니다.</p>"
    last, stocks = used[-1], sorted(((t, v / now["equity"]) for t, v in now["holdings"].items() if t != IDLE), key=lambda x: (-x[1], x[0]))
    held = ", ".join(f"{t} {w:.0%}" for t, w in stocks)
    return head + performance([x | {"decision": x["month_end"]} for x in lines], title) + "".join(f"<p>{escape(p)}</p>" for p in (
        f"{f'지금 비중은 {held}이고' if held else '지금 담은 종목은 없고'} 단기국채는 {now['holdings'][IDLE] / now['equity']:.0%}입니다.",
        f"{last['signal']} 종가로 만든 목록을 {last['session']} 종가에 반영했습니다. 산 종목은 {', '.join(last['bought']) or '없'}{'이' if last['bought'] else ''}고 "
        f"판 종목은 {', '.join(last['sold']) + '입니다' if last['sold'] else '없습니다'}.",
        f"{why} 판정은 2029년 12월 마지막 거래일 뒤에 한 번 합니다.",
        f"목표 비중의 {weight(share)}가 이 목록을 따릅니다." if share else "관찰용이라 목표 비중에는 넣지 않았습니다."))


def optional(show, path: Path | None, signal: str, title: str) -> str:
    """A watched account from its ledger. It is optional: a ledger that cannot be read must not stop the QQQ report."""
    if not path or not path.exists():
        return ""
    try:
        return show([json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()], signal)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        return f"<h2>관찰만 하는 {title} 계좌</h2><p>관찰 계좌의 기록을 읽지 못했습니다. QQQ 계좌와 목표 비중에는 영향이 없습니다.</p>"


def mixed_file(path: Path | None, signal: str) -> str:
    return optional(mixed, path, signal, "QLD·금·추세추종")


def watched_file(path: Path | None, signal: str) -> str:
    return optional(watched, path, signal, "듀케인 따라 사기")


def picks_file(path: Path | None, signal: str) -> str:
    return optional(picks, path, signal, "AI 종목 선별")


def active_file(path: Path | None, signal: str) -> str:
    return optional(active, path, signal, "능동 운용")


def guarded_file(path: Path | None, signal: str) -> str:
    return optional(guarded, path, signal, "위험 회피")


def laddered_file(path: Path | None, signal: str) -> str:
    return optional(laddered, path, signal, "비중 조절")


def focused_file(path: Path | None, signal: str) -> str:
    return optional(focused, path, signal, "8종목 이하와 현금")


def chosen_file(path: Path | None, signal: str, share: float = 0.0) -> str:
    return optional(lambda lines, day: chosen(lines, day, share), path, signal, "읽고 고른 8종목")


def build(month: str, target: dict, previous: dict, lines: list[dict], signal: str, stocks: list[dict] | None,
          state: list[list[str]], decide: list[str] = (), copy: str = "", share: float = 0.0, listed_on: str = "", real: str = "") -> str:
    names = sorted(set(target) | set(previous), key=lambda t: (-target.get(t, 0), t))
    rows = [[t, weight(previous.get(t, 0)), weight(target.get(t, 0)),
             "그대로" if target.get(t, 0) == previous.get(t, 0) else
             "늘리기" if target.get(t, 0) > previous.get(t, 0) else "줄이기"] for t in names]
    changed = [r[0] for r in rows if r[3] != "그대로"]
    goal = ", ".join(f"{t} {weight(target[t])}" for t in names if target.get(t))
    about = "" if not share else (
        f"<p>돈의 {weight(share)}는 읽고 고른 종목이고, {escape(listed_on)} 종가로 만든 목록입니다. 시험을 통과한 규칙이 아니라 소유자가 정한 비중입니다. "
        f"이미 담은 종목은 목표에서 {weight(share * 0.05)}p 넘게 벗어났을 때만 맞춥니다." + (" BIL은 만기가 짧은 미국 국채 펀드입니다." if target.get("BIL") else "") + "</p>")
    todo = [*decide, *(f"자료 확인: {r[0]} ({r[2]}, 마지막 {r[1]})" for r in state if r[2] != "정상")]
    y, m = month.split("-")
    seen = "" if not stocks else (
        "<h2>관찰만 하는 종목 계좌</h2>" + table(["계좌", "시작", "수익률", "같은 기간 SPY", "최대 낙폭"], [
            [NAMES.get(s["account"], s["account"]), s["genesis_signal_session"], pct(s.get("return_since_start")),
             pct(s.get("spy_return_since_start")), pct(s.get("max_drawdown"))] for s in stocks])
        + "<p>규칙을 검증 중인 계좌라 목표 비중에는 넣지 않았습니다.</p>")
    return "".join([
        '<html><head><meta charset="utf-8"></head><body>',
        f"<h1>월간 보고서: {y}년 {int(m)}월</h1>",
        f"<p><b>목표는 {escape(goal)}입니다. "
        + (f"바꿀 종목은 {escape(', '.join(changed))}입니다." if changed else "이번 달에 바꿀 종목은 없습니다.") + "</b></p>",
        f"<p>{escape(signal)} 종가까지의 자료로 정했습니다. 주문은 직접 하시면 됩니다.</p>",
        "<h2>목표 비중</h2>", table(["종목", "지난달", "이번 달", "할 일"], rows), about, real,
        "<h2>비교용 QQQ 100% 계좌</h2>" if share else "<h2>성과</h2>", performance(lines), copy, seen,
        "<h2>자료 상태</h2>", table(["자료", "마지막 날짜", "상태"], state),
        "<h2>결정할 일</h2>", "<ul>" + "".join(f"<li>{escape(t)}</li>" for t in todo) + "</ul>" if todo else "<p>없습니다.</p>",
        "</body></html>"])


def month_after(day: str) -> str:
    return str(pd.Period(day, freq="M") + 1)


def latest(lines: list[dict]) -> tuple[str, dict, dict, str] | None:
    """(month, target, previous target, signal day) of the newest month-end decision; None before the first one.

    The first decision opens the account; it counts only if the account was opened on a month-end.
    """
    made = [x["decision"] for x in lines if x["decision"]]
    if not made or (len(made) < 2 and not lines[0].get("month_end")):
        return None
    return month_after(made[-1]["signal"]), made[-1]["target"], made[-2]["target"] if len(made) > 1 else {}, made[-1]["signal"]


def main(argv: list[str] | None = None, now: pd.Timestamp | None = None) -> int:
    from paper_core import Blocked
    try:
        return run(argv, now if now is not None else pd.Timestamp.now(tz="UTC"))
    except Blocked as exc:                       # a target that is not certain is not written down
        print(f"::error::[report] BLOCKED {exc}")
        return 2


def run(argv: list[str] | None, now: pd.Timestamp) -> int:
    import paper_core
    import scoreboard
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ledger", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--mix", type=Path)
    ap.add_argument("--copy", type=Path)
    ap.add_argument("--ai", type=Path)
    ap.add_argument("--active", type=Path)
    ap.add_argument("--guard", type=Path)
    ap.add_argument("--ladder", type=Path)
    ap.add_argument("--focus", type=Path)
    ap.add_argument("--chosen", type=Path)
    ap.add_argument("--chosen-stored", action="store_true", help="the ledger of the chosen stocks reached Drive in this run")
    ap.add_argument("--stocks", type=Path)
    ap.add_argument("--stocks-run", type=Path)
    ap.add_argument("--vault", type=Path)
    ap.add_argument("--approved", type=Path)
    ap.add_argument("--lists", type=Path)
    ap.add_argument("--targets", type=Path)
    ap.add_argument("--reports", type=Path)
    a = ap.parse_args(argv)
    read = lambda p: json.loads(p.read_text(encoding="utf-8")) if p and p.exists() else None  # noqa: E731
    lines = paper_core.load(a.ledger)
    new = latest(lines)
    if new is None:
        print("[report] no month-end decision yet")
        return 0
    month, target, previous, signal = new
    share, listed_on, unsure = approved(a.approved, signal), "", False
    if a.approved:
        last = max((x for x in lines if x["decision"] and x["decision"]["signal"] < signal), key=lambda x: x["session"], default=None)
        before = last["decision"]["signal"] if last else ""
        said = told(a.targets, month_after(before), a.reports) if last and last["month_end"] else None
        old = 0.0 if said else approved(a.approved, before)
        lists = checked_lists(a.lists, a.chosen, a.chosen_stored) if share or old else []
        target, listed_on = with_stocks(target, share, lists, signal)
        previous, unsure = said or with_stocks(previous, old, lists, before)[0], bool(last and last["month_end"] and not said)
        if share and listed_on < signal and now < paper_core.CALENDAR(signal, signal).iloc[0] + WAIT:
            print("[report] waiting for this month's stock list")
            return 0
    listing = a.vault.read_text(encoding="utf-8").splitlines() if a.vault and a.vault.exists() else None
    state = data_state(listing, read(a.stocks_run), now.date())
    a.out.mkdir(parents=True, exist_ok=True)
    board, asked = scoreboard.section({"active": a.active, "focus": a.focus, "chosen": a.chosen, "copy": a.copy, "ai": a.ai, "mix": a.mix, "guard": a.guard,
                                      "ladder": a.ladder}, signal)
    if share and listed_on[:7] != signal[:7]:
        asked = [*asked, f"이번 달 종목 목록이 아직 없어 {listed_on} 목록을 그대로 썼습니다. 새 목록을 확인해 주세요."]
    if unsure:
        asked = [*asked, "지난달 보고서의 목표 기록이 없어 지금 있는 파일로 다시 계산한 값과 비교했습니다. 지난달 보고서와 맞는지 확인해 주세요."]
    mine = chosen_file(a.chosen, signal, share)
    (a.out / f"target_{month}.json").write_text(json.dumps({"month": month, "signal": signal, "target": target}, sort_keys=True), encoding="utf-8")
    (a.out / report_name(month)).write_text(
        build(month, target, previous, lines, signal, read(a.stocks), state, asked, share=share, listed_on=listed_on, real=mine if share else "",
              copy=board + laddered_file(a.ladder, signal) + guarded_file(a.guard, signal) + mixed_file(a.mix, signal) + active_file(a.active, signal)
              + focused_file(a.focus, signal) + ("" if share else mine) + watched_file(a.copy, signal) + picks_file(a.ai, signal)),
        encoding="utf-8")
    print(f"[report] {month} written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
