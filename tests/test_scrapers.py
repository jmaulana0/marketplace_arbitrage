"""Tests for the scraper modules."""

import pytest
from src.scrapers.ebay_scraper import EbayScraper
from src.scrapers.gumtree_scraper import GumtreeScraper


class TestEbayScraper:
    """Tests for the eBay Australia scraper."""

    def test_init(self):
        scraper = EbayScraper()
        assert scraper.platform_name == "ebay_au"
        assert scraper._mock_mode  # Should be mock without real API keys

    def test_mock_scrape_returns_listings(self):
        scraper = EbayScraper()
        listings = scraper.scrape("watch", max_results=10)
        assert len(listings) > 0
        assert all(l["platform"] == "ebay_au" for l in listings)

    def test_mock_scrape_has_required_fields(self):
        scraper = EbayScraper()
        listings = scraper.scrape("watch")
        for listing in listings:
            assert "platform" in listing
            assert "title" in listing
            assert "price_aud" in listing
            assert listing["price_aud"] > 0
            assert "brand" in listing

    def test_mock_scrape_filters_by_query(self):
        scraper = EbayScraper()
        listings = scraper.scrape("Seiko")
        for listing in listings:
            assert "seiko" in listing["title"].lower() or "seiko" in (listing.get("brand") or "").lower()

    def test_scrape_all_watches(self):
        scraper = EbayScraper()
        listings = scraper.scrape_all_watches()
        assert len(listings) > 0
        # Should have no duplicates by platform_listing_id
        ids = [l["platform_listing_id"] for l in listings]
        assert len(ids) == len(set(ids))

    def test_extract_brand_model(self):
        scraper = EbayScraper()
        brand, model = scraper._extract_brand_model("Seiko SKX007 Automatic Diver Watch")
        assert brand == "Seiko"
        assert model is not None and "SKX007" in model

    def test_extract_brand_model_casio(self):
        scraper = EbayScraper()
        brand, model = scraper._extract_brand_model("Casio G-Shock GA-2100-1A1 CasiOak Black")
        assert brand == "Casio"

    def test_extract_brand_unknown(self):
        scraper = EbayScraper()
        brand, model = scraper._extract_brand_model("Random unknown item for sale")
        assert brand is None


class TestGumtreeScraper:
    """Tests for the Gumtree Australia scraper."""

    def test_init(self):
        scraper = GumtreeScraper()
        assert scraper.platform_name == "gumtree"

    def test_mock_scrape_returns_listings(self):
        scraper = GumtreeScraper()
        scraper._mock_mode = True
        listings = scraper.scrape("watch", max_results=10)
        assert len(listings) > 0
        assert all(l["platform"] == "gumtree" for l in listings)

    def test_mock_scrape_has_required_fields(self):
        scraper = GumtreeScraper()
        scraper._mock_mode = True
        listings = scraper.scrape("watch")
        for listing in listings:
            assert "platform" in listing
            assert "title" in listing
            assert "price_aud" in listing
            assert listing["price_aud"] > 0

    def test_mock_prices_lower_than_ebay(self):
        """Gumtree mock prices should generally be lower (for testing arbitrage)."""
        ebay = EbayScraper()
        gumtree = GumtreeScraper()
        gumtree._mock_mode = True

        ebay_listings = ebay.scrape("watch")
        gumtree_listings = gumtree.scrape("watch")

        # Find matching items
        for gl in gumtree_listings:
            for el in ebay_listings:
                if gl.get("brand") == el.get("brand") and gl.get("model") == el.get("model"):
                    # Gumtree should be cheaper (our mock data is designed this way)
                    assert gl["price_aud"] <= el["price_aud"], \
                        f"{gl['brand']} {gl['model']}: Gumtree ${gl['price_aud']} should be <= eBay ${el['price_aud']}"

    def test_parse_price(self):
        scraper = GumtreeScraper()
        assert scraper._parse_price("$450.00") == 450.00
        assert scraper._parse_price("$1,200") == 1200.0
        assert scraper._parse_price("$99") == 99.0
        assert scraper._parse_price("") is None
        assert scraper._parse_price("Free") is None

    def test_extract_brand_model(self):
        scraper = GumtreeScraper()
        brand, model = scraper._extract_brand_model("Seiko SKX007 Dive Watch")
        assert brand == "Seiko"
