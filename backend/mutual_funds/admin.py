from django.contrib import admin
from .models import MutualFundScheme


@admin.register(MutualFundScheme)
class MutualFundSchemeAdmin(admin.ModelAdmin):
    list_display = (
        "scheme_code",
        "asset",
        "fund_house",
        "category",
        "plan_type",
        "option_type",
        "status",
    )
    list_filter = ("category", "plan_type", "option_type", "status")
    search_fields = ("scheme_code", "asset__name", "asset__isin", "fund_house")
