from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from market_data.models import MarketPrice
from transactions.models import Transaction
from transactions.serializers import TransactionSerializer
from .models import MutualFundScheme
from .serializers import (
    LumpSumPurchaseSerializer,
    MutualFundRedemptionSerializer,
    MutualFundSchemeCreateSerializer,
    MutualFundSchemeUpdateSerializer,
    NAVEntrySerializer,
    StatementImportConfirmSerializer,
)
from .services import (
    add_nav_entry,
    build_scheme_with_portfolio_metrics,
    confirm_nav_csv,
    create_mutual_fund_scheme,
    preview_nav_csv,
    record_lump_sum_purchase,
    record_redemption,
    update_mutual_fund_scheme,
)
from .statement_import_service import (
    MAX_STATEMENT_BYTES,
    confirm_amc_statement_import,
    preview_amc_statement,
)


class MutualFundListCreateView(APIView):
    """GET /api/mutual-funds/ & POST /api/mutual-funds/"""

    def get(self, request):
        qs = MutualFundScheme.objects.select_related("asset").order_by("asset__name")
        category = request.query_params.get("category", "").strip().upper()
        search = request.query_params.get("search", "").strip()
        if category:
            qs = qs.filter(category=category)
        if search:
            qs = qs.filter(
                Q(asset__name__icontains=search)
                | Q(scheme_code__icontains=search)
                | Q(fund_house__icontains=search)
                | Q(asset__isin__icontains=search)
            )
        results = [build_scheme_with_portfolio_metrics(s) for s in qs]
        return Response({"results": results}, status=status.HTTP_200_OK)

    def post(self, request):
        serializer = MutualFundSchemeCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        scheme = create_mutual_fund_scheme(**serializer.validated_data)
        return Response(
            build_scheme_with_portfolio_metrics(scheme),
            status=status.HTTP_201_CREATED,
        )


class MutualFundDetailView(APIView):
    """GET / PUT / PATCH /api/mutual-funds/{id}/"""

    def get(self, request, pk):
        scheme = get_object_or_404(MutualFundScheme.objects.select_related("asset"), pk=pk)
        return Response(build_scheme_with_portfolio_metrics(scheme), status=status.HTTP_200_OK)

    def put(self, request, pk):
        return self._update(request, pk)

    def patch(self, request, pk):
        return self._update(request, pk)

    def _update(self, request, pk):
        scheme = get_object_or_404(MutualFundScheme.objects.select_related("asset"), pk=pk)
        serializer = MutualFundSchemeUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = update_mutual_fund_scheme(scheme, serializer.validated_data)
        return Response(build_scheme_with_portfolio_metrics(updated), status=status.HTTP_200_OK)


class MutualFundSearchView(APIView):
    """GET /api/mutual-funds/search/?q=..."""

    def get(self, request):
        q = request.query_params.get("q", "").strip()
        qs = MutualFundScheme.objects.select_related("asset").filter(
            status=MutualFundScheme.Status.ACTIVE
        )
        if q:
            qs = qs.filter(
                Q(asset__name__icontains=q)
                | Q(scheme_code__icontains=q)
                | Q(fund_house__icontains=q)
            )
        data = [
            {
                "id": str(s.id),
                "asset_id": str(s.asset_id),
                "scheme_name": s.asset.name,
                "scheme_code": s.scheme_code,
                "fund_house": s.fund_house,
                "category": s.category,
                "plan_type": s.plan_type,
                "option_type": s.option_type,
            }
            for s in qs[:25]
        ]
        return Response({"results": data}, status=status.HTTP_200_OK)


class MutualFundPurchaseView(APIView):
    """POST /api/mutual-funds/{id}/purchase/"""

    def post(self, request, pk):
        scheme = get_object_or_404(MutualFundScheme.objects.select_related("asset"), pk=pk)
        serializer = LumpSumPurchaseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tx = record_lump_sum_purchase(scheme, **serializer.validated_data)
        return Response(TransactionSerializer(tx).data, status=status.HTTP_201_CREATED)


