"""
Gumtree Australia scraper — Playwright (headless Chromium) + BeautifulSoup.

Gumtree has no official API and blocks raw ``requests`` calls with Cloudflare /
WAF protections (403 Forbidden).  Using Playwright to render pages in a real
browser context bypasses these anti-bot measures.

The scraper:
  1. Launches a headless Chromium browser via Playwright (sync API).
  2. Navigates to Gumtree search pages and waits for content to load.
  3. Extracts the rendered HTML and parses it with BeautifulSoup.
  4. Falls back to mock data if Playwright is not installed or if
     the page still cannot be loaded (e.g., CAPTCHA).

Polite scraping delays are honoured between page loads.
"""

import json
import logging
import re
import time
from datetime import datetime
from typing import Optional

from bs4 import BeautifulSoup

from .base_scraper import BaseScraper

logger = logging.getLogger(__name__)

# Playwright is an optional heavyweight dependency.  Import lazily so the
# rest of the application still works when Playwright is not installed.
try:
    from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False


class GumtreeScraper(BaseScraper):
    """Scraper for Gumtree Australia watch listings using Playwright."""

    # Gumtree search URL pattern
    SEARCH_URL = "https://www.gumtree.com.au/s-watches/k0c18563"
    SEARCH_URL_WITH_QUERY = "https://www.gumtree.com.au/s-watches/{query}/k0c18563"

    def __init__(self):
        super().__init__("gumtree")
        gumtree_config = self.settings.get("gumtree", {})
        self.base_url = gumtree_config.get("base_url", "https://www.gumtree.com.au")
        self.max_pages = gumtree_config.get("max_pages_per_search", 5)
        self.delay = gumtree_config.get("request_delay_seconds", 2.0)
        self.user_agent = gumtree_config.get(
            "user_agent",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/125.0.0.0 Safari/537.36",
        )
        self.locations = gumtree_config.get("locations", ["sydney"])
        self._mock_mode = not PLAYWRIGHT_AVAILABLE
        if self._mock_mode:
            logger.warning(
                "Playwright is not installed. Gumtree scraper will run in mock mode. "
                "Install with: pip install playwright && python -m playwright install chromium"
            )

        # Playwright objects – created lazily in _ensure_browser()
        self._pw_context_mgr = None
        self._playwright = None
        self._browser = None
        self._page = None

    # ── Playwright lifecycle ──────────────────────────────────────────

    def _ensure_browser(self):
        """Lazily launch Playwright Chromium and create a page."""
        if self._page is not None:
            return
        if not PLAYWRIGHT_AVAILABLE:
            self._mock_mode = True
            return

        try:
            self._pw_context_mgr = sync_playwright()
            self._playwright = self._pw_context_mgr.start()
            self._browser = self._playwright.chromium.launch(
                headless=True,
                args=["--disable-blink-features=AutomationControlled"],
            )
            context = self._browser.new_context(
                user_agent=self.user_agent,
                viewport={"width": 1440, "height": 900},
                locale="en-AU",
                timezone_id="Australia/Sydney",
            )
            self._page = context.new_page()
            logger.info("Playwright: Chromium browser launched for Gumtree scraping.")
        except Exception as e:
            logger.error(f"Failed to launch Playwright browser: {e}")
            self._mock_mode = True

    def _close_browser(self):
        """Shut down the browser and Playwright process."""
        try:
            if self._browser:
                self._browser.close()
            if self._pw_context_mgr:
                self._pw_context_mgr.__exit__(None, None, None)
        except Exception:
            pass
        finally:
            self._page = None
            self._browser = None
            self._playwright = None
            self._pw_context_mgr = None

    def _fetch_page_html(self, url: str) -> Optional[str]:
        """Navigate to *url* in Playwright and return the rendered HTML."""
        self._ensure_browser()
        if self._mock_mode or self._page is None:
            return None

        try:
            response = self._page.goto(url, wait_until="domcontentloaded", timeout=30_000)

            # Hard 403 with empty body — site is blocking all traffic
            if response and response.status == 403:
                logger.warning(
                    "Gumtree: received 403 Forbidden (empty response). "
                    "The site may be blocking automated access. Switching to mock mode."
                )
                self._mock_mode = True
                return None

            # Give JS-rendered content a moment to settle
            self._page.wait_for_timeout(2000)

            # Check for Cloudflare / access-denied pages
            title = self._page.title().lower()
            if "access denied" in title or "just a moment" in title:
                logger.warning("Gumtree: Cloudflare challenge detected. Waiting…")
                try:
                    self._page.wait_for_selector(
                        "a.user-ad-row, [class*='ad-listing'], [data-adid]",
                        timeout=15_000,
                    )
                except Exception:
                    logger.warning("Gumtree: could not bypass Cloudflare. Switching to mock mode.")
                    self._mock_mode = True
                    return None

            html = self._page.content()

            # Empty body check (e.g., <html><head></head><body></body></html>)
            if len(html) < 200:
                logger.warning(
                    "Gumtree: page returned near-empty HTML (%d bytes). Switching to mock mode.",
                    len(html),
                )
                self._mock_mode = True
                return None

            return html

        except PlaywrightTimeout:
            logger.warning(f"Gumtree: page load timed out for {url}")
            return None
        except Exception as e:
            logger.error(f"Gumtree: Playwright navigation error: {e}")
            return None

    # ── Public scrape interface ───────────────────────────────────────

    def scrape(self, query: str, max_results: int = 100) -> list[dict]:
        """
        Search Gumtree for watch listings matching the query.

        Uses Playwright to load pages in a headless browser, then parses
        the rendered HTML with BeautifulSoup.  Falls back to mock data
        if Playwright is unavailable or if a page cannot be loaded.

        Args:
            query: Search string (e.g., "Seiko SKX007").
            max_results: Maximum number of results to return.

        Returns:
            List of normalised listing dicts.
        """
        if self._mock_mode:
            return self._mock_scrape(query, max_results)

        listings = []
        page = 1

        while page <= self.max_pages and len(listings) < max_results:
            url = self._build_search_url(query, page)
            logger.info(f"Gumtree: fetching page {page} for '{query}' — {url}")

            html = self._fetch_page_html(url)
            if html is None:
                if self._mock_mode:
                    return self._mock_scrape(query, max_results)
                break

            page_listings = self._parse_search_results(html)
            if not page_listings:
                break

            listings.extend(page_listings)
            page += 1

            # Polite delay between page loads
            time.sleep(self.delay)

        logger.info(f"Gumtree: scraped {len(listings)} listings for query '{query}'")
        return listings[:max_results]

    def scrape_all_watches(self) -> list[dict]:
        """Scrape general watch listings from Gumtree plus keyword-specific searches."""
        all_listings = []
        seen_ids = set()

        search_terms = [
            "watch", "seiko watch", "casio watch", "omega watch",
            "tissot watch", "orient watch", "citizen watch",
        ]

        try:
            for term in search_terms:
                results = self.scrape(term, max_results=50)
                for listing in results:
                    lid = listing.get("platform_listing_id")
                    if lid and lid not in seen_ids:
                        seen_ids.add(lid)
                        all_listings.append(listing)
                time.sleep(self.delay)
        finally:
            # Always clean up the browser when we're done
            self._close_browser()

        logger.info(f"Gumtree: total unique listings scraped: {len(all_listings)}")
        return all_listings

    def _build_search_url(self, query: str, page: int = 1) -> str:
        """Construct a Gumtree search URL."""
        query_slug = query.replace(" ", "-")
        url = f"{self.base_url}/s-watches/{query_slug}/page-{page}/k0c18563"
        return url

    def _parse_search_results(self, html: str) -> list[dict]:
        """Parse Gumtree search results page HTML into listing dicts."""
        soup = BeautifulSoup(html, "lxml")
        listings = []

        # Gumtree listings are typically in divs with user-content class or similar
        # The actual selectors may change — this handles common patterns
        ad_cards = soup.select("a.user-ad-row") or soup.select("div.user-ad-row")

        if not ad_cards:
            # Try alternative selectors (Gumtree changes their HTML periodically)
            ad_cards = soup.select("[class*='ad-listing']") or soup.select("[data-adid]")

        for card in ad_cards:
            try:
                listing = self._parse_ad_card(card)
                if listing:
                    listings.append(listing)
            except Exception as e:
                logger.debug(f"Failed to parse Gumtree ad card: {e}")
                continue

        return listings

    def _parse_ad_card(self, card) -> Optional[dict]:
        """Parse a single Gumtree ad card element into a listing dict."""
        # Extract listing ID
        ad_id = card.get("data-adid") or card.get("id", "").replace("ad-", "")
        if not ad_id:
            link = card.get("href", "") or card.select_one("a")
            if hasattr(link, "get"):
                href = link.get("href", "")
            elif isinstance(link, str):
                href = link
            else:
                href = ""
            ad_id_match = re.search(r'/(\d{10,})', href)
            ad_id = ad_id_match.group(1) if ad_id_match else None

        if not ad_id:
            return None

        # Title
        title_el = card.select_one("h3") or card.select_one("[class*='title']") or card.select_one("a")
        title = title_el.get_text(strip=True) if title_el else ""
        if not title:
            return None

        # Price
        price_el = card.select_one("[class*='price']") or card.select_one("p.ad-price")
        price_text = price_el.get_text(strip=True) if price_el else ""
        price = self._parse_price(price_text)
        if price is None or price <= 0:
            return None

        # Location
        location_el = card.select_one("[class*='location']") or card.select_one("span.localized-name")
        location = location_el.get_text(strip=True) if location_el else None

        # Image
        img_el = card.select_one("img")
        image_url = img_el.get("src") if img_el else None

        # Listing URL
        link_el = card if card.name == "a" else card.select_one("a")
        href = link_el.get("href", "") if link_el else ""
        listing_url = f"{self.base_url}{href}" if href and not href.startswith("http") else href

        # Extract brand/model from title
        brand, model = self._extract_brand_model(title)

        return {
            "platform": "gumtree",
            "platform_listing_id": f"gt_{ad_id}",
            "title": title,
            "description": None,
            "price_aud": price,
            "currency": "AUD",
            "brand": brand,
            "model": model,
            "reference_number": None,
            "condition": None,
            "box_papers": None,
            "location": location,
            "seller_name": None,
            "seller_type": "Private",
            "listing_url": listing_url,
            "image_url": image_url,
            "listing_date": None,
            "is_active": 1,
            "raw_data": None,
        }

    def _parse_price(self, price_text: str) -> Optional[float]:
        """Extract a numeric price from a string like '$450.00' or '$1,200'."""
        if not price_text:
            return None
        # Remove everything except digits, dots, and commas
        cleaned = re.sub(r'[^\d.,]', '', price_text)
        cleaned = cleaned.replace(",", "")
        try:
            return float(cleaned) if cleaned else None
        except ValueError:
            return None

    def _extract_brand_model(self, title: str) -> tuple[Optional[str], Optional[str]]:
        """Extract watch brand and model from a Gumtree listing title."""
        title_lower = title.lower()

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

        detected_model = None
        ref_patterns = [
            r'\b([A-Z]{2,4}[\-\s]?\d{3,6}[A-Z]?(?:[\-\.]\d{1,4}[A-Z]*)?)\b',
            r'\b(Ref\.?\s*[A-Z0-9\-\.]+)\b',
        ]
        for pattern in ref_patterns:
            match = re.search(pattern, title, re.IGNORECASE)
            if match:
                detected_model = match.group(1).strip()
                break

        return detected_brand, detected_model

    # ── Mock Mode ─────────────────────────────────────────────────────

    def _mock_scrape(self, query: str, max_results: int) -> list[dict]:
        """Return mock Gumtree listings for development/testing."""
        logger.info(f"Gumtree [MOCK]: generating sample listings for '{query}'")
        mock_items = [
            {
                "platform": "gumtree",
                "platform_listing_id": "gt_mock_001",
                "title": "Seiko SKX007 Dive Watch - Great Condition",
                "description": "Selling my Seiko SKX007. Runs perfectly. Some scratches on bezel.",
                "price_aud": 280.0,
                "currency": "AUD",
                "brand": "Seiko",
                "model": "SKX007",
                "reference_number": None,
                "condition": "Good",
                "box_papers": "No",
                "location": "Parramatta, NSW",
                "seller_name": None,
                "seller_type": "Private",
                "listing_url": "https://www.gumtree.com.au/s-ad/mock001",
                "image_url": None,
                "listing_date": datetime.now().strftime("%Y-%m-%d"),
                "is_active": 1,
                "raw_data": None,
            },
            {
                "platform": "gumtree",
                "platform_listing_id": "gt_mock_002",
                "title": "Casio G-Shock GA-2100-1A1 CasiOak - Brand New",
                "description": "Unwanted gift. Still in packaging.",
                "price_aud": 95.0,
                "currency": "AUD",
                "brand": "Casio",
                "model": "GA-2100-1A1",
                "reference_number": None,
                "condition": "New",
                "box_papers": "Yes",
                "location": "Richmond, VIC",
                "seller_name": None,
                "seller_type": "Private",
                "listing_url": "https://www.gumtree.com.au/s-ad/mock002",
                "image_url": None,
                "listing_date": datetime.now().strftime("%Y-%m-%d"),
                "is_active": 1,
                "raw_data": None,
            },
            {
                "platform": "gumtree",
                "platform_listing_id": "gt_mock_003",
                "title": "Tissot PRX Powermatic 80 Blue - Full Set",
                "description": "Selling to fund another purchase. Complete with box and papers.",
                "price_aud": 650.0,
                "currency": "AUD",
                "brand": "Tissot",
                "model": "PRX",
                "reference_number": None,
                "condition": "Like New",
                "box_papers": "Yes",
                "location": "South Brisbane, QLD",
                "seller_name": None,
                "seller_type": "Private",
                "listing_url": "https://www.gumtree.com.au/s-ad/mock003",
                "image_url": None,
                "listing_date": datetime.now().strftime("%Y-%m-%d"),
                "is_active": 1,
                "raw_data": None,
            },
            {
                "platform": "gumtree",
                "platform_listing_id": "gt_mock_004",
                "title": "Omega Speedmaster Moonwatch - Hesalite 3861 Movement",
                "description": "2023 model. Some light wear on clasp. Keeping excellent time.",
                "price_aud": 7200.0,
                "currency": "AUD",
                "brand": "Omega",
                "model": "Speedmaster",
                "reference_number": None,
                "condition": "Good",
                "box_papers": "Yes",
                "location": "Bondi, NSW",
                "seller_name": None,
                "seller_type": "Private",
                "listing_url": "https://www.gumtree.com.au/s-ad/mock004",
                "image_url": None,
                "listing_date": datetime.now().strftime("%Y-%m-%d"),
                "is_active": 1,
                "raw_data": None,
            },
            {
                "platform": "gumtree",
                "platform_listing_id": "gt_mock_005",
                "title": "Orient Bambino V2 White Dial Automatic",
                "description": "Barely worn. Stunning dress watch. Comes with original box.",
                "price_aud": 170.0,
                "currency": "AUD",
                "brand": "Orient",
                "model": "Bambino",
                "reference_number": None,
                "condition": "Like New",
                "box_papers": "Partial",
                "location": "Fremantle, WA",
                "seller_name": None,
                "seller_type": "Private",
                "listing_url": "https://www.gumtree.com.au/s-ad/mock005",
                "image_url": None,
                "listing_date": datetime.now().strftime("%Y-%m-%d"),
                "is_active": 1,
                "raw_data": None,
            },
            {
                "platform": "gumtree",
                "platform_listing_id": "gt_mock_006",
                "title": "Seiko Presage Cocktail Time SRPD37",
                "description": "Gorgeous blue dial. Light wear. No box, just the watch.",
                "price_aud": 290.0,
                "currency": "AUD",
                "brand": "Seiko",
                "model": "SRPD37",
                "reference_number": None,
                "condition": "Good",
                "box_papers": "No",
                "location": "North Adelaide, SA",
                "seller_name": None,
                "seller_type": "Private",
                "listing_url": "https://www.gumtree.com.au/s-ad/mock006",
                "image_url": None,
                "listing_date": datetime.now().strftime("%Y-%m-%d"),
                "is_active": 1,
                "raw_data": None,
            },
        ]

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
