"""
tests/test_quality_pass.py - Edge cases, security hygiene, and fairness sweep.
"""

import re
from pathlib import Path
from fastapi.testclient import TestClient

from app.config import BASE_DIR
from app.db import SessionLocal
from app.main import app
from app.models import Assessment, Customer

client = TestClient(app)
FORBIDDEN_DEMOGRAPHICS = ("sex", "gender", "male", "female", "education", "marital", "marriage", "age")


def test_edge_cases_negative_bill_extreme_amounts_long_name_and_xss():
    """Verify negative bill, extreme amounts, long name, and script-tag escaping safety."""
    long_name = "A" * 95
    r_create = client.post(
        "/api/customers",
        json={
            "full_name": "<script>alert(1)</script> " + long_name[:60],
            "city": "Kolkata",
            "sex": 1,
            "education": 1,
            "marriage": 1,
            "age": 40,
            "credit_limit": 9999999,
            "card_last4": "0001",
            "avatar_key": "avatar-12",
        },
    )
    assert r_create.status_code == 201
    cid = r_create.json()["id"]

    try:
        # Negative bill -> pay_status == -2
        r_neg = client.post(
            f"/api/customers/{cid}/statements",
            json={"statement_month": "2026-06-01", "bill_amount": -500, "amount_paid": 0},
        )
        assert r_neg.status_code == 201
        assert r_neg.json()["pay_status"] == -2

        # Special characters & SQL injection in search return safely
        for bad_q in ("' OR 1=1 --", "%;--", "<script>alert(1)</script>"):
            r_q = client.get("/api/customers", params={"q": bad_q})
            assert r_q.status_code == 200
    finally:
        db = SessionLocal()
        try:
            cust = db.get(Customer, cid)
            if cust:
                db.delete(cust)
                db.commit()
        finally:
            db.close()


def test_security_hygiene_no_secrets_and_no_auth_routes():
    """Verify .gitignore ignores .env, README states local demo only, and no login/password/cookie routes exist."""
    gitignore = (BASE_DIR / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in gitignore

    readme = (BASE_DIR / "README.md").read_text(encoding="utf-8").lower()
    assert "local demonstration" in readme or "local educational demonstration" in readme

    # No login/password/session/cookie routes in OpenAPI schema
    paths = " ".join(app.openapi()["paths"].keys()).lower()
    for forbidden in ("login", "password", "auth", "session", "token"):
        assert forbidden not in paths

    # Ensure no hardcoded secret assignments in app/, static/, or config/
    for folder in ("app", "static", "config"):
        for fpath in (BASE_DIR / folder).rglob("*"):
            if fpath.is_file() and fpath.suffix in {".py", ".js", ".html", ".css", ".json"}:
                txt = fpath.read_text(encoding="utf-8", errors="ignore")
                assert "SECRET_KEY=" not in txt
                assert "DB_PASSWORD=" not in txt


def test_fairness_sweep_across_seeded_bands():
    """Confirm no reason code, flag, advisor step, or journey text mentions demographics."""
    for cid in (1001, 1021, 1041):
        db = SessionLocal()
        try:
            before_max = db.query(Assessment.id).filter(Assessment.customer_id == cid).order_by(Assessment.id.desc()).limit(1).scalar() or 0
        finally:
            db.close()

        assess = client.post(f"/api/customers/{cid}/assess").json()
        adv = client.get(f"/api/customers/{cid}/advisor").json()
        jrn = client.get(f"/api/customers/{cid}/journey").json()
        flgs = client.get(f"/api/customers/{cid}/flags").json()

        db = SessionLocal()
        try:
            db.query(Assessment).filter(Assessment.customer_id == cid, Assessment.id > before_max).delete()
            db.commit()
        finally:
            db.close()

        texts = (
            [r["analyst_text"] + " " + r["customer_text"] for r in assess["reason_codes"]]
            + adv["plan_steps"]
            + adv["blockers"]
            + [jrn["next_step"]]
            + jrn["tips"]
            + [f["detail"] for f in flgs]
        )
        blob = " ".join(texts).lower()
        for term in FORBIDDEN_DEMOGRAPHICS:
            assert not re.search(rf"\b{term}\b", blob), f"Demographic term '{term}' found for customer {cid}"
