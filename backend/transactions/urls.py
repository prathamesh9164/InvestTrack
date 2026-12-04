from django.urls import path
from .views import (
    TransactionImportBatchDetailView,
    TransactionImportConfirmView,
    TransactionImportPreviewView,
    TransactionImportTemplateView,
    TransactionListCreateView,
    TransactionRetrieveUpdateDestroyView,
)

urlpatterns = [
    path("", TransactionListCreateView.as_view(), name="transaction-list-create"),
    path("import/preview/", TransactionImportPreviewView.as_view(), name="transaction-import-preview"),
    path("import/confirm/", TransactionImportConfirmView.as_view(), name="transaction-import-confirm"),
    path("import/template/", TransactionImportTemplateView.as_view(), name="transaction-import-template"),
    path("import/<uuid:pk>/", TransactionImportBatchDetailView.as_view(), name="transaction-import-detail"),
    path("<uuid:pk>/", TransactionRetrieveUpdateDestroyView.as_view(), name="transaction-detail"),
]
