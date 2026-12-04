"""
tests/test_settings.py - Tests for Settings validation, live impact on assess/cost-view,
reset to defaults, views.json structure, and add-customer validation.
"""

import json
from fastapi.testclient import TestClient

from app.config import BASE_DIR
from app.db import SessionLocal
from app.main import app
from app.models import Assessment, Customer

client = TestClient(app)


def test_views_json_defines_all_three_views():
    """Verify config/views.json defines Credit Analyst, Customer, and Admin links."""
    with open(BASE_DIR / "config" / "views.json", encoding="utf-8") as f:
        cfg = json.load(f)
    by_id = {v["id"]: v for v in cfg["views"]}
    assert set(by_id.keys()) == {"analyst", "customer", "admin"}
    assert len(by_id["analyst"]["links"]) >= 4
    assert by_id["customer"]["links"][0]["href"] == "/journey.html"
    assert by_id["admin"]["links"][0]["href"] == "/settings.html"


def test_settings_validation_rejects_out_of_range():
    """PUT /api/settings/{key} rejects invalid ranges with 422."""
    assert client.put("/api/settings/minimum_due_percent", json={"value": 150}).status_code == 422
    assert client.put("/api/settings/risk_bands", json={"value": {"threshold": 0.2, "low_cutoff": 0.4}}).status_code == 422
    assert client.put("/api/settings/cost_model", json={"value": {"fn": -1, "fp": 1, "unit_value": 1000}}).status_code == 422
    assert client.put(
        "/api/settings/eligibility_policy",
        json={"value": {"max_months_late": 0, "max_utilization": 0.8, "severe_pay_status": 2, "increase_percent": -5}},
    ).status_code == 422


def test_changing_settings_impacts_assess_and_cost_view_then_resets():
    """Verify changing increase_percent & cost_model affects next call, and reset restores defaults."""
    # 1. Change increase_percent to 50% and verify customer 1001 suggested_limit increases
    r_upd = client.put(
        "/api/settings/eligibility_policy",
        json={"value": {"max_months_late": 0, "max_utilization": 0.8, "severe_pay_status": 2, "increase_percent": 50}},
    )
    assert r_upd.status_code == 200

    db = SessionLocal()
    try:
        before_max = db.query(Assessment.id).filter(Assessment.customer_id == 1001).order_by(Assessment.id.desc()).limit(1).scalar() or 0
    finally:
        db.close()

    r_assess = client.post("/api/customers/1001/assess")
    assert r_assess.status_code == 200
    assert r_assess.json()["decision"] == "ELIGIBLE"
    # Customer 1001 limit * 1.50
    cust = client.get("/api/customers/1001").json()
    assert r_assess.json()["suggested_limit"] == round(cust["credit_limit"] * 1.50, 2)

    # Reset eligibility_policy & clean up test assessment
    assert client.post("/api/settings/eligibility_policy/reset").status_code == 200
    db = SessionLocal()
    try:
        db.query(Assessment).filter(Assessment.customer_id == 1001, Assessment.id > before_max).delete()
        db.commit()
    finally:
        db.close()

    # 2. Change cost_model to flip recommendation for MEDIUM-risk customer 1021
    cv_default = client.get("/api/customers/1021/cost-view").json()
    assert cv_default["recommendation"] == "Flag / Review"

    assert client.put(
        "/api/settings/cost_model",
        json={"value": {"fn": 1, "fp": 10, "unit_value": 1000}},
    ).status_code == 200
    cv_flipped = client.get("/api/customers/1021/cost-view").json()
    assert cv_flipped["recommendation"] == "Approve"

    # Reset cost_model back to defaults (5:1)
    r_reset = client.post("/api/settings/cost_model/reset")
    assert r_reset.status_code == 200
    assert r_reset.json()["setting_value"]["fn"] == 5


def test_add_customer_validation_and_creation():
    """Verify add-customer rejects invalid card_last4/age and creates valid customer."""
    bad = {
        "full_name": "Bad Card",
        "sex": 1, "education": 2, "marriage": 1, "age": 12,
        "credit_limit": 50000, "card_last4": "12",
    }
    assert client.post("/api/customers", json=bad).status_code == 422

    good = {
        "full_name": "Settings Test User",
        "city": "Bengaluru",
        "sex": 2, "education": 1, "marriage": 2, "age": 27,
        "credit_limit": 70000, "card_last4": "9876", "avatar_key": "avatar-05",
    }
    r_ok = client.post("/api/customers", json=good)
    assert r_ok.status_code == 201
    cid = r_ok.json()["id"]

    db = SessionLocal()
    try:
        cust = db.get(Customer, cid)
        if cust:
            db.delete(cust)
            db.commit()
    finally:
        db.close()
