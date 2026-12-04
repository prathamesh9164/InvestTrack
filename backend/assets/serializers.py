from rest_framework import serializers
from .models import Asset


class AssetSerializer(serializers.ModelSerializer):
    """Serializer for creating, listing, and searching investable assets."""

    class Meta:
        model = Asset
        fields = [
            "id",
            "name",
            "asset_type",
            "market",
            "exchange",
            "symbol",
            "currency",
            "isin",
            "external_identifier",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_symbol(self, value: str) -> str:
        cleaned = value.strip().upper()
        if not cleaned:
            raise serializers.ValidationError("Symbol cannot be empty.")
        return cleaned

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Asset name cannot be empty.")
        return cleaned

    def validate_exchange(self, value: str) -> str:
        return value.strip().upper()

    def validate_isin(self, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        return cleaned or None

    def validate(self, attrs):
        market = attrs.get("market") or (self.instance.market if self.instance else None)
        currency = attrs.get("currency") or (self.instance.currency if self.instance else None)
        exchange = attrs.get("exchange", self.instance.exchange if self.instance else "")
        symbol = attrs.get("symbol") or (self.instance.symbol if self.instance else None)

        if market == Asset.Market.INDIA and currency != Asset.Currency.INR:
            raise serializers.ValidationError(
                {"currency": "Indian market assets must use INR currency."}
            )
        if market == Asset.Market.US and currency != Asset.Currency.USD:
            raise serializers.ValidationError(
                {"currency": "US market assets must use USD currency."}
            )

        qs = Asset.objects.filter(market=market, exchange=exchange, symbol=symbol)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                "An asset with this market, exchange, and symbol already exists."
            )

        isin = attrs.get("isin")
        if isin:
            isin_qs = Asset.objects.filter(isin=isin)
            if self.instance:
                isin_qs = isin_qs.exclude(pk=self.instance.pk)
            if isin_qs.exists():
                raise serializers.ValidationError(
                    {"isin": "An asset with this ISIN already exists."}
                )

        return attrs
