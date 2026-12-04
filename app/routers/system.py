"""
app/routers/system.py - Health, model-info, reason-codes, and portfolio summary endpoints.
"""

import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import check_db_connection, get_db
from app.models import Assessment, Customer, Flag, ReasonCode, Setting
from app.services import cost, watchlist
from app.services.scoring import get_model_status

router = APIRouter(prefix="/api", tags=["system"])


class SettingUpdatePayload(BaseModel):
    """Payload for updating one setting key."""

    value: Any
    updated_by: Optional[str] = None


def _default_settings_map() -> Dict[str, Any]:
    """Return default values for all 7 settings keys."""
    with open(settings.model_info_path, encoding="utf-8") as f:
        info = json.load(f)
    return {
        "minimum_due_percent": 5,
        "eligibility_policy": {
            "max_months_late": 0,
            "max_utilization": 0.80,
            "severe_pay_status": 2,
            "increase_percent": 20,
        },
        "risk_bands": {
            "threshold": float(info["threshold"]),
            "low_cutoff": float(info["low_cutoff"]),
        },
        "cost_model": {"fn": 5, "fp": 1, "unit_value": 1000},
        "advisor_config": {"usage_cap": 0.30, "horizon_months": 6},
        "watchlist_weights": {
            "status_worsening": 0.35,
            "usage_growth": 0.25,
            "payment_decline": 0.25,
            "risk_change": 0.15,
        },
        "flag_rules": {
            "F01": {"paid_multiple_of_bill": 3, "min_share_of_limit": 0.20},
            "F02": {"bill_multiple_of_recent_average": 3, "min_share_of_limit": 0.50},
            "F03": {"bill_multiple_of_limit": 1.0},
            "F04": {"min_usage": 0.95, "months_without_payment": 2},
            "F05": {"months_minimum_only": 4},
            "F06": {},
            "F07": {"status_jump_levels": 3},
        },
    }


def _validate_setting_value(key: str, val: Any) -> Any:
    """Validate ranges and required fields for each setting key."""
    if key == "minimum_due_percent":
        num = float(val)
        if not (1 <= num <= 100):
            raise ValueError("minimum_due_percent must be between 1 and 100.")
        return num

    if not isinstance(val, dict):
        raise ValueError(f"{key} must be a JSON object.")

    if key == "eligibility_policy":
        req = ("max_months_late", "max_utilization", "severe_pay_status", "increase_percent")
        for k in req:
            if k not in val:
                raise ValueError(f"Missing required field: {k}")
        if not (0 <= int(val["max_months_late"]) <= 6):
            raise ValueError("max_months_late must be between 0 and 6.")
        if not (0.05 <= float(val["max_utilization"]) <= 2.0):
            raise ValueError("max_utilization must be between 0.05 and 2.0.")
        if not (1 <= int(val["severe_pay_status"]) <= 9):
            raise ValueError("severe_pay_status must be between 1 and 9.")
        if not (0 <= float(val["increase_percent"]) <= 200):
            raise ValueError("increase_percent must be between 0 and 200.")
        return {
            "max_months_late": int(val["max_months_late"]),
            "max_utilization": float(val["max_utilization"]),
            "severe_pay_status": int(val["severe_pay_status"]),
            "increase_percent": float(val["increase_percent"]),
        }

    if key == "risk_bands":
        t = float(val["threshold"])
        lc = float(val["low_cutoff"])
        if not (0.05 <= t <= 0.95) or not (0.01 <= lc <= 0.90) or lc >= t:
            raise ValueError("Require 0.01 <= low_cutoff < threshold <= 0.95.")
        return {"threshold": t, "low_cutoff": lc}

    if key == "cost_model":
        fn, fp, uv = float(val["fn"]), float(val["fp"]), float(val["unit_value"])
        if fn <= 0 or fp <= 0 or uv <= 0:
            raise ValueError("fn, fp, and unit_value must all be > 0.")
        return {"fn": fn, "fp": fp, "unit_value": uv}

    if key == "advisor_config":
        uc, hm = float(val["usage_cap"]), int(val["horizon_months"])
        if not (0.05 <= uc <= 1.0) or not (1 <= hm <= 24):
            raise ValueError("usage_cap must be 0.05..1.0 and horizon_months 1..24.")
        return {"usage_cap": uc, "horizon_months": hm}

    if key == "watchlist_weights":
        req = ("status_worsening", "usage_growth", "payment_decline", "risk_change")
        cleaned = {}
        for k in req:
            w = float(val[k])
            if not (0.0 <= w <= 1.0):
                raise ValueError(f"{k} weight must be between 0 and 1.")
            cleaned[k] = w
        if sum(cleaned.values()) <= 0:
            raise ValueError("At least one watchlist weight must be > 0.")
        return cleaned

    if key == "flag_rules":
        for code in ("F01", "F02", "F03", "F04", "F05", "F06", "F07"):
            if code not in val or not isinstance(val[code], dict):
                raise ValueError(f"flag_rules must include object for {code}.")
        return val

    raise ValueError(f"Unknown setting key: {key}")


@router.get("/health")
def health() -> Dict[str, Any]:
    """Report model loading status, sklearn version check, and MySQL connectivity."""
    model_status = get_model_status()
    db_ok, db_message = check_db_connection()
    overall_status = "ok" if (model_status["loaded"] and db_ok) else "degraded"
    return {
        "status": overall_status,
        "model": model_status,
        "database": {
            "connected": db_ok,
            "message": db_message,
        },
    }


