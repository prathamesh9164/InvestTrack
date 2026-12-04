from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from analytics.services import (
    calculate_xirr,
    generate_daily_snapshot,
    get_asset_performance_detail,
    get_portfolio_performance,
)
from analytics.services.xirr_calculator import CashFlow
from analytics.tasks import generate_daily_portfolio_snapshot_task
from assets.models import Asset
from market_data.models import ExchangeRate, MarketPrice
from mutual_funds.services import create_mutual_fund_scheme
from portfolio.models import HoldingSnapshot, PortfolioSnapshot
from transactions.services import create_transaction


@override_settings(INVESTTRACK_API_KEY="test-secret-key")
class HistoricalAnalyticsTests(TestCase):
    def setUp(self):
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

    def test_snapshot_generation_duplicate_prevention_and_immutability(self):
        create_transaction(
            {
                "asset": self.tcs,
                "transaction_type": "BUY",
                "transaction_date": date(2026, 1, 1),
                "quantity": Decimal("10"),
                "unit_price": Decimal("3000.00"),
                "currency": "INR",
                "exchange_rate_to_inr": Decimal("1.000000"),
            }
        )
        MarketPrice.objects.create(
            asset=self.tcs,
            price_date=date(2026, 2, 1),
            price=Decimal("3200.00"),
            currency="INR",
            data_source="UPSTOX",
        )

        snap, created = generate_daily_snapshot(snapshot_date=date(2026, 2, 1))
        self.assertTrue(created)
        self.assertEqual(snap.total_market_value_inr, Decimal("32000.00"))
        self.assertEqual(snap.total_cost_basis_inr, Decimal("30000.00"))
        self.assertEqual(snap.unrealized_pnl_inr, Decimal("2000.00"))

        # Duplicate snapshot for same date returns existing without modifying it
        MarketPrice.objects.filter(asset=self.tcs).update(price=Decimal("3500.00"))
        snap2, created2 = generate_daily_snapshot(snapshot_date=date(2026, 2, 1))
        self.assertFalse(created2)
        self.assertEqual(snap2.id, snap.id)
        self.assertEqual(snap2.total_market_value_inr, Decimal("32000.00"))
        self.assertEqual(PortfolioSnapshot.objects.count(), 1)

    def test_multi_asset_inr_usd_and_mutual_fund_snapshot(self):
        create_transaction(
            {
                "asset": self.tcs,
                "transaction_type": "BUY",
                "transaction_date": date(2026, 1, 1),
                "quantity": Decimal("10"),
                "unit_price": Decimal("1000.00"),
                "currency": "INR",
                "exchange_rate_to_inr": Decimal("1.000000"),
            }
        )
        create_transaction(
            {
                "asset": self.aapl,
                "transaction_type": "BUY",
                "transaction_date": date(2026, 1, 2),
                "quantity": Decimal("2"),
                "unit_price": Decimal("100.00"),
                "currency": "USD",
                "exchange_rate_to_inr": Decimal("80.000000"),
            }
        )
        create_transaction(
            {
                "asset": self.mf.asset,
                "transaction_type": "BUY",
                "transaction_date": date(2026, 1, 3),
                "quantity": Decimal("100"),
                "unit_price": Decimal("50.00"),
                "currency": "INR",
                "exchange_rate_to_inr": Decimal("1.000000"),
            }
        )

        MarketPrice.objects.create(
            asset=self.tcs, price_date=date(2026, 2, 1), price=Decimal("1200"), currency="INR", data_source="UPSTOX"
        )
        MarketPrice.objects.create(
            asset=self.aapl, price_date=date(2026, 2, 1), price=Decimal("150"), currency="USD", data_source="MASSIVE"
        )
        MarketPrice.objects.create(
            asset=self.mf.asset, price_date=date(2026, 2, 1), price=Decimal("60"), currency="INR", data_source="MFAPI"
        )
        ExchangeRate.objects.create(
            base_currency="USD", quote_currency="INR", rate_date=date(2026, 2, 1), exchange_rate=Decimal("85.000000")
        )

        snap, created = generate_daily_snapshot(snapshot_date=date(2026, 2, 1))
        self.assertTrue(created)
        self.assertEqual(snap.total_market_value_inr, Decimal("43500.00"))
        self.assertEqual(snap.total_cost_basis_inr, Decimal("31000.00"))
        self.assertEqual(HoldingSnapshot.objects.filter(portfolio_snapshot=snap).count(), 3)

    def test_missing_and_stale_prices_in_snapshots(self):
        create_transaction(
            {
                "asset": self.tcs,
                "transaction_type": "BUY",
                "transaction_date": date(2026, 1, 1),
                "quantity": Decimal("10"),
                "unit_price": Decimal("1000.00"),
                "currency": "INR",
                "exchange_rate_to_inr": Decimal("1.000000"),
            }
        )
        create_transaction(
            {
                "asset": self.aapl,
                "transaction_type": "BUY",
                "transaction_date": date(2026, 1, 1),
                "quantity": Decimal("2"),
                "unit_price": Decimal("100.00"),
                "currency": "USD",
                "exchange_rate_to_inr": Decimal("80.000000"),
            }
        )
        old_date = date.today() - timedelta(days=10)
        MarketPrice.objects.create(
            asset=self.tcs, price_date=old_date, price=Decimal("1100"), currency="INR", data_source="UPSTOX"
        )

        snap, created = generate_daily_snapshot(snapshot_date=date.today())
        self.assertTrue(created)
        self.assertEqual(snap.valuation_completeness, "PARTIAL")
        self.assertEqual(snap.missing_price_count, 1)

        tcs_hs = HoldingSnapshot.objects.get(portfolio_snapshot=snap, asset=self.tcs)
        aapl_hs = HoldingSnapshot.objects.get(portfolio_snapshot=snap, asset=self.aapl)
        self.assertTrue(tcs_hs.is_stale_price)
        self.assertIsNone(aapl_hs.market_price)
        self.assertIsNone(aapl_hs.market_value_inr)

    def test_xirr_known_cash_flows_and_insufficient_data(self):
        res = calculate_xirr(
            [
                CashFlow(date(2025, 1, 1), Decimal("-10000")),
                CashFlow(date(2026, 1, 1), Decimal("11000")),
            ]
        )
        self.assertEqual(res.status, "CALCULATED")
        self.assertEqual(res.percentage, Decimal("10.00"))

        bad1 = calculate_xirr([CashFlow(date(2025, 1, 1), Decimal("-10000"))])
        self.assertEqual(bad1.status, "INSUFFICIENT_DATA")

        bad2 = calculate_xirr(
            [
                CashFlow(date(2025, 1, 1), Decimal("-10000")),
                CashFlow(date(2025, 6, 1), Decimal("-5000")),
            ]
        )
        self.assertEqual(bad2.status, "INSUFFICIENT_DATA")

    def test_date_range_filtering_asset_analytics_and_apis(self):
        create_transaction(
            {
                "asset": self.tcs,
                "transaction_type": "BUY",
                "transaction_date": date(2026, 1, 1),
                "quantity": Decimal("10"),
                "unit_price": Decimal("1000.00"),
                "currency": "INR",
                "exchange_rate_to_inr": Decimal("1.000000"),
            }
        )
        MarketPrice.objects.create(
            asset=self.tcs, price_date=date(2026, 2, 1), price=Decimal("1200"), currency="INR", data_source="UPSTOX"
        )

        generate_daily_snapshot(snapshot_date=date(2026, 1, 15))
        generate_daily_snapshot(snapshot_date=date(2026, 2, 1))

        perf = get_portfolio_performance(start_date="2026-01-20", end_date="2026-02-05")
        self.assertEqual(perf["count"], 1)
        self.assertEqual(perf["series"][0]["snapshot_date"], "2026-02-01")

        asset_detail = get_asset_performance_detail(self.tcs.id)
        self.assertEqual(len(asset_detail["history"]), 2)

        self.assertEqual(self.client.get("/api/analytics/overview/").status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get("/api/analytics/performance/?period=1M").status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get("/api/analytics/asset-performance/").status_code, status.HTTP_200_OK)
        self.assertEqual(
            self.client.get(f"/api/analytics/asset-performance/{self.tcs.id}/").status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(self.client.get("/api/analytics/allocation-history/").status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get("/api/analytics/returns/").status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get("/api/analytics/snapshots/").status_code, status.HTTP_200_OK)

        gen_res = self.client.post(
            "/api/analytics/snapshots/generate/",
            {"snapshot_date": "2026-02-01"},
            format="json",
        )
        self.assertEqual(gen_res.status_code, status.HTTP_200_OK)
        self.assertFalse(gen_res.data["created"])

    def test_celery_snapshot_task_execution(self):
        create_transaction(
            {
                "asset": self.tcs,
                "transaction_type": "BUY",
                "transaction_date": date(2026, 1, 1),
                "quantity": Decimal("10"),
                "unit_price": Decimal("1000.00"),
                "currency": "INR",
                "exchange_rate_to_inr": Decimal("1.000000"),
            }
        )
        MarketPrice.objects.create(
            asset=self.tcs, price_date=date.today(), price=Decimal("1200"), currency="INR", data_source="UPSTOX"
        )
        res = generate_daily_portfolio_snapshot_task()
        self.assertTrue(res["created"])
        self.assertEqual(PortfolioSnapshot.objects.count(), 1)
