from decimal import Decimal
from django.utils import timezone
from fpdf import FPDF

from .report_data_service import (
    ReportFilters,
    build_holdings_report,
    build_mutual_funds_report,
    build_performance_report,
    build_portfolio_summary_report,
    build_realized_pnl_report,
    build_sips_report,
    build_transactions_report,
)


def _safe_text(val: object) -> str:
    text = str(val if val is not None else "Unavailable")
    return text.encode("latin-1", errors="replace").decode("latin-1")


class _InvestTrackPDF(FPDF):
    def __init__(self, report_title: str, period_label: str, generated_at: str):
        super().__init__(orientation="L", unit="mm", format="A4")
        self.report_title = report_title
        self.period_label = period_label
        self.generated_at = generated_at
        self.alias_nb_pages()

    def header(self):
        self.set_font("Helvetica", "B", 13)
        self.cell(0, 7, _safe_text(f"InvestTrack - {self.report_title}"), ln=True)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(100, 116, 139)
        self.cell(
            0,
            5,
            _safe_text(
                f"Generated: {self.generated_at[:19]} IST  |  Period: {self.period_label}  |  Base Currency: INR"
            ),
            ln=True,
        )
        self.set_text_color(0, 0, 0)
        self.ln(2)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(0, 8, f"Page {self.page_no()} of {{nb}}", align="R")


def _render_table(pdf: _InvestTrackPDF, headers: list[str], rows: list[list[str]], col_widths: list[int]):
    pdf.set_font("Helvetica", "B", 8)
    pdf.set_fill_color(15, 23, 42)
    pdf.set_text_color(255, 255, 255)
    for h, w in zip(headers, col_widths):
        pdf.cell(w, 7, _safe_text(h), border=1, fill=True)
    pdf.ln()

    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(15, 23, 42)
    if not rows:
        pdf.cell(sum(col_widths), 8, "No records available for the selected filters.", border=1, align="C")
        pdf.ln()
        return

    for idx, row in enumerate(rows):
        if idx % 2 == 1:
            pdf.set_fill_color(248, 250, 252)
            fill = True
        else:
            fill = False
        for cell_val, w in zip(row, col_widths):
            pdf.cell(w, 6, _safe_text(cell_val)[:32], border=1, fill=fill)
        pdf.ln()


