"""
eBay Australia scraper - uses the eBay Browse API (or Finding API via ebaysdk).

This scraper pulls active watch listings from eBay Australia and normalizes
them into the standard listing format.

Note: Requires an eBay developer account and API credentials in config/settings.yaml.
For development/testing without API keys, a mock mode is available.
"""

import json
import logging
import re
from datetime import datetime
from typing import Optional

import requests

from .base_scraper import BaseScraper

logger = logging.getLogger(__name__)


class EbayScraper(BaseScraper):
    """Scraper for eBay Australia listings using the Browse API."""

    # eBay Browse API endpoints
    BROWSE_API_BASE = "https://api.ebay.com/buy/browse/v1"
    AUTH_URL = "https://api.ebay.com/identity/v1/oauth2/token"

    # eBay Australia marketplace ID
    MARKETPLACE_ID = "EBAY_AU"

    # Category IDs for watches on eBay
    WATCH_CATEGORY_IDS = [
        "31387",   # Wristwatches
        "14324",   # Watches, Parts & Accessories
    ]

    def __init__(self):
        super().__init__("ebay_au")
        ebay_config = self.settings.get("ebay", {})
        self.app_id = ebay_config.get("app_id", "")
        self.cert_id = ebay_config.get("cert_id", "")
        self.max_results = ebay_config.get("max_results_per_query", 100)
        self.search_keywords = ebay_config.get("search_keywords", ["watch"])
        self._access_token: Optional[str] = None
        self._mock_mode = self.app_id.startswith("YOUR_") or not self.app_id

    def _get_access_token(self) -> str:
        """Get an OAuth2 application access token from eBay."""
        if self._access_token:
            return self._access_token

        if self._mock_mode:
            logger.warning("eBay API credentials not configured. Running in mock mode.")
            return ""

        try:
            response = requests.post(
                self.AUTH_URL,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                data={
                    "grant_type": "client_credentials",
                    "scope": "https://api.ebay.com/oauth/api_scope",
                },
                auth=(self.app_id, self.cert_id),
                timeout=30,
            )
            response.raise_for_status()
            data = response.json()
            self._access_token = data["access_token"]
            return self._access_token
        except Exception as e:
            logger.error(f"Failed to get eBay access token: {e}")
            self._mock_mode = True
            return ""

    def scrape(self, query: str, max_results: int = 100) -> list[dict]:
        """
        Search eBay Australia for watch listings matching the query.

        Args:
            query: Search string (e.g., "Seiko SKX007").
            max_results: Maximum number of results to return.

        Returns:
            List of normalised listing dicts.
        """
        if self._mock_mode:
            return self._mock_scrape(query, max_results)

        token = self._get_access_token()
        if not token:
            return self._mock_scrape(query, max_results)

        listings = []
        offset = 0
        limit = min(max_results, 50)  # eBay API max per page

        while offset < max_results:
            try:
                response = requests.get(
                    f"{self.BROWSE_API_BASE}/item_summary/search",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "X-EBAY-C-MARKETPLACE-ID": self.MARKETPLACE_ID,
                        "X-EBAY-C-ENDUSERCTX": "contextualLocation=country=AU",
                    },
                    params={
                        "q": query,
                        "category_ids": ",".join(self.WATCH_CATEGORY_IDS),
                        "filter": "buyingOptions:{FIXED_PRICE},itemLocationCountry:AU",
                        "sort": "newlyListed",
                        "limit": limit,
                        "offset": offset,
                    },
                    timeout=30,
                )
                response.raise_for_status()
                data = response.json()

                items = data.get("itemSummaries", [])
                if not items:
                    break

                for item in items:
                    normalized = self._normalize_ebay_item(item)
                    if normalized:
                        listings.append(normalized)

                total = data.get("total", 0)
                offset += limit
                if offset >= total:
                    break

            except requests.RequestException as e:
                logger.error(f"eBay API request failed for query '{query}': {e}")
                break

        logger.info(f"eBay: scraped {len(listings)} listings for query '{query}'")
        return listings[:max_results]

    def scrape_all_watches(self) -> list[dict]:
        """Scrape all watch listings using configured search keywords."""
        all_listings = []
        seen_ids = set()

        for keyword in self.search_keywords:
            results = self.scrape(keyword, self.max_results)
            for listing in results:
                lid = listing.get("platform_listing_id")
                if lid and lid not in seen_ids:
                    seen_ids.add(lid)
                    all_listings.append(listing)

        logger.info(f"eBay: total unique listings scraped: {len(all_listings)}")
        return all_listings

    def _normalize_ebay_item(self, item: dict) -> Optional[dict]:
        """Convert an eBay API item summary into our standard listing format."""
        try:
            price_info = item.get("price", {})
            price = float(price_info.get("value", 0))
            currency = price_info.get("currency", "AUD")

            # Convert non-AUD prices (rough fallback)
            if currency != "AUD":
                # Skip non-AUD for now
                return None

            title = item.get("title", "")
            item_id = item.get("itemId", "")

            # Extract brand/model from title or item specifics
            brand, model = self._extract_brand_model(title)

            # Condition
            condition = item.get("condition", "")
            if isinstance(condition, dict):
                condition = condition.get("conditionId", "")

            condition_map = {
                "1000": "New",
                "1500": "New (other)",
                "2000": "Refurbished",
                "2500": "Refurbished",
                "3000": "Like New",
                "4000": "Good",
                "5000": "Good",
                "6000": "Fair",
                "7000": "For Parts",
            }
            condition = condition_map.get(str(condition), str(condition))

            # Location
            location_parts = []
            item_location = item.get("itemLocation", {})
            if item_location.get("city"):
                location_parts.append(item_location["city"])
            if item_location.get("stateOrProvince"):
                location_parts.append(item_location["stateOrProvince"])
            location = ", ".join(location_parts) if location_parts else None

            # Seller
            seller = item.get("seller", {})

            return {
                "platform": "ebay_au",
                "platform_listing_id": item_id,
                "title": title,
                "description": item.get("shortDescription"),
                "price_aud": price,
                "currency": "AUD",
                "brand": brand,
                "model": model,
                "reference_number": None,
                "condition": condition,
                "box_papers": None,
                "location": location,
                "seller_name": seller.get("username"),
                "seller_type": None,
                "listing_url": item.get("itemWebUrl"),
                "image_url": item.get("thumbnailImages", [{}])[0].get("imageUrl")
                    if item.get("thumbnailImages") else item.get("image", {}).get("imageUrl"),
                "listing_date": None,
                "is_active": 1,
                "raw_data": json.dumps(item),
            }
        except Exception as e:
            logger.warning(f"Failed to normalize eBay item: {e}")
            return None

    def _extract_brand_model(self, title: str) -> tuple[Optional[str], Optional[str]]:
        """
        Attempt to extract watch brand and model from a listing title.
        Uses known brand names and common reference number patterns.
        """
        title_lower = title.lower()

        # Known watch brands (ordered by specificity)
        brands = [
            "A. Lange & Söhne", "Audemars Piguet", "Patek Philippe",
            "Vacheron Constantin", "Jaeger-LeCoultre", "Breguet",
            "Grand Seiko", "IWC", "Panerai", "Breitling", "Omega",
            "Rolex", "Tudor", "Tag Heuer", "TAG Heuer", "Longines",
            "Tissot", "Hamilton", "Oris", "Seiko", "Citizen",
            "Casio", "G-Shock", "Orient", "Bulova", "Timex",
            "Fossil", "Michael Kors", "Daniel Wellington",
            "Garmin", "Apple", "Samsung", "Fitbit",
        ]

        detected_brand = None
        for brand in brands:
            if brand.lower() in title_lower:
                detected_brand = brand
                break

        # Try to extract model/reference number
        detected_model = None
        # Common patterns: alphanumeric refs like "SKX007", "GA-2100", "PRX T137.410"
        ref_patterns = [
            r'\b([A-Z]{2,4}[\-\s]?\d{3,6}[A-Z]?(?:[\-\.]\d{1,4}[A-Z]*)?)\b',  # e.g., SKX007, GA-2100
            r'\b(Ref\.?\s*[A-Z0-9\-\.]+)\b',  # e.g., Ref. 3861
            r'\b(\d{3,6}[\.\-][A-Z0-9]{2,}[\.\-]?[A-Z0-9]*)\b',  # e.g., 3861.00
        ]
        for pattern in ref_patterns:
            match = re.search(pattern, title, re.IGNORECASE)
            if match:
                detected_model = match.group(1).strip()
                break

        return detected_brand, detected_model

    # ── Mock Mode (for development without API keys) ──────────────────

    def _mock_scrape(self, query: str, max_results: int) -> list[dict]:
        """Return mock watch listings for development/testing."""
        logger.info(f"eBay [MOCK]: generating sample listings for '{query}'")
        mock_items = [
            {
                "platform": "ebay_au",
                "platform_listing_id": "ebay_mock_001",
                "title": "Seiko SKX007 Automatic Diver Watch - Excellent Condition",
                "description": "Classic Seiko diver, keeping great time. Minor desk diving marks.",
                "price_aud": 420.0,
                "currency": "AUD",
                "brand": "Seiko",
                "model": "SKX007",
                "reference_number": "SKX007K2",
                "condition": "Good",
                "box_papers": "No",
                "location": "Sydney, NSW",
                "seller_name": "watch_dealer_au",
                "seller_type": "Dealer",
                "listing_url": "https://www.ebay.com.au/itm/mock001",
                "image_url": None,
                "listing_date": datetime.now().strftime("%Y-%m-%d"),
                "is_active": 1,
                "raw_data": None,
            },
            {
                "platform": "ebay_au",
                "platform_listing_id": "ebay_mock_002",
                "title": "Casio G-Shock GA-2100-1A1 CasiOak Black",
                "description": "Brand new with tags. Full box and papers.",
                "price_aud": 155.0,
                "currency": "AUD",
                "brand": "Casio",
                "model": "GA-2100-1A1",
                "reference_number": "GA-2100-1A1",
                "condition": "New",
                "box_papers": "Yes",
                "location": "Melbourne, VIC",
                "seller_name": "aussie_watches",
                "seller_type": "Private",
                "listing_url": "https://www.ebay.com.au/itm/mock002",
                "image_url": None,
                "listing_date": datetime.now().strftime("%Y-%m-%d"),
                "is_active": 1,
                "raw_data": None,
            },
            {
                "platform": "ebay_au",
                "platform_listing_id": "ebay_mock_003",
                "title": "Tissot PRX Powermatic 80 T137.407.11.041.00 Blue Dial",
                "description": "Worn twice. Complete set with box and papers.",
                "price_aud": 780.0,
                "currency": "AUD",
                "brand": "Tissot",
                "model": "PRX",
                "reference_number": "T137.407.11.041.00",
                "condition": "Like New",
                "box_papers": "Yes",
                "location": "Brisbane, QLD",
                "seller_name": "timepiece_trader",
                "seller_type": "Dealer",
                "listing_url": "https://www.ebay.com.au/itm/mock003",
                "image_url": None,
                "listing_date": datetime.now().strftime("%Y-%m-%d"),
                "is_active": 1,
                "raw_data": None,
            },
            {
                "platform": "ebay_au",
                "platform_listing_id": "ebay_mock_004",
                "title": "Omega Speedmaster Professional Moonwatch 3861",
                "description": "2024 model. Full set. Excellent condition.",
                "price_aud": 7800.0,
                "currency": "AUD",
                "brand": "Omega",
                "model": "Speedmaster",
                "reference_number": "310.30.42.50.01.002",
                "condition": "Like New",
                "box_papers": "Yes",
                "location": "Sydney, NSW",
                "seller_name": "luxury_time_au",
                "seller_type": "Dealer",
                "listing_url": "https://www.ebay.com.au/itm/mock004",
                "image_url": None,
                "listing_date": datetime.now().strftime("%Y-%m-%d"),
                "is_active": 1,
                "raw_data": None,
            },
            {
                "platform": "ebay_au",
                "platform_listing_id": "ebay_mock_005",
                "title": "Orient Bambino V2 Automatic Dress Watch FAC00005W0",
                "description": "New in box. White dial, blue hands. Classic dress watch.",
                "price_aud": 220.0,
                "currency": "AUD",
                "brand": "Orient",
                "model": "Bambino",
                "reference_number": "FAC00005W0",
                "condition": "New",
                "box_papers": "Yes",
                "location": "Perth, WA",
                "seller_name": "perth_watches",
                "seller_type": "Private",
                "listing_url": "https://www.ebay.com.au/itm/mock005",
                "image_url": None,
                "listing_date": datetime.now().strftime("%Y-%m-%d"),
                "is_active": 1,
                "raw_data": None,
            },
            {
                "platform": "ebay_au",
                "platform_listing_id": "ebay_mock_006",
                "title": "Seiko Presage SRPD37J1 Cocktail Time",
                "description": "Japanese domestic model. Great condition with box.",
                "price_aud": 380.0,
                "currency": "AUD",
                "brand": "Seiko",
                "model": "SRPD37J1",
                "reference_number": "SRPD37J1",
                "condition": "Good",
                "box_papers": "Partial",
                "location": "Adelaide, SA",
                "seller_name": "sa_collector",
                "seller_type": "Private",
                "listing_url": "https://www.ebay.com.au/itm/mock006",
                "image_url": None,
                "listing_date": datetime.now().strftime("%Y-%m-%d"),
                "is_active": 1,
                "raw_data": None,
            },
        ]

        # Filter by query if it's specific enough
        query_lower = query.lower()
        if query_lower not in ("watch", "wristwatch", "watches"):
            filtered = [
                item for item in mock_items
                if query_lower in item["title"].lower()
                or query_lower in (item.get("brand") or "").lower()
                or query_lower in (item.get("model") or "").lower()
            ]
            return filtered[:max_results] if filtered else mock_items[:max_results]

        return mock_items[:max_results]
