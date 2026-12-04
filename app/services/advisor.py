"""
app/services/advisor.py - In-memory Path-to-Eligibility forward simulation.

NEVER writes to the database. Reuses derive.py, scoring.py, and eligibility.py
to simulate 1..horizon_months of hypothetical on-time, capped-usage statements.
"""

from types import SimpleNamespace
from typing import Any, Dict, List, Optional

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Customer, Setting, Statement
from app.services import derive, eligibility, scoring
from app.services.currency import format_inr

DEFAULT_ADVISOR_CONFIG: Dict[str, Any] = {
    "usage_cap": 0.30,
    "horizon_months": 6,
}


def load_advisor_config(db: Session) -> Dict[str, Any]:
    """Load `advisor_config` from MySQL settings with safe defaults."""
    row = db.get(Setting, "advisor_config")
    if row and isinstance(row.setting_value, dict):
        return {
            "usage_cap": float(row.setting_value.get("usage_cap", 0.30)),
            "horizon_months": int(row.setting_value.get("horizon_months", 6)),
        }
    return dict(DEFAULT_ADVISOR_CONFIG)


def _score_window(
    customer: Customer,
    stmts_desc: List[Any],
    risk_bands: Dict[str, Any],
    policy: Dict[str, Any],
) -> Dict[str, Any]:
    """Score a 6-month window using the shared derive, scoring, and eligibility services."""
    inputs = derive.build_model_inputs(customer, stmts_desc)
    prob = scoring.risk_of(inputs)
    feats = scoring.add_features(pd.DataFrame([inputs])).iloc[0].to_dict()
    elig = eligibility.evaluate_eligibility(
        prob=prob,
        client_inputs=inputs,
        engineered=feats,
        customer_status=customer.status,
        risk_bands=risk_bands,
        policy=policy,
    )
    return {
        "inputs": inputs,
        "prob": prob,
        "feats": feats,
        "risk_band": elig["risk_band"],
        "decision": elig["decision"],
        "suggested_limit": elig["suggested_limit"],
    }


