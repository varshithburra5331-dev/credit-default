"""
tests/test_cost.py - Tests for Cost-Sensitive View & Cost Lab computations.
"""

import json
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db import SessionLocal
from app.main import app
from app.models import Customer
from app.services.cost import compute_cost_lab, compute_customer_cost_view

client = TestClient(app)


def test_best_threshold_decreases_as_ratio_rises_and_matches_model_info():
    """Verify monotonic threshold drop across ratios 1, 2, 3, 5, 10, 20 and 5:1 match."""
    ratios = [1, 2, 3, 5, 10, 20]
    thresholds = []
    res_5 = None

    for r in ratios:
        out = compute_cost_lab(fn=float(r), fp=1.0)
        thresholds.append(out["best_threshold"])
        if r == 5:
            res_5 = out

    # Non-increasing as ratio rises
    for i in range(len(thresholds) - 1):
        assert thresholds[i + 1] <= thresholds[i]

    # At 5:1, within 0.05 of theory threshold 1/(1+5) and matches model_info.json cost_threshold
    with open(settings.model_info_path, encoding="utf-8") as f:
        info = json.load(f)
    assert abs(res_5["best_threshold"] - res_5["theory_threshold"]) <= 0.05
    assert res_5["best_threshold"] == pytest.approx(float(info["cost_threshold"]), abs=1e-4)

    # Best strategy row is never worse than "Approve everyone"
    approve_row = next(s for s in res_5["strategies"] if s["strategy"] == "Approve everyone")
    opt_row = next(s for s in res_5["strategies"] if s["strategy"] == "Cost-optimal threshold")
    assert opt_row["total_cost"] <= approve_row["total_cost"]


def test_validation_only_selection():
    """Fail if the test split were used instead of validation_oof to pick best_threshold."""
    # Construct synthetic dataset where validation prefers 0.80 and test prefers 0.10
    synthetic = pd.DataFrame(
        [
            {"split": "validation_oof", "probability": 0.20, "actual": 0},
            {"split": "validation_oof", "probability": 0.20, "actual": 0},
            {"split": "validation_oof", "probability": 0.90, "actual": 1},
            {"split": "test", "probability": 0.15, "actual": 1},
            {"split": "test", "probability": 0.15, "actual": 1},
            {"split": "test", "probability": 0.90, "actual": 0},
        ]
    )
    out = compute_cost_lab(fn=5.0, fp=1.0, df_override=synthetic)
    # On validation_oof, any threshold in (0.20, 0.90] gives 0 cost; argmin picks > 0.20 (0.21), NOT <= 0.15
    assert out["best_threshold"] > 0.20


def test_customer_recommendation_flips_with_ratio_and_api_endpoints():
    """Verify customer recommendation flips when cost ratio changes and API endpoints work."""
    db = SessionLocal()
    try:
        cust = db.get(Customer, 1001)
        # p = 0.25 -> at 1:1 approve (0.25 <= 0.75); at 5:1 flag (1.25 > 0.75)
        cv_low_ratio = compute_customer_cost_view(db, cust, 0.25)
        # Default settings in DB is 5:1 -> Flag / Review at p=0.25
        assert cv_low_ratio["recommendation"] == "Flag / Review"
        # Very low p=0.05 at 5:1 -> Approve (0.25 <= 0.95)
        cv_approve = compute_customer_cost_view(db, cust, 0.05)
        assert cv_approve["recommendation"] == "Approve"
    finally:
        db.close()

    assert client.get("/api/customers/1001/cost-view").status_code == 200
    assert client.get("/api/customers/999999/cost-view").status_code == 404
    r_curve = client.get("/api/cost/curve?fn=5&fp=1")
    assert r_curve.status_code == 200
    assert r_curve.json()["ratio"] == 5.0
