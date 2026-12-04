"""
tests/conftest.py - Isolate ALL pytest runs into `credit_tracker_test`.

Uses the pre-created `credit_tracker_test` database:
1. Creates all tables from db/schema.sql.
2. Rebinds app.db.engine and SessionLocal to `credit_tracker_test`.
3. Seeds `credit_tracker_test` using db.seed.seed_database() so tests
   using seeded IDs (e.g., 1001, 1021, 1041) work without touching `credit_tracker`.
4. Drops all tables in `credit_tracker_test` at the end of the session.
"""

from urllib.parse import quote_plus
import pytest
from sqlalchemy import create_engine, text

import app.db as app_db
from app.config import BASE_DIR, settings
from db.seed import seed_database

TEST_DB_NAME = "credit_tracker_test"
ALL_TABLES = ("flags", "assessments", "statements", "customers", "reason_codes", "settings")


def _test_db_url() -> str:
    user = quote_plus(settings.db_user)
    pw = quote_plus(settings.db_password)
    return (
        f"mysql+pymysql://{user}:{pw}"
        f"@{settings.db_host}:{settings.db_port}/{TEST_DB_NAME}?charset=utf8mb4"
    )


def _drop_test_tables(test_engine) -> None:
    with test_engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        for tbl in ALL_TABLES:
            conn.execute(text(f"DROP TABLE IF EXISTS {tbl}"))
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))


@pytest.fixture(scope="session", autouse=True)
def isolated_test_database():
    """Create schema + seed data in `credit_tracker_test` and drop tables on teardown."""
    test_engine = create_engine(_test_db_url(), pool_pre_ping=True, future=True)

    # 1. Clean slate + create schema from db/schema.sql inside credit_tracker_test
    _drop_test_tables(test_engine)
    schema_sql = (BASE_DIR / "db" / "schema.sql").read_text(encoding="utf-8")
    schema_sql = schema_sql.replace("USE credit_tracker;", f"USE {TEST_DB_NAME};")
    # Strip full-line SQL comments BEFORE splitting on ';' (comments may contain ';')
    no_comments = "\n".join(
        line for line in schema_sql.splitlines() if not line.strip().startswith("--")
    )

    raw_conn = test_engine.raw_connection()
    try:
        cursor = raw_conn.cursor()
        for stmt in no_comments.split(";"):
            cleaned = stmt.strip()
            if cleaned and len(cleaned) > 3:
                cursor.execute(cleaned)
        raw_conn.commit()
    finally:
        raw_conn.close()

    # 2. Rebind app.db engine & SessionLocal in place so all modules/tests use credit_tracker_test
    app_db.engine = test_engine
    app_db.SessionLocal.configure(bind=test_engine)

    # 3. Seed credit_tracker_test using the exact same logic as db/seed.py
    seed_database()

    yield

    # 4. Drop tables from credit_tracker_test at the end of the test session
    _drop_test_tables(test_engine)
    test_engine.dispose()
