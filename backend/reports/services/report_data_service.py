from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from django.db.models import Q
from django.utils import timezone

from analytics.services.historical_analytics_service import get_analytics_overview
from analytics.services.historical_performance_service import (
    get_portfolio_performance,
    resolve_date_range,
)
from assets.models import Asset
from mutual_funds.models import MutualFundScheme
from mutual_funds.services import build_scheme_with_portfolio_metrics
from portfolio.services.holding_calculator import quantize_money, quantize_price, quantize_qty
from portfolio.services.portfolio_engine import (
    get_portfolio_allocation,
    get_portfolio_holdings,
)
from sip.models import SIPInstallment, SIPPlan
from sip.serializers import SIPPlanSerializer
from transactions.models import Transaction


@dataclass(frozen=True)
class ReportFilters:
    period: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    market: str | None = None
    asset_category: str | None = None
    asset_id: str | None = None
    transaction_type: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ReportFilters":
        return cls(
            period=data.get("period") or None,
            start_date=data.get("start_date") or None,
            end_date=data.get("end_date") or None,
            market=(data.get("market") or "").strip().upper() or None,
            asset_category=(data.get("asset_category") or "").strip().upper() or None,
            asset_id=data.get("asset_id") or None,
            transaction_type=(data.get("transaction_type") or "").strip().upper() or None,
        )

    def resolved_dates(self) -> tuple[date | None, date | None]:
        return resolve_date_range(self.period, self.start_date, self.end_date)

    def period_label(self) -> str:
        start, end = self.resolved_dates()
        if start or end:
            return f"{start.isoformat() if start else 'Start'} to {end.isoformat() if end else 'Today'}"
        return self.period.upper() if self.period else "ALL"


def build_portfolio_summary_report(filters: ReportFilters) -> dict[str, Any]:
    overview = get_analytics_overview()
    allocation = get_portfolio_allocation()
    return {
        "report_type": "portfolio_summary",
        "generated_at": timezone.localtime(timezone.now()).isoformat(),
        "reporting_period": filters.period_label(),
        "summary": overview,
        "allocation": allocation,
    }


def build_holdings_report(filters: ReportFilters) -> dict[str, Any]:
    holdings = get_portfolio_holdings()
    filtered = []
    for h in holdings:
        if filters.market and h["market"] != filters.market:
            continue
        if filters.asset_category and h["asset_category"] != filters.asset_category:
            continue
        if filters.asset_id and h["asset_id"] != str(filters.asset_id):
            continue
        filtered.append(h)

    return {
        "report_type": "holdings",
        "generated_at": timezone.localtime(timezone.now()).isoformat(),
        "reporting_period": filters.period_label(),
        "count": len(filtered),
        "rows": filtered,
    }


def build_transactions_report(filters: ReportFilters) -> dict[str, Any]:
    start, end = filters.resolved_dates()
    qs = (
        Transaction.objects.filter(is_deleted=False)
        .select_related("asset")
        .order_by("-transaction_date", "-created_at")
    )
    if start:
        qs = qs.filter(transaction_date__gte=start)
    if end:
        qs = qs.filter(transaction_date__lte=end)
    if filters.market:
        qs = qs.filter(asset__market=filters.market)
    if filters.asset_category:
        qs = qs.filter(asset__asset_type=filters.asset_category)
    if filters.asset_id:
        qs = qs.filter(asset_id=filters.asset_id)
    if filters.transaction_type in ("BUY", "SELL"):
        qs = qs.filter(transaction_type=filters.transaction_type)

    rows = []
    for tx in qs:
        net_val = tx.net_value
        inr_eq = quantize_money(net_val * tx.exchange_rate_to_inr)
        rows.append(
            {
                "id": str(tx.id),
                "transaction_date": tx.transaction_date.isoformat(),
                "asset_id": str(tx.asset_id),
                "asset_name": tx.asset.name,
                "symbol": tx.asset.symbol,
                "asset_category": tx.asset.asset_type,
                "market": tx.asset.market,
                "transaction_type": tx.transaction_type,
                "quantity": str(quantize_qty(tx.quantity)),
                "unit_price": str(quantize_price(tx.unit_price)),
                "gross_amount": str(quantize_money(tx.gross_value)),
                "brokerage": str(quantize_money(tx.brokerage)),
                "taxes": str(quantize_money(tx.taxes)),
                "other_charges": str(quantize_money(tx.other_charges)),
                "net_amount": str(quantize_money(net_val)),
                "currency": tx.currency,
                "exchange_rate_to_inr": str(tx.exchange_rate_to_inr),
                "inr_equivalent": str(inr_eq),
                "source": tx.source,
                "notes": tx.notes,
            }
        )

    return {
        "report_type": "transactions",
        "generated_at": timezone.localtime(timezone.now()).isoformat(),
        "reporting_period": filters.period_label(),
        "count": len(rows),
        "rows": rows,
    }


