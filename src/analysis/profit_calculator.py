"""
Profit calculator - estimates net profit and margin for arbitrage opportunities.

Accounts for:
  - Platform selling fees (eBay ~13%, Gumtree 0%, FB Marketplace 0%)
  - Payment processing fees (PayPal/Stripe ~2.6% + $0.30)
  - Estimated shipping costs
  - Packaging costs
  - Optional time cost per transaction
"""

import logging
import os
from typing import Optional

import yaml

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class ProfitCalculator:
    """Calculates net profit and margin for buy/sell arbitrage opportunities."""

    def __init__(self, fees_path: Optional[str] = None):
        self.fees_path = fees_path or os.path.join(PROJECT_ROOT, "config", "fees.yaml")
        self.fee_schedule = self._load_fees()

    def _load_fees(self) -> dict:
        """Load fee schedule from config/fees.yaml."""
        if os.path.exists(self.fees_path):
            with open(self.fees_path, "r") as f:
                return yaml.safe_load(f) or {}
        logger.warning(f"Fee schedule not found at {self.fees_path}, using defaults.")
        return self._default_fees()

    def _default_fees(self) -> dict:
        """Fallback fee schedule if YAML file is missing."""
        return {
            "platforms": {
                "ebay_au": {
                    "name": "eBay Australia",
                    "selling_fees": {"final_value_fee_pct": 13.0, "insertion_fee_aud": 0.0},
                    "payment_processing": {"fee_pct": 2.6, "fee_fixed_aud": 0.30},
                    "typical_shipping_aud": 15.0,
                },
                "gumtree": {
                    "name": "Gumtree",
                    "selling_fees": {"final_value_fee_pct": 0.0, "insertion_fee_aud": 0.0},
                    "payment_processing": {"fee_pct": 0.0, "fee_fixed_aud": 0.0},
                    "typical_shipping_aud": 0.0,
                },
                "facebook_marketplace": {
                    "name": "Facebook Marketplace",
                    "selling_fees": {"final_value_fee_pct": 0.0, "insertion_fee_aud": 0.0},
                    "payment_processing": {"fee_pct": 0.0, "fee_fixed_aud": 0.0},
                    "typical_shipping_aud": 0.0,
                },
            },
            "general_costs": {
                "packaging_aud": 5.0,
                "time_cost_per_transaction_aud": 0.0,
            },
        }

    def get_platform_fees(self, platform: str) -> dict:
        """Get fee config for a given platform."""
        platforms = self.fee_schedule.get("platforms", {})
        return platforms.get(platform, platforms.get("gumtree", {}))

    def calculate(
        self,
        buy_price: float,
        buy_platform: str,
        sell_price: float,
        sell_platform: str,
        shipping_override: Optional[float] = None,
    ) -> dict:
        """
        Calculate arbitrage profit and margin.

        Args:
            buy_price: Price to buy the item (AUD).
            buy_platform: Platform identifier (e.g., 'gumtree', 'ebay_au').
            sell_price: Expected selling price (AUD).
            sell_platform: Platform to sell on.
            shipping_override: Override the default shipping estimate.

        Returns:
            Dict with:
                - buy_price, sell_price
                - platform_fee: selling platform's final value fee
                - payment_fee: payment processing fee
                - shipping_cost: estimated shipping
                - packaging_cost
                - time_cost
                - total_costs: sum of all costs
                - net_profit: sell_price - buy_price - total_costs
                - margin_pct: net_profit / buy_price * 100
                - is_profitable: bool
        """
        sell_fees = self.get_platform_fees(sell_platform)
        general_costs = self.fee_schedule.get("general_costs", {})

        # Platform selling fee
        selling_fee_pct = sell_fees.get("selling_fees", {}).get("final_value_fee_pct", 0.0)
        insertion_fee = sell_fees.get("selling_fees", {}).get("insertion_fee_aud", 0.0)
        platform_fee = (sell_price * selling_fee_pct / 100.0) + insertion_fee

        # Payment processing fee
        payment_pct = sell_fees.get("payment_processing", {}).get("fee_pct", 0.0)
        payment_fixed = sell_fees.get("payment_processing", {}).get("fee_fixed_aud", 0.0)
        payment_fee = (sell_price * payment_pct / 100.0) + payment_fixed

        # Shipping
        if shipping_override is not None:
            shipping_cost = shipping_override
        else:
            shipping_cost = sell_fees.get("typical_shipping_aud", 0.0)

        # Packaging
        packaging_cost = general_costs.get("packaging_aud", 5.0)

        # Time cost
        time_cost = general_costs.get("time_cost_per_transaction_aud", 0.0)

        # Totals
        total_costs = platform_fee + payment_fee + shipping_cost + packaging_cost + time_cost
        net_profit = sell_price - buy_price - total_costs
        margin_pct = (net_profit / buy_price * 100.0) if buy_price > 0 else 0.0

        return {
            "buy_price": buy_price,
            "buy_platform": buy_platform,
            "sell_price": sell_price,
            "sell_platform": sell_platform,
            "platform_fee": round(platform_fee, 2),
            "payment_fee": round(payment_fee, 2),
            "shipping_cost": round(shipping_cost, 2),
            "packaging_cost": round(packaging_cost, 2),
            "time_cost": round(time_cost, 2),
            "total_costs": round(total_costs, 2),
            "net_profit": round(net_profit, 2),
            "margin_pct": round(margin_pct, 1),
            "is_profitable": net_profit > 0,
        }

    def find_best_arbitrage(
        self,
        listings: list[dict],
        avg_market_price: Optional[float] = None,
    ) -> Optional[dict]:
        """
        Given a list of same-model listings across platforms, find the best
        buy-low-sell-high opportunity.

        Args:
            listings: List of listing dicts (must have 'platform' and 'price_aud').
            avg_market_price: If provided, use as the sell price estimate for
                              platforms where we don't have a specific listing.

        Returns:
            The best opportunity dict, or None if no profitable option exists.
        """
        if len(listings) < 2 and avg_market_price is None:
            return None

        best_opportunity = None
        best_margin = float("-inf")

        # Sort by price to find the cheapest (buy candidate)
        sorted_listings = sorted(listings, key=lambda x: x.get("price_aud", float("inf")))

        for i, buy_listing in enumerate(sorted_listings):
            buy_price = buy_listing.get("price_aud", 0)
            buy_platform = buy_listing.get("platform", "")

            if buy_price <= 0:
                continue

            # Compare against every other listing as potential sell price
            for j, sell_listing in enumerate(sorted_listings):
                if i == j:
                    continue
                sell_price = sell_listing.get("price_aud", 0)
                sell_platform = sell_listing.get("platform", "")

                if sell_price <= buy_price:
                    continue

                calc = self.calculate(buy_price, buy_platform, sell_price, sell_platform)
                if calc["net_profit"] > 0 and calc["margin_pct"] > best_margin:
                    best_margin = calc["margin_pct"]
                    best_opportunity = {
                        **calc,
                        "buy_listing": buy_listing,
                        "sell_listing": sell_listing,
                    }

            # Also compare against avg market price if available
            if avg_market_price and avg_market_price > buy_price:
                # Assume selling on eBay if we're using market average
                sell_platform = "ebay_au"
                calc = self.calculate(buy_price, buy_platform, avg_market_price, sell_platform)
                if calc["net_profit"] > 0 and calc["margin_pct"] > best_margin:
                    best_margin = calc["margin_pct"]
                    best_opportunity = {
                        **calc,
                        "buy_listing": buy_listing,
                        "sell_listing": None,
                        "sell_price_source": "avg_market_price",
                    }

        return best_opportunity
