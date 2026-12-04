from django.urls import path
from .views import (
    AnalyticsAllocationHistoryView,
    AnalyticsAssetPerformanceDetailView,
    AnalyticsAssetPerformanceListView,
    AnalyticsOverviewView,
    AnalyticsPerformanceView,
    AnalyticsReturnsView,
    GenerateDailySnapshotView,
    PortfolioSnapshotListView,
)

urlpatterns = [
    path("overview/", AnalyticsOverviewView.as_view(), name="analytics-overview"),
    path("performance/", AnalyticsPerformanceView.as_view(), name="analytics-performance"),
    path(
        "asset-performance/",
        AnalyticsAssetPerformanceListView.as_view(),
        name="analytics-asset-performance-list",
    ),
    path(
        "asset-performance/<uuid:asset_id>/",
        AnalyticsAssetPerformanceDetailView.as_view(),
        name="analytics-asset-performance-detail",
    ),
    path(
        "allocation-history/",
        AnalyticsAllocationHistoryView.as_view(),
        name="analytics-allocation-history",
    ),
    path("returns/", AnalyticsReturnsView.as_view(), name="analytics-returns"),
    path("snapshots/", PortfolioSnapshotListView.as_view(), name="analytics-snapshots"),
    path(
        "snapshots/generate/",
        GenerateDailySnapshotView.as_view(),
        name="analytics-snapshots-generate",
    ),
]
