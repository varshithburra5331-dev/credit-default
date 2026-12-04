"""
tests/test_currency.py - Verify centralized USD-to-INR currency conversion (1 USD = ₹93.13 INR).
"""

from pathlib import Path
from app.config import BASE_DIR
from app.services.currency import format_inr, get_exchange_rate, to_inr


def test_exchange_rate_and_conversions():
    """Verify centralized exchange rate 93.13 and exact Indian formatting."""
    assert get_exchange_rate() == 93.13
    assert to_inr(1000.0) == 93130.0
    assert to_inr(250.0) == 23282.5
    assert format_inr(1000.0) == "₹93,130.00"
    assert format_inr(250.0) == "₹23,282.50"
    assert format_inr(100000.0, decimals=0) == "₹93,13,000"


def test_no_old_currency_symbols_left_in_app_or_static():
    """Ensure no NT$ currency symbols remain in app/ or static/."""
    for folder in ("app", "static"):
        for path in (BASE_DIR / folder).rglob("*"):
            if path.is_file() and path.suffix in {".py", ".js", ".html", ".css"}:
                content = path.read_text(encoding="utf-8", errors="ignore")
                assert "NT$" not in content, f"Found leftover NT$ in {path}"
