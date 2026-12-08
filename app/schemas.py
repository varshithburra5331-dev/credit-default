"""
app/schemas.py - Pydantic v2 schemas for customer, statement, and assessment APIs.
"""

from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class CustomerCreate(BaseModel):
    """Input payload for creating a fictional customer."""

    full_name: str = Field(..., min_length=2, max_length=100)
    email: Optional[str] = Field(default=None, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=30)
    city: Optional[str] = Field(default=None, max_length=80)
    sex: int = Field(..., ge=1, le=2)
    education: int = Field(..., ge=1, le=4)
    marriage: int = Field(..., ge=1, le=3)
    age: int = Field(..., ge=18, le=100)
    credit_limit: float = Field(..., gt=0, le=10_000_000)
    card_last4: str = Field(..., min_length=4, max_length=4)
    avatar_key: str = Field(default="avatar-01", min_length=1, max_length=30)
    opened_on: Optional[date] = None
    status: Literal["active", "blocked"] = "active"

    @field_validator("card_last4")
    @classmethod
    def validate_last4(cls, value: str) -> str:
        """Ensure only 4 numeric digits are stored for the card."""
        if not value.isdigit() or len(value) != 4:
            raise ValueError("card_last4 must be exactly 4 digits")
        return value


class CustomerUpdate(BaseModel):
    """Input payload for updating a newly added customer (id > SEED_MAX_ID)."""

    full_name: str = Field(..., min_length=2, max_length=100)
    email: Optional[str] = Field(default=None, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=30)
    city: Optional[str] = Field(default=None, max_length=80)
    sex: int = Field(..., ge=1, le=2)
    education: int = Field(..., ge=1, le=4)
    marriage: int = Field(..., ge=1, le=3)
    age: int = Field(..., ge=18, le=100)
    credit_limit: float = Field(..., gt=0, le=10_000_000)


class CustomerSummary(BaseModel):
    """Compact customer representation for search results."""

    id: int
    full_name: str
    city: Optional[str]
    credit_limit: float
    card_last4: str
    avatar_key: str
    status: str


class StatementCreate(BaseModel):
    """Input payload for recording a new monthly statement and payment."""

    statement_month: date
    bill_amount: float = Field(..., ge=-1_000_000, le=10_000_000)
    amount_paid: float = Field(..., ge=0, le=10_000_000)


class StatementOut(BaseModel):
    """Serialized monthly statement row."""

    id: int
    customer_id: int
    statement_month: date
    bill_amount: float
    amount_paid: float
    pay_status: int
    pay_status_label: str = ""


class CustomerDetail(BaseModel):
    """Full customer profile, card summary, and monthly statements."""

    id: int
    full_name: str
    email: Optional[str]
    phone: Optional[str]
    city: Optional[str]
    sex: int
    education: int
    marriage: int
    age: int
    credit_limit: float
    card_last4: str
    avatar_key: str
    opened_on: Optional[date]
    status: str
    statements: List[StatementOut]


class ReasonCodeOut(BaseModel):
    """Single risk driver or strength explanation."""

    code: str
    kind: Literal["risk", "strength"]
    title: str
    analyst_text: str
    customer_text: str
    impact_points: Optional[float] = None


class AssessOut(BaseModel):
    """Full risk assessment response for POST /api/customers/{id}/assess."""

    customer_id: int
    risk_probability: float
    risk_percent: float
    risk_band: Literal["LOW", "MEDIUM", "HIGH"]
    decision: Literal["ELIGIBLE", "REVIEW", "NOT ELIGIBLE"]
    suggested_limit: float
    engineered_metrics: Dict[str, float]
    reason_codes: List[ReasonCodeOut]
    policy_used: Dict[str, Any]
    scored_at: datetime


class AssessmentHistoryItem(BaseModel):
    """Saved assessment row returned by GET /api/customers/{id}/assessments."""

    id: int
    customer_id: int
    run_at: datetime
    risk_probability: float
    risk_band: str
    decision: str
    suggested_limit: float
    snapshot: Optional[Dict[str, Any]] = None

