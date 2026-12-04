# InvestTrack — API Design

## 1. Conventions

- **Base Path:** `/api/` (with `/api/v1/health/` preserved for Step 1 compatibility)
- **Format:** JSON (`application/json`), with `multipart/form-data` for import previews
- **Decimal Serialization:** All monetary values, quantities, prices, and FX rates are serialized as decimal strings (e.g., `"1250.5000"`) via DRF `COERCE_DECIMAL_TO_STRING = True`.
- **Pagination:** Page-number pagination (`?page=1`), default `PAGE_SIZE = 50`.
- **Timezone:** `Asia/Kolkata` (`IST`), ISO-8601 timestamps.

## 2. Security & Private Access

InvestTrack is a single-owner private application:
- Public unauthenticated access to financial data is **prohibited** in production (`DEBUG=False`).
- Requests must include `X-API-Key: <INVESTTRACK_API_KEY>` (or an authenticated Django session) as enforced by `config.permissions.PrivateOwnerPermission`.
- Only `/api/health/` and `/api/v1/health/` are publicly reachable for container/uptime health checks.

## 3. Implemented Endpoints

### System
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` | `/api/v1/health/` (`GET /api/health/`) | Public | Service status, PostgreSQL connectivity, timezone, timestamp. |

### Assets
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` | `/api/assets/` | Private | Paginated list of active assets (`?asset_type=`, `?market=`, `?search=`). |
| `GET` | `/api/assets/search/` | Private | Fast autocomplete search (`?q=`, `?asset_type=`, `?market=`). |
| `POST` | `/api/assets/` | Private | Create a new asset (validates market/currency & symbol uniqueness). |

### Transactions
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` | `/api/transactions/` | Private | Paginated ledger (`?search=`, `?transaction_type=`, `?market=`, `?asset_category=`, `?start_date=`, `?end_date=`, `?ordering=transaction_date|-transaction_date`). |
| `POST` | `/api/transactions/` | Private | Create a BUY/SELL transaction with chronological holdings validation and `CREATE` audit. |
| `GET` | `/api/transactions/{id}/` | Private | Retrieve transaction details including `audits` history. |
| `PUT` / `PATCH` | `/api/transactions/{id}/` | Private | Update transaction with chronological revalidation and `UPDATE` audit. |
| `DELETE` | `/api/transactions/{id}/` | Private | Soft-delete transaction after chronological revalidation and `DELETE` audit. |

### Bulk Import (CSV / XLSX)
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` | `/api/transactions/import/template/` | Private | Download standard InvestTrack CSV template. |
| `POST` | `/api/transactions/import/preview/` | Private | Upload CSV/XLSX (`file`), validate rows, match assets, detect duplicates, and return preview without persisting. |
| `POST` | `/api/transactions/import/confirm/` | Private | Persist confirmed valid rows inside a DB transaction, create `ImportBatch` + `TransactionAudit` records. |
| `GET` | `/api/transactions/import/{id}/` | Private | Retrieve `ImportBatch` summary and row-level `error_report`. |

### Portfolio Calculation Engine
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` | `/api/portfolio/summary/` | Private | Consolidated INR summary, realized/unrealized P&L, valuation completeness. |
| `GET` | `/api/portfolio/holdings/` | Private | Current holdings (`quantity > 0`) with WAC, latest prices, and INR valuations. |
| `GET` | `/api/portfolio/holdings/{asset_id}/` | Private | Single-asset holding metrics, buy/sell breakdown, and transaction history. |
| `GET` | `/api/portfolio/allocation/` | Private | Category, market (`INDIA`/`US`), and asset-level allocation percentages. |

### Mutual Funds & NAV
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` / `POST` | `/api/mutual-funds/` | Private | List schemes with Step 3 portfolio metrics, or create a new scheme. |
| `GET` / `PUT` / `PATCH` | `/api/mutual-funds/{id}/` | Private | Retrieve or update mutual fund scheme details. |
| `GET` | `/api/mutual-funds/search/` | Private | Search active mutual fund schemes (`?q=`). |
| `POST` | `/api/mutual-funds/{id}/purchase/` | Private | Record lump-sum purchase (`BUY` transaction). |
| `POST` | `/api/mutual-funds/{id}/redemption/` | Private | Record unit redemption (`SELL` transaction). |
| `GET` | `/api/mutual-funds/{id}/transactions/` | Private | List active ledger transactions for the scheme. |
| `GET` / `POST` | `/api/mutual-funds/{id}/nav/` | Private | List NAV history or add a unique NAV entry for a date. |
| `POST` | `/api/mutual-funds/nav/import/preview/` | Private | Validate NAV CSV (`scheme_code,nav_date,nav,source`). |
| `POST` | `/api/mutual-funds/nav/import/confirm/` | Private | Persist validated NAV rows. |

