"""
app/services/cost.py - Cost-sensitive decision view & Cost Lab computations.

All cost ratios and unit values are demo assumptions for an educational project.
"""

import json
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import BASE_DIR, settings
from app.models import Assessment, Customer, Setting, Statement

COST_CURVE_PATH = BASE_DIR / "data" / "cost_curve_data.csv"
_cached_curve_df: Optional[pd.DataFrame] = None


def load_cost_model(db: Session) -> Dict[str, float]:
    """Load `cost_model` (fn, fp, unit_value) from MySQL settings with defaults."""
    row = db.get(Setting, "cost_model")
    if row and isinstance(row.setting_value, dict):
        return {
            "fn": float(row.setting_value.get("fn", 5.0)),
            "fp": float(row.setting_value.get("fp", 1.0)),
            "unit_value": float(row.setting_value.get("unit_value", 1000.0)),
        }
    return {"fn": 5.0, "fp": 1.0, "unit_value": 1000.0}


def _load_model_thresholds() -> Tuple[float, float]:
    """Return (threshold_f1, cost_threshold) from model_info.json."""
    with open(settings.model_info_path, encoding="utf-8") as f:
        info = json.load(f)
    return float(info.get("threshold_f1", info["threshold"])), float(info.get("cost_threshold", 0.15))


def _load_curve_df() -> pd.DataFrame:
    """Load and cache data/cost_curve_data.csv."""
    global _cached_curve_df
    if _cached_curve_df is None:
        _cached_curve_df = pd.read_csv(COST_CURVE_PATH)
    return _cached_curve_df


def compute_customer_cost_view(
    db: Session, customer: Customer, risk_probability: float
) -> Dict[str, Any]:
    """Compute single-customer expected cost for Approve vs Flag/Review."""
    cm = load_cost_model(db)
    fn = cm["fn"]
    fp = cm["fp"]
    unit_value = cm["unit_value"]

    p = float(risk_probability)
    exp_approve_units = p * fn
    exp_flag_units = (1.0 - p) * fp
    recommendation = "Approve" if exp_approve_units <= exp_flag_units else "Flag / Review"
    cost_threshold = fp / (fp + fn) if (fp + fn) > 0 else 0.5
    cost_ratio = fn / fp if fp > 0 else fn

    return {
        "customer_id": customer.id,
        "risk_probability": round(p, 5),
        "risk_percent": round(p * 100, 1),
        "fn": fn,
        "fp": fp,
        "unit_value": unit_value,
        "cost_ratio": round(cost_ratio, 2),
        "cost_threshold": round(cost_threshold, 4),
        "expected_cost_approve_units": round(exp_approve_units, 3),
        "expected_cost_flag_units": round(exp_flag_units, 3),
        "expected_cost_approve_ntd": round(exp_approve_units * unit_value, 2),
        "expected_cost_flag_ntd": round(exp_flag_units * unit_value, 2),
        "recommendation": recommendation,
        "disclaimer": "Cost ratio and unit values are demo assumptions for an educational project.",
    }


def compute_portfolio_expected_cost(db: Session) -> Tuple[float, float]:
    """
    Sum over customers of: latest risk_probability * cost units of latest outstanding amount * unit_value.
    Returns (expected_cost_ntd, expected_cost_units).
    """
    cm = load_cost_model(db)
    unit_value = max(1.0, cm["unit_value"])

    customers = db.scalars(select(Customer)).all()
    total_ntd = 0.0
    for cust in customers:
        latest_a = db.scalars(
            select(Assessment)
            .where(Assessment.customer_id == cust.id)
            .order_by(Assessment.run_at.desc(), Assessment.id.desc())
            .limit(1)
        ).first()
        latest_s = db.scalars(
            select(Statement)
            .where(Statement.customer_id == cust.id)
            .order_by(Statement.statement_month.desc())
            .limit(1)
        ).first()
        if latest_a and latest_s:
            outstanding = max(0.0, float(latest_s.bill_amount) - float(latest_s.amount_paid))
            cost_units = outstanding / unit_value
            total_ntd += float(latest_a.risk_probability) * cost_units * unit_value

    return round(total_ntd, 2), round(total_ntd / unit_value, 2)


