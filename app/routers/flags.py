"""
app/routers/flags.py - Review flags queue and review/dismiss endpoints.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Customer, Flag

router = APIRouter(prefix="/api/flags", tags=["flags"])


class FlagReviewPayload(BaseModel):
    """Payload for marking a flag as reviewed or dismissed."""

    status: Literal["reviewed", "dismissed"]
    note: str = Field(..., min_length=1, max_length=500)
    reviewed_by: Optional[str] = Field(default=None, max_length=50)

    @field_validator("note")
    @classmethod
    def validate_note_not_blank(cls, value: str) -> str:
        """Require a meaningful non-empty review note."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("A review note is required.")
        return cleaned


def _serialize_flag(flag: Flag, customer_name: Optional[str] = None) -> Dict[str, Any]:
    """Convert a Flag ORM row to a JSON-safe dictionary."""
    return {
        "id": flag.id,
        "customer_id": flag.customer_id,
        "customer_name": customer_name,
        "statement_id": flag.statement_id,
        "flag_code": flag.flag_code,
        "severity": flag.severity,
        "detail": flag.detail,
        "status": flag.status,
        "created_at": flag.created_at,
        "reviewed_by": flag.reviewed_by,
        "reviewed_at": flag.reviewed_at,
        "note": flag.note,
    }


@router.get("")
def list_flags(
    flag_status: Optional[Literal["open", "reviewed", "dismissed"]] = Query(
        default=None, alias="status"
    ),
    severity: Optional[Literal["low", "medium", "high"]] = Query(default=None),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Return the review flag queue (most severe & newest first) and severity counts."""
    severity_rank = case(
        (Flag.severity == "high", 1),
        (Flag.severity == "medium", 2),
        else_=3,
    )
    stmt = (
        select(Flag, Customer.full_name)
        .join(Customer, Flag.customer_id == Customer.id)
        .order_by(severity_rank, Flag.created_at.desc(), Flag.id.desc())
    )
    if flag_status:
        stmt = stmt.where(Flag.status == flag_status)
    if severity:
        stmt = stmt.where(Flag.severity == severity)

    rows = db.execute(stmt).all()
    items = [_serialize_flag(flag, name) for flag, name in rows]

    # Severity counts for the active status filter (or all if status omitted)
    count_stmt = select(Flag.severity, func.count(Flag.id)).group_by(Flag.severity)
    if flag_status:
        count_stmt = count_stmt.where(Flag.status == flag_status)
    counts = {"high": 0, "medium": 0, "low": 0}
    for sev, cnt in db.execute(count_stmt).all():
        if sev in counts:
            counts[sev] = int(cnt)
    counts["total"] = counts["high"] + counts["medium"] + counts["low"]

    return {"items": items, "counts": counts}


@router.patch("/{flag_id}")
def review_flag(
    flag_id: int,
    payload: FlagReviewPayload,
    x_reviewer_name: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Mark a flag as reviewed or dismissed with a required note and reviewer stamp."""
    flag = db.get(Flag, flag_id)
    if flag is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Flag {flag_id} not found.",
        )

    reviewer = (payload.reviewed_by or x_reviewer_name or "Credit Analyst").strip() or "Credit Analyst"
    flag.status = payload.status
    flag.note = payload.note
    flag.reviewed_by = reviewer[:50]
    flag.reviewed_at = datetime.now(timezone.utc).replace(tzinfo=None)

    db.commit()
    db.refresh(flag)
    customer = db.get(Customer, flag.customer_id)
    return _serialize_flag(flag, customer.full_name if customer else None)
