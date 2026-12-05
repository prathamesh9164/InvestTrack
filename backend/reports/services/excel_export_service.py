import io
from decimal import Decimal
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from .csv_export_service import sanitize_spreadsheet_cell
from .report_data_service import ReportFilters, build_full_report_bundle

HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")


def _to_excel_decimal(val: str | None) -> Decimal | str:
    if val is None or val == "":
        return "Unavailable"
    return Decimal(str(val))


def _style_sheet(ws, headers: list[str], rows: list[list], money_cols: set[int] | None = None, qty_cols: set[int] | None = None):
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL

    for row in rows:
        ws.append([sanitize_spreadsheet_cell(cell) for cell in row])

    money_cols = money_cols or set()
    qty_cols = qty_cols or set()
    for row_idx in range(2, len(rows) + 2):
        for col_idx in money_cols:
            c = ws.cell(row=row_idx, column=col_idx)
            if isinstance(c.value, Decimal):
                c.number_format = "#,##0.00"
        for col_idx in qty_cols:
            c = ws.cell(row=row_idx, column=col_idx)
            if isinstance(c.value, Decimal):
                c.number_format = "0.000000"

    ws.freeze_panes = "A2"
    if rows:
        ws.auto_filter.ref = ws.dimensions

    for col in ws.columns:
        max_len = max((len(str(cell.value or "")) for cell in col), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 3, 12), 42)


