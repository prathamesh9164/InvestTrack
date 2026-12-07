from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from assets.models import Asset
from market_data.models import MarketPrice
from mutual_funds.services import create_mutual_fund_scheme
from sip.models import SIPPlan
from sip.services import create_sip_plan
from transactions.services import create_transaction


@override_settings(
    APP_ACCESS_SECRET="super-secret-passcode",
    CRON_SECRET="cron-secret-value",
    UPSTOX_ANALYTICS_TOKEN="",
)
class SecurityCronAndCommandsTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def test_single_user_passcode_session_auth_flow(self):
        # 1. Anonymous user blocked from financial endpoints
        self.assertEqual(self.client.get("/api/portfolio/summary/").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get("/api/transactions/").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get("/api/reports/").status_code, status.HTTP_403_FORBIDDEN)

        # 2. Auth status reports unauthenticated
        st = self.client.get("/api/auth/status/")
        self.assertEqual(st.status_code, status.HTTP_200_OK)
        self.assertFalse(st.data["authenticated"])
        self.assertTrue(st.data["auth_required"])

        # 3. Wrong passcode rejected
        bad = self.client.post("/api/auth/login/", {"passcode": "wrong"}, format="json")
        self.assertEqual(bad.status_code, status.HTTP_403_FORBIDDEN)

        # 4. Valid passcode unlocks session
        ok = self.client.post(
            "/api/auth/login/",
            {"passcode": "super-secret-passcode"},
            format="json",
        )
        self.assertEqual(ok.status_code, status.HTTP_200_OK)
        self.assertTrue(ok.data["authenticated"])

        # 5. Authenticated session can access financial endpoints and status reports authenticated=True
        self.assertEqual(self.client.get("/api/portfolio/summary/").status_code, status.HTTP_200_OK)
        st_ok = self.client.get("/api/auth/status/")
        self.assertEqual(st_ok.status_code, status.HTTP_200_OK)
        self.assertTrue(st_ok.data["authenticated"])

        # 6. Logout revokes access and status reports authenticated=False
        logout_res = self.client.post("/api/auth/logout/")
        self.assertEqual(logout_res.status_code, status.HTTP_200_OK)
        self.assertFalse(logout_res.data["authenticated"])
        self.assertEqual(self.client.get("/api/portfolio/summary/").status_code, status.HTTP_403_FORBIDDEN)
        st_after = self.client.get("/api/auth/status/")
        self.assertFalse(st_after.data["authenticated"])

        # 7. Session expiry revokes access
        self.client.post(
            "/api/auth/login/",
            {"passcode": "super-secret-passcode"},
            format="json",
        )
        self.assertEqual(self.client.get("/api/portfolio/summary/").status_code, status.HTTP_200_OK)
        session = self.client.session
        session.flush()
        self.assertEqual(self.client.get("/api/portfolio/summary/").status_code, status.HTTP_403_FORBIDDEN)
        st_expired = self.client.get("/api/auth/status/")
        self.assertFalse(st_expired.data["authenticated"])

    def test_drf_session_auth_only_and_admin_disabled_when_debug_false(self):
        import importlib
        from django.conf import settings
        from django.urls import clear_url_caches, resolve, Resolver404
        import config.urls as root_urls

        self.assertEqual(
            settings.REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"],
            ["rest_framework.authentication.SessionAuthentication"],
        )

        # Basic auth header is ignored / rejected
        basic_client = APIClient()
        basic_client.credentials(HTTP_AUTHORIZATION="Basic YWRtaW46YWRtaW4=")
        self.assertEqual(
            basic_client.get("/api/portfolio/summary/").status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Admin route is not registered when DEBUG=False
        with override_settings(DEBUG=False):
            importlib.reload(root_urls)
            clear_url_caches()
            with self.assertRaises(Resolver404):
                resolve("/admin/")
        importlib.reload(root_urls)
        clear_url_caches()

    def test_cron_secret_protection_and_execution(self):
        # Missing or wrong CRON_SECRET rejected
        self.assertEqual(
            self.client.post("/api/cron/generate-sip-installments/").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post(
                "/api/cron/generate-sip-installments/",
                HTTP_X_CRON_SECRET="wrong",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Valid CRON_SECRET succeeds
        res = self.client.post(
            "/api/cron/generate-sip-installments/",
            HTTP_X_CRON_SECRET="cron-secret-value",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["job"], "generate-sip-installments")

    @patch("market_data.services.exchange_rate_service.FrankfurterProvider.get_latest_rate")
    def test_management_commands_idempotency(self, mock_fx):
        from market_data.providers.base import NormalizedExchangeRate

        mock_fx.return_value = NormalizedExchangeRate(
            base_currency="USD",
            quote_currency="INR",
            rate_date=date(2026, 2, 10),
            exchange_rate=Decimal("86.000000"),
        )
        call_command("sync_exchange_rates")
        call_command("sync_indian_stocks")

        scheme = create_mutual_fund_scheme(
            scheme_name="Nifty Index Direct",
            scheme_code="120716",
            fund_house="UTI",
        )
        create_sip_plan(
            scheme=scheme,
            name="Test SIP",
            monthly_amount=Decimal("2000.00"),
            start_date=date(2026, 1, 1),
            installment_day=10,
            horizon_months=2,
        )
        call_command("generate_sip_installments", horizon=2)

        asset = Asset.objects.create(
            name="TCS",
            asset_type=Asset.AssetType.STOCK,
            market=Asset.Market.INDIA,
            exchange="NSE",
            symbol="TCS",
            currency=Asset.Currency.INR,
        )
        create_transaction(
            {
                "asset": asset,
                "transaction_type": "BUY",
                "transaction_date": date(2026, 1, 1),
                "quantity": Decimal("5"),
                "unit_price": Decimal("3000"),
                "currency": "INR",
                "exchange_rate_to_inr": Decimal("1"),
            }
        )
        MarketPrice.objects.create(
            asset=asset,
            price_date=date.today(),
            price=Decimal("3200"),
            currency="INR",
            data_source="UPSTOX",
        )
        call_command("generate_daily_snapshot")
        call_command("generate_daily_snapshot")  # idempotent
        self.assertEqual(SIPPlan.objects.count(), 1)
