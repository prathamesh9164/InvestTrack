from django.urls import path
from .views import (
    MutualFundDetailView,
    MutualFundListCreateView,
    MutualFundNAVImportConfirmView,
    MutualFundNAVImportPreviewView,
    MutualFundNAVListCreateView,
    MutualFundPurchaseView,
    MutualFundRedemptionView,
    MutualFundSearchView,
    MutualFundStatementConfirmView,
    MutualFundStatementPreviewView,
    MutualFundTransactionsView,
)

urlpatterns = [
    path("", MutualFundListCreateView.as_view(), name="mf-list-create"),
    path("search/", MutualFundSearchView.as_view(), name="mf-search"),
    path("nav/import/preview/", MutualFundNAVImportPreviewView.as_view(), name="mf-nav-import-preview"),
    path("nav/import/confirm/", MutualFundNAVImportConfirmView.as_view(), name="mf-nav-import-confirm"),
    path("statement/preview/", MutualFundStatementPreviewView.as_view(), name="mf-statement-preview"),
    path("statement/confirm/", MutualFundStatementConfirmView.as_view(), name="mf-statement-confirm"),
    path("<uuid:pk>/", MutualFundDetailView.as_view(), name="mf-detail"),
    path("<uuid:pk>/purchase/", MutualFundPurchaseView.as_view(), name="mf-purchase"),
    path("<uuid:pk>/redemption/", MutualFundRedemptionView.as_view(), name="mf-redemption"),
    path("<uuid:pk>/transactions/", MutualFundTransactionsView.as_view(), name="mf-transactions"),
    path("<uuid:pk>/nav/", MutualFundNAVListCreateView.as_view(), name="mf-nav-list-create"),
]
