# InvestTrack — Mutual Fund & SIP Workflow

## 1. Mutual Fund Scheme Management

- Each mutual fund scheme is stored in `mutual_funds.MutualFundScheme` with a 1:1 link to `assets.Asset` (`asset_type = MUTUAL_FUND`, `market = INDIA`, `exchange = AMFI`, `currency = INR`).
- Uniqueness is enforced on `scheme_code` and non-empty `isin` to prevent duplicate schemes.
- Supported categories: `EQUITY`, `DEBT`, `HYBRID`, `INDEX`, `ELSS`, `LIQUID`, `OTHER`.

## 2. Lump-Sum Purchase & Redemption

- **Lump-Sum Purchase:** Calculates `units = investment_amount / nav` (rounded to 6 decimal places) or accepts a manual unit override. Atomically creates a `BUY` record in `transactions.Transaction` (`source = MANUAL`).
- **Redemption:** Atomically creates a `SELL` record in `transactions.Transaction`. Chronological holdings validation in Step 2 prevents redeeming more units than available on the redemption date.
- Holdings, average NAV, cost basis, and P&L are never duplicated in `mutual_funds`—they are derived directly from the Step 3 Portfolio Calculation Engine.

## 3. SIP Creation & Schedule Generation

- Creating a `SIPPlan` validates the mutual fund scheme, positive `monthly_amount`, `start_date`, `installment_day` (1–31), and optional `end_date`.
- `sip.services.generate_installments_for_plan` idempotently generates monthly `SCHEDULED` `SIPInstallment` records within a configurable horizon (default 12 months):
  - Clamps `installment_day` to the last calendar day of shorter months (`28`/`29` in February including leap years, `30` in April/June/September/November).
  - Never generates installments before `start_date`, after `end_date`, or past `total_planned_installments`.
  - Never duplicates `(sip_plan, due_date)`.
- `SCHEDULED`, `SKIPPED`, and `FAILED` installments **never** create ledger transactions or affect holdings.

## 4. SIP Execution & Lifecycle

- **Execute:** Atomically validates `status == SCHEDULED`, computes `units = actual_amount / nav` (or uses manual override), creates a `BUY` `Transaction` (`source = SIP`), links it 1:1 to the `SIPInstallment`, marks the installment `EXECUTED`, and refreshes `next_installment_date` (marking `COMPLETED` when `total_planned_installments` or `end_date` is reached).
- **Skip / Fail:** Transitions `SCHEDULED` -> `SKIPPED` or `FAILED` with optional notes/reason without creating any transaction.
- **Pause / Resume / Cancel:**
  - `PAUSE`: Stops future schedule generation while preserving history.
  - `RESUME`: Restores `ACTIVE` status and idempotently generates missing future installments.
  - `CANCEL`: Marks `CANCELLED`, clears `next_installment_date`, and preserves all historical transactions.

## 5. NAV Management

- Mutual fund NAVs are stored in `market_data.MarketPrice` (`currency = INR`) with uniqueness enforced on `(scheme.asset, nav_date)`.
- Supports manual entry (`POST /api/mutual-funds/{id}/nav/`) and two-step CSV import (`scheme_code, nav_date, nav, source`).
- Missing NAVs are never fabricated; holdings without a stored NAV display `"Missing NAV"` / `"Unavailable"`.

## 6. Known Limitations

- Only `MONTHLY` SIP frequency is active in Step 4 (`WEEKLY` and `QUARTERLY` are modeled for future support).
- External NAV feeds (AMFI / MFAPI) and automated background sync belong to Step 6.
