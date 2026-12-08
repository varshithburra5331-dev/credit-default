"""
app/routers/customers.py - Customer search, profile, statements, and assessment endpoints.
"""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import List, Optional

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Assessment, Customer, Flag, Setting, Statement
from app.schemas import (
    AssessOut,
    AssessmentHistoryItem,
    CustomerCreate,
    CustomerDetail,
    CustomerSummary,
    CustomerUpdate,
    StatementCreate,
    StatementOut,
)
from app.services import derive, eligibility, flags, reasons, scoring
from app.services.currency import format_inr

router = APIRouter(prefix="/api/customers", tags=["customers"])

# Seeded customers (1001..1060) are protected from edits and deletion.
SEED_MAX_ID = 1060


def _get_customer_or_404(db: Session, customer_id: int) -> Customer:
    """Fetch a customer by ID or raise a clear 404 error."""
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Customer {customer_id} not found.",
        )
    return customer


def _ensure_editable_customer(db: Session, customer_id: int) -> Customer:
    """Return customer if id > SEED_MAX_ID, else raise 404 or 403."""
    customer = _get_customer_or_404(db, customer_id)
    if customer.id <= SEED_MAX_ID:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Seeded customers (ID 1001–{SEED_MAX_ID}) are protected and cannot be edited or deleted.",
        )
    return customer


def _recompute_pay_statuses(db: Session, customer_id: int, from_month: Optional[date] = None) -> None:
    """Recompute pay_status chronologically from `from_month` onward."""
    min_due_row = db.get(Setting, "minimum_due_percent")
    min_due_percent = float(min_due_row.setting_value) if min_due_row else 5.0

    stmts_asc = db.scalars(
        select(Statement)
        .where(Statement.customer_id == customer_id)
        .order_by(Statement.statement_month.asc())
    ).all()

    prev_status: Optional[int] = None
    for st in stmts_asc:
        if from_month is None or st.statement_month >= from_month:
            st.pay_status = derive.derive_pay_status(
                bill_amount=float(st.bill_amount),
                amount_paid=float(st.amount_paid),
                minimum_due_percent=min_due_percent,
                prev_status=prev_status,
            )
        prev_status = int(st.pay_status)


def _refresh_flags_and_assessment(db: Session, customer: Customer) -> Optional[str]:
    """Re-run flag rules and, if >=6 statements exist, save a new assessment."""
    flags.evaluate_flags_for_customer(db, customer)
    stmts_desc = db.scalars(
        select(Statement)
        .where(Statement.customer_id == customer.id)
        .order_by(Statement.statement_month.desc())
    ).all()
    if len(stmts_desc) < 6:
        return "Not enough history: at least 6 monthly statements are required."

    client_inputs = derive.build_model_inputs(customer, stmts_desc)
    prob = scoring.risk_of(client_inputs)
    feats_row = scoring.add_features(pd.DataFrame([client_inputs])).iloc[0].to_dict()
    engineered_metrics = {
        "utilization": round(float(feats_row["UTILIZATION"]), 4),
        "pay_ratio": round(float(feats_row["PAY_RATIO"]), 4),
        "avg_delay": round(float(feats_row["AVG_DELAY"]), 2),
        "delay_trend": int(feats_row["DELAY_TREND"]),
        "months_late": int(feats_row["MONTHS_LATE"]),
        "avg_bill": round(float(feats_row["AVG_BILL"]), 2),
    }
    risk_bands, policy = eligibility.get_policy_and_bands(db)
    decision_out = eligibility.evaluate_eligibility(
        prob=prob,
        client_inputs=client_inputs,
        engineered=feats_row,
        customer_status=customer.status,
        risk_bands=risk_bands,
        policy=policy,
    )
    reason_items = reasons.build_reason_codes(db, client_inputs, prob, feats_row)
    policy_used = {"risk_bands": risk_bands, "eligibility_policy": policy}
    scored_at = datetime.now(timezone.utc)
    db.add(
        Assessment(
            customer_id=customer.id,
            run_at=scored_at.replace(tzinfo=None),
            risk_probability=Decimal(f"{prob:.5f}"),
            risk_band=decision_out["risk_band"],
            decision=decision_out["decision"],
            suggested_limit=Decimal(f"{decision_out['suggested_limit']:.2f}"),
            snapshot={
                "inputs": client_inputs,
                "engineered_metrics": engineered_metrics,
                "reason_codes": reason_items,
                "policy": policy_used,
            },
        )
    )
    return None


