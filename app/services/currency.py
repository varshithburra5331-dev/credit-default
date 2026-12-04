"""
app/services/currency.py - Centralized USD-to-INR currency conversion and formatting.

Reads the exchange rate (1 USD = 93.13 INR) from config/currency.json so it is
never duplicated across the codebase.
"""

import json
from typing import Any, Dict

from app.config import BASE_DIR

CURRENCY_CONFIG_PATH = BASE_DIR / "config" / "currency.json"


def load_currency_config() -> Dict[str, Any]:
    """Load centralized currency configuration from config/currency.json."""
    with open(CURRENCY_CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def get_exchange_rate() -> float:
    """Return the configured base-to-INR exchange rate."""
    return float(load_currency_config().get("exchange_rate", 93.13))


def to_inr(amount: float) -> float:
    """Convert a base-currency amount to INR using the centralized rate."""
    return round(float(amount) * get_exchange_rate(), 2)


def _format_indian_grouping(integer_str: str) -> str:
    """Format an integer digit string using Indian numbering (xx,xx,xxx)."""
    if len(integer_str) <= 3:
        return integer_str
    last_three = integer_str[-3:]
    rest = integer_str[:-3]
    groups = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    return ",".join(reversed(groups)) + "," + last_three


def format_inr(amount: float, decimals: int = 2) -> str:
    """Convert a base amount to INR and format with ₹ and Indian grouping."""
    inr_val = round(float(amount) * get_exchange_rate(), decimals)
    sign = "-" if inr_val < 0 else ""
    abs_val = abs(inr_val)
    if decimals > 0:
        fixed = f"{abs_val:.{decimals}f}"
        int_part, dec_part = fixed.split(".")
        return f"{sign}₹{_format_indian_grouping(int_part)}.{dec_part}"
    int_part = f"{abs_val:.0f}"
    return f"{sign}₹{_format_indian_grouping(int_part)}"
