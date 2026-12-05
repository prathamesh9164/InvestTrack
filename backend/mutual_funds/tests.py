from datetime import date
from decimal import Decimal

from django.core.cache import cache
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
        cache.clear()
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

    def test_amc_statement_csv_calculated_nav_discrepancy_and_validation(self):
        scheme = self._create_scheme("120716", "UTI Nifty 50 Index Direct Growth").data
        csv_body = (
            "AMC Name,Scheme Code,Folio Number,Txn Date,Txn Type,Amount,Units,NAV,Ref No\n"
            "UTI,120716,F123,2024-01-15,SIP Purchase,5000.00,47.619048,,REF001\n"
            "UTI,120716,F123,2024-02-15,SIP Purchase,5000.00,45.000000,100.000000,REF002\n"
            "UTI,120716,F123,2024-03-15,SIP Purchase,0,10.000000,,REF003\n"
            "UTI,120716,F123,2024-04-15,SIP Purchase,5000.00,-5.000000,,REF004\n"
        )
        uploaded = SimpleUploadedFile("cams_stmt.csv", csv_body.encode("utf-8"), content_type="text/csv")
        preview = self.client.post(
            "/api/mutual-funds/statement/preview/",
            {"file": uploaded},
            format="multipart",
        )
        self.assertEqual(preview.status_code, status.HTTP_200_OK)
        self.assertEqual(preview.data["summary"]["total_rows"], 4)
        self.assertEqual(preview.data["summary"]["invalid_count"], 2)
        self.assertEqual(preview.data["summary"]["discrepancy_count"], 1)

        r1, r2, r3, r4 = preview.data["rows"]
        # Row 1: NAV missing -> calculated as 5000 / 47.619048 = 104.999999
        self.assertEqual(r1["nav_source"], "CALCULATED_FROM_UNITS")
        self.assertEqual(r1["calculated_nav"], "104.999999")
        self.assertEqual(r1["effective_nav"], "104.999999")
        # Row 2: Statement NAV preserved (100.000000) and discrepancy flagged vs 111.111111
        self.assertEqual(r2["nav_source"], "STATEMENT_NAV")
        self.assertEqual(r2["effective_nav"], "100.000000")
        self.assertEqual(r2["calculated_nav"], "111.111111")
        self.assertIsNotNone(r2["discrepancy_warning"])
        # Row 3 & 4: zero/negative rejected
        self.assertEqual(r3["match_status"], "INVALID")
        self.assertEqual(r4["match_status"], "INVALID")

        # Confirm valid rows (skipping invalid)
        confirm = self.client.post(
            "/api/mutual-funds/statement/confirm/",
            {
                "filename": preview.data["filename"],
                "file_type": preview.data["file_type"],
                "file_hash": preview.data["file_hash"],
                "items": [
                    {
                        "action": "IMPORT",
                        "scheme_id": r1["scheme_id"],
                        "transaction_date": r1["transaction_date"],
                        "transaction_type": r1["transaction_type"],
                        "investment_amount": r1["investment_amount"],
                        "units_allotted": r1["units_allotted"],
                        "effective_nav": r1["effective_nav"],
                        "nav_source": r1["nav_source"],
                        "folio_number": r1["folio_number"],
                        "reference_number": r1["reference_number"],
                    },
                    {
                        "action": "IMPORT",
                        "scheme_id": r2["scheme_id"],
                        "transaction_date": r2["transaction_date"],
                        "transaction_type": r2["transaction_type"],
                        "investment_amount": r2["investment_amount"],
                        "units_allotted": r2["units_allotted"],
                        "effective_nav": r2["effective_nav"],
                        "nav_source": r2["nav_source"],
                        "folio_number": r2["folio_number"],
                        "reference_number": r2["reference_number"],
                    },
                ],
            },
            format="json",
        )
        self.assertEqual(confirm.status_code, status.HTTP_201_CREATED)
        self.assertEqual(confirm.data["imported_count"], 2)

        # MarketPrice provenance stored as CALCULATED_FROM_UNITS for row 1
        self.assertTrue(
            MarketPrice.objects.filter(
                asset_id=scheme["asset_id"],
                price_date=date(2024, 1, 15),
                data_source="CALCULATED_FROM_UNITS",
                price=Decimal("104.999999"),
            ).exists()
        )

        # Portfolio WAC & holdings updated
        holding = get_holding_detail(scheme["asset_id"])["holding"]
        self.assertEqual(holding["quantity"], "92.619048")

        # Idempotent re-confirm skips duplicates
        reconfirm = self.client.post(
            "/api/mutual-funds/statement/confirm/",
            {
                "filename": preview.data["filename"],
                "file_type": preview.data["file_type"],
                "file_hash": preview.data["file_hash"],
                "items": [
                    {
                        "action": "IMPORT",
                        "scheme_id": r1["scheme_id"],
                        "transaction_date": r1["transaction_date"],
                        "transaction_type": r1["transaction_type"],
                        "investment_amount": r1["investment_amount"],
                        "units_allotted": r1["units_allotted"],
                        "effective_nav": r1["effective_nav"],
                        "nav_source": r1["nav_source"],
                        "folio_number": r1["folio_number"],
                        "reference_number": r1["reference_number"],
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(reconfirm.status_code, status.HTTP_201_CREATED)
        self.assertEqual(reconfirm.data["imported_count"], 0)
        self.assertEqual(reconfirm.data["duplicate_skipped_count"], 1)

    def test_amc_statement_xlsx_column_mapping_sip_reconciliation_and_rollback(self):
        import io
        import openpyxl
        import json
        from sip.models import SIPInstallment

        scheme = self._create_scheme("120503", "Axis Bluechip Direct Growth").data
        # Create an active SIP starting in Jan 2024
        sip_res = self.client.post(
            "/api/sips/",
            {
                "scheme_id": scheme["id"],
                "name": "Axis SIP",
                "monthly_amount": "3000.00",
                "start_date": "2024-01-01",
                "end_date": "2024-02-28",
                "installment_day": 10,
            },
            format="json",
        )
        self.assertEqual(sip_res.status_code, status.HTTP_201_CREATED)
        plan_id = sip_res.data["id"]

        # Build an XLSX with custom column names
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Fund", "Code", "Dt", "Particulars", "Debit", "Qty", "OrderRef"])
        ws.append(["Axis Bluechip Direct Growth", "120503", "2024-01-10", "SIP", 3000, 60, "ORD-1"])
        # Duplicate row inside same file
        ws.append(["Axis Bluechip Direct Growth", "120503", "2024-01-10", "SIP", 3000, 60, "ORD-1"])
        buf = io.BytesIO()
        wb.save(buf)

        mapping = {
            "scheme_name": "Fund",
            "scheme_code": "Code",
            "transaction_date": "Dt",
            "transaction_type": "Particulars",
            "investment_amount": "Debit",
            "units_allotted": "Qty",
            "reference_number": "OrderRef",
        }
        uploaded = SimpleUploadedFile(
            "kfintech.xlsx",
            buf.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        preview = self.client.post(
            "/api/mutual-funds/statement/preview/",
            {"file": uploaded, "column_mapping": json.dumps(mapping)},
            format="multipart",
        )
        self.assertEqual(preview.status_code, status.HTTP_200_OK)
        self.assertEqual(preview.data["summary"]["matched_sip_count"], 1)
        self.assertEqual(preview.data["summary"]["duplicate_count"], 1)
        # Feb 2024 installment remains unmatched & missing
        self.assertEqual(preview.data["summary"]["missing_historical_sip_count"], 1)

        r1 = preview.data["rows"][0]
        self.assertEqual(r1["calculated_nav"], "50.000000")
        self.assertEqual(r1["match_status"], "MATCHED_SIP_INSTALLMENT")

        # Partial failure / atomic rollback test: row 1 valid + row 2 invalid scheme_id
        bad_confirm = self.client.post(
            "/api/mutual-funds/statement/confirm/",
            {
                "filename": "kfintech.xlsx",
                "file_type": "EXCEL",
                "file_hash": preview.data["file_hash"],
                "items": [
                    {
                        "action": "IMPORT",
                        "scheme_id": r1["scheme_id"],
                        "transaction_date": r1["transaction_date"],
                        "transaction_type": "BUY",
                        "investment_amount": r1["investment_amount"],
                        "units_allotted": r1["units_allotted"],
                        "effective_nav": r1["effective_nav"],
                        "nav_source": r1["nav_source"],
                        "reference_number": r1["reference_number"],
                        "matched_installment_id": r1["matched_installment_id"],
                    },
                    {
                        "action": "IMPORT",
                        "scheme_id": "00000000-0000-0000-0000-000000000000",
                        "transaction_date": "2024-02-10",
                        "transaction_type": "BUY",
                        "investment_amount": "3000.00",
                        "units_allotted": "50.000000",
                    },
                ],
            },
            format="json",
        )
        self.assertEqual(bad_confirm.status_code, status.HTTP_400_BAD_REQUEST)
        # Atomic rollback ensured 0 transactions and SIP installment still SCHEDULED
        self.assertEqual(Transaction.objects.filter(asset_id=scheme["asset_id"]).count(), 0)
        self.assertEqual(
            SIPInstallment.objects.filter(sip_plan_id=plan_id, status="EXECUTED").count(), 0
        )

        # Valid confirm reconciles Jan 2024 SIP installment, leaves Feb 2024 SCHEDULED
        ok_confirm = self.client.post(
            "/api/mutual-funds/statement/confirm/",
            {
                "filename": "kfintech.xlsx",
                "file_type": "EXCEL",
                "file_hash": preview.data["file_hash"],
                "items": [
                    {
                        "action": "IMPORT",
                        "scheme_id": r1["scheme_id"],
                        "transaction_date": r1["transaction_date"],
                        "transaction_type": "BUY",
                        "investment_amount": r1["investment_amount"],
                        "units_allotted": r1["units_allotted"],
                        "effective_nav": r1["effective_nav"],
                        "nav_source": r1["nav_source"],
                        "reference_number": r1["reference_number"],
                        "matched_installment_id": r1["matched_installment_id"],
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(ok_confirm.status_code, status.HTTP_201_CREATED)
        self.assertEqual(ok_confirm.data["matched_sip_executed_count"], 1)
        self.assertEqual(
            SIPInstallment.objects.filter(sip_plan_id=plan_id, status="EXECUTED").count(), 1
        )
        self.assertEqual(
            SIPInstallment.objects.filter(sip_plan_id=plan_id, status="SCHEDULED").count(), 1
        )

    def test_amc_statement_pdf_extraction(self):
        from fpdf import FPDF

        scheme = self._create_scheme("119551", "Parag Parikh Flexi Cap Direct Growth").data
        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Helvetica", size=10)
        pdf.cell(0, 8, "AMC: PPFAS Mutual Fund", ln=1)
        pdf.cell(0, 8, "Scheme: Parag Parikh Flexi Cap Direct Growth", ln=1)
        pdf.cell(0, 8, "Folio No: 99887766", ln=1)
        pdf.cell(0, 8, "2024-05-10 | Parag Parikh Flexi Cap Direct Growth | SIP Purchase | 10000.00 | 125.000000 |", ln=1)
        pdf_bytes = bytes(pdf.output())

        uploaded = SimpleUploadedFile("ppfas.pdf", pdf_bytes, content_type="application/pdf")
        preview = self.client.post(
            "/api/mutual-funds/statement/preview/",
            {"file": uploaded},
            format="multipart",
        )
        self.assertEqual(preview.status_code, status.HTTP_200_OK)
        self.assertEqual(preview.data["file_type"], "PDF")
        self.assertEqual(preview.data["summary"]["total_rows"], 1)
        row = preview.data["rows"][0]
        self.assertEqual(row["scheme_id"], scheme["id"])
        self.assertEqual(row["calculated_nav"], "80.000000")
        self.assertEqual(row["nav_source"], "CALCULATED_FROM_UNITS")

    def test_upload_limits_malformed_files_and_ambiguous_pdf_alignment(self):
        from mutual_funds.statement_import_service import MAX_STATEMENT_BYTES, MAX_STATEMENT_ROWS

        self._create_scheme("120716", "UTI Nifty 50 Index Direct Growth")

        # 1. File > 10 MB rejected
        oversized = SimpleUploadedFile("big.csv", b"a" * (MAX_STATEMENT_BYTES + 1), content_type="text/csv")
        res_big = self.client.post("/api/mutual-funds/statement/preview/", {"file": oversized}, format="multipart")
        self.assertEqual(res_big.status_code, status.HTTP_400_BAD_REQUEST)

        # 2. > 5000 rows rejected
        header = "Scheme Code,Txn Date,Txn Type,Amount,Units\n"
        row_line = "120716,2024-01-15,BUY,1000,10\n"
        many_rows = (header + row_line * (MAX_STATEMENT_ROWS + 1)).encode("utf-8")
        res_many = self.client.post(
            "/api/mutual-funds/statement/preview/",
            {"file": SimpleUploadedFile("many.csv", many_rows, content_type="text/csv")},
            format="multipart",
        )
        self.assertEqual(res_many.status_code, status.HTTP_400_BAD_REQUEST)

        # 3. Malformed / magic-byte mismatched XLSX, PDF, and binary CSV rejected
        bad_xlsx = SimpleUploadedFile("fake.xlsx", b"not-a-zip-file", content_type="application/octet-stream")
        self.assertEqual(
            self.client.post("/api/mutual-funds/statement/preview/", {"file": bad_xlsx}, format="multipart").status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        bad_pdf = SimpleUploadedFile("fake.pdf", b"not-a-pdf", content_type="application/pdf")
        self.assertEqual(
            self.client.post("/api/mutual-funds/statement/preview/", {"file": bad_pdf}, format="multipart").status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        binary_csv = SimpleUploadedFile("bin.csv", b"%PDF-1.4\x00binary", content_type="text/csv")
        self.assertEqual(
            self.client.post("/api/mutual-funds/statement/preview/", {"file": binary_csv}, format="multipart").status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        # 4. Ambiguous multi-column PDF row rejected while valid pipe row in same PDF is preserved
        from fpdf import FPDF

        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Helvetica", size=10)
        pdf.cell(0, 8, "Scheme: UTI Nifty 50 Index Direct Growth", ln=1)
        pdf.cell(0, 8, "2024-05-10 | UTI Nifty 50 Index Direct Growth | SIP | 5000.00 | 50.000000", ln=1)
        pdf.cell(0, 8, "2024-05-15   SIP   5000.00   50.00   100.00   150.00", ln=1)
        res_pdf = self.client.post(
            "/api/mutual-funds/statement/preview/",
            {"file": SimpleUploadedFile("mixed.pdf", bytes(pdf.output()), content_type="application/pdf")},
            format="multipart",
        )
        self.assertEqual(res_pdf.status_code, status.HTTP_200_OK)
        self.assertEqual(res_pdf.data["summary"]["total_rows"], 2)
        self.assertEqual(res_pdf.data["rows"][0]["match_status"], "UNMATCHED_NEW_TX")
        self.assertEqual(res_pdf.data["rows"][1]["match_status"], "INVALID")

    def test_exact_ref_multiple_sips_manual_vs_sip_nav_precedence_and_edge_cases(self):
        import json
        from datetime import date as dt_date
        from portfolio.models import PortfolioSnapshot
        from analytics.services import generate_daily_snapshot
        from mutual_funds.statement_import_service import confirm_amc_statement_import
        from sip.reconciliation_service import match_nav_for_date

        s1 = self._create_scheme("120716", "Alpha Nifty 50 Direct Growth").data
        s2 = self._create_scheme("130717", "Alpha Nifty 50 Regular Growth").data

        # 1. Ambiguous scheme matching (2 schemes match "Alpha Nifty 50") & parenthesized negative
        csv_ambig = (
            "Scheme Name,Txn Date,Txn Type,Amount,Units,Ref No\n"
            "Alpha Nifty 50,2024-01-10,BUY,(500.00),10,REF10\n"
        )
        res_ambig = self.client.post(
            "/api/mutual-funds/statement/preview/",
            {"file": SimpleUploadedFile("ambig.csv", csv_ambig.encode(), content_type="text/csv")},
            format="multipart",
        )
        self.assertEqual(res_ambig.status_code, status.HTTP_200_OK)
        row0 = res_ambig.data["rows"][0]
        self.assertEqual(row0["match_status"], "INVALID")
        self.assertTrue(any("Ambiguous scheme name" in e for e in row0["errors"]))
        self.assertTrue(any("greater than zero" in e for e in row0["errors"]))

        # 2. Duplicate column mapping rejected
        dup_map = {"investment_amount": "Amount", "bank_debit_amount": "Amount"}
        res_dup_map = self.client.post(
            "/api/mutual-funds/statement/preview/",
            {
                "file": SimpleUploadedFile("dup_map.csv", csv_ambig.encode(), content_type="text/csv"),
                "column_mapping": json.dumps(dup_map),
            },
            format="multipart",
        )
        self.assertEqual(res_dup_map.status_code, status.HTTP_400_BAD_REQUEST)

        # 3. Exact reference matching: REF10 in DB must NOT block REF1
        self.client.post(
            "/api/mutual-funds/statement/confirm/",
            {
                "filename": "ref10.csv",
                "file_type": "CSV",
                "file_hash": "h1",
                "items": [
                    {
                        "action": "IMPORT",
                        "scheme_id": s1["id"],
                        "transaction_date": "2024-01-10",
                        "transaction_type": "BUY",
                        "investment_amount": "5000.00",
                        "units_allotted": "50.000000",
                        "effective_nav": "100.000000",
                        "nav_source": "STATEMENT_NAV",
                        "reference_number": "REF10",
                    }
                ],
            },
            format="json",
        )
        csv_ref1 = (
            "Scheme Code,Txn Date,Txn Type,Amount,Units,Ref No\n"
            "120716,2024-01-11,BUY,2000.00,20.000000,REF1\n"
        )
        res_ref1 = self.client.post(
            "/api/mutual-funds/statement/preview/",
            {"file": SimpleUploadedFile("ref1.csv", csv_ref1.encode(), content_type="text/csv")},
            format="multipart",
        )
        self.assertEqual(res_ref1.data["rows"][0]["match_status"], "UNMATCHED_NEW_TX")

        # 4. Multiple SIPs under same scheme -> ambiguous SIP match flagged for manual review
        self.client.post(
            "/api/sips/",
            {
                "scheme_id": s2["id"],
                "name": "SIP A",
                "monthly_amount": "3000.00",
                "start_date": "2024-02-01",
                "end_date": "2024-02-28",
                "installment_day": 10,
            },
            format="json",
        )
        self.client.post(
            "/api/sips/",
            {
                "scheme_id": s2["id"],
                "name": "SIP B",
                "monthly_amount": "3000.00",
                "start_date": "2024-02-01",
                "end_date": "2024-02-28",
                "installment_day": 10,
            },
            format="json",
        )
        csv_multi_sip = (
            "Scheme Code,Txn Date,Txn Type,Amount,Units,Ref No\n"
            "130717,2024-02-10,SIP,3000.00,30.000000,MSIP1\n"
        )
        res_multi = self.client.post(
            "/api/mutual-funds/statement/preview/",
            {"file": SimpleUploadedFile("multi.csv", csv_multi_sip.encode(), content_type="text/csv")},
            format="multipart",
        )
        self.assertIn("Ambiguous SIP match", res_multi.data["rows"][0]["discrepancy_warning"])
        self.assertEqual(res_multi.data["rows"][0]["recommended_action"], "SKIP")

        # 5. Manual NAV coexists with MFAPI & STATEMENT_NAV, and precedence is MANUAL > MFAPI > STATEMENT_NAV > CALCULATED_FROM_UNITS
        MarketPrice.objects.create(
            asset_id=s1["asset_id"],
            price_date=dt_date(2024, 3, 1),
            price=Decimal("101.000000"),
            currency="INR",
            data_source="CALCULATED_FROM_UNITS",
            data_status=MarketPrice.DataStatus.VALID,
        )
        MarketPrice.objects.create(
            asset_id=s1["asset_id"],
            price_date=dt_date(2024, 3, 1),
            price=Decimal("102.000000"),
            currency="INR",
            data_source="STATEMENT_NAV",
            data_status=MarketPrice.DataStatus.VALID,
        )
        self.assertEqual(match_nav_for_date(s1["asset_id"], dt_date(2024, 3, 1))["nav_source"], "STATEMENT_NAV")

        MarketPrice.objects.create(
            asset_id=s1["asset_id"],
            price_date=dt_date(2024, 3, 1),
            price=Decimal("103.000000"),
            currency="INR",
            data_source="MFAPI",
            data_status=MarketPrice.DataStatus.VALID,
        )
        self.assertEqual(match_nav_for_date(s1["asset_id"], dt_date(2024, 3, 1))["nav_source"], "MFAPI")

        # add_nav_entry allows MANUAL alongside MFAPI
        manual_res = self.client.post(
            f"/api/mutual-funds/{s1['id']}/nav/",
            {"nav_date": "2024-03-01", "nav": "104.500000", "source": "MANUAL"},
            format="json",
        )
        self.assertEqual(manual_res.status_code, status.HTTP_201_CREATED)
        matched_manual = match_nav_for_date(s1["asset_id"], dt_date(2024, 3, 1))
        self.assertEqual(matched_manual["nav_source"], "MANUAL")
        self.assertEqual(matched_manual["nav"], "104.500000")

        # 6. Snapshot integrity & idempotent confirmation
        generate_daily_snapshot(dt_date(2024, 3, 1))
        snap_before = PortfolioSnapshot.objects.get(snapshot_date=dt_date(2024, 3, 1)).total_cost_basis_inr
        confirm_amc_statement_import(
            filename="idemp.csv",
            file_type="CSV",
            file_hash="h2",
            items=[
                {
                    "action": "IMPORT",
                    "scheme_id": s1["id"],
                    "transaction_date": "2024-01-12",
                    "transaction_type": "BUY",
                    "investment_amount": "1000.00",
                    "units_allotted": "10.000000",
                    "effective_nav": "100.000000",
                    "nav_source": "CALCULATED_FROM_UNITS",
                    "reference_number": "REF-HIST-1",
                }
            ],
        )
        snap_after = PortfolioSnapshot.objects.get(snapshot_date=dt_date(2024, 3, 1)).total_cost_basis_inr
        self.assertEqual(snap_before, snap_after)
