"""Tests for Part A (consecutive customer IDs) and Part B (edit/delete on credit_tracker_test)."""

from datetime import date
from fastapi.testclient import TestClient
from sqlalchemy import text

import app.db as app_db
from app.main import app

client = TestClient(app)


def _create_customer_payload(name: str, credit_limit: float = 5000.0) -> dict:
    return {
        "full_name": name,
        "email": f"{name.lower().replace(' ', '.')}@example.com",
        "phone": "+91-98000-11223",
        "city": "Pune",
        "card_last4": "4242",
        "sex": 1,
        "education": 2,
        "marriage": 2,
        "age": 31,
        "credit_limit": credit_limit,
    }


def _add_six_statements(customer_id: int, late: bool = False) -> list[dict]:
    months = ["2025-10-01", "2025-11-01", "2025-12-01", "2026-01-01", "2026-02-01", "2026-03-01"]
    created = []
    for m in months:
        resp = client.post(
            f"/api/customers/{customer_id}/statements",
            json={
                "statement_month": m,
                "bill_amount": 1000.0,
                "amount_paid": 0.0 if late else 1000.0,
            },
        )
        assert resp.status_code == 201, resp.text
        created.append(resp.json())
    return created


def test_consecutive_ids_after_1060():
    """Part A: Creating 2 customers on fresh seed gives consecutive IDs 1061 and 1062."""
    r1 = client.post("/api/customers", json=_create_customer_payload("Test User One"))
    assert r1.status_code == 201, r1.text
    r2 = client.post("/api/customers", json=_create_customer_payload("Test User Two"))
    assert r2.status_code == 201, r2.text

    id1 = r1.json()["id"]
    id2 = r2.json()["id"]
    assert id1 == 1061
    assert id2 == 1062

    # Clean up so subsequent tests start cleanly if needed
    assert client.delete(f"/api/customers/{id2}").status_code == 204
    assert client.delete(f"/api/customers/{id1}").status_code == 204


def test_update_customer_and_seeded_protection():
    """Part B: Updating a new customer works & re-assesses on limit change; 1001 returns 403."""
    r = client.post("/api/customers", json=_create_customer_payload("Editable User", credit_limit=4000.0))
    assert r.status_code == 201
    cid = r.json()["id"]
    _add_six_statements(cid, late=False)

    before_assess = client.get(f"/api/customers/{cid}/assessments").json()
    before_count = len(before_assess)

    # Update profile + credit_limit -> triggers new assessment
    upd = client.put(
        f"/api/customers/{cid}",
        json=_create_customer_payload("Editable User Updated", credit_limit=9000.0),
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["full_name"] == "Editable User Updated"
    assert float(upd.json()["credit_limit"]) == 9000.0

    after_assess = client.get(f"/api/customers/{cid}/assessments").json()
    assert len(after_assess) == before_count + 1

    # Seeded customer 1001 is protected
    seeded_upd = client.put("/api/customers/1001", json=_create_customer_payload("Hack Seeded"))
    assert seeded_upd.status_code == 403

    assert client.delete(f"/api/customers/{cid}").status_code == 204


def test_delete_customer_cascade_and_seeded_protection():
    """Part B: Deleting a new customer removes statements, assessments, flags; 1001 returns 403."""
    assert client.delete("/api/customers/1001").status_code == 403

    r = client.post("/api/customers", json=_create_customer_payload("Delete Target", credit_limit=2000.0))
    assert r.status_code == 201
    cid = r.json()["id"]
    _add_six_statements(cid, late=True)

    del_resp = client.delete(f"/api/customers/{cid}")
    assert del_resp.status_code == 204

    with app_db.SessionLocal() as db:
        assert db.execute(text("SELECT COUNT(*) FROM customers WHERE id = :cid"), {"cid": cid}).scalar() == 0
        assert db.execute(text("SELECT COUNT(*) FROM statements WHERE customer_id = :cid"), {"cid": cid}).scalar() == 0
        assert db.execute(text("SELECT COUNT(*) FROM assessments WHERE customer_id = :cid"), {"cid": cid}).scalar() == 0
        assert db.execute(text("SELECT COUNT(*) FROM flags WHERE customer_id = :cid"), {"cid": cid}).scalar() == 0


def test_unknown_id_404_and_20x_limit_422():
    """Part B: Unknown id returns 404; 20x credit limit violation returns 422."""
    assert client.put("/api/customers/999999", json=_create_customer_payload("Nobody")).status_code == 404
    assert client.delete("/api/customers/999999").status_code == 404

    r = client.post("/api/customers", json=_create_customer_payload("Limit Check", credit_limit=1000.0))
    assert r.status_code == 201
    cid = r.json()["id"]
    stmts = _add_six_statements(cid, late=False)
    stmt_id = stmts[0]["id"]

    # 20x limit = 20,000.0 -> 25,000.0 must return 422
    bad_stmt = client.put(
        f"/api/customers/{cid}/statements/{stmt_id}",
        json={"statement_month": "2026-03-01", "bill_amount": 25000.0, "amount_paid": 0.0},
    )
    assert bad_stmt.status_code == 422

    # Future month must also return 422
    next_year = date.today().year + 1
    future_stmt = client.put(
        f"/api/customers/{cid}/statements/{stmt_id}",
        json={"statement_month": f"{next_year}-05-01", "bill_amount": 500.0, "amount_paid": 500.0},
    )
    assert future_stmt.status_code == 422

    assert client.delete(f"/api/customers/{cid}").status_code == 204


def test_edit_and_delete_statement_recomputes_pay_status_and_handles_under_six():
    """Part B: Editing a statement updates pay_status + assessment; <6 statements returns no 500."""
    r = client.post("/api/customers", json=_create_customer_payload("Statement Editor", credit_limit=5000.0))
    assert r.status_code == 201
    cid = r.json()["id"]
    stmts = _add_six_statements(cid, late=False)

    # Pick the oldest statement (2025-10-01) and make it unpaid -> pay_status increases across subsequent months
    oldest = sorted(stmts, key=lambda s: s["statement_month"])[0]
    before_assess_count = len(client.get(f"/api/customers/{cid}/assessments").json())

    upd = client.put(
        f"/api/customers/{cid}/statements/{oldest['id']}",
        json={"statement_month": "2025-10-01", "bill_amount": 2500.0, "amount_paid": 0.0},
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["pay_status"] >= 1

    after_assess_count = len(client.get(f"/api/customers/{cid}/assessments").json())
    assert after_assess_count == before_assess_count + 1

    # Delete 1 statement so 5 remain -> must not 500 and must report not enough history
    del_stmt = client.delete(f"/api/customers/{cid}/statements/{oldest['id']}")
    assert del_stmt.status_code == 200, del_stmt.text
    body = del_stmt.json()
    assert body["deleted"] is True
    assert body["remaining_statements"] == 5
    assert "not enough history" in body["message"].lower()

    assert client.delete(f"/api/customers/{cid}").status_code == 204