### SIP Manager
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` / `POST` | `/api/sips/` | Private | List SIP plans or create a new plan with initial schedule. |
| `GET` / `PATCH` | `/api/sips/{id}/` | Private | Retrieve or update SIP plan metadata. |
| `POST` | `/api/sips/{id}/pause/` | Private | Pause an active SIP plan. |
| `POST` | `/api/sips/{id}/resume/` | Private | Resume a paused SIP plan and generate missing installments. |
| `POST` | `/api/sips/{id}/cancel/` | Private | Cancel a SIP plan while preserving historical transactions. |
| `POST` | `/api/sips/{id}/generate-installments/` | Private | Idempotently generate upcoming monthly installments. |
| `GET` | `/api/sips/{id}/installments/` | Private | List installments for a SIP plan. |
| `POST` | `/api/sips/installments/{id}/execute/` | Private | Execute a scheduled installment and create a `SIP` `BUY` transaction. |
| `POST` | `/api/sips/installments/{id}/skip/` | Private | Mark a scheduled installment as `SKIPPED`. |
| `POST` | `/api/sips/installments/{id}/fail/` | Private | Mark a scheduled installment as `FAILED` with reason. |

### Market Data & Synchronization
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` | `/api/market-data/status/` | Private | Provider configuration status, latest observation dates, freshness, and last sync logs. |
| `POST` | `/api/market-data/sync/stocks/` | Private | Enqueue Indian and US stock price synchronization tasks. |
| `POST` | `/api/market-data/sync/india/` | Private | Enqueue Upstox Indian stock/ETF synchronization task. |
| `POST` | `/api/market-data/sync/us/` | Private | Enqueue Massive US stock/ETF EOD synchronization task. |
| `POST` | `/api/market-data/sync/nav/` | Private | Enqueue MFapi.in mutual fund NAV synchronization task. |
| `POST` | `/api/market-data/sync/exchange-rates/` | Private | Enqueue Frankfurter USD/INR reference rate synchronization task. |
| `GET` | `/api/market-data/assets/{asset_id}/prices/` | Private | Price history for an asset. |
| `GET` | `/api/market-data/mutual-funds/{scheme_id}/nav/` | Private | NAV history for a mutual fund scheme. |
| `GET` | `/api/market-data/exchange-rates/` | Private | Historical USD/INR reference exchange rates. |

### Historical Analytics & Snapshots
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` | `/api/analytics/overview/` | Private | Current portfolio summary, XIRR, and snapshot coverage metadata. |
| `GET` | `/api/analytics/performance/` | Private | Daily portfolio performance series (`?period=1W|1M|3M|6M|1Y|3Y|5Y|ALL`, `?start_date=`, `?end_date=`, `?market=`, `?asset_category=`, `?asset_id=`). |
| `GET` | `/api/analytics/asset-performance/` | Private | Per-asset return and XIRR summary. |
| `GET` | `/api/analytics/asset-performance/{asset_id}/` | Private | Historical snapshots and XIRR for a single asset. |
| `GET` | `/api/analytics/allocation-history/` | Private | Historical India/US and category allocation series. |
| `GET` | `/api/analytics/returns/` | Private | Consolidated portfolio and per-asset return metrics. |
| `GET` | `/api/analytics/snapshots/` | Private | Paginated list of daily `PortfolioSnapshot` records. |
| `POST` | `/api/analytics/snapshots/generate/` | Private | Idempotently generate a daily snapshot (`snapshot_date` optional). |

### Reports & Exports
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` | `/api/reports/` | Private | List supported report types, export formats, and periods. |
| `GET` | `/api/reports/portfolio-summary/` | Private | Portfolio summary report preview. |
| `GET` | `/api/reports/holdings/` | Private | Filtered holdings report preview. |
| `GET` | `/api/reports/transactions/` | Private | Filtered transaction history report preview. |
| `GET` | `/api/reports/realized-pnl/` | Private | Per-SELL realized P&L report preview (WAC). |
| `GET` | `/api/reports/mutual-funds/` | Private | Mutual fund holdings & SIP count report preview. |
| `GET` | `/api/reports/sips/` | Private | SIP plan execution & status report preview. |
| `GET` | `/api/reports/performance/` | Private | Historical snapshot performance report preview. |
| `POST` | `/api/reports/export/pdf/` | Private | Download printable PDF report (`report_type` + filters). |
| `POST` | `/api/reports/export/excel/` | Private | Download 7-worksheet XLSX workbook. |
| `POST` | `/api/reports/export/csv/` | Private | Download UTF-8 BOM CSV export (`report_type` + filters). |
