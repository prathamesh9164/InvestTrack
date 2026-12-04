import uuid
from decimal import Decimal
from django.db import models
from django.db.models import F, Q


class SIPPlan(models.Model):
    """Recurring Systematic Investment Plan configuration for an asset."""

    class Frequency(models.TextChoices):
        MONTHLY = "MONTHLY", "Monthly"
        WEEKLY = "WEEKLY", "Weekly"
        QUARTERLY = "QUARTERLY", "Quarterly"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        PAUSED = "PAUSED", "Paused"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    class Currency(models.TextChoices):
        INR = "INR", "INR"
        USD = "USD", "USD"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    asset = models.ForeignKey(
        "assets.Asset",
        on_delete=models.PROTECT,
        related_name="sip_plans",
    )
    name = models.CharField(max_length=150, blank=True, default="")
    monthly_amount = models.DecimalField(max_digits=16, decimal_places=2)
    currency = models.CharField(
        max_length=3,
        choices=Currency.choices,
        default=Currency.INR,
    )
    frequency = models.CharField(
        max_length=16,
        choices=Frequency.choices,
        default=Frequency.MONTHLY,
    )
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    installment_day = models.PositiveSmallIntegerField()
    next_installment_date = models.DateField(null=True, blank=True, db_index=True)
    total_planned_installments = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.ACTIVE,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sip_plans"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                check=Q(monthly_amount__gt=Decimal("0")),
                name="chk_sip_amount_positive",
            ),
            models.CheckConstraint(
                check=Q(installment_day__gte=1) & Q(installment_day__lte=31),
                name="chk_sip_installment_day_range",
            ),
            models.CheckConstraint(
                check=Q(end_date__isnull=True) | Q(end_date__gte=F("start_date")),
                name="chk_sip_end_after_start",
            ),
        ]

    def __str__(self) -> str:
        label = self.name or self.asset.name
        return f"SIP {label} - {self.monthly_amount} {self.currency}"


class SIPInstallment(models.Model):
    """
    Individual scheduled, executed, skipped, or failed SIP installment.
    Only EXECUTED installments linked to a Transaction count toward invested capital.
    """

    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        EXECUTED = "EXECUTED", "Executed"
        SKIPPED = "SKIPPED", "Skipped"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sip_plan = models.ForeignKey(
        SIPPlan,
        on_delete=models.CASCADE,
        related_name="installments",
    )
    due_date = models.DateField(db_index=True)
    expected_amount = models.DecimalField(
        max_digits=16,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    actual_amount = models.DecimalField(
        max_digits=16,
        decimal_places=2,
        null=True,
        blank=True,
    )
    execution_date = models.DateField(null=True, blank=True)
    nav = models.DecimalField(
        max_digits=20,
        decimal_places=6,
        null=True,
        blank=True,
    )
    units_allotted = models.DecimalField(
        max_digits=20,
        decimal_places=6,
        null=True,
        blank=True,
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.SCHEDULED,
        db_index=True,
    )
    transaction = models.OneToOneField(
        "transactions.Transaction",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sip_installment",
    )
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sip_installments"
        ordering = ["due_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["sip_plan", "due_date"],
                name="uq_sip_installment_plan_due_date",
            ),
            models.CheckConstraint(
                check=~Q(status="EXECUTED") | Q(transaction__isnull=False),
                name="chk_sip_executed_requires_transaction",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.sip_plan.asset.symbol} {self.due_date} ({self.status})"
