from django.urls import path
from .views import (
    SIPInstallmentExecuteView,
    SIPInstallmentFailView,
    SIPInstallmentSkipView,
    SIPInstallmentsListView,
    SIPPlanCancelView,
    SIPPlanDetailView,
    SIPPlanGenerateInstallmentsView,
    SIPPlanListCreateView,
    SIPPlanPauseView,
    SIPPlanResumeView,
    SIPReconcileConfirmView,
    SIPReconcilePreviewView,
)

urlpatterns = [
    path("", SIPPlanListCreateView.as_view(), name="sip-list-create"),
    path("installments/<uuid:pk>/execute/", SIPInstallmentExecuteView.as_view(), name="sip-installment-execute"),
    path("installments/<uuid:pk>/skip/", SIPInstallmentSkipView.as_view(), name="sip-installment-skip"),
    path("installments/<uuid:pk>/fail/", SIPInstallmentFailView.as_view(), name="sip-installment-fail"),
    path("<uuid:pk>/", SIPPlanDetailView.as_view(), name="sip-detail"),
    path("<uuid:pk>/pause/", SIPPlanPauseView.as_view(), name="sip-pause"),
    path("<uuid:pk>/resume/", SIPPlanResumeView.as_view(), name="sip-resume"),
    path("<uuid:pk>/cancel/", SIPPlanCancelView.as_view(), name="sip-cancel"),
    path("<uuid:pk>/generate-installments/", SIPPlanGenerateInstallmentsView.as_view(), name="sip-generate"),
    path("<uuid:pk>/installments/", SIPInstallmentsListView.as_view(), name="sip-installments"),
    path("<uuid:pk>/reconcile/preview/", SIPReconcilePreviewView.as_view(), name="sip-reconcile-preview"),
    path("<uuid:pk>/reconcile/confirm/", SIPReconcileConfirmView.as_view(), name="sip-reconcile-confirm"),
]