@router.get("", response_model=List[CustomerSummary])
def search_customers(
    q: Optional[str] = Query(default=None, description="Customer ID or name fragment"),
    db: Session = Depends(get_db),
) -> List[CustomerSummary]:
    """Search customers by exact ID or partial name (max 10 results, parameterised)."""
    stmt = select(Customer)
    if q is not None and q.strip():
        term = q.strip()
        if term.isdigit():
            stmt = stmt.where(Customer.id == int(term))
        else:
            stmt = stmt.where(Customer.full_name.ilike(f"%{term}%"))

    rows = db.scalars(stmt.order_by(Customer.id).limit(10)).all()
    return [
        CustomerSummary(
            id=c.id,
            full_name=c.full_name,
            city=c.city,
            credit_limit=float(c.credit_limit),
            card_last4=c.card_last4,
            avatar_key=c.avatar_key,
            status=c.status,
        )
        for c in rows
    ]


@router.post("", response_model=CustomerSummary, status_code=status.HTTP_201_CREATED)
def create_customer(payload: CustomerCreate, db: Session = Depends(get_db)) -> CustomerSummary:
    """Create a new fictional customer with consecutive MAX(id)+1 inside one transaction."""
    try:
        max_id = db.execute(
            text("SELECT COALESCE(MAX(id), 1000) FROM customers FOR UPDATE")
        ).scalar_one()
        next_id = max(1001, int(max_id) + 1)

        customer = Customer(
            id=next_id,
            full_name=payload.full_name.strip(),
            email=payload.email,
            phone=payload.phone,
            city=payload.city,
            sex=payload.sex,
            education=payload.education,
            marriage=payload.marriage,
            age=payload.age,
            credit_limit=Decimal(f"{payload.credit_limit:.2f}"),
            card_last4=payload.card_last4,
            avatar_key=payload.avatar_key,
            opened_on=payload.opened_on,
            status=payload.status,
        )
        db.add(customer)
        db.commit()
        db.refresh(customer)
    except Exception:
        db.rollback()
        raise

    return CustomerSummary(
        id=customer.id,
        full_name=customer.full_name,
        city=customer.city,
        credit_limit=float(customer.credit_limit),
        card_last4=customer.card_last4,
        avatar_key=customer.avatar_key,
        status=customer.status,
    )


@router.put("/{customer_id}", response_model=CustomerSummary)
def update_customer(
    customer_id: int,
    payload: CustomerUpdate,
    db: Session = Depends(get_db),
) -> CustomerSummary:
    """Update a newly added customer (id > SEED_MAX_ID); re-assess if credit_limit changed."""
    customer = _ensure_editable_customer(db, customer_id)
    old_limit = float(customer.credit_limit)

    customer.full_name = payload.full_name.strip()
    customer.email = payload.email
    customer.phone = payload.phone
    customer.city = payload.city
    customer.sex = payload.sex
    customer.education = payload.education
    customer.marriage = payload.marriage
    customer.age = payload.age
    customer.credit_limit = Decimal(f"{payload.credit_limit:.2f}")

    if abs(old_limit - float(payload.credit_limit)) > 1e-6:
        _refresh_flags_and_assessment(db, customer)

    db.commit()
    db.refresh(customer)
    return CustomerSummary(
        id=customer.id,
        full_name=customer.full_name,
        city=customer.city,
        credit_limit=float(customer.credit_limit),
        card_last4=customer.card_last4,
        avatar_key=customer.avatar_key,
        status=customer.status,
    )


