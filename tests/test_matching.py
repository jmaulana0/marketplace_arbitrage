"""Tests for the item matching engine."""

import pytest
from src.matching.item_matcher import ItemMatcher
from src.matching.watch_catalog import WATCH_CATALOG, get_catalog_brands, get_catalog_models


class TestItemMatcher:
    """Tests for the ItemMatcher class."""

    def setup_method(self):
        self.matcher = ItemMatcher()

    def test_exact_reference_match(self):
        listing = {
            "title": "Watch for sale",
            "brand": "Seiko",
            "model": "SKX007",
            "reference_number": "SKX007K2",
        }
        result = self.matcher.match_listing(listing)
        assert result is not None
        assert result["catalog_entry"]["brand"] == "Seiko"
        assert result["catalog_entry"]["model"] == "SKX007"
        assert result["confidence"] >= 0.9
        assert result["match_method"] == "reference_number"

    def test_brand_model_exact_match(self):
        listing = {
            "title": "Casio GA-2100-1A1",
            "brand": "Casio",
            "model": "GA-2100-1A1",
            "reference_number": None,
        }
        result = self.matcher.match_listing(listing)
        assert result is not None
        assert result["catalog_entry"]["brand"] == "Casio"

    def test_fuzzy_title_match(self):
        listing = {
            "title": "Omega Speedmaster Professional Moonwatch 3861 Movement",
            "brand": None,
            "model": None,
            "reference_number": None,
        }
        result = self.matcher.match_listing(listing)
        assert result is not None
        assert result["catalog_entry"]["brand"] == "Omega"
        assert "Speedmaster" in result["catalog_entry"]["model"]

    def test_brand_title_keyword_match(self):
        listing = {
            "title": "Seiko Presage Cocktail Time Blue Moon",
            "brand": "Seiko",
            "model": None,
            "reference_number": None,
        }
        result = self.matcher.match_listing(listing)
        assert result is not None
        assert result["catalog_entry"]["brand"] == "Seiko"

    def test_no_match_for_unrelated(self):
        listing = {
            "title": "Nike Running Shoes Size 10",
            "brand": None,
            "model": None,
            "reference_number": None,
        }
        result = self.matcher.match_listing(listing)
        assert result is None

    def test_batch_matching(self):
        listings = [
            {"title": "Seiko SKX007 Diver", "brand": "Seiko", "model": "SKX007",
             "reference_number": None, "platform": "ebay_au", "price_aud": 400},
            {"title": "Seiko SKX007 for sale", "brand": "Seiko", "model": "SKX007",
             "reference_number": None, "platform": "gumtree", "price_aud": 300},
            {"title": "Casio CasiOak GA-2100", "brand": "Casio", "model": "GA-2100-1A1",
             "reference_number": None, "platform": "ebay_au", "price_aud": 150},
        ]
        groups = self.matcher.match_listings(listings)
        assert len(groups) >= 1
        # At least the two SKX007 listings should be grouped
        skx_key = "Seiko|SKX007"
        assert skx_key in groups
        assert len(groups[skx_key]) == 2


class TestWatchCatalog:
    """Tests for the watch catalog reference data."""

    def test_catalog_not_empty(self):
        assert len(WATCH_CATALOG) > 0

    def test_catalog_entries_have_required_fields(self):
        for entry in WATCH_CATALOG:
            assert "brand" in entry
            assert "model" in entry
            assert "rrp_aud" in entry
            assert "avg_resale_aud" in entry
            assert entry["rrp_aud"] > 0
            assert entry["avg_resale_aud"] > 0

    def test_get_catalog_brands(self):
        brands = get_catalog_brands()
        assert "Seiko" in brands
        assert "Casio" in brands
        assert "Omega" in brands

    def test_get_catalog_models_filtered(self):
        seiko_models = get_catalog_models("Seiko")
        assert len(seiko_models) > 0
        assert all(m["brand"] == "Seiko" for m in seiko_models)

    def test_avg_resale_less_than_rrp_for_most(self):
        """For most non-Rolex watches, avg resale should be below RRP."""
        for entry in WATCH_CATALOG:
            if entry["brand"] != "Rolex":
                assert entry["avg_resale_aud"] <= entry["rrp_aud"], \
                    f"{entry['brand']} {entry['model']}: avg_resale ${entry['avg_resale_aud']} > rrp ${entry['rrp_aud']}"
