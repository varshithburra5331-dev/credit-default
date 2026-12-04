"""
app/services/flags.py - Operational "needs review" flag rules (F01-F07).

All rules read thresholds from `settings.flag_rules` in MySQL, examine ONLY
statement behaviour and credit_limit (never personal demographics), and use
neutral "needs review" wording (never accusations like "fraud" or "criminal").
"""

from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Customer, Flag, Setting, Statement
from app.services.currency import format_inr

# Default rule thresholds matching credit_tracker_schema.sql
DEFAULT_FLAG_RULES: Dict[str, Dict[str, Any]] = {
    "F01": {"paid_multiple_of_bill": 3, "min_share_of_limit": 0.20},
    "F02": {"bill_multiple_of_recent_average": 3, "min_share_of_limit": 0.50},
    "F03": {"bill_multiple_of_limit": 1.0},
    "F04": {"min_usage": 0.95, "months_without_payment": 2},
    "F05": {"months_minimum_only": 4},
    "F06": {},
    "F07": {"status_jump_levels": 3},
}


def load_flag_rules(db: Session) -> Dict[str, Dict[str, Any]]:
    """Load `flag_rules` JSON from MySQL settings with safe defaults."""
    row = db.get(Setting, "flag_rules")
    if row and isinstance(row.setting_value, dict):
        merged = {k: dict(v) for k, v in DEFAULT_FLAG_RULES.items()}
        for code, cfg in row.setting_value.items():
            if isinstance(cfg, dict):
                merged[code] = cfg
        return merged
    return {k: dict(v) for k, v in DEFAULT_FLAG_RULES.items()}


def check_f01_overpayment(
    latest: Statement, credit_limit: float, rule: Dict[str, Any]
) -> Optional[Tuple[str, str, str]]:
    """F01: Payment far above the bill and meaningful relative to limit."""
    bill = float(latest.bill_amount)
    paid = float(latest.amount_paid)
    mult = float(rule.get("paid_multiple_of_bill", 3))
    min_share = float(rule.get("min_share_of_limit", 0.20))
    if bill > 0 and paid >= bill * mult and paid >= credit_limit * min_share:
        return (
            "F01",
            "medium",
            f"Payment ({format_inr(paid, decimals=0)}) is {paid / bill:.1f}x the bill — needs review.",
        )
    return None


def check_f02_bill_spike(
    latest: Statement, prior_stmts: List[Statement], credit_limit: float, rule: Dict[str, Any]
) -> Optional[Tuple[str, str, str]]:
    """F02: Sudden bill spike compared with recent average bills."""
    if not prior_stmts:
        return None
    recent_bills = [max(0.0, float(s.bill_amount)) for s in prior_stmts[:3]]
    recent_avg = sum(recent_bills) / len(recent_bills)
    bill = float(latest.bill_amount)
    mult = float(rule.get("bill_multiple_of_recent_average", 3))
    min_share = float(rule.get("min_share_of_limit", 0.50))
    if recent_avg > 0 and bill >= recent_avg * mult and bill >= credit_limit * min_share:
        return (
            "F02",
            "medium",
            f"Bill ({format_inr(bill, decimals=0)}) spiked above recent average ({format_inr(recent_avg, decimals=0)}) — needs review.",
        )
    return None


def check_f03_over_limit(
    latest: Statement, credit_limit: float, rule: Dict[str, Any]
) -> Optional[Tuple[str, str, str]]:
    """F03: Statement balance exceeded the credit limit."""
    bill = float(latest.bill_amount)
    mult = float(rule.get("bill_multiple_of_limit", 1.0))
    if bill > credit_limit * mult:
        return (
            "F03",
            "high",
            f"Bill ({format_inr(bill, decimals=0)}) exceeded credit limit ({format_inr(credit_limit, decimals=0)}) — needs review.",
        )
    return None


