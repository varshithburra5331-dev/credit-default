"""
app/config.py - Loads environment variables from .env and defines project paths.

Note: This app is for local demonstration only (no login/auth). Extra keys
such as SECRET_KEY in .env are intentionally ignored.
"""

import os
from pathlib import Path
from urllib.parse import quote_plus
from dotenv import load_dotenv

# Resolve the repository root (one level above app/)
BASE_DIR = Path(__file__).resolve().parent.parent

# Load .env from the project root if it exists (does not overwrite real env vars)
load_dotenv(BASE_DIR / ".env")


class Settings:
    """Holds database settings and file paths for the application."""

    def __init__(self) -> None:
        # Read MySQL connection values from environment variables
        self.db_host: str = os.getenv("DB_HOST", "127.0.0.1")
        self.db_port: str = os.getenv("DB_PORT", "3306")
        self.db_user: str = os.getenv("DB_USER", "root")
        self.db_password: str = os.getenv("DB_PASSWORD", "")
        self.db_name: str = os.getenv("DB_NAME", "credit_tracker")
        self.db_ssl: bool = os.getenv("DB_SSL", "").strip().lower() in {"1", "true", "yes", "require"}
        self._database_url_override: str = os.getenv("DATABASE_URL", "").strip()

        # Model artifact paths at the workspace root (read-only)
        self.model_path: Path = BASE_DIR / "credit_default_model.joblib"
        self.columns_path: Path = BASE_DIR / "feature_columns.json"
        self.model_info_path: Path = BASE_DIR / "model_info.json"

    @property
    def database_url(self) -> str:
        """Build a SQLAlchemy MySQL+PyMySQL URL with URL-encoded credentials."""
        if self._database_url_override:
            return self._database_url_override
        user = quote_plus(self.db_user)
        password = quote_plus(self.db_password)
        return (
            f"mysql+pymysql://{user}:{password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}?charset=utf8mb4"
        )


settings = Settings()

