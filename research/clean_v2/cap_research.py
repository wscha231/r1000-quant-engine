"""Research sensitivity only. Never produces an A5 proposal or a trading target."""
from math import isfinite
import numpy as np
from research.a3_candidate_packet_v1 import _validate_validated_er
from research.a2_research_intake_v1 import stamp, need, digest, canonical


def number(x, low=0, high=1):
    need(type(x) in (float, int) and isfinite(x) and low <= x <= high, "INVALID_OPERAND")
    return x


def _allocate(scores, limits, gross):
    # Weighted progressive filling. A binding group freezes all of its members.
    w = {k: 0. for k in scores}
    live = {k for k in scores if scores[k] > 0}
    binding = set()
    while live and gross - sum(w.values()) > 1e-11:
        z = sum(scores[k] for k in sorted(live))
        step = (gross - sum(w.values())) / z
        for _, members, ceiling in limits:
            demand = sum(scores[k] for k in sorted(members & live))
            if demand:
                step = min(step, max(0., ceiling - sum(w[k] for k in sorted(members))) / demand)
        for k in live:
            w[k] += step * scores[k]
        old = live.copy()
        for key, members, ceiling in limits:
            if members & old and sum(w[k] for k in sorted(members)) >= ceiling - 1e-11:
                binding.add(key)
                live -= members
        if old == live:
            break
    return dict(weights=w, cash=max(0., 1 - sum(w.values())), binding=sorted(binding))


def compare_caps(packet, *, expected_sha256, cutoff):
    """Externally pinned, complete common candidate set or no sensitivity.

    One-month net alpha less one estimation error, multiplied by paired
    confidence and upside share. Penalize expected loss and positive common
    correlation. Costs are already included in ER. No price-score fallback.
    """
    if not packet or not packet.get("rows"):
        return dict(status="BLOCKED_INPUT", reason="NO_REVIEWED_NET_ER", arms=None)
    need(digest(canonical(packet)) == expected_sha256, "PANEL_PIN")
    rows = packet["rows"]
    names = [r["asset_id"] for r in rows]
    need(len(set(names)) == len(rows) == 20 and names == packet["selected"], "UNIVERSE")
    need(stamp(packet["available_at"]) <= stamp(cutoff) < stamp(packet["expires_at"]),
         "STALE_PANEL")
    corr = np.asarray(packet["correlation"], dtype=float)
    need(corr.shape == (len(rows), len(rows)) and np.isfinite(corr).all()
         and np.allclose(corr, corr.T) and np.allclose(np.diag(corr), 1.)
         and np.linalg.eigvalsh(corr).min() >= -1e-8, "CORRELATION")
    gross = number(packet["max_gross"])
    hard = number(packet["max_security_weight"])
    scores, groups, limits = {}, {}, []
    for i, r in enumerate(rows):
        t = names[i]
        need(r["reviewed"] is True and r["liquidity_pass"] is True and r["issuer_id"]
             and r["sector"] and r["themes"] and r["net_er"]["asset_id"] == t
             and r["net_er"]["issuer_id"] == r["issuer_id"]
             and stamp(r["available_at"]) <= stamp(packet["available_at"])
             and stamp(cutoff) < stamp(r["expires_at"]), "PANEL_BINDING")
        er = r["net_er"]
        alpha = _validate_validated_er(er, "US:SPY")["1m"]["expected_alpha"]
        confidence = number(r["signal_confidence"]) * number(r["thesis_confidence"])
        common = (np.maximum(corr[i], 0).sum() - 1.) / (len(rows) - 1)
        loss = er["expected_drawdown"] * er["downside_probability"]
        scores[t] = float(max(0., alpha - number(r["alpha_error"])) * confidence
                          * number(r["upside_share"]) / (1. + loss + common))
        limits.append(("security:" + t, {t}, min(hard, number(r["liquidity_capacity_nav"]))))
        for k in ["issuer:" + r["issuer_id"], "sector:" + r["sector"],
                  *["theme:" + v for v in r["themes"]]]:
            groups.setdefault(k, set()).add(t)
    arms = {}
    for cap in (.20, .40, .50):
        constraints = limits + [(k, g, min(cap, number(packet["issuer_limit"])) if k.startswith("issuer:")
                                 else number(packet["group_limits"][k])) for k, g in groups.items()]
        arms[str(cap)] = _allocate(scores, constraints, gross)
    identical = all(a["weights"] == arms["0.2"]["weights"] for a in arms.values())
    return dict(status="IDENTICAL_PORTFOLIOS" if identical else "RESEARCH_SENSITIVITY_ONLY",
                arms=arms, look_through="DIRECT_HOLDINGS_ONLY", approved=False)