def build_realized_pnl_report(filters: ReportFilters) -> dict[str, Any]:
    """Compute per-SELL realized P&L using chronological Weighted Average Cost (WAC)."""
    start, end = filters.resolved_dates()
    tx_qs = (
        Transaction.objects.filter(is_deleted=False)
        .select_related("asset")
        .order_by("asset_id", "transaction_date", "created_at", "id")
    )
    if filters.market:
        tx_qs = tx_qs.filter(asset__market=filters.market)
    if filters.asset_category:
        tx_qs = tx_qs.filter(asset__asset_type=filters.asset_category)
    if filters.asset_id:
        tx_qs = tx_qs.filter(asset_id=filters.asset_id)

    rows: list[dict[str, Any]] = []
    state_by_asset: dict[str, dict[str, Decimal]] = {}

    for tx in tx_qs:
        aid = str(tx.asset_id)
        if aid not in state_by_asset:
            state_by_asset[aid] = {
                "qty": Decimal("0"),
                "cost_orig": Decimal("0"),
                "cost_inr": Decimal("0"),
            }
        st = state_by_asset[aid]
        charges = tx.brokerage + tx.taxes + tx.other_charges
        gross = tx.quantity * tx.unit_price

        if tx.transaction_type == Transaction.TransactionType.BUY:
            total_cost = gross + charges
            st["qty"] += tx.quantity
            st["cost_orig"] += total_cost
            st["cost_inr"] += total_cost * tx.exchange_rate_to_inr
        else:
            if st["qty"] <= Decimal("0"):
                continue
            avg_orig = st["cost_orig"] / st["qty"]
            avg_inr = st["cost_inr"] / st["qty"]
            alloc_orig = avg_orig * tx.quantity
            alloc_inr = avg_inr * tx.quantity
            proceeds_orig = gross - charges
            proceeds_inr = proceeds_orig * tx.exchange_rate_to_inr
            pnl_orig = proceeds_orig - alloc_orig
            pnl_inr = proceeds_inr - alloc_inr

            st["qty"] -= tx.quantity
            if st["qty"] == Decimal("0"):
                st["cost_orig"] = Decimal("0")
                st["cost_inr"] = Decimal("0")
            else:
                st["cost_orig"] -= alloc_orig
                st["cost_inr"] -= alloc_inr

            in_range = True
            if start and tx.transaction_date < start:
                in_range = False
            if end and tx.transaction_date > end:
                in_range = False

            if in_range:
                rows.append(
                    {
                        "asset_id": aid,
                        "asset_name": tx.asset.name,
                        "symbol": tx.asset.symbol,
                        "market": tx.asset.market,
                        "sale_date": tx.transaction_date.isoformat(),
                        "quantity_sold": str(quantize_qty(tx.quantity)),
                        "sale_proceeds": str(quantize_money(proceeds_orig)),
                        "allocated_cost_basis": str(quantize_money(alloc_orig)),
                        "transaction_charges": str(quantize_money(charges)),
                        "realized_pnl": str(quantize_money(pnl_orig)),
                        "currency": tx.currency,
                        "inr_equivalent": str(quantize_money(pnl_inr)),
                    }
                )

    rows.sort(key=lambda r: r["sale_date"], reverse=True)
    total_realized_inr = sum((Decimal(r["inr_equivalent"]) for r in rows), Decimal("0.00"))
    return {
        "report_type": "realized_pnl",
        "generated_at": timezone.localtime(timezone.now()).isoformat(),
        "reporting_period": filters.period_label(),
        "count": len(rows),
        "total_realized_pnl_inr": str(quantize_money(total_realized_inr)),
        "rows": rows,
    }


