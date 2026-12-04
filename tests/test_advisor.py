"""
tests/test_advisor.py - Tests for Path-to-Eligibility Advisor (in-memory only, no DB writes).
"""

import re
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import SessionLocal
from app.main import app
from app.models import Assessment, Customer, Flag, ReasonCode, Setting, Statement

client = TestClient(app)


def _table_counts() -> dict:
    db = SessionLocal()
    try:
        return {
            "customers": db.scalar(select(func.count(Customer.id))),
            "statements": db.scalar(select(func.count(Statement.id))),
            "assessments": db.scalar(select(func.count(Assessment.id))),
            "reason_codes": db.scalar(select(func.count(ReasonCode.code))),
            "flags": db.scalar(select(func.count(Flag.id))),
            "settings": db.scalar(select(func.count(Setting.setting_key))),
        }
    finally:
        db.close()


def test_advisor_high_risk_eligible_no_db_writes_and_fairness():
    """Verify HIGH & ELIGIBLE advisor responses, risk reduction, zero DB writes, and no demographics."""
    counts_before = _table_counts()

    # 1. HIGH-risk customer (1041)
    r_high = client.get("/api/customers/1041/advisor")
    assert r_high.status_code == 200
    high_data = r_high.json()
    assert high_data["disclaimer"] == "Model-based estimate, not a guarantee."
    assert len(high_data["projections"]) == high_data["horizon_months"]
    assert high_data["earliest_eligible_month"] is not None or "not within" in high_data["status_message"].lower()

    # 2. ELIGIBLE customer (find one from seeded assessments or 1001)
    db = SessionLocal()
    try:
        elig_cid = db.scalar(
            select(Assessment.customer_id).where(Assessment.decision == "ELIGIBLE").limit(1)
        )
    finally:
        db.close()
    assert elig_cid is not None

    r_elig = client.get(f"/api/customers/{elig_cid}/advisor")
    assert r_elig.status_code == 200
    elig_data = r_elig.json()
    assert elig_data["already_eligible"] is True
    assert "stay eligible" in elig_data["status_message"].lower()

    # 3. Customer with late payments has projected risk <= today's risk after good behaviour
    assert high_data["projections"][-1]["risk_percent"] <= high_data["current_risk_percent"]

    # 4. Fairness: plan & blockers never mention demographics
    forbidden = ("sex", "gender", "male", "female", "education", "marital", "marriage", "age")
    for payload in (high_data, elig_data):
        text_blob = " ".join(
            [payload["status_message"], payload["immediate_step"]["summary"]]
            + payload["plan_steps"]
            + payload["blockers"]
        ).lower()
        for term in forbidden:
            assert not re.search(rf"\b{term}\b", text_blob), f"Demographic term '{term}' leaked"

    # 5. Zero database writes across all 6 tables
    counts_after = _table_counts()
    assert counts_after == counts_before
