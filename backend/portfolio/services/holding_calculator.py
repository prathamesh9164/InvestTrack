from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable

from assets.models import Asset
from transactions.models import Transaction

QTY_PRECISION = Decimal("0.000001")
PRICE_PRECISION = Decimal("0.000001")
MONEY_PRECISION = Decimal("0.01")


def quantize_money(value: Decimal) -> Decimal:
    return value.quantize(MONEY_PRECISION, rounding=ROUND_HALF_UP)


def quantize_qty(value: Decimal) -> Decimal:
    return value.quantize(QTY_PRECISION, rounding=ROUND_HALF_UP)


def quantize_price(value: Decimal) -> Decimal:
    return value.quantize(PRICE_PRECISION, rounding=ROUND_HALF_UP)


@dataclass
class AssetLedgerResult:
    """Chronological Weighted Average Cost (WAC) state for a single asset."""

    asset: Asset
    quantity: Decimal
    weighted_average_cost: Decimal
    remaining_cost_basis: Decimal
    remaining_cost_basis_inr: Decimal
    realized_pnl: Decimal
    realized_pnl_inr: Decimal
    total_bought_qty: Decimal
    total_sold_qty: Decimal
    total_buy_cost: Decimal
    total_sell_proceeds: Decimal
    buy_count: int
    sell_count: int


def calculate_asset_position(
    asset: Asset,
    transactions: Iterable[Transaction],
) -> AssetLedgerResult:
    """
    Process an asset's active transactions chronologically using Weighted Average Cost (WAC).
    Each transaction's stored exchange_rate_to_inr is used for historical INR basis & proceeds.
    """
    ordered = sorted(
        (tx for tx in transactions if not tx.is_deleted),
        key=lambda tx: (
            tx.transaction_date,
            0 if tx.transaction_type == Transaction.TransactionType.BUY else 1,
            tx.created_at,
            str(tx.id),
        ),
    )

    quantity = Decimal("0")
    cost_basis_orig = Decimal("0")
    cost_basis_inr = Decimal("0")
    realized_pnl_orig = Decimal("0")
    realized_pnl_inr = Decimal("0")

    total_bought_qty = Decimal("0")
    total_sold_qty = Decimal("0")
    total_buy_cost = Decimal("0")
    total_sell_proceeds = Decimal("0")
    buy_count = 0
    sell_count = 0

    for tx in ordered:
        charges = tx.brokerage + tx.taxes + tx.other_charges
        gross = tx.quantity * tx.unit_price
        fx_rate = tx.exchange_rate_to_inr

        if tx.transaction_type == Transaction.TransactionType.BUY:
            total_cost_orig = gross + charges
            total_cost_inr = total_cost_orig * fx_rate

            quantity += tx.quantity
            cost_basis_orig += total_cost_orig
            cost_basis_inr += total_cost_inr

            total_bought_qty += tx.quantity
            total_buy_cost += total_cost_orig
            buy_count += 1
        else:
            if tx.quantity > quantity:
                raise ValueError(
                    f"Insufficient holdings for {asset.symbol} on {tx.transaction_date}: "
                    f"available {quantity}, attempted to sell {tx.quantity}."
                )

            net_proceeds_orig = gross - charges
            net_proceeds_inr = net_proceeds_orig * fx_rate

            avg_cost_orig = cost_basis_orig / quantity
            avg_cost_inr = cost_basis_inr / quantity

            allocated_cost_orig = avg_cost_orig * tx.quantity
            allocated_cost_inr = avg_cost_inr * tx.quantity

            realized_pnl_orig += net_proceeds_orig - allocated_cost_orig
            realized_pnl_inr += net_proceeds_inr - allocated_cost_inr

            quantity -= tx.quantity
            if quantity == Decimal("0"):
                cost_basis_orig = Decimal("0")
                cost_basis_inr = Decimal("0")
            else:
                cost_basis_orig -= allocated_cost_orig
                cost_basis_inr -= allocated_cost_inr

            total_sold_qty += tx.quantity
            total_sell_proceeds += net_proceeds_orig
            sell_count += 1

    wac = (cost_basis_orig / quantity) if quantity > Decimal("0") else Decimal("0")

    return AssetLedgerResult(
        asset=asset,
        quantity=quantity,
        weighted_average_cost=wac,
        remaining_cost_basis=cost_basis_orig,
        remaining_cost_basis_inr=cost_basis_inr,
        realized_pnl=realized_pnl_orig,
        realized_pnl_inr=realized_pnl_inr,
        total_bought_qty=total_bought_qty,
        total_sold_qty=total_sold_qty,
        total_buy_cost=total_buy_cost,
        total_sell_proceeds=total_sell_proceeds,
        buy_count=buy_count,
        sell_count=sell_count,
    )
