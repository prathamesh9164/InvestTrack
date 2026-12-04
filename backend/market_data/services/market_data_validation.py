from datetime import date, timedelta
from decimal import Decimal
from django.utils import timezone


def validate_normalized_price(
    *,
    price: Decimal,
    currency: str,
    expected_currency: str,
    price_date: date,
) -> tuple[bool, str]:
    if price <= Decimal("0"):
        return False, "Price must be greater than zero."
    if currency != expected_currency:
        return False, f"Currency mismatch: expected {expected_currency}, got {currency}."
    if price_date > timezone.localdate() + timedelta(days=1):
        return False, f"Invalid future price date: {price_date.isoformat()}."
    return True, ""


def validate_exchange_rate(rate: Decimal, base: str, quote: str) -> tuple[bool, str]:
    if rate <= Decimal("0"):
        return False, "Exchange rate must be greater than zero."
    if base == quote:
        return False, "Base and quote currencies must differ."
    return True, ""


def is_price_stale(
    price_date: date | None,
    market: str,
    *,
    reference_date: date | None = None,
    max_age_days: int = 4,
) -> bool:
    """
    Identify stale stored prices based on observation date.
    Accounts for weekends/holidays with a conservative default threshold of 4 calendar days.
    """
    if price_date is None:
        return True
    ref = reference_date or timezone.localdate()
    return (ref - price_date).days > max_age_days
