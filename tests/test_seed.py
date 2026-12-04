"""
tests/test_seed.py - Verify seeded counts, constraints, and 23-input dataset parity.
"""

from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Assessment, Customer, Flag, ReasonCode, Setting, Statement
from db.seed import load_clean_dataset


def test_seeded_counts_and_tables():
    """Verify expected row counts after running python -m db.seed."""
    db = SessionLocal()
    try:
        customer_count = db.scalar(select(func.count(Customer.id)))
        statement_count = db.scalar(select(func.count(Statement.id)))
        assessment_count = db.scalar(select(func.count(Assessment.id)))
        reason_count = db.scalar(select(func.count(ReasonCode.code)))
        flag_count = db.scalar(select(func.count(Flag.id)))

        assert customer_count == 60
        assert statement_count == 360
        assert assessment_count >= 60
        assert reason_count == 12
        assert flag_count >= 0

        # At least 20 distinct customers in each risk band (LOW, MEDIUM, HIGH)
        for band in ("LOW", "MEDIUM", "HIGH"):
            band_count = db.scalar(
                select(func.count(func.distinct(Assessment.customer_id))).where(
                    Assessment.risk_band == band
                )
            )
            assert band_count == 20

        # All 7 settings keys present
        setting_keys = set(db.scalars(select(Setting.setting_key)).all())
        expected_keys = {
            "minimum_due_percent",
            "eligibility_policy",
            "cost_model",
            "advisor_config",
            "watchlist_weights",
            "flag_rules",
            "risk_bands",
        }
        assert expected_keys.issubset(setting_keys)
    finally:
        db.close()


def test_seeded_constraints():
    """Verify privacy and domain constraints on seeded rows."""
    db = SessionLocal()
    try:
        customers = db.scalars(select(Customer)).all()
        assert all(c.id >= 1001 for c in customers)
        assert all(len(c.card_last4) == 4 and c.card_last4.isdigit() for c in customers)
        assert all(c.sex in (1, 2) for c in customers)
        assert all(1 <= c.education <= 4 for c in customers)
        assert all(1 <= c.marriage <= 3 for c in customers)
        assert all(18 <= c.age <= 100 for c in customers)
        assert all(float(c.credit_limit) > 0 for c in customers)
    finally:
        db.close()


def test_five_customers_23_input_parity():
    """
    Rebuild the 23 model inputs from MySQL statements + customers for 5 seeded
    customers and assert exact parity with the original UCI .xls dataset rows.
    """
    df = load_clean_dataset()
    db = SessionLocal()
    try:
        customers = db.scalars(select(Customer).order_by(Customer.id).limit(5)).all()
        assert len(customers) == 5

        for customer in customers:
            stmts = db.scalars(
                select(Statement)
                .where(Statement.customer_id == customer.id)
                .order_by(Statement.statement_month.desc())
            ).all()
            assert len(stmts) == 6

            rebuilt = {
                "LIMIT_BAL": float(customer.credit_limit),
                "SEX": int(customer.sex),
                "EDUCATION": int(customer.education),
                "MARRIAGE": int(customer.marriage),
                "AGE": int(customer.age),
            }
            for idx, st in enumerate(stmts, start=1):
                rebuilt[f"PAY_{idx}"] = int(st.pay_status)
                rebuilt[f"BILL_AMT{idx}"] = float(st.bill_amount)
                rebuilt[f"PAY_AMT{idx}"] = float(st.amount_paid)

            # Match all 23 rebuilt inputs against the original UCI .xls dataset
            mask = (df["LIMIT_BAL"] == rebuilt["LIMIT_BAL"]) & (df["AGE"] == rebuilt["AGE"])
            for key, val in rebuilt.items():
                mask &= df[key].astype(float) == val
            assert mask.sum() >= 1, f"No exact 23-input match in dataset for customer {customer.id}"
    finally:
        db.close()