def simulate_path_to_eligibility(db: Session, customer: Customer) -> Dict[str, Any]:
    """
    Run an in-memory forward simulation for 1..horizon_months.
    Never modifies or inserts any database rows.
    """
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

    cfg = load_advisor_config(db)
    usage_cap = float(cfg["usage_cap"])
    horizon = max(1, min(24, int(cfg["horizon_months"])))
    risk_bands, policy = eligibility.get_policy_and_bands(db)

    # 1. Current baseline
    baseline = _score_window(customer, stmts_desc, risk_bands, policy)
    current_prob = baseline["prob"]
    current_decision = baseline["decision"]
    current_band = baseline["risk_band"]

    # 2. Immediate step: pay outstanding dues on the latest statement now
    latest_bill = float(stmts_desc[0].bill_amount)
    latest_paid = float(stmts_desc[0].amount_paid)
    outstanding_now = max(0.0, latest_bill - latest_paid)

    imm_stmts = [
        SimpleNamespace(
            bill_amount=float(s.bill_amount),
            amount_paid=float(s.amount_paid),
            pay_status=int(s.pay_status),
        )
        for s in stmts_desc[:6]
    ]
    if outstanding_now > 0:
        imm_stmts[0].amount_paid = max(latest_paid, latest_bill)
        if imm_stmts[0].pay_status >= 0:
            imm_stmts[0].pay_status = -1

    imm_eval = _score_window(customer, imm_stmts, risk_bands, policy)
    immediate_step = {
        "outstanding_dues": round(outstanding_now, 2),
        "projected_risk_percent": round(imm_eval["prob"] * 100, 1),
        "projected_decision": imm_eval["decision"],
        "summary": (
            f"Paying {format_inr(outstanding_now, decimals=0)} in outstanding dues now changes "
            f"estimated risk from {current_prob * 100:.1f}% to {imm_eval['prob'] * 100:.1f}% "
            f"({current_decision} → {imm_eval['decision']})."
            if outstanding_now > 0
            else "No overdue balance on the latest statement; keep paying bills in full."
        ),
    }

    # 3. Forward month-by-month simulation (in memory only)
    sim_stmts: List[SimpleNamespace] = [
        SimpleNamespace(
            bill_amount=float(s.bill_amount),
            amount_paid=float(s.amount_paid),
            pay_status=int(s.pay_status),
        )
        for s in stmts_desc[:6]
    ]
    credit_limit = float(customer.credit_limit)
    projections: List[Dict[str, Any]] = []
    earliest_eligible_month: Optional[int] = None

    for month_idx in range(1, horizon + 1):
        avg_last_3 = sum(max(0.0, s.bill_amount) for s in sim_stmts[:3]) / 3.0
        hypothetical_bill = round(min(avg_last_3, usage_cap * credit_limit), 2)
        next_stmt = SimpleNamespace(
            bill_amount=hypothetical_bill,
            amount_paid=hypothetical_bill,
            pay_status=-1,
        )
        sim_stmts = [next_stmt] + sim_stmts
        step_eval = _score_window(customer, sim_stmts, risk_bands, policy)

        if earliest_eligible_month is None and step_eval["decision"] == "ELIGIBLE":
            earliest_eligible_month = month_idx

        projections.append(
            {
                "month": month_idx,
                "risk_probability": round(step_eval["prob"], 5),
                "risk_percent": round(step_eval["prob"] * 100, 1),
                "risk_band": step_eval["risk_band"],
                "decision": step_eval["decision"],
                "utilization": round(float(step_eval["feats"]["UTILIZATION"]), 3),
                "months_late": int(step_eval["feats"]["MONTHS_LATE"]),
            }
        )

    # 4. Blockers & plain-language numbered plan (never mentions demographics)
    already_eligible = current_decision == "ELIGIBLE"
    blockers: List[str] = []
    if not already_eligible and earliest_eligible_month is None:
        last_proj = projections[-1]
        if customer.status == "blocked":
            blockers.append("Card account status is currently blocked.")
        if last_proj["risk_band"] != "LOW":
            blockers.append(
                f"Estimated risk band remains {last_proj['risk_band']} within {horizon} months."
            )
        if last_proj["utilization"] > float(policy["max_utilization"]):
            blockers.append("Credit usage stays above the policy limit.")
        if last_proj["months_late"] > int(policy["max_months_late"]):
            blockers.append("Recent late-payment count remains above the policy cap.")

    if already_eligible:
        status_message = "Already ELIGIBLE — follow these habits to stay eligible."
        plan_steps = [
            "Keep paying every monthly statement in full and on time.",
            f"Keep credit usage below {usage_cap * 100:.0f}% of your limit ({format_inr(usage_cap * credit_limit, decimals=0)}).",
            "Avoid carrying revolving balances or missing a due date.",
        ]
    elif earliest_eligible_month is not None:
        status_message = f"Earliest estimated eligible month: Month {earliest_eligible_month}."
        plan_steps = [
            immediate_step["summary"],
            f"Keep monthly bills at or below {usage_cap * 100:.0f}% of your credit limit ({format_inr(usage_cap * credit_limit, decimals=0)}).",
            f"Pay each statement in full on time for {earliest_eligible_month} consecutive month(s) to reach ELIGIBLE.",
        ]
    else:
        status_message = f"Not within the {horizon}-month horizon under current assumptions."
        plan_steps = [
            immediate_step["summary"],
            f"Reduce monthly spending below {usage_cap * 100:.0f}% of your limit and pay in full each month.",
            f"Re-evaluate after {horizon} months of clean payments to clear remaining blockers.",
        ]

    return {
        "customer_id": customer.id,
        "already_eligible": already_eligible,
        "current_risk_percent": round(current_prob * 100, 1),
        "current_risk_band": current_band,
        "current_decision": current_decision,
        "horizon_months": horizon,
        "usage_cap": usage_cap,
        "earliest_eligible_month": earliest_eligible_month,
        "status_message": status_message,
        "blockers": blockers,
        "immediate_step": immediate_step,
        "plan_steps": plan_steps,
        "projections": projections,
        "disclaimer": "Model-based estimate, not a guarantee.",
    }
