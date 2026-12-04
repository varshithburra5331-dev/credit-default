"""
verify_isolation.py - checks that running the tests does NOT change your real database.

Put this file in the folder  PROJECT SCHOOL\\tools\\  and run it with the project's Python:

    cd /d "C:\\Users\\hp\\OneDrive\\Documents\\Desktop\\PROJECT SCHOOL"
    C:\\venvs\\credit-tracker\\Scripts\\python.exe tools\\verify_isolation.py

What it does, step by step:
  1. Reads the database settings from your .env file.
  2. Counts the rows in the REAL database (credit_tracker) BEFORE the tests.
  3. Runs the whole pytest suite.
  4. Counts the rows AGAIN.
  5. Prints PASS if the counts are identical and look like clean demo data.
"""

import os
import subprocess
import sys
from pathlib import Path

import pymysql                      # talks to MySQL
from dotenv import load_dotenv      # reads the .env file

ROOT = Path(__file__).resolve().parent.parent          # the project folder
load_dotenv(ROOT / ".env")                             # load DB_HOST, DB_USER, ...


def read_counts() -> dict:
    """Return the row counts of the REAL database, plus two sanity counts."""
    conn = pymysql.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "credit_tracker"),
    )
    try:
        counts = {}
        with conn.cursor() as cur:
            for table in ("customers", "statements", "assessments", "flags"):
                cur.execute(f"SELECT COUNT(*) FROM {table}")          # table names are fixed above
                counts[table] = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM statements WHERE DAY(statement_month) <> 1")
            counts["statements_not_on_1st"] = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM statements WHERE customer_id = 1001")
            counts["statements_of_1001"] = cur.fetchone()[0]
        return counts
    finally:
        conn.close()


def show(title: str, counts: dict) -> None:
    """Print a small table of counts."""
    print(f"\n{title}")
    for key, value in counts.items():
        print(f"  {key:<24} {value}")


def main() -> int:
    before = read_counts()
    show("REAL database BEFORE the tests:", before)

    print("\nRunning pytest (this can take a minute)...\n")
    result = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT)

    after = read_counts()
    show("REAL database AFTER the tests:", after)

    print("\n" + "=" * 60)
    ok = True
    if result.returncode != 0:
        print("FAIL: pytest reported errors or failures (see the output above).")
        ok = False
    else:
        print("PASS: all tests passed.")
    if before != after:
        print("FAIL: the tests CHANGED the real database. Differences:")
        for key in before:
            if before[key] != after[key]:
                print(f"   {key}: {before[key]} -> {after[key]}")
        ok = False
    else:
        print("PASS: the real database is identical before and after the tests.")
    if (after["customers"], after["statements"], after["assessments"]) != (60, 360, 60):
        print("NOTE: expected 60 customers, 360 statements, 60 assessments "
              "(run fix_database.sql first if these differ).")
    if after["statements_not_on_1st"] != 0 or after["statements_of_1001"] != 6:
        print("NOTE: stray statements found (not on the 1st, or customer 1001 does not have exactly 6).")
    print("=" * 60)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
