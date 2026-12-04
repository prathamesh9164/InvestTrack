from datetime import datetime
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from portfolio.models import PortfolioSnapshot
from .serializers import PortfolioSnapshotSerializer
from .services import (
    generate_daily_snapshot,
    get_allocation_history,
    get_analytics_overview,
    get_asset_performance_detail,
    get_asset_performance_list,
    get_portfolio_performance,
    get_returns_summary,
)


class AnalyticsOverviewView(APIView):
    """GET /api/analytics/overview/"""

    def get(self, request):
        return Response(get_analytics_overview(), status=status.HTTP_200_OK)


class AnalyticsPerformanceView(APIView):
    """GET /api/analytics/performance/"""

    def get(self, request):
        params = request.query_params
        data = get_portfolio_performance(
            period=params.get("period"),
            start_date=params.get("start_date"),
            end_date=params.get("end_date"),
            market=params.get("market"),
            asset_category=params.get("asset_category"),
            asset_id=params.get("asset_id"),
        )
        return Response(data, status=status.HTTP_200_OK)


class AnalyticsAssetPerformanceListView(APIView):
    """GET /api/analytics/asset-performance/"""

    def get(self, request):
        return Response({"results": get_asset_performance_list()}, status=status.HTTP_200_OK)


class AnalyticsAssetPerformanceDetailView(APIView):
    """GET /api/analytics/asset-performance/{asset_id}/"""

    def get(self, request, asset_id):
        params = request.query_params
        data = get_asset_performance_detail(
            asset_id,
            period=params.get("period"),
            start_date=params.get("start_date"),
            end_date=params.get("end_date"),
        )
        return Response(data, status=status.HTTP_200_OK)


class AnalyticsAllocationHistoryView(APIView):
    """GET /api/analytics/allocation-history/"""

    def get(self, request):
        params = request.query_params
        data = get_allocation_history(
            period=params.get("period"),
            start_date=params.get("start_date"),
            end_date=params.get("end_date"),
        )
        return Response(data, status=status.HTTP_200_OK)


class AnalyticsReturnsView(APIView):
    """GET /api/analytics/returns/"""

    def get(self, request):
        return Response(get_returns_summary(), status=status.HTTP_200_OK)


class PortfolioSnapshotListView(generics.ListAPIView):
    """GET /api/analytics/snapshots/"""

    queryset = PortfolioSnapshot.objects.order_by("-snapshot_date")
    serializer_class = PortfolioSnapshotSerializer


class GenerateDailySnapshotView(APIView):
    """POST /api/analytics/snapshots/generate/"""

    def post(self, request):
        raw_date = request.data.get("snapshot_date")
        target_date = None
        if raw_date:
            try:
                target_date = datetime.strptime(str(raw_date), "%Y-%m-%d").date()
            except ValueError as exc:
                raise ValidationError(
                    {"snapshot_date": "snapshot_date must be in YYYY-MM-DD format."}
                ) from exc

        snapshot, created = generate_daily_snapshot(snapshot_date=target_date)
        return Response(
            {
                "created": created,
                "snapshot": PortfolioSnapshotSerializer(snapshot).data,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )
