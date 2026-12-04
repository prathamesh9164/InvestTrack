# InvestTrack — System Architecture

## 1. Overview

**InvestTrack** is a single-owner personal investment portfolio management application designed to track holdings, transactions, SIPs, dividends, and historical performance across **Indian** (NSE, BSE, AMFI Mutual Funds) and **US** (NASDAQ, NYSE) markets.

It is explicitly **not** a multi-user SaaS product and does not provide user registration, public financial endpoints, or broker order execution.

## 2. High-Level Architecture

```mermaid
flowchart LR
    User["Owner Browser"] --> FE["Next.js App Router\n(TypeScript + Tailwind + Shadcn UI)"]
    FE -->|"REST JSON + X-API-Key"| API["Django + DRF Backend\n(Asia/Kolkata)"]
    API --> PG[("PostgreSQL\nNormalized Ledger & Snapshots")]
    API -.->|"Future: Async Tasks"| Celery["Celery + Redis"]
    Celery -.->|"India Stocks/ETFs"| NSE["NSE / Upstox"]
    Celery -.->|"US Stocks/ETFs"| Massive["Massive"]
    Celery -.->|"Indian Mutual Funds"| MFAPI["MFAPI / AMFI"]
    Celery -.->|"USD/INR FX"| FX["Frankfurter"]
```

## 3. Monorepo Layout

```text
Stock-Portfolio-Manager/
├── backend/                  # Django project (config) + 8 domain apps
│   ├── config/               # Settings, URLs, WSGI/ASGI, permissions, health check
│   ├── assets/               # Master instrument catalog (stocks, MFs, ETFs)
│   ├── transactions/         # Buy/Sell ledger & CSV/Excel import batches
│   ├── portfolio/            # WAC portfolio calculation engine, dividends, snapshots
│   │   └── services/         # portfolio_engine, holding_calculator, pnl_calculator, currency_converter
│   ├── mutual_funds/         # Mutual fund schemes, lump-sum/redemption, NAV management
│   ├── sip/                  # SIP plans, monthly schedule generator & installment execution
│   ├── market_data/          # Upstox, Massive, MFapi, Frankfurter providers, sync services & Celery tasks
│   ├── analytics/            # Daily snapshots, historical performance & Decimal XIRR engine
│   └── reports/              # Portfolio/ledger/MF/SIP/performance reports & PDF/XLSX/CSV exports
├── frontend/                 # Next.js App Router + TypeScript
│   └── src/
│       ├── app/              # App Router pages (/, /portfolio, /transactions, /sip, /analytics, /reports, /settings)
│       ├── components/       # Layout, sidebar, and UI primitives (Shadcn UI)
│       ├── hooks/            # Reusable React hooks
│       ├── services/         # Typed API client layer
│       └── types/            # Shared TypeScript interfaces
└── docs/                     # Architecture, DB schema, API design
```

## 4. Core Architectural Principles

1. **Ledger-First Source of Truth:** Original `Transaction` records (`BUY` / `SELL`) are preserved. Current holdings and average cost basis are derived from the transaction ledger rather than maintained independently.
2. **Strict Decimal Precision:** All monetary values, quantities, and FX rates use `DecimalField` in Django/PostgreSQL and are serialized as strings (`COERCE_DECIMAL_TO_STRING = True`) to prevent floating-point rounding errors.
3. **SIP Integrity:** Only `EXECUTED` SIP installments linked to an actual `Transaction` count toward invested capital. `SCHEDULED` or `SKIPPED` installments never inflate cost basis.
4. **Timezone & Base Currency:** Server timezone is `Asia/Kolkata` (`IST`). Portfolio-level valuations and snapshots are normalized to `INR` using recorded `exchange_rate_to_inr` values.
5. **Private Deployment Posture:** Financial endpoints are protected by `PrivateOwnerPermission` (`X-API-Key` / authenticated session) when deployed online.
