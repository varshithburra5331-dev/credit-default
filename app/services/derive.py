"""
app/services/derive.py - Build 23 model inputs from statements and derive pay_status.
"""

from typing import Any, Dict, List, Optional

from app.models import Customer, Statement


def build_model_inputs(customer: Customer, statements_desc: List[Statement]) -> Dict[str, Any]:
    """
    Build the 23-field dictionary expected by scoring.py from the customer's
    6 most recent statements (ordered newest-first).

    Raises:
        ValueError: if fewer than 6 statements exist.
    """
    if len(statements_desc) < 6:
        raise ValueError(
            f"Not enough history: customer {customer.id} has {len(statements_desc)} "
            "statement(s), but at least 6 monthly statements are required."
        )

    latest_six = statements_desc[:6]
    inputs: Dict[str, Any] = {
        "LIMIT_BAL": float(customer.credit_limit),
        "SEX": int(customer.sex),
        "EDUCATION": int(customer.education),
        "MARRIAGE": int(customer.marriage),
        "AGE": int(customer.age),
    }

    for idx, stmt in enumerate(latest_six, start=1):
        inputs[f"PAY_{idx}"] = int(stmt.pay_status)
        inputs[f"BILL_AMT{idx}"] = float(stmt.bill_amount)
        inputs[f"PAY_AMT{idx}"] = float(stmt.amount_paid)

    return inputs


def derive_pay_status(
    bill_amount: float,
    amount_paid: float,
    minimum_due_percent: float,
    prev_status: Optional[int],
) -> int:
    """
    Derive pay_status (-2..9) for a newly recorded statement using the
    project's pay-status rule (approximation of the UCI dataset definition):
      - bill <= 0 -> -2 (no consumption / credit balance)
      - amount_paid >= bill -> -1 (paid in full)
      - amount_paid >= minimum_due_percent% of bill -> 0 (minimum paid / revolving)
      - otherwise -> prev_status + 1 if prev_status > 0 else 1, capped at 9.
    """
    if bill_amount <= 0:
        return -2
    if amount_paid >= bill_amount:
        return -1

    minimum_due = bill_amount * (float(minimum_due_percent) / 100.0)
    if amount_paid >= minimum_due:
        return 0

    if prev_status is not None and prev_status > 0:
        return min(9, int(prev_status) + 1)
    return 1


def format_pay_status(code: int) -> str:
    """Convert numeric pay_status (-2..9) into a plain-English label."""
    if code <= -2:
        return "No bill / credit"
    if code == -1:
        return "Paid in full"
    if code == 0:
        return "Minimum paid"
    return f"{code} month{'s' if code != 1 else ''} late"

