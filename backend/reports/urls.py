from django.urls import path
from .views import (
    ExportCSVView,
    ExportExcelView,
    ExportPDFView,
    HoldingsReportView,
    MutualFundsReportView,
    PerformanceReportView,
    PortfolioSummaryReportView,
    RealizedPnLReportView,
    ReportsIndexView,
    SipsReportView,
    TransactionsReportView,
)

urlpatterns = [
    path("", ReportsIndexView.as_view(), name="reports-index"),
    path("portfolio-summary/", PortfolioSummaryReportView.as_view(), name="report-portfolio-summary"),
    path("holdings/", HoldingsReportView.as_view(), name="report-holdings"),
    path("transactions/", TransactionsReportView.as_view(), name="report-transactions"),
    path("realized-pnl/", RealizedPnLReportView.as_view(), name="report-realized-pnl"),
    path("mutual-funds/", MutualFundsReportView.as_view(), name="report-mutual-funds"),
    path("sips/", SipsReportView.as_view(), name="report-sips"),
    path("performance/", PerformanceReportView.as_view(), name="report-performance"),
    path("export/pdf/", ExportPDFView.as_view(), name="report-export-pdf"),
    path("export/excel/", ExportExcelView.as_view(), name="report-export-excel"),
    path("export/csv/", ExportCSVView.as_view(), name="report-export-csv"),
]