@router.delete("/{customer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_customer(customer_id: int, db: Session = Depends(get_db)) -> Response:
    """Delete a newly added customer (id > SEED_MAX_ID) and cascade-remove child rows."""
    customer = _ensure_editable_customer(db, customer_id)
    db.delete(customer)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{customer_id}", response_model=CustomerDetail)
def get_customer(customer_id: int, db: Session = Depends(get_db)) -> CustomerDetail:
    """Return customer profile, card details, and monthly statements (newest first)."""
    customer = _get_customer_or_404(db, customer_id)
    stmts = db.scalars(
        select(Statement)
        .where(Statement.customer_id == customer_id)
        .order_by(Statement.statement_month.desc())
    ).all()
    return CustomerDetail(
        id=customer.id,
        full_name=customer.full_name,
        email=customer.email,
        phone=customer.phone,
        city=customer.city,
        sex=customer.sex,
        education=customer.education,
        marriage=customer.marriage,
        age=customer.age,
        credit_limit=float(customer.credit_limit),
        card_last4=customer.card_last4,
        avatar_key=customer.avatar_key,
        opened_on=customer.opened_on,
        status=customer.status,
        statements=[
            StatementOut(
                id=s.id,
                customer_id=s.customer_id,
                statement_month=s.statement_month,
                bill_amount=float(s.bill_amount),
                amount_paid=float(s.amount_paid),
                pay_status=int(s.pay_status),
                pay_status_label=derive.format_pay_status(int(s.pay_status)),
            )
            for s in stmts
        ],
    )


@router.post(
    "/{customer_id}/statements",
    response_model=StatementOut,
    status_code=status.HTTP_201_CREATED,
)
def add_statement(
    customer_id: int,
    payload: StatementCreate,
    db: Session = Depends(get_db),
) -> StatementOut:
    """Record a new monthly statement and derive its pay_status from settings."""
    customer = _get_customer_or_404(db, customer_id)

    normalized_month = payload.statement_month.replace(day=1)
    if normalized_month > date.today().replace(day=1):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Statement month cannot be in the future.",
        )

    max_allowed = 20.0 * float(customer.credit_limit)
    if abs(payload.bill_amount) > max_allowed or abs(payload.amount_paid) > max_allowed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"bill_amount and amount_paid cannot exceed 20x the customer's "
                f"credit limit ({format_inr(max_allowed, decimals=0)})."
            ),
        )

    min_due_row = db.get(Setting, "minimum_due_percent")
    min_due_percent = float(min_due_row.setting_value) if min_due_row else 5.0

    prev_stmt = db.scalars(
        select(Statement)
        .where(
            Statement.customer_id == customer_id,
            Statement.statement_month < normalized_month,
        )
        .order_by(Statement.statement_month.desc())
        .limit(1)
    ).first()
    prev_status = int(prev_stmt.pay_status) if prev_stmt else None

    derived_status = derive.derive_pay_status(
        bill_amount=payload.bill_amount,
        amount_paid=payload.amount_paid,
        minimum_due_percent=min_due_percent,
        prev_status=prev_status,
    )

    stmt_row = Statement(
        customer_id=customer_id,
        statement_month=normalized_month,
        bill_amount=Decimal(f"{payload.bill_amount:.2f}"),
        amount_paid=Decimal(f"{payload.amount_paid:.2f}"),
        pay_status=derived_status,
    )
    db.add(stmt_row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"A statement for {normalized_month} already exists for customer {customer_id}.",
        )

    flags.evaluate_flags_for_customer(db, customer)
    db.commit()
    db.refresh(stmt_row)
    return StatementOut(
        id=stmt_row.id,
        customer_id=stmt_row.customer_id,
        statement_month=stmt_row.statement_month,
        bill_amount=float(stmt_row.bill_amount),
        amount_paid=float(stmt_row.amount_paid),
        pay_status=int(stmt_row.pay_status),
        pay_status_label=derive.format_pay_status(int(stmt_row.pay_status)),
    )


@router.put("/{customer_id}/statements/{statement_id}", response_model=StatementOut)
def update_statement(
    customer_id: int,
    statement_id: int,
    payload: StatementCreate,
    db: Session = Depends(get_db),
) -> StatementOut:
    """Update a statement for a newly added customer and recompute following pay_statuses."""
    customer = _ensure_editable_customer(db, customer_id)
    stmt_row = db.get(Statement, statement_id)
    if stmt_row is None or stmt_row.customer_id != customer_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Statement {statement_id} not found for customer {customer_id}.",
        )

    normalized_month = payload.statement_month.replace(day=1)
    if normalized_month > date.today().replace(day=1):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Statement month cannot be in the future.",
        )

    max_allowed = 20.0 * float(customer.credit_limit)
    if abs(payload.bill_amount) > max_allowed or abs(payload.amount_paid) > max_allowed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"bill_amount and amount_paid cannot exceed 20x the customer's "
                f"credit limit ({format_inr(max_allowed, decimals=0)})."
            ),
        )

    earliest_affected = min(stmt_row.statement_month, normalized_month)
    stmt_row.statement_month = normalized_month
    stmt_row.bill_amount = Decimal(f"{payload.bill_amount:.2f}")
    stmt_row.amount_paid = Decimal(f"{payload.amount_paid:.2f}")
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"A statement for {normalized_month} already exists for customer {customer_id}.",
        )

    _recompute_pay_statuses(db, customer_id, from_month=earliest_affected)
    _refresh_flags_and_assessment(db, customer)
    db.commit()
    db.refresh(stmt_row)

    return StatementOut(
        id=stmt_row.id,
        customer_id=stmt_row.customer_id,
        statement_month=stmt_row.statement_month,
        bill_amount=float(stmt_row.bill_amount),
        amount_paid=float(stmt_row.amount_paid),
        pay_status=int(stmt_row.pay_status),
        pay_status_label=derive.format_pay_status(int(stmt_row.pay_status)),
    )


@router.delete("/{customer_id}/statements/{statement_id}")
def delete_statement(
    customer_id: int,
    statement_id: int,
    db: Session = Depends(get_db),
):
    """Delete a statement for a newly added customer, recompute later statuses, and re-assess."""
    customer = _ensure_editable_customer(db, customer_id)
    stmt_row = db.get(Statement, statement_id)
    if stmt_row is None or stmt_row.customer_id != customer_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Statement {statement_id} not found for customer {customer_id}.",
        )

    deleted_month = stmt_row.statement_month
    db.delete(stmt_row)
    db.flush()

    _recompute_pay_statuses(db, customer_id, from_month=deleted_month)
    note = _refresh_flags_and_assessment(db, customer)
    db.commit()

    remaining = db.scalars(
        select(Statement).where(Statement.customer_id == customer_id)
    ).all()
    return {
        "deleted": True,
        "remaining_statements": len(remaining),
        "message": note or "Statement deleted and assessment updated.",
    }


