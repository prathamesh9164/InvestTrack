import csv
import io
import re
from decimal import Decimal
from typing import Any
from django.utils import timezone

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


_NUMERIC_RE = re.compile(r"^-?\d+(?:\.\d+)?$")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_spreadsheet_cell(value: Any) -> Any:
    """
    Neutralize spreadsheet formula injection on untrusted text cells
    while preserving legitimate numeric values (int, float, Decimal, or numeric strings).
    """
    if value is None or isinstance(value, (bool, int, float, Decimal)):
        return value
    text = str(value)
    if text and text[0] in _FORMULA_PREFIXES and not _NUMERIC_RE.match(text):
        return "'" + text
    return value


def _write_sanitized_row(writer, row_values: list[Any]) -> None:
    writer.writerow([sanitize_spreadsheet_cell(v) for v in row_values])


def export_report_csv(report_type: str, filters: ReportFilters) -> tuple[str, str]:
    """
    Generate an Excel-compatible UTF-8 BOM CSV export for the requested report_type.
    Returns (filename, csv_string).
    """
    buf = io.StringIO()
    buf.write("\ufeff")  # UTF-8 BOM for Excel compatibility
    writer = csv.writer(buf)
    today_str = timezone.localdate().isoformat()

    if report_type == "transactions":
        data = build_transactions_report(filters)
        headers = [
            "transaction_date",
            "asset_name",
            "symbol",
            "asset_category",
            "market",
            "transaction_type",
            "quantity",
            "unit_price",
            "gross_amount",
            "brokerage",
            "taxes",
            "other_charges",
            "net_amount",
            "currency",
            "exchange_rate_to_inr",
            "inr_equivalent",
            "source",
            "notes",
        ]
        writer.writerow(headers)
        for row in data["rows"]:
            _write_sanitized_row(writer, [row.get(h, "") for h in headers])
        return f"investtrack_transactions_{today_str}.csv", buf.getvalue()

    if report_type == "holdings":
        data = build_holdings_report(filters)
        headers = [
            "asset_name",
            "symbol",
            "asset_category",
            "market",
            "exchange",
            "currency",
            "quantity",
            "weighted_average_cost",
            "latest_market_price",
            "market_price_date",
            "remaining_cost_basis",
            "current_market_value",
            "unrealized_pnl",
            "return_percentage",
            "valuation_status",
        ]
        writer.writerow(headers)
        for row in data["rows"]:
            _write_sanitized_row(
                writer, [row.get(h) if row.get(h) is not None else "Unavailable" for h in headers]
            )
        return f"investtrack_holdings_{today_str}.csv", buf.getvalue()

    if report_type == "realized_pnl":
        data = build_realized_pnl_report(filters)
        headers = [
            "sale_date",
            "asset_name",
            "symbol",
            "market",
            "quantity_sold",
            "sale_proceeds",
            "allocated_cost_basis",
            "transaction_charges",
            "realized_pnl",
            "currency",
            "inr_equivalent",
        ]
        writer.writerow(headers)
        for row in data["rows"]:
            _write_sanitized_row(writer, [row.get(h, "") for h in headers])
        return f"investtrack_realized_pnl_{today_str}.csv", buf.getvalue()

    if report_type == "mutual_funds":
        data = build_mutual_funds_report(filters)
        headers = [
            "scheme_name",
            "scheme_code",
            "amc",
            "category",
            "plan_type",
            "option_type",
            "units_held",
            "average_cost",
            "latest_nav",
            "nav_date",
            "invested_amount",
            "current_value",
            "unrealized_pnl",
            "active_sips_count",
        ]
        writer.writerow(headers)
        for row in data["rows"]:
            _write_sanitized_row(
                writer, [row.get(h) if row.get(h) is not None else "" for h in headers]
            )
        return f"investtrack_mutual_funds_{today_str}.csv", buf.getvalue()

    if report_type == "sips":
        data = build_sips_report(filters)
        headers = [
            "scheme_name",
            "scheme_code",
            "sip_name",
            "monthly_amount",
            "currency",
            "start_date",
            "end_date",
            "installment_day",
            "executed_installments",
            "total_invested",
            "pending_installments",
            "skipped_installments",
            "failed_installments",
            "status",
        ]
        writer.writerow(headers)
        for row in data["rows"]:
            _write_sanitized_row(
                writer, [row.get(h) if row.get(h) is not None else "" for h in headers]
            )
        return f"investtrack_sips_{today_str}.csv", buf.getvalue()

    if report_type == "performance":
        data = build_performance_report(filters)
        headers = [
            "snapshot_date",
            "market_value_inr",
            "cost_basis_inr",
            "realized_pnl_inr",
            "unrealized_pnl_inr",
            "total_pnl_inr",
            "valuation_completeness",
        ]
        writer.writerow(headers)
        for row in data["rows"]:
            _write_sanitized_row(
                writer, [row.get(h) if row.get(h) is not None else "" for h in headers]
            )
        return f"investtrack_performance_{today_str}.csv", buf.getvalue()

    # portfolio_summary
    data = build_portfolio_summary_report(filters)
    s = data["summary"]
    writer.writerow(["Metric", "Value"])
    writer.writerow(["Generated At", data["generated_at"]])
    writer.writerow(["Reporting Period", data["reporting_period"]])
    writer.writerow(["Total Invested Capital (INR)", s["total_invested_capital_inr"]])
    writer.writerow(["Current Market Value (INR)", s["current_market_value_inr"] or "Unavailable"])
    writer.writerow(["Realized P&L (INR)", s["realized_pnl_inr"]])
    writer.writerow(["Unrealized P&L (INR)", s["unrealized_pnl_inr"] or "Unavailable"])
    writer.writerow(["Total P&L (INR)", s["total_pnl_inr"] or "Unavailable"])
    writer.writerow(["Absolute Return (%)", s["overall_return_percentage"] or "Unavailable"])
    writer.writerow(["XIRR (%)", s["xirr_percentage"] or "Unavailable"])
    return f"investtrack_portfolio_summary_{today_str}.csv", buf.getvalue()
