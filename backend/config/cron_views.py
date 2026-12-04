"""
CRON_SECRET-protected HTTP endpoints for zero-cost GitHub Actions scheduling.
Replaces persistent Redis/Celery workers on Render Free Web Service.
"""
import hmac
import logging

from django.conf import settings
from rest_framework import status
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from analytics.services.historical_snapshot_service import generate_daily_snapshot
from market_data.services.exchange_rate_service import sync_usd_inr_rate
from market_data.services.nav_sync_service import sync_mutual_fund_navs
from market_data.services.stock_price_service import sync_indian_stocks, sync_us_stocks
from sip.models import SIPPlan
from sip.services import generate_installments_for_plan

logger = logging.getLogger(__name__)


class CronSecretPermission(BasePermission):
    """Requires a valid X-Cron-Secret header matching settings.CRON_SECRET."""

    def has_permission(self, request, view):
        configured = getattr(settings, "CRON_SECRET", "")
        provided = request.headers.get("X-Cron-Secret", "")
        if not configured or not provided:
            return False
        return hmac.compare_digest(provided, configured)


class CronJobTriggerView(APIView):
    """
    POST /api/cron/<job_name>/
    Supported jobs:
      - sync-india-stocks
      - sync-us-stocks
      - sync-mf-navs
      - sync-exchange-rates
      - generate-daily-snapshot
      - generate-sip-installments
    """

    permission_classes = [CronSecretPermission]

    def post(self, request, job_name: str):
        if job_name == "sync-india-stocks":
            log = sync_indian_stocks()
            return Response(
                {
                    "job": job_name,
                    "status": log.status,
                    "inserted": log.records_inserted,
                    "updated": log.records_updated,
                    "failures": log.failures_count,
                },
                status=status.HTTP_200_OK,
            )

        if job_name == "sync-us-stocks":
            log = sync_us_stocks()
            return Response(
                {
                    "job": job_name,
                    "status": log.status,
                    "inserted": log.records_inserted,
                    "updated": log.records_updated,
                    "failures": log.failures_count,
                },
                status=status.HTTP_200_OK,
            )

        if job_name == "sync-mf-navs":
            log = sync_mutual_fund_navs(incremental=True)
            return Response(
                {
                    "job": job_name,
                    "status": log.status,
                    "inserted": log.records_inserted,
                    "updated": log.records_updated,
                    "failures": log.failures_count,
                },
                status=status.HTTP_200_OK,
            )

        if job_name == "sync-exchange-rates":
            log = sync_usd_inr_rate()
            return Response(
                {
                    "job": job_name,
                    "status": log.status,
                    "inserted": log.records_inserted,
                    "updated": log.records_updated,
                    "failures": log.failures_count,
                },
                status=status.HTTP_200_OK,
            )

        if job_name == "generate-daily-snapshot":
            try:
                snapshot, created = generate_daily_snapshot()
                return Response(
                    {
                        "job": job_name,
                        "snapshot_date": snapshot.snapshot_date.isoformat(),
                        "created": created,
                        "completeness": snapshot.valuation_completeness,
                    },
                    status=status.HTTP_200_OK,
                )
            except Exception as exc:
                logger.warning("Cron daily snapshot skipped: %s", exc)
                return Response(
                    {"job": job_name, "created": False, "detail": str(exc)},
                    status=status.HTTP_200_OK,
                )

        if job_name == "generate-sip-installments":
            total_created = 0
            active_plans = SIPPlan.objects.filter(status=SIPPlan.Status.ACTIVE)
            for plan in active_plans:
                total_created += len(generate_installments_for_plan(plan, horizon_months=12))
            return Response(
                {
                    "job": job_name,
                    "active_plans": active_plans.count(),
                    "installments_created": total_created,
                },
                status=status.HTTP_200_OK,
            )

        return Response(
            {"detail": f"Unknown cron job '{job_name}'."},
            status=status.HTTP_404_NOT_FOUND,
        )
