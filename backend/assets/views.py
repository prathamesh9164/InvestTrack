from django.db.models import Q
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import Asset
from .serializers import AssetSerializer


class AssetListCreateView(generics.ListCreateAPIView):
    """
    GET /api/assets/  — List active assets with optional filters.
    POST /api/assets/ — Create a new asset.
    """

    serializer_class = AssetSerializer

    def get_queryset(self):
        queryset = Asset.objects.filter(is_active=True).order_by("name")
        asset_type = self.request.query_params.get("asset_type")
        market = self.request.query_params.get("market")
        search = self.request.query_params.get("search")

        if asset_type:
            queryset = queryset.filter(asset_type=asset_type.upper())
        if market:
            queryset = queryset.filter(market=market.upper())
        if search:
            term = search.strip()
            queryset = queryset.filter(
                Q(name__icontains=term)
                | Q(symbol__icontains=term)
                | Q(isin__icontains=term)
            )
        return queryset


class AssetSearchView(APIView):
    """
    GET /api/assets/search/?q=...&asset_type=...&market=...
    Lightweight non-paginated search endpoint for asset autocomplete.
    """

    def get(self, request):
        query = request.query_params.get("q", "").strip()
        asset_type = request.query_params.get("asset_type", "").strip().upper()
        market = request.query_params.get("market", "").strip().upper()

        queryset = Asset.objects.filter(is_active=True)
        if asset_type:
            queryset = queryset.filter(asset_type=asset_type)
        if market:
            queryset = queryset.filter(market=market)
        if query:
            queryset = queryset.filter(
                Q(name__icontains=query)
                | Q(symbol__icontains=query)
                | Q(isin__icontains=query)
            )

        results = AssetSerializer(queryset.order_by("name")[:25], many=True).data
        return Response({"results": results}, status=status.HTTP_200_OK)