def _eval_threshold(probs: np.ndarray, y: np.ndarray, threshold: float, fn: float, fp: float) -> Dict[str, Any]:
    """Compute confusion matrix, cost, precision, and recall at a threshold."""
    pred = probs >= threshold
    tp = int(np.sum(pred & (y == 1)))
    fp_cnt = int(np.sum(pred & (y == 0)))
    fn_cnt = int(np.sum((~pred) & (y == 1)))
    tn = int(np.sum((~pred) & (y == 0)))
    total_cost = round(fp_cnt * fp + fn_cnt * fn, 2)
    cost_per_client = round(total_cost / max(1, len(y)), 4)
    precision = round(tp / (tp + fp_cnt), 4) if (tp + fp_cnt) > 0 else 0.0
    recall = round(tp / (tp + fn_cnt), 4) if (tp + fn_cnt) > 0 else 0.0
    return {
        "threshold": round(float(threshold), 4),
        "tp": tp,
        "fp": fp_cnt,
        "fn": fn_cnt,
        "tn": tn,
        "total_cost": total_cost,
        "cost_per_client": cost_per_client,
        "precision": precision,
        "recall": recall,
    }


def compute_cost_lab(
    fn: float, fp: float, df_override: Optional[pd.DataFrame] = None
) -> Dict[str, Any]:
    """
    Compute validation & test cost curves, validation-only optimal threshold,
    strategy comparisons on test split, and precision-recall curve.
    """
    df = df_override if df_override is not None else _load_curve_df()
    val_df = df[df["split"] == "validation_oof"]
    test_df = df[df["split"] == "test"]

    val_p = val_df["probability"].to_numpy(dtype=float)
    val_y = val_df["actual"].to_numpy(dtype=int)
    test_p = test_df["probability"].to_numpy(dtype=float)
    test_y = test_df["actual"].to_numpy(dtype=int)

    thresholds = np.round(np.arange(0.01, 1.00, 0.01), 2)

    # Vectorized cost per client across all thresholds
    val_pred = val_p[:, None] >= thresholds[None, :]
    val_fp = np.sum(val_pred & (val_y[:, None] == 0), axis=0)
    val_fn = np.sum((~val_pred) & (val_y[:, None] == 1), axis=0)
    val_costs = (val_fp * fp + val_fn * fn) / max(1, len(val_y))

    test_pred = test_p[:, None] >= thresholds[None, :]
    test_fp = np.sum(test_pred & (test_y[:, None] == 0), axis=0)
    test_fn = np.sum((~test_pred) & (test_y[:, None] == 1), axis=0)
    test_costs = (test_fp * fp + test_fn * fn) / max(1, len(test_y))

    # Best threshold chosen on VALIDATION ONLY
    best_idx = int(np.argmin(val_costs))
    best_threshold = float(thresholds[best_idx])

    f1_threshold, model_cost_threshold = _load_model_thresholds()
    ratio = fn / fp if fp > 0 else fn
    theory_threshold = round(1.0 / (1.0 + ratio), 4)

    curve_points: List[Dict[str, float]] = [
        {
            "threshold": float(t),
            "validation_cost_per_client": round(float(vc), 4),
            "test_cost_per_client": round(float(tc), 4),
        }
        for t, vc, tc in zip(thresholds, val_costs, test_costs)
    ]

    strategies = [
        {"strategy": "Approve everyone", **_eval_threshold(test_p, test_y, 1.01, fn, fp)},
        {"strategy": "Flag everyone", **_eval_threshold(test_p, test_y, 0.0, fn, fp)},
        {"strategy": "Threshold 0.50", **_eval_threshold(test_p, test_y, 0.50, fn, fp)},
        {"strategy": "F1 threshold", **_eval_threshold(test_p, test_y, f1_threshold, fn, fp)},
        {"strategy": "Cost-optimal threshold", **_eval_threshold(test_p, test_y, best_threshold, fn, fp)},
    ]

    approve_cost = strategies[0]["total_cost"]
    opt_cost = strategies[4]["total_cost"]
    savings_pct = round(((approve_cost - opt_cost) / approve_cost) * 100.0, 1) if approve_cost > 0 else 0.0

    # Precision-Recall curve on test split (every 3rd threshold + operating points)
    pr_thresholds = sorted(set([round(float(t), 2) for t in thresholds[::3]] + [0.50, f1_threshold, best_threshold]))
    pr_curve = []
    for t in pr_thresholds:
        m = _eval_threshold(test_p, test_y, t, fn, fp)
        pr_curve.append({"threshold": t, "precision": m["precision"], "recall": m["recall"]})

    summary_text = (
        f"At a {ratio:g} to 1 ratio, the cheapest validation threshold is {best_threshold:.2f}, "
        f"which saves about {savings_pct:.1f}% versus approving everyone."
    )

    return {
        "fn": fn,
        "fp": fp,
        "ratio": round(ratio, 2),
        "best_threshold": best_threshold,
        "theory_threshold": theory_threshold,
        "f1_threshold": f1_threshold,
        "model_cost_threshold": model_cost_threshold,
        "savings_percent": savings_pct,
        "summary_text": summary_text,
        "curve": curve_points,
        "strategies": strategies,
        "pr_curve": pr_curve,
        "disclaimer": "Cost ratio and threshold comparisons are demo assumptions for an educational project.",
    }
