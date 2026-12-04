from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import quote

from django.conf import settings
from django.utils import timezone

from .base import BaseProviderClient, NormalizedPrice, ProviderError


class UpstoxProvider(BaseProviderClient):
    """Upstox Developer API adapter for Indian NSE/BSE quotes and V3 historical candles."""

    provider_name = "UPSTOX"
    base_url = "https://api.upstox.com"

    def _auth_headers(self) -> dict[str, str]:
        token = getattr(settings, "UPSTOX_ANALYTICS_TOKEN", "")
        if not token:
            raise ProviderError(
                "NOT_CONFIGURED",
                "UPSTOX_ANALYTICS_TOKEN is not configured in backend environment.",
            )
        return {
            "Accept": "application/json",
            "Authorization": f"Bearer {token}",
        }

    def is_configured(self) -> bool:
        return bool(getattr(settings, "UPSTOX_ANALYTICS_TOKEN", ""))

    def get_quotes(self, instrument_keys: list[str]) -> list[NormalizedPrice]:
        if not instrument_keys:
            return []

        url = f"{self.base_url}/v2/market-quote/quotes"
        payload = self._request_json(
            "GET",
            url,
            headers=self._auth_headers(),
            params={"instrument_key": ",".join(instrument_keys)},
        )
        data = payload.get("data") or {}
        if not isinstance(data, dict):
            raise ProviderError("INVALID_RESPONSE", "Upstox quote payload missing 'data' object.")

        results: list[NormalizedPrice] = []
        today = timezone.localdate()
        for key, quote_obj in data.items():
            if not isinstance(quote_obj, dict):
                continue
            instrument_token = str(quote_obj.get("instrument_token") or key)
            raw_price = quote_obj.get("last_price")
            if raw_price is None:
                continue
            try:
                price_val = Decimal(str(raw_price))
            except (InvalidOperation, ValueError):
                continue

            ts_raw = quote_obj.get("timestamp")
            obs_dt = None
            obs_date = today
            if ts_raw:
                try:
                    obs_dt = datetime.fromisoformat(str(ts_raw).replace("Z", "+00:00"))
                    obs_date = obs_dt.date()
                except ValueError:
                    obs_dt = None

            results.append(
                NormalizedPrice(
                    instrument_identifier=instrument_token,
                    price_date=obs_date,
                    price=price_val,
                    currency="INR",
                    data_source="UPSTOX",
                    data_type="DELAYED",
                    provider_timestamp=obs_dt,
                )
            )
        return results

    def get_historical_candles(
        self,
        instrument_key: str,
        from_date: date,
        to_date: date,
    ) -> list[NormalizedPrice]:
        encoded_key = quote(instrument_key, safe="")
        url = (
            f"{self.base_url}/v3/historical-candle/"
            f"{encoded_key}/days/1/{to_date.isoformat()}/{from_date.isoformat()}"
        )
        payload = self._request_json("GET", url, headers=self._auth_headers())
        candles = (payload.get("data") or {}).get("candles") or []
        if not isinstance(candles, list):
            raise ProviderError("INVALID_RESPONSE", "Upstox historical candles format invalid.")

        results: list[NormalizedPrice] = []
        for candle in candles:
            if not isinstance(candle, list) or len(candle) < 5:
                continue
            try:
                obs_dt = datetime.fromisoformat(str(candle[0]).replace("Z", "+00:00"))
                close_price = Decimal(str(candle[4]))
            except (ValueError, InvalidOperation):
                continue

            results.append(
                NormalizedPrice(
                    instrument_identifier=instrument_key,
                    price_date=obs_dt.date(),
                    price=close_price,
                    currency="INR",
                    data_source="UPSTOX",
                    data_type="END_OF_DAY",
                    provider_timestamp=obs_dt,
                )
            )
        return results
