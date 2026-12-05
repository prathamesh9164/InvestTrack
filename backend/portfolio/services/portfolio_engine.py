from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
from uuid import UUID

from django.shortcuts import get_object_or_404

from assets.models import Asset
from market_data.models import MarketPrice
from transactions.models import Transaction
from .currency_converter import get_latest_usd_inr_rate
from .holding_calculator import AssetLedgerResult, calculate_asset_position, quantize_money
from .pnl_calculator import evaluate_holding_valuation


def _load_latest_prices_map(asset_ids: list[UUID]) -> dict[UUID, MarketPrice]:
    """Fetch the latest valid (>0) MarketPrice per asset, preferring MANUAL > MFAPI > CALCULATED_FROM_UNITS."""
    if not asset_ids:
        return {}
    prices = MarketPrice.objects.filter(
        asset_id__in=asset_ids,
        data_status=MarketPrice.DataStatus.VALID,
        price__gt=Decimal("0"),
    ).order_by("asset_id", "-price_date", "-fetched_at")
    priority = {
        "MANUAL": 0,
        "MFAPI": 1,
        "STATEMENT_NAV": 2,
        "CALCULATED_FROM_UNITS": 3,
    }
    latest_map: dict[UUID, MarketPrice] = {}
    for price_obj in prices:
        existing = latest_map.get(price_obj.asset_id)
        if existing is None:
            latest_map[price_obj.asset_id] = price_obj
        elif price_obj.price_date == existing.price_date:
            if priority.get(price_obj.data_source, 4) < priority.get(existing.data_source, 4):
                latest_map[price_obj.asset_id] = price_obj
    return latest_map


def _compute_all_ledger_positions() -> list[AssetLedgerResult]:
    """Load all active transactions in one query and compute WAC per asset."""
    txs = (
        Transaction.objects.filter(is_deleted=False)
        .select_related("asset")
        .order_by("asset_id", "transaction_date", "created_at", "id")
    )
    grouped: dict[UUID, list[Transaction]] = defaultdict(list)
    assets_by_id: dict[UUID, Asset] = {}
    for tx in txs:
        grouped[tx.asset_id].append(tx)
        assets_by_id[tx.asset_id] = tx.asset

    return [
        calculate_asset_position(assets_by_id[aid], asset_txs)
        for aid, asset_txs in grouped.items()
    ]


def _strip_internal(holding: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in holding.items() if k != "_raw"}


def get_portfolio_holdings() -> list[dict[str, Any]]:
    """Return current holdings (quantity > 0) with WAC, prices, and INR valuations."""
    positions = [pos for pos in _compute_all_ledger_positions() if pos.quantity > Decimal("0")]
    asset_ids = [pos.asset.id for pos in positions]
    prices_map = _load_latest_prices_map(asset_ids)
    usd_inr_rate, usd_inr_date = get_latest_usd_inr_rate()

    holdings = [
        _strip_internal(
            evaluate_holding_valuation(
                pos,
                prices_map.get(pos.asset.id),
                usd_inr_rate,
                usd_inr_date,
            )
        )
        for pos in positions
    ]
    holdings.sort(key=lambda h: (h["market"], h["symbol"]))
    return holdings


