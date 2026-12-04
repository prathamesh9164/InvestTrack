from rest_framework import serializers
from .models import ExchangeRate, MarketDataSyncLog, MarketPrice


class MarketPriceSerializer(serializers.ModelSerializer):
    class Meta:
        model = MarketPrice
        fields = [
            "id",
            "asset",
            "price_date",
            "price",
            "currency",
            "data_source",
            "provider_timestamp",
            "data_type",
            "data_status",
            "fetched_at",
        ]
        read_only_fields = fields


class ExchangeRateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExchangeRate
        fields = [
            "id",
            "base_currency",
            "quote_currency",
            "rate_date",
            "exchange_rate",
            "data_source",
            "fetched_at",
        ]
        read_only_fields = fields


class MarketDataSyncLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = MarketDataSyncLog
        fields = [
            "id",
            "provider",
            "data_category",
            "started_at",
            "completed_at",
            "status",
            "records_fetched",
            "records_inserted",
            "records_updated",
            "failures_count",
            "error_summary",
            "celery_task_id",
        ]
        read_only_fields = fields
