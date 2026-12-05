from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from market_data.models import MarketPrice
from market_data.providers.base import NormalizedNAV
from portfolio.services import get_holding_detail, get_portfolio_holdings, get_portfolio_summary
from sip.models import SIPInstallment, SIPPlan
from sip.services import compute_monthly_due_date, generate_installments_for_plan
from transactions.models import Transaction


@override_settings(INVESTTRACK_API_KEY="test-secret-key")
class SIPManagementTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.client.credentials(HTTP_X_API_KEY="test-secret-key")
        res = self.client.post(
            "/api/mutual-funds/",
            {
                "scheme_name": "Nifty 50 Index Direct Growth",
                "scheme_code": "120716",
                "fund_house": "UTI Mutual Fund",
                "category": "INDEX",
                "plan_type": "DIRECT",
                "option_type": "GROWTH",
                "status": "ACTIVE",
            },
            format="json",
        )
        self.scheme_id = res.data["id"]
        self.asset_id = res.data["asset_id"]

    def test_month_end_and_leap_year_date_computation(self):
        # Non-leap year Feb
        self.assertEqual(compute_monthly_due_date(2025, 2, 31), date(2025, 2, 28))
        # Leap year Feb
        self.assertEqual(compute_monthly_due_date(2024, 2, 31), date(2024, 2, 29))
        self.assertEqual(compute_monthly_due_date(2024, 2, 30), date(2024, 2, 29))
        # 30-day month
        self.assertEqual(compute_monthly_due_date(2026, 4, 31), date(2026, 4, 30))

    def test_create_sip_idempotent_schedule_and_end_date(self):
        res = self.client.post(
            "/api/sips/",
            {
                "scheme_id": self.scheme_id,
                "name": "Nifty Core SIP",
                "monthly_amount": "5000.00",
                "start_date": "2026-01-01",
                "end_date": "2026-04-30",
                "installment_day": 31,
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        plan_id = res.data["id"]
        plan = SIPPlan.objects.get(pk=plan_id)

        due_dates = list(
            plan.installments.order_by("due_date").values_list("due_date", flat=True)
        )
        self.assertEqual(
            due_dates,
            [
                date(2026, 1, 31),
                date(2026, 2, 28),
                date(2026, 3, 31),
                date(2026, 4, 30),
            ],
        )

        # Scheduled installments must NOT affect holdings or transactions
        self.assertEqual(Transaction.objects.filter(asset_id=self.asset_id).count(), 0)
        self.assertEqual(len(get_portfolio_holdings()), 0)

        # Idempotent re-generation creates 0 duplicates
        extra = generate_installments_for_plan(plan, horizon_months=12)
        self.assertEqual(len(extra), 0)
        self.assertEqual(plan.installments.count(), 4)

    def test_execute_skip_fail_installment_and_portfolio_integration(self):
        res = self.client.post(
            "/api/sips/",
            {
                "scheme_id": self.scheme_id,
                "name": "Index SIP",
                "monthly_amount": "5000.00",
                "start_date": "2026-01-01",
                "end_date": "2026-03-31",
                "installment_day": 10,
            },
            format="json",
        )
        plan_id = res.data["id"]
        installments = list(
            SIPInstallment.objects.filter(sip_plan_id=plan_id).order_by("due_date")
        )
        self.assertEqual(len(installments), 3)

        # Execute first installment: ₹5000 @ NAV ₹100 -> 50 units
        exec_res = self.client.post(
            f"/api/sips/installments/{installments[0].id}/execute/",
            {
                "execution_date": "2026-01-10",
                "actual_amount": "5000.00",
                "nav": "100.00",
            },
            format="json",
        )
        self.assertEqual(exec_res.status_code, status.HTTP_200_OK)
        self.assertEqual(exec_res.data["status"], "EXECUTED")
        self.assertEqual(Decimal(exec_res.data["units_allotted"]), Decimal("50.000000"))

        # Re-executing the same installment must fail
        re_exec = self.client.post(
            f"/api/sips/installments/{installments[0].id}/execute/",
            {
                "execution_date": "2026-01-10",
                "actual_amount": "5000.00",
                "nav": "100.00",
            },
            format="json",
        )
        self.assertEqual(re_exec.status_code, status.HTTP_400_BAD_REQUEST)

        # Skip 2nd, Fail 3rd
        skip_res = self.client.post(
            f"/api/sips/installments/{installments[1].id}/skip/",
            {"notes": "Skipped manually"},
            format="json",
        )
        self.assertEqual(skip_res.status_code, status.HTTP_200_OK)
        self.assertEqual(skip_res.data["status"], "SKIPPED")

        fail_res = self.client.post(
            f"/api/sips/installments/{installments[2].id}/fail/",
            {"notes": "Insufficient balance"},
            format="json",
        )
        self.assertEqual(fail_res.status_code, status.HTTP_200_OK)
        self.assertEqual(fail_res.data["status"], "FAILED")

        # Only 1 BUY transaction exists and portfolio reflects exactly 50 units / ₹5000
        self.assertEqual(Transaction.objects.filter(asset_id=self.asset_id, source="SIP").count(), 1)
        holdings = get_portfolio_holdings()
        self.assertEqual(len(holdings), 1)
        self.assertEqual(holdings[0]["quantity"], "50.000000")
        summary = get_portfolio_summary()
        self.assertEqual(summary["total_invested_capital_inr"], "5000.00")

    def test_pause_resume_and_cancel_sip_lifecycle(self):
        res = self.client.post(
            "/api/sips/",
            {
                "scheme_id": self.scheme_id,
                "name": "Lifecycle SIP",
                "monthly_amount": "2500.00",
                "start_date": "2026-01-01",
                "installment_day": 15,
                "horizon_months": 3,
            },
            format="json",
        )
        plan_id = res.data["id"]

        pause_res = self.client.post(f"/api/sips/{plan_id}/pause/")
        self.assertEqual(pause_res.status_code, status.HTTP_200_OK)
        self.assertEqual(pause_res.data["status"], "PAUSED")

        # Generating while paused produces 0 installments
        plan = SIPPlan.objects.get(pk=plan_id)
        self.assertEqual(len(generate_installments_for_plan(plan, horizon_months=6)), 0)

        resume_res = self.client.post(f"/api/sips/{plan_id}/resume/")
        self.assertEqual(resume_res.status_code, status.HTTP_200_OK)
        self.assertEqual(resume_res.data["status"], "ACTIVE")

        cancel_res = self.client.post(f"/api/sips/{plan_id}/cancel/")
        self.assertEqual(cancel_res.status_code, status.HTTP_200_OK)
        self.assertEqual(cancel_res.data["status"], "CANCELLED")
        self.assertIsNone(cancel_res.data["next_installment_date"])

    @patch("sip.reconciliation_service.MFapiProvider.get_historical_nav")
    def test_historical_reconciliation_nav_matching_holiday_manual_and_idempotency(
        self, mock_hist_nav
    ):
        # Historical SIP starting 2024-01-31 (leap-year Feb 29, 2024 + Mar 31 + Apr 30)
        mock_hist_nav.return_value = [
            NormalizedNAV("120716", "Nifty 50 Index", date(2024, 1, 31), Decimal("100.00")),
            # 2024-02-29 missing (holiday), next trading day 2024-03-01 has NAV 105.00
            NormalizedNAV("120716", "Nifty 50 Index", date(2024, 3, 1), Decimal("105.00")),
            # 2024-03-31 is Sunday, next trading day 2024-04-01 has NAV 110.00
            NormalizedNAV("120716", "Nifty 50 Index", date(2024, 4, 1), Decimal("110.00")),
            # 2024-04-30 missing completely (will test manual NAV entry)
        ]

        create_res = self.client.post(
            "/api/sips/",
            {
                "scheme_id": self.scheme_id,
                "name": "Historical Leap SIP",
                "monthly_amount": "5000.00",
                "start_date": "2024-01-01",
                "end_date": "2024-04-30",
                "installment_day": 31,
            },
            format="json",
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        plan_id = create_res.data["id"]

        # Preview does NOT create transactions yet
        preview_res = self.client.get(f"/api/sips/{plan_id}/reconcile/preview/")
        self.assertEqual(preview_res.status_code, status.HTTP_200_OK)
        self.assertEqual(preview_res.data["total_historical_installments"], 4)
        self.assertEqual(Transaction.objects.filter(asset_id=self.asset_id).count(), 0)

        rows = preview_res.data["rows"]
        self.assertEqual(rows[0]["nav_status"], "EXACT")
        self.assertEqual(rows[0]["nav"], "100.000000")
        self.assertEqual(rows[1]["due_date"], "2024-02-29")
        self.assertEqual(rows[1]["nav_status"], "HOLIDAY_SHIFTED")
        self.assertEqual(rows[1]["execution_date"], "2024-03-01")
        self.assertEqual(rows[2]["nav_status"], "HOLIDAY_SHIFTED")
        self.assertEqual(rows[3]["nav_status"], "MISSING")
        self.assertIsNone(rows[3]["nav"])

        # Confirm: 1st & 2nd EXECUTE (2nd with holiday-shifted NAV), 3rd SKIP, 4th EXECUTE with manual NAV
        confirm_payload = {
            "items": [
                {
                    "installment_id": rows[0]["installment_id"],
                    "action": "EXECUTE",
                    "execution_date": rows[0]["execution_date"],
                    "actual_amount": "5000.00",
                    "nav": rows[0]["nav"],
                },
                {
                    "installment_id": rows[1]["installment_id"],
                    "action": "EXECUTE",
                    "execution_date": rows[1]["execution_date"],
                    "actual_amount": "5000.00",
                    "nav": rows[1]["nav"],
                },
                {
                    "installment_id": rows[2]["installment_id"],
                    "action": "SKIP",
                    "notes": "Skipped Mar 2024",
                },
                {
                    "installment_id": rows[3]["installment_id"],
                    "action": "EXECUTE",
                    "execution_date": "2024-04-30",
                    "actual_amount": "5000.00",
                    "nav": "125.000000",
                    "notes": "Manual NAV correction",
                },
            ]
        }
        confirm_res = self.client.post(
            f"/api/sips/{plan_id}/reconcile/confirm/",
            confirm_payload,
            format="json",
        )
        self.assertEqual(confirm_res.status_code, status.HTTP_200_OK)
        self.assertEqual(confirm_res.data["executed_count"], 3)
        self.assertEqual(confirm_res.data["skipped_count"], 1)
        self.assertEqual(Transaction.objects.filter(asset_id=self.asset_id, source="SIP").count(), 3)

        # Idempotent re-confirm does NOT duplicate transactions
        reconfirm = self.client.post(
            f"/api/sips/{plan_id}/reconcile/confirm/",
            confirm_payload,
            format="json",
        )
        self.assertEqual(reconfirm.status_code, status.HTTP_200_OK)
        self.assertEqual(reconfirm.data["executed_count"], 0)
        self.assertEqual(reconfirm.data["already_processed_count"], 4)
        self.assertEqual(Transaction.objects.filter(asset_id=self.asset_id, source="SIP").count(), 3)

        # Verify Portfolio WAC & SIP Dashboard metrics
        # Units: 5000/100 (50) + 5000/105 (47.619048) + 5000/125 (40) = 137.619048
        holding = get_holding_detail(self.asset_id)["holding"]
        self.assertEqual(holding["quantity"], "137.619048")
        self.assertEqual(holding["remaining_cost_basis"], "15000.00")

        plan_res = self.client.get(f"/api/sips/{plan_id}/")
        self.assertEqual(plan_res.data["total_invested_amount"], "15000.00")
        self.assertEqual(plan_res.data["total_accumulated_units"], "137.619048")
        self.assertEqual(plan_res.data["current_nav"], "125.000000")
        self.assertEqual(MarketPrice.objects.filter(asset_id=self.asset_id, data_source="MANUAL").count(), 1)

    @patch("sip.reconciliation_service.MFapiProvider.get_historical_nav")
    def test_holiday_shifted_skip_ambiguous_rejection_and_explicit_execute(self, mock_hist_nav):
        mock_hist_nav.return_value = [
            NormalizedNAV("120716", "Nifty 50 Index", date(2024, 1, 10), Decimal("100.00")),
            # 2024-02-10 is Saturday -> shifted to Monday 2024-02-12
            NormalizedNAV("120716", "Nifty 50 Index", date(2024, 2, 12), Decimal("102.00")),
        ]

        create_res = self.client.post(
            "/api/sips/",
            {
                "scheme_id": self.scheme_id,
                "name": "Safety Check SIP",
                "monthly_amount": "5000.00",
                "start_date": "2024-01-01",
                "end_date": "2024-02-28",
                "installment_day": 10,
            },
            format="json",
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        plan_id = create_res.data["id"]

        preview = self.client.get(f"/api/sips/{plan_id}/reconcile/preview/")
        self.assertEqual(preview.status_code, status.HTTP_200_OK)
        rows = preview.data["rows"]
        self.assertEqual(rows[0]["nav_status"], "EXACT")
        self.assertEqual(rows[1]["nav_status"], "HOLIDAY_SHIFTED")
        self.assertEqual(Transaction.objects.filter(asset_id=self.asset_id).count(), 0)

        # Duplicate / conflicting installment_id in payload is rejected
        dup_res = self.client.post(
            f"/api/sips/{plan_id}/reconcile/confirm/",
            {
                "items": [
                    {
                        "installment_id": rows[1]["installment_id"],
                        "action": "SKIP",
                    },
                    {
                        "installment_id": rows[1]["installment_id"],
                        "action": "EXECUTE",
                        "execution_date": rows[1]["execution_date"],
                        "actual_amount": "5000.00",
                        "nav": rows[1]["nav"],
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(dup_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Transaction.objects.filter(asset_id=self.asset_id).count(), 0)

        # Invalid action (e.g. IGNORE) is rejected by backend
        bad_action = self.client.post(
            f"/api/sips/{plan_id}/reconcile/confirm/",
            {
                "items": [
                    {
                        "installment_id": rows[0]["installment_id"],
                        "action": "IGNORE",
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(bad_action.status_code, status.HTTP_400_BAD_REQUEST)

        # Confirm: SKIP the HOLIDAY_SHIFTED installment, explicitly EXECUTE the EXACT one
        confirm_res = self.client.post(
            f"/api/sips/{plan_id}/reconcile/confirm/",
            {
                "items": [
                    {
                        "installment_id": rows[0]["installment_id"],
                        "action": "EXECUTE",
                        "execution_date": rows[0]["execution_date"],
                        "actual_amount": "5000.00",
                        "nav": rows[0]["nav"],
                    },
                    {
                        "installment_id": rows[1]["installment_id"],
                        "action": "SKIP",
                        "notes": "Holiday fallback skipped by user",
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(confirm_res.status_code, status.HTTP_200_OK)
        self.assertEqual(confirm_res.data["executed_count"], 1)
        self.assertEqual(confirm_res.data["skipped_count"], 1)
        self.assertEqual(Transaction.objects.filter(asset_id=self.asset_id, source="SIP").count(), 1)
        self.assertEqual(
            SIPInstallment.objects.get(pk=rows[1]["installment_id"]).status,
            SIPInstallment.Status.SKIPPED,
        )
