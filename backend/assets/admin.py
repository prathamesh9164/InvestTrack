from django.contrib import admin
from .models import Asset


@admin.register(Asset)
class AssetAdmin(admin.ModelAdmin):
    list_display = ("symbol", "name", "asset_type", "market", "exchange", "currency", "is_active")
    list_filter = ("asset_type", "market", "currency", "is_active")
    search_fields = ("symbol", "name", "isin", "external_identifier")
