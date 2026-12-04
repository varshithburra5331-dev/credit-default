"""
app/services/watchlist.py - Rising-Risk Watchlist momentum scoring (0-100).

Plain-English Formula:
  Each customer's momentum score starts from 4 behavioural components, each
  scaled to 0..100 (50 = neutral, >50 = worsening, <50 = improving):
    1. status_worsening (default weight 0.35):
       Compares latest pay_status against the average of earlier months.
       Higher (later) status pushes toward 100; on-time improvement pulls toward 0.
    2. usage_growth (default weight 0.25):
       Compares recent 3-month avg utilization against older 3-month avg utilization.
    3. payment_decline (default weight 0.25):
       Compares recent 3-month avg payment against older 3-month avg payment.
    4. risk_change (default weight 0.15):
       When >=2 assessments exist, compares latest risk probability minus previous.
       Neutral (50) when fewer than 2 assessments exist.

  Final score = clamp(0, 100, sum(weight_i * component_i) / sum(weights)).
  Tiers: score >= 60 -> "Rising", score <= 40 -> "Improving", else "Stable".
"""

from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Assessment, Customer, Setting, Statement

DEFAULT_WATCHLIST_WEIGHTS: Dict[str, float] = {
    "status_worsening": 0.35,
    "usage_growth": 0.25,
    "payment_decline": 0.25,
    "risk_change": 0.15,
}


def _clamp(val: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, val))


def load_watchlist_weights(db: Session) -> Dict[str, float]:
    """Load `watchlist_weights` from MySQL settings with safe defaults."""
    row = db.get(Setting, "watchlist_weights")
    if row and isinstance(row.setting_value, dict):
        merged = dict(DEFAULT_WATCHLIST_WEIGHTS)
        for k, v in row.setting_value.items():
            if k in merged:
                merged[k] = float(v)
        return merged
    return dict(DEFAULT_WATCHLIST_WEIGHTS)


def compute_momentum_components(
    stmts_desc: List[Statement],
    credit_limit: float,
    assessments_desc: List[Assessment],
) -> Dict[str, Any]:
    """Compute the 4 normalized (0..100) momentum components and risk_change."""
    if len(stmts_desc) < 2:
        return {
            "status_worsening": 50.0,
            "usage_growth": 50.0,
            "payment_decline": 50.0,
            "risk_change": 50.0,
            "risk_delta_points": None,
        }

    # 1. Status worsening: latest pay_status vs mean of earlier statuses
    latest_status = float(stmts_desc[0].pay_status)
    earlier_statuses = [float(s.pay_status) for s in stmts_desc[1:6]]
    earlier_avg = sum(earlier_statuses) / len(earlier_statuses)
    status_delta = latest_status - earlier_avg
    status_score = _clamp(50.0 + status_delta * 20.0)

    # 2. Usage growth: recent 3 months avg bill/limit vs older months avg bill/limit
    limit = max(1.0, float(credit_limit))
    recent = stmts_desc[:3]
    older = stmts_desc[3:6] if len(stmts_desc) > 3 else stmts_desc[1:]
    recent_usage = sum(max(0.0, float(s.bill_amount)) / limit for s in recent) / len(recent)
    older_usage = sum(max(0.0, float(s.bill_amount)) / limit for s in older) / len(older)
    usage_delta = recent_usage - older_usage
    usage_score = _clamp(50.0 + usage_delta * 100.0)

    # 3. Payment decline: recent 3 months avg payment vs older months avg payment
    recent_pay = sum(float(s.amount_paid) for s in recent) / len(recent)
    older_pay = sum(float(s.amount_paid) for s in older) / len(older)
    if older_pay > 0:
        pay_change_ratio = (older_pay - recent_pay) / older_pay
    elif recent_pay > 0:
        pay_change_ratio = -0.5
    else:
        pay_change_ratio = 0.0
    payment_score = _clamp(50.0 + pay_change_ratio * 50.0)

    # 4. Risk change across last 2 assessments (if available)
    risk_delta_points: Optional[float] = None
    if len(assessments_desc) >= 2:
        latest_p = float(assessments_desc[0].risk_probability)
        prev_p = float(assessments_desc[1].risk_probability)
        risk_delta_points = round((latest_p - prev_p) * 100.0, 1)
        risk_score = _clamp(50.0 + risk_delta_points * 2.5)
    else:
        risk_score = 50.0

    return {
        "status_worsening": status_score,
        "usage_growth": usage_score,
        "payment_decline": payment_score,
        "risk_change": risk_score,
        "risk_delta_points": risk_delta_points,
    }


