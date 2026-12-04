from datetime import date, datetime, timezone as dt_timezone
from decimal import Decimal, InvalidOperation

from django.conf import settings

from .base import BaseProviderClient, NormalizedPrice, ProviderError


class MassiveProvider(BaseProviderClient):
    """Massive Stocks REST API adapter for US equities/ETFs (Basic free plan: EOD aggregates)."""

    provider_name = "MASSIVE"
    base_url = "https://api.massive.com"

    def _auth_headers(self) -> dict[str, str]:
        api_key = getattr(settings, "MASSIVE_API_KEY", "")
        if not api_key:
            raise ProviderError(
                "NOT_CONFIGURED",
                "MASSIVE_API_KEY is not configured in backend environment.",
            )
        return {
            "Accept": "application/json",
            "Authorization": f"Bearer {api_key}",
        }

    def is_configured(self) -> bool:
        return bool(getattr(settings, "MASSIVE_API_KEY", ""))

    def get_previous_close(self, ticker: str) -> NormalizedPrice | None:
        clean_ticker = ticker.strip().upper()
        url = f"{self.base_url}/v2/aggs/ticker/{clean_ticker}/prev"
        payload = self._request_json(
            "GET",
            url,
            headers=self._auth_headers(),
            params={"adjusted": "true"},
        )
        bars = payload.get("results") or []
        if not bars:
            return None
        return self._parse_bar(clean_ticker, bars[0])

    def get_daily_aggregates(
        self,
        ticker: str,
        from_date: date,
        to_date: date,
    ) -> list[NormalizedPrice]:
        clean_ticker = ticker.strip().upper()
        url = (
            f"{self.base_url}/v2/aggs/ticker/{clean_ticker}/range/1/day/"
            f"{from_date.isoformat()}/{to_date.isoformat()}"
        )
        payload = self._request_json(
            "GET",
            url,
            headers=self._auth_headers(),
            params={"adjusted": "true", "sort": "desc", "limit": 50},
        )
        bars = payload.get("results") or []
        parsed: list[NormalizedPrice] = []
        for bar in bars:
            item = self._parse_bar(clean_ticker, bar)
            if item is not None:
                parsed.append(item)
        return parsed

    def _parse_bar(self, ticker: str, bar: dict) -> NormalizedPrice | None:
        if not isinstance(bar, dict):
            return None
        raw_close = bar.get("c")
        raw_ts = bar.get("t")
        if raw_close is None or raw_ts is None:
            return None
        try:
            close_price = Decimal(str(raw_close))
            ts_seconds = float(raw_ts) / 1000.0
            obs_dt = datetime.fromtimestamp(ts_seconds, tz=dt_timezone.utc)
        except (InvalidOperation, ValueError, TypeError):
            return None

        return NormalizedPrice(
            instrument_identifier=ticker,
            price_date=obs_dt.date(),
            price=close_price,
            currency="USD",
            data_source="MASSIVE",
            data_type="END_OF_DAY",
            provider_timestamp=obs_dt,
        )
