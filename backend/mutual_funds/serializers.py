from decimal import Decimal
from rest_framework import serializers
from market_data.models import MarketPrice
from .models import MutualFundScheme


class MutualFundSchemeCreateSerializer(serializers.Serializer):
    scheme_name = serializers.CharField(max_length=255)
    scheme_code = serializers.CharField(max_length=64)
    isin = serializers.CharField(max_length=12, required=False, allow_blank=True, allow_null=True)
    fund_house = serializers.CharField(max_length=150)
    category = serializers.ChoiceField(
        choices=MutualFundScheme.Category.choices,
        default=MutualFundScheme.Category.EQUITY,
    )
    plan_type = serializers.ChoiceField(
        choices=MutualFundScheme.PlanType.choices,
        default=MutualFundScheme.PlanType.DIRECT,
    )
    option_type = serializers.ChoiceField(
        choices=MutualFundScheme.OptionType.choices,
        default=MutualFundScheme.OptionType.GROWTH,
    )
    status = serializers.ChoiceField(
        choices=MutualFundScheme.Status.choices,
        default=MutualFundScheme.Status.ACTIVE,
    )


class MutualFundSchemeUpdateSerializer(serializers.Serializer):
    scheme_name = serializers.CharField(max_length=255, required=False)
    isin = serializers.CharField(max_length=12, required=False, allow_blank=True, allow_null=True)
    fund_house = serializers.CharField(max_length=150, required=False)
    category = serializers.ChoiceField(choices=MutualFundScheme.Category.choices, required=False)
    plan_type = serializers.ChoiceField(choices=MutualFundScheme.PlanType.choices, required=False)
    option_type = serializers.ChoiceField(choices=MutualFundScheme.OptionType.choices, required=False)
    status = serializers.ChoiceField(choices=MutualFundScheme.Status.choices, required=False)


class LumpSumPurchaseSerializer(serializers.Serializer):
    investment_date = serializers.DateField()
    investment_amount = serializers.DecimalField(max_digits=16, decimal_places=2)
    nav = serializers.DecimalField(max_digits=20, decimal_places=6)
    units_allotted = serializers.DecimalField(
        max_digits=20, decimal_places=6, required=False, allow_null=True
    )
    charges = serializers.DecimalField(
        max_digits=16, decimal_places=4, required=False, default=Decimal("0.0000")
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class MutualFundRedemptionSerializer(serializers.Serializer):
    redemption_date = serializers.DateField()
    units_redeemed = serializers.DecimalField(max_digits=20, decimal_places=6)
    redemption_nav = serializers.DecimalField(max_digits=20, decimal_places=6)
    charges = serializers.DecimalField(
        max_digits=16, decimal_places=4, required=False, default=Decimal("0.0000")
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class NAVEntrySerializer(serializers.ModelSerializer):
    nav_date = serializers.DateField(source="price_date")
    nav = serializers.DecimalField(source="price", max_digits=20, decimal_places=6)
    source = serializers.CharField(source="data_source", required=False, default="MANUAL")

    class Meta:
        model = MarketPrice
        fields = ["id", "nav_date", "nav", "currency", "source", "fetched_at"]
        read_only_fields = ["id", "currency", "fetched_at"]