def score_customer_momentum(
    stmts_desc: List[Statement],
    credit_limit: float,
    assessments_desc: List[Assessment],
    weights: Dict[str, float],
) -> Tuple[float, str, str, Optional[float]]:
    """
    Compute (score 0..100, tier, main_reason, risk_delta_points) for one customer.
    """
    comp = compute_momentum_components(stmts_desc, credit_limit, assessments_desc)
    total_w = sum(max(0.0, float(weights.get(k, 0.0))) for k in DEFAULT_WATCHLIST_WEIGHTS)
    if total_w <= 0:
        score = 50.0
    else:
        weighted_sum = sum(
            float(weights.get(k, 0.0)) * comp[k] for k in DEFAULT_WATCHLIST_WEIGHTS
        )
        score = round(_clamp(weighted_sum / total_w), 1)

    if score >= 60.0:
        tier = "Rising"
    elif score <= 40.0:
        tier = "Improving"
    else:
        tier = "Stable"

    reason_labels = {
        "status_worsening": (
            "Payment status worsened recently",
            "Payment status improved recently",
        ),
        "usage_growth": (
            "Credit usage grew over recent months",
            "Credit usage decreased over recent months",
        ),
        "payment_decline": (
            "Payments fell over recent months",
            "Payments increased over recent months",
        ),
        "risk_change": (
            "Risk score rose since last assessment",
            "Risk score fell since last assessment",
        ),
    }

    # Pick the component with largest weighted deviation from neutral 50
    top_key = max(
        DEFAULT_WATCHLIST_WEIGHTS.keys(),
        key=lambda k: abs(comp[k] - 50.0) * float(weights.get(k, 0.0)),
    )
    if abs(comp[top_key] - 50.0) < 4.0:
        reason = "Steady payment and balance pattern"
    elif comp[top_key] >= 50.0:
        reason = reason_labels[top_key][0]
    else:
        reason = reason_labels[top_key][1]

    return score, tier, reason, comp["risk_delta_points"]


def build_watchlist(db: Session, limit: Optional[int] = None) -> Dict[str, Any]:
    """Compute and sort the Rising-Risk Watchlist across all customers."""
    weights = load_watchlist_weights(db)
    customers = db.scalars(select(Customer).order_by(Customer.id)).all()

    all_stmts = db.scalars(
        select(Statement).order_by(Statement.customer_id, Statement.statement_month.desc())
    ).all()
    stmts_by_cust: Dict[int, List[Statement]] = defaultdict(list)
    for s in all_stmts:
        if len(stmts_by_cust[s.customer_id]) < 6:
            stmts_by_cust[s.customer_id].append(s)

    all_assess = db.scalars(
        select(Assessment).order_by(
            Assessment.customer_id, Assessment.run_at.desc(), Assessment.id.desc()
        )
    ).all()
    assess_by_cust: Dict[int, List[Assessment]] = defaultdict(list)
    for a in all_assess:
        if len(assess_by_cust[a.customer_id]) < 2:
            assess_by_cust[a.customer_id].append(a)

    items: List[Dict[str, Any]] = []
    tier_counts = {"Rising": 0, "Stable": 0, "Improving": 0}

    for cust in customers:
        c_stmts = stmts_by_cust.get(cust.id, [])
        c_assess = assess_by_cust.get(cust.id, [])
        score, tier, reason, risk_change = score_customer_momentum(
            c_stmts, float(cust.credit_limit), c_assess, weights
        )
        tier_counts[tier] += 1

        latest_a = c_assess[0] if c_assess else None
        risk_prob = float(latest_a.risk_probability) if latest_a else None
        items.append(
            {
                "customer_id": cust.id,
                "full_name": cust.full_name,
                "avatar_key": cust.avatar_key,
                "risk_probability": risk_prob,
                "risk_percent": round(risk_prob * 100, 1) if risk_prob is not None else None,
                "risk_band": latest_a.risk_band if latest_a else None,
                "tier": tier,
                "score": score,
                "reason": reason,
                "risk_change": risk_change,
            }
        )

    items.sort(
        key=lambda x: (
            -x["score"],
            -(x["risk_probability"] if x["risk_probability"] is not None else -1.0),
            x["customer_id"],
        )
    )
    if limit is not None and limit > 0:
        items = items[:limit]

    return {"items": items, "counts": tier_counts}
