from django.urls import path
from .views import (
    AssetPriceHistoryView,
    ExchangeRateHistoryView,
    MarketDataStatusView,
    MutualFundNAVHistoryView,
    SyncExchangeRatesView,
    SyncIndiaStocksView,
    SyncNAVView,
    SyncStocksView,
    SyncUSStocksView,
)

urlpatterns = [
    path("status/", MarketDataStatusView.as_view(), name="market-data-status"),
    path("sync/stocks/", SyncStocksView.as_view(), name="market-data-sync-stocks"),
    path("sync/india/", SyncIndiaStocksView.as_view(), name="market-data-sync-india"),
    path("sync/us/", SyncUSStocksView.as_view(), name="market-data-sync-us"),
    path("sync/nav/", SyncNAVView.as_view(), name="market-data-sync-nav"),
    path(
        "sync/exchange-rates/",
        SyncExchangeRatesView.as_view(),
        name="market-data-sync-fx",
    ),
    path(
        "assets/<uuid:asset_id>/prices/",
        AssetPriceHistoryView.as_view(),
        name="market-data-asset-prices",
    ),
    path(
        "mutual-funds/<uuid:scheme_id>/nav/",
        MutualFundNAVHistoryView.as_view(),
        name="market-data-mf-nav",
    ),
    path(
        "exchange-rates/",
        ExchangeRateHistoryView.as_view(),
        name="market-data-fx-history",
    ),
]
