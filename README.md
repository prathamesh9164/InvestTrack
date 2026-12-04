# InvestTrack

Personal investment portfolio management application for tracking Indian and US markets—including stocks (NSE/BSE, NASDAQ/NYSE), Indian mutual funds, SIPs, and ETFs.

> **Scope:** Single-owner personal application. No multi-user SaaS, no public unauthenticated financial endpoints, no broker order execution.

## Monorepo Structure

```text
Stock-Portfolio-Manager/
├── backend/       # Python + Django + DRF + PostgreSQL backend
├── frontend/      # Next.js (App Router) + TypeScript + Tailwind + Shadcn UI
├── docs/          # Architecture, database schema, and API design docs
├── .env.example   # Environment variable template
├── .gitignore     # Git ignore rules
└── README.md      # Project overview and setup
```

## Tech Stack

- **Backend:** Python, Django, Django REST Framework, PostgreSQL
- **Frontend:** Next.js (App Router), React, TypeScript, Tailwind CSS, Shadcn UI, Framer Motion, Recharts
- **Future Integrations:** Celery & Redis, NSE / Upstox (India), Massive (US), MFAPI / AMFI (Mutual Funds), Frankfurter (FX)

## Documentation

- [System Architecture](docs/architecture.md)
- [Database Schema & ER Diagram](docs/database_schema.md)
- [API Design](docs/api_design.md)

## Current Capabilities (Step 2)

- **Asset Catalog:** Search and create Indian (`NSE`/`BSE`/`AMFI`) and US (`NASDAQ`/`NYSE`) stocks, mutual funds, and ETFs.
- **Transaction Ledger:** Manual `BUY`/`SELL` entry with fractional quantity support, exact `DecimalField` precision, chronological holdings validation, auditable edits, and soft deletion (`TransactionAudit`).
- **CSV / XLSX Import:** Downloadable template, two-step preview & confirmation workflow, duplicate detection, and downloadable error reports (`ImportBatch`).
- **Frontend Routes:** `/transactions`, `/transactions/add`, `/transactions/[id]`, `/transactions/[id]/edit`, and `/transactions/import`.

## Quick Start (Local Development)

1. Copy `.env.example` to `backend/.env` and `frontend/.env.local` and configure your PostgreSQL credentials.
2. **Backend:**
   ```bash
   cd backend
   python -m venv .venv
   # Activate venv, then:
   pip install -r requirements.txt
   python manage.py migrate
   python manage.py runserver
   ```
3. **Frontend:**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
