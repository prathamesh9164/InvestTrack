from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from market_data.models import MarketPrice
from portfolio.services import get_holding_detail, get_portfolio_summary
from transactions.models import Transaction


@override_settings(INVESTTRACK_API_KEY="test-secret-key")
class MutualFundTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.client.credentials(HTTP_X_API_KEY="test-secret-key")

    def _create_scheme(self, code="122639", name="Parag Parikh Flexi Cap Direct Growth"):
        return self.client.post(
            "/api/mutual-funds/",
            {
                "scheme_name": name,
                "scheme_code": code,
                "isin": f"INF879O{code[:5]}",
                "fund_house": "PPFAS Mutual Fund",
                "category": "EQUITY",
                "plan_type": "DIRECT",
                "option_type": "GROWTH",
                "status": "ACTIVE",
            },
            format="json",
        )

    def test_create_scheme_and_prevent_duplicates(self):
        res = self._create_scheme()
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["scheme_code"], "122639")
        self.assertEqual(res.data["currency"], "INR")

        dup = self._create_scheme()
        self.assertEqual(dup.status_code, status.HTTP_400_BAD_REQUEST)

    def test_lump_sum_purchase_redemption_and_portfolio_integration(self):
        scheme = self._create_scheme().data
        scheme_id = scheme["id"]
        asset_id = scheme["asset_id"]

        # Purchase ₹10,000 at NAV ₹50 -> 200 units
        buy_res = self.client.post(
            f"/api/mutual-funds/{scheme_id}/purchase/",
            {
                "investment_date": "2026-01-05",
                "investment_amount": "10000.00",
                "nav": "50.00",
                "charges": "0",
                "notes": "Initial lump sum",
            },
            format="json",
        )
        self.assertEqual(buy_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(buy_res.data["quantity"]), Decimal("200.000000"))
        self.assertEqual(Transaction.objects.filter(asset_id=asset_id, transaction_type="BUY").count(), 1)

        # Missing NAV state before NAV is entered
        summary_no_nav = get_portfolio_summary()
        self.assertEqual(summary_no_nav["missing_price_count"], 1)
        self.assertEqual(summary_no_nav["valuation_completeness"], "UNAVAILABLE")
        self.assertIsNone(summary_no_nav["current_market_value_inr"])

        # Redemption beyond available units (> 200) must fail
        bad_sell = self.client.post(
            f"/api/mutual-funds/{scheme_id}/redemption/",
            {
                "redemption_date": "2026-01-15",
                "units_redeemed": "250.00",
                "redemption_nav": "60.00",
            },
            format="json",
        )
        self.assertEqual(bad_sell.status_code, status.HTTP_400_BAD_REQUEST)

        # Valid partial redemption of 50 units at NAV ₹60 -> realized P&L = (60-50)*50 = ₹500
        sell_res = self.client.post(
            f"/api/mutual-funds/{scheme_id}/redemption/",
            {
                "redemption_date": "2026-01-15",
                "units_redeemed": "50.00",
                "redemption_nav": "60.00",
                "charges": "0",
            },
            format="json",
        )
        self.assertEqual(sell_res.status_code, status.HTTP_201_CREATED)

        # Add NAV ₹65 -> 150 * 65 = 9750 market value, unrealized = 9750 - 7500 = 2250
        nav_res = self.client.post(
            f"/api/mutual-funds/{scheme_id}/nav/",
            {"nav_date": "2026-01-20", "nav": "65.00", "source": "MANUAL"},
            format="json",
        )
        self.assertEqual(nav_res.status_code, status.HTTP_201_CREATED)

        detail = get_holding_detail(asset_id)
        self.assertEqual(detail["holding"]["quantity"], "150.000000")
        self.assertEqual(detail["holding"]["realized_pnl"], "500.00")
        self.assertEqual(detail["holding"]["current_market_value"], "9750.00")
        self.assertEqual(detail["holding"]["unrealized_pnl"], "2250.00")

    def test_nav_uniqueness_and_csv_import_validation(self):
        scheme = self._create_scheme(code="119551", name="SBI Nifty Index Direct Growth").data
        scheme_id = scheme["id"]

        res1 = self.client.post(
            f"/api/mutual-funds/{scheme_id}/nav/",
            {"nav_date": "2026-02-01", "nav": "180.50", "source": "MANUAL"},
            format="json",
        )
        self.assertEqual(res1.status_code, status.HTTP_201_CREATED)

        # Duplicate NAV for same scheme and date must fail
        dup = self.client.post(
            f"/api/mutual-funds/{scheme_id}/nav/",
            {"nav_date": "2026-02-01", "nav": "181.00", "source": "MANUAL"},
            format="json",
        )
        self.assertEqual(dup.status_code, status.HTTP_400_BAD_REQUEST)

        # CSV import: 1 valid, 1 duplicate (2026-02-01), 1 invalid (negative NAV)
        csv_bytes = (
            "scheme_code,nav_date,nav,source\n"
            "119551,2026-02-02,182.25,CSV_IMPORT\n"
            "119551,2026-02-01,180.50,CSV_IMPORT\n"
            "119551,2026-02-03,-10.00,CSV_IMPORT\n"
        ).encode("utf-8")
        upload = SimpleUploadedFile("navs.csv", csv_bytes, content_type="text/csv")
        preview = self.client.post(
            "/api/mutual-funds/nav/import/preview/",
            {"file": upload},
            format="multipart",
        )
        self.assertEqual(preview.status_code, status.HTTP_200_OK)
        self.assertEqual(preview.data["valid_rows_count"], 1)
        self.assertEqual(preview.data["duplicate_rows_count"], 1)
        self.assertEqual(preview.data["invalid_rows_count"], 1)

        confirm = self.client.post(
            "/api/mutual-funds/nav/import/confirm/",
            {"rows": preview.data["rows"]},
            format="json",
        )
        self.assertEqual(confirm.status_code, status.HTTP_201_CREATED)
        self.assertEqual(confirm.data["imported_count"], 1)
        self.assertEqual(MarketPrice.objects.filter(asset_id=scheme["asset_id"]).count(), 2)
