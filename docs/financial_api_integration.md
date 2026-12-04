# InvestTrack — External Financial Market API Integration

## 1. Overview & Provider Selection

| Asset Class | Provider | Data Type | Auth Required | Documentation |
|---|---|---|---|---|
| Indian Stocks & ETFs (NSE/BSE) | **Upstox API** | Delayed Quote / EOD V3 Candles | Yes (`UPSTOX_ANALYTICS_TOKEN`) | https://upstox.com/developer/api-documentation/ |
| US Stocks & ETFs (NASDAQ/NYSE) | **Massive API** (Stocks Basic Free Plan) | End of Day (EOD) Aggregates | Yes (`MASSIVE_API_KEY`) | https://massive.com/docs/rest |
| Indian Mutual Fund NAVs | **MFapi.in** | Daily EOD NAV | No | https://www.mfapi.in/docs/ |
| USD / INR Reference FX | **Frankfurter API** | Daily Reference Rate | No | https://frankfurter.dev/ |

> **Alternative MF Source:** Official AMFI daily NAV download (`https://www.amfiindia.com/net-asset-value/nav-download`) is documented as an alternative bulk source.

## 2. Credential Setup & Security

Add credentials only to `backend/.env` (never in `frontend/.env.local` or `NEXT_PUBLIC_*` variables):

```env
MARKET_DATA_ENABLED=True
UPSTOX_ANALYTICS_TOKEN=your_upstox_token
MASSIVE_API_KEY=your_massive_api_key
REDIS_URL=redis://127.0.0.1:6379/0
MARKET_DATA_REQUEST_TIMEOUT=10
```

- If `UPSTOX_ANALYTICS_TOKEN` or `MASSIVE_API_KEY` is omitted, that provider reports `NOT_CONFIGURED` without breaking the rest of the application.
- Upstox access tokens expire daily per Upstox OAuth policy; regenerate the token in the Upstox Developer Console, update `UPSTOX_ANALYTICS_TOKEN` in `backend/.env`, and restart the Django/Celery processes.

## 3. Instrument Mapping

- **Indian Stocks/ETFs:** Store the Upstox `instrument_key` (e.g., `NSE_EQ|INE002A01018`) in `Asset.external_identifier`. Ticker symbols alone are never assumed unique.
- **US Stocks/ETFs:** Store the NASDAQ/NYSE ticker (e.g., `AAPL`) in `Asset.external_identifier` (or `Asset.symbol`).
- **Indian Mutual Funds:** Mapped strictly by `MutualFundScheme.scheme_code` (AMFI code, e.g., `122639`), never by approximate name matching.

## 4. Synchronization, Rate Limits & Freshness

- All providers inherit `BaseProviderClient` (`requests`, configurable timeout, bounded exponential-backoff retries on timeouts, HTTP `429`, and `5xx`, immediate failure on HTTP `401`/`403`).
- `MarketPrice` preserves historical dates (`UniqueConstraint(asset, price_date, data_source)`), records `data_type` (`DELAYED`, `END_OF_DAY`, `HISTORICAL`), `provider_timestamp`, and `data_status`.
- `ExchangeRate` stores daily `USD/INR` reference rates without modifying historical `Transaction.exchange_rate_to_inr` values.
- Stale prices (> 4 calendar days old) are flagged in portfolio valuations and the UI.

## 5. Background Processing (Celery + Redis on Windows)

Start Redis, then in separate terminals inside `backend/`:

```bash
# 1. Start Celery worker (solo pool recommended on Windows)
celery -A config worker -l info --pool=solo

# 2. Start Celery Beat scheduler (Asia/Kolkata)
celery -A config beat -l info
```
