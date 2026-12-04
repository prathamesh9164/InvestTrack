from django.db import transaction as db_transaction
from django.utils import timezone

from market_data.models import MarketDataSyncLog, MarketPrice
from market_data.providers.base import ProviderError
from market_data.providers.mfapi_provider import MFapiProvider
from mutual_funds.models import MutualFundScheme
from .market_data_validation import validate_normalized_price


def sync_mutual_fund_navs(
    *, incremental: bool = True, celery_task_id: str = ""
) -> MarketDataSyncLog:
    """
    Synchronize Indian mutual fund NAVs from MFapi.in.
    Incremental mode fetches only the latest NAV unless no historical NAVs exist.
    """
    if MarketDataSyncLog.objects.filter(
        provider=MarketDataSyncLog.Provider.MFAPI,
        data_category=MarketDataSyncLog.DataCategory.MUTUAL_FUND_NAV,
        status=MarketDataSyncLog.Status.RUNNING,
    ).exists():
        return MarketDataSyncLog.objects.create(
            provider=MarketDataSyncLog.Provider.MFAPI,
            data_category=MarketDataSyncLog.DataCategory.MUTUAL_FUND_NAV,
            status=MarketDataSyncLog.Status.FAILED,
            error_summary="Concurrent NAV synchronization already running.",
            completed_at=timezone.now(),
            celery_task_id=celery_task_id,
        )

    log = MarketDataSyncLog.objects.create(
        provider=MarketDataSyncLog.Provider.MFAPI,
        data_category=MarketDataSyncLog.DataCategory.MUTUAL_FUND_NAV,
        status=MarketDataSyncLog.Status.RUNNING,
        celery_task_id=celery_task_id,
    )

    provider = MFapiProvider()
    schemes = list(
        MutualFundScheme.objects.select_related("asset").filter(
            status=MutualFundScheme.Status.ACTIVE
        )
    )
    errors: list[str] = []

    for scheme in schemes:
        latest_existing = (
            MarketPrice.objects.filter(asset=scheme.asset)
            .order_by("-price_date")
            .first()
        )
        try:
            if incremental and latest_existing is not None:
                nav_items = [provider.get_latest_nav(scheme.scheme_code)]
            else:
                nav_items = provider.get_historical_nav(scheme.scheme_code)[:30]

            log.records_fetched += len(nav_items)
            for item in nav_items:
                valid, reason = validate_normalized_price(
                    price=item.nav,
                    currency="INR",
                    expected_currency=scheme.asset.currency,
                    price_date=item.nav_date,
                )
                if not valid:
                    log.failures_count += 1
                    errors.append(f"{scheme.scheme_code}: {reason}")
                    continue

                with db_transaction.atomic():
                    _, created = MarketPrice.objects.update_or_create(
                        asset=scheme.asset,
                        price_date=item.nav_date,
                        data_source="MFAPI",
                        defaults={
                            "price": item.nav,
                            "currency": MarketPrice.Currency.INR,
                            "data_type": MarketPrice.DataType.END_OF_DAY,
                            "data_status": MarketPrice.DataStatus.VALID,
                        },
                    )
                    if created:
                        log.records_inserted += 1
                    else:
                        log.records_updated += 1
        except ProviderError as exc:
            log.failures_count += 1
            errors.append(f"{scheme.scheme_code}: {exc.message}")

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