def check_f04_maxed_no_payment(
    stmts_desc: List[Statement], credit_limit: float, rule: Dict[str, Any]
) -> Optional[Tuple[str, str, str]]:
    """F04: Maxed-out card with zero payments for N consecutive months."""
    months = int(rule.get("months_without_payment", 2))
    min_usage = float(rule.get("min_usage", 0.95))
    if len(stmts_desc) < months:
        return None
    window = stmts_desc[:months]
    if all(
        float(s.bill_amount) >= credit_limit * min_usage and float(s.amount_paid) == 0.0
        for s in window
    ):
        return (
            "F04",
            "high",
            f"High usage (>={min_usage:.0%}) with no payment for {months} consecutive months — needs review.",
        )
    return None


def check_f05_minimum_only_streak(
    stmts_desc: List[Statement], rule: Dict[str, Any]
) -> Optional[Tuple[str, str, str]]:
    """F05: Minimum-only payments (pay_status == 0) for N months in a row."""
    months = int(rule.get("months_minimum_only", 4))
    if len(stmts_desc) < months:
        return None
    if all(int(s.pay_status) == 0 for s in stmts_desc[:months]):
        return (
            "F05",
            "low",
            f"Minimum-only payments for {months} consecutive months — needs review.",
        )
    return None


def check_f06_payment_no_bill(latest: Statement) -> Optional[Tuple[str, str, str]]:
    """F06: Payment recorded when bill amount is zero or negative."""
    if float(latest.bill_amount) <= 0 and float(latest.amount_paid) > 0:
        return (
            "F06",
            "low",
            f"Payment ({format_inr(float(latest.amount_paid), decimals=0)}) recorded with no bill — needs review.",
        )
    return None


def check_f07_status_jump(
    latest: Statement, prior_stmts: List[Statement], rule: Dict[str, Any]
) -> Optional[Tuple[str, str, str]]:
    """F07: Payment status jumped by N or more levels since the previous month."""
    if not prior_stmts:
        return None
    jump_levels = int(rule.get("status_jump_levels", 3))
    diff = int(latest.pay_status) - int(prior_stmts[0].pay_status)
    if diff >= jump_levels:
        return (
            "F07",
            "medium",
            f"Payment status jumped +{diff} levels (from {prior_stmts[0].pay_status} to {latest.pay_status}) — needs review.",
        )
    return None


def evaluate_flags_for_customer(
    db: Session, customer: Customer, stmts_desc: Optional[List[Statement]] = None
) -> List[Flag]:
    """
    Evaluate F01-F07 on the customer's latest statements and insert any new flags
    without duplicating existing (customer_id, statement_id, flag_code) rows.
    """
    if stmts_desc is None:
        stmts_desc = db.scalars(
            select(Statement)
            .where(Statement.customer_id == customer.id)
            .order_by(Statement.statement_month.desc())
        ).all()

    if not stmts_desc:
        return []

    rules = load_flag_rules(db)
    latest = stmts_desc[0]
    prior = stmts_desc[1:]
    limit = float(customer.credit_limit)

    candidates = [
        check_f01_overpayment(latest, limit, rules["F01"]),
        check_f02_bill_spike(latest, prior, limit, rules["F02"]),
        check_f03_over_limit(latest, limit, rules["F03"]),
        check_f04_maxed_no_payment(stmts_desc, limit, rules["F04"]),
        check_f05_minimum_only_streak(stmts_desc, rules["F05"]),
        check_f06_payment_no_bill(latest),
        check_f07_status_jump(latest, prior, rules["F07"]),
    ]

    existing_codes = set(
        db.scalars(
            select(Flag.flag_code).where(
                Flag.customer_id == customer.id,
                Flag.statement_id == latest.id,
            )
        ).all()
    )

    created: List[Flag] = []
    for item in candidates:
        if item is None:
            continue
        code, severity, detail = item
        if code in existing_codes:
            continue
        flag = Flag(
            customer_id=customer.id,
            statement_id=latest.id,
            flag_code=code,
            severity=severity,
            detail=detail,
            status="open",
        )
        db.add(flag)
        created.append(flag)
        existing_codes.add(code)

    if created:
        db.flush()
    return created
