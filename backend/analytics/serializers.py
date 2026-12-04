from rest_framework import serializers
from portfolio.models import HoldingSnapshot, PortfolioSnapshot


class HoldingSnapshotSerializer(serializers.ModelSerializer):
    symbol = serializers.CharField(source="asset.symbol", read_only=True)
    asset_name = serializers.CharField(source="asset.name", read_only=True)
    market = serializers.CharField(source="asset.market", read_only=True)
    asset_category = serializers.CharField(source="asset.asset_type", read_only=True)

    class Meta:
        model = HoldingSnapshot
        fields = [
            "id",
            "asset",
            "symbol",
            "asset_name",
            "market",
            "asset_category",
            "quantity",
            "average_cost",
            "market_price",
            "market_value",
            "market_value_inr",
            "cost_basis",
            "cost_basis_inr",
            "realized_pnl",
            "realized_pnl_inr",
            "unrealized_pnl",
            "unrealized_pnl_inr",
            "currency",
            "exchange_rate_to_inr",
            "source_price_date",
            "valuation_status",
            "is_stale_price",
        ]
        read_only_fields = fields


class PortfolioSnapshotSerializer(serializers.ModelSerializer):
    class Meta:
        model = PortfolioSnapshot
        fields = [
            "id",
            "snapshot_date",
            "valuation_timestamp",
            "total_market_value_inr",
            "total_cost_basis_inr",
            "realized_pnl_inr",
            "unrealized_pnl_inr",
            "total_pnl_inr",
            "external_cash_flow_inr",
            "held_assets_count",
            "valuation_completeness",
            "missing_price_count",
            "missing_fx_count",
            "created_at",
        ]
        read_only_fields = fields
