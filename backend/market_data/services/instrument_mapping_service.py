from assets.models import Asset


def get_upstox_instrument_key(asset: Asset) -> str | None:
    """
    Upstox requires an explicit instrument_key (e.g. 'NSE_EQ|INE002A01018').
    Do not guess from ticker symbol alone.
    """
    if asset.external_identifier and "|" in asset.external_identifier:
        return asset.external_identifier.strip()
    return None


def get_massive_ticker(asset: Asset) -> str | None:
    """Return the US ticker symbol for Massive REST API."""
    identifier = (asset.external_identifier or asset.symbol or "").strip().upper()
    return identifier or None


def validate_active_instrument_mappings() -> dict[str, list[str]]:
    """Audit active assets for missing external provider identifiers."""
    missing_upstox: list[str] = []
    missing_massive: list[str] = []

    for asset in Asset.objects.filter(is_active=True):
        if asset.market == Asset.Market.INDIA and asset.asset_type in (
            Asset.AssetType.STOCK,
            Asset.AssetType.ETF,
        ):
            if not get_upstox_instrument_key(asset):
                missing_upstox.append(asset.symbol)
        elif asset.market == Asset.Market.US:
            if not get_massive_ticker(asset):
                missing_massive.append(asset.symbol)

    return {
        "missing_upstox_keys": missing_upstox,
        "missing_massive_tickers": missing_massive,
    }
