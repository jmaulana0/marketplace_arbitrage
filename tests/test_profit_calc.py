"""Tests for the profit calculator and price comparator."""

import pytest
from src.analysis.profit_calculator import ProfitCalculator
from src.analysis.price_comparator import PriceComparator


class TestProfitCalculator:
    """Tests for the ProfitCalculator class."""

    def setup_method(self):
        self.calc = ProfitCalculator()

    def test_basic_profitable_trade(self):
        result = self.calc.calculate(
            buy_price=280.0,
            buy_platform="gumtree",
            sell_price=420.0,
            sell_platform="ebay_au",
        )
        assert result["is_profitable"]
        assert result["net_profit"] > 0
        assert result["margin_pct"] > 0
        assert result["buy_price"] == 280.0
        assert result["sell_price"] == 420.0

    def test_unprofitable_trade(self):
        result = self.calc.calculate(
            buy_price=400.0,
            buy_platform="gumtree",
            sell_price=410.0,
            sell_platform="ebay_au",
        )
        # With 13% ebay fees + payment fees + shipping + packaging,
        # a $10 spread should not be profitable
        assert not result["is_profitable"]
        assert result["net_profit"] < 0

    def test_ebay_fees_applied(self):
        result = self.calc.calculate(
            buy_price=100.0,
            buy_platform="gumtree",
            sell_price=200.0,
            sell_platform="ebay_au",
        )
        # eBay fees should be ~13% of 200 = $26
        assert result["platform_fee"] == pytest.approx(26.0, abs=1.0)

    def test_gumtree_no_selling_fees(self):
        result = self.calc.calculate(
            buy_price=100.0,
            buy_platform="ebay_au",
            sell_price=200.0,
            sell_platform="gumtree",
        )
        assert result["platform_fee"] == 0.0
        assert result["payment_fee"] == 0.0

    def test_shipping_override(self):
        result = self.calc.calculate(
            buy_price=100.0,
            buy_platform="gumtree",
            sell_price=200.0,
            sell_platform="ebay_au",
            shipping_override=25.0,
        )
        assert result["shipping_cost"] == 25.0

    def test_margin_calculation(self):
        result = self.calc.calculate(
            buy_price=100.0,
            buy_platform="gumtree",
            sell_price=200.0,
            sell_platform="gumtree",  # No fees on gumtree
        )
        # Net profit = 200 - 100 - 0 - 0 - 0 - 5 (packaging) = 95
        # Margin = 95 / 100 * 100 = 95%
        assert result["net_profit"] == 95.0
        assert result["margin_pct"] == 95.0

    def test_find_best_arbitrage(self):
        listings = [
            {"platform": "gumtree", "price_aud": 280.0, "brand": "Seiko", "model": "SKX007"},
            {"platform": "ebay_au", "price_aud": 420.0, "brand": "Seiko", "model": "SKX007"},
        ]
        result = self.calc.find_best_arbitrage(listings)
        assert result is not None
        assert result["is_profitable"]
        assert result["buy_listing"]["platform"] == "gumtree"

    def test_find_best_arbitrage_no_opportunity(self):
        listings = [
            {"platform": "gumtree", "price_aud": 400.0, "brand": "Seiko", "model": "SKX007"},
            {"platform": "ebay_au", "price_aud": 400.0, "brand": "Seiko", "model": "SKX007"},
        ]
        result = self.calc.find_best_arbitrage(listings)
        assert result is None

    def test_find_best_arbitrage_with_market_price(self):
        listings = [
            {"platform": "gumtree", "price_aud": 200.0, "brand": "Seiko", "model": "SKX007"},
        ]
        result = self.calc.find_best_arbitrage(listings, avg_market_price=380.0)
        assert result is not None
        assert result["is_profitable"]


class TestPriceComparator:
    """Tests for the PriceComparator class."""

    def test_analyze_finds_opportunities(self):
        comparator = PriceComparator(min_margin_pct=10.0, min_profit_aud=10.0)

        listings = [
            {"platform": "gumtree", "platform_listing_id": "g1",
             "title": "Seiko SKX007 Diver", "brand": "Seiko", "model": "SKX007",
             "reference_number": None, "price_aud": 280.0,
             "listing_url": "http://example.com/g1", "condition": "Good",
             "location": "Sydney"},
            {"platform": "ebay_au", "platform_listing_id": "e1",
             "title": "Seiko SKX007 Automatic", "brand": "Seiko", "model": "SKX007",
             "reference_number": "SKX007K2", "price_aud": 420.0,
             "listing_url": "http://example.com/e1", "condition": "Good",
             "location": "Melbourne"},
        ]

        opportunities = comparator.analyze(listings)
        assert len(opportunities) > 0
        opp = opportunities[0]
        assert opp["brand"] == "Seiko"
        assert opp["model"] == "SKX007"
        assert opp["buy_price"] == 280.0
        assert opp["net_profit"] > 0

    def test_analyze_respects_min_margin(self):
        comparator = PriceComparator(min_margin_pct=50.0, min_profit_aud=10.0)

        listings = [
            {"platform": "gumtree", "platform_listing_id": "g1",
             "title": "Seiko SKX007", "brand": "Seiko", "model": "SKX007",
             "reference_number": None, "price_aud": 380.0,
             "listing_url": "", "condition": "", "location": ""},
            {"platform": "ebay_au", "platform_listing_id": "e1",
             "title": "Seiko SKX007", "brand": "Seiko", "model": "SKX007",
             "reference_number": None, "price_aud": 420.0,
             "listing_url": "", "condition": "", "location": ""},
        ]

        # With 50% min margin, a 380 -> 420 trade won't qualify
        opportunities = comparator.analyze(listings)
        assert len(opportunities) == 0

    def test_price_summary(self):
        comparator = PriceComparator()
        listings = [
            {"platform": "gumtree", "price_aud": 280.0},
            {"platform": "ebay_au", "price_aud": 420.0},
            {"platform": "ebay_au", "price_aud": 400.0},
        ]
        summary = comparator.get_price_summary(listings, "Seiko", "SKX007")
        assert summary["min_price"] == 280.0
        assert summary["max_price"] == 420.0
        assert summary["num_listings"] == 3
        assert summary["spread"] == 140.0
