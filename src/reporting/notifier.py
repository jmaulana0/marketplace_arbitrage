"""
Notifier - sends alerts for high-value arbitrage opportunities.

Supports:
  - Console output (default)
  - Email via SMTP
"""

import logging
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

import yaml

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class Notifier:
    """Sends notifications for arbitrage opportunities."""

    def __init__(self, settings: Optional[dict] = None):
        if settings is None:
            settings_path = os.path.join(PROJECT_ROOT, "config", "settings.yaml")
            if os.path.exists(settings_path):
                with open(settings_path, "r") as f:
                    settings = yaml.safe_load(f) or {}
            else:
                settings = {}

        notif_config = settings.get("notifications", {})
        self.enabled = notif_config.get("enabled", True)
        self.method = notif_config.get("method", "console")
        self.email_config = notif_config.get("email", {})

    def notify(self, opportunities: list[dict], report_paths: Optional[dict] = None):
        """
        Send notifications about arbitrage opportunities.

        Args:
            opportunities: List of opportunity dicts.
            report_paths: Dict of format -> file path from report generation.
        """
        if not self.enabled:
            logger.info("Notifications are disabled.")
            return

        if not opportunities:
            logger.info("No opportunities to notify about.")
            return

        if self.method == "console":
            self._notify_console(opportunities)
        elif self.method == "email":
            self._notify_email(opportunities, report_paths)
        else:
            logger.warning(f"Unknown notification method: {self.method}")

    def _notify_console(self, opportunities: list[dict]):
        """Print a summary of top opportunities to the console."""
        print(f"\n🔔 ARBITRAGE ALERTS — {len(opportunities)} opportunities found!\n")

        for i, opp in enumerate(opportunities[:10], 1):
            platform_display = {
                "ebay_au": "eBay AU",
                "gumtree": "Gumtree",
                "facebook_marketplace": "FB Mkt",
                "carousell": "Carousell",
            }
            buy_from = platform_display.get(opp["buy_platform"], opp["buy_platform"])
            sell_on = platform_display.get(opp["sell_platform"], opp["sell_platform"])

            print(
                f"  {i}. {opp['brand']} {opp['model']}\n"
                f"     💰 Buy: ${opp['buy_price']:,.0f} on {buy_from}\n"
                f"     💵 Sell: ${opp['sell_price']:,.0f} on {sell_on}\n"
                f"     📈 Profit: ${opp['net_profit']:,.0f} ({opp['margin_pct']:.1f}% margin)\n"
                f"     🔗 {opp.get('buy_listing_url', 'N/A')}\n"
            )

        if len(opportunities) > 10:
            print(f"  ... and {len(opportunities) - 10} more. Check the full report.\n")

    def _notify_email(self, opportunities: list[dict],
                      report_paths: Optional[dict] = None):
        """Send an email summary of arbitrage opportunities."""
        smtp_server = self.email_config.get("smtp_server", "smtp.gmail.com")
        smtp_port = self.email_config.get("smtp_port", 587)
        sender = self.email_config.get("sender_email", "")
        password = self.email_config.get("sender_password", "")
        recipient = self.email_config.get("recipient_email", "")

        if not all([sender, password, recipient]):
            logger.warning("Email not configured. Falling back to console.")
            self._notify_console(opportunities)
            return

        # Build email body
        subject = f"🔔 Marketplace Arbitrage: {len(opportunities)} opportunities found"

        body_lines = [
            f"Found {len(opportunities)} arbitrage opportunities:\n",
        ]
        for i, opp in enumerate(opportunities[:20], 1):
            body_lines.append(
                f"{i}. {opp['brand']} {opp['model']} — "
                f"Buy ${opp['buy_price']:,.0f} → Sell ${opp['sell_price']:,.0f} "
                f"(profit: ${opp['net_profit']:,.0f}, margin: {opp['margin_pct']:.1f}%)"
            )

        body = "\n".join(body_lines)

        try:
            msg = MIMEMultipart()
            msg["From"] = sender
            msg["To"] = recipient
            msg["Subject"] = subject
            msg.attach(MIMEText(body, "plain"))

            # Attach HTML report if available
            if report_paths and "html" in report_paths:
                html_path = report_paths["html"]
                if os.path.exists(html_path):
                    with open(html_path, "r") as f:
                        html_content = f.read()
                    msg.attach(MIMEText(html_content, "html"))

            with smtplib.SMTP(smtp_server, smtp_port) as server:
                server.starttls()
                server.login(sender, password)
                server.send_message(msg)

            logger.info(f"Email notification sent to {recipient}")
        except Exception as e:
            logger.error(f"Failed to send email notification: {e}")
            self._notify_console(opportunities)
