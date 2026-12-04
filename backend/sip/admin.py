from django.contrib import admin
from .models import SIPInstallment, SIPPlan


@admin.register(SIPPlan)
class SIPPlanAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "asset",
        "monthly_amount",
        "currency",
        "frequency",
        "installment_day",
        "next_installment_date",
        "status",
        "start_date",
    )
    list_filter = ("status", "frequency", "currency")


@admin.register(SIPInstallment)
class SIPInstallmentAdmin(admin.ModelAdmin):
    list_display = (
        "sip_plan",
        "due_date",
        "expected_amount",
        "actual_amount",
        "status",
        "transaction",
    )
    list_filter = ("status",)
    date_hierarchy = "due_date"
