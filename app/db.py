"""
app/db.py - SQLAlchemy database engine, session helper, and health check.
"""

from typing import Generator, Tuple
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings

# Create the SQLAlchemy engine; pool_pre_ping avoids stale MySQL connections
_connect_args = {"ssl": {}} if settings.db_ssl else {}
engine = create_engine(
    settings.database_url,
    connect_args=_connect_args,
    pool_pre_ping=True,
    future=True,
)

# Factory for per-request database sessions
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def get_db() -> Generator[Session, None, None]:
    """Yield a SQLAlchemy session and ensure it closes after the request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_db_connection() -> Tuple[bool, str]:
    """
    Test the MySQL connection with a lightweight SELECT 1 query.

    Returns:
        (True, "connected") on success, or (False, clear_error_message) on failure.
    """
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, "connected"
    except SQLAlchemyError as exc:
        # Provide a clear, actionable message without leaking credentials
        return False, (
            f"Database connection failed for '{settings.db_name}' on "
            f"{settings.db_host}:{settings.db_port} ({type(exc).__name__}). "
            "Check that MySQL is running and .env credentials are valid."
        )

