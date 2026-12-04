import uuid
from django.db import models


class MutualFundScheme(models.Model):
    """
    Mutual fund scheme metadata linked 1:1 to an Asset (asset_type=MUTUAL_FUND).
    """

    class Category(models.TextChoices):
        EQUITY = "EQUITY", "Equity"
        DEBT = "DEBT", "Debt"
        HYBRID = "HYBRID", "Hybrid"
        INDEX = "INDEX", "Index"
        ELSS = "ELSS", "ELSS"
        LIQUID = "LIQUID", "Liquid"
        OTHER = "OTHER", "Other"

    class PlanType(models.TextChoices):
        DIRECT = "DIRECT", "Direct"
        REGULAR = "REGULAR", "Regular"

    class OptionType(models.TextChoices):
        GROWTH = "GROWTH", "Growth"
        IDCW = "IDCW", "IDCW"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        INACTIVE = "INACTIVE", "Inactive"
        CLOSED = "CLOSED", "Closed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    asset = models.OneToOneField(
        "assets.Asset",
        on_delete=models.CASCADE,
        related_name="mutual_fund_scheme",
    )
    scheme_code = models.CharField(max_length=64, unique=True, db_index=True)
    fund_house = models.CharField(max_length=150)
    category = models.CharField(
        max_length=20,
        choices=Category.choices,
        default=Category.EQUITY,
        db_index=True,
    )
    plan_type = models.CharField(
        max_length=16,
        choices=PlanType.choices,
        default=PlanType.DIRECT,
    )
    option_type = models.CharField(
        max_length=16,
        choices=OptionType.choices,
        default=OptionType.GROWTH,
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.ACTIVE,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "mutual_fund_schemes"
        ordering = ["asset__name"]

    def __str__(self) -> str:
        return f"{self.asset.name} [{self.scheme_code}]"
