from django.db import transaction as db_transaction
from django.utils import timezone

from market_data.models import ExchangeRate, MarketDataSyncLog
from market_data.providers.base import ProviderError
from market_data.providers.frankfurter_provider import FrankfurterProvider
from .market_data_validation import validate_exchange_rate


def sync_usd_inr_rate(celery_task_id: str = "") -> MarketDataSyncLog:
    """
    Fetch the latest USD -> INR reference exchange rate from Frankfurter.
    Historical transaction exchange rates are never modified.
    """
    if MarketDataSyncLog.objects.filter(
        provider=MarketDataSyncLog.Provider.FRANKFURTER,
        data_category=MarketDataSyncLog.DataCategory.EXCHANGE_RATES,
        status=MarketDataSyncLog.Status.RUNNING,
    ).exists():
        return MarketDataSyncLog.objects.create(
            provider=MarketDataSyncLog.Provider.FRANKFURTER,
            data_category=MarketDataSyncLog.DataCategory.EXCHANGE_RATES,
            status=MarketDataSyncLog.Status.FAILED,
            error_summary="Concurrent FX synchronization already running.",
            completed_at=timezone.now(),
            celery_task_id=celery_task_id,
        )

    log = MarketDataSyncLog.objects.create(
        provider=MarketDataSyncLog.Provider.FRANKFURTER,
        data_category=MarketDataSyncLog.DataCategory.EXCHANGE_RATES,
        status=MarketDataSyncLog.Status.RUNNING,
        celery_task_id=celery_task_id,
    )

    provider = FrankfurterProvider()
    try:
        fx = provider.get_latest_rate(base="USD", quote="INR")
        log.records_fetched = 1
        valid, reason = validate_exchange_rate(
            fx.exchange_rate, fx.base_currency, fx.quote_currency
        )
        if not valid:
            raise ValueError(reason)

        with db_transaction.atomic():
            _, created = ExchangeRate.objects.update_or_create(
                base_currency=fx.base_currency,
                quote_currency=fx.quote_currency,
                rate_date=fx.rate_date,
                data_source=fx.data_source,
                defaults={"exchange_rate": fx.exchange_rate},
            )
            if created:
                log.records_inserted = 1
            else:
                log.records_updated = 1
        log.status = MarketDataSyncLog.Status.SUCCESS
    except (ProviderError, ValueError) as exc:
        log.failures_count = 1
        log.status = MarketDataSyncLog.Status.FAILED
        log.error_summary = exc.message if isinstance(exc, ProviderError) else str(exc)

    log.completed_at = timezone.now()
    log.save()
    return log
