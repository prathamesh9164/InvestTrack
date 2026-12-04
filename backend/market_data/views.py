from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from assets.models import Asset
from mutual_funds.models import MutualFundScheme
from .models import ExchangeRate, MarketDataSyncLog, MarketPrice
from .providers.massive_provider import MassiveProvider
from .providers.upstox_provider import UpstoxProvider
from .serializers import (
    ExchangeRateSerializer,
    MarketDataSyncLogSerializer,
    MarketPriceSerializer,
)
from .services.market_data_validation import is_price_stale
from .tasks import (
    sync_exchange_rates_task,
    sync_indian_stocks_task,
    sync_mutual_fund_navs_task,
    sync_us_stocks_task,
)


def _enqueue_task(task, *args, **kwargs) -> tuple[str | None, str | None]:
    if not getattr(settings, "MARKET_DATA_ENABLED", True):
        return None, "Market data synchronization is disabled (MARKET_DATA_ENABLED=False)."
    try:
        async_result = task.delay(*args, **kwargs)
        return str(async_result.id), None
    except Exception as exc:
        return None, f"Background queue unavailable ({exc.__class__.__name__}). Ensure Redis and Celery worker are running."


def _provider_status_entry(
    *,
    provider: str,
    category: str,
    configured: bool,
    data_type: str,
    latest_data_date: str | None,
) -> dict:
    last_success = (
        MarketDataSyncLog.objects.filter(
            provider=provider,
            data_category=category,
            status__in=[MarketDataSyncLog.Status.SUCCESS, MarketDataSyncLog.Status.PARTIAL],
        )
        .order_by("-started_at")
        .first()
    )
    last_run = (
        MarketDataSyncLog.objects.filter(provider=provider, data_category=category)
        .order_by("-started_at")
        .first()
    )
    return {
        "provider": provider,
        "data_category": category,
        "configuration_status": "CONFIGURED" if configured else "NOT_CONFIGURED",
        "data_type": data_type,
        "last_successful_sync": last_success.completed_at.isoformat()
        if last_success and last_success.completed_at
        else None,
        "latest_data_date": latest_data_date,
        "last_sync": MarketDataSyncLogSerializer(last_run).data if last_run else None,
    }


class MarketDataStatusView(APIView):
    """GET /api/market-data/status/"""

    def get(self, request):
        latest_in = (
            MarketPrice.objects.filter(asset__market=Asset.Market.INDIA, asset__asset_type__in=["STOCK", "ETF"])
            .order_by("-price_date")
            .first()
        )
        latest_us = (
            MarketPrice.objects.filter(asset__market=Asset.Market.US)
            .order_by("-price_date")
            .first()
        )
        latest_mf = (
            MarketPrice.objects.filter(asset__asset_type=Asset.AssetType.MUTUAL_FUND)
            .order_by("-price_date")
            .first()
        )
        latest_fx = (
            ExchangeRate.objects.filter(base_currency="USD", quote_currency="INR")
            .order_by("-rate_date")
            .first()
        )

        providers = [
            _provider_status_entry(
                provider=MarketDataSyncLog.Provider.UPSTOX,
                category=MarketDataSyncLog.DataCategory.INDIA_STOCKS,
                configured=UpstoxProvider().is_configured(),
                data_type="DELAYED",
                latest_data_date=latest_in.price_date.isoformat() if latest_in else None,
            ),
            _provider_status_entry(
                provider=MarketDataSyncLog.Provider.MASSIVE,
                category=MarketDataSyncLog.DataCategory.US_STOCKS,
                configured=MassiveProvider().is_configured(),
                data_type="END_OF_DAY",
                latest_data_date=latest_us.price_date.isoformat() if latest_us else None,
            ),
            _provider_status_entry(
                provider=MarketDataSyncLog.Provider.MFAPI,
                category=MarketDataSyncLog.DataCategory.MUTUAL_FUND_NAV,
                configured=True,
                data_type="END_OF_DAY",
                latest_data_date=latest_mf.price_date.isoformat() if latest_mf else None,
            ),
            _provider_status_entry(
                provider=MarketDataSyncLog.Provider.FRANKFURTER,
                category=MarketDataSyncLog.DataCategory.EXCHANGE_RATES,
                configured=True,
                data_type="REFERENCE",
                latest_data_date=latest_fx.rate_date.isoformat() if latest_fx else None,
            ),
        ]

        return Response(
            {
                "market_data_enabled": getattr(settings, "MARKET_DATA_ENABLED", True),
                "providers": providers,
                "freshness": {
                    "india_stocks_stale": is_price_stale(
                        latest_in.price_date if latest_in else None, "INDIA"
                    ),
                    "us_stocks_stale": is_price_stale(
                        latest_us.price_date if latest_us else None, "US"
                    ),
                    "mutual_fund_nav_stale": is_price_stale(
                        latest_mf.price_date if latest_mf else None, "INDIA"
                    ),
                    "exchange_rate_stale": is_price_stale(
                        latest_fx.rate_date if latest_fx else None, "US"
                    ),
                },
            },
            status=status.HTTP_200_OK,
        )