def export_report_pdf(report_type: str, filters: ReportFilters) -> tuple[str, bytes]:
    """Generate a printable landscape A4 PDF financial report."""
    today_str = timezone.localdate().isoformat()

    if report_type == "holdings":
        data = build_holdings_report(filters)
        pdf = _InvestTrackPDF("Holdings Report", data["reporting_period"], data["generated_at"])
        pdf.add_page()
        headers = ["Symbol", "Name", "Cat", "Mkt", "Ccy", "Qty", "Avg Cost", "Price", "Cost Basis", "Mkt Value", "Unreal P&L", "Ret %"]
        widths = [20, 42, 20, 14, 12, 22, 24, 24, 26, 26, 26, 18]
        rows = [
            [
                r["symbol"],
                r["asset_name"],
                r["asset_category"],
                r["market"],
                r["currency"],
                r["quantity"],
                r["weighted_average_cost"],
                r["latest_market_price"] or "Missing",
                r["remaining_cost_basis"],
                r["current_market_value"] or "Unavail",
                r["unrealized_pnl"] or "Unavail",
                r["return_percentage"] or "-",
            ]
            for r in data["rows"]
        ]
        _render_table(pdf, headers, rows, widths)
        return f"investtrack_holdings_{today_str}.pdf", bytes(pdf.output())

    if report_type == "transactions":
        data = build_transactions_report(filters)
        pdf = _InvestTrackPDF("Transaction History Report", data["reporting_period"], data["generated_at"])
        pdf.add_page()
        headers = ["Date", "Symbol", "Type", "Qty", "Price", "Charges", "Net Amt", "Ccy", "INR Eq", "Source"]
        widths = [24, 26, 16, 26, 26, 24, 30, 14, 32, 22]
        rows = [
            [
                r["transaction_date"],
                r["symbol"],
                r["transaction_type"],
                r["quantity"],
                r["unit_price"],
                str(
                    Decimal(r["brokerage"]) + Decimal(r["taxes"]) + Decimal(r["other_charges"])
                ),
                r["net_amount"],
                r["currency"],
                r["inr_equivalent"],
                r["source"],
            ]
            for r in data["rows"]
        ]
        _render_table(pdf, headers, rows, widths)
        return f"investtrack_transactions_{today_str}.pdf", bytes(pdf.output())

    if report_type == "realized_pnl":
        data = build_realized_pnl_report(filters)
        pdf = _InvestTrackPDF("Realized P&L Report", data["reporting_period"], data["generated_at"])
        pdf.add_page()
        headers = ["Sale Date", "Symbol", "Mkt", "Qty Sold", "Proceeds", "Cost Basis", "Charges", "Realized P&L", "Ccy", "INR Eq"]
        widths = [24, 26, 16, 26, 30, 30, 24, 30, 14, 32]
        rows = [
            [
                r["sale_date"],
                r["symbol"],
                r["market"],
                r["quantity_sold"],
                r["sale_proceeds"],
                r["allocated_cost_basis"],
                r["transaction_charges"],
                r["realized_pnl"],
                r["currency"],
                r["inr_equivalent"],
            ]
            for r in data["rows"]
        ]
        _render_table(pdf, headers, rows, widths)
        return f"investtrack_realized_pnl_{today_str}.pdf", bytes(pdf.output())

    if report_type == "mutual_funds":
        data = build_mutual_funds_report(filters)
        pdf = _InvestTrackPDF("Mutual Fund Report", data["reporting_period"], data["generated_at"])
        pdf.add_page()
        headers = ["Scheme", "AMC", "Plan", "Units", "Avg NAV", "Latest NAV", "Invested", "Value", "Unreal P&L"]
        widths = [56, 38, 22, 24, 24, 24, 28, 28, 28]
        rows = [
            [
                r["scheme_name"],
                r["amc"],
                f"{r['plan_type']}/{r['option_type']}",
                r["units_held"],
                r["average_cost"],
                r["latest_nav"] or "Missing",
                r["invested_amount"],
                r["current_value"] or "Unavail",
                r["unrealized_pnl"] or "Unavail",
            ]
            for r in data["rows"]
        ]
        _render_table(pdf, headers, rows, widths)
        return f"investtrack_mutual_funds_{today_str}.pdf", bytes(pdf.output())

    if report_type == "sips":
        data = build_sips_report(filters)
        pdf = _InvestTrackPDF("SIP Summary Report", data["reporting_period"], data["generated_at"])
        pdf.add_page()
        headers = ["Scheme", "Amount", "Start Date", "Day", "Executed", "Total Invested", "Pending", "Skipped", "Failed", "Status"]
        widths = [58, 26, 24, 14, 22, 30, 20, 20, 20, 24]
        rows = [
            [
                r["scheme_name"],
                f"{r['monthly_amount']} {r['currency']}",
                r["start_date"],
                str(r["installment_day"]),
                str(r["executed_installments"]),
                r["total_invested"],
                str(r["pending_installments"]),
                str(r["skipped_installments"]),
                str(r["failed_installments"]),
                r["status"],
            ]
            for r in data["rows"]
        ]
        _render_table(pdf, headers, rows, widths)
        return f"investtrack_sips_{today_str}.pdf", bytes(pdf.output())

    if report_type == "performance":
        data = build_performance_report(filters)
        pdf = _InvestTrackPDF("Historical Performance Report", data["reporting_period"], data["generated_at"])
        pdf.add_page()
        headers = ["Date", "Market Value (INR)", "Cost Basis (INR)", "Realized P&L", "Unrealized P&L", "Total P&L", "Completeness"]
        widths = [30, 42, 42, 38, 38, 38, 32]
        rows = [
            [
                r["snapshot_date"],
                r["market_value_inr"] or "Unavailable",
                r["cost_basis_inr"],
                r["realized_pnl_inr"],
                r["unrealized_pnl_inr"] or "Unavailable",
                r["total_pnl_inr"] or "Unavailable",
                r["valuation_completeness"],
            ]
            for r in data["rows"]
        ]
        _render_table(pdf, headers, rows, widths)
        return f"investtrack_performance_{today_str}.pdf", bytes(pdf.output())

    # Default: portfolio_summary
    data = build_portfolio_summary_report(filters)
    s = data["summary"]
    pdf = _InvestTrackPDF("Portfolio Summary Report", data["reporting_period"], data["generated_at"])
    pdf.add_page()
    summary_rows = [
        ["Total Invested Capital (INR)", f"INR {s['total_invested_capital_inr']}"],
        ["Current Market Value (INR)", f"INR {s['current_market_value_inr']}" if s["current_market_value_inr"] else "Unavailable"],
        ["Realized P&L (INR)", f"INR {s['realized_pnl_inr']}"],
        ["Unrealized P&L (INR)", f"INR {s['unrealized_pnl_inr']}" if s["unrealized_pnl_inr"] else "Unavailable"],
        ["Total P&L (INR)", f"INR {s['total_pnl_inr']}" if s["total_pnl_inr"] else "Unavailable"],
        ["Absolute Return (%)", f"{s['overall_return_percentage']}%" if s["overall_return_percentage"] else "Unavailable"],
        ["Portfolio XIRR (%)", f"{s['xirr_percentage']}%" if s["xirr_percentage"] else "Unavailable"],
        ["Valuation Completeness", s["valuation_completeness"]],
    ]
    _render_table(pdf, ["Portfolio Metric", "Value"], summary_rows, [90, 90])
    return f"investtrack_portfolio_summary_{today_str}.pdf", bytes(pdf.output())
