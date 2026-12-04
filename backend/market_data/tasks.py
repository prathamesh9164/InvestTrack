from celery import shared_task

from .models import MarketDataSyncLog
from .services.exchange_rate_service import sync_usd_inr_rate
from .services.instrument_mapping_service import validate_active_instrument_mappings
from .services.nav_sync_service import sync_mutual_fund_navs
from .services.stock_price_service import sync_indian_stocks, sync_us_stocks


@shared_task(bind=True, max_retries=2, default_retry_delay=30)
def sync_indian_stocks_task(self):
    log = sync_indian_stocks(celery_task_id=str(self.request.id or ""))
    return {"log_id": str(log.id), "status": log.status}


@shared_task(bind=True, max_retries=2, default_retry_delay=30)
def sync_us_stocks_task(self):
    log = sync_us_stocks(celery_task_id=str(self.request.id or ""))
    return {"log_id": str(log.id), "status": log.status}


@shared_task(bind=True, max_retries=2, default_retry_delay=60)
def sync_mutual_fund_navs_task(self, incremental: bool = True):
    log = sync_mutual_fund_navs(
        incremental=incremental,
        celery_task_id=str(self.request.id or ""),
    )
    return {"log_id": str(log.id), "status": log.status}


@shared_task(bind=True, max_retries=2, default_retry_delay=60)
def sync_exchange_rates_task(self):
    log = sync_usd_inr_rate(celery_task_id=str(self.request.id or ""))
    return {"log_id": str(log.id), "status": log.status}


@shared_task(bind=True)
def validate_instrument_mappings_task(self):
    return validate_active_instrument_mappings()


@shared_task(bind=True)
def retry_failed_sync_task(self, log_id: str):
    log = MarketDataSyncLog.objects.filter(pk=log_id).first()
    if not log or log.status not in (
        MarketDataSyncLog.Status.FAILED,
        MarketDataSyncLog.Status.PARTIAL,
    ):
        return {"skipped": True}

    if log.data_category == MarketDataSyncLog.DataCategory.INDIA_STOCKS:
        return sync_indian_stocks_task()
    if log.data_category == MarketDataSyncLog.DataCategory.US_STOCKS:
        return sync_us_stocks_task()
    if log.data_category == MarketDataSyncLog.DataCategory.MUTUAL_FUND_NAV:
        return sync_mutual_fund_navs_task()
    if log.data_category == MarketDataSyncLog.DataCategory.EXCHANGE_RATES:
        return sync_exchange_rates_task()
    return {"skipped": True}
