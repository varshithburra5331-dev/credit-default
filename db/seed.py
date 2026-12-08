"""
db/seed.py - Idempotent database seeder for CRD.

Reads the UCI dataset .xls (header=1), scores rows with the trained model,
selects 20 LOW, 20 MEDIUM, and 20 HIGH risk rows, creates 60 fictional
customers (ids starting at 1001) with sex-matched names, emails, phones,
cities, avatar keys, card_last4, and credit limits from the dataset.
Adds the model-dependent `risk_bands` setting and records one baseline
assessment per customer. Flags are left empty until Prompt 9.

Run from the project root:
    python -m db.seed
"""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pandas as pd
from sqlalchemy import text

from app.config import BASE_DIR, settings
from app.db import SessionLocal
from app.models import Assessment, Customer, Setting, Statement
from app.services import scoring

# Fictional sex-matched first-name pools (never real people)
MALE_FIRST_NAMES = [
    "Aarav", "Rohan", "Vikram", "Karthik", "Siddharth", "Arjun", "Nikhil", "Rahul",
    "Aditya", "Varun", "Manish", "Gaurav", "Pranav", "Deepak", "Suresh",
]
FEMALE_FIRST_NAMES = [
    "Ananya", "Priya", "Meera", "Divya", "Neha", "Kavya", "Sneha", "Pooja",
    "Riya", "Isha", "Shreya", "Nandini", "Tanya", "Aditi", "Lakshmi",
]
LAST_NAMES = [
    "Sharma", "Patel", "Reddy", "Nair", "Iyer", "Verma", "Gupta", "Mehta",
    "Rao", "Joshi", "Kulkarni", "Desai", "Menon", "Bhat", "Choudhary",
]
CITIES = [
    "Bengaluru", "Hyderabad", "Chennai", "Pune", "Mumbai",
    "Kochi", "Jaipur", "Ahmedabad", "Kolkata", "Chandigarh",
]
AVATARS = [f"avatar-{i:02d}" for i in range(1, 13)]


def build_fictional_identity(sex: int, idx: int, customer_num: int) -> Tuple[str, str]:
    """Build a deterministic sex-matched fictional full_name and email."""
    pool = MALE_FIRST_NAMES if sex == 1 else FEMALE_FIRST_NAMES
    first = pool[idx % len(pool)]
    last = LAST_NAMES[(idx * 3) % len(LAST_NAMES)]
    full_name = f"{first} {last}"
    email = f"{first.lower()}.{last.lower()}.{customer_num}@example.test"
    return full_name, email


def find_dataset_path() -> Path:
    """Locate the UCI credit-card .xls dataset in the workspace root."""
    candidates = sorted(BASE_DIR.glob("*.xls*"))
    if not candidates:
        raise FileNotFoundError(
            f"No .xls dataset file found in {BASE_DIR}. Place the UCI dataset .xls there."
        )
    return candidates[0]


def load_clean_dataset() -> pd.DataFrame:
    """
    Load the UCI .xls dataset (header=1), normalize PAY_0 -> PAY_1 if needed,
    and filter to rows that satisfy the MySQL CHECK constraints without mutating values.
    """
    xls_path = find_dataset_path()
    df = pd.read_excel(xls_path, header=1)

    if "PAY_0" in df.columns and "PAY_1" not in df.columns:
        df = df.rename(columns={"PAY_0": "PAY_1"})

    df["_dataset_row_index"] = df.index

    valid_mask = (
        df["SEX"].isin([1, 2])
        & df["EDUCATION"].isin([1, 2, 3, 4])
        & df["MARRIAGE"].isin([1, 2, 3])
        & df["AGE"].between(18, 100)
        & (df["LIMIT_BAL"] > 0)
    )
    for col in scoring.PAY_COLS:
        valid_mask &= df[col].between(-2, 9)
    for col in scoring.PAYAMT_COLS:
        valid_mask &= df[col] >= 0

    return df.loc[valid_mask].copy()


def subtract_months(anchor: date, months_back: int) -> date:
    """Return the first day of the month `months_back` months before `anchor`."""
    total_months = (anchor.year * 12 + (anchor.month - 1)) - months_back
    year, month_zero = divmod(total_months, 12)
    return date(year, month_zero + 1, 1)


def compute_decision(
    prob: float,
    band: str,
    pay_1: int,
    months_late: int,
    utilization: float,
    credit_limit: float,
    policy: Dict[str, Any],
) -> Tuple[str, float]:
    """Apply the eligibility decision rules from settings/model_info."""
    if band == "HIGH" or pay_1 >= int(policy["severe_pay_status"]):
        return "NOT ELIGIBLE", credit_limit
    if (
        band == "LOW"
        and months_late <= int(policy["max_months_late"])
        and utilization <= float(policy["max_utilization"])
    ):
        suggested = round(credit_limit * (1.0 + float(policy["increase_percent"]) / 100.0), 2)
        return "ELIGIBLE", suggested
    return "REVIEW", credit_limit


def ensure_risk_bands_setting(db: SessionLocal, model_info: Dict[str, Any]) -> None:
    """Insert or update the model-dependent `risk_bands` setting."""
    value = {
        "threshold": float(model_info["threshold"]),
        "low_cutoff": float(model_info["low_cutoff"]),
    }
    existing = db.get(Setting, "risk_bands")
    if existing is None:
        db.add(Setting(setting_key="risk_bands", setting_value=value, updated_by="seed"))
    else:
        existing.setting_value = value
        existing.updated_by = "seed"
    db.flush()


