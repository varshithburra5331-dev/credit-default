"""
db/fix_names.py - Update existing seeded customers' full_name and email in place
to match their `sex` field (1 = male, 2 = female) without altering IDs,
statements, assessments, or any other columns.

Run from the project root:
    python -m db.fix_names
"""

from sqlalchemy import select, text

from app.db import SessionLocal
from app.models import Customer
from db.seed import build_fictional_identity


def fix_existing_names() -> None:
    """Update full_name and email in place for all existing customers."""
    db = SessionLocal()
    try:
        customers = db.scalars(select(Customer).order_by(Customer.id)).all()
        for idx, cust in enumerate(customers):
            full_name, email = build_fictional_identity(int(cust.sex), idx, int(cust.id))
            cust.full_name = full_name
            cust.email = email

        db.commit()
        print(f"Updated {len(customers)} customers' names and emails in place.")

        rows = db.execute(text("SELECT id, full_name, sex FROM customers LIMIT 10")).fetchall()
        print("SELECT id, full_name, sex FROM customers LIMIT 10;")
        for row in rows:
            print(f"  {row.id} | {row.full_name} | {row.sex}")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    fix_existing_names()

