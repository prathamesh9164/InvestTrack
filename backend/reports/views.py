from django.http import HttpResponse
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .services.csv_export_service import export_report_csv
from .services.excel_export_service import export_report_xlsx
from .services.pdf_export_service import export_report_pdf
from .services.report_data_service import (
    ReportFilters,
    build_holdings_report,
    build_mutual_funds_report,
    build_performance_report,
    build_portfolio_summary_report,
    build_realized_pnl_report,
    build_sips_report,
    build_transactions_report,
)

VALID_REPORT_TYPES = {
    "portfolio_summary",
    "holdings",
    "transactions",
    "realized_pnl",
    "mutual_funds",
    "sips",
    "performance",
}


class ReportsIndexView(APIView):
    """GET /api/reports/"""

    def get(self, request):
        return Response(
            {
                "report_types": sorted(VALID_REPORT_TYPES),
                "export_formats": ["pdf", "excel", "csv"],
                "periods": ["1M", "3M", "6M", "1Y", "3Y", "5Y", "ALL", "CUSTOM"],
            },
            status=status.HTTP_200_OK,
        )


class PortfolioSummaryReportView(APIView):
    def get(self, request):
        return Response(
            build_portfolio_summary_report(ReportFilters.from_dict(request.query_params)),
            status=status.HTTP_200_OK,
        )


class HoldingsReportView(APIView):
    def get(self, request):
        return Response(
            build_holdings_report(ReportFilters.from_dict(request.query_params)),
            status=status.HTTP_200_OK,
        )


class TransactionsReportView(APIView):
    def get(self, request):
        return Response(
            build_transactions_report(ReportFilters.from_dict(request.query_params)),
            status=status.HTTP_200_OK,
        )


class RealizedPnLReportView(APIView):
    def get(self, request):
        return Response(
            build_realized_pnl_report(ReportFilters.from_dict(request.query_params)),
            status=status.HTTP_200_OK,
        )


class MutualFundsReportView(APIView):
    def get(self, request):
        return Response(
            build_mutual_funds_report(ReportFilters.from_dict(request.query_params)),
            status=status.HTTP_200_OK,
        )


class SipsReportView(APIView):
    def get(self, request):
        return Response(
            build_sips_report(ReportFilters.from_dict(request.query_params)),
            status=status.HTTP_200_OK,
        )


class PerformanceReportView(APIView):
    def get(self, request):
        return Response(
            build_performance_report(ReportFilters.from_dict(request.query_params)),
            status=status.HTTP_200_OK,
        )


class ExportPDFView(APIView):
    """POST /api/reports/export/pdf/"""

    def post(self, request):
        report_type = str(request.data.get("report_type") or "portfolio_summary")
        if report_type not in VALID_REPORT_TYPES:
            raise ValidationError({"report_type": f"Unsupported report_type '{report_type}'."})
        filters = ReportFilters.from_dict(request.data)
        filename, pdf_bytes = export_report_pdf(report_type, filters)
        resp = HttpResponse(pdf_bytes, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="{filename}"'
        return resp


class ExportExcelView(APIView):
    """POST /api/reports/export/excel/"""

    def post(self, request):
        filters = ReportFilters.from_dict(request.data)
        filename, xlsx_bytes = export_report_xlsx(filters)
        resp = HttpResponse(
            xlsx_bytes,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        resp["Content-Disposition"] = f'attachment; filename="{filename}"'
        return resp


class ExportCSVView(APIView):
    """POST /api/reports/export/csv/"""

    def post(self, request):
        report_type = str(request.data.get("report_type") or "transactions")
        if report_type not in VALID_REPORT_TYPES:
            raise ValidationError({"report_type": f"Unsupported report_type '{report_type}'."})
        filters = ReportFilters.from_dict(request.data)
        filename, csv_text = export_report_csv(report_type, filters)
        resp = HttpResponse(csv_text, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="{filename}"'
        return resp
