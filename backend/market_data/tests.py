from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

import requests
from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from assets.models import Asset
from market_data.models import ExchangeRate, MarketDataSyncLog, MarketPrice
from market_data.providers.base import ProviderError
from market_data.providers.frankfurter_provider import FrankfurterProvider
from market_data.providers.massive_provider import MassiveProvider
from market_data.providers.mfapi_provider import MFapiProvider
from market_data.providers.upstox_provider import UpstoxProvider
from market_data.services.exchange_rate_service import sync_usd_inr_rate
from market_data.services.market_data_validation import is_price_stale
from market_data.services.nav_sync_service import sync_mutual_fund_navs
from market_data.services.stock_price_service import sync_indian_stocks, sync_us_stocks
from mutual_funds.services import create_mutual_fund_scheme
from portfolio.services import get_holding_detail
from transactions.services import create_transaction


def _mock_response(status_code=200, json_data=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data if json_data is not None else {}
    return resp


@override_settings(
    INVESTTRACK_API_KEY="test-secret-key",
    UPSTOX_ANALYTICS_TOKEN="upstox-test-token",
    MASSIVE_API_KEY="massive-test-key",
    MARKET_DATA_ENABLED=True,
)
class MarketDataIntegrationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.client.credentials(HTTP_X_API_KEY="test-secret-key")

        self.reliance = Asset.objects.create(
            name="Reliance Industries Ltd",
            asset_type=Asset.AssetType.STOCK,
            market=Asset.Market.INDIA,
            exchange="NSE",
            symbol="RELIANCE",
            currency=Asset.Currency.INR,
            external_identifier="NSE_EQ|INE002A01018",
        )
        self.aapl = Asset.objects.create(
            name="Apple Inc",
            asset_type=Asset.AssetType.STOCK,
            market=Asset.Market.US,
            exchange="NASDAQ",
            symbol="AAPL",
            currency=Asset.Currency.USD,
            external_identifier="AAPL",
        )
        self.scheme = create_mutual_fund_scheme(
            scheme_name="Parag Parikh Flexi Cap Direct Growth",
            scheme_code="122639",
            fund_house="PPFAS Mutual Fund",
        )

    @patch("market_data.providers.base.requests.request")
    def test_upstox_auth_failure_and_quote_candle_parsing(self, mock_req):
        # 1. Auth failure (401)
        mock_req.return_value = _mock_response(401, {"status": "error"})
        with self.assertRaises(ProviderError) as ctx:
            UpstoxProvider().get_quotes(["NSE_EQ|INE002A01018"])
        self.assertEqual(ctx.exception.code, "AUTH_ERROR")

        # 2. Quote parsing
        mock_req.return_value = _mock_response(
            200,
            {
                "status": "success",
                "data": {
                    "NSE_EQ:RELIANCE": {
                        "instrument_token": "NSE_EQ|INE002A01018",
                        "last_price": 2950.55,
                        "timestamp": "2026-02-10T15:30:00+05:30",
                    }
                },
            },
        )
        quotes = UpstoxProvider().get_quotes(["NSE_EQ|INE002A01018"])
        self.assertEqual(len(quotes), 1)
        self.assertEqual(quotes[0].price, Decimal("2950.55"))
        self.assertEqual(quotes[0].price_date, date(2026, 2, 10))

        # 3. V3 Historical candle parsing
        mock_req.return_value = _mock_response(
            200,
            {
                "status": "success",
                "data": {
                    "candles": [
                        ["2026-02-09T00:00:00+05:30", 2900, 2940, 2890, 2930.25, 100000, 0]
                    ]
                },
            },
        )
        candles = UpstoxProvider().get_historical_candles(
            "NSE_EQ|INE002A01018", date(2026, 2, 1), date(2026, 2, 10)
        )
        self.assertEqual(len(candles), 1)
        self.assertEqual(candles[0].price, Decimal("2930.25"))
        self.assertEqual(candles[0].data_type, "END_OF_DAY")

    @patch("market_data.providers.base.time.sleep", return_value=None)
    @patch("market_data.providers.base.requests.request")
    def test_massive_aggregates_auth_and_rate_limit_retries(self, mock_req, _mock_sleep):
        # 4. Daily aggregate parsing
        mock_req.return_value = _mock_response(
            200,
            {"results": [{"c": 232.45, "t": 1770681600000}]},
        )
        bars = MassiveProvider().get_daily_aggregates("AAPL", date(2026, 2, 1), date(2026, 2, 10))
        self.assertEqual(len(bars), 1)
        self.assertEqual(bars[0].price, Decimal("232.45"))
        self.assertEqual(bars[0].data_type, "END_OF_DAY")

        # 5. API key failure (403)
        mock_req.return_value = _mock_response(403, {})
        with self.assertRaises(ProviderError) as ctx_auth:
            MassiveProvider().get_previous_close("AAPL")
        self.assertEqual(ctx_auth.exception.code, "AUTH_ERROR")

        # 6. Rate limit (429) with bounded retries
        mock_req.return_value = _mock_response(429, {})
        with self.assertRaises(ProviderError) as ctx_rate:
            MassiveProvider(max_retries=2).get_previous_close("AAPL")
        self.assertEqual(ctx_rate.exception.code, "RATE_LIMIT")
        self.assertEqual(mock_req.call_count, 5)  # 1 + 1 + 3 attempts

    @patch("market_data.providers.base.requests.request")
    def test_mfapi_search_nav_and_dd_mm_yyyy_parsing(self, mock_req):
        mock_req.return_value = _mock_response(
            200,
            [{"schemeCode": 122639, "schemeName": "Parag Parikh Flexi Cap Fund"}],
        )
        found = MFapiProvider().search_schemes("Parag Parikh")
        self.assertEqual(found[0]["scheme_code"], "122639")

        mock_req.return_value = _mock_response(
            200,
            {
                "meta": {"scheme_code": 122639, "scheme_name": "Parag Parikh Flexi Cap Fund"},
                "data": [{"date": "10-02-2026", "nav": "84.1234"}],
            },
        )
        latest = MFapiProvider().get_latest_nav("122639")
        self.assertEqual(latest.nav_date, date(2026, 2, 10))
        self.assertEqual(latest.nav, Decimal("84.1234"))

    @patch("market_data.providers.base.requests.request")
    def test_frankfurter_parsing_and_missing_rate(self, mock_req):
        mock_req.return_value = _mock_response(
            200, {"base": "USD", "date": "2026-02-10", "rates": {"INR": 86.45}}
        )
        fx = FrankfurterProvider().get_latest_rate()
        self.assertEqual(fx.exchange_rate, Decimal("86.45"))
        self.assertEqual(fx.rate_date, date(2026, 2, 10))

        # Missing quote rate
        mock_req.return_value = _mock_response(
            200, {"base": "USD", "date": "2026-02-10", "rates": {}}
        )
        with self.assertRaises(ProviderError) as ctx:
            FrankfurterProvider().get_latest_rate()
        self.assertEqual(ctx.exception.code, "MISSING_RATE")

    @patch("market_data.providers.base.time.sleep", return_value=None)
    @patch("market_data.providers.base.requests.request")
    def test_timeout_and_unavailable_retry_behavior(self, mock_req, _mock_sleep):
        mock_req.side_effect = requests.Timeout("timed out")
        with self.assertRaises(ProviderError) as ctx:
            FrankfurterProvider(max_retries=1).get_latest_rate()
        self.assertEqual(ctx.exception.code, "TIMEOUT")
        self.assertEqual(mock_req.call_count, 2)

        mock_req.side_effect = requests.ConnectionError("unreachable")
        with self.assertRaises(ProviderError) as ctx2:
            FrankfurterProvider(max_retries=1).get_latest_rate()
        self.assertEqual(ctx2.exception.code, "UNAVAILABLE")

    @patch("market_data.providers.base.requests.request")
    def test_sync_idempotency_invalid_rejection_and_portfolio_refresh(self, mock_req):
        # Historical purchase at FX 80.00
        create_transaction(
            {
                "asset": self.aapl,
                "transaction_type": "BUY",
                "transaction_date": date(2026, 1, 5),
                "quantity": Decimal("2"),
                "unit_price": Decimal("100.00"),
                "currency": "USD",
                "exchange_rate_to_inr": Decimal("80.000000"),
            }
        )

        # Sync invalid negative price -> rejected
        mock_req.return_value = _mock_response(
            200, {"results": [{"c": -50, "t": 1770681600000}]}
        )
        bad_log = sync_us_stocks()
        self.assertEqual(bad_log.status, MarketDataSyncLog.Status.FAILED)
        self.assertEqual(MarketPrice.objects.filter(asset=self.aapl).count(), 0)

        # Sync valid US price ($150) twice -> idempotent (1 row, 1st inserted, 2nd updated)
        mock_req.return_value = _mock_response(
            200, {"results": [{"c": 150.0, "t": 1770681600000}]}
        )
        log1 = sync_us_stocks()
        log2 = sync_us_stocks()
        self.assertEqual(log1.records_inserted, 1)
        self.assertEqual(log2.records_updated, 1)
        self.assertEqual(MarketPrice.objects.filter(asset=self.aapl).count(), 1)

        # Sync USD/INR rate (86.00) -> updates current INR valuation without altering historical cost basis (16000)
        mock_req.return_value = _mock_response(
            200, {"base": "USD", "date": "2026-02-10", "rates": {"INR": 86.0}}
        )
        fx_log = sync_usd_inr_rate()
        self.assertEqual(fx_log.status, MarketDataSyncLog.Status.SUCCESS)
        self.assertEqual(ExchangeRate.objects.count(), 1)

        # Sync MF NAV
        mock_req.return_value = _mock_response(
            200,
            {
                "meta": {"scheme_code": "122639", "scheme_name": "Parag Parikh Flexi Cap"},
                "data": [{"date": "10-02-2026", "nav": "85.00"}],
            },
        )
        mf_log = sync_mutual_fund_navs()
        self.assertEqual(mf_log.status, MarketDataSyncLog.Status.SUCCESS)
        self.assertEqual(MarketPrice.objects.filter(asset=self.scheme.asset).count(), 1)

        # Portfolio engine reflects updated valuation while preserving historical INR cost basis
        detail = get_holding_detail(self.aapl.id)
        self.assertEqual(detail["holding"]["remaining_cost_basis_inr"], "16000.00")
        self.assertEqual(detail["holding"]["inr_valuation"]["market_value_inr"], "25800.00")

    def test_stale_price_detection_and_unconfigured_provider(self):
        old_date = date.today() - timedelta(days=10)
        self.assertTrue(is_price_stale(old_date, "INDIA"))
        self.assertFalse(is_price_stale(date.today(), "INDIA"))

        with override_settings(UPSTOX_ANALYTICS_TOKEN=""):
            log = sync_indian_stocks()
            self.assertEqual(log.status, MarketDataSyncLog.Status.NOT_CONFIGURED)

    @patch("market_data.views.sync_indian_stocks_task.delay")
    def test_api_endpoints_and_security(self, mock_delay):
        mock_res = MagicMock()
        mock_res.id = "celery-task-123"
        mock_delay.return_value = mock_res

        # Unauthenticated request rejected
        anon = APIClient()
        self.assertEqual(anon.get("/api/market-data/status/").status_code, status.HTTP_403_FORBIDDEN)

        # Authenticated status & sync enqueue
        st = self.client.get("/api/market-data/status/")
        self.assertEqual(st.status_code, status.HTTP_200_OK)
        self.assertEqual(len(st.data["providers"]), 4)

        sync_res = self.client.post("/api/market-data/sync/india/")
        self.assertEqual(sync_res.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(sync_res.data["task_id"], "celery-task-123")
