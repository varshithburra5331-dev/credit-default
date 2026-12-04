"""
db/recheck_flags.py - Evaluate F01-F07 flag rules across all customers idempotently.

Run from the project root:
    python -m db.recheck_flags
"""

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Customer
from app.services.flags import evaluate_flags_for_customer


def recheck_all_flags() -> int:
    """Run flag rules for every customer without creating duplicates."""
    db = SessionLocal()
    total_created = 0
    try:
        customers = db.scalars(select(Customer).order_by(Customer.id)).all()
        for cust in customers:
            created = evaluate_flags_for_customer(db, cust)
            total_created += len(created)
        db.commit()
        print(f"Rechecked {len(customers)} customers; created {total_created} new flag(s).")
        return total_created
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    recheck_all_flags()
