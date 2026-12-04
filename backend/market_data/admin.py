from django.contrib import admin
from .models import ExchangeRate, MarketDataSyncLog, MarketPrice


@admin.register(MarketPrice)
class MarketPriceAdmin(admin.ModelAdmin):
    list_display = (
        "asset",
        "price_date",
        "price",
        "currency",
        "data_source",
        "data_type",
        "data_status",
        "fetched_at",
    )
    list_filter = ("currency", "data_source", "data_type", "data_status")
    date_hierarchy = "price_date"


@admin.register(ExchangeRate)
class ExchangeRateAdmin(admin.ModelAdmin):
    list_display = (
        "base_currency",
        "quote_currency",
        "rate_date",
        "exchange_rate",
        "data_source",
        "fetched_at",
    )
    list_filter = ("base_currency", "quote_currency", "data_source")
    date_hierarchy = "rate_date"


@admin.register(MarketDataSyncLog)
class MarketDataSyncLogAdmin(admin.ModelAdmin):
    list_display = (
        "provider",
        "data_category",
        "status",
        "records_fetched",
        "records_inserted",
        "records_updated",
        "failures_count",
        "started_at",
    )
    list_filter = ("provider", "data_category", "status")
    date_hierarchy = "started_at"
