"""
tests/test_watchlist.py - Unit & E2E tests for the Rising-Risk Watchlist.
"""

from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Customer, Statement
from app.services.watchlist import DEFAULT_WATCHLIST_WEIGHTS, score_customer_momentum

client = TestClient(app)


def _stmt(month: date, bill: float, paid: float, status: int) -> Statement:
    return Statement(
        customer_id=1001,
        statement_month=month,
        bill_amount=Decimal(str(bill)),
        amount_paid=Decimal(str(paid)),
        pay_status=status,
    )


def test_watchlist_components_and_weight_sensitivity():
    """Verify worsening status & falling payments raise score, improving lowers it, and weights matter."""
    # Neutral baseline: 6 identical clean months
    neutral_stmts = [_stmt(date(2026, m, 1), 10000, 10000, -1) for m in (6, 5, 4, 3, 2, 1)]
    s_neutral, tier_n, _, _ = score_customer_momentum(neutral_stmts, 50000, [], DEFAULT_WATCHLIST_WEIGHTS)
    assert tier_n == "Stable"
    assert 40.0 < s_neutral < 60.0

    # Worsening payment status raises score
    worse_status_stmts = [
        _stmt(date(2026, 6, 1), 10000, 0, 3),
        _stmt(date(2026, 5, 1), 10000, 10000, -1),
        _stmt(date(2026, 4, 1), 10000, 10000, -1),
        _stmt(date(2026, 3, 1), 10000, 10000, -1),
        _stmt(date(2026, 2, 1), 10000, 10000, -1),
        _stmt(date(2026, 1, 1), 10000, 10000, -1),
    ]
    s_worse, _, _, _ = score_customer_momentum(worse_status_stmts, 50000, [], DEFAULT_WATCHLIST_WEIGHTS)
    assert s_worse > s_neutral

    # Falling payments raise score
    falling_pay_stmts = [
        _stmt(date(2026, 6, 1), 10000, 500, 0),
        _stmt(date(2026, 5, 1), 10000, 500, 0),
        _stmt(date(2026, 4, 1), 10000, 500, 0),
        _stmt(date(2026, 3, 1), 10000, 10000, -1),
        _stmt(date(2026, 2, 1), 10000, 10000, -1),
        _stmt(date(2026, 1, 1), 10000, 10000, -1),
    ]
    s_falling, _, _, _ = score_customer_momentum(falling_pay_stmts, 50000, [], DEFAULT_WATCHLIST_WEIGHTS)
    assert s_falling > s_neutral

    # Improving behaviour lowers score
    improving_stmts = [
        _stmt(date(2026, 6, 1), 3000, 12000, -1),
        _stmt(date(2026, 5, 1), 4000, 12000, -1),
        _stmt(date(2026, 4, 1), 5000, 12000, -1),
        _stmt(date(2026, 3, 1), 40000, 2000, 2),
        _stmt(date(2026, 2, 1), 42000, 2000, 2),
        _stmt(date(2026, 1, 1), 45000, 2000, 2),
    ]
    s_imp, tier_i, _, _ = score_customer_momentum(improving_stmts, 50000, [], DEFAULT_WATCHLIST_WEIGHTS)
    assert s_imp < s_neutral
    assert tier_i == "Improving"

    # Changing weights changes the score
    status_heavy = {"status_worsening": 0.90, "usage_growth": 0.05, "payment_decline": 0.05, "risk_change": 0.0}
    s_heavy, _, _, _ = score_customer_momentum(worse_status_stmts, 50000, [], status_heavy)
    assert s_heavy != s_worse
    assert s_heavy > s_worse


def test_e2e_late_unpaid_statement_moves_customer_up_watchlist():
    """Recording a late unpaid statement moves a clean customer up the watchlist."""
    r_create = client.post(
        "/api/customers",
        json={
            "full_name": "Watchlist E2E Customer",
            "city": "Hyderabad",
            "sex": 1,
            "education": 1,
            "marriage": 2,
            "age": 35,
            "credit_limit": 50000,
            "card_last4": "3312",
            "avatar_key": "avatar-06",
        },
    )
    assert r_create.status_code == 201
    cid = r_create.json()["id"]

    try:
        for m in ("2026-01-01", "2026-02-01", "2026-03-01", "2026-04-01", "2026-05-01", "2026-06-01"):
            assert client.post(
                f"/api/customers/{cid}/statements",
                json={"statement_month": m, "bill_amount": 5000, "amount_paid": 5000},
            ).status_code == 201

        assert client.post(f"/api/customers/{cid}/assess").status_code == 200

        wl_before = client.get("/api/watchlist").json()["items"]
        pos_before = next(i for i, x in enumerate(wl_before) if x["customer_id"] == cid)
        score_before = wl_before[pos_before]["score"]

        # Record a late, unpaid, high-usage statement and re-assess
        assert client.post(
            f"/api/customers/{cid}/statements",
            json={"statement_month": "2026-07-01", "bill_amount": 48000, "amount_paid": 0},
        ).status_code == 201
        assert client.post(f"/api/customers/{cid}/assess").status_code == 200

        wl_after = client.get("/api/watchlist").json()["items"]
        pos_after = next(i for i, x in enumerate(wl_after) if x["customer_id"] == cid)
        score_after = wl_after[pos_after]["score"]

        assert score_after > score_before
        assert pos_after < pos_before
    finally:
        db = SessionLocal()
        try:
            cust = db.get(Customer, cid)
            if cust:
                db.delete(cust)
                db.commit()
        finally:
            db.close()
