"""
Daily report generator - produces CSV and HTML reports of arbitrage opportunities.

Generates a formatted table showing the top opportunities found, including
buy/sell prices, profit margins, and comparison with market averages.
"""

import csv
import logging
import os
from datetime import datetime
from typing import Optional

from tabulate import tabulate

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class DailyReport:
    """Generates daily arbitrage opportunity reports in multiple formats."""

    def __init__(self, output_dir: Optional[str] = None):
        self.output_dir = output_dir or os.path.join(PROJECT_ROOT, "data", "reports")
        os.makedirs(self.output_dir, exist_ok=True)
        self.date_str = datetime.now().strftime("%Y-%m-%d")

    def generate(
        self,
        opportunities: list[dict],
        formats: Optional[list[str]] = None,
    ) -> dict[str, str]:
        """
        Generate reports in the specified formats.

        Args:
            opportunities: List of opportunity dicts from PriceComparator.
            formats: List of format strings: 'csv', 'html', 'console'.
                     Defaults to all three.

        Returns:
            Dict of format -> file path (or 'console' -> output string).
        """
        if formats is None:
            formats = ["csv", "html", "console"]

        results = {}

        if "console" in formats:
            results["console"] = self._generate_console(opportunities)

        if "csv" in formats:
            results["csv"] = self._generate_csv(opportunities)

        if "html" in formats:
            results["html"] = self._generate_html(opportunities)

        return results

    def _generate_console(self, opportunities: list[dict]) -> str:
        """Generate a console-friendly table output."""
        if not opportunities:
            output = "\n📊 Daily Arbitrage Report — No opportunities found today.\n"
            print(output)
            return output

        # Build table data
        headers = [
            "Item", "Buy $", "Buy From", "Sell $", "Sell On",
            "Profit", "Margin", "Avg Mkt", "RRP", "vs Avg"
        ]

        rows = []
        for opp in opportunities:
            item_name = f"{opp['brand']} {opp['model']}"
            if len(item_name) > 25:
                item_name = item_name[:22] + "..."

            avg_mkt = f"${opp['avg_market_price']:,.0f}" if opp.get("avg_market_price") else "—"
            rrp = f"${opp['rrp']:,.0f}" if opp.get("rrp") else "—"
            vs_avg = f"{opp['price_vs_avg_pct']:.0f}%" if opp.get("price_vs_avg_pct") else "—"

            platform_display = {
                "ebay_au": "eBay AU",
                "gumtree": "Gumtree",
                "facebook_marketplace": "FB Mkt",
                "carousell": "Carousell",
            }

            rows.append([
                item_name,
                f"${opp['buy_price']:,.0f}",
                platform_display.get(opp["buy_platform"], opp["buy_platform"]),
                f"${opp['sell_price']:,.0f}",
                platform_display.get(opp["sell_platform"], opp["sell_platform"]),
                f"${opp['net_profit']:,.0f}",
                f"{opp['margin_pct']:.1f}%",
                avg_mkt,
                rrp,
                vs_avg,
            ])

        table = tabulate(rows, headers=headers, tablefmt="rounded_grid")

        output = (
            f"\n{'='*80}\n"
            f"📊 DAILY ARBITRAGE REPORT — {self.date_str}\n"
            f"{'='*80}\n\n"
            f"Found {len(opportunities)} opportunities:\n\n"
            f"{table}\n\n"
            f"{'='*80}\n"
        )

        print(output)
        return output

    def _generate_csv(self, opportunities: list[dict]) -> str:
        """Generate a CSV report file."""
        filename = f"arbitrage_report_{self.date_str}.csv"
        filepath = os.path.join(self.output_dir, filename)

        fieldnames = [
            "brand", "model", "buy_price", "buy_platform", "buy_listing_url",
            "buy_condition", "buy_location",
            "sell_price", "sell_platform", "sell_listing_url",
            "platform_fee", "payment_fee", "shipping_cost", "total_costs",
            "net_profit", "margin_pct",
            "avg_market_price", "rrp", "price_vs_rrp_pct", "price_vs_avg_pct",
            "num_listings", "platforms_found", "sell_price_source",
        ]

        with open(filepath, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            for opp in opportunities:
                row = {**opp}
                row["platforms_found"] = ", ".join(opp.get("platforms_found", []))
                writer.writerow(row)

        logger.info(f"CSV report written to {filepath}")
        return filepath

    def _html_summary_stats(self, opportunities: list[dict]) -> str:
        """Build the summary stats fragment for the HTML report header."""
        if not opportunities:
            return " | No opportunities found today."
        best = opportunities[0]
        highest_profit = max(o["net_profit"] for o in opportunities)
        return (
            f" | Best margin: <strong>{best['margin_pct']:.1f}%</strong>"
            f" ({best['brand']} {best['model']}) |"
            f" Highest profit: <strong>${highest_profit:,.0f}</strong>"
        )

    def _generate_html(self, opportunities: list[dict]) -> str:
        """Generate an HTML report file."""
        filename = f"arbitrage_report_{self.date_str}.html"
        filepath = os.path.join(self.output_dir, filename)

        platform_display = {
            "ebay_au": "eBay AU",
            "gumtree": "Gumtree",
            "facebook_marketplace": "FB Mkt",
            "carousell": "Carousell",
        }

        # Build HTML table rows
        table_rows = ""
        for opp in opportunities:
            buy_link = opp.get("buy_listing_url", "")
            buy_platform = platform_display.get(opp["buy_platform"], opp["buy_platform"])
            sell_platform = platform_display.get(opp["sell_platform"], opp["sell_platform"])
            avg_mkt = f"${opp['avg_market_price']:,.0f}" if opp.get("avg_market_price") else "—"
            rrp = f"${opp['rrp']:,.0f}" if opp.get("rrp") else "—"

            # Colour-code margin
            margin = opp["margin_pct"]
            if margin >= 30:
                margin_class = "high-margin"
            elif margin >= 20:
                margin_class = "medium-margin"
            else:
                margin_class = "low-margin"

            table_rows += f"""
            <tr>
                <td><strong>{opp['brand']} {opp['model']}</strong></td>
                <td>${opp['buy_price']:,.0f}</td>
                <td><a href="{buy_link}" target="_blank">{buy_platform}</a></td>
                <td>${opp['sell_price']:,.0f}</td>
                <td>{sell_platform}</td>
                <td><strong>${opp['net_profit']:,.0f}</strong></td>
                <td class="{margin_class}"><strong>{margin:.1f}%</strong></td>
                <td>{avg_mkt}</td>
                <td>{rrp}</td>
                <td>${opp['total_costs']:,.0f}</td>
            </tr>"""

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Arbitrage Report — {self.date_str}</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
               margin: 20px; background: #f5f5f5; color: #333; }}
        h1 {{ color: #1a1a2e; }}
        .summary {{ background: #fff; padding: 15px 20px; border-radius: 8px;
                   margin-bottom: 20px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
        table {{ width: 100%; border-collapse: collapse; background: #fff;
                border-radius: 8px; overflow: hidden; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
        th {{ background: #1a1a2e; color: #fff; padding: 12px 10px; text-align: left; }}
        td {{ padding: 10px; border-bottom: 1px solid #eee; }}
        tr:hover {{ background: #f8f9fa; }}
        a {{ color: #0066cc; text-decoration: none; }}
        a:hover {{ text-decoration: underline; }}
        .high-margin {{ color: #28a745; font-weight: bold; }}
        .medium-margin {{ color: #ffc107; font-weight: bold; }}
        .low-margin {{ color: #dc3545; font-weight: bold; }}
        .footer {{ margin-top: 20px; font-size: 0.85em; color: #666; }}
    </style>
</head>
<body>
    <h1>📊 Marketplace Arbitrage Report</h1>
    <p>Generated on {self.date_str}</p>

    <div class="summary">
        <strong>{len(opportunities)}</strong> opportunities found{self._html_summary_stats(opportunities)}
    </div>

    <table>
        <thead>
            <tr>
                <th>Item</th><th>Buy $</th><th>Buy From</th>
                <th>Sell $</th><th>Sell On</th><th>Net Profit</th>
                <th>Margin</th><th>Avg Mkt</th><th>RRP</th><th>Costs</th>
            </tr>
        </thead>
        <tbody>
            {table_rows}
        </tbody>
    </table>

    <div class="footer">
        <p>Costs include platform fees, payment processing, shipping, and packaging.</p>
        <p>Marketplace Arbitrage Tracker — automated report.</p>
    </div>
</body>
</html>"""

        with open(filepath, "w") as f:
            f.write(html)

        logger.info(f"HTML report written to {filepath}")
        return filepath
