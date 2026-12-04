"""
tests/test_api_core.py - FastAPI TestClient tests for core customer & assessment APIs.
"""

import re
from fastapi.testclient import TestClient
import pytest

from app.db import SessionLocal
from app.main import app
from app.models import Assessment, Customer
from app.services import scoring

client = TestClient(app)


def test_health_model_info_and_reason_codes():
    """Verify system endpoints return expected structures."""
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    r_info = client.get("/api/model-info")
    assert r_info.status_code == 200
    assert "threshold" in r_info.json()

    r_codes = client.get("/api/reason-codes")
    assert r_codes.status_code == 200
    assert len(r_codes.json()) == 12


def test_search_customers_and_sql_injection_safety():
    """Verify search works and SQL-injection-style strings return [] safely."""
    r_ok = client.get("/api/customers?q=1001")
    assert r_ok.status_code == 200
    assert len(r_ok.json()) == 1
    assert r_ok.json()[0]["id"] == 1001

    r_all = client.get("/api/customers")
    assert r_all.status_code == 200
    assert len(r_all.json()) <= 10

    r_sqli = client.get("/api/customers", params={"q": "' OR 1=1 --"})
    assert r_sqli.status_code == 200
    assert r_sqli.json() == []


def test_unknown_customer_404_and_bad_input_422():
    """Verify 404 for unknown customer and 422 for invalid payload."""
    assert client.get("/api/customers/999999").status_code == 404
    assert client.post("/api/customers/999999/assess").status_code == 404
    assert client.get("/api/customers/999999/assessments").status_code == 404

    bad_payload = {
        "full_name": "Test User",
        "sex": 9,
        "education": 2,
        "marriage": 1,
        "age": 25,
        "credit_limit": 50000,
        "card_last4": "1234",
    }
    assert client.post("/api/customers", json=bad_payload).status_code == 422


def test_create_customer_not_enough_history_and_blocked_rule():
    """Verify <6 statements error, pay_status rule, and blocked-customer limit lock."""
    # Create a temporary blocked customer (will be deleted after test)
    payload = {
        "full_name": "Temp Blocked User",
        "city": "Pune",
        "sex": 2,
        "education": 2,
        "marriage": 2,
        "age": 30,
        "credit_limit": 100000,
        "card_last4": "9999",
        "avatar_key": "avatar-01",
        "status": "blocked",
    }
    r_create = client.post("/api/customers", json=payload)
    assert r_create.status_code == 201
    temp_id = r_create.json()["id"]

    try:
        # Fewer than 6 statements -> clear "not enough history" 422 error
        r_short = client.post(f"/api/customers/{temp_id}/assess")
        assert r_short.status_code == 422
        assert "not enough history" in r_short.json()["detail"].lower()

        # Add 6 clean statements (paid in full -> pay_status -1)
        for month in ("2026-01-01", "2026-02-01", "2026-03-01", "2026-04-01", "2026-05-01", "2026-06-01"):
            r_stmt = client.post(
                f"/api/customers/{temp_id}/statements",
                json={"statement_month": month, "bill_amount": 5000, "amount_paid": 5000},
            )
            assert r_stmt.status_code == 201
            assert r_stmt.json()["pay_status"] == -1

        r_assess = client.post(f"/api/customers/{temp_id}/assess")
        assert r_assess.status_code == 200
        body = r_assess.json()
        assert body["decision"] != "ELIGIBLE"
        assert body["suggested_limit"] == 100000.0
    finally:
        # Clean up temporary customer so seeded count remains 60
        db = SessionLocal()
        try:
            cust = db.get(Customer, temp_id)
            if cust:
                db.delete(cust)
                db.commit()
        finally:
            db.close()


def test_assess_fairness_and_parity_for_three_seeded_customers():
    """
    Verify /assess reason codes never mention demographics and risk_probability
    matches direct model scoring on the original dataset inputs for 3 customers.
    """
    forbidden_terms = ("sex", "gender", "male", "female", "education", "marital", "marriage", "age")
    test_ids = [1001, 1021, 1041]  # one from each seeded risk band

    for cid in test_ids:
        db = SessionLocal()
        try:
            before_max_id = (
                db.query(Assessment.id)
                .filter(Assessment.customer_id == cid)
                .order_by(Assessment.id.desc())
                .limit(1)
                .scalar()
                or 0
            )
        finally:
            db.close()

        r_assess = client.post(f"/api/customers/{cid}/assess")
        assert r_assess.status_code == 200
        data = r_assess.json()

        assert "engineered_metrics" in data
        assert len(data["engineered_metrics"]) == 6
        assert len(data["reason_codes"]) > 0

        for rc in data["reason_codes"]:
            combined = f"{rc['title']} {rc['analyst_text']} {rc['customer_text']}".lower()
            for term in forbidden_terms:
                assert not re.search(rf"\b{term}\b", combined), (
                    f"Demographic term '{term}' leaked into {rc}"
                )

        # Parity check against baseline snapshot inputs, then clean up test-created row
        db = SessionLocal()
        try:
            first_assess = (
                db.query(Assessment)
                .filter(Assessment.customer_id == cid)
                .order_by(Assessment.id.asc())
                .first()
            )
            orig_inputs = first_assess.snapshot["inputs"]
            direct_prob = scoring.risk_of(orig_inputs)
            assert data["risk_probability"] == pytest.approx(direct_prob, abs=1e-4)

            # Remove the assessment created by this test so seeded counts stay clean
            db.query(Assessment).filter(
                Assessment.customer_id == cid, Assessment.id > before_max_id
            ).delete()
            db.commit()
        finally:
            db.close()
