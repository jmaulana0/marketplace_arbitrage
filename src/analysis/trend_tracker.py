"""
Trend tracker - tracks historical price data and computes trends.

Provides rolling averages, trend direction (rising/stable/falling),
and price-vs-average comparisons for the daily report.
"""

import logging
from datetime import datetime, timedelta
from typing import Optional

from ..storage.database import Database

logger = logging.getLogger(__name__)


class TrendTracker:
    """Tracks and analyses price trends for watch models."""

    # Trend thresholds
    RISING_THRESHOLD = 5.0    # % above rolling avg = "rising"
    FALLING_THRESHOLD = -5.0  # % below rolling avg = "falling"

    def __init__(self, db: Database):
        self.db = db

    def record_prices_from_listings(self, listings: list[dict]):
        """
        Record price data points from a batch of scraped listings.

        Args:
            listings: List of listing dicts with brand, model, platform, price_aud.
        """
        count = 0
        for listing in listings:
            brand = listing.get("brand")
            model = listing.get("model")
            platform = listing.get("platform", "")
            price = listing.get("price_aud", 0)

            if brand and model and price > 0:
                self.db.record_price(brand, model, platform, price,
                                     listing_id=listing.get("id"))
                count += 1

        logger.info(f"TrendTracker: recorded {count} price data points.")

    def get_trend(self, brand: str, model: str, window_days: int = 30) -> dict:
        """
        Calculate the price trend for a given watch model.

        Args:
            brand: Watch brand.
            model: Watch model.
            window_days: Number of days for the rolling average.

        Returns:
            Dict with:
                - current_avg: latest average price
                - rolling_avg: average over the window
                - change_pct: percentage change vs rolling avg
                - direction: "rising" | "stable" | "falling" | "insufficient_data"
                - data_points: number of price records used
        """
        history = self.db.get_price_history(brand, model, limit=500)

        if len(history) < 3:
            return {
                "current_avg": None,
                "rolling_avg": None,
                "change_pct": None,
                "direction": "insufficient_data",
                "data_points": len(history),
            }

        # Split into recent (last 7 days) and window
        now = datetime.utcnow()
        recent_cutoff = (now - timedelta(days=7)).isoformat()
        window_cutoff = (now - timedelta(days=window_days)).isoformat()

        recent_prices = [
            h["price_aud"] for h in history
            if h["recorded_at"] >= recent_cutoff
        ]
        window_prices = [
            h["price_aud"] for h in history
            if h["recorded_at"] >= window_cutoff
        ]

        if not recent_prices:
            recent_prices = [h["price_aud"] for h in history[:5]]
        if not window_prices:
            window_prices = [h["price_aud"] for h in history]

        current_avg = sum(recent_prices) / len(recent_prices)
        rolling_avg = sum(window_prices) / len(window_prices)

        if rolling_avg > 0:
            change_pct = ((current_avg - rolling_avg) / rolling_avg) * 100
        else:
            change_pct = 0.0

        if change_pct >= self.RISING_THRESHOLD:
            direction = "rising"
        elif change_pct <= self.FALLING_THRESHOLD:
            direction = "falling"
        else:
            direction = "stable"

        return {
            "current_avg": round(current_avg, 2),
            "rolling_avg": round(rolling_avg, 2),
            "change_pct": round(change_pct, 1),
            "direction": direction,
            "data_points": len(window_prices),
        }
