"""Reviewed clean_v2 entitlements. The private inputs are restored with the ledger.

Only reviewed SHA-256 pins in this module can activate a private JSON document.
Keys name the effective NYSE session and the parent, values pin the complete
terms and both identities. Never commit the private document or market values.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
import math
import re

import pandas as pd


class Blocked(RuntimeError):
    """An account cannot advance safely."""


# Populate only by separate reviewed change. One document per parent/session.
PINS: dict[tuple[str, str], str] = {}


@dataclass(frozen=True)
class Terms:
    kind: str
    child: str
    ratio: Fraction
    cash: Fraction
    lieu: Fraction | None
    digest: str
    parent_key: str
    child_key: str


def _number(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,12})?", value):
        raise Blocked("invalid USD amount")
    return Fraction(value)


def _identity(history, t, key, day):
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,15}", t) or not key.strip():
        raise Blocked("invalid action identity")
    rows = history.loc[(history.ticker == t) & (history.avail <= day)]
    if len(rows) and set(rows.security_key) != {key}:
        raise Blocked("conflicting action security key")
    # A newly distributed child need not have been an IWB member. Its
    # security key and quote symbol must still be bound by the reviewed pin.
    return len(rows) > 0


def read_terms(root, history, calendar, through):
    out = {}
    for (day, parent), digest in PINS.items():
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            raise Blocked("invalid effective session")
        d = pd.Timestamp(day)
        if d > through:
            continue
        try:
            if not re.fullmatch("[a-f0-9]{64}", digest):
                raise Blocked("invalid action pin")
            raw = (root / "actions" / (digest + ".json")).read_bytes()
            if hashlib.sha256(raw).hexdigest() != digest:
                raise Blocked("private action hash mismatch")
            r = json.loads(raw)
            if (r["schema"] != "clean_v2_action_v1" or r["session"] != day
                    or r["parent"] != parent or r["currency"] != "USD"
                    or r["evidence_status"] != "verified" or r["review_status"] != "approved"
                    or not re.fullmatch("[a-f0-9]{64}", r["source_sha256"])
                    or not isinstance(r["child"], str) or not isinstance(r["child_key"], str)):
                raise Blocked("unapproved action terms")
            public, received, approved = (pd.Timestamp(r[k]) for k in
                                          ("available_utc", "received_utc", "approved_utc"))
            if not public <= received <= approved <= calendar(d, d).loc[d]:
                raise Blocked("action timing unavailable at close")
            if not _identity(history, parent, r["parent_key"], d):
                raise Blocked("unbound action parent")
            kind, child = r["kind"], r["child"]
            a, b = r["numerator"], r["denominator"]
            if not (type(a) is int and type(b) is int and 0 <= a <= 10**9 and 1 <= b <= 10**9):
                raise Blocked("invalid action ratio")
            cash = _number(r["usd_per_old_share"])
            lieu = None if r["usd_per_fractional_share"] is None else _number(r["usd_per_fractional_share"])
            if lieu == 0:
                raise Blocked("missing fractional consideration")
            if kind == "cash_merger":
                if a or not cash or child or r["child_key"] or lieu is not None:
                    raise Blocked("invalid cash merger")
            elif kind == "split":
                if not a or a == b or cash or child or r["child_key"]:
                    raise Blocked("invalid split")
            elif kind in ("spin_off", "stock_merger"):
                if not a or child == parent or r["child_key"] == r["parent_key"]:
                    raise Blocked("invalid stock distribution")
                _identity(history, child, r["child_key"], d)
            else:
                raise Blocked("unsupported corporate action")
            out[d, parent] = Terms(kind, child, Fraction(a, b), cash, lieu, digest,
                                   r["parent_key"], r["child_key"])
        except (OSError, TypeError, KeyError, AttributeError, ValueError, OverflowError) as exc:
            raise Blocked("missing or invalid private action evidence") from exc
    return out


def yahoo_events(path):
    """Use actual action fields, never interpret a total-return factor as cash."""
    try:
        f = pd.read_parquet(path)
        fields = ["Stock Splits", "Dividends"]
        if not f.index.is_unique or not f.index.is_monotonic_increasing:
            raise Blocked("ambiguous action dates")
        return f[fields + [k for k in ("Capital Gains", "Spin Offs") if k in f]]
    except (KeyError, ValueError, OSError) as exc:
        raise Blocked("action fields unavailable") from exc


def entitlement(n, ratio, lieu):
    units = n * ratio
    whole = int(units)
    fraction = units - whole
    if fraction and lieu is None:
        raise Blocked("fractional entitlement requires reviewed cash in lieu")
    return whole, float(fraction * (lieu or 0))


def distribution(mk, t, prev, d, terms):
    """Reconcile a split and cash distribution with the as-traded share basis."""
    row = mk.action_row(t, d)
    if not all(math.isfinite(v) and v >= 0 for v in row.values()):
        raise Blocked("invalid action fields")
    split, div = row["Stock Splits"], row["Dividends"]
    if row.get("Capital Gains") or row.get("Spin Offs") and not (terms and terms.kind == "spin_off"):
        raise Blocked("unreviewed distribution")
    s0, s1 = mk.val(mk.S, t, prev), mk.val(mk.S, t, d)
    if not (0 < s0 < math.inf and 0 < s1 < math.inf):
        raise Blocked("missing split basis")
    if not math.isclose(s0 / s1, split or 1., rel_tol=1e-7):
        raise Blocked("split evidence disagrees with price basis")
    if terms and terms.kind == "split":
        if not math.isclose(split, float(terms.ratio), rel_tol=1e-7):
            raise Blocked("reviewed split disagrees with provider")
        ratio = terms.ratio
    else:
        ratio = Fraction(str(split or 1.)).limit_denominator(10000)
        if not math.isclose(float(ratio), split or 1., rel_tol=1e-8):
            raise Blocked("ambiguous split ratio")
    if terms and terms.kind == "spin_off":
        if split or div:
            raise Blocked("concurrent action requires reconciliation")
        return ratio, 0.
    f0, f1 = mk.val(mk.F, t, prev), mk.val(mk.F, t, d)
    prior = mk.val(mk.Cf, t, prev)
    if not all(0 < v < math.inf for v in (f0, f1, prior)):
        raise Blocked("missing distribution basis")
    if not math.isclose(f0 / f1, 1 - div / prior, rel_tol=2e-5, abs_tol=2e-6):
        raise Blocked("unexplained distribution adjustment")
    return ratio, div * s1


def apply_actions(acc, mk, prev, d):
    """Settle opening lots once. Incoming shares never earn today's distribution."""
    st = acc.state
    opening = dict(st["shares"])
    incoming, economic_returns = {}, {}
    bindings = dict(st.get("action_bindings", {}))
    reviewed = {a.digest: a for a in mk.terms.values()}
    for t, binding in bindings.items():
        event = reviewed.get(binding["digest"])
        if not event or t not in opening:
            raise Blocked("missing prior action evidence")
        is_child = t == event.child
        expected = event.child_key if is_child else event.parent_key
        if expected != binding["key"]:
            raise Blocked("action identity drift")
        _identity(mk.h, t, expected, d)

    def bind(symbol, key, event):
        if symbol in bindings and bindings[symbol]["key"] != key:
            raise Blocked("conflicting incoming security")
        bindings[symbol] = {"key": key, "digest": event.digest}
    for (day, t), action in mk.terms.items():
        if day <= d and action.kind.endswith("_merger"):
            if day < d and t in opening:
                raise Blocked("past merger requires ledger reconciliation")
            if t in st["picks_w"]:
                if day < d:
                    raise Blocked("terminal symbol was selected again")
                st["picks_w"].pop(t)
            if t in opening:
                st["trackers"].pop(t, None)
                st["no_quote"].pop(t, None)
    for t, n in sorted(opening.items()):
        action = mk.terms.get((d, t))
        kind = action.kind if action else ""
        if action:
            bind(t, action.parent_key, action)
        if kind in ("stock_merger", "cash_merger", "spin_off"):
            if kind != "spin_off":
                if (math.isfinite(mk.val(mk.P, t, d))
                        or any(mk.action_row(t, d, missing_ok=True).values())):
                    raise Blocked("merger conflicts with a trading parent")
                del st["shares"][t]
            else:
                distribution(mk, t, prev, d, action)
            amount = float(action.cash * n)
            if action.child:
                child = action.child
                if ((d, child) in mk.terms or any(mk.action_row(child, d).values())):
                    raise Blocked("same-session chained actions require review")
                px = mk.val(mk.P, child, d)
                if not (0 < px < math.inf and 0 < mk.val(mk.A, child, d) < math.inf):
                    raise Blocked("missing child close")
                bind(child, action.child_key, action)
                units, lieu = entitlement(n, action.ratio, action.lieu)
                incoming[child] = incoming.get(child, 0) + units
                amount += lieu
                if kind == "spin_off":
                    parent = mk.val(mk.P, t, d)
                    old = mk.val(mk.P, t, prev)
                    if not all(0 < v < math.inf for v in (old, parent, mk.val(mk.A, t, d))):
                        raise Blocked("missing spin-off price basis")
                    economic_returns[t] = (parent * n + px * units + amount) / (old * n)
            st["cash"] += amount
            acc.event(d, kind, t, f"opening={n} child={action.child} sha256={action.digest}")
            continue
        if mk.val(mk.P, t, d) <= 0:
            raise Blocked("invalid held close")
        if not math.isfinite(mk.val(mk.P, t, d)):
            if action or any(mk.action_row(t, d, missing_ok=True).values()):
                raise Blocked("missing corporate action close")
            continue
        if not 0 < mk.val(mk.A, t, d) < math.inf:
            raise Blocked("missing adjusted holding close")
        ratio, dps = distribution(mk, t, prev, d, action)
        if ratio != 1:
            whole, amount = entitlement(n, ratio, action.lieu if action else None)
            st["cash"] += amount
            st["shares"][t] = whole
            acc.event(d, "split", t, f"ratio={ratio} shares={n}->{whole}")
            if not whole:
                st["shares"].pop(t)
                st["trackers"].pop(t, None)
        if dps:
            st["cash"] += float(n * ratio) * dps
            acc.event(d, "dividend", t, f"opening={n}")
    for t, n in sorted(incoming.items()):
        if n:
            st["shares"][t] = st["shares"].get(t, 0) + n
            st["trackers"].setdefault(t, {"level": 1., "peak": 1., "since": str(d.date())})
    if bindings:
        st["action_bindings"] = {t: v for t, v in bindings.items() if t in st["shares"]}
    return economic_returns
