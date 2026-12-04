from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from .base import BaseProviderClient, NormalizedExchangeRate, ProviderError


class FrankfurterProvider(BaseProviderClient):
    """Frankfurter reference FX API adapter (https://frankfurter.dev/)."""

    provider_name = "FRANKFURTER"
    base_url = "https://api.frankfurter.dev/v1"

    def get_latest_rate(self, base: str = "USD", quote: str = "INR") -> NormalizedExchangeRate:
        url = f"{self.base_url}/latest"
        payload = self._request_json(
            "GET",
            url,
            params={"base": base.upper(), "symbols": quote.upper()},
        )
        return self._parse_rate_payload(payload, base.upper(), quote.upper())

    def get_historical_rate(
        self,
        rate_date: date,
        base: str = "USD",
        quote: str = "INR",
    ) -> NormalizedExchangeRate:
        url = f"{self.base_url}/{rate_date.isoformat()}"
        payload = self._request_json(
            "GET",
            url,
            params={"base": base.upper(), "symbols": quote.upper()},
        )
        return self._parse_rate_payload(payload, base.upper(), quote.upper())

    def _parse_rate_payload(
        self, payload: dict, base: str, quote: str
    ) -> NormalizedExchangeRate:
        if not isinstance(payload, dict):
            raise ProviderError("INVALID_RESPONSE", "Frankfurter response must be a JSON object.")

        rates = payload.get("rates") or {}
        if quote not in rates:
            raise ProviderError(
                "MISSING_RATE",
                f"Frankfurter did not return a {base}/{quote} rate.",
            )

        try:
            obs_date = datetime.strptime(str(payload.get("date")), "%Y-%m-%d").date()
            rate_val = Decimal(str(rates[quote]))
        except (ValueError, InvalidOperation) as exc:
            raise ProviderError(
                "INVALID_RESPONSE",
                "Frankfurter returned invalid rate or date format.",
            ) from exc

        return NormalizedExchangeRate(
            base_currency=base,
            quote_currency=quote,
            rate_date=obs_date,
            exchange_rate=rate_val,
            data_source="FRANKFURTER",
        )
