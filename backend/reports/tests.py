import io
from datetime import date
from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase, override_settings
from openpyxl import load_workbook
from pypdf import PdfReader
from rest_framework import status
from rest_framework.test import APIClient

from analytics.services import generate_daily_snapshot
from assets.models import Asset
from market_data.models import ExchangeRate, MarketPrice
from mutual_funds.services import create_mutual_fund_scheme
from sip.services import create_sip_plan, execute_installment
from transactions.services import create_transaction


@override_settings(INVESTTRACK_API_KEY="test-secret-key")
class ReportsAndExportsTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.client.credentials(HTTP_X_API_KEY="test-secret-key")

        self.tcs = Asset.objects.create(
            name="TCS Ltd",
            asset_type=Asset.AssetType.STOCK,
            market=Asset.Market.INDIA,
            exchange="NSE",
            symbol="TCS",
            currency=Asset.Currency.INR,
        )
        self.aapl = Asset.objects.create(
            name="Apple Inc",
            asset_type=Asset.AssetType.STOCK,
            market=Asset.Market.US,
            exchange="NASDAQ",
            symbol="AAPL",
            currency=Asset.Currency.USD,
        )
        self.mf = create_mutual_fund_scheme(
            scheme_name="Parag Parikh Flexi Cap",
            scheme_code="122639",
            fund_house="PPFAS",
        )

    def _seed_sample_data(self):
        create_transaction(
            {
                "asset": self.tcs,
                "transaction_type": "BUY",
                "transaction_date": date(2026, 1, 5),
                "quantity": Decimal("10"),
                "unit_price": Decimal("3000.00"),
                "brokerage": Decimal("10.00"),
                "currency": "INR",
                "exchange_rate_to_inr": Decimal("1.000000"),
            }
        )
        create_transaction(
            {
                "asset": self.tcs,
                "transaction_type": "SELL",
                "transaction_date": date(2026, 1, 20),
                "quantity": Decimal("4"),
                "unit_price": Decimal("3500.00"),
                "brokerage": Decimal("10.00"),
                "currency": "INR",
                "exchange_rate_to_inr": Decimal("1.000000"),
            }
        )
        create_transaction(
            {
                "asset": self.aapl,
                "transaction_type": "BUY",
                "transaction_date": date(2026, 1, 10),
                "quantity": Decimal("2.123456"),
                "unit_price": Decimal("150.00"),
                "currency": "USD",
                "exchange_rate_to_inr": Decimal("82.000000"),
            }
        )
        MarketPrice.objects.create(
            asset=self.tcs, price_date=date(2026, 2, 1), price=Decimal("3600.00"), currency="INR", data_source="UPSTOX"
        )
        MarketPrice.objects.create(
            asset=self.aapl, price_date=date(2026, 2, 1), price=Decimal("160.00"), currency="USD", data_source="MASSIVE"
        )
        ExchangeRate.objects.create(
            base_currency="USD", quote_currency="INR", rate_date=date(2026, 2, 1), exchange_rate=Decimal("85.000000")
        )
        plan = create_sip_plan(
            scheme=self.mf,
            name="Core MF SIP",
            monthly_amount=Decimal("5000.00"),
            start_date=date(2026, 1, 1),
            end_date=date(2026, 2, 28),
            installment_day=10,
        )
        first_inst = plan.installments.order_by("due_date").first()
        execute_installment(
            first_inst,
            execution_date=date(2026, 1, 10),
            actual_amount=Decimal("5000.00"),
            nav=Decimal("50.00"),
        )
        generate_daily_snapshot(snapshot_date=date(2026, 2, 1))

    def test_all_report_endpoints_and_filters(self):
        self._seed_sample_data()

        self.assertEqual(self.client.get("/api/reports/").status_code, status.HTTP_200_OK)
        self.assertEqual(
            self.client.get("/api/reports/portfolio-summary/").status_code,
            status.HTTP_200_OK,
        )

        # Holdings filtered by US market
        us_hold = self.client.get("/api/reports/holdings/?market=US")
        self.assertEqual(us_hold.status_code, status.HTTP_200_OK)
        self.assertEqual(us_hold.data["count"], 1)
        self.assertEqual(us_hold.data["rows"][0]["symbol"], "AAPL")
        self.assertEqual(us_hold.data["rows"][0]["quantity"], "2.123456")

        # Transactions filtered by SELL & date range
        tx_res = self.client.get(
            "/api/reports/transactions/?transaction_type=SELL&start_date=2026-01-15&end_date=2026-01-25"
        )
        self.assertEqual(tx_res.status_code, status.HTTP_200_OK)
        self.assertEqual(tx_res.data["count"], 1)

        # Realized P&L
        rpnl = self.client.get("/api/reports/realized-pnl/")
        self.assertEqual(rpnl.status_code, status.HTTP_200_OK)
        self.assertEqual(rpnl.data["count"], 1)

        # Mutual funds & SIPs (only 1 executed installment counted, scheduled excluded)
        mf_res = self.client.get("/api/reports/mutual-funds/")
        self.assertEqual(mf_res.status_code, status.HTTP_200_OK)
        self.assertEqual(mf_res.data["count"], 1)

        sip_res = self.client.get("/api/reports/sips/")
        self.assertEqual(sip_res.status_code, status.HTTP_200_OK)
        self.assertEqual(sip_res.data["rows"][0]["executed_installments"], 1)
        self.assertEqual(sip_res.data["rows"][0]["pending_installments"], 1)
        self.assertEqual(sip_res.data["rows"][0]["total_invested"], "5000.00")

        # Historical performance
        perf_res = self.client.get("/api/reports/performance/")
        self.assertEqual(perf_res.status_code, status.HTTP_200_OK)
        self.assertEqual(perf_res.data["count"], 1)

    def test_pdf_xlsx_and_csv_exports(self):
        self._seed_sample_data()

        # PDF export
        pdf_res = self.client.post(
            "/api/reports/export/pdf/",
            {"report_type": "holdings"},
            format="json",
        )
        self.assertEqual(pdf_res.status_code, status.HTTP_200_OK)
        self.assertEqual(pdf_res["Content-Type"], "application/pdf")
        reader = PdfReader(io.BytesIO(pdf_res.content))
        self.assertGreaterEqual(len(reader.pages), 1)
        extracted = reader.pages[0].extract_text()
        self.assertIn("TCS", extracted)

        # XLSX export (7 worksheets + decimal preservation)
        xlsx_res = self.client.post(
            "/api/reports/export/excel/",
            {"period": "ALL"},
            format="json",
        )
        self.assertEqual(xlsx_res.status_code, status.HTTP_200_OK)
        wb = load_workbook(io.BytesIO(xlsx_res.content))
        self.assertEqual(
            wb.sheetnames,
            [
                "Portfolio Summary",
                "Holdings",
                "Transactions",
                "Realized P&L",
                "Mutual Funds",
                "SIP Details",
                "Historical Performance",
            ],
        )
        ws_hold = wb["Holdings"]
        self.assertEqual(ws_hold.freeze_panes, "A2")
        symbols = [ws_hold.cell(row=r, column=2).value for r in range(2, ws_hold.max_row + 1)]
        self.assertIn("AAPL", symbols)

        # CSV export (decimal precision + UTF-8 BOM)
        csv_res = self.client.post(
            "/api/reports/export/csv/",
            {"report_type": "transactions", "market": "US"},
            format="json",
        )
        self.assertEqual(csv_res.status_code, status.HTTP_200_OK)
        csv_text = csv_res.content.decode("utf-8")
        self.assertTrue(csv_text.startswith("\ufeff"))
        self.assertIn("2.123456", csv_text)
        self.assertNotIn("TCS", csv_text)

    def test_empty_reports_missing_prices_and_security(self):
        # Empty reports succeed without errors
        self.assertEqual(
            self.client.post("/api/reports/export/pdf/", {"report_type": "holdings"}, format="json").status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.post("/api/reports/export/excel/", {}, format="json").status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.post("/api/reports/export/csv/", {"report_type": "holdings"}, format="json").status_code,
            status.HTTP_200_OK,
        )

        # Unauthenticated access rejected
        anon = APIClient()
        self.assertEqual(anon.get("/api/reports/").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            anon.post("/api/reports/export/pdf/", {"report_type": "holdings"}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_spreadsheet_formula_injection_protection_in_csv_and_xlsx(self):
        from reports.services.csv_export_service import sanitize_spreadsheet_cell

        # Legitimate negative numeric strings remain untouched
        self.assertEqual(sanitize_spreadsheet_cell("-150.25"), "-150.25")
        self.assertEqual(sanitize_spreadsheet_cell(Decimal("-150.25")), Decimal("-150.25"))
        # Dangerous formula prefixes are neutralized
        for payload in ("=CMD|'/C calc'!A0", "+1+1", "-@SUM(A1:A2)", "@HYPERLINK(\"http://evil\")", "\t=1", "\r+1"):
            sanitized = sanitize_spreadsheet_cell(payload)
            self.assertTrue(sanitized.startswith("'"), f"Failed to escape {payload!r}")

        # Create a transaction with malicious imported notes
        create_transaction(
            {
                "asset": self.tcs,
                "transaction_type": "BUY",
                "transaction_date": date(2026, 2, 1),
                "quantity": Decimal("5.000000"),
                "unit_price": Decimal("3500.000000"),
                "currency": "INR",
                "exchange_rate_to_inr": Decimal("1.000000"),
                "notes": "=HYPERLINK(\"http://evil.example\",\"Click\") | Ref: +BADREF",
                "source": "IMPORT",
            }
        )

        csv_res = self.client.post(
            "/api/reports/export/csv/",
            {"report_type": "transactions"},
            format="json",
        )
        self.assertEqual(csv_res.status_code, status.HTTP_200_OK)
        csv_text = csv_res.content.decode("utf-8")
        self.assertIn("'=HYPERLINK(", csv_text)

        xlsx_res = self.client.post("/api/reports/export/excel/", {}, format="json")
        self.assertEqual(xlsx_res.status_code, status.HTTP_200_OK)
        wb = load_workbook(io.BytesIO(xlsx_res.content))
        ws = wb["Transactions"]
        notes_col = [c.value for c in ws[1]].index("Notes") + 1
        found_escaped = any(
            str(ws.cell(row=r, column=notes_col).value).startswith("'=HYPERLINK(")
            for r in range(2, ws.max_row + 1)
        )
        self.assertTrue(found_escaped)
        wb.close()
