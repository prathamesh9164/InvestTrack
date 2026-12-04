from django.db.models import Q
from django.http import HttpResponse
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .importers import confirm_import, generate_csv_template, preview_import
from .models import ImportBatch, Transaction
from .serializers import (
    ImportBatchSerializer,
    TransactionDetailSerializer,
    TransactionSerializer,
)
from .services import (
    create_transaction,
    soft_delete_transaction,
    update_transaction,
)


class TransactionListCreateView(generics.ListCreateAPIView):
    """
    GET /api/transactions/  — Filterable, searchable, sortable, paginated ledger.
    POST /api/transactions/ — Create a BUY or SELL transaction with chronological validation.
    """

    serializer_class = TransactionSerializer

    def get_queryset(self):
        qs = (
            Transaction.objects.filter(is_deleted=False)
            .select_related("asset")
            .order_by("-transaction_date", "-created_at")
        )
        params = self.request.query_params

        search = params.get("search", "").strip()
        if search:
            qs = qs.filter(
                Q(asset__name__icontains=search)
                | Q(asset__symbol__icontains=search)
                | Q(notes__icontains=search)
            )

        tx_type = params.get("transaction_type", "").strip().upper()
        if tx_type in (Transaction.TransactionType.BUY, Transaction.TransactionType.SELL):
            qs = qs.filter(transaction_type=tx_type)

        market = params.get("market", "").strip().upper()
        if market:
            qs = qs.filter(asset__market=market)

        asset_category = params.get("asset_category", "").strip().upper()
        if asset_category:
            qs = qs.filter(asset__asset_type=asset_category)

        start_date = params.get("start_date", "").strip()
        if start_date:
            qs = qs.filter(transaction_date__gte=start_date)

        end_date = params.get("end_date", "").strip()
        if end_date:
            qs = qs.filter(transaction_date__lte=end_date)

        ordering = params.get("ordering", "").strip()
        if ordering == "transaction_date":
            qs = qs.order_by("transaction_date", "created_at")
        elif ordering == "-transaction_date":
            qs = qs.order_by("-transaction_date", "-created_at")

        return qs

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tx = create_transaction(serializer.validated_data)
        output = self.get_serializer(tx)
        return Response(output.data, status=status.HTTP_201_CREATED)


class TransactionRetrieveUpdateDestroyView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET /api/transactions/{id}/
    PUT / PATCH /api/transactions/{id}/
    DELETE /api/transactions/{id}/ (soft delete with chronological revalidation & audit)
    """

    queryset = Transaction.objects.filter(is_deleted=False).select_related("asset").prefetch_related("audits")

    def get_serializer_class(self):
        if self.request.method == "GET":
            return TransactionDetailSerializer
        return TransactionSerializer

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        updated = update_transaction(instance, serializer.validated_data)
        return Response(TransactionDetailSerializer(updated).data, status=status.HTTP_200_OK)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        soft_delete_transaction(instance)
        return Response(status=status.HTTP_204_NO_CONTENT)


class TransactionImportPreviewView(APIView):
    """POST /api/transactions/import/preview/"""

    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        uploaded_file = request.FILES.get("file")
        if not uploaded_file:
            raise ValidationError({"file": "Please upload a CSV or XLSX file."})
        preview_data = preview_import(uploaded_file)
        return Response(preview_data, status=status.HTTP_200_OK)


class TransactionImportConfirmView(APIView):
    """POST /api/transactions/import/confirm/"""

    parser_classes = [JSONParser]

    def post(self, request):
        batch = confirm_import(request.data)
        return Response(ImportBatchSerializer(batch).data, status=status.HTTP_201_CREATED)


class TransactionImportTemplateView(APIView):
    """GET /api/transactions/import/template/"""

    def get(self, request):
        csv_content = generate_csv_template()
        response = HttpResponse(csv_content, content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="investtrack_import_template.csv"'
        return response


class TransactionImportBatchDetailView(generics.RetrieveAPIView):
    """GET /api/transactions/import/{id}/"""

    queryset = ImportBatch.objects.all()
    serializer_class = ImportBatchSerializer
