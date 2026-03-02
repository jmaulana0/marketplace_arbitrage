"""
Base scraper - abstract interface that all platform scrapers must implement.
"""

import os
import yaml
from abc import ABC, abstractmethod
from typing import Optional

# Project root
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class BaseScraper(ABC):
    """Abstract base class for marketplace scrapers."""

    def __init__(self, platform_name: str):
        self.platform_name = platform_name
        self.settings = self._load_settings()

    def _load_settings(self) -> dict:
        """Load settings from config/settings.yaml."""
        settings_path = os.path.join(PROJECT_ROOT, "config", "settings.yaml")
        if os.path.exists(settings_path):
            with open(settings_path, "r") as f:
                return yaml.safe_load(f) or {}
        return {}

    @abstractmethod
    def scrape(self, query: str, max_results: int = 100) -> list[dict]:
        """
        Scrape listings for the given search query.

        Args:
            query: Search term (e.g., "Seiko SKX007").
            max_results: Maximum number of listings to return.

        Returns:
            List of listing dicts with standardised fields:
                - platform: str
                - platform_listing_id: str
                - title: str
                - description: str | None
                - price_aud: float
                - currency: str
                - brand: str | None
                - model: str | None
                - reference_number: str | None
                - condition: str | None
                - box_papers: str | None
                - location: str | None
                - seller_name: str | None
                - seller_type: str | None
                - listing_url: str | None
                - image_url: str | None
                - listing_date: str | None
                - raw_data: str | None
        """
        pass

    @abstractmethod
    def scrape_all_watches(self) -> list[dict]:
        """
        Scrape all watch-related listings using predefined search keywords.

        Returns:
            Combined list of listing dicts from all keyword searches.
        """
        pass

    def normalize_listing(self, raw: dict) -> dict:
        """
        Normalize a raw scraped item into the standard listing format.
        Subclasses should override this to map platform-specific fields.
        """
        return {
            "platform": self.platform_name,
            "platform_listing_id": raw.get("id"),
            "title": raw.get("title", ""),
            "description": raw.get("description"),
            "price_aud": float(raw.get("price", 0)),
            "currency": raw.get("currency", "AUD"),
            "brand": raw.get("brand"),
            "model": raw.get("model"),
            "reference_number": raw.get("reference_number"),
            "condition": raw.get("condition"),
            "box_papers": raw.get("box_papers"),
            "location": raw.get("location"),
            "seller_name": raw.get("seller_name"),
            "seller_type": raw.get("seller_type"),
            "listing_url": raw.get("url"),
            "image_url": raw.get("image_url"),
            "listing_date": raw.get("listing_date"),
            "is_active": 1,
            "raw_data": None,
        }
