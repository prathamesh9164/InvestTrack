from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
from uuid import UUID

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from assets.models import Asset
from portfolio.models import Dividend, HoldingSnapshot, PortfolioSnapshot
from portfolio.services.currency_converter import get_latest_usd_inr_rate
from portfolio.services.holding_calculator import quantize_money
from portfolio.services.portfolio_engine import get_holding_detail
from transactions.models import Transaction
from .xirr_calculator import CashFlow, calculate_xirr


PERIOD_DAYS = {
    "1W": 7,
    "1M": 30,
    "3M": 90,
    "6M": 180,
    "1Y": 365,
    "3Y": 365 * 3,
    "5Y": 365 * 5,
}


def resolve_date_range(
    period: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> tuple[date | None, date | None]:
    if start_date or end_date:
        parsed_start = None
        parsed_end = None
        try:
            if start_date:
                parsed_start = datetime.strptime(start_date, "%Y-%m-%d").date()
            if end_date:
                parsed_end = datetime.strptime(end_date, "%Y-%m-%d").date()
        except ValueError as exc:
            raise ValidationError({"date": "Dates must be in YYYY-MM-DD format."}) from exc
        if parsed_start and parsed_end and parsed_start > parsed_end:
            raise ValidationError({"start_date": "start_date cannot be after end_date."})
        return parsed_start, parsed_end

    if not period or period.upper() == "ALL":
        return None, None

    key = period.upper()
    if key not in PERIOD_DAYS:
        raise ValidationError(
            {"period": f"Invalid period '{period}'. Supported: 1W, 1M, 3M, 6M, 1Y, 3Y, 5Y, ALL."}
        )
    today = timezone.localdate()
    return today - timedelta(days=PERIOD_DAYS[key]), today


def _build_asset_xirr(asset: Asset, terminal_value_inr: Decimal | None, as_of: date) -> dict[str, Any]:
    txs = Transaction.objects.filter(asset=asset, is_deleted=False).order_by("transaction_date")
    cash_flows: list[CashFlow] = []
    for tx in txs:
        amt_inr = tx.net_value * tx.exchange_rate_to_inr
        if tx.transaction_type == Transaction.TransactionType.BUY:
            cash_flows.append(CashFlow(tx.transaction_date, -amt_inr))
        else:
            cash_flows.append(CashFlow(tx.transaction_date, amt_inr))

    dividends = Dividend.objects.filter(asset=asset)
    usd_inr, _ = get_latest_usd_inr_rate()
    for div in dividends:
        fx = Decimal("1") if div.currency == "INR" else (usd_inr or Decimal("0"))
        if fx > Decimal("0"):
            cash_flows.append(CashFlow(div.payment_date or div.ex_date, div.total_received * fx))

    if terminal_value_inr is not None and terminal_value_inr > Decimal("0"):
        cash_flows.append(CashFlow(as_of, terminal_value_inr))

    res = calculate_xirr(cash_flows)
    return {
        "xirr_percentage": str(res.percentage) if res.percentage is not None else None,
        "xirr_status": res.status,
        "xirr_reason": res.reason,
    }


def get_portfolio_performance(
    *,
    period: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    market: str | None = None,
    asset_category: str | None = None,
    asset_id: str | None = None,
) -> dict[str, Any]:
    """Return historical daily performance series filtered by date range, market, category, or asset."""
    start, end = resolve_date_range(period, start_date, end_date)
    snapshots_qs = PortfolioSnapshot.objects.order_by("snapshot_date")
    if start:
        snapshots_qs = snapshots_qs.filter(snapshot_date__gte=start)
    if end:
        snapshots_qs = snapshots_qs.filter(snapshot_date__lte=end)

    has_subfilter = bool(market or asset_category or asset_id)

    if not has_subfilter:
        series = [
            {
                "snapshot_date": s.snapshot_date.isoformat(),
                "market_value_inr": str(s.total_market_value_inr)
                if s.total_market_value_inr is not None
                else None,
                "cost_basis_inr": str(s.total_cost_basis_inr),
                "realized_pnl_inr": str(s.realized_pnl_inr),
                "unrealized_pnl_inr": str(s.unrealized_pnl_inr)
                if s.unrealized_pnl_inr is not None
                else None,
                "total_pnl_inr": str(s.total_pnl_inr) if s.total_pnl_inr is not None else None,
                "external_cash_flow_inr": str(s.external_cash_flow_inr),
                "valuation_completeness": s.valuation_completeness,
            }
            for s in snapshots_qs
        ]
        return {"series": series, "count": len(series)}

    holdings_qs = HoldingSnapshot.objects.filter(
        portfolio_snapshot__in=snapshots_qs
    ).select_related("portfolio_snapshot", "asset")
    if market:
        holdings_qs = holdings_qs.filter(asset__market=market.upper())
    if asset_category:
        holdings_qs = holdings_qs.filter(asset__asset_type=asset_category.upper())
    if asset_id:
        holdings_qs = holdings_qs.filter(asset_id=asset_id)

    grouped: dict[date, dict[str, Any]] = {}
    for hs in holdings_qs:
        d = hs.portfolio_snapshot.snapshot_date
        if d not in grouped:
            grouped[d] = {
                "mv": Decimal("0"),
                "cost": Decimal("0"),
                "realized": Decimal("0"),
                "unrealized": Decimal("0"),
                "has_mv": False,
                "incomplete": False,
            }
        bucket = grouped[d]
        bucket["cost"] += hs.cost_basis_inr
        bucket["realized"] += hs.realized_pnl_inr
        if hs.market_value_inr is not None and hs.unrealized_pnl_inr is not None:
            bucket["mv"] += hs.market_value_inr
            bucket["unrealized"] += hs.unrealized_pnl_inr
            bucket["has_mv"] = True
        else:
            bucket["incomplete"] = True

    series = []
    for d in sorted(grouped.keys()):
        b = grouped[d]
        mv_val = quantize_money(b["mv"]) if b["has_mv"] else None
        un_val = quantize_money(b["unrealized"]) if b["has_mv"] else None
        tot_val = quantize_money(b["realized"] + b["unrealized"]) if b["has_mv"] else None
        series.append(
            {
                "snapshot_date": d.isoformat(),
                "market_value_inr": str(mv_val) if mv_val is not None else None,
                "cost_basis_inr": str(quantize_money(b["cost"])),
                "realized_pnl_inr": str(quantize_money(b["realized"])),
                "unrealized_pnl_inr": str(un_val) if un_val is not None else None,
                "total_pnl_inr": str(tot_val) if tot_val is not None else None,
                "valuation_completeness": "PARTIAL" if b["incomplete"] and b["has_mv"] else (
                    "COMPLETE" if b["has_mv"] else "UNAVAILABLE"
                ),
            }
        )

    return {"series": series, "count": len(series)}


def get_allocation_history(
    *,
    period: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    start, end = resolve_date_range(period, start_date, end_date)
    snapshots_qs = PortfolioSnapshot.objects.order_by("snapshot_date")
    if start:
        snapshots_qs = snapshots_qs.filter(snapshot_date__gte=start)
    if end:
        snapshots_qs = snapshots_qs.filter(snapshot_date__lte=end)

    holdings = (
        HoldingSnapshot.objects.filter(portfolio_snapshot__in=snapshots_qs)
        .select_related("portfolio_snapshot", "asset")
        .order_by("portfolio_snapshot__snapshot_date")
    )

    by_date: dict[date, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    for hs in holdings:
        if hs.market_value_inr is None:
            continue
        d = hs.portfolio_snapshot.snapshot_date
        by_date[d][hs.asset.market] += hs.market_value_inr
        by_date[d][f"CAT_{hs.asset.asset_type}"] += hs.market_value_inr

    series = []
    for d in sorted(by_date.keys()):
        b = by_date[d]
        series.append(
            {
                "snapshot_date": d.isoformat(),
                "india_inr": str(quantize_money(b["INDIA"])),
                "us_inr": str(quantize_money(b["US"])),
                "stock_inr": str(quantize_money(b["CAT_STOCK"])),
                "mutual_fund_inr": str(quantize_money(b["CAT_MUTUAL_FUND"])),
                "etf_inr": str(quantize_money(b["CAT_ETF"])),
            }
        )
    return {"series": series}


def get_asset_performance_list() -> list[dict[str, Any]]:
    """Return current performance + XIRR summary for all assets with transactions."""
    asset_ids = list(
        Transaction.objects.filter(is_deleted=False)
        .values_list("asset_id", flat=True)
        .distinct()
    )
    today = timezone.localdate()
    results: list[dict[str, Any]] = []
    for aid in asset_ids:
        detail = get_holding_detail(aid)
        h = detail["holding"]
        asset = Asset.objects.get(pk=aid)
        mv_inr = (
            Decimal(h["inr_valuation"]["market_value_inr"])
            if h["inr_valuation"]["market_value_inr"] is not None
            else None
        )
        xirr_info = _build_asset_xirr(asset, mv_inr, today)
        results.append(
            {
                "asset_id": h["asset_id"],
                "symbol": h["symbol"],
                "asset_name": h["asset_name"],
                "asset_category": h["asset_category"],
                "market": h["market"],
                "currency": h["currency"],
                "quantity": h["quantity"],
                "cost_basis_inr": h["remaining_cost_basis_inr"],
                "market_value_inr": h["inr_valuation"]["market_value_inr"],
                "realized_pnl_inr": h["realized_pnl_inr"],
                "unrealized_pnl_inr": h["inr_valuation"]["unrealized_pnl_inr"],
                "return_percentage": h["return_percentage"],
                **xirr_info,
            }
        )
    return results


def get_asset_performance_detail(
    asset_id: UUID,
    *,
    period: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    asset = get_object_or_404(Asset, pk=asset_id)
    detail = get_holding_detail(asset.id)
    h = detail["holding"]
    start, end = resolve_date_range(period, start_date, end_date)

    snaps_qs = (
        HoldingSnapshot.objects.filter(asset=asset)
        .select_related("portfolio_snapshot")
        .order_by("portfolio_snapshot__snapshot_date")
    )
    if start:
        snaps_qs = snaps_qs.filter(portfolio_snapshot__snapshot_date__gte=start)
    if end:
        snaps_qs = snaps_qs.filter(portfolio_snapshot__snapshot_date__lte=end)

    history = [
        {
            "snapshot_date": hs.portfolio_snapshot.snapshot_date.isoformat(),
            "quantity": str(hs.quantity),
            "average_cost": str(hs.average_cost),
            "market_price": str(hs.market_price) if hs.market_price is not None else None,
            "market_value_inr": str(hs.market_value_inr) if hs.market_value_inr is not None else None,
            "cost_basis_inr": str(hs.cost_basis_inr),
            "unrealized_pnl_inr": str(hs.unrealized_pnl_inr)
            if hs.unrealized_pnl_inr is not None
            else None,
            "valuation_status": hs.valuation_status,
        }
        for hs in snaps_qs
    ]

    mv_inr = (
        Decimal(h["inr_valuation"]["market_value_inr"])
        if h["inr_valuation"]["market_value_inr"] is not None
        else None
    )
    xirr_info = _build_asset_xirr(asset, mv_inr, timezone.localdate())

    return {
        "holding": h,
        **xirr_info,
        "history": history,
    }
