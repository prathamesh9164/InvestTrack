from django.contrib import admin
from .models import Dividend, HoldingSnapshot, PortfolioSnapshot


@admin.register(Dividend)
class DividendAdmin(admin.ModelAdmin):
    list_display = ("asset", "ex_date", "payment_date", "amount_per_unit", "units_eligible", "total_received", "currency")
    list_filter = ("currency",)
    date_hierarchy = "ex_date"


@admin.register(PortfolioSnapshot)
class PortfolioSnapshotAdmin(admin.ModelAdmin):
    list_display = ("snapshot_date", "total_market_value_inr", "total_cost_basis_inr", "realized_pnl_inr", "unrealized_pnl_inr")
    date_hierarchy = "snapshot_date"


@admin.register(HoldingSnapshot)
class HoldingSnapshotAdmin(admin.ModelAdmin):
    list_display = ("portfolio_snapshot", "asset", "quantity", "average_cost", "market_price", "market_value", "currency")
    list_filter = ("currency",)