class SyncStocksView(APIView):
    """POST /api/market-data/sync/stocks/"""

    def post(self, request):
        in_task, in_err = _enqueue_task(sync_indian_stocks_task)
        us_task, us_err = _enqueue_task(sync_us_stocks_task)
        if in_err and us_err:
            return Response({"detail": in_err}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(
            {
                "status": "enqueued",
                "tasks": {
                    "india_stocks": in_task,
                    "us_stocks": us_task,
                },
            },
            status=status.HTTP_202_ACCEPTED,
        )


class SyncIndiaStocksView(APIView):
    """POST /api/market-data/sync/india/"""

    def post(self, request):
        task_id, err = _enqueue_task(sync_indian_stocks_task)
        if err:
            return Response({"detail": err}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({"status": "enqueued", "task_id": task_id}, status=status.HTTP_202_ACCEPTED)


class SyncUSStocksView(APIView):
    """POST /api/market-data/sync/us/"""

    def post(self, request):
        task_id, err = _enqueue_task(sync_us_stocks_task)
        if err:
            return Response({"detail": err}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({"status": "enqueued", "task_id": task_id}, status=status.HTTP_202_ACCEPTED)


class SyncNAVView(APIView):
    """POST /api/market-data/sync/nav/"""

    def post(self, request):
        incremental = bool(request.data.get("incremental", True))
        task_id, err = _enqueue_task(sync_mutual_fund_navs_task, incremental=incremental)
        if err:
            return Response({"detail": err}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({"status": "enqueued", "task_id": task_id}, status=status.HTTP_202_ACCEPTED)


class SyncExchangeRatesView(APIView):
    """POST /api/market-data/sync/exchange-rates/"""

    def post(self, request):
        task_id, err = _enqueue_task(sync_exchange_rates_task)
        if err:
            return Response({"detail": err}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({"status": "enqueued", "task_id": task_id}, status=status.HTTP_202_ACCEPTED)


class AssetPriceHistoryView(APIView):
    """GET /api/market-data/assets/{asset_id}/prices/"""

    def get(self, request, asset_id):
        asset = get_object_or_404(Asset, pk=asset_id)
        prices = MarketPrice.objects.filter(asset=asset).order_by("-price_date", "-fetched_at")[:90]
        return Response(
            {"results": MarketPriceSerializer(prices, many=True).data},
            status=status.HTTP_200_OK,
        )


class MutualFundNAVHistoryView(APIView):
    """GET /api/market-data/mutual-funds/{scheme_id}/nav/"""

    def get(self, request, scheme_id):
        scheme = get_object_or_404(MutualFundScheme.objects.select_related("asset"), pk=scheme_id)
        prices = MarketPrice.objects.filter(asset=scheme.asset).order_by(
            "-price_date", "-fetched_at"
        )[:90]
        return Response(
            {"results": MarketPriceSerializer(prices, many=True).data},
            status=status.HTTP_200_OK,
        )


class ExchangeRateHistoryView(APIView):
    """GET /api/market-data/exchange-rates/"""

    def get(self, request):
        rates = ExchangeRate.objects.filter(
            base_currency="USD", quote_currency="INR"
        ).order_by("-rate_date")[:90]
        return Response(
            {"results": ExchangeRateSerializer(rates, many=True).data},
            status=status.HTTP_200_OK,
        )
