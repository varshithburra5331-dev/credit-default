"""
app/models.py - SQLAlchemy ORM models matching credit_tracker_schema.sql.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, Optional

from sqlalchemy import (
    BigInteger,
    CHAR,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    SmallInteger,
    String,
    TIMESTAMP,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Shared declarative base for all ORM tables."""


class Customer(Base):
    """Fictional cardholder profile (ids start at 1001)."""

    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    city: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    sex: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    education: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    marriage: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    age: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    credit_limit: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    card_last4: Mapped[str] = mapped_column(CHAR(4), nullable=False)
    avatar_key: Mapped[str] = mapped_column(String(30), nullable=False)
    opened_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        Enum("active", "blocked", name="customer_status"),
        nullable=False,
        default="active",
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, nullable=False, server_default=func.current_timestamp()
    )

    statements = relationship("Statement", back_populates="customer", cascade="all, delete-orphan")
    assessments = relationship("Assessment", back_populates="customer", cascade="all, delete-orphan")
    flags = relationship("Flag", back_populates="customer", cascade="all, delete-orphan")


class Statement(Base):
    """One monthly credit-card statement and repayment record."""

    __tablename__ = "statements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False
    )
    statement_month: Mapped[date] = mapped_column(Date, nullable=False)
    bill_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    amount_paid: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    pay_status: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, nullable=False, server_default=func.current_timestamp()
    )

    customer = relationship("Customer", back_populates="statements")


class Assessment(Base):
    """Saved ML risk assessment snapshot for a customer."""

    __tablename__ = "assessments"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False
    )
    run_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )
    risk_probability: Mapped[Decimal] = mapped_column(Numeric(6, 5), nullable=False)
    risk_band: Mapped[str] = mapped_column(
        Enum("LOW", "MEDIUM", "HIGH", name="risk_band_enum"), nullable=False
    )
    decision: Mapped[str] = mapped_column(
        Enum("ELIGIBLE", "REVIEW", "NOT ELIGIBLE", name="decision_enum"), nullable=False
    )
    suggested_limit: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    snapshot: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)

    customer = relationship("Customer", back_populates="assessments")


class ReasonCode(Base):
    """Catalogue of analyst and customer explanation texts."""

    __tablename__ = "reason_codes"

    code: Mapped[str] = mapped_column(String(4), primary_key=True)
    kind: Mapped[str] = mapped_column(
        Enum("risk", "strength", name="reason_kind_enum"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    analyst_text: Mapped[str] = mapped_column(String(255), nullable=False)
    customer_text: Mapped[str] = mapped_column(String(255), nullable=False)
    sort_order: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)


class Flag(Base):
    """Needs-review operational signal linked to a customer/statement."""

    __tablename__ = "flags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False
    )
    statement_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("statements.id", ondelete="SET NULL"), nullable=True
    )
    flag_code: Mapped[str] = mapped_column(String(4), nullable=False)
    severity: Mapped[str] = mapped_column(
        Enum("low", "medium", "high", name="flag_severity_enum"), nullable=False
    )
    detail: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        Enum("open", "reviewed", "dismissed", name="flag_status_enum"),
        nullable=False,
        default="open",
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, nullable=False, server_default=func.current_timestamp()
    )
    reviewed_by: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    note: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    customer = relationship("Customer", back_populates="flags")


class Setting(Base):
    """Dynamic business rule stored as JSON in MySQL."""

    __tablename__ = "settings"

    setting_key: Mapped[str] = mapped_column(String(60), primary_key=True)
    setting_value: Mapped[Any] = mapped_column(JSON, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP,
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )
    updated_by: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

