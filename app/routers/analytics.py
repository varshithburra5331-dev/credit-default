"""
app/routers/analytics.py - Watchlist and portfolio analytics endpoints.
"""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Assessment, Customer, Statement
from app.services import advisor, cost, derive, journey, scoring, watchlist

router = APIRouter(prefix="/api", tags=["analytics"])


@router.get("/watchlist")
def get_watchlist(
    limit: Optional[int] = Query(default=None, ge=1, le=500),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Return customers sorted by rising-risk momentum score (0-100)."""
    return watchlist.build_watchlist(db, limit=limit)


@router.get("/customers/{customer_id}/advisor")
def get_customer_advisor(customer_id: int, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Run in-memory Path-to-Eligibility simulation without writing to the database."""
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Customer {customer_id} not found.",
        )
    try:
        return advisor.simulate_path_to_eligibility(db, customer)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )


@router.get("/customers/{customer_id}/cost-view")
def get_customer_cost_view(customer_id: int, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Return single-customer expected cost comparison (approve vs flag/review)."""
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Customer {customer_id} not found.",
        )

    latest_a = db.scalars(
        select(Assessment)
        .where(Assessment.customer_id == customer_id)
        .order_by(Assessment.run_at.desc(), Assessment.id.desc())
        .limit(1)
    ).first()
    if latest_a is not None:
        prob = float(latest_a.risk_probability)
    else:
        stmts = db.scalars(
            select(Statement)
            .where(Statement.customer_id == customer_id)
            .order_by(Statement.statement_month.desc())
        ).all()
        try:
            inputs = derive.build_model_inputs(customer, stmts)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            )
        prob = scoring.risk_of(inputs)

    return cost.compute_customer_cost_view(db, customer, prob)


@router.get("/cost/curve")
def get_cost_curve(
    fn: Optional[float] = Query(default=None, gt=0, le=1000),
    fp: Optional[float] = Query(default=None, gt=0, le=1000),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Compute Cost Lab curves, validation-optimal threshold, and test strategy table."""
    cm = cost.load_cost_model(db)
    use_fn = float(fn) if fn is not None else cm["fn"]
    use_fp = float(fp) if fp is not None else cm["fp"]
    return cost.compute_cost_lab(use_fn, use_fp)


@router.get("/customers/{customer_id}/journey")
def get_customer_journey(customer_id: int, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Return customer-facing Credit Health Journey (no raw risk percentages)."""
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Customer {customer_id} not found.",
        )
    try:
        return journey.build_customer_journey(db, customer)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )
