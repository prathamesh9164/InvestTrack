from decimal import Decimal, ROUND_HALF_UP
from django.db.models import Sum
from django.utils import timezone
from rest_framework import serializers

from market_data.models import MarketPrice
from .models import SIPInstallment, SIPPlan


class SIPInstallmentSerializer(serializers.ModelSerializer):
    is_historical = serializers.SerializerMethodField()

    class Meta:
        model = SIPInstallment
        fields = [
            "id",
            "sip_plan",
            "due_date",
            "is_historical",
            "expected_amount",
            "actual_amount",
            "execution_date",
            "nav",
            "units_allotted",
            "status",
            "transaction",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_is_historical(self, obj: SIPInstallment) -> bool:
        return obj.due_date <= timezone.localdate()


class SIPPlanSerializer(serializers.ModelSerializer):
    scheme_id = serializers.UUIDField(source="asset.mutual_fund_scheme.id", read_only=True)
    scheme_name = serializers.CharField(source="asset.name", read_only=True)
    scheme_code = serializers.CharField(source="asset.symbol", read_only=True)
    total_installments = serializers.SerializerMethodField()
    executed_count = serializers.SerializerMethodField()
    scheduled_count = serializers.SerializerMethodField()
    historical_pending_count = serializers.SerializerMethodField()
    skipped_count = serializers.SerializerMethodField()
    failed_count = serializers.SerializerMethodField()
    total_invested_amount = serializers.SerializerMethodField()
    total_accumulated_units = serializers.SerializerMethodField()
    current_nav = serializers.SerializerMethodField()
    current_nav_date = serializers.SerializerMethodField()
    current_market_value = serializers.SerializerMethodField()
    unrealized_pnl = serializers.SerializerMethodField()

    class Meta:
        model = SIPPlan
        fields = [
            "id",
            "asset",
            "scheme_id",
            "scheme_name",
            "scheme_code",
            "name",
            "monthly_amount",
            "currency",
            "frequency",
            "start_date",
            "end_date",
            "installment_day",
            "next_installment_date",
            "total_planned_installments",
            "status",
            "total_installments",
            "executed_count",
            "scheduled_count",
            "historical_pending_count",
            "skipped_count",
            "failed_count",
            "total_invested_amount",
            "total_accumulated_units",
            "current_nav",
            "current_nav_date",
            "current_market_value",
            "unrealized_pnl",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def _latest_nav_obj(self, obj: SIPPlan) -> MarketPrice | None:
        cache_attr = "_cached_latest_nav"
        if not hasattr(obj, cache_attr):
            latest_row = (
                MarketPrice.objects.filter(
                    asset=obj.asset,
                    data_status=MarketPrice.DataStatus.VALID,
                    price__gt=Decimal("0"),
                )
                .order_by("-price_date", "-fetched_at")
                .first()
            )
            if latest_row is not None:
                same_date = list(
                    MarketPrice.objects.filter(
                        asset=obj.asset,
                        price_date=latest_row.price_date,
                        data_status=MarketPrice.DataStatus.VALID,
                        price__gt=Decimal("0"),
                    ).order_by("-fetched_at")
                )
                priority = {
                    "MANUAL": 0,
                    "MFAPI": 1,
                    "STATEMENT_NAV": 2,
                    "CALCULATED_FROM_UNITS": 3,
                }
                same_date.sort(key=lambda r: priority.get(r.data_source, 4))
                latest_row = same_date[0] if same_date else latest_row
            setattr(obj, cache_attr, latest_row)
        return getattr(obj, cache_attr)

    def _executed_totals(self, obj: SIPPlan) -> tuple[Decimal, Decimal]:
        cache_attr = "_cached_exec_totals"
        if not hasattr(obj, cache_attr):
            agg = obj.installments.filter(status=SIPInstallment.Status.EXECUTED).aggregate(
                total_amt=Sum("actual_amount"),
                total_units=Sum("units_allotted"),
            )
            amt = agg["total_amt"] or Decimal("0.00")
            units = agg["total_units"] or Decimal("0.000000")
            setattr(obj, cache_attr, (amt, units))
        return getattr(obj, cache_attr)

    def get_total_installments(self, obj: SIPPlan) -> int:
        return obj.installments.count()

    def get_executed_count(self, obj: SIPPlan) -> int:
        return obj.installments.filter(status=SIPInstallment.Status.EXECUTED).count()

    def get_scheduled_count(self, obj: SIPPlan) -> int:
        return obj.installments.filter(status=SIPInstallment.Status.SCHEDULED).count()

    def get_historical_pending_count(self, obj: SIPPlan) -> int:
        return obj.installments.filter(
            status=SIPInstallment.Status.SCHEDULED,
            due_date__lte=timezone.localdate(),
        ).count()

    def get_skipped_count(self, obj: SIPPlan) -> int:
        return obj.installments.filter(status=SIPInstallment.Status.SKIPPED).count()

    def get_failed_count(self, obj: SIPPlan) -> int:
        return obj.installments.filter(status=SIPInstallment.Status.FAILED).count()

    def get_total_invested_amount(self, obj: SIPPlan) -> str:
        amt, _ = self._executed_totals(obj)
        return f"{amt:.2f}"

    def get_total_accumulated_units(self, obj: SIPPlan) -> str:
        _, units = self._executed_totals(obj)
        return f"{units:.6f}"

    def get_current_nav(self, obj: SIPPlan) -> str | None:
        nav_obj = self._latest_nav_obj(obj)
        return str(nav_obj.price) if nav_obj is not None else None

    def get_current_nav_date(self, obj: SIPPlan) -> str | None:
        nav_obj = self._latest_nav_obj(obj)
        return nav_obj.price_date.isoformat() if nav_obj is not None else None

    def get_current_market_value(self, obj: SIPPlan) -> str | None:
        nav_obj = self._latest_nav_obj(obj)
        if nav_obj is None:
            return None
        _, units = self._executed_totals(obj)
        mv = (units * nav_obj.price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return f"{mv:.2f}"

    def get_unrealized_pnl(self, obj: SIPPlan) -> str | None:
        nav_obj = self._latest_nav_obj(obj)
        if nav_obj is None:
            return None
        amt, units = self._executed_totals(obj)
        mv = (units * nav_obj.price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        pnl = mv - amt.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return f"{pnl:.2f}"


class SIPPlanCreateSerializer(serializers.Serializer):
    scheme_id = serializers.UUIDField()
    name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    monthly_amount = serializers.DecimalField(max_digits=16, decimal_places=2)
    start_date = serializers.DateField()
    end_date = serializers.DateField(required=False, allow_null=True, default=None)
    installment_day = serializers.IntegerField(min_value=1, max_value=31)
    total_planned_installments = serializers.IntegerField(
        min_value=1, required=False, allow_null=True, default=None
    )
    horizon_months = serializers.IntegerField(min_value=1, max_value=60, required=False, default=12)


class SIPPlanUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    monthly_amount = serializers.DecimalField(max_digits=16, decimal_places=2, required=False)
    end_date = serializers.DateField(required=False, allow_null=True)
    total_planned_installments = serializers.IntegerField(
        min_value=1, required=False, allow_null=True
    )


class ExecuteInstallmentSerializer(serializers.Serializer):
    execution_date = serializers.DateField()
    actual_amount = serializers.DecimalField(max_digits=16, decimal_places=2)
    nav = serializers.DecimalField(max_digits=20, decimal_places=6)
    units_allotted = serializers.DecimalField(
        max_digits=20, decimal_places=6, required=False, allow_null=True
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class InstallmentNoteSerializer(serializers.Serializer):
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class ReconcileItemSerializer(serializers.Serializer):
    installment_id = serializers.UUIDField()
    action = serializers.ChoiceField(choices=["EXECUTE", "SKIP", "FAIL"])
    execution_date = serializers.DateField(required=False, allow_null=True)
    actual_amount = serializers.DecimalField(
        max_digits=16, decimal_places=2, required=False, allow_null=True
    )
    nav = serializers.DecimalField(
        max_digits=20, decimal_places=6, required=False, allow_null=True
    )
    units_allotted = serializers.DecimalField(
        max_digits=20, decimal_places=6, required=False, allow_null=True
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class ReconcileConfirmSerializer(serializers.Serializer):
    items = ReconcileItemSerializer(many=True)

    def validate_items(self, items):
        seen_ids = set()
        for item in items:
            inst_id = str(item["installment_id"])
            if inst_id in seen_ids:
                raise serializers.ValidationError(
                    f"Duplicate installment_id '{inst_id}' in reconciliation payload."
                )
            seen_ids.add(inst_id)
        return items


class ExtendScheduleSerializer(serializers.Serializer):
    additional_months = serializers.IntegerField(
        min_value=1, max_value=60, required=False, default=12
    )
    new_end_date = serializers.DateField(required=False, allow_null=True, default=None)