class MutualFundRedemptionView(APIView):
    """POST /api/mutual-funds/{id}/redemption/"""

    def post(self, request, pk):
        scheme = get_object_or_404(MutualFundScheme.objects.select_related("asset"), pk=pk)
        serializer = MutualFundRedemptionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tx = record_redemption(scheme, **serializer.validated_data)
        return Response(TransactionSerializer(tx).data, status=status.HTTP_201_CREATED)


class MutualFundTransactionsView(APIView):
    """GET /api/mutual-funds/{id}/transactions/"""

    def get(self, request, pk):
        scheme = get_object_or_404(MutualFundScheme.objects.select_related("asset"), pk=pk)
        txs = (
            Transaction.objects.filter(asset=scheme.asset, is_deleted=False)
            .select_related("asset")
            .order_by("-transaction_date", "-created_at")
        )
        return Response(
            {"results": TransactionSerializer(txs, many=True).data},
            status=status.HTTP_200_OK,
        )


class MutualFundNAVListCreateView(APIView):
    """GET / POST /api/mutual-funds/{id}/nav/"""

    def get(self, request, pk):
        scheme = get_object_or_404(MutualFundScheme.objects.select_related("asset"), pk=pk)
        navs = MarketPrice.objects.filter(asset=scheme.asset).order_by("-price_date", "-fetched_at")
        return Response(
            {"results": NAVEntrySerializer(navs, many=True).data},
            status=status.HTTP_200_OK,
        )

    def post(self, request, pk):
        scheme = get_object_or_404(MutualFundScheme.objects.select_related("asset"), pk=pk)
        serializer = NAVEntrySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        entry = add_nav_entry(
            scheme,
            nav_date=serializer.validated_data["price_date"],
            nav_value=serializer.validated_data["price"],
            source=serializer.validated_data.get("data_source", "MANUAL"),
        )
        return Response(NAVEntrySerializer(entry).data, status=status.HTTP_201_CREATED)


class MutualFundNAVImportPreviewView(APIView):
    """POST /api/mutual-funds/nav/import/preview/"""

    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        uploaded = request.FILES.get("file")
        if not uploaded:
            raise ValidationError({"file": "Please upload a NAV CSV file."})
        return Response(preview_nav_csv(uploaded), status=status.HTTP_200_OK)


class MutualFundNAVImportConfirmView(APIView):
    """POST /api/mutual-funds/nav/import/confirm/"""

    parser_classes = [JSONParser]

    def post(self, request):
        rows = request.data.get("rows")
        if not isinstance(rows, list):
            raise ValidationError({"rows": "Expected a list of validated NAV rows."})
        return Response(confirm_nav_csv(rows), status=status.HTTP_201_CREATED)


class MutualFundStatementPreviewView(APIView):
    """POST /api/mutual-funds/statement/preview/"""

    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        import json

        uploaded = request.FILES.get("file")
        if not uploaded:
            raise ValidationError({"file": "Please upload an AMC statement (.xlsx, .csv, or .pdf)."})
        if uploaded.size is not None and uploaded.size > MAX_STATEMENT_BYTES:
            raise ValidationError(
                {"file": "Uploaded statement exceeds the maximum allowed size of 10 MB."}
            )

        raw_mapping = request.data.get("column_mapping")
        column_mapping = None
        if raw_mapping:
            if isinstance(raw_mapping, str):
                try:
                    column_mapping = json.loads(raw_mapping)
                except json.JSONDecodeError as exc:
                    raise ValidationError({"column_mapping": "Invalid JSON mapping."}) from exc
            elif isinstance(raw_mapping, dict):
                column_mapping = raw_mapping

        raw_bytes = uploaded.read()
        result = preview_amc_statement(
            filename=uploaded.name,
            raw_bytes=raw_bytes,
            column_mapping=column_mapping,
        )
        return Response(result, status=status.HTTP_200_OK)


class MutualFundStatementConfirmView(APIView):
    """POST /api/mutual-funds/statement/confirm/"""

    parser_classes = [JSONParser]

    def post(self, request):
        serializer = StatementImportConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        result = confirm_amc_statement_import(
            filename=data["filename"],
            file_type=data["file_type"],
            file_hash=data["file_hash"],
            items=data["items"],
        )
        return Response(result, status=status.HTTP_201_CREATED)