def get_portfolio_summary() -> dict[str, Any]:
    """
    Generate consolidated portfolio summary in INR.
    Includes realized P&L from fully sold assets while excluding them from current holdings.
    """
    all_positions = _compute_all_ledger_positions()
    held_positions = [pos for pos in all_positions if pos.quantity > Decimal("0")]
    asset_ids = [pos.asset.id for pos in held_positions]
    prices_map = _load_latest_prices_map(asset_ids)
    usd_inr_rate, usd_inr_date = get_latest_usd_inr_rate()

    total_invested_inr = Decimal("0")
    valued_invested_inr = Decimal("0")
    total_market_value_inr = Decimal("0")
    total_unrealized_pnl_inr = Decimal("0")
    total_realized_pnl_inr = sum(
        (pos.realized_pnl_inr for pos in all_positions),
        Decimal("0"),
    )

    missing_price_count = 0
    missing_fx_count = 0

    for pos in held_positions:
        evaluated = evaluate_holding_valuation(
            pos,
            prices_map.get(pos.asset.id),
            usd_inr_rate,
            usd_inr_date,
        )
        raw = evaluated["_raw"]
        total_invested_inr += raw["remaining_cost_basis_inr"]

        if evaluated["valuation_status"] == "AVAILABLE":
            valued_invested_inr += raw["remaining_cost_basis_inr"]
            total_market_value_inr += raw["market_value_inr"]
            total_unrealized_pnl_inr += raw["unrealized_pnl_inr"]
        elif evaluated["valuation_status"] == "MISSING_PRICE":
            missing_price_count += 1
        elif evaluated["valuation_status"] == "MISSING_FX_RATE":
            missing_fx_count += 1

    held_count = len(held_positions)
    unavailable_count = missing_price_count + missing_fx_count

    if held_count == 0:
        completeness = "EMPTY"
    elif unavailable_count == 0:
        completeness = "COMPLETE"
    elif unavailable_count < held_count:
        completeness = "PARTIAL"
    else:
        completeness = "UNAVAILABLE"

    total_pnl_inr = total_realized_pnl_inr + total_unrealized_pnl_inr

    overall_return_pct: str | None = None
    if completeness == "COMPLETE" and total_invested_inr > Decimal("0"):
        pct = (total_unrealized_pnl_inr / total_invested_inr) * Decimal("100")
        overall_return_pct = str(pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    elif completeness == "PARTIAL" and valued_invested_inr > Decimal("0"):
        pct = (total_unrealized_pnl_inr / valued_invested_inr) * Decimal("100")
        overall_return_pct = str(pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    return {
        "currency": "INR",
        "total_invested_capital_inr": str(quantize_money(total_invested_inr)),
        "current_market_value_inr": str(quantize_money(total_market_value_inr))
        if completeness in ("COMPLETE", "PARTIAL", "EMPTY")
        else None,
        "realized_pnl_inr": str(quantize_money(total_realized_pnl_inr)),
        "unrealized_pnl_inr": str(quantize_money(total_unrealized_pnl_inr))
        if completeness in ("COMPLETE", "PARTIAL", "EMPTY")
        else None,
        "total_pnl_inr": str(quantize_money(total_pnl_inr))
        if completeness in ("COMPLETE", "PARTIAL", "EMPTY")
        else None,
        "overall_return_percentage": overall_return_pct,
        "held_assets_count": held_count,
        "missing_price_count": missing_price_count,
        "missing_fx_count": missing_fx_count,
        "valuation_completeness": completeness,
        "usd_inr_rate": str(usd_inr_rate) if usd_inr_rate is not None else None,
        "usd_inr_rate_date": usd_inr_date.isoformat() if usd_inr_date is not None else None,
    }


def get_holding_detail(asset_id: UUID) -> dict[str, Any]:
    """Return detailed holding calculation, breakdown, and transaction history for one asset."""
    asset = get_object_or_404(Asset, pk=asset_id)
    txs = list(
        Transaction.objects.filter(asset=asset, is_deleted=False)
        .select_related("asset")
        .order_by("transaction_date", "created_at", "id")
    )
    ledger = calculate_asset_position(asset, txs)
    latest_price = (
        MarketPrice.objects.filter(asset=asset)
        .order_by("-price_date", "-fetched_at")
        .first()
    )
    usd_inr_rate, usd_inr_date = get_latest_usd_inr_rate()
    holding_data = _strip_internal(
        evaluate_holding_valuation(ledger, latest_price, usd_inr_rate, usd_inr_date)
    )

    tx_history = [
        {
            "id": str(tx.id),
            "transaction_type": tx.transaction_type,
            "transaction_date": tx.transaction_date.isoformat(),
            "quantity": str(tx.quantity),
            "unit_price": str(tx.unit_price),
            "brokerage": str(tx.brokerage),
            "taxes": str(tx.taxes),
            "other_charges": str(tx.other_charges),
            "gross_value": str(quantize_money(tx.gross_value)),
            "total_charges": str(quantize_money(tx.total_charges)),
            "net_value": str(quantize_money(tx.net_value)),
            "currency": tx.currency,
            "exchange_rate_to_inr": str(tx.exchange_rate_to_inr),
            "source": tx.source,
            "notes": tx.notes,
        }
        for tx in reversed(txs)
    ]

    return {
        "holding": holding_data,
        "breakdown": {
            "buy_count": ledger.buy_count,
            "sell_count": ledger.sell_count,
            "total_bought_quantity": str(ledger.total_bought_qty),
            "total_sold_quantity": str(ledger.total_sold_qty),
            "total_buy_cost": str(quantize_money(ledger.total_buy_cost)),
            "total_sell_proceeds": str(quantize_money(ledger.total_sell_proceeds)),
        },
        "transactions": tx_history,
    }


def get_portfolio_allocation() -> dict[str, Any]:
    """Compute category, market, and asset-level allocation based on available INR valuations."""
    held_positions = [
        pos for pos in _compute_all_ledger_positions() if pos.quantity > Decimal("0")
    ]
    prices_map = _load_latest_prices_map([pos.asset.id for pos in held_positions])
    usd_inr_rate, usd_inr_date = get_latest_usd_inr_rate()

    valued_items: list[dict[str, Any]] = []
    excluded_count = 0
    total_valued_inr = Decimal("0")

    for pos in held_positions:
        evaluated = evaluate_holding_valuation(
            pos, prices_map.get(pos.asset.id), usd_inr_rate, usd_inr_date
        )
        if evaluated["valuation_status"] == "AVAILABLE":
            mv_inr = evaluated["_raw"]["market_value_inr"]
            total_valued_inr += mv_inr
            valued_items.append(
                {
                    "asset_id": evaluated["asset_id"],
                    "symbol": evaluated["symbol"],
                    "asset_name": evaluated["asset_name"],
                    "asset_category": evaluated["asset_category"],
                    "market": evaluated["market"],
                    "market_value_inr": mv_inr,
                }
            )
        else:
            excluded_count += 1

    def _build_group(key_name: str) -> list[dict[str, Any]]:
        buckets: dict[str, Decimal] = defaultdict(Decimal)
        for item in valued_items:
            buckets[item[key_name]] += item["market_value_inr"]
        result = []
        for label, amount in sorted(buckets.items(), key=lambda x: x[1], reverse=True):
            pct = (
                ((amount / total_valued_inr) * Decimal("100")).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                if total_valued_inr > Decimal("0")
                else Decimal("0.00")
            )
            result.append(
                {
                    "label": label,
                    "market_value_inr": str(quantize_money(amount)),
                    "percentage": str(pct),
                }
            )
        return result

    by_asset = []
    for item in sorted(valued_items, key=lambda x: x["market_value_inr"], reverse=True):
        pct = (
            ((item["market_value_inr"] / total_valued_inr) * Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if total_valued_inr > Decimal("0")
            else Decimal("0.00")
        )
        by_asset.append(
            {
                "asset_id": item["asset_id"],
                "symbol": item["symbol"],
                "asset_name": item["asset_name"],
                "market_value_inr": str(quantize_money(item["market_value_inr"])),
                "percentage": str(pct),
            }
        )

    return {
        "total_valued_market_value_inr": str(quantize_money(total_valued_inr)),
        "excluded_unvalued_assets_count": excluded_count,
        "by_category": _build_group("asset_category"),
        "by_market": _build_group("market"),
        "by_asset": by_asset,
    }
