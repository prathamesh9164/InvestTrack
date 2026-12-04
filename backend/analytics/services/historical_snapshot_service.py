from datetime import date, datetime
from decimal import Decimal
from django.db import transaction as db_transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from portfolio.models import HoldingSnapshot, PortfolioSnapshot
from portfolio.services.currency_converter import get_latest_usd_inr_rate
from portfolio.services.holding_calculator import quantize_money
from portfolio.services.pnl_calculator import evaluate_holding_valuation
from portfolio.services.portfolio_engine import (
    _compute_all_ledger_positions,
    _load_latest_prices_map,
)
from transactions.models import Transaction


@db_transaction.atomic
def generate_daily_snapshot(
    snapshot_date: date | None = None,
) -> tuple[PortfolioSnapshot, bool]:
    """
    Idempotently generate a daily PortfolioSnapshot and its HoldingSnapshot rows.
    - Returns (snapshot, created).
    - Never overwrites or duplicates an existing snapshot for the same date.
    - Rejects snapshot creation if held assets exist and ALL lack valuations.
    """
    target_date = snapshot_date or timezone.localdate()

    existing = PortfolioSnapshot.objects.filter(snapshot_date=target_date).first()
    if existing is not None:
        return existing, False

    all_positions = _compute_all_ledger_positions()
    held_positions = [pos for pos in all_positions if pos.quantity > Decimal("0")]
    prices_map = _load_latest_prices_map([pos.asset.id for pos in held_positions])
    usd_inr_rate, _ = get_latest_usd_inr_rate()

    total_invested_inr = Decimal("0")
    total_market_value_inr = Decimal("0")
    total_unrealized_pnl_inr = Decimal("0")
    total_realized_pnl_inr = sum(
        (pos.realized_pnl_inr for pos in all_positions),
        Decimal("0"),
    )

    missing_price_count = 0
    missing_fx_count = 0
    holding_rows: list[HoldingSnapshot] = []

    for pos in held_positions:
        latest_price = prices_map.get(pos.asset.id)
        evaluated = evaluate_holding_valuation(
            pos,
            latest_price,
            usd_inr_rate,
            None,
        )
        raw = evaluated["_raw"]
        total_invested_inr += raw["remaining_cost_basis_inr"]
        val_status = evaluated["valuation_status"]

        if val_status == "AVAILABLE":
            total_market_value_inr += raw["market_value_inr"]
            total_unrealized_pnl_inr += raw["unrealized_pnl_inr"]
        elif val_status == "MISSING_PRICE":
            missing_price_count += 1
        elif val_status == "MISSING_FX_RATE":
            missing_fx_count += 1

        fx_used = (
            Decimal("1.000000")
            if pos.asset.currency == "INR"
            else usd_inr_rate
        )
        mv_orig = (
            Decimal(evaluated["current_market_value"])
            if evaluated["current_market_value"] is not None
            else None
        )
        unreal_orig = (
            Decimal(evaluated["unrealized_pnl"])
            if evaluated["unrealized_pnl"] is not None
            else None
        )

        holding_rows.append(
            HoldingSnapshot(
                asset=pos.asset,
                quantity=pos.quantity,
                average_cost=pos.weighted_average_cost,
                market_price=latest_price.price if latest_price is not None else None,
                market_value=mv_orig,
                market_value_inr=(
                    quantize_money(raw["market_value_inr"])
                    if raw["market_value_inr"] is not None
                    else None
                ),
                cost_basis=pos.remaining_cost_basis,
                cost_basis_inr=quantize_money(pos.remaining_cost_basis_inr),
                realized_pnl=pos.realized_pnl,
                realized_pnl_inr=quantize_money(pos.realized_pnl_inr),
                unrealized_pnl=unreal_orig,
                unrealized_pnl_inr=(
                    quantize_money(raw["unrealized_pnl_inr"])
                    if raw["unrealized_pnl_inr"] is not None
                    else None
                ),
                currency=pos.asset.currency,
                exchange_rate_to_inr=fx_used if val_status == "AVAILABLE" else None,
                source_price_date=latest_price.price_date if latest_price else None,
                valuation_status=val_status,
                is_stale_price=bool(evaluated.get("is_stale_price", False)),
            )
        )

    held_count = len(held_positions)
    unavailable_count = missing_price_count + missing_fx_count

    if held_count == 0:
        completeness = "EMPTY"
    elif unavailable_count == 0:
        completeness = "COMPLETE"
    elif unavailable_count < held_count:
        completeness = "PARTIAL"
    else:
        raise ValidationError(
            {
                "detail": (
                    "Cannot generate snapshot: market prices or USD/INR exchange rates "
                    "are unavailable for all held assets."
                )
            }
        )

    # Calculate net external cash flow on snapshot_date in INR
    day_txs = Transaction.objects.filter(
        is_deleted=False,
        transaction_date=target_date,
    )
    external_cash_flow = Decimal("0.00")
    for tx in day_txs:
        if tx.transaction_type == Transaction.TransactionType.BUY:
            external_cash_flow += tx.net_value * tx.exchange_rate_to_inr
        else:
            external_cash_flow -= tx.net_value * tx.exchange_rate_to_inr

    total_pnl_inr = total_realized_pnl_inr + total_unrealized_pnl_inr

    snapshot = PortfolioSnapshot.objects.create(
        snapshot_date=target_date,
        valuation_timestamp=timezone.now(),
        total_market_value_inr=quantize_money(total_market_value_inr),
        total_cost_basis_inr=quantize_money(total_invested_inr),
        realized_pnl_inr=quantize_money(total_realized_pnl_inr),
        unrealized_pnl_inr=quantize_money(total_unrealized_pnl_inr),
        total_pnl_inr=quantize_money(total_pnl_inr),
        external_cash_flow_inr=quantize_money(external_cash_flow),
        held_assets_count=held_count,
        valuation_completeness=completeness,
        missing_price_count=missing_price_count,
        missing_fx_count=missing_fx_count,
    )

    for row in holding_rows:
        row.portfolio_snapshot = snapshot
    if holding_rows:
        HoldingSnapshot.objects.bulk_create(holding_rows)

    return snapshot, True
