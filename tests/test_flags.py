"""
tests/test_flags.py - Unit & E2E tests for F01-F07 review flags, deduplication,
required review note, neutral wording, and statement-triggered flagging.
"""

from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Customer, Statement
from app.services import flags as flag_svc

client = TestClient(app)


def _stmt(month: date, bill: float, paid: float, status: int, sid: int = 1) -> Statement:
    return Statement(
        id=sid,
        customer_id=1001,
        statement_month=month,
        bill_amount=Decimal(str(bill)),
        amount_paid=Decimal(str(paid)),
        pay_status=status,
    )


def test_f01_through_f07_unit_triggers_and_non_triggers():
    """Each rule F01-F07 triggers when condition met and stays None below threshold."""
    rules = flag_svc.DEFAULT_FLAG_RULES
    limit = 50000.0

    # F01: payment >= 3x bill and >= 20% of limit (10,000)
    assert flag_svc.check_f01_overpayment(_stmt(date(2026, 6, 1), 4000, 15000, -1), limit, rules["F01"]) is not None
    assert flag_svc.check_f01_overpayment(_stmt(date(2026, 6, 1), 4000, 4000, -1), limit, rules["F01"]) is None

    # F02: bill >= 3x recent avg and >= 50% of limit (25,000)
    prior = [_stmt(date(2026, 5, 1), 5000, 5000, -1), _stmt(date(2026, 4, 1), 5000, 5000, -1)]
    assert flag_svc.check_f02_bill_spike(_stmt(date(2026, 6, 1), 30000, 0, 0), prior, limit, rules["F02"]) is not None
    assert flag_svc.check_f02_bill_spike(_stmt(date(2026, 6, 1), 10000, 0, 0), prior, limit, rules["F02"]) is None

    # F03: over credit limit
    assert flag_svc.check_f03_over_limit(_stmt(date(2026, 6, 1), 55000, 0, 1), limit, rules["F03"]) is not None
    assert flag_svc.check_f03_over_limit(_stmt(date(2026, 6, 1), 45000, 0, 1), limit, rules["F03"]) is None

    # F04: maxed-out (>=95% limit) with 0 payment for 2 months
    s_max1 = _stmt(date(2026, 6, 1), 49000, 0, 2, sid=2)
    s_max2 = _stmt(date(2026, 5, 1), 48500, 0, 1, sid=1)
    assert flag_svc.check_f04_maxed_no_payment([s_max1, s_max2], limit, rules["F04"]) is not None
    assert flag_svc.check_f04_maxed_no_payment([_stmt(date(2026, 6, 1), 49000, 1000, 0), s_max2], limit, rules["F04"]) is None

    # F05: 4 consecutive months minimum-only (pay_status == 0)
    min4 = [_stmt(date(2026, m, 1), 10000, 500, 0) for m in (6, 5, 4, 3)]
    assert flag_svc.check_f05_minimum_only_streak(min4, rules["F05"]) is not None
    assert flag_svc.check_f05_minimum_only_streak(min4[:3], rules["F05"]) is None

    # F06: payment with no bill (bill <= 0 and paid > 0)
    assert flag_svc.check_f06_payment_no_bill(_stmt(date(2026, 6, 1), 0, 2500, -2)) is not None
    assert flag_svc.check_f06_payment_no_bill(_stmt(date(2026, 6, 1), 0, 0, -2)) is None

    # F07: status jump >= 3 levels
    assert flag_svc.check_f07_status_jump(_stmt(date(2026, 6, 1), 10000, 0, 3), [_stmt(date(2026, 5, 1), 10000, 500, 0)], rules["F07"]) is not None
    assert flag_svc.check_f07_status_jump(_stmt(date(2026, 6, 1), 10000, 0, 1), [_stmt(date(2026, 5, 1), 10000, 500, 0)], rules["F07"]) is None


def test_over_limit_statement_creates_flag_no_duplicates_and_review_workflow():
    """E2E: over-limit statement creates F03 flag, recheck doesn't duplicate, PATCH requires note."""
    r_create = client.post(
        "/api/customers",
        json={
            "full_name": "Flag Test Customer",
            "city": "Mumbai",
            "sex": 2,
            "education": 1,
            "marriage": 2,
            "age": 28,
            "credit_limit": 50000,
            "card_last4": "4455",
            "avatar_key": "avatar-04",
        },
    )
    assert r_create.status_code == 201
    cid = r_create.json()["id"]

    try:
        # Record an over-limit statement (60,000 > 50,000)
        r_stmt = client.post(
            f"/api/customers/{cid}/statements",
            json={"statement_month": "2026-06-01", "bill_amount": 60000, "amount_paid": 0},
        )
        assert r_stmt.status_code == 201

        r_flags = client.get(f"/api/customers/{cid}/flags")
        assert r_flags.status_code == 200
        cust_flags = r_flags.json()
        f03_list = [f for f in cust_flags if f["flag_code"] == "F03"]
        assert len(f03_list) == 1
        flag_id = f03_list[0]["id"]

        # Wording check: uses "needs review", never accusations
        for f in cust_flags:
            txt = f["detail"].lower()
            assert "needs review" in txt
            for bad in ("fraud", "criminal", "thief", "illegal"):
                assert bad not in txt

        # Running evaluate_flags_for_customer again must not duplicate F03
        db = SessionLocal()
        try:
            cust = db.get(Customer, cid)
            dup_created = flag_svc.evaluate_flags_for_customer(db, cust)
            assert dup_created == []
        finally:
            db.close()

        # Review requires a non-empty note
        r_blank = client.patch(f"/api/flags/{flag_id}", json={"status": "reviewed", "note": "   "})
        assert r_blank.status_code == 422

        # Valid review stamps reviewer & timestamp
        r_rev = client.patch(
            f"/api/flags/{flag_id}",
            headers={"X-Reviewer-Name": "Varshith"},
            json={"status": "reviewed", "note": "Verified temporary travel spend."},
        )
        assert r_rev.status_code == 200
        body = r_rev.json()
        assert body["status"] == "reviewed"
        assert body["reviewed_by"] == "Varshith"
        assert body["reviewed_at"] is not None
    finally:
        db = SessionLocal()
        try:
            cust = db.get(Customer, cid)
            if cust:
                db.delete(cust)
                db.commit()
        finally:
            db.close()