@router.post("/{customer_id}/assess", response_model=AssessOut)
def assess_customer(customer_id: int, db: Session = Depends(get_db)) -> AssessOut:
    """Score a customer from their latest 6 statements, save snapshot, and return analysis."""
    customer = _get_customer_or_404(db, customer_id)
    stmts = db.scalars(
        select(Statement)
        .where(Statement.customer_id == customer_id)
        .order_by(Statement.statement_month.desc())
    ).all()

    try:
        client_inputs = derive.build_model_inputs(customer, stmts)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )

    prob = scoring.risk_of(client_inputs)
    feats_row = scoring.add_features(pd.DataFrame([client_inputs])).iloc[0].to_dict()
    engineered_metrics = {
        "utilization": round(float(feats_row["UTILIZATION"]), 4),
        "pay_ratio": round(float(feats_row["PAY_RATIO"]), 4),
        "avg_delay": round(float(feats_row["AVG_DELAY"]), 2),
        "delay_trend": int(feats_row["DELAY_TREND"]),
        "months_late": int(feats_row["MONTHS_LATE"]),
        "avg_bill": round(float(feats_row["AVG_BILL"]), 2),
    }

    risk_bands, policy = eligibility.get_policy_and_bands(db)
    decision_out = eligibility.evaluate_eligibility(
        prob=prob,
        client_inputs=client_inputs,
        engineered=feats_row,
        customer_status=customer.status,
        risk_bands=risk_bands,
        policy=policy,
    )

    reason_items = reasons.build_reason_codes(db, client_inputs, prob, feats_row)
    policy_used = {"risk_bands": risk_bands, "eligibility_policy": policy}
    scored_at = datetime.now(timezone.utc)

    assessment = Assessment(
        customer_id=customer_id,
        run_at=scored_at.replace(tzinfo=None),
        risk_probability=Decimal(f"{prob:.5f}"),
        risk_band=decision_out["risk_band"],
        decision=decision_out["decision"],
        suggested_limit=Decimal(f"{decision_out['suggested_limit']:.2f}"),
        snapshot={
            "inputs": client_inputs,
            "engineered_metrics": engineered_metrics,
            "reason_codes": reason_items,
            "policy": policy_used,
        },
    )
    db.add(assessment)
    db.commit()

    return AssessOut(
        customer_id=customer_id,
        risk_probability=round(prob, 5),
        risk_percent=round(prob * 100, 1),
        risk_band=decision_out["risk_band"],
        decision=decision_out["decision"],
        suggested_limit=decision_out["suggested_limit"],
        engineered_metrics=engineered_metrics,
        reason_codes=reason_items,
        policy_used=policy_used,
        scored_at=scored_at,
    )


@router.get("/{customer_id}/assessments", response_model=List[AssessmentHistoryItem])
def list_assessments(
    customer_id: int, db: Session = Depends(get_db)
) -> List[AssessmentHistoryItem]:
    """Return all saved assessments for a customer, newest first."""
    _get_customer_or_404(db, customer_id)
    rows = db.scalars(
        select(Assessment)
        .where(Assessment.customer_id == customer_id)
        .order_by(Assessment.run_at.desc(), Assessment.id.desc())
    ).all()
    return [
        AssessmentHistoryItem(
            id=a.id,
            customer_id=a.customer_id,
            run_at=a.run_at,
            risk_probability=float(a.risk_probability),
            risk_band=a.risk_band,
            decision=a.decision,
            suggested_limit=float(a.suggested_limit),
            snapshot=a.snapshot,
        )
        for a in rows
    ]


@router.get("/{customer_id}/flags")
def list_customer_flags(customer_id: int, db: Session = Depends(get_db)):
    """Return all review flags for a single customer, newest first."""
    _get_customer_or_404(db, customer_id)
    rows = db.scalars(
        select(Flag)
        .where(Flag.customer_id == customer_id)
        .order_by(Flag.created_at.desc(), Flag.id.desc())
    ).all()
    return [
        {
            "id": f.id,
            "customer_id": f.customer_id,
            "statement_id": f.statement_id,
            "flag_code": f.flag_code,
            "severity": f.severity,
            "detail": f.detail,
            "status": f.status,
            "created_at": f.created_at,
            "reviewed_by": f.reviewed_by,
            "reviewed_at": f.reviewed_at,
            "note": f.note,
        }
        for f in rows
    ]