@router.get("/model-info")
def model_info() -> Dict[str, Any]:
    """Return model metadata, thresholds, and test metrics from model_info.json."""
    with open(settings.model_info_path, encoding="utf-8") as f:
        info = json.load(f)
    with open(settings.columns_path, encoding="utf-8") as f:
        columns = json.load(f)
    return {
        **info,
        "number_of_features": len(columns),
    }


@router.get("/reason-codes")
def list_reason_codes(db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    """Return the full reason_codes catalogue ordered by sort_order."""
    rows = db.scalars(select(ReasonCode).order_by(ReasonCode.sort_order)).all()
    return [
        {
            "code": r.code,
            "kind": r.kind,
            "title": r.title,
            "analyst_text": r.analyst_text,
            "customer_text": r.customer_text,
            "sort_order": r.sort_order,
        }
        for r in rows
    ]


@router.get("/portfolio/summary")
def portfolio_summary(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Return portfolio KPIs from customers and their latest assessments."""
    total_customers = db.scalar(select(func.count(Customer.id))) or 0

    # Latest assessment per customer using max(id)
    latest_subq = (
        select(
            Assessment.customer_id,
            func.max(Assessment.id).label("max_id"),
        )
        .group_by(Assessment.customer_id)
        .subquery()
    )
    latest_rows = db.execute(
        select(Assessment.risk_band, func.count(Assessment.id))
        .join(latest_subq, Assessment.id == latest_subq.c.max_id)
        .group_by(Assessment.risk_band)
    ).all()

    band_counts = {"LOW": 0, "MEDIUM": 0, "HIGH": 0}
    for band, count in latest_rows:
        if band in band_counts:
            band_counts[band] = int(count)

    # Sample one customer ID per risk band for quick-pick chips
    sample_ids: Dict[str, int] = {}
    for band in ("LOW", "MEDIUM", "HIGH"):
        cid = db.scalar(
            select(Assessment.customer_id)
            .join(latest_subq, Assessment.id == latest_subq.c.max_id)
            .where(Assessment.risk_band == band)
            .order_by(Assessment.customer_id)
            .limit(1)
        )
        if cid is not None:
            sample_ids[band] = int(cid)

    open_flags_count = db.scalar(
        select(func.count(Flag.id)).where(Flag.status == "open")
    ) or 0
    recent_flags = db.execute(
        select(Flag, Customer.full_name)
        .join(Customer, Flag.customer_id == Customer.id)
        .where(Flag.status == "open")
        .order_by(Flag.created_at.desc(), Flag.id.desc())
        .limit(5)
    ).all()

    wl = watchlist.build_watchlist(db)
    rising_count = wl["counts"].get("Rising", 0)
    top_rising = wl["items"][:5]
    expected_cost_ntd, expected_cost_units = cost.compute_portfolio_expected_cost(db)

    return {
        "total_customers": int(total_customers),
        "risk_bands": band_counts,
        "sample_ids": sample_ids,
        "open_flags": int(open_flags_count),
        "recent_open_flags": [
            {
                "id": f.id,
                "customer_id": f.customer_id,
                "customer_name": name,
                "flag_code": f.flag_code,
                "severity": f.severity,
                "detail": f.detail,
            }
            for f, name in recent_flags
        ],
        "rising_risk_count": int(rising_count),
        "top_rising": top_rising,
        "expected_cost": expected_cost_ntd,
        "expected_cost_units": expected_cost_units,
    }


@router.get("/settings")
def get_all_settings(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Return all 7 settings records plus default values."""
    rows = db.scalars(select(Setting).order_by(Setting.setting_key)).all()
    return {
        "items": [
            {
                "setting_key": r.setting_key,
                "setting_value": r.setting_value,
                "updated_at": r.updated_at,
                "updated_by": r.updated_by,
            }
            for r in rows
        ],
        "defaults": _default_settings_map(),
    }


@router.put("/settings/{key}")
def update_setting(
    key: str,
    payload: SettingUpdatePayload,
    x_reviewer_name: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Validate and update a single setting key."""
    defaults = _default_settings_map()
    if key not in defaults:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown setting '{key}'.")
    try:
        cleaned = _validate_setting_value(key, payload.value)
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    actor = (payload.updated_by or x_reviewer_name or "Credit Analyst").strip() or "Credit Analyst"
    row = db.get(Setting, key)
    if row is None:
        row = Setting(setting_key=key, setting_value=cleaned, updated_by=actor[:50])
        db.add(row)
    else:
        row.setting_value = cleaned
        row.updated_by = actor[:50]
    db.commit()
    db.refresh(row)
    return {
        "setting_key": row.setting_key,
        "setting_value": row.setting_value,
        "updated_at": row.updated_at,
        "updated_by": row.updated_by,
    }


@router.post("/settings/{key}/reset")
def reset_setting(
    key: str,
    x_reviewer_name: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Reset a single setting key back to its default value."""
    defaults = _default_settings_map()
    if key not in defaults:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown setting '{key}'.")

    actor = (x_reviewer_name or "Credit Analyst").strip() or "Credit Analyst"
    row = db.get(Setting, key)
    if row is None:
        row = Setting(setting_key=key, setting_value=defaults[key], updated_by=actor[:50])
        db.add(row)
    else:
        row.setting_value = defaults[key]
        row.updated_by = actor[:50]
    db.commit()
    db.refresh(row)
    return {
        "setting_key": row.setting_key,
        "setting_value": row.setting_value,
        "updated_at": row.updated_at,
        "updated_by": row.updated_by,
    }
