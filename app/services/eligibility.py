"""
app/services/eligibility.py - Risk-band classification and eligibility decision engine.

Reads `risk_bands` and `eligibility_policy` from the MySQL `settings` table
(falling back to model_info.json defaults only if a key is absent).
"""

import json
from typing import Any, Dict, Tuple

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Setting


def _load_model_info_defaults() -> Dict[str, Any]:
    """Load default thresholds and policy from model_info.json."""
    with open(settings.model_info_path, encoding="utf-8") as f:
        return json.load(f)


def get_policy_and_bands(db: Session) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Fetch `risk_bands` and `eligibility_policy` from the settings table."""
    defaults = _load_model_info_defaults()

    bands_row = db.get(Setting, "risk_bands")
    risk_bands = (
        dict(bands_row.setting_value)
        if bands_row
        else {
            "threshold": float(defaults["threshold"]),
            "low_cutoff": float(defaults["low_cutoff"]),
        }
    )

    policy_row = db.get(Setting, "eligibility_policy")
    policy = (
        dict(policy_row.setting_value)
        if policy_row
        else dict(defaults["eligibility_policy"])
    )
    return risk_bands, policy


def classify_risk_band(prob: float, risk_bands: Dict[str, Any]) -> str:
    """Map default probability to HIGH, MEDIUM, or LOW."""
    threshold = float(risk_bands["threshold"])
    low_cutoff = float(risk_bands["low_cutoff"])
    if prob >= threshold:
        return "HIGH"
    if prob >= low_cutoff:
        return "MEDIUM"
    return "LOW"


def evaluate_eligibility(
    prob: float,
    client_inputs: Dict[str, Any],
    engineered: Dict[str, float],
    customer_status: str,
    risk_bands: Dict[str, Any],
    policy: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Determine risk_band, decision, and suggested_limit.

    Blocked customers cannot receive a credit-limit increase.
    """
    band = classify_risk_band(prob, risk_bands)
    credit_limit = float(client_inputs["LIMIT_BAL"])
    pay_1 = int(client_inputs["PAY_1"])
    months_late = int(engineered["MONTHS_LATE"])
    utilization = float(engineered["UTILIZATION"])

    # Blocked customers are never eligible for more credit
    if customer_status == "blocked":
        decision = (
            "NOT ELIGIBLE"
            if (band == "HIGH" or pay_1 >= int(policy["severe_pay_status"]))
            else "REVIEW"
        )
        return {
            "risk_band": band,
            "decision": decision,
            "suggested_limit": round(credit_limit, 2),
        }

    if band == "HIGH" or pay_1 >= int(policy["severe_pay_status"]):
        decision = "NOT ELIGIBLE"
        suggested_limit = credit_limit
    elif (
        band == "LOW"
        and months_late <= int(policy["max_months_late"])
        and utilization <= float(policy["max_utilization"])
    ):
        decision = "ELIGIBLE"
        suggested_limit = round(
            credit_limit * (1.0 + float(policy["increase_percent"]) / 100.0), 2
        )
    else:
        decision = "REVIEW"
        suggested_limit = credit_limit

    return {
        "risk_band": band,
        "decision": decision,
        "suggested_limit": round(suggested_limit, 2),
    }

