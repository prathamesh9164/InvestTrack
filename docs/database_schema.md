# InvestTrack — Database Schema & Entity-Relationship Diagram

All primary keys use `UUID` (`UUIDField`). All monetary amounts, quantities, prices, and exchange rates use exact fixed-point `DECIMAL` (`DecimalField`)—never floating-point types.

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    ASSETS ||--o| MUTUAL_FUND_SCHEMES : "described_by"
    ASSETS ||--o{ TRANSACTIONS : "has"
    IMPORT_BATCHES ||--o{ TRANSACTIONS : "groups"
    TRANSACTIONS ||--o{ TRANSACTION_AUDITS : "audited_by"
    ASSETS ||--o{ SIP_PLANS : "funds"
    SIP_PLANS ||--o{ SIP_INSTALLMENTS : "schedules"
    TRANSACTIONS ||--o| SIP_INSTALLMENTS : "fulfills"
    ASSETS ||--o{ MARKET_PRICES : "priced_by"
    ASSETS ||--o{ DIVIDENDS : "pays"
    ASSETS ||--o{ HOLDING_SNAPSHOTS : "valued_in"
    PORTFOLIO_SNAPSHOTS ||--o{ HOLDING_SNAPSHOTS : "contains"

    ASSETS {
        uuid id PK
        string name
        string asset_type
        string market
        string exchange
        string symbol
        string currency
        string isin
        string external_identifier
        boolean is_active
        datetime created_at
        datetime updated_at
    }

    IMPORT_BATCHES {
        uuid id PK
        string filename
        string import_type
        string file_hash
        string status
        int total_rows
        int successful_rows
        int failed_rows
        int duplicate_rows
        json error_report
        datetime created_at
    }

    TRANSACTIONS {
        uuid id PK
        uuid asset_id FK
        uuid import_batch_id FK
        string transaction_type
        date transaction_date
        decimal quantity
        decimal unit_price
        decimal brokerage
        decimal taxes
        decimal other_charges
        string currency
        decimal exchange_rate_to_inr
        text notes
        string source
        boolean is_deleted
        datetime deleted_at
        datetime created_at
        datetime updated_at
    }

    TRANSACTION_AUDITS {
        uuid id PK
        uuid transaction_id FK
        string action
        json old_values
        json new_values
        datetime changed_at
    }

    MUTUAL_FUND_SCHEMES {
        uuid id PK
        uuid asset_id FK
        string scheme_code UK
        string fund_house
        string category
        string plan_type
        string option_type
        string status
        datetime created_at
        datetime updated_at
    }

    SIP_PLANS {
        uuid id PK
        uuid asset_id FK
        string name
        decimal monthly_amount
        string currency
        string frequency
        date start_date
        date end_date
        int installment_day
        date next_installment_date
        int total_planned_installments
        string status
        datetime created_at
        datetime updated_at
    }

    SIP_INSTALLMENTS {
        uuid id PK
        uuid sip_plan_id FK
        uuid transaction_id FK
        date due_date
        decimal expected_amount
        decimal actual_amount
        date execution_date
        decimal nav
        decimal units_allotted
        string status
        text notes
        datetime created_at
        datetime updated_at
    }

    MARKET_PRICES {
        uuid id PK
        uuid asset_id FK
        date price_date
        decimal price
        string currency
        string data_source
        datetime provider_timestamp
        string data_type
        string data_status
        datetime fetched_at
    }

    EXCHANGE_RATES {
        uuid id PK
        string base_currency
        string quote_currency
        date rate_date
        decimal exchange_rate
        string data_source
        datetime fetched_at
    }

    MARKET_DATA_SYNC_LOGS {
        uuid id PK
        string provider
        string data_category
        datetime started_at
        datetime completed_at
        string status
        int records_fetched
        int records_inserted
        int records_updated
        int failures_count
        text error_summary
        string celery_task_id
    }

    DIVIDENDS {
        uuid id PK
        uuid asset_id FK
        date ex_date
        date payment_date
        decimal amount_per_unit
        string currency
        decimal units_eligible
        decimal total_received
    }

    PORTFOLIO_SNAPSHOTS {
        uuid id PK
        date snapshot_date UK
        datetime valuation_timestamp
        decimal total_market_value_inr
        decimal total_cost_basis_inr
        decimal realized_pnl_inr
        decimal unrealized_pnl_inr
        decimal total_pnl_inr
        decimal external_cash_flow_inr
        int held_assets_count
        string valuation_completeness
        int missing_price_count
        int missing_fx_count
        datetime created_at
    }

    HOLDING_SNAPSHOTS {
        uuid id PK
        uuid portfolio_snapshot_id FK
        uuid asset_id FK
        decimal quantity
        decimal average_cost
        decimal market_price
        decimal market_value
        decimal market_value_inr
        decimal cost_basis
        decimal cost_basis_inr
        decimal realized_pnl
        decimal realized_pnl_inr
        decimal unrealized_pnl
        decimal unrealized_pnl_inr
        string currency
        decimal exchange_rate_to_inr
        date source_price_date
        string valuation_status
        boolean is_stale_price
    }
```

## 2. Model Catalog & Relationships

### `assets.Asset` (`assets`)
- **Purpose:** Master catalog of investable instruments across India (`NSE`, `BSE`, `AMFI`) and US (`NASDAQ`, `NYSE`) markets, covering `STOCK`, `MUTUAL_FUND`, and `ETF`.
- **Key Constraints:** Unique on `(market, exchange, symbol)` and partial unique on non-empty `isin`.
- **Relationships:** Referenced (`PROTECT`) by `Transaction`, `SIPPlan`, `Dividend`, `HoldingSnapshot`, and (`CASCADE`) by `MarketPrice`.

### `transactions.ImportBatch` (`import_batches`)
- **Purpose:** Audit record for bulk CSV/Excel transaction imports, tracking row totals, successes, and failures.
- **Key Constraints:** `successful_rows <= total_rows` and `failed_rows <= total_rows`.
- **Relationships:** One-to-many with `Transaction` (`SET_NULL` on delete).

### `transactions.Transaction` (`transactions`)
- **Purpose:** Immutable-first ledger of `BUY` and `SELL` executions (`MANUAL`, `IMPORT`, or `SIP`), supporting auditable soft deletion (`is_deleted`, `deleted_at`). Holdings are always derived from this ledger.
- **Key Constraints:** `quantity > 0`, `unit_price > 0`, `brokerage >= 0`, `taxes >= 0`, `other_charges >= 0`, `exchange_rate_to_inr > 0`. Indexed on `(asset, transaction_date)` and `(asset, is_deleted, transaction_date)`.
- **Relationships:** Belongs to `Asset` (`PROTECT`), optionally belongs to `ImportBatch` (`SET_NULL`), audited by `TransactionAudit` (`CASCADE`), optionally linked 1:1 from `SIPInstallment`.

### `transactions.TransactionAudit` (`transaction_audits`)
- **Purpose:** Immutable JSON audit trail recording `CREATE`, `UPDATE`, and `DELETE` snapshots (`old_values`, `new_values`, `changed_at`) for every transaction change.
- **Key Constraints:** Indexed on `(transaction, -changed_at)`.
- **Relationships:** Belongs to `Transaction` (`CASCADE`).

### `sip.SIPPlan` (`sip_plans`)
- **Purpose:** Recurring Systematic Investment Plan schedule (`MONTHLY`, `WEEKLY`, `QUARTERLY`) for an `Asset`.
- **Key Constraints:** `monthly_amount > 0`, `installment_day` between `1` and `31`, `end_date >= start_date` when set.
- **Relationships:** Belongs to `Asset` (`PROTECT`); has many `SIPInstallment` records (`CASCADE`).

### `sip.SIPInstallment` (`sip_installments`)
- **Purpose:** Individual due-date instance (`SCHEDULED`, `EXECUTED`, `SKIPPED`) of a `SIPPlan`.
- **Key Constraints:** Unique on `(sip_plan, due_date)`. Check constraint enforces that `status = 'EXECUTED'` requires `transaction_id IS NOT NULL`.
- **Relationships:** Belongs to `SIPPlan` (`CASCADE`); optional 1:1 link to `Transaction` (`SET_NULL`).

### `market_data.MarketPrice` (`market_prices`)
- **Purpose:** Historical and latest EOD prices or mutual fund NAVs per asset and data source.
- **Key Constraints:** Unique on `(asset, price_date, data_source)`, `price >= 0`. Indexed on `(asset, -price_date)`.

### `market_data.ExchangeRate` (`exchange_rates`)
- **Purpose:** Historical daily FX conversion rates (e.g., `USD` -> `INR` from `FRANKFURTER`).
- **Key Constraints:** Unique on `(base_currency, quote_currency, rate_date, data_source)`, `exchange_rate > 0`, `base_currency != quote_currency`.

### `portfolio.Dividend` (`dividends`)
- **Purpose:** Cash dividends credited for equity or ETF holdings.
- **Key Constraints:** `amount_per_unit >= 0`, `units_eligible >= 0`, `total_received >= 0`.

### `portfolio.PortfolioSnapshot` (`portfolio_snapshots`)
- **Purpose:** Daily aggregated portfolio valuation, cost basis, realized/unrealized P&L, and external cash flow in `INR`.
- **Key Constraints:** Unique `snapshot_date`.

### `portfolio.HoldingSnapshot` (`holding_snapshots`)
- **Purpose:** Per-asset breakdown belonging to a `PortfolioSnapshot`, storing quantity, average cost, market price, and INR FX rate on that date.
- **Key Constraints:** Unique on `(portfolio_snapshot, asset)`, `quantity >= 0`, `exchange_rate_to_inr > 0`.