def seed_database() -> None:
    """Run the idempotent seed process."""
    loaded, err = scoring.load_model_artifacts()
    if not loaded:
        raise RuntimeError(err or "Cannot seed without trained model artifacts.")

    with open(settings.model_info_path, encoding="utf-8") as f:
        model_info = json.load(f)

    db = SessionLocal()
    try:
        ensure_risk_bands_setting(db, model_info)

        existing_count = db.execute(text("SELECT COUNT(*) FROM customers")).scalar_one()
        if existing_count >= 60:
            db.commit()
            print(f"Seed already applied ({existing_count} customers found). Skipping.")
            return

        df = load_clean_dataset()
        feats_df = scoring.add_features(df)
        X = feats_df[scoring._feature_columns]
        probs = scoring._model.predict_proba(X)[:, 1]

        threshold = float(model_info["threshold"])
        low_cutoff = float(model_info["low_cutoff"])

        df["prob"] = probs
        df["UTILIZATION"] = feats_df["UTILIZATION"]
        df["MONTHS_LATE"] = feats_df["MONTHS_LATE"]
        df["band"] = "LOW"
        df.loc[df["prob"] >= low_cutoff, "band"] = "MEDIUM"
        df.loc[df["prob"] >= threshold, "band"] = "HIGH"

        picked_parts: List[pd.DataFrame] = []
        for band_name in ("LOW", "MEDIUM", "HIGH"):
            subset = df[df["band"] == band_name]
            if len(subset) < 20:
                raise RuntimeError(f"Only {len(subset)} rows in band {band_name}; need 20.")
            picked_parts.append(subset.sample(n=20, random_state=42))

        picked = pd.concat(picked_parts, ignore_index=True)

        policy_row = db.get(Setting, "eligibility_policy")
        policy = policy_row.setting_value if policy_row else model_info["eligibility_policy"]

        latest_month = date.today().replace(day=1)

        for idx, row in picked.iterrows():
            max_id = db.execute(
                text("SELECT COALESCE(MAX(id), 1000) FROM customers FOR UPDATE")
            ).scalar_one()
            next_id = max(1001, int(max_id) + 1)

            sex_val = int(row["SEX"])
            full_name, email = build_fictional_identity(sex_val, idx, next_id)
            phone = f"+91-98{(10000000 + idx * 13791) % 90000000:08d}"
            city = CITIES[idx % len(CITIES)]
            card_last4 = f"{(4021 + idx * 17) % 10000:04d}"
            avatar_key = AVATARS[idx % len(AVATARS)]
            opened_on = subtract_months(latest_month, 12 + (idx % 36))

            customer = Customer(
                id=next_id,
                full_name=full_name,
                email=email,
                phone=phone,
                city=city,
                sex=sex_val,
                education=int(row["EDUCATION"]),
                marriage=int(row["MARRIAGE"]),
                age=int(row["AGE"]),
                credit_limit=Decimal(str(round(float(row["LIMIT_BAL"]), 2))),
                card_last4=card_last4,
                avatar_key=avatar_key,
                opened_on=opened_on,
                status="active",
            )
            db.add(customer)
            db.flush()

            for m in range(1, 7):
                stmt_month = subtract_months(latest_month, m - 1)
                db.add(
                    Statement(
                        customer_id=customer.id,
                        statement_month=stmt_month,
                        bill_amount=Decimal(str(round(float(row[f"BILL_AMT{m}"]), 2))),
                        amount_paid=Decimal(str(round(float(row[f"PAY_AMT{m}"]), 2))),
                        pay_status=int(row[f"PAY_{m}"]),
                    )
                )

            prob = float(row["prob"])
            band = str(row["band"])
            decision, suggested_limit = compute_decision(
                prob=prob,
                band=band,
                pay_1=int(row["PAY_1"]),
                months_late=int(row["MONTHS_LATE"]),
                utilization=float(row["UTILIZATION"]),
                credit_limit=float(row["LIMIT_BAL"]),
                policy=policy,
            )

            snapshot = {
                "dataset_row_index": int(row["_dataset_row_index"]),
                "inputs": {
                    "LIMIT_BAL": float(row["LIMIT_BAL"]),
                    "SEX": sex_val,
                    "EDUCATION": int(row["EDUCATION"]),
                    "MARRIAGE": int(row["MARRIAGE"]),
                    "AGE": int(row["AGE"]),
                    **{f"PAY_{m}": int(row[f"PAY_{m}"]) for m in range(1, 7)},
                    **{f"BILL_AMT{m}": float(row[f"BILL_AMT{m}"]) for m in range(1, 7)},
                    **{f"PAY_AMT{m}": float(row[f"PAY_AMT{m}"]) for m in range(1, 7)},
                },
                "policy": policy,
            }

            db.add(
                Assessment(
                    customer_id=customer.id,
                    risk_probability=Decimal(f"{prob:.5f}"),
                    risk_band=band,
                    decision=decision,
                    suggested_limit=Decimal(f"{suggested_limit:.2f}"),
                    snapshot=snapshot,
                )
            )

        db.commit()
        print("Seeded 60 customers (20 LOW, 20 MEDIUM, 20 HIGH), 360 statements, 60 assessments, and risk_bands.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_database()
