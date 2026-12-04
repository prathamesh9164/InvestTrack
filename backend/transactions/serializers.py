from rest_framework import serializers
from assets.serializers import AssetSerializer
from .models import ImportBatch, Transaction, TransactionAudit


class TransactionAuditSerializer(serializers.ModelSerializer):
    class Meta:
        model = TransactionAudit
        fields = ["id", "transaction_id", "action", "old_values", "new_values", "changed_at"]
        read_only_fields = fields


class TransactionSerializer(serializers.ModelSerializer):
    asset_detail = AssetSerializer(source="asset", read_only=True)
    gross_value = serializers.DecimalField(max_digits=24, decimal_places=6, read_only=True)
    total_charges = serializers.DecimalField(max_digits=18, decimal_places=4, read_only=True)
    net_value = serializers.DecimalField(max_digits=24, decimal_places=6, read_only=True)

    class Meta:
        model = Transaction
        fields = [
            "id",
            "asset",
            "asset_detail",
            "transaction_type",
            "transaction_date",
            "quantity",
            "unit_price",
            "brokerage",
            "taxes",
            "other_charges",
            "currency",
            "exchange_rate_to_inr",
            "notes",
            "source",
            "import_batch",
            "gross_value",
            "total_charges",
            "net_value",
            "is_deleted",
            "deleted_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "gross_value",
            "total_charges",
            "net_value",
            "is_deleted",
            "deleted_at",
            "created_at",
            "updated_at",
        ]


class TransactionDetailSerializer(TransactionSerializer):
    audits = TransactionAuditSerializer(many=True, read_only=True)

    class Meta(TransactionSerializer.Meta):
        fields = [*TransactionSerializer.Meta.fields, "audits"]


class ImportBatchSerializer(serializers.ModelSerializer):
    class Meta:
        model = ImportBatch
        fields = [
            "id",
            "filename",
            "import_type",
            "file_hash",
            "status",
            "total_rows",
            "successful_rows",
            "failed_rows",
            "duplicate_rows",
            "error_report",
            "created_at",
        ]
        read_only_fields = fields
