from decimal import Decimal
from django.db.models import Sum
from rest_framework import serializers
from .models import SIPInstallment, SIPPlan


class SIPInstallmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = SIPInstallment
        fields = [
            "id",
            "sip_plan",
            "due_date",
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


class SIPPlanSerializer(serializers.ModelSerializer):
    scheme_id = serializers.UUIDField(source="asset.mutual_fund_scheme.id", read_only=True)
    scheme_name = serializers.CharField(source="asset.name", read_only=True)
    scheme_code = serializers.CharField(source="asset.symbol", read_only=True)
    total_installments = serializers.SerializerMethodField()
    executed_count = serializers.SerializerMethodField()
    scheduled_count = serializers.SerializerMethodField()
    skipped_count = serializers.SerializerMethodField()
    failed_count = serializers.SerializerMethodField()
    total_invested_amount = serializers.SerializerMethodField()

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
            "skipped_count",
            "failed_count",
            "total_invested_amount",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_total_installments(self, obj: SIPPlan) -> int:
        return obj.installments.count()

    def get_executed_count(self, obj: SIPPlan) -> int:
        return obj.installments.filter(status=SIPInstallment.Status.EXECUTED).count()

    def get_scheduled_count(self, obj: SIPPlan) -> int:
        return obj.installments.filter(status=SIPInstallment.Status.SCHEDULED).count()

    def get_skipped_count(self, obj: SIPPlan) -> int:
        return obj.installments.filter(status=SIPInstallment.Status.SKIPPED).count()

    def get_failed_count(self, obj: SIPPlan) -> int:
        return obj.installments.filter(status=SIPInstallment.Status.FAILED).count()

    def get_total_invested_amount(self, obj: SIPPlan) -> str:
        agg = obj.installments.filter(status=SIPInstallment.Status.EXECUTED).aggregate(
            total=Sum("actual_amount")
        )
        total = agg["total"] or Decimal("0.00")
        return f"{total:.2f}"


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
