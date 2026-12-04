# InvestTrack — Portfolio Calculation Methodology

## 1. Accounting Convention & Scope

InvestTrack uses the **Weighted Average Cost (WAC)** method to compute cost basis, average purchase price, realized profit/loss, and unrealized profit/loss from the immutable-first `Transaction` ledger (`is_deleted = False`).

> **Disclaimer:** Weighted Average Cost in InvestTrack is an accounting convention for personal portfolio performance tracking. It is **not** a tax-lot (FIFO/LIFO) or capital-gains tax-reporting engine.

## 2. Chronological Processing

Transactions for each asset are processed deterministically in chronological order:
`(transaction_date, 0 if BUY else 1, created_at, id)`.

Processing `BUY` before `SELL` on the same date ensures valid intraday buy-then-sell sequences succeed while still preventing negative holdings at any point in time. Any backdated `BUY`, edit, or soft deletion triggers a full chronological recalculation from the ledger.

## 3. BUY Transaction

Given `quantity`, `unit_price`, `brokerage`, `taxes`, `other_charges`, and `exchange_rate_to_inr`:

- `gross_amount = quantity * unit_price`
- `total_cost = gross_amount + brokerage + taxes + other_charges`
- `total_cost_inr = total_cost * exchange_rate_to_inr`
- `current_quantity += quantity`
- `remaining_cost_basis += total_cost`
- `remaining_cost_basis_inr += total_cost_inr`
- `weighted_average_cost = remaining_cost_basis / current_quantity`

## 4. SELL Transaction

1. Verify `quantity <= current_quantity` (negative holdings are strictly prohibited).
2. `gross_sale = quantity * unit_price`
3. `net_proceeds = gross_sale - brokerage - taxes - other_charges`
4. `net_proceeds_inr = net_proceeds * exchange_rate_to_inr`
5. `avg_cost = remaining_cost_basis / current_quantity`
6. `avg_cost_inr = remaining_cost_basis_inr / current_quantity`
7. `allocated_cost = avg_cost * quantity`
8. `allocated_cost_inr = avg_cost_inr * quantity`
9. `realized_pnl += net_proceeds - allocated_cost`
10. `realized_pnl_inr += net_proceeds_inr - allocated_cost_inr`
11. `current_quantity -= quantity`
12. If `current_quantity == 0`, reset `remaining_cost_basis = 0` and `remaining_cost_basis_inr = 0` while **preserving** cumulative `realized_pnl` and `realized_pnl_inr` for portfolio-level reporting.

## 5. Market Valuation & Unrealized P&L

- Latest stored `MarketPrice` per asset is retrieved by `(-price_date, -fetched_at)`.
- `current_market_value = current_quantity * latest_market_price`
- `unrealized_pnl = current_market_value - remaining_cost_basis`
- `total_pnl = realized_pnl + unrealized_pnl`
- `return_percentage = (unrealized_pnl / remaining_cost_basis) * 100` (when `remaining_cost_basis > 0`).

## 6. INR & USD Currency Handling

- **Historical Cost Basis (INR):** Always uses each `BUY` transaction's stored `exchange_rate_to_inr`—never today's FX rate.
- **Current Market Value (INR):**
  - For `INR` assets: `current_market_value` directly.
  - For `USD` assets: `current_market_value * latest_usd_inr_rate` (from `market_data.ExchangeRate`).
- **Unrealized P&L (INR):** `market_value_inr - remaining_cost_basis_inr`.

## 7. Missing Price & Missing FX Rate Behavior

- InvestTrack **never** substitutes `0` or an invented price/FX rate when data is missing.
- If `MarketPrice` is missing: `valuation_status = "MISSING_PRICE"`; quantity and cost basis are still shown, while market value and unrealized P&L are `null` (`"Unavailable"` in UI) and excluded from valued totals.
- If `USD/INR` `ExchangeRate` is missing for a USD asset: `valuation_status = "MISSING_FX_RATE"`; USD market value is computed, while INR valuation fields are `null`.
- Portfolio summary reports `valuation_completeness` as `"COMPLETE"`, `"PARTIAL"`, `"UNAVAILABLE"`, or `"EMPTY"`.

## 8. Precision, Rounding & Known Limitations

- All arithmetic uses Python `decimal.Decimal` (28-digit default precision for intermediate division).
- Output quantities and WAC/prices are quantized to `6` decimal places (`ROUND_HALF_UP`); monetary totals and percentages are quantized to `2` decimal places (`ROUND_HALF_UP`) and serialized as strings.
- **Known Limitations:** Stored prices in `market_prices` are end-of-day / manually populated and not real-time until Step 4+ external API integrations are enabled.
