# InvestTrack — Historical Portfolio Analytics

## 1. Daily Portfolio Snapshots

- **Models:** `portfolio.PortfolioSnapshot` (one row per `snapshot_date`) and `portfolio.HoldingSnapshot` (one row per `(portfolio_snapshot, asset)`).
- **Idempotency & Immutability:** `analytics.services.historical_snapshot_service.generate_daily_snapshot` checks for an existing `PortfolioSnapshot` on `snapshot_date` and returns it unchanged without overwriting historical records when new market prices arrive.
- **Missing Data Policy:** Missing market prices or USD/INR FX rates are never substituted with `0`. If all held assets lack valuations, snapshot generation is rejected (`ValidationError`); if some assets lack valuations, the snapshot is marked `PARTIAL` with `NULL` market values on those `HoldingSnapshot` rows.
- **Valuation Timestamps & Freshness:** Captures `valuation_timestamp`, `source_price_date`, `valuation_status`, and `is_stale_price`.

## 2. XIRR Methodology

- Implemented in `analytics.services.xirr_calculator.calculate_xirr` using pure Python `Decimal` Newton-Raphson with a bisection fallback (`[-0.99, 10.0]`).
- **Cash Flows (INR):**
  - `BUY` transactions: negative cash flow `-(net_value * exchange_rate_to_inr)` on `transaction_date`.
  - `SELL` transactions: positive cash flow `+(net_value * exchange_rate_to_inr)` on `transaction_date`.
  - `Dividend` payouts: positive cash flow on `payment_date` (or `ex_date`).
  - Current market value: terminal positive cash flow on the valuation date.
- **Failure / Insufficient Data:** Returns `INSUFFICIENT_DATA` (fewer than 2 flows, single date, or all same-sign flows) or `CONVERGENCE_FAILED` with an explicit `xirr_reason`.

## 3. Background Scheduling

- `analytics.tasks.generate_daily_portfolio_snapshot_task` is scheduled in `CELERY_BEAT_SCHEDULE` (`04:00 IST`, `Tue–Sat`), ensuring India market close (`15:30 IST`), MF NAV publication (`~22:00 IST`), and US market close (`01:30/02:30 IST` across EDT/EST) have completed before snapshot capture.

## 4. Known Limitations

- Time-series charts require daily snapshots to accumulate over time (or be triggered via `POST /api/analytics/snapshots/generate/`).
- Simple portfolio growth is not labeled as Time-Weighted Return (TWR) when external cash flows occur.
