import uuid
from django.db import models
from django.db.models import Q


class Asset(models.Model):
    """Master catalog of investable instruments across Indian and US markets."""

    class AssetType(models.TextChoices):
        STOCK = "STOCK", "Stock"
        MUTUAL_FUND = "MUTUAL_FUND", "Mutual Fund"
        ETF = "ETF", "ETF"

    class Market(models.TextChoices):
        INDIA = "INDIA", "India"
        US = "US", "United States"

    class Currency(models.TextChoices):
        INR = "INR", "INR"
        USD = "USD", "USD"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    asset_type = models.CharField(max_length=20, choices=AssetType.choices, db_index=True)
    market = models.CharField(max_length=10, choices=Market.choices, db_index=True)
    exchange = models.CharField(max_length=32, blank=True, default="")
    symbol = models.CharField(max_length=64, db_index=True)
    currency = models.CharField(max_length=3, choices=Currency.choices)
    isin = models.CharField(max_length=12, null=True, blank=True, db_index=True)
    external_identifier = models.CharField(max_length=128, null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "assets"
        ordering = ["name"]
        indexes = [
            models.Index(fields=["market", "asset_type"], name="idx_asset_market_type"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["market", "exchange", "symbol"],
                name="uq_asset_market_exchange_symbol",
            ),
            models.UniqueConstraint(
                fields=["isin"],
                condition=Q(isin__isnull=False) & ~Q(isin=""),
                name="uq_asset_isin_non_empty",
            ),
        ]

    def __str__(self) -> str:
        exch = f"{self.exchange}:" if self.exchange else ""
        return f"{exch}{self.symbol} ({self.name})"
