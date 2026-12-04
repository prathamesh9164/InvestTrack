from datetime import date
from decimal import Decimal

from market_data.models import ExchangeRate


def get_latest_usd_inr_rate() -> tuple[Decimal | None, date | None]:
    """
    Fetch the most recent stored USD -> INR exchange rate.
    Returns (None, None) if no rate is stored.
    """
    rate_obj = (
        ExchangeRate.objects.filter(base_currency="USD", quote_currency="INR")
        .order_by("-rate_date")
        .first()
    )
    if rate_obj is None:
        return None, None
    return rate_obj.exchange_rate, rate_obj.rate_date


def convert_to_inr(
    amount: Decimal,
    currency: str,
    usd_inr_rate: Decimal | None,
) -> Decimal | None:
    """
    Convert an amount in INR or USD to INR using the supplied exchange rate.
    Returns None if USD conversion is requested without a valid rate.
    """
    if currency == "INR":
        return amount
    if currency == "USD":
        if usd_inr_rate is None or usd_inr_rate <= Decimal("0"):
            return None
        return amount * usd_inr_rate
    return None
