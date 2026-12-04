import uuid
from decimal import Decimal
from django.db import models
from django.db.models import F, Q


class MarketPrice(models.Model):
    """Historical and latest end-of-day market prices / NAVs for assets."""

    class Currency(models.TextChoices):
        INR = "INR", "INR"
        USD = "USD", "USD"

    class DataType(models.TextChoices):
        REAL_TIME = "REAL_TIME", "Real Time"
        DELAYED = "DELAYED", "Delayed"
        END_OF_DAY = "END_OF_DAY", "End of Day"
        HISTORICAL = "HISTORICAL", "Historical"

    class DataStatus(models.TextChoices):
        VALID = "VALID", "Valid"
        STALE = "STALE", "Stale"
        UNAVAILABLE = "UNAVAILABLE", "Unavailable"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    asset = models.ForeignKey(
        "assets.Asset",
        on_delete=models.CASCADE,
        related_name="market_prices",
    )
    price_date = models.DateField(db_index=True)
    price = models.DecimalField(max_digits=20, decimal_places=6)
    currency = models.CharField(max_length=3, choices=Currency.choices)
    data_source = models.CharField(max_length=50)
    provider_timestamp = models.DateTimeField(null=True, blank=True)
    data_type = models.CharField(
        max_length=16,
        choices=DataType.choices,
        default=DataType.END_OF_DAY,
    )
    data_status = models.CharField(
        max_length=16,
        choices=DataStatus.choices,
        default=DataStatus.VALID,
    )
    fetched_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "market_prices"
        ordering = ["-price_date"]
        indexes = [
            models.Index(
                fields=["asset", "-price_date"],
                name="idx_price_asset_date_desc",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["asset", "price_date", "data_source"],
                name="uq_market_price_asset_date_source",
            ),
            models.CheckConstraint(
                check=Q(price__gte=Decimal("0")),
                name="chk_market_price_non_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.asset.symbol} @ {self.price} {self.currency} ({self.price_date})"


class ExchangeRate(models.Model):
    """Historical and daily currency exchange rates (e.g. USD -> INR)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    base_currency = models.CharField(max_length=3)
    quote_currency = models.CharField(max_length=3)
    rate_date = models.DateField(db_index=True)
    exchange_rate = models.DecimalField(max_digits=16, decimal_places=6)
    data_source = models.CharField(max_length=50, default="FRANKFURTER")
    fetched_at = models.DateTimeField(auto_now_add=True, null=True)

    class Meta:
        db_table = "exchange_rates"
        ordering = ["-rate_date"]
        indexes = [
            models.Index(
                fields=["base_currency", "quote_currency", "-rate_date"],
                name="idx_fx_pair_date_desc",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["base_currency", "quote_currency", "rate_date", "data_source"],
                name="uq_fx_pair_date_source",
            ),
            models.CheckConstraint(
                check=Q(exchange_rate__gt=Decimal("0")),
                name="chk_fx_rate_positive",
            ),
            models.CheckConstraint(
                check=~Q(base_currency=F("quote_currency")),
                name="chk_fx_distinct_currencies",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.base_currency}/{self.quote_currency} = {self.exchange_rate} ({self.rate_date})"


class MarketDataSyncLog(models.Model):
    """Audit log for background and manual external market data sync runs."""

    class Provider(models.TextChoices):
        UPSTOX = "UPSTOX", "Upstox"
        MASSIVE = "MASSIVE", "Massive"
        MFAPI = "MFAPI", "MFapi.in"
        FRANKFURTER = "FRANKFURTER", "Frankfurter"

    class DataCategory(models.TextChoices):
        INDIA_STOCKS = "INDIA_STOCKS", "India Stocks"
        US_STOCKS = "US_STOCKS", "US Stocks"
        MUTUAL_FUND_NAV = "MUTUAL_FUND_NAV", "Mutual Fund NAV"
        EXCHANGE_RATES = "EXCHANGE_RATES", "Exchange Rates"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        RUNNING = "RUNNING", "Running"
        SUCCESS = "SUCCESS", "Success"
        PARTIAL = "PARTIAL", "Partial"
        FAILED = "FAILED", "Failed"
        NOT_CONFIGURED = "NOT_CONFIGURED", "Not Configured"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    provider = models.CharField(max_length=24, choices=Provider.choices, db_index=True)
    data_category = models.CharField(max_length=24, choices=DataCategory.choices, db_index=True)
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    records_fetched = models.PositiveIntegerField(default=0)
    records_inserted = models.PositiveIntegerField(default=0)
    records_updated = models.PositiveIntegerField(default=0)
    failures_count = models.PositiveIntegerField(default=0)
    error_summary = models.TextField(blank=True, default="")
    celery_task_id = models.CharField(max_length=128, blank=True, default="")

    class Meta:
        db_table = "market_data_sync_logs"
        ordering = ["-started_at"]
        indexes = [
            models.Index(
                fields=["provider", "data_category", "-started_at"],
                name="idx_sync_provider_cat_started",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.provider} {self.data_category} ({self.status})"
