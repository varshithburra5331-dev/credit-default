"""
tests/test_statements_tracking.py - Unit & API tests for pay_status derivation,
duplicate/future month rejection, and end-to-end risk increase after late statement.
"""

from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Customer
from app.services.derive import derive_pay_status, format_pay_status

client = TestClient(app)


def test_derive_pay_status_all_branches():
    """Verify every branch of the PAY STATUS RULE."""
    assert derive_pay_status(bill_amount=0, amount_paid=0, minimum_due_percent=5, prev_status=0) == -2
    assert derive_pay_status(bill_amount=-150, amount_paid=0, minimum_due_percent=5, prev_status=1) == -2
    assert derive_pay_status(bill_amount=10000, amount_paid=10000, minimum_due_percent=5, prev_status=2) == -1
    assert derive_pay_status(bill_amount=10000, amount_paid=500, minimum_due_percent=5, prev_status=2) == 0
    assert derive_pay_status(bill_amount=10000, amount_paid=100, minimum_due_percent=5, prev_status=-1) == 1
    assert derive_pay_status(bill_amount=10000, amount_paid=0, minimum_due_percent=5, prev_status=2) == 3
    assert derive_pay_status(bill_amount=10000, amount_paid=0, minimum_due_percent=5, prev_status=9) == 9

    assert format_pay_status(-2) == "No bill / credit"
    assert format_pay_status(-1) == "Paid in full"
    assert format_pay_status(0) == "Minimum paid"
    assert format_pay_status(1) == "1 month late"
    assert format_pay_status(3) == "3 months late"


def test_duplicate_and_future_month_rejection_and_late_risk_increase():
    """Record 6 clean months, reject duplicate/future months, then record a late month and check risk rises."""
    r_create = client.post(
        "/api/customers",
        json={
            "full_name": "Tracking Test Customer",
            "city": "Chennai",
            "sex": 1,
            "education": 2,
            "marriage": 2,
            "age": 32,
            "credit_limit": 50000,
            "card_last4": "7711",
            "avatar_key": "avatar-02",
        },
    )
    assert r_create.status_code == 201
    cid = r_create.json()["id"]

    try:
        # 6 clean paid-in-full months
        for m in ("2026-01-01", "2026-02-01", "2026-03-01", "2026-04-01", "2026-05-01", "2026-06-01"):
            r_stmt = client.post(
                f"/api/customers/{cid}/statements",
                json={"statement_month": m, "bill_amount": 5000, "amount_paid": 5000},
            )
            assert r_stmt.status_code == 201
            assert r_stmt.json()["pay_status"] == -1
            assert r_stmt.json()["pay_status_label"] == "Paid in full"

        # Duplicate month rejected clearly
        r_dup = client.post(
            f"/api/customers/{cid}/statements",
            json={"statement_month": "2026-06-01", "bill_amount": 5000, "amount_paid": 5000},
        )
        assert r_dup.status_code == 422
        assert "already exists" in r_dup.json()["detail"].lower()

        # Future month rejected clearly
        r_fut = client.post(
            f"/api/customers/{cid}/statements",
            json={"statement_month": "2099-01-01", "bill_amount": 5000, "amount_paid": 5000},
        )
        assert r_fut.status_code == 422
        assert "future" in r_fut.json()["detail"].lower()

        # > 20x credit_limit (limit=50,000 -> max 1,000,000) rejected clearly
        r_huge_bill = client.post(
            f"/api/customers/{cid}/statements",
            json={"statement_month": "2026-07-01", "bill_amount": 1500000, "amount_paid": 0},
        )
        assert r_huge_bill.status_code == 422
        assert "20x" in r_huge_bill.json()["detail"].lower()

        r_huge_paid = client.post(
            f"/api/customers/{cid}/statements",
            json={"statement_month": "2026-07-01", "bill_amount": 5000, "amount_paid": 1500000},
        )
        assert r_huge_paid.status_code == 422
        assert "20x" in r_huge_paid.json()["detail"].lower()

        # Baseline assessment
        r_base = client.post(f"/api/customers/{cid}/assess")
        assert r_base.status_code == 200
        base_prob = r_base.json()["risk_probability"]

        # Record a late, high-utilization statement with a mid-month date -> normalized to 2026-07-01
        r_late = client.post(
            f"/api/customers/{cid}/statements",
            json={"statement_month": "2026-07-19", "bill_amount": 48000, "amount_paid": 0},
        )
        assert r_late.status_code == 201
        assert r_late.json()["statement_month"] == "2026-07-01"
        assert r_late.json()["pay_status"] == 1
        assert r_late.json()["pay_status_label"] == "1 month late"

        # Re-assess and verify risk probability increased
        r_after = client.post(f"/api/customers/{cid}/assess")
        assert r_after.status_code == 200
        assert r_after.json()["risk_probability"] > base_prob
    finally:
        db = SessionLocal()
        try:
            cust = db.get(Customer, cid)
            if cust:
                db.delete(cust)
                db.commit()
        finally:
            db.close()
