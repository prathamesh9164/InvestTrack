from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from market_data.models import MarketPrice
from market_data.services.market_data_validation import is_price_stale
from .currency_converter import convert_to_inr
from .holding_calculator import (
    AssetLedgerResult,
    quantize_money,
    quantize_price,
    quantize_qty,
)


def evaluate_holding_valuation(
    ledger: AssetLedgerResult,
    latest_price: MarketPrice | None,
    usd_inr_rate: Decimal | None,
    usd_inr_date: date | None,
) -> dict[str, Any]:
    """
    Combine a ledger position with the latest stored MarketPrice and FX rate.
    Never invents prices or FX rates when missing.
    """
    asset = ledger.asset
    qty = ledger.quantity

    market_price_val: Decimal | None = None
    market_price_date: str | None = None
    market_price_source: str | None = None

    market_value_orig: Decimal | None = None
    unrealized_pnl_orig: Decimal | None = None
    total_pnl_orig: Decimal | None = None
    return_pct: Decimal | None = None

    market_value_inr: Decimal | None = None
    unrealized_pnl_inr: Decimal | None = None
    total_pnl_inr: Decimal | None = None

    if latest_price is None:
        valuation_status = "MISSING_PRICE"
    else:
        market_price_val = latest_price.price
        market_price_date = latest_price.price_date.isoformat()
        market_price_source = latest_price.data_source

        market_value_orig = qty * market_price_val
        unrealized_pnl_orig = market_value_orig - ledger.remaining_cost_basis
        total_pnl_orig = ledger.realized_pnl + unrealized_pnl_orig

        if ledger.remaining_cost_basis > Decimal("0"):
            return_pct = (
                (unrealized_pnl_orig / ledger.remaining_cost_basis) * Decimal("100")
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        converted_mv = convert_to_inr(market_value_orig, asset.currency, usd_inr_rate)
        if converted_mv is None:
            valuation_status = "MISSING_FX_RATE"
        else:
            valuation_status = "AVAILABLE"
            market_value_inr = converted_mv
            unrealized_pnl_inr = market_value_inr - ledger.remaining_cost_basis_inr
            total_pnl_inr = ledger.realized_pnl_inr + unrealized_pnl_inr

    return {
        "asset_id": str(asset.id),
        "asset_name": asset.name,
        "symbol": asset.symbol,
        "asset_category": asset.asset_type,
        "market": asset.market,
        "exchange": asset.exchange,
        "currency": asset.currency,
        "quantity": str(quantize_qty(qty)),
        "weighted_average_cost": str(quantize_price(ledger.weighted_average_cost)),
        "remaining_cost_basis": str(quantize_money(ledger.remaining_cost_basis)),
        "remaining_cost_basis_inr": str(quantize_money(ledger.remaining_cost_basis_inr)),
        "latest_market_price": str(quantize_price(market_price_val))
        if market_price_val is not None
        else None,
        "market_price_date": market_price_date,
        "market_price_source": market_price_source,
        "market_price_data_type": latest_price.data_type if latest_price is not None else None,
        "is_stale_price": is_price_stale(
            latest_price.price_date if latest_price is not None else None,
            asset.market,
        ),
        "current_market_value": str(quantize_money(market_value_orig))
        if market_value_orig is not None
        else None,
        "realized_pnl": str(quantize_money(ledger.realized_pnl)),
        "realized_pnl_inr": str(quantize_money(ledger.realized_pnl_inr)),
        "unrealized_pnl": str(quantize_money(unrealized_pnl_orig))
        if unrealized_pnl_orig is not None
        else None,
        "total_pnl": str(quantize_money(total_pnl_orig))
        if total_pnl_orig is not None
        else None,
        "return_percentage": str(return_pct) if return_pct is not None else None,
        "inr_valuation": {
            "invested_capital_inr": str(quantize_money(ledger.remaining_cost_basis_inr)),
            "market_value_inr": str(quantize_money(market_value_inr))
            if market_value_inr is not None
            else None,
            "realized_pnl_inr": str(quantize_money(ledger.realized_pnl_inr)),
            "unrealized_pnl_inr": str(quantize_money(unrealized_pnl_inr))
            if unrealized_pnl_inr is not None
            else None,
            "total_pnl_inr": str(quantize_money(total_pnl_inr))
            if total_pnl_inr is not None
            else None,
            "fx_rate_used": str(usd_inr_rate)
            if asset.currency == "USD" and usd_inr_rate is not None
            else ("1.000000" if asset.currency == "INR" else None),
            "fx_rate_date": usd_inr_date.isoformat()
            if asset.currency == "USD" and usd_inr_date is not None
            else None,
        },
        "valuation_status": valuation_status,
        "_raw": {
            "remaining_cost_basis_inr": ledger.remaining_cost_basis_inr,
            "market_value_inr": market_value_inr,
            "unrealized_pnl_inr": unrealized_pnl_inr,
            "realized_pnl_inr": ledger.realized_pnl_inr,
        },
    }
