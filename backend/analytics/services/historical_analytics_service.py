from decimal import Decimal
from typing import Any

from django.utils import timezone

from portfolio.models import Dividend, PortfolioSnapshot
from portfolio.services.currency_converter import get_latest_usd_inr_rate
from portfolio.services.portfolio_engine import get_portfolio_summary
from transactions.models import Transaction
from .historical_performance_service import get_asset_performance_list
from .xirr_calculator import CashFlow, calculate_xirr


def compute_portfolio_xirr(current_market_value_inr: Decimal | None) -> dict[str, Any]:
    """Compute overall portfolio XIRR in INR across all transactions, dividends, and current value."""
    txs = Transaction.objects.filter(is_deleted=False).order_by("transaction_date")
    cash_flows: list[CashFlow] = []

    for tx in txs:
        amt_inr = tx.net_value * tx.exchange_rate_to_inr
        if tx.transaction_type == Transaction.TransactionType.BUY:
            cash_flows.append(CashFlow(tx.transaction_date, -amt_inr))
        else:
            cash_flows.append(CashFlow(tx.transaction_date, amt_inr))

    usd_inr, _ = get_latest_usd_inr_rate()
    for div in Dividend.objects.all():
        fx = Decimal("1") if div.currency == "INR" else (usd_inr or Decimal("0"))
        if fx > Decimal("0"):
            cash_flows.append(CashFlow(div.payment_date or div.ex_date, div.total_received * fx))

    if current_market_value_inr is not None and current_market_value_inr > Decimal("0"):
        cash_flows.append(CashFlow(timezone.localdate(), current_market_value_inr))

    res = calculate_xirr(cash_flows)
    return {
        "xirr_percentage": str(res.percentage) if res.percentage is not None else None,
        "xirr_status": res.status,
        "xirr_reason": res.reason,
    }


def get_analytics_overview() -> dict[str, Any]:
    """Return summary cards + portfolio XIRR + snapshot coverage metadata."""
    summary = get_portfolio_summary()
    mv_inr = (
        Decimal(summary["current_market_value_inr"])
        if summary["current_market_value_inr"] is not None
        else None
    )
    xirr_info = compute_portfolio_xirr(mv_inr)
    latest_snap = PortfolioSnapshot.objects.order_by("-snapshot_date").first()

    return {
        **summary,
        **xirr_info,
        "snapshot_count": PortfolioSnapshot.objects.count(),
        "latest_snapshot_date": latest_snap.snapshot_date.isoformat() if latest_snap else None,
    }


def get_returns_summary() -> dict[str, Any]:
    """Return overall portfolio return metrics + per-asset XIRR breakdown."""
    overview = get_analytics_overview()
    assets = get_asset_performance_list()
    return {
        "portfolio": {
            "total_invested_capital_inr": overview["total_invested_capital_inr"],
            "current_market_value_inr": overview["current_market_value_inr"],
            "realized_pnl_inr": overview["realized_pnl_inr"],
            "unrealized_pnl_inr": overview["unrealized_pnl_inr"],
            "total_pnl_inr": overview["total_pnl_inr"],
            "absolute_return_percentage": overview["overall_return_percentage"],
            "xirr_percentage": overview["xirr_percentage"],
            "xirr_status": overview["xirr_status"],
            "xirr_reason": overview["xirr_reason"],
        },
        "assets": assets,
    }
