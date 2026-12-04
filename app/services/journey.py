"""
app/services/journey.py - Customer-facing Credit Health Journey service.

Reads levels, badges, and goals from config/journey.json.
Never exposes raw risk probabilities, points, or demographic attributes.
"""

import json
from typing import Any, Dict, List

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import BASE_DIR
from app.models import Customer, Statement
from app.services import advisor, derive, eligibility, reasons, scoring

JOURNEY_CONFIG_PATH = BASE_DIR / "config" / "journey.json"


def load_journey_config() -> Dict[str, Any]:
    """Load editable Credit Health Journey config from config/journey.json."""
    with open(JOURNEY_CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def map_level(risk_band: str, decision: str, cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Map (risk_band, decision) to Rebuilding / Steady / Strong / Prime."""
    if risk_band == "LOW" and decision == "ELIGIBLE":
        target = "Prime"
    elif risk_band == "LOW":
        target = "Strong"
    elif risk_band == "MEDIUM":
        target = "Steady"
    else:
        target = "Rebuilding"

    for lvl in cfg["levels"]:
        if lvl["name"] == target:
            return dict(lvl)
    return {"name": target, "progress": 50, "next": None, "summary": ""}


def compute_on_time_streak(stmts_desc: List[Statement]) -> int:
    """Count consecutive on-time/minimum-paid months (pay_status <= 0) from newest."""
    streak = 0
    for s in stmts_desc:
        if int(s.pay_status) <= 0:
            streak += 1
        else:
            break
    return streak


def evaluate_badges(
    stmts_desc: List[Statement],
    streak: int,
    usage_pct: float,
    decision: str,
    cfg: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Evaluate earned vs locked badges from config/journey.json."""
    latest = stmts_desc[0]
    prior = stmts_desc[1] if len(stmts_desc) > 1 else None
    usage_goal = float(cfg.get("usage_goal_percent", 30))

    earned_map = {
        "first_on_time": int(latest.pay_status) <= 0,
        "streak_3": streak >= 3,
        "low_usage": usage_pct <= usage_goal,
        "paid_in_full": int(latest.pay_status) == -1 or float(latest.amount_paid) >= max(0.0, float(latest.bill_amount)),
        "back_on_track": prior is not None and int(latest.pay_status) < int(prior.pay_status),
        "eligible": decision == "ELIGIBLE",
    }

    return [
        {
            "id": b["id"],
            "name": b["name"],
            "condition": b["condition"],
            "icon": b["icon"],
            "earned": bool(earned_map.get(b["id"], False)),
        }
        for b in cfg["badges"]
    ]


def build_tips(streak: int, usage_pct: float, latest: Statement, usage_goal: float) -> List[str]:
    """Return 3 simple, encouraging tips based strictly on statement behaviour."""
    tips: List[str] = []
    if int(latest.pay_status) > 0:
        tips.append("Set a monthly reminder so your next payment lands on or before the due date.")
    else:
        tips.append("Great job paying on time—keep that streak going each month.")

    if usage_pct > usage_goal:
        tips.append(f"Try to keep your monthly balance below {usage_goal:.0f}% of your credit limit.")
    else:
        tips.append("Your credit usage is in a healthy zone—keep balances light.")

    if float(latest.bill_amount) > 0 and float(latest.amount_paid) < float(latest.bill_amount):
        tips.append("Paying more than the minimum reduces your balance faster and builds momentum.")
    else:
        tips.append("Paying your full statement balance each month keeps interest and stress low.")

    return tips[:3]


def build_customer_journey(db: Session, customer: Customer) -> Dict[str, Any]:
    """Build the full Credit Health Journey payload with zero raw probabilities or points."""
    stmts_desc = db.scalars(
        select(Statement)
        .where(Statement.customer_id == customer.id)
        .order_by(Statement.statement_month.desc())
    ).all()
    if len(stmts_desc) < 6:
        raise ValueError(
            f"Not enough history: customer {customer.id} has {len(stmts_desc)} "
            "statement(s), but at least 6 monthly statements are required."
        )

    cfg = load_journey_config()
    inputs = derive.build_model_inputs(customer, stmts_desc)
    prob = scoring.risk_of(inputs)
    feats = scoring.add_features(pd.DataFrame([inputs])).iloc[0].to_dict()
    risk_bands, policy = eligibility.get_policy_and_bands(db)
    elig = eligibility.evaluate_eligibility(
        prob=prob,
        client_inputs=inputs,
        engineered=feats,
        customer_status=customer.status,
        risk_bands=risk_bands,
        policy=policy,
    )

    level = map_level(elig["risk_band"], elig["decision"], cfg)
    streak = compute_on_time_streak(stmts_desc)
    latest = stmts_desc[0]
    credit_limit = max(1.0, float(customer.credit_limit))
    usage_pct = round(max(0.0, float(latest.bill_amount)) / credit_limit * 100.0, 1)
    usage_goal = float(cfg.get("usage_goal_percent", 30))

    badges = evaluate_badges(stmts_desc, streak, usage_pct, elig["decision"], cfg)

    # Goals with progress (0..100)
    streak_target = max(1, int(cfg.get("streak_goal_months", 6)))
    repay_pct = (
        100.0
        if float(latest.bill_amount) <= 0
        else min(100.0, round(float(latest.amount_paid) / float(latest.bill_amount) * 100.0, 1))
    )
    usage_goal_progress = 100.0 if usage_pct <= usage_goal else max(0.0, round((usage_goal / usage_pct) * 100.0, 1))

    goals = [
        {
            "id": "streak",
            "title": cfg["goals"][0]["title"],
            "current": streak,
            "target": streak_target,
            "unit": "months",
            "progress_percent": min(100.0, round((streak / streak_target) * 100.0, 1)),
        },
        {
            "id": "usage",
            "title": cfg["goals"][1]["title"],
            "current": usage_pct,
            "target": usage_goal,
            "unit": "%",
            "progress_percent": usage_goal_progress,
        },
        {
            "id": "repay",
            "title": cfg["goals"][2]["title"],
            "current": repay_pct,
            "target": 100,
            "unit": "%",
            "progress_percent": repay_pct,
        },
    ]

    # Plain-language "Your next step" from advisor (no raw probabilities or points)
    adv = advisor.simulate_path_to_eligibility(db, customer)
    if adv["already_eligible"]:
        next_step_text = (
            "You are in great shape! Keep paying each bill on time and keep your balance "
            f"below {usage_goal:.0f}% of your limit to stay in your current standing."
        )
    elif adv["earliest_eligible_month"] is not None:
        m = adv["earliest_eligible_month"]
        next_step_text = (
            f"Pay down any overdue balance and keep paying on time with low card usage "
            f"for about {m} month(s) to unlock your next tier."
        )
    else:
        next_step_text = (
            "Focus on paying what you can toward your current bill and keeping new spending "
            "low—consistent on-time months will steadily rebuild your standing."
        )

    # Friendly reasons (customer_text + title only; strip impact_points & analyst_text)
    raw_reasons = reasons.build_reason_codes(db, inputs, prob, feats)
    friendly_reasons = [
        {"code": r["code"], "kind": r["kind"], "title": r["title"], "text": r["customer_text"]}
        for r in raw_reasons
    ]

    return {
        "customer_id": customer.id,
        "full_name": customer.full_name,
        "avatar_key": customer.avatar_key,
        "card_last4": customer.card_last4,
        "level": level,
        "on_time_streak": streak,
        "usage_percent": usage_pct,
        "usage_goal_percent": usage_goal,
        "badges": badges,
        "goals": goals,
        "next_step": next_step_text,
        "friendly_reasons": friendly_reasons,
        "tips": build_tips(streak, usage_pct, latest, usage_goal),
        "disclaimer": "Guidance is a model-based estimate for educational demonstration, not a guarantee.",
    }
