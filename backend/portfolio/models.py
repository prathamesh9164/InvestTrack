import uuid
from decimal import Decimal
from django.db import models
from django.db.models import Q


class Dividend(models.Model):
    """Tracks cash dividends received from equity or ETF holdings."""

    class Currency(models.TextChoices):
        INR = "INR", "INR"
        USD = "USD", "USD"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    asset = models.ForeignKey(
        "assets.Asset",
        on_delete=models.PROTECT,
        related_name="dividends",
    )
    ex_date = models.DateField(db_index=True)
    payment_date = models.DateField(null=True, blank=True)
    amount_per_unit = models.DecimalField(max_digits=16, decimal_places=6)
    currency = models.CharField(max_length=3, choices=Currency.choices)
    units_eligible = models.DecimalField(max_digits=20, decimal_places=6)
    total_received = models.DecimalField(max_digits=18, decimal_places=4)

    class Meta:
        db_table = "dividends"
        ordering = ["-ex_date"]
        constraints = [
            models.CheckConstraint(
                check=Q(amount_per_unit__gte=Decimal("0"))
                & Q(units_eligible__gte=Decimal("0"))
                & Q(total_received__gte=Decimal("0")),
                name="chk_dividend_non_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.asset.symbol} dividend {self.total_received} {self.currency} ({self.ex_date})"


class PortfolioSnapshot(models.Model):
    """Daily aggregated portfolio valuation and P&L snapshot in INR."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    snapshot_date = models.DateField(unique=True, db_index=True)
    valuation_timestamp = models.DateTimeField(null=True, blank=True)
    total_market_value_inr = models.DecimalField(
        max_digits=20, decimal_places=2, null=True, blank=True
    )
    total_cost_basis_inr = models.DecimalField(max_digits=20, decimal_places=2)
    realized_pnl_inr = models.DecimalField(max_digits=20, decimal_places=2)
    unrealized_pnl_inr = models.DecimalField(
        max_digits=20, decimal_places=2, null=True, blank=True
    )
    total_pnl_inr = models.DecimalField(
        max_digits=20, decimal_places=2, null=True, blank=True
    )
    external_cash_flow_inr = models.DecimalField(
        max_digits=20,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    held_assets_count = models.PositiveIntegerField(default=0)
    valuation_completeness = models.CharField(max_length=16, default="COMPLETE")
    missing_price_count = models.PositiveIntegerField(default=0)
    missing_fx_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "portfolio_snapshots"
        ordering = ["-snapshot_date"]

    def __str__(self) -> str:
        return f"PortfolioSnapshot {self.snapshot_date}: ₹{self.total_market_value_inr}"


class HoldingSnapshot(models.Model):
    """Per-asset position snapshot captured as part of a daily PortfolioSnapshot."""

    class Currency(models.TextChoices):
        INR = "INR", "INR"
        USD = "USD", "USD"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    portfolio_snapshot = models.ForeignKey(
        PortfolioSnapshot,
        on_delete=models.CASCADE,
        related_name="holdings",
    )
    asset = models.ForeignKey(
        "assets.Asset",
        on_delete=models.PROTECT,
        related_name="holding_snapshots",
    )
    quantity = models.DecimalField(max_digits=20, decimal_places=6)
    average_cost = models.DecimalField(max_digits=20, decimal_places=6)
    market_price = models.DecimalField(
        max_digits=20, decimal_places=6, null=True, blank=True
    )
    market_value = models.DecimalField(
        max_digits=20, decimal_places=4, null=True, blank=True
    )
    market_value_inr = models.DecimalField(
        max_digits=20, decimal_places=2, null=True, blank=True
    )
    cost_basis = models.DecimalField(max_digits=20, decimal_places=4)
    cost_basis_inr = models.DecimalField(
        max_digits=20, decimal_places=2, default=Decimal("0.00")
    )
    realized_pnl = models.DecimalField(
        max_digits=20, decimal_places=4, default=Decimal("0.0000")
    )
    realized_pnl_inr = models.DecimalField(
        max_digits=20, decimal_places=2, default=Decimal("0.00")
    )
    unrealized_pnl = models.DecimalField(
        max_digits=20, decimal_places=4, null=True, blank=True
    )
    unrealized_pnl_inr = models.DecimalField(
        max_digits=20, decimal_places=2, null=True, blank=True
    )
    currency = models.CharField(max_length=3, choices=Currency.choices)
    exchange_rate_to_inr = models.DecimalField(
        max_digits=16,
        decimal_places=6,
        null=True,
        blank=True,
    )
    source_price_date = models.DateField(null=True, blank=True)
    valuation_status = models.CharField(max_length=20, default="AVAILABLE")
    is_stale_price = models.BooleanField(default=False)

    class Meta:
        db_table = "holding_snapshots"
        indexes = [
            models.Index(
                fields=["asset", "portfolio_snapshot"],
                name="idx_hold_snap_asset_port",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["portfolio_snapshot", "asset"],
                name="uq_holding_snapshot_portfolio_asset",
            ),
            models.CheckConstraint(
                check=Q(quantity__gte=Decimal("0")),
                name="chk_holding_quantity_non_negative",
            ),
            models.CheckConstraint(
                check=Q(exchange_rate_to_inr__isnull=True)
                | Q(exchange_rate_to_inr__gt=Decimal("0")),
                name="chk_holding_fx_rate_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.portfolio_snapshot.snapshot_date} - {self.asset.symbol}: {self.quantity}"
