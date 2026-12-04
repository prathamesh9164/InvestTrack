from datetime import date
from decimal import Decimal

from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from assets.models import Asset
from market_data.models import ExchangeRate, MarketPrice
from portfolio.services import (
    get_holding_detail,
    get_portfolio_allocation,
    get_portfolio_holdings,
    get_portfolio_summary,
)
from portfolio.services.holding_calculator import calculate_asset_position
from transactions.models import Transaction


@override_settings(INVESTTRACK_API_KEY="test-secret-key")
class PortfolioCalculationEngineTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.client.credentials(HTTP_X_API_KEY="test-secret-key")

        self.abc = Asset.objects.create(
            name="ABC Ltd",
            asset_type=Asset.AssetType.STOCK,
            market=Asset.Market.INDIA,
            exchange="NSE",
            symbol="ABC",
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
        self.mf = Asset.objects.create(
            name="Parag Parikh Flexi Cap",
            asset_type=Asset.AssetType.MUTUAL_FUND,
            market=Asset.Market.INDIA,
            exchange="AMFI",
            symbol="PPFCF",
            currency=Asset.Currency.INR,
        )

    def _create_tx(
        self,
        asset,
        tx_type,
        tx_date,
        qty,
        price,
        *,
        brokerage="0",
        taxes="0",
        other="0",
        fx="1.000000",
    ):
        res = self.client.post(
            "/api/transactions/",
            {
                "asset": str(asset.id),
                "transaction_type": tx_type,
                "transaction_date": tx_date,
                "quantity": qty,
                "unit_price": price,
                "brokerage": brokerage,
                "taxes": taxes,
                "other_charges": other,
                "currency": asset.currency,
                "exchange_rate_to_inr": fx,
                "notes": "",
            },
            format="json",
        )
        self.assertIn(res.status_code, (status.HTTP_201_CREATED, status.HTTP_400_BAD_REQUEST))
        return res

    def test_section4_abc_ltd_example_exact_numbers(self):
        self._create_tx(self.abc, "BUY", "2026-01-01", "10", "100")
        self._create_tx(self.abc, "BUY", "2026-01-05", "10", "120")
        self._create_tx(self.abc, "SELL", "2026-01-10", "5", "150")
        MarketPrice.objects.create(
            asset=self.abc,
            price_date=date(2026, 1, 15),
            price=Decimal("160.00"),
            currency="INR",
            data_source="NSE",
        )

        detail = get_holding_detail(self.abc.id)
        h = detail["holding"]
        b = detail["breakdown"]

        self.assertEqual(b["total_bought_quantity"], "20.000000")
        self.assertEqual(b["total_buy_cost"], "2200.00")
        self.assertEqual(h["weighted_average_cost"], "110.000000")
        self.assertEqual(b["total_sold_quantity"], "5.000000")
        self.assertEqual(h["quantity"], "15.000000")
        self.assertEqual(b["total_sell_proceeds"], "750.00")
        self.assertEqual(h["realized_pnl"], "200.00")
        self.assertEqual(h["remaining_cost_basis"], "1650.00")
        self.assertEqual(h["current_market_value"], "2400.00")
        self.assertEqual(h["unrealized_pnl"], "750.00")
        self.assertEqual(h["total_pnl"], "950.00")

    def test_single_buy_and_purchase_charges_in_cost_basis(self):
        self._create_tx(
            self.abc,
            "BUY",
            "2026-01-01",
            "10",
            "100",
            brokerage="20",
            taxes="30",
            other="10",
        )
        pos = calculate_asset_position(
            self.abc, Transaction.objects.filter(asset=self.abc, is_deleted=False)
        )
        self.assertEqual(pos.quantity, Decimal("10"))
        self.assertEqual(pos.remaining_cost_basis, Decimal("1060"))
        self.assertEqual(pos.weighted_average_cost, Decimal("106"))

    def test_realized_pnl_with_sell_brokerage_and_taxes(self):
        self._create_tx(self.abc, "BUY", "2026-01-01", "10", "100", brokerage="10")
        self._create_tx(self.abc, "SELL", "2026-01-10", "5", "150", brokerage="15", taxes="5")
        pos = calculate_asset_position(
            self.abc, Transaction.objects.filter(asset=self.abc, is_deleted=False)
        )
        # Buy cost = 1010 -> WAC = 101 -> 5 sold cost = 505; Sell proceeds = 750 - 20 = 730; P&L = 225
        self.assertEqual(pos.realized_pnl, Decimal("225"))
        self.assertEqual(pos.remaining_cost_basis, Decimal("505"))

    def test_full_sell_excludes_from_holdings_but_preserves_realized_pnl(self):
        self._create_tx(self.abc, "BUY", "2026-01-01", "10", "100")
        self._create_tx(self.abc, "SELL", "2026-01-10", "10", "130")

        holdings = get_portfolio_holdings()
        self.assertEqual(len(holdings), 0)

        summary = get_portfolio_summary()
        self.assertEqual(summary["held_assets_count"], 0)
        self.assertEqual(summary["realized_pnl_inr"], "300.00")
        self.assertEqual(summary["total_invested_capital_inr"], "0.00")

    def test_insufficient_holdings_rejected(self):
        self._create_tx(self.abc, "BUY", "2026-01-01", "5", "100")
        bad_sell = self._create_tx(self.abc, "SELL", "2026-01-02", "6", "120")
        self.assertEqual(bad_sell.status_code, status.HTTP_400_BAD_REQUEST)

    def test_backdated_edit_and_delete_trigger_recalculation(self):
        buy1 = self._create_tx(self.abc, "BUY", "2026-01-10", "10", "120").data
        self._create_tx(self.abc, "SELL", "2026-01-15", "5", "150")

        # Backdated BUY on Jan 1 @ 100 shifts WAC from 120 to 110
        self._create_tx(self.abc, "BUY", "2026-01-01", "10", "100")
        h1 = get_holding_detail(self.abc.id)["holding"]
        self.assertEqual(h1["weighted_average_cost"], "110.000000")
        self.assertEqual(h1["realized_pnl"], "200.00")

        # Editing Jan 10 BUY price to 140 shifts WAC to 120
        self.client.patch(
            f"/api/transactions/{buy1['id']}/",
            {"unit_price": "140"},
            format="json",
        )
        h2 = get_holding_detail(self.abc.id)["holding"]
        self.assertEqual(h2["weighted_average_cost"], "120.000000")
        self.assertEqual(h2["realized_pnl"], "150.00")

        # Deleting Jan 10 BUY leaves only Jan 1 BUY (10 @ 100) and Jan 15 SELL (5 @ 150)
        self.client.delete(f"/api/transactions/{buy1['id']}/")
        h3 = get_holding_detail(self.abc.id)["holding"]
        self.assertEqual(h3["quantity"], "5.000000")
        self.assertEqual(h3["weighted_average_cost"], "100.000000")
        self.assertEqual(h3["realized_pnl"], "250.00")

    def test_usd_holdings_with_historical_fx_and_latest_fx(self):
        # Buy 2 AAPL @ $100 with FX 80 -> INR cost = 16000
        # Buy 2 AAPL @ $120 with FX 85 -> INR cost = 20400
        # Total = 4 AAPL, USD cost = 440, INR historical cost = 36400
        self._create_tx(self.aapl, "BUY", "2026-01-01", "2", "100", fx="80.000000")
        self._create_tx(self.aapl, "BUY", "2026-01-10", "2", "120", fx="85.000000")
        MarketPrice.objects.create(
            asset=self.aapl,
            price_date=date(2026, 2, 1),
            price=Decimal("150.00"),
            currency="USD",
            data_source="MASSIVE",
        )
        ExchangeRate.objects.create(
            base_currency="USD",
            quote_currency="INR",
            rate_date=date(2026, 2, 1),
            exchange_rate=Decimal("86.000000"),
            data_source="FRANKFURTER",
        )

        h = get_holding_detail(self.aapl.id)["holding"]
        self.assertEqual(h["valuation_status"], "AVAILABLE")
        self.assertEqual(h["remaining_cost_basis"], "440.00")
        self.assertEqual(h["remaining_cost_basis_inr"], "36400.00")
        self.assertEqual(h["current_market_value"], "600.00")
        self.assertEqual(h["inr_valuation"]["market_value_inr"], "51600.00")
        self.assertEqual(h["inr_valuation"]["unrealized_pnl_inr"], "15200.00")

    def test_missing_market_price_and_missing_exchange_rate(self):
        self._create_tx(self.abc, "BUY", "2026-01-01", "10", "100")
        self._create_tx(self.aapl, "BUY", "2026-01-01", "2", "100", fx="85.000000")
        MarketPrice.objects.create(
            asset=self.aapl,
            price_date=date(2026, 2, 1),
            price=Decimal("110.00"),
            currency="USD",
            data_source="MASSIVE",
        )

        summary = get_portfolio_summary()
        self.assertEqual(summary["missing_price_count"], 1)
        self.assertEqual(summary["missing_fx_count"], 1)
        self.assertEqual(summary["valuation_completeness"], "UNAVAILABLE")
        self.assertIsNone(summary["current_market_value_inr"])
        self.assertEqual(summary["total_invested_capital_inr"], "18000.00")

    def test_fractional_mutual_fund_units(self):
        self._create_tx(self.mf, "BUY", "2026-01-05", "125.4321", "80.00")
        self._create_tx(self.mf, "SELL", "2026-01-20", "25.4321", "90.00")
        MarketPrice.objects.create(
            asset=self.mf,
            price_date=date(2026, 2, 1),
            price=Decimal("95.00"),
            currency="INR",
            data_source="MFAPI",
        )

        h = get_holding_detail(self.mf.id)["holding"]
        self.assertEqual(h["quantity"], "100.000000")
        self.assertEqual(h["current_market_value"], "9500.00")
        self.assertEqual(h["realized_pnl"], "254.32")

    def test_portfolio_api_endpoints_and_allocation(self):
        self._create_tx(self.abc, "BUY", "2026-01-01", "10", "100")
        self._create_tx(self.aapl, "BUY", "2026-01-01", "1", "100", fx="80.000000")
        MarketPrice.objects.create(
            asset=self.abc,
            price_date=date(2026, 2, 1),
            price=Decimal("150.00"),
            currency="INR",
            data_source="NSE",
        )
        MarketPrice.objects.create(
            asset=self.aapl,
            price_date=date(2026, 2, 1),
            price=Decimal("100.00"),
            currency="USD",
            data_source="MASSIVE",
        )
        ExchangeRate.objects.create(
            base_currency="USD",
            quote_currency="INR",
            rate_date=date(2026, 2, 1),
            exchange_rate=Decimal("85.000000"),
            data_source="FRANKFURTER",
        )

        summary_res = self.client.get("/api/portfolio/summary/")
        self.assertEqual(summary_res.status_code, status.HTTP_200_OK)
        self.assertEqual(summary_res.data["valuation_completeness"], "COMPLETE")
        # ABC: 1500 + AAPL: 8500 = 10000 INR
        self.assertEqual(summary_res.data["current_market_value_inr"], "10000.00")

        holdings_res = self.client.get("/api/portfolio/holdings/")
        self.assertEqual(holdings_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(holdings_res.data["results"]), 2)

        detail_res = self.client.get(f"/api/portfolio/holdings/{self.abc.id}/")
        self.assertEqual(detail_res.status_code, status.HTTP_200_OK)
        self.assertEqual(detail_res.data["holding"]["symbol"], "ABC")

        alloc_res = self.client.get("/api/portfolio/allocation/")
        self.assertEqual(alloc_res.status_code, status.HTTP_200_OK)
        self.assertEqual(alloc_res.data["total_valued_market_value_inr"], "10000.00")
        by_market = {item["label"]: item["percentage"] for item in alloc_res.data["by_market"]}
        self.assertEqual(by_market["INDIA"], "15.00")
        self.assertEqual(by_market["US"], "85.00")
