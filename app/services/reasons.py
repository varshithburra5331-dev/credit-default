"""
app/services/reasons.py - Counterfactual + rule-based reason codes and strengths.

Reuses the exact counterfactual explanation logic from main_prototype.py
(healthy_version + 1pp drop threshold, top 3) and maps drivers to R01-R04,
then adds rule-based R05-R08 and strengths S01-S04 from the reason_codes table.

Fairness rule: SEX, EDUCATION, MARRIAGE, and AGE are NEVER used as reasons.
"""

from typing import Any, Dict, List

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ReasonCode
from app.services import scoring

# Counterfactual constants matching main_prototype.py
HEALTHY_UTILIZATION = 0.30
DRIVER_KEYS = ["latest_status", "earlier_status", "bills", "repayments"]

# Map prototype driver keys to reason_codes primary keys
DRIVER_TO_CODE = {
    "latest_status": "R01",
    "earlier_status": "R02",
    "bills": "R03",
    "repayments": "R04",
}


def healthy_version(key: str, client: Dict[str, Any]) -> Dict[str, Any]:
    """Return a copy of client with one behavioural group set to healthy."""
    fixed = dict(client)
    if key == "latest_status":
        fixed["PAY_1"] = -1
    elif key == "earlier_status":
        for c in scoring.PAY_COLS[1:]:
            fixed[c] = -1
    elif key == "bills":
        for c in scoring.BILL_COLS:
            fixed[c] = min(client[c], HEALTHY_UTILIZATION * client["LIMIT_BAL"])
    elif key == "repayments":
        for bill_col, pay_col in zip(scoring.BILL_COLS, scoring.PAYAMT_COLS):
            fixed[pay_col] = max(client[pay_col], max(client[bill_col], 0))
    return fixed


def build_reason_codes(
    db: Session, client: Dict[str, Any], prob: float, feats: Dict[str, float]
) -> List[Dict[str, Any]]:
    """
    Build structured reason codes (risk drivers R01-R08 and strengths S01-S04)
    using the `reason_codes` catalogue in MySQL.
    """
    catalogue_rows = db.scalars(select(ReasonCode).order_by(ReasonCode.sort_order)).all()
    catalogue = {row.code: row for row in catalogue_rows}

    results: List[Dict[str, Any]] = []
    seen_codes = set()

    # 1. Counterfactual risk drivers (R01-R04), identical to main_prototype.explain()
    drops = []
    for key in DRIVER_KEYS:
        healthy = healthy_version(key, client)
        drops.append((prob - scoring.risk_of(healthy), key))
    drops.sort(reverse=True)

    for drop, key in drops:
        if drop >= 0.01 and len(results) < 3:
            code = DRIVER_TO_CODE[key]
            row = catalogue.get(code)
            if row and code not in seen_codes:
                seen_codes.add(code)
                results.append(
                    {
                        "code": row.code,
                        "kind": row.kind,
                        "title": row.title,
                        "analyst_text": row.analyst_text,
                        "customer_text": row.customer_text,
                        "impact_points": round(drop * 100, 1),
                    }
                )

    # 2. Rule-based risk drivers (R05-R08)
    bills = [float(client[c]) for c in scoring.BILL_COLS]
    pays = [float(client[c]) for c in scoring.PAYAMT_COLS]
    statuses = [int(client[c]) for c in scoring.PAY_COLS]
    limit = float(client["LIMIT_BAL"])

    recent_bill_avg = sum(bills[:3]) / 3.0
    older_bill_avg = sum(bills[3:]) / 3.0
    recent_pay_avg = sum(pays[:3]) / 3.0
    older_pay_avg = sum(pays[3:]) / 3.0

    rule_risk_triggers = [
        ("R05", recent_bill_avg > older_bill_avg * 1.15 and bills[0] > 0.2 * limit),
        ("R06", older_pay_avg > 0 and recent_pay_avg < older_pay_avg * 0.75),
        ("R07", sum(1 for s in statuses if s == 0) >= 3),
        ("R08", any(b > limit for b in bills)),
    ]
    for code, triggered in rule_risk_triggers:
        if triggered and code in catalogue and code not in seen_codes:
            row = catalogue[code]
            seen_codes.add(code)
            results.append(
                {
                    "code": row.code,
                    "kind": row.kind,
                    "title": row.title,
                    "analyst_text": row.analyst_text,
                    "customer_text": row.customer_text,
                    "impact_points": None,
                }
            )

    # 3. Rule-based strengths (S01-S04)
    strength_triggers = [
        ("S01", int(client["PAY_1"]) <= -1),
        ("S02", all(s <= 0 for s in statuses)),
        ("S03", float(feats["UTILIZATION"]) < HEALTHY_UTILIZATION),
        ("S04", float(feats["PAY_RATIO"]) >= 0.90),
    ]
    for code, triggered in strength_triggers:
        if triggered and code in catalogue and code not in seen_codes:
            row = catalogue[code]
            seen_codes.add(code)
            results.append(
                {
                    "code": row.code,
                    "kind": row.kind,
                    "title": row.title,
                    "analyst_text": row.analyst_text,
                    "customer_text": row.customer_text,
                    "impact_points": None,
                }
            )

    return results

