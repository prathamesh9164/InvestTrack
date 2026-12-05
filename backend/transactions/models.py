import uuid
from decimal import Decimal
from django.db import models
from django.db.models import F, Q


class ImportBatch(models.Model):
    """Tracks bulk CSV/Excel transaction import runs and row-level outcomes."""

    class ImportType(models.TextChoices):
        CSV = "CSV", "CSV"
        EXCEL = "EXCEL", "Excel"
        PDF = "PDF", "PDF"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PROCESSING = "PROCESSING", "Processing"
        COMPLETED = "COMPLETED", "Completed"
        PARTIAL = "PARTIAL", "Partial"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    filename = models.CharField(max_length=255)
    import_type = models.CharField(max_length=16, choices=ImportType.choices)
    file_hash = models.CharField(max_length=64, blank=True, default="", db_index=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    total_rows = models.PositiveIntegerField(default=0)
    successful_rows = models.PositiveIntegerField(default=0)
    failed_rows = models.PositiveIntegerField(default=0)
    duplicate_rows = models.PositiveIntegerField(default=0)
    error_report = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "import_batches"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                check=Q(successful_rows__lte=F("total_rows"))
                & Q(failed_rows__lte=F("total_rows"))
                & Q(duplicate_rows__lte=F("total_rows")),
                name="chk_import_batch_row_bounds",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.filename} ({self.status})"


class Transaction(models.Model):
    """
    Immutable-first ledger of buy and sell transactions.
    Holdings are always derived from this ledger.
    """

    class TransactionType(models.TextChoices):
        BUY = "BUY", "Buy"
        SELL = "SELL", "Sell"

    class Source(models.TextChoices):
        MANUAL = "MANUAL", "Manual"
        IMPORT = "IMPORT", "Import"
        SIP = "SIP", "SIP"

    class Currency(models.TextChoices):
        INR = "INR", "INR"
        USD = "USD", "USD"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    asset = models.ForeignKey(
        "assets.Asset",
        on_delete=models.PROTECT,
        related_name="transactions",
    )
    transaction_type = models.CharField(
        max_length=8,
        choices=TransactionType.choices,
        db_index=True,
    )
    transaction_date = models.DateField(db_index=True)
    quantity = models.DecimalField(max_digits=20, decimal_places=6)
    unit_price = models.DecimalField(max_digits=20, decimal_places=6)
    brokerage = models.DecimalField(
        max_digits=16,
        decimal_places=4,
        default=Decimal("0.0000"),
    )
    taxes = models.DecimalField(
        max_digits=16,
        decimal_places=4,
        default=Decimal("0.0000"),
    )
    other_charges = models.DecimalField(
        max_digits=16,
        decimal_places=4,
        default=Decimal("0.0000"),
    )
    currency = models.CharField(max_length=3, choices=Currency.choices)
    exchange_rate_to_inr = models.DecimalField(
        max_digits=16,
        decimal_places=6,
        default=Decimal("1.000000"),
    )
    notes = models.TextField(blank=True, default="")
    external_reference = models.CharField(max_length=100, blank=True, default="", db_index=True)
    source = models.CharField(
        max_length=16,
        choices=Source.choices,
        default=Source.MANUAL,
        db_index=True,
    )
    import_batch = models.ForeignKey(
        ImportBatch,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="transactions",
    )
    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "transactions"
        ordering = ["-transaction_date", "-created_at"]
        indexes = [
            models.Index(
                fields=["asset", "transaction_date"],
                name="idx_tx_asset_date",
            ),
            models.Index(
                fields=["asset", "is_deleted", "transaction_date"],
                name="idx_tx_asset_active_date",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                check=Q(quantity__gt=Decimal("0")),
                name="chk_tx_quantity_positive",
            ),
            models.CheckConstraint(
                check=Q(unit_price__gt=Decimal("0")),
                name="chk_tx_unit_price_positive",
            ),
            models.CheckConstraint(
                check=Q(brokerage__gte=Decimal("0"))
                & Q(taxes__gte=Decimal("0"))
                & Q(other_charges__gte=Decimal("0")),
                name="chk_tx_charges_non_negative",
            ),
            models.CheckConstraint(
                check=Q(exchange_rate_to_inr__gt=Decimal("0")),
                name="chk_tx_fx_rate_positive",
            ),
        ]

    @property
    def gross_value(self) -> Decimal:
        return self.quantity * self.unit_price

    @property
    def total_charges(self) -> Decimal:
        return self.brokerage + self.taxes + self.other_charges

    @property
    def net_value(self) -> Decimal:
        if self.transaction_type == self.TransactionType.BUY:
            return self.gross_value + self.total_charges
        return self.gross_value - self.total_charges

    def __str__(self) -> str:
        return f"{self.transaction_type} {self.quantity} {self.asset.symbol} @ {self.unit_price}"


class TransactionAudit(models.Model):
    """Immutable audit trail for every transaction creation, edit, and soft deletion."""

    class Action(models.TextChoices):
        CREATE = "CREATE", "Create"
        UPDATE = "UPDATE", "Update"
        DELETE = "DELETE", "Delete"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transaction = models.ForeignKey(
        Transaction,
        on_delete=models.CASCADE,
        related_name="audits",
    )
    action = models.CharField(max_length=16, choices=Action.choices, db_index=True)
    old_values = models.JSONField(null=True, blank=True)
    new_values = models.JSONField(null=True, blank=True)
    changed_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "transaction_audits"
        ordering = ["-changed_at"]
        indexes = [
            models.Index(
                fields=["transaction", "-changed_at"],
                name="idx_tx_audit_tx_changed",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.action} on {self.transaction_id} @ {self.changed_at}"
