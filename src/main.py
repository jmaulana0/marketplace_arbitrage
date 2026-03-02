"""
Main orchestrator - coordinates the full pipeline:

  1. Scrape listings from all configured platforms
  2. Store listings in the database
  3. Match listings to known watch models
  4. Compare prices and identify arbitrage opportunities
  5. Record price history for trend analysis
  6. Generate daily reports (CSV, HTML, console)
  7. Send notifications for top opportunities

Usage:
    python -m src.main              # Run once
    python -m src.main --schedule   # Run on a daily schedule
"""

import argparse
import logging
import os
import sys
from datetime import datetime

import yaml

# Ensure project root is in path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.scrapers.ebay_scraper import EbayScraper
from src.scrapers.gumtree_scraper import GumtreeScraper
from src.matching.item_matcher import ItemMatcher
from src.matching.watch_catalog import seed_watch_catalog
from src.analysis.price_comparator import PriceComparator
from src.analysis.profit_calculator import ProfitCalculator
from src.analysis.trend_tracker import TrendTracker
from src.reporting.daily_report import DailyReport
from src.reporting.notifier import Notifier
from src.storage.database import Database

# ── Logging Setup ─────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("marketplace_arbitrage")


def load_settings() -> dict:
    """Load application settings from config/settings.yaml."""
    settings_path = os.path.join(PROJECT_ROOT, "config", "settings.yaml")
    if os.path.exists(settings_path):
        with open(settings_path, "r") as f:
            return yaml.safe_load(f) or {}
    logger.warning("No settings.yaml found. Using defaults.")
    return {}


def run_pipeline():
    """Execute the full scrape → analyse → report pipeline."""
    settings = load_settings()
    general = settings.get("general", {})
    min_margin = general.get("min_profit_margin_pct", 15.0)
    min_profit = general.get("min_profit_amount_aud", 30.0)
    report_formats = settings.get("reporting", {}).get("formats", ["csv", "html"])
    report_formats.append("console")  # Always include console

    logger.info("=" * 60)
    logger.info("MARKETPLACE ARBITRAGE TRACKER — Pipeline Start")
    logger.info(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)

    # ── Step 0: Initialise database and seed catalog ──────────────────
    logger.info("Step 0: Initialising database...")
    db = Database()
    db.connect()
    db.initialize()
    seed_watch_catalog(db)

    # ── Step 1: Scrape listings ───────────────────────────────────────
    logger.info("Step 1: Scraping listings from platforms...")
    all_listings = []

    # eBay Australia
    try:
        ebay = EbayScraper()
        ebay_listings = ebay.scrape_all_watches()
        logger.info(f"  eBay AU: {len(ebay_listings)} listings")
        all_listings.extend(ebay_listings)
    except Exception as e:
        logger.error(f"  eBay scraper failed: {e}")

    # Gumtree
    try:
        gumtree = GumtreeScraper()
        gumtree_listings = gumtree.scrape_all_watches()
        logger.info(f"  Gumtree: {len(gumtree_listings)} listings")
        all_listings.extend(gumtree_listings)
    except Exception as e:
        logger.error(f"  Gumtree scraper failed: {e}")

    if not all_listings:
        logger.warning("No listings scraped. Pipeline aborted.")
        db.close()
        return

    logger.info(f"  Total listings collected: {len(all_listings)}")

    # ── Step 2: Store listings in database ────────────────────────────
    logger.info("Step 2: Storing listings in database...")
    stored = 0
    updated = 0
    for listing in all_listings:
        result = db.insert_listing(listing)
        if result > 0:
            stored += 1
        else:
            updated += 1
    logger.info(f"  New: {stored}, Updated: {updated}")

    # ── Step 3: Record prices for trend tracking ──────────────────────
    logger.info("Step 3: Recording price history...")
    trend_tracker = TrendTracker(db)
    trend_tracker.record_prices_from_listings(all_listings)

    # ── Step 4: Match and compare prices ──────────────────────────────
    logger.info("Step 4: Matching listings and comparing prices...")
    comparator = PriceComparator(
        min_margin_pct=min_margin,
        min_profit_aud=min_profit,
    )
    opportunities = comparator.analyze(all_listings)
    logger.info(f"  Opportunities found: {len(opportunities)}")

    # Enrich with trend data
    for opp in opportunities:
        trend = trend_tracker.get_trend(opp["brand"], opp["model"])
        opp["price_trend"] = trend.get("direction", "insufficient_data")
        opp["trend_change_pct"] = trend.get("change_pct")

    # ── Step 5: Store opportunities in database ───────────────────────
    logger.info("Step 5: Storing opportunities...")
    for opp in opportunities:
        # Find the buy listing ID in the database
        active = db.get_active_listings(opp["buy_platform"])
        buy_listing_id = None
        for l in active:
            if (l.get("brand") and l["brand"].lower() == opp["brand"].lower()
                    and l.get("price_aud") == opp["buy_price"]):
                buy_listing_id = l["id"]
                break

        if buy_listing_id:
            db.insert_opportunity({
                "matched_item_id": None,
                "buy_listing_id": buy_listing_id,
                "sell_platform": opp["sell_platform"],
                "buy_price_aud": opp["buy_price"],
                "estimated_sell_price_aud": opp["sell_price"],
                "net_profit_aud": opp["net_profit"],
                "margin_pct": opp["margin_pct"],
                "avg_market_price_aud": opp.get("avg_market_price"),
                "rrp_aud": opp.get("rrp"),
            })

    # ── Step 6: Generate reports ──────────────────────────────────────
    logger.info("Step 6: Generating reports...")
    reporter = DailyReport()
    report_paths = reporter.generate(opportunities, formats=report_formats)

    for fmt, path in report_paths.items():
        if fmt != "console":
            logger.info(f"  {fmt.upper()} report: {path}")

    # ── Step 7: Send notifications ────────────────────────────────────
    logger.info("Step 7: Sending notifications...")
    notifier = Notifier(settings)
    notifier.notify(opportunities, report_paths)

    # ── Done ──────────────────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info("Pipeline complete.")
    logger.info("=" * 60)

    db.close()


def run_scheduled():
    """Run the pipeline on a daily schedule."""
    import schedule
    import time

    settings = load_settings()
    run_time = settings.get("general", {}).get("daily_run_time", "08:00")

    logger.info(f"Scheduler started. Pipeline will run daily at {run_time}.")
    logger.info("Running initial pipeline now...")

    # Run once immediately
    run_pipeline()

    # Schedule daily runs
    schedule.every().day.at(run_time).do(run_pipeline)

    while True:
        schedule.run_pending()
        time.sleep(60)


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Marketplace Arbitrage Tracker — find price gaps across platforms."
    )
    parser.add_argument(
        "--schedule",
        action="store_true",
        help="Run on a daily schedule instead of once.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug logging.",
    )

    args = parser.parse_args()

    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)

    if args.schedule:
        run_scheduled()
    else:
        run_pipeline()


if __name__ == "__main__":
    main()
