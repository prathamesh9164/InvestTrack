from django.db import transaction as db_transaction
from django.utils import timezone

from assets.models import Asset
from market_data.models import MarketDataSyncLog, MarketPrice
from market_data.providers.base import NormalizedPrice, ProviderError
from market_data.providers.massive_provider import MassiveProvider
from market_data.providers.upstox_provider import UpstoxProvider
from .instrument_mapping_service import get_massive_ticker, get_upstox_instrument_key
from .market_data_validation import validate_normalized_price


def _upsert_market_price(asset: Asset, item: NormalizedPrice) -> str:
    valid, reason = validate_normalized_price(
        price=item.price,
        currency=item.currency,
        expected_currency=asset.currency,
        price_date=item.price_date,
    )
    if not valid:
        raise ValueError(reason)

    with db_transaction.atomic():
        obj, created = MarketPrice.objects.update_or_create(
            asset=asset,
            price_date=item.price_date,
            data_source=item.data_source,
            defaults={
                "price": item.price,
                "currency": item.currency,
                "data_type": item.data_type,
                "provider_timestamp": item.provider_timestamp,
                "data_status": MarketPrice.DataStatus.VALID,
            },
        )
        return "inserted" if created else "updated"


def _has_active_sync(provider: str, category: str) -> bool:
    return MarketDataSyncLog.objects.filter(
        provider=provider,
        data_category=category,
        status=MarketDataSyncLog.Status.RUNNING,
    ).exists()


def sync_indian_stocks(celery_task_id: str = "") -> MarketDataSyncLog:
    """Synchronize Indian stock/ETF prices via Upstox API."""
    if _has_active_sync(
        MarketDataSyncLog.Provider.UPSTOX, MarketDataSyncLog.DataCategory.INDIA_STOCKS
    ):
        return MarketDataSyncLog.objects.create(
            provider=MarketDataSyncLog.Provider.UPSTOX,
            data_category=MarketDataSyncLog.DataCategory.INDIA_STOCKS,
            status=MarketDataSyncLog.Status.FAILED,
            error_summary="Concurrent synchronization already running.",
            completed_at=timezone.now(),
            celery_task_id=celery_task_id,
        )

    log = MarketDataSyncLog.objects.create(
        provider=MarketDataSyncLog.Provider.UPSTOX,
        data_category=MarketDataSyncLog.DataCategory.INDIA_STOCKS,
        status=MarketDataSyncLog.Status.RUNNING,
        celery_task_id=celery_task_id,
    )

    provider = UpstoxProvider()
    if not provider.is_configured():
        log.status = MarketDataSyncLog.Status.NOT_CONFIGURED
        log.error_summary = "UPSTOX_ANALYTICS_TOKEN is not configured."
        log.completed_at = timezone.now()
        log.save()
        return log

    assets = list(
        Asset.objects.filter(
            is_active=True,
            market=Asset.Market.INDIA,
            asset_type__in=[Asset.AssetType.STOCK, Asset.AssetType.ETF],
        )
    )
    key_to_asset: dict[str, Asset] = {}
    errors: list[str] = []

    for asset in assets:
        key = get_upstox_instrument_key(asset)
        if not key:
            log.failures_count += 1
            errors.append(f"{asset.symbol}: Missing Upstox instrument_key.")
        else:
            key_to_asset[key] = asset

    if key_to_asset:
        keys = list(key_to_asset.keys())
        for i in range(0, len(keys), 50):
            batch_keys = keys[i : i + 50]
            try:
                quotes = provider.get_quotes(batch_keys)
                log.records_fetched += len(quotes)
                for q in quotes:
                    target = key_to_asset.get(q.instrument_identifier)
                    if not target:
                        continue
                    try:
                        outcome = _upsert_market_price(target, q)
                        if outcome == "inserted":
                            log.records_inserted += 1
                        else:
                            log.records_updated += 1
                    except ValueError as exc:
                        log.failures_count += 1
                        errors.append(f"{target.symbol}: {exc}")
            except ProviderError as exc:
                log.failures_count += len(batch_keys)
                errors.append(exc.message)

    if log.failures_count == 0:
        log.status = MarketDataSyncLog.Status.SUCCESS
    elif log.records_inserted + log.records_updated > 0:
        log.status = MarketDataSyncLog.Status.PARTIAL
    else:
        log.status = MarketDataSyncLog.Status.FAILED

    log.error_summary = "; ".join(errors[:10])
    log.completed_at = timezone.now()
    log.save()
    return log


def sync_us_stocks(celery_task_id: str = "") -> MarketDataSyncLog:
    """Synchronize US stock/ETF EOD aggregate prices via Massive API."""
    if _has_active_sync(
        MarketDataSyncLog.Provider.MASSIVE, MarketDataSyncLog.DataCategory.US_STOCKS
    ):
        return MarketDataSyncLog.objects.create(
            provider=MarketDataSyncLog.Provider.MASSIVE,
            data_category=MarketDataSyncLog.DataCategory.US_STOCKS,
            status=MarketDataSyncLog.Status.FAILED,
            error_summary="Concurrent synchronization already running.",
            completed_at=timezone.now(),
            celery_task_id=celery_task_id,
        )

    log = MarketDataSyncLog.objects.create(
        provider=MarketDataSyncLog.Provider.MASSIVE,
        data_category=MarketDataSyncLog.DataCategory.US_STOCKS,
        status=MarketDataSyncLog.Status.RUNNING,
        celery_task_id=celery_task_id,
    )

    provider = MassiveProvider()
    if not provider.is_configured():
        log.status = MarketDataSyncLog.Status.NOT_CONFIGURED
        log.error_summary = "MASSIVE_API_KEY is not configured."
        log.completed_at = timezone.now()
        log.save()
        return log

    assets = list(
        Asset.objects.filter(
            is_active=True,
            market=Asset.Market.US,
            asset_type__in=[Asset.AssetType.STOCK, Asset.AssetType.ETF],
        )
    )
    errors: list[str] = []

    for asset in assets:
        ticker = get_massive_ticker(asset)
        if not ticker:
            log.failures_count += 1
            errors.append(f"{asset.symbol}: Missing US ticker.")
            continue

        try:
            bar = provider.get_previous_close(ticker)
            if bar is None:
                log.failures_count += 1
                errors.append(f"{ticker}: No EOD data returned.")
                continue
            log.records_fetched += 1
            outcome = _upsert_market_price(asset, bar)
            if outcome == "inserted":
                log.records_inserted += 1
            else:
                log.records_updated += 1
        except (ProviderError, ValueError) as exc:
            log.failures_count += 1
            msg = exc.message if isinstance(exc, ProviderError) else str(exc)
            errors.append(f"{ticker}: {msg}")

    if log.failures_count == 0:
        log.status = MarketDataSyncLog.Status.SUCCESS
    elif log.records_inserted + log.records_updated > 0:
        log.status = MarketDataSyncLog.Status.PARTIAL
    else:
        log.status = MarketDataSyncLog.Status.FAILED

    log.error_summary = "; ".join(errors[:10])
    log.completed_at = timezone.now()
    log.save()
    return log