def build_mutual_funds_report(filters: ReportFilters) -> dict[str, Any]:
    qs = MutualFundScheme.objects.select_related("asset").order_by("asset__name")
    if filters.asset_id:
        qs = qs.filter(asset_id=filters.asset_id)

    sip_counts: dict[str, int] = {}
    for plan in SIPPlan.objects.filter(status=SIPPlan.Status.ACTIVE):
        aid = str(plan.asset_id)
        sip_counts[aid] = sip_counts.get(aid, 0) + 1

    rows = []
    for scheme in qs:
        data = build_scheme_with_portfolio_metrics(scheme)
        h = data["holding"]
        rows.append(
            {
                "scheme_id": data["id"],
                "asset_id": data["asset_id"],
                "scheme_name": data["scheme_name"],
                "scheme_code": data["scheme_code"],
                "amc": data["fund_house"],
                "category": data["category"],
                "plan_type": data["plan_type"],
                "option_type": data["option_type"],
                "units_held": h["quantity"],
                "average_cost": h["weighted_average_cost"],
                "latest_nav": h["latest_market_price"],
                "nav_date": h["market_price_date"],
                "invested_amount": h["remaining_cost_basis"],
                "current_value": h["current_market_value"],
                "unrealized_pnl": h["unrealized_pnl"],
                "active_sips_count": sip_counts.get(data["asset_id"], 0),
            }
        )

    return {
        "report_type": "mutual_funds",
        "generated_at": timezone.localtime(timezone.now()).isoformat(),
        "reporting_period": filters.period_label(),
        "count": len(rows),
        "rows": rows,
    }


def build_sips_report(filters: ReportFilters) -> dict[str, Any]:
    qs = SIPPlan.objects.select_related("asset__mutual_fund_scheme").prefetch_related("installments")
    if filters.asset_id:
        qs = qs.filter(asset_id=filters.asset_id)

    serialized = SIPPlanSerializer(qs, many=True).data
    rows = [
        {
            "sip_id": item["id"],
            "scheme_name": item["scheme_name"],
            "scheme_code": item["scheme_code"],
            "sip_name": item["name"],
            "monthly_amount": item["monthly_amount"],
            "currency": item["currency"],
            "start_date": item["start_date"],
            "end_date": item["end_date"],
            "installment_day": item["installment_day"],
            "executed_installments": item["executed_count"],
            "total_invested": item["total_invested_amount"],
            "pending_installments": item["scheduled_count"],
            "skipped_installments": item["skipped_count"],
            "failed_installments": item["failed_count"],
            "status": item["status"],
        }
        for item in serialized
    ]
    return {
        "report_type": "sips",
        "generated_at": timezone.localtime(timezone.now()).isoformat(),
        "reporting_period": filters.period_label(),
        "count": len(rows),
        "rows": rows,
    }


def build_performance_report(filters: ReportFilters) -> dict[str, Any]:
    overview = get_analytics_overview()
    perf = get_portfolio_performance(
        period=filters.period,
        start_date=filters.start_date,
        end_date=filters.end_date,
        market=filters.market,
        asset_category=filters.asset_category,
        asset_id=filters.asset_id,
    )
    return {
        "report_type": "performance",
        "generated_at": timezone.localtime(timezone.now()).isoformat(),
        "reporting_period": filters.period_label(),
        "xirr_percentage": overview["xirr_percentage"],
        "xirr_status": overview["xirr_status"],
        "count": perf["count"],
        "rows": perf["series"],
    }


def build_full_report_bundle(filters: ReportFilters) -> dict[str, Any]:
    return {
        "portfolio_summary": build_portfolio_summary_report(filters),
        "holdings": build_holdings_report(filters),
        "transactions": build_transactions_report(filters),
        "realized_pnl": build_realized_pnl_report(filters),
        "mutual_funds": build_mutual_funds_report(filters),
        "sips": build_sips_report(filters),
        "performance": build_performance_report(filters),
    }
