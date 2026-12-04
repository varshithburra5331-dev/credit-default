"""
tests/test_journey.py - Tests for Credit Health Journey levels, streaks, badges,
and zero raw risk probabilities/points.
"""

import json
from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient

from app.main import app
from app.models import Statement
from app.services.journey import (
    compute_on_time_streak,
    evaluate_badges,
    load_journey_config,
    map_level,
)

client = TestClient(app)


def _stmt(m: int, bill: float, paid: float, status: int) -> Statement:
    return Statement(
        customer_id=1001,
        statement_month=date(2026, m, 1),
        bill_amount=Decimal(str(bill)),
        amount_paid=Decimal(str(paid)),
        pay_status=status,
    )


def test_level_mapping_and_streak_edge_cases():
    """Verify level mapping for every band/decision and streak edge cases."""
    cfg = load_journey_config()
    assert map_level("LOW", "ELIGIBLE", cfg)["name"] == "Prime"
    assert map_level("LOW", "REVIEW", cfg)["name"] == "Strong"
    assert map_level("MEDIUM", "REVIEW", cfg)["name"] == "Steady"
    assert map_level("HIGH", "NOT ELIGIBLE", cfg)["name"] == "Rebuilding"

    # Streak edge cases: no on-time months, all on-time, partial streak
    assert compute_on_time_streak([_stmt(6, 1000, 0, 1), _stmt(5, 1000, 1000, -1)]) == 0
    assert compute_on_time_streak([_stmt(m, 1000, 1000, -1) for m in (6, 5, 4, 3, 2, 1)]) == 6
    assert compute_on_time_streak([_stmt(6, 1000, 500, 0), _stmt(5, 1000, 1000, -1), _stmt(4, 1000, 0, 2)]) == 2


def test_badge_awarding_rules():
    """Verify each of the 6 badge awarding rules."""
    cfg = load_journey_config()
    stmts = [
        _stmt(6, 5000, 5000, -1),  # paid in full, improved from 1 -> -1
        _stmt(5, 5000, 0, 1),
        _stmt(4, 5000, 5000, -1),
        _stmt(3, 5000, 5000, -1),
        _stmt(2, 5000, 5000, -1),
        _stmt(1, 5000, 5000, -1),
    ]
    badges = {
        b["id"]: b["earned"]
        for b in evaluate_badges(stmts, streak=1, usage_pct=15.0, decision="ELIGIBLE", cfg=cfg)
    }
    assert badges["first_on_time"] is True
    assert badges["streak_3"] is False
    assert badges["low_usage"] is True
    assert badges["paid_in_full"] is True
    assert badges["back_on_track"] is True
    assert badges["eligible"] is True


def test_journey_api_no_probabilities_or_points_and_unknown_id():
    """Verify /journey works for LOW/MEDIUM/HIGH, has no risk % or points, and 404s cleanly."""
    assert client.get("/api/customers/999999/journey").status_code == 404

    for cid in (1001, 1021, 1041):
        r = client.get(f"/api/customers/{cid}/journey")
        assert r.status_code == 200
        data = r.json()
        blob = json.dumps(data).lower()

        assert "risk_probability" not in blob
        assert "risk_percent" not in blob
        assert "impact_points" not in blob
        assert "points" not in blob
        assert data["level"]["name"] in ("Rebuilding", "Steady", "Strong", "Prime")
        assert len(data["badges"]) == 6
        assert len(data["tips"]) == 3
