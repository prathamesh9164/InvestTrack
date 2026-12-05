import io
from datetime import date
from decimal import Decimal

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from openpyxl import Workbook
from rest_framework import status
from rest_framework.test import APIClient

from assets.models import Asset
from transactions.models import ImportBatch, Transaction, TransactionAudit


@override_settings(INVESTTRACK_API_KEY="test-secret-key")
class TransactionManagementTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.client.credentials(HTTP_X_API_KEY="test-secret-key")
        self.tcs = Asset.objects.create(
            name="Tata Consultancy Services Ltd",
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

    def _buy_payload(self, asset, tx_date="2026-01-10", qty="10", price="100.00"):
        return {
            "asset": str(asset.id),
            "transaction_type": "BUY",
            "transaction_date": tx_date,
            "quantity": qty,
            "unit_price": price,
            "brokerage": "10.00",
            "taxes": "5.00",
            "other_charges": "0.00",
            "currency": asset.currency,
            "exchange_rate_to_inr": "1.000000" if asset.currency == "INR" else "85.000000",
            "notes": "Test buy",
        }

    def test_successful_buy_and_sell_transactions(self):
        buy_res = self.client.post(
            "/api/transactions/",
            self._buy_payload(self.tcs, tx_date="2026-01-10", qty="10", price="4000.00"),
            format="json",
        )
        self.assertEqual(buy_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(buy_res.data["gross_value"], "40000.000000")
        self.assertEqual(buy_res.data["net_value"], "40015.000000")

        sell_res = self.client.post(
            "/api/transactions/",
            {
                **self._buy_payload(self.tcs, tx_date="2026-01-20", qty="4", price="4200.00"),
                "transaction_type": "SELL",
            },
            format="json",
        )
        self.assertEqual(sell_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(sell_res.data["gross_value"], "16800.000000")
        self.assertEqual(sell_res.data["net_value"], "16785.000000")
        self.assertEqual(TransactionAudit.objects.filter(action="CREATE").count(), 2)

    def test_invalid_quantity_price_and_negative_charges(self):
        bad_qty = self.client.post(
            "/api/transactions/",
            self._buy_payload(self.tcs, qty="0"),
            format="json",
        )
        self.assertEqual(bad_qty.status_code, status.HTTP_400_BAD_REQUEST)

        bad_price = self.client.post(
            "/api/transactions/",
            self._buy_payload(self.tcs, price="-10"),
            format="json",
        )
        self.assertEqual(bad_price.status_code, status.HTTP_400_BAD_REQUEST)

        bad_charges = self.client.post(
            "/api/transactions/",
            {**self._buy_payload(self.tcs), "brokerage": "-5.00"},
            format="json",
        )
        self.assertEqual(bad_charges.status_code, status.HTTP_400_BAD_REQUEST)

    def test_insufficient_holdings_and_backdated_transactions(self):
        self.client.post(
            "/api/transactions/",
            self._buy_payload(self.tcs, tx_date="2026-01-15", qty="5", price="4000.00"),
            format="json",
        )

        # Backdated SELL before the BUY must fail
        early_sell = self.client.post(
            "/api/transactions/",
            {
                **self._buy_payload(self.tcs, tx_date="2026-01-10", qty="2", price="4100.00"),
                "transaction_type": "SELL",
            },
            format="json",
        )
        self.assertEqual(early_sell.status_code, status.HTTP_400_BAD_REQUEST)

        # Backdated BUY on 2026-01-05 enables SELL on 2026-01-10
        early_buy = self.client.post(
            "/api/transactions/",
            self._buy_payload(self.tcs, tx_date="2026-01-05", qty="3", price="3900.00"),
            format="json",
        )
        self.assertEqual(early_buy.status_code, status.HTTP_201_CREATED)

        valid_sell = self.client.post(
            "/api/transactions/",
            {
                **self._buy_payload(self.tcs, tx_date="2026-01-10", qty="2", price="4100.00"),
                "transaction_type": "SELL",
            },
            format="json",
        )
        self.assertEqual(valid_sell.status_code, status.HTTP_201_CREATED)

    def test_edit_and_soft_delete_with_audit_and_revalidation(self):
        buy = self.client.post(
            "/api/transactions/",
            self._buy_payload(self.tcs, tx_date="2026-01-05", qty="10", price="3900.00"),
            format="json",
        ).data
        sell = self.client.post(
            "/api/transactions/",
            {
                **self._buy_payload(self.tcs, tx_date="2026-01-10", qty="8", price="4100.00"),
                "transaction_type": "SELL",
            },
            format="json",
        ).data

        # Editing BUY quantity below 8 must fail
        bad_edit = self.client.patch(
            f"/api/transactions/{buy['id']}/",
            {"quantity": "5"},
            format="json",
        )
        self.assertEqual(bad_edit.status_code, status.HTTP_400_BAD_REQUEST)

        # Deleting BUY while SELL depends on it must fail
        bad_delete = self.client.delete(f"/api/transactions/{buy['id']}/")
        self.assertEqual(bad_delete.status_code, status.HTTP_400_BAD_REQUEST)

        # Valid edit on BUY (increasing quantity) records UPDATE audit
        good_edit = self.client.patch(
            f"/api/transactions/{buy['id']}/",
            {"quantity": "12", "notes": "Corrected quantity"},
            format="json",
        )
        self.assertEqual(good_edit.status_code, status.HTTP_200_OK)
        self.assertEqual(
            TransactionAudit.objects.filter(transaction_id=buy["id"], action="UPDATE").count(),
            1,
        )

        # Soft-deleting SELL succeeds and records DELETE audit
        del_sell = self.client.delete(f"/api/transactions/{sell['id']}/")
        self.assertEqual(del_sell.status_code, status.HTTP_204_NO_CONTENT)
        sell_obj = Transaction.objects.get(pk=sell["id"])
        self.assertTrue(sell_obj.is_deleted)
        self.assertIsNotNone(sell_obj.deleted_at)
        self.assertEqual(
            TransactionAudit.objects.filter(transaction_id=sell["id"], action="DELETE").count(),
            1,
        )

    def test_decimal_precision_for_fractional_us_shares(self):
        res = self.client.post(
            "/api/transactions/",
            self._buy_payload(self.aapl, tx_date="2026-01-12", qty="0.123456", price="225.751234"),
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        tx = Transaction.objects.get(pk=res.data["id"])
        self.assertEqual(tx.quantity, Decimal("0.123456"))
        self.assertEqual(tx.unit_price, Decimal("225.751234"))

    def test_csv_import_preview_confirm_duplicate_and_error_report(self):
        csv_body = (
            "asset_name,asset_symbol,asset_category,market,transaction_type,transaction_date,"
            "quantity,unit_price,currency,brokerage,taxes,other_charges,exchange_rate_to_inr,notes\n"
            "Apple Inc,AAPL,STOCK,US,BUY,2026-01-10,2.5,220.00,USD,0,0,0,85.25,Valid US buy\n"
            "Apple Inc,AAPL,STOCK,US,BUY,2026-01-10,2.5,220.00,USD,0,0,0,85.25,Duplicate in file\n"
            "Invalid Row,BAD,STOCK,US,BUY,2026-01-11,-5,100.00,USD,0,0,0,85.25,Negative qty\n"
        ).encode("utf-8")

        upload = SimpleUploadedFile("trades.csv", csv_body, content_type="text/csv")
        preview_res = self.client.post(
            "/api/transactions/import/preview/",
            {"file": upload},
            format="multipart",
        )
        self.assertEqual(preview_res.status_code, status.HTTP_200_OK)
        self.assertEqual(preview_res.data["total_rows"], 3)
        self.assertEqual(preview_res.data["valid_rows_count"], 1)
        self.assertEqual(preview_res.data["duplicate_rows_count"], 1)
        self.assertEqual(preview_res.data["invalid_rows_count"], 1)

        confirm_res = self.client.post(
            "/api/transactions/import/confirm/",
            preview_res.data,
            format="json",
        )
        self.assertEqual(confirm_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(confirm_res.data["successful_rows"], 1)
        self.assertEqual(confirm_res.data["duplicate_rows"], 1)
        self.assertEqual(confirm_res.data["failed_rows"], 1)
        self.assertEqual(len(confirm_res.data["error_report"]), 2)

        batch_id = confirm_res.data["id"]
        detail_res = self.client.get(f"/api/transactions/import/{batch_id}/")
        self.assertEqual(detail_res.status_code, status.HTTP_200_OK)
        self.assertEqual(detail_res.data["status"], ImportBatch.Status.PARTIAL)

        # Re-uploading same file flags already_imported and marks row as duplicate
        upload_again = SimpleUploadedFile("trades.csv", csv_body, content_type="text/csv")
        repreview = self.client.post(
            "/api/transactions/import/preview/",
            {"file": upload_again},
            format="multipart",
        )
        self.assertTrue(repreview.data["already_imported"])
        self.assertEqual(repreview.data["valid_rows_count"], 0)

    def test_invalid_csv_and_invalid_excel(self):
        bad_csv = SimpleUploadedFile("bad.csv", b"wrong,headers\n1,2\n", content_type="text/csv")
        res_csv = self.client.post(
            "/api/transactions/import/preview/",
            {"file": bad_csv},
            format="multipart",
        )
        self.assertEqual(res_csv.status_code, status.HTTP_400_BAD_REQUEST)

        bad_xlsx = SimpleUploadedFile(
            "corrupt.xlsx",
            b"not-a-real-xlsx-binary",
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        res_xlsx = self.client.post(
            "/api/transactions/import/preview/",
            {"file": bad_xlsx},
            format="multipart",
        )
        self.assertEqual(res_xlsx.status_code, status.HTTP_400_BAD_REQUEST)

    def test_xlsx_bulk_import(self):
        wb = Workbook()
        ws = wb.active
        ws.append(
            [
                "asset_name",
                "asset_symbol",
                "asset_category",
                "market",
                "transaction_type",
                "transaction_date",
                "quantity",
                "unit_price",
                "currency",
                "brokerage",
                "taxes",
                "other_charges",
                "exchange_rate_to_inr",
                "notes",
            ]
        )
        ws.append(
            [
                "Parag Parikh Flexi Cap Fund",
                "PPFCF",
                "MUTUAL_FUND",
                "INDIA",
                "BUY",
                date(2026, 2, 1),
                "125.4321",
                "79.7244",
                "INR",
                "0",
                "0",
                "0",
                "1",
                "XLSX MF import",
            ]
        )
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)

        xlsx_file = SimpleUploadedFile(
            "mf_trades.xlsx",
            buf.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        preview = self.client.post(
            "/api/transactions/import/preview/",
            {"file": xlsx_file},
            format="multipart",
        )
        self.assertEqual(preview.status_code, status.HTTP_200_OK)
        self.assertEqual(preview.data["valid_rows_count"], 1)

        confirm = self.client.post(
            "/api/transactions/import/confirm/",
            preview.data,
            format="json",
        )
        self.assertEqual(confirm.status_code, status.HTTP_201_CREATED)
        self.assertEqual(confirm.data["successful_rows"], 1)
        self.assertTrue(Asset.objects.filter(symbol="PPFCF", asset_type="MUTUAL_FUND").exists())
