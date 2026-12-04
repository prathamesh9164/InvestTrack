# InvestTrack — Reports & Export System

## 1. Supported Reports

1. **Portfolio Summary Report** (`/api/reports/portfolio-summary/`) — Invested capital, market value, realized/unrealized/total P&L, absolute return, XIRR, and category/market allocations.
2. **Holdings Report** (`/api/reports/holdings/`) — Active positions with WAC, latest price/NAV, cost basis, market value, unrealized P&L, return %, currency, FX rate, and stale/missing indicators.
3. **Transaction History Report** (`/api/reports/transactions/`) — Chronological BUY/SELL ledger with charges, net amount, currency, INR equivalent, source, and notes.
4. **Realized Profit & Loss Report** (`/api/reports/realized-pnl/`) — Per-SELL realized P&L computed using Weighted Average Cost (WAC).
5. **Mutual Fund Report** (`/api/reports/mutual-funds/`) — Schemes, AMC, plan/option, units, average NAV, latest NAV, current value, unrealized P&L, and active SIP count.
6. **SIP Report** (`/api/reports/sips/`) — Plan details, executed vs pending/skipped/failed installments, and total invested (excluding scheduled installments).
7. **Historical Performance Report** (`/api/reports/performance/`) — Daily snapshot time-series and XIRR.

## 2. Filters

All preview and export endpoints support:
- `period`: `1M`, `3M`, `6M`, `1Y`, `3Y`, `5Y`, `ALL`, or `CUSTOM` (`start_date`, `end_date` in `YYYY-MM-DD`).
- `market`: `INDIA` or `US`.
- `asset_category`: `STOCK`, `MUTUAL_FUND`, or `ETF`.
- `asset_id`: UUID of an individual asset.
- `transaction_type`: `BUY` or `SELL` (for transaction reports).

## 3. Export Formats

- **PDF (`POST /api/reports/export/pdf/`):** Landscape A4 printable financial report generated via `fpdf2` with headers, generation timestamp, reporting period, and `Page X of Y` footers.
- **Excel XLSX (`POST /api/reports/export/excel/`):** 7-worksheet workbook (`Portfolio Summary`, `Holdings`, `Transactions`, `Realized P&L`, `Mutual Funds`, `SIP Details`, `Historical Performance`) generated via `openpyxl` with frozen header rows, auto-filters, and `Decimal` number formatting.
- **CSV (`POST /api/reports/export/csv/`):** UTF-8 BOM CSV exports preserving ISO dates and full decimal precision.

## 4. Known Limitations

- Exports are generated synchronously in-memory, which is fast for personal portfolio sizes; very large multi-year ledgers (tens of thousands of rows) can be moved to Celery background jobs in a future optimization if needed.
- Standard PDF Helvetica font renders currency codes (`INR` / `USD`) rather than Unicode `₹` glyphs.
