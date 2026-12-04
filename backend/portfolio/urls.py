from django.urls import path
from .views import (
    PortfolioAllocationView,
    PortfolioHoldingDetailView,
    PortfolioHoldingsListView,
    PortfolioSummaryView,
)

urlpatterns = [
    path("summary/", PortfolioSummaryView.as_view(), name="portfolio-summary"),
    path("holdings/", PortfolioHoldingsListView.as_view(), name="portfolio-holdings"),
    path(
        "holdings/<uuid:asset_id>/",
        PortfolioHoldingDetailView.as_view(),
        name="portfolio-holding-detail",
    ),
    path("allocation/", PortfolioAllocationView.as_view(), name="portfolio-allocation"),
]
