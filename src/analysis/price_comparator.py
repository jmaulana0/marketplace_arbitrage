"""
Price comparator - compares matched listings across platforms and identifies
arbitrage opportunities.

This module coordinates the item matcher and profit calculator to produce
a ranked list of opportunities ready for reporting.
"""

import logging
from typing import Optional

from ..matching.item_matcher import ItemMatcher
from ..matching.watch_catalog import WATCH_CATALOG
from .profit_calculator import ProfitCalculator

logger = logging.getLogger(__name__)


class PriceComparator:
    """Compares prices across platforms and identifies arbitrage opportunities."""

    def __init__(
        self,
        min_margin_pct: float = 15.0,
        min_profit_aud: float = 30.0,
    ):
        self.matcher = ItemMatcher()
        self.calculator = ProfitCalculator()
        self.min_margin_pct = min_margin_pct
        self.min_profit_aud = min_profit_aud

    def analyze(self, all_listings: list[dict]) -> list[dict]:
        """
        Analyze all listings to find arbitrage opportunities.

        Args:
            all_listings: Combined list of listings from all platforms.

        Returns:
            Sorted list of opportunity dicts, best margin first.
            Each opportunity includes:
                - brand, model
                - buy_price, buy_platform, buy_listing_url
                - sell_price, sell_platform
                - net_profit, margin_pct
                - avg_market_price, rrp
                - price_trend (if historical data available)
                - all_listings (for the matched model)
        """
        # Step 1: Group listings by matched watch model
        grouped = self.matcher.match_listings(all_listings)

        if not grouped:
            logger.warning("No listings could be matched to known watch models.")
            return []

        # Step 2: For each group, find the best arbitrage opportunity
        opportunities = []

        for key, listings in grouped.items():
            brand, model = key.split("|", 1)

            # Get catalog reference data
            catalog_entry = self._find_catalog_entry(brand, model)
            avg_market_price = catalog_entry.get("avg_resale_aud") if catalog_entry else None
            rrp = catalog_entry.get("rrp_aud") if catalog_entry else None

            # Need listings from at least 2 platforms, or 1 platform + market avg
            platforms = set(l.get("platform") for l in listings)
            if len(platforms) < 2 and avg_market_price is None:
                continue

            # Find best arbitrage
            best = self.calculator.find_best_arbitrage(listings, avg_market_price)

            if best and best["is_profitable"]:
                # Apply minimum thresholds
                if best["margin_pct"] < self.min_margin_pct:
                    continue
                if best["net_profit"] < self.min_profit_aud:
                    continue

                buy_listing = best.get("buy_listing", {})
                sell_listing = best.get("sell_listing")

                opportunity = {
                    "brand": brand,
                    "model": model,
                    "buy_price": best["buy_price"],
                    "buy_platform": best["buy_platform"],
                    "buy_listing_title": buy_listing.get("title", ""),
                    "buy_listing_url": buy_listing.get("listing_url", ""),
                    "buy_condition": buy_listing.get("condition", ""),
                    "buy_location": buy_listing.get("location", ""),
                    "sell_price": best["sell_price"],
                    "sell_platform": best["sell_platform"],
                    "sell_listing_url": sell_listing.get("listing_url", "") if sell_listing else "",
                    "platform_fee": best["platform_fee"],
                    "payment_fee": best["payment_fee"],
                    "shipping_cost": best["shipping_cost"],
                    "total_costs": best["total_costs"],
                    "net_profit": best["net_profit"],
                    "margin_pct": best["margin_pct"],
                    "avg_market_price": avg_market_price,
                    "rrp": rrp,
                    "price_vs_rrp_pct": round((best["buy_price"] / rrp * 100), 1) if rrp else None,
                    "price_vs_avg_pct": round((best["buy_price"] / avg_market_price * 100), 1) if avg_market_price else None,
                    "num_listings": len(listings),
                    "platforms_found": sorted(platforms),
                    "sell_price_source": best.get("sell_price_source", "cross_platform_listing"),
                }
                opportunities.append(opportunity)

        # Sort by margin descending
        opportunities.sort(key=lambda x: x["margin_pct"], reverse=True)

        logger.info(
            f"PriceComparator: found {len(opportunities)} opportunities "
            f"above {self.min_margin_pct}% margin / ${self.min_profit_aud} profit."
        )
        return opportunities

    def _find_catalog_entry(self, brand: str, model: str) -> Optional[dict]:
        """Look up a catalog entry by brand and model."""
        for entry in WATCH_CATALOG:
            if entry["brand"].lower() == brand.lower() and entry["model"].lower() == model.lower():
                return entry
        return None

    def get_price_summary(self, listings: list[dict], brand: str, model: str) -> dict:
        """
        Generate a price summary for a specific watch model across platforms.

        Args:
            listings: Listings matched to this model.
            brand: Watch brand.
            model: Watch model.

        Returns:
            Dict with min_price, max_price, avg_price, median_price,
            num_listings, price_by_platform.
        """
        prices = [l["price_aud"] for l in listings if l.get("price_aud", 0) > 0]
        if not prices:
            return {"num_listings": 0}

        prices_sorted = sorted(prices)
        n = len(prices_sorted)

        # Group by platform
        price_by_platform = {}
        for l in listings:
            p = l.get("platform", "unknown")
            if p not in price_by_platform:
                price_by_platform[p] = []
            price_by_platform[p].append(l.get("price_aud", 0))

        avg_prices_by_platform = {
            p: round(sum(v) / len(v), 2) for p, v in price_by_platform.items()
        }

        return {
            "brand": brand,
            "model": model,
            "min_price": prices_sorted[0],
            "max_price": prices_sorted[-1],
            "avg_price": round(sum(prices) / n, 2),
            "median_price": prices_sorted[n // 2],
            "spread": round(prices_sorted[-1] - prices_sorted[0], 2),
            "num_listings": n,
            "price_by_platform": avg_prices_by_platform,
        }
