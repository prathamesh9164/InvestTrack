from django.contrib import admin
from .models import ImportBatch, Transaction, TransactionAudit


@admin.register(ImportBatch)
class ImportBatchAdmin(admin.ModelAdmin):
    list_display = (
        "filename",
        "import_type",
        "status",
        "total_rows",
        "successful_rows",
        "failed_rows",
        "duplicate_rows",
        "created_at",
    )
    list_filter = ("import_type", "status")


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = (
        "transaction_date",
        "asset",
        "transaction_type",
        "quantity",
        "unit_price",
        "currency",
        "source",
        "is_deleted",
    )
    list_filter = ("transaction_type", "source", "currency", "is_deleted")
    search_fields = ("asset__symbol", "asset__name", "notes")
    date_hierarchy = "transaction_date"


@admin.register(TransactionAudit)
class TransactionAuditAdmin(admin.ModelAdmin):
    list_display = ("transaction", "action", "changed_at")
    list_filter = ("action",)
    date_hierarchy = "changed_at"
