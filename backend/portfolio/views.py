from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .services import (
    get_holding_detail,
    get_portfolio_allocation,
    get_portfolio_holdings,
    get_portfolio_summary,
)


class PortfolioSummaryView(APIView):
    """GET /api/portfolio/summary/"""

    def get(self, request):
        return Response(get_portfolio_summary(), status=status.HTTP_200_OK)


class PortfolioHoldingsListView(APIView):
    """GET /api/portfolio/holdings/"""

    def get(self, request):
        holdings = get_portfolio_holdings()
        return Response({"results": holdings}, status=status.HTTP_200_OK)


class PortfolioHoldingDetailView(APIView):
    """GET /api/portfolio/holdings/{asset_id}/"""

    def get(self, request, asset_id):
        detail = get_holding_detail(asset_id)
        return Response(detail, status=status.HTTP_200_OK)


class PortfolioAllocationView(APIView):
    """GET /api/portfolio/allocation/"""

    def get(self, request):
        return Response(get_portfolio_allocation(), status=status.HTTP_200_OK)