def export_report_xlsx(filters: ReportFilters) -> tuple[str, bytes]:
    """Generate a 7-worksheet Excel XLSX workbook preserving Decimal precision."""
    bundle = build_full_report_bundle(filters)
    wb = Workbook()

    # 1. Portfolio Summary
    ws_sum = wb.active
    ws_sum.title = "Portfolio Summary"
    s = bundle["portfolio_summary"]["summary"]
    sum_rows = [
        ["Generated At", bundle["portfolio_summary"]["generated_at"]],
        ["Reporting Period", bundle["portfolio_summary"]["reporting_period"]],
        ["Total Invested Capital (INR)", _to_excel_decimal(s["total_invested_capital_inr"])],
        ["Current Market Value (INR)", _to_excel_decimal(s["current_market_value_inr"])],
        ["Realized P&L (INR)", _to_excel_decimal(s["realized_pnl_inr"])],
        ["Unrealized P&L (INR)", _to_excel_decimal(s["unrealized_pnl_inr"])],
        ["Total P&L (INR)", _to_excel_decimal(s["total_pnl_inr"])],
        ["Absolute Return (%)", _to_excel_decimal(s["overall_return_percentage"])],
        ["XIRR (%)", _to_excel_decimal(s["xirr_percentage"])],
        ["Valuation Completeness", s["valuation_completeness"]],
    ]
    _style_sheet(ws_sum, ["Metric", "Value"], sum_rows, money_cols={2})

    # 2. Holdings
    ws_hold = wb.create_sheet("Holdings")
    hold_headers = [
        "Asset Name",
        "Symbol",
        "Category",
        "Market",
        "Exchange",
        "Currency",
        "Quantity",
        "Avg Cost",
        "Latest Price",
        "Price Date",
        "Cost Basis",
        "Market Value",
        "Unrealized P&L",
        "Return %",
        "Status",
    ]
    hold_rows = [
        [
            r["asset_name"],
            r["symbol"],
            r["asset_category"],
            r["market"],
            r["exchange"],
            r["currency"],
            Decimal(r["quantity"]),
            Decimal(r["weighted_average_cost"]),
            _to_excel_decimal(r["latest_market_price"]),
            r["market_price_date"] or "N/A",
            Decimal(r["remaining_cost_basis"]),
            _to_excel_decimal(r["current_market_value"]),
            _to_excel_decimal(r["unrealized_pnl"]),
            _to_excel_decimal(r["return_percentage"]),
            r["valuation_status"],
        ]
        for r in bundle["holdings"]["rows"]
    ]
    _style_sheet(ws_hold, hold_headers, hold_rows, money_cols={8, 9, 11, 12, 13, 14}, qty_cols={7})

    # 3. Transactions
    ws_tx = wb.create_sheet("Transactions")
    tx_headers = [
        "Date",
        "Asset Name",
        "Symbol",
        "Type",
        "Quantity",
        "Unit Price",
        "Gross Amount",
        "Brokerage",
        "Taxes",
        "Other Charges",
        "Net Amount",
        "Currency",
        "INR Equivalent",
        "Source",
        "Notes",
    ]
    tx_rows = [
        [
            r["transaction_date"],
            r["asset_name"],
            r["symbol"],
            r["transaction_type"],
            Decimal(r["quantity"]),
            Decimal(r["unit_price"]),
            Decimal(r["gross_amount"]),
            Decimal(r["brokerage"]),
            Decimal(r["taxes"]),
            Decimal(r["other_charges"]),
            Decimal(r["net_amount"]),
            r["currency"],
            Decimal(r["inr_equivalent"]),
            r["source"],
            r["notes"],
        ]
        for r in bundle["transactions"]["rows"]
    ]
    _style_sheet(ws_tx, tx_headers, tx_rows, money_cols={6, 7, 8, 9, 10, 11, 13}, qty_cols={5})

    # 4. Realized P&L
    ws_rpnl = wb.create_sheet("Realized P&L")
    rpnl_headers = [
        "Sale Date",
        "Asset Name",
        "Symbol",
        "Market",
        "Quantity Sold",
        "Sale Proceeds",
        "Allocated Cost Basis",
        "Charges",
        "Realized P&L",
        "Currency",
        "INR Equivalent",
    ]
    rpnl_rows = [
        [
            r["sale_date"],
            r["asset_name"],
            r["symbol"],
            r["market"],
            Decimal(r["quantity_sold"]),
            Decimal(r["sale_proceeds"]),
            Decimal(r["allocated_cost_basis"]),
            Decimal(r["transaction_charges"]),
            Decimal(r["realized_pnl"]),
            r["currency"],
            Decimal(r["inr_equivalent"]),
        ]
        for r in bundle["realized_pnl"]["rows"]
    ]
    _style_sheet(ws_rpnl, rpnl_headers, rpnl_rows, money_cols={6, 7, 8, 9, 11}, qty_cols={5})

    # 5. Mutual Funds
    ws_mf = wb.create_sheet("Mutual Funds")
    mf_headers = [
        "Scheme Name",
        "AMC",
        "Plan",
        "Option",
        "Units Held",
        "Avg Cost",
        "Latest NAV",
        "NAV Date",
        "Invested Amount",
        "Current Value",
        "Unrealized P&L",
        "Active SIPs",
    ]
    mf_rows = [
        [
            r["scheme_name"],
            r["amc"],
            r["plan_type"],
            r["option_type"],
            Decimal(r["units_held"]),
            Decimal(r["average_cost"]),
            _to_excel_decimal(r["latest_nav"]),
            r["nav_date"] or "N/A",
            Decimal(r["invested_amount"]),
            _to_excel_decimal(r["current_value"]),
            _to_excel_decimal(r["unrealized_pnl"]),
            r["active_sips_count"],
        ]
        for r in bundle["mutual_funds"]["rows"]
    ]
    _style_sheet(ws_mf, mf_headers, mf_rows, money_cols={6, 7, 9, 10, 11}, qty_cols={5})

    # 6. SIP Details
    ws_sip = wb.create_sheet("SIP Details")
    sip_headers = [
        "Scheme",
        "SIP Name",
        "Monthly Amount",
        "Currency",
        "Start Date",
        "End Date",
        "Day",
        "Executed",
        "Total Invested",
        "Pending",
        "Skipped",
        "Failed",
        "Status",
    ]
    sip_rows = [
        [
            r["scheme_name"],
            r["sip_name"] or r["scheme_name"],
            Decimal(r["monthly_amount"]),
            r["currency"],
            r["start_date"],
            r["end_date"] or "Ongoing",
            r["installment_day"],
            r["executed_installments"],
            Decimal(r["total_invested"]),
            r["pending_installments"],
            r["skipped_installments"],
            r["failed_installments"],
            r["status"],
        ]
        for r in bundle["sips"]["rows"]
    ]
    _style_sheet(ws_sip, sip_headers, sip_rows, money_cols={3, 9})

    # 7. Historical Performance
    ws_perf = wb.create_sheet("Historical Performance")
    perf_headers = [
        "Snapshot Date",
        "Market Value (INR)",
        "Cost Basis (INR)",
        "Realized P&L (INR)",
        "Unrealized P&L (INR)",
        "Total P&L (INR)",
        "Completeness",
    ]
    perf_rows = [
        [
            r["snapshot_date"],
            _to_excel_decimal(r["market_value_inr"]),
            Decimal(r["cost_basis_inr"]),
            Decimal(r["realized_pnl_inr"]),
            _to_excel_decimal(r["unrealized_pnl_inr"]),
            _to_excel_decimal(r["total_pnl_inr"]),
            r["valuation_completeness"],
        ]
        for r in bundle["performance"]["rows"]
    ]
    _style_sheet(ws_perf, perf_headers, perf_rows, money_cols={2, 3, 4, 5, 6})

    out = io.BytesIO()
    wb.save(out)
    today_str = timezone.localdate().isoformat()
    return f"investtrack_report_{today_str}.xlsx", out.getvalue()
