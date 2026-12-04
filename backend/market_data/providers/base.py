import logging
import time
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


class ProviderError(Exception):
    """Structured error raised by market data provider adapters."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int | None = None,
        retryable: bool = False,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.retryable = retryable


@dataclass(frozen=True)
class NormalizedPrice:
    instrument_identifier: str
    price_date: date
    price: Decimal
    currency: str
    data_source: str
    data_type: str
    provider_timestamp: datetime | None = None


@dataclass(frozen=True)
class NormalizedNAV:
    scheme_code: str
    scheme_name: str
    nav_date: date
    nav: Decimal
    data_source: str = "MFAPI"


@dataclass(frozen=True)
class NormalizedExchangeRate:
    base_currency: str
    quote_currency: str
    rate_date: date
    exchange_rate: Decimal
    data_source: str = "FRANKFURTER"


class BaseProviderClient:
    """Shared HTTP client with bounded retries, exponential backoff, and secret-safe logging."""

    provider_name: str = "BASE"
    base_url: str = ""

    def __init__(self, timeout: int | None = None, max_retries: int = 2, backoff_base: float = 0.5):
        self.timeout = timeout or getattr(settings, "MARKET_DATA_REQUEST_TIMEOUT", 10)
        self.max_retries = max_retries
        self.backoff_base = backoff_base

    def _request_json(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not url.startswith("https://"):
            raise ProviderError("INVALID_URL", "Provider URL must use HTTPS.")

        attempt = 0
        while True:
            try:
                response = requests.request(
                    method=method,
                    url=url,
                    headers=headers,
                    params=params,
                    timeout=self.timeout,
                )
            except requests.Timeout as exc:
                if attempt < self.max_retries:
                    time.sleep(self.backoff_base * (2**attempt))
                    attempt += 1
                    continue
                raise ProviderError(
                    "TIMEOUT",
                    f"{self.provider_name} request timed out after {self.timeout}s.",
                    retryable=True,
                ) from exc
            except requests.RequestException as exc:
                if attempt < self.max_retries:
                    time.sleep(self.backoff_base * (2**attempt))
                    attempt += 1
                    continue
                raise ProviderError(
                    "UNAVAILABLE",
                    f"{self.provider_name} connection error: {exc.__class__.__name__}",
                    retryable=True,
                ) from exc

            if response.status_code in (401, 403):
                raise ProviderError(
                    "AUTH_ERROR",
                    f"{self.provider_name} authentication or plan permission error (HTTP {response.status_code}).",
                    status_code=response.status_code,
                    retryable=False,
                )

            if response.status_code == 429:
                if attempt < self.max_retries:
                    time.sleep(self.backoff_base * (2**attempt))
                    attempt += 1
                    continue
                raise ProviderError(
                    "RATE_LIMIT",
                    f"{self.provider_name} rate limit exceeded (HTTP 429).",
                    status_code=429,
                    retryable=True,
                )

            if response.status_code >= 500:
                if attempt < self.max_retries:
                    time.sleep(self.backoff_base * (2**attempt))
                    attempt += 1
                    continue
                raise ProviderError(
                    "UNAVAILABLE",
                    f"{self.provider_name} server error (HTTP {response.status_code}).",
                    status_code=response.status_code,
                    retryable=True,
                )

            if response.status_code >= 400:
                raise ProviderError(
                    "INVALID_RESPONSE",
                    f"{self.provider_name} rejected request (HTTP {response.status_code}).",
                    status_code=response.status_code,
                    retryable=False,
                )

            try:
                return response.json()
            except ValueError as exc:
                raise ProviderError(
                    "INVALID_RESPONSE",
                    f"{self.provider_name} returned invalid JSON.",
                    status_code=response.status_code,
                ) from exc
