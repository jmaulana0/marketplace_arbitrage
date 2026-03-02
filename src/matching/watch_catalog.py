"""
Watch catalog - reference database of known watch brands, models, and pricing.

This serves as the ground truth for:
  - Identifying and matching watch listings across platforms.
  - Providing RRP (recommended retail price) benchmarks.
  - Providing average resale market prices.

Data can be extended over time or supplemented by scraping Chrono24, WatchCharts, etc.
"""

import logging
from typing import Optional

from ..storage.database import Database

logger = logging.getLogger(__name__)


# ── Seed Data ─────────────────────────────────────────────────────────
# A curated catalog of popular watches commonly traded in Australia.
# Prices are approximate AUD values as of early 2026.

WATCH_CATALOG = [
    # ── Seiko ──
    {
        "brand": "Seiko",
        "model": "SKX007",
        "reference_number": "SKX007K2",
        "rrp_aud": 499.0,
        "avg_resale_aud": 380.0,
        "category": "Dive",
        "movement_type": "Automatic",
        "keywords": "skx007,skx,seiko diver,7s26",
    },
    {
        "brand": "Seiko",
        "model": "SKX009",
        "reference_number": "SKX009K2",
        "rrp_aud": 499.0,
        "avg_resale_aud": 400.0,
        "category": "Dive",
        "movement_type": "Automatic",
        "keywords": "skx009,pepsi,seiko diver",
    },
    {
        "brand": "Seiko",
        "model": "SRPD37J1",
        "reference_number": "SRPD37J1",
        "rrp_aud": 599.0,
        "avg_resale_aud": 350.0,
        "category": "Dress",
        "movement_type": "Automatic",
        "keywords": "presage,cocktail time,srpd37,blue moon",
    },
    {
        "brand": "Seiko",
        "model": "SRPB41J1",
        "reference_number": "SRPB41J1",
        "rrp_aud": 549.0,
        "avg_resale_aud": 320.0,
        "category": "Dress",
        "movement_type": "Automatic",
        "keywords": "presage,cocktail time,srpb41",
    },
    {
        "brand": "Seiko",
        "model": "SPB143",
        "reference_number": "SPB143J1",
        "rrp_aud": 1550.0,
        "avg_resale_aud": 1100.0,
        "category": "Dive",
        "movement_type": "Automatic",
        "keywords": "spb143,62mas,prospex,willard",
    },
    # ── Casio / G-Shock ──
    {
        "brand": "Casio",
        "model": "GA-2100-1A1",
        "reference_number": "GA-2100-1A1ER",
        "rrp_aud": 199.0,
        "avg_resale_aud": 140.0,
        "category": "Sport",
        "movement_type": "Quartz",
        "keywords": "casioak,ga2100,g-shock,ga-2100,octagon",
    },
    {
        "brand": "Casio",
        "model": "GA-B2100-1A1",
        "reference_number": "GA-B2100-1A1ER",
        "rrp_aud": 279.0,
        "avg_resale_aud": 200.0,
        "category": "Sport",
        "movement_type": "Quartz",
        "keywords": "casioak,bluetooth,gab2100,g-shock",
    },
    {
        "brand": "Casio",
        "model": "DW-5600E-1V",
        "reference_number": "DW-5600E-1V",
        "rrp_aud": 129.0,
        "avg_resale_aud": 80.0,
        "category": "Sport",
        "movement_type": "Quartz",
        "keywords": "g-shock,dw5600,square,classic",
    },
    # ── Tissot ──
    {
        "brand": "Tissot",
        "model": "PRX Powermatic 80",
        "reference_number": "T137.407.11.041.00",
        "rrp_aud": 1025.0,
        "avg_resale_aud": 780.0,
        "category": "Dress/Sport",
        "movement_type": "Automatic",
        "keywords": "prx,powermatic,t137,blue dial,tissot prx",
    },
    {
        "brand": "Tissot",
        "model": "PRX Quartz",
        "reference_number": "T137.410.11.041.00",
        "rrp_aud": 525.0,
        "avg_resale_aud": 380.0,
        "category": "Dress/Sport",
        "movement_type": "Quartz",
        "keywords": "prx,quartz,t137,tissot prx",
    },
    {
        "brand": "Tissot",
        "model": "Gentleman Powermatic 80",
        "reference_number": "T127.407.11.041.00",
        "rrp_aud": 975.0,
        "avg_resale_aud": 650.0,
        "category": "Dress",
        "movement_type": "Automatic",
        "keywords": "gentleman,powermatic,t127",
    },
    # ── Omega ──
    {
        "brand": "Omega",
        "model": "Speedmaster Professional",
        "reference_number": "310.30.42.50.01.002",
        "rrp_aud": 9700.0,
        "avg_resale_aud": 7500.0,
        "category": "Chronograph",
        "movement_type": "Manual",
        "keywords": "speedmaster,moonwatch,3861,speedy,hesalite",
    },
    {
        "brand": "Omega",
        "model": "Seamaster 300M",
        "reference_number": "210.30.42.20.01.001",
        "rrp_aud": 8250.0,
        "avg_resale_aud": 5800.0,
        "category": "Dive",
        "movement_type": "Automatic",
        "keywords": "seamaster,300m,diver,smp,bond",
    },
    {
        "brand": "Omega",
        "model": "Aqua Terra 150M",
        "reference_number": "220.10.41.21.01.001",
        "rrp_aud": 7800.0,
        "avg_resale_aud": 5200.0,
        "category": "Dress/Sport",
        "movement_type": "Automatic",
        "keywords": "aqua terra,at,150m,seamaster",
    },
    # ── Orient ──
    {
        "brand": "Orient",
        "model": "Bambino V2",
        "reference_number": "FAC00005W0",
        "rrp_aud": 350.0,
        "avg_resale_aud": 200.0,
        "category": "Dress",
        "movement_type": "Automatic",
        "keywords": "bambino,v2,fac00005,white dial,dress watch",
    },
    {
        "brand": "Orient",
        "model": "Kamasu",
        "reference_number": "RA-AA0003R19B",
        "rrp_aud": 450.0,
        "avg_resale_aud": 280.0,
        "category": "Dive",
        "movement_type": "Automatic",
        "keywords": "kamasu,mako iii,diver,orient diver",
    },
    # ── Hamilton ──
    {
        "brand": "Hamilton",
        "model": "Khaki Field Mechanical",
        "reference_number": "H69439931",
        "rrp_aud": 750.0,
        "avg_resale_aud": 520.0,
        "category": "Field",
        "movement_type": "Manual",
        "keywords": "khaki,field,mechanical,h69,hamilton field",
    },
    {
        "brand": "Hamilton",
        "model": "Khaki Field Auto 38mm",
        "reference_number": "H70455533",
        "rrp_aud": 950.0,
        "avg_resale_aud": 650.0,
        "category": "Field",
        "movement_type": "Automatic",
        "keywords": "khaki,field,auto,h70,38mm",
    },
    # ── Citizen ──
    {
        "brand": "Citizen",
        "model": "Promaster Diver BN0150",
        "reference_number": "BN0150-28E",
        "rrp_aud": 399.0,
        "avg_resale_aud": 250.0,
        "category": "Dive",
        "movement_type": "Eco-Drive",
        "keywords": "promaster,bn0150,eco-drive,diver",
    },
    {
        "brand": "Citizen",
        "model": "Tsuki-yomi A-T",
        "reference_number": "BY1010-57L",
        "rrp_aud": 1199.0,
        "avg_resale_aud": 650.0,
        "category": "Dress",
        "movement_type": "Eco-Drive",
        "keywords": "tsuki-yomi,moon phase,by1010,citizen",
    },
    # ── Rolex (high-end reference) ──
    {
        "brand": "Rolex",
        "model": "Submariner Date",
        "reference_number": "126610LN",
        "rrp_aud": 14650.0,
        "avg_resale_aud": 16500.0,
        "category": "Dive",
        "movement_type": "Automatic",
        "keywords": "submariner,sub,126610,black dial,dive",
    },
    {
        "brand": "Rolex",
        "model": "Datejust 36",
        "reference_number": "126200",
        "rrp_aud": 10900.0,
        "avg_resale_aud": 10200.0,
        "category": "Dress",
        "movement_type": "Automatic",
        "keywords": "datejust,dj36,126200,oyster",
    },
    # ── Tudor ──
    {
        "brand": "Tudor",
        "model": "Black Bay 58",
        "reference_number": "M79030N-0001",
        "rrp_aud": 5570.0,
        "avg_resale_aud": 4800.0,
        "category": "Dive",
        "movement_type": "Automatic",
        "keywords": "black bay,bb58,79030,tudor diver",
    },
    {
        "brand": "Tudor",
        "model": "Pelagos 39",
        "reference_number": "M25407N-0001",
        "rrp_aud": 6270.0,
        "avg_resale_aud": 5500.0,
        "category": "Dive",
        "movement_type": "Automatic",
        "keywords": "pelagos,39mm,titanium,tudor diver",
    },
]


def seed_watch_catalog(db: Database) -> int:
    """
    Populate the watch_reference table with the seed catalog.

    Args:
        db: An open Database instance.

    Returns:
        Number of watches inserted/updated.
    """
    count = 0
    for watch in WATCH_CATALOG:
        db.upsert_watch_reference(watch)
        count += 1
    logger.info(f"Seeded {count} watches into the reference catalog.")
    return count


def get_catalog_brands() -> list[str]:
    """Return a list of unique brands in the catalog."""
    return sorted(set(w["brand"] for w in WATCH_CATALOG))


def get_catalog_models(brand: Optional[str] = None) -> list[dict]:
    """Return catalog entries, optionally filtered by brand."""
    if brand:
        return [w for w in WATCH_CATALOG if w["brand"].lower() == brand.lower()]
    return WATCH_CATALOG
