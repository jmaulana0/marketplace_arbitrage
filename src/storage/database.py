"""
Database module - SQLite storage layer for marketplace listings and price history.

Tables:
    - listings: Raw scraped listing data from all platforms.
    - matched_items: Groups of listings identified as the same watch model.
    - price_history: Historical price snapshots for trend analysis.
    - watch_reference: Reference catalog of known watch models with RRP data.
"""

import sqlite3
import os
from datetime import datetime
from typing import Optional

# Path to the project root (two levels up from this file)
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Default DB path
DEFAULT_DB_PATH = os.path.join(PROJECT_ROOT, "data", "marketplace_arbitrage.db")


class Database:
    """SQLite database manager for the marketplace arbitrage tracker."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or DEFAULT_DB_PATH
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self.conn: Optional[sqlite3.Connection] = None

    def connect(self) -> sqlite3.Connection:
        """Open a connection to the SQLite database."""
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        return self.conn

    def close(self):
        """Close the database connection."""
        if self.conn:
            self.conn.close()
            self.conn = None

    def initialize(self):
        """Create all tables if they don't exist."""
        if not self.conn:
            self.connect()

        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform TEXT NOT NULL,
                platform_listing_id TEXT,
                title TEXT NOT NULL,
                description TEXT,
                price_aud REAL NOT NULL,
                currency TEXT DEFAULT 'AUD',
                brand TEXT,
                model TEXT,
                reference_number TEXT,
                condition TEXT,
                box_papers TEXT,
                location TEXT,
                seller_name TEXT,
                seller_type TEXT,
                listing_url TEXT,
                image_url TEXT,
                listing_date TEXT,
                scraped_at TEXT NOT NULL,
                is_active INTEGER DEFAULT 1,
                raw_data TEXT,
                UNIQUE(platform, platform_listing_id)
            );

            CREATE TABLE IF NOT EXISTS watch_reference (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                brand TEXT NOT NULL,
                model TEXT NOT NULL,
                reference_number TEXT,
                rrp_aud REAL,
                avg_resale_aud REAL,
                category TEXT,
                movement_type TEXT,
                keywords TEXT,
                updated_at TEXT NOT NULL,
                UNIQUE(brand, model)
            );

            CREATE TABLE IF NOT EXISTS matched_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                watch_reference_id INTEGER,
                brand TEXT NOT NULL,
                model TEXT NOT NULL,
                match_confidence REAL DEFAULT 0.0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (watch_reference_id) REFERENCES watch_reference(id)
            );

            CREATE TABLE IF NOT EXISTS match_listings (
                match_id INTEGER NOT NULL,
                listing_id INTEGER NOT NULL,
                PRIMARY KEY (match_id, listing_id),
                FOREIGN KEY (match_id) REFERENCES matched_items(id),
                FOREIGN KEY (listing_id) REFERENCES listings(id)
            );

            CREATE TABLE IF NOT EXISTS price_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                brand TEXT NOT NULL,
                model TEXT NOT NULL,
                platform TEXT NOT NULL,
                price_aud REAL NOT NULL,
                listing_id INTEGER,
                recorded_at TEXT NOT NULL,
                FOREIGN KEY (listing_id) REFERENCES listings(id)
            );

            CREATE TABLE IF NOT EXISTS opportunities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                matched_item_id INTEGER,
                buy_listing_id INTEGER NOT NULL,
                sell_platform TEXT NOT NULL,
                buy_price_aud REAL NOT NULL,
                estimated_sell_price_aud REAL NOT NULL,
                net_profit_aud REAL NOT NULL,
                margin_pct REAL NOT NULL,
                avg_market_price_aud REAL,
                rrp_aud REAL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (matched_item_id) REFERENCES matched_items(id),
                FOREIGN KEY (buy_listing_id) REFERENCES listings(id)
            );

            CREATE INDEX IF NOT EXISTS idx_listings_platform ON listings(platform);
            CREATE INDEX IF NOT EXISTS idx_listings_brand_model ON listings(brand, model);
            CREATE INDEX IF NOT EXISTS idx_listings_active ON listings(is_active);
            CREATE INDEX IF NOT EXISTS idx_price_history_brand_model ON price_history(brand, model);
            CREATE INDEX IF NOT EXISTS idx_opportunities_margin ON opportunities(margin_pct DESC);
        """)
        self.conn.commit()

    # ── Listing CRUD ──────────────────────────────────────────────────

    def insert_listing(self, listing: dict) -> int:
        """Insert a new listing. Returns the row ID, or -1 if duplicate."""
        if not self.conn:
            self.connect()
        listing["scraped_at"] = datetime.utcnow().isoformat()
        try:
            cursor = self.conn.execute("""
                INSERT INTO listings (
                    platform, platform_listing_id, title, description,
                    price_aud, currency, brand, model, reference_number,
                    condition, box_papers, location, seller_name, seller_type,
                    listing_url, image_url, listing_date, scraped_at,
                    is_active, raw_data
                ) VALUES (
                    :platform, :platform_listing_id, :title, :description,
                    :price_aud, :currency, :brand, :model, :reference_number,
                    :condition, :box_papers, :location, :seller_name, :seller_type,
                    :listing_url, :image_url, :listing_date, :scraped_at,
                    :is_active, :raw_data
                )
            """, _listing_defaults(listing))
            self.conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            # Duplicate listing — update price and scraped_at instead
            self.conn.execute("""
                UPDATE listings
                SET price_aud = :price_aud, scraped_at = :scraped_at, is_active = 1
                WHERE platform = :platform AND platform_listing_id = :platform_listing_id
            """, listing)
            self.conn.commit()
            return -1

    def get_active_listings(self, platform: Optional[str] = None) -> list[dict]:
        """Get all active listings, optionally filtered by platform."""
        if not self.conn:
            self.connect()
        if platform:
            rows = self.conn.execute(
                "SELECT * FROM listings WHERE is_active = 1 AND platform = ?",
                (platform,)
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM listings WHERE is_active = 1"
            ).fetchall()
        return [dict(row) for row in rows]

    def deactivate_old_listings(self, platform: str, before: str):
        """Mark listings scraped before a given timestamp as inactive."""
        if not self.conn:
            self.connect()
        self.conn.execute(
            "UPDATE listings SET is_active = 0 WHERE platform = ? AND scraped_at < ?",
            (platform, before)
        )
        self.conn.commit()

    # ── Watch Reference ───────────────────────────────────────────────

    def upsert_watch_reference(self, watch: dict) -> int:
        """Insert or update a watch reference entry."""
        if not self.conn:
            self.connect()
        watch["updated_at"] = datetime.utcnow().isoformat()
        try:
            cursor = self.conn.execute("""
                INSERT INTO watch_reference (
                    brand, model, reference_number, rrp_aud, avg_resale_aud,
                    category, movement_type, keywords, updated_at
                ) VALUES (
                    :brand, :model, :reference_number, :rrp_aud, :avg_resale_aud,
                    :category, :movement_type, :keywords, :updated_at
                )
            """, _watch_ref_defaults(watch))
            self.conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            self.conn.execute("""
                UPDATE watch_reference
                SET rrp_aud = :rrp_aud, avg_resale_aud = :avg_resale_aud,
                    reference_number = :reference_number,
                    category = :category, movement_type = :movement_type,
                    keywords = :keywords, updated_at = :updated_at
                WHERE brand = :brand AND model = :model
            """, _watch_ref_defaults(watch))
            self.conn.commit()
            return -1

    def get_watch_references(self) -> list[dict]:
        """Get all watch reference entries."""
        if not self.conn:
            self.connect()
        rows = self.conn.execute("SELECT * FROM watch_reference").fetchall()
        return [dict(row) for row in rows]

    def find_watch_reference(self, brand: str, model: str) -> Optional[dict]:
        """Find a watch reference by brand and model."""
        if not self.conn:
            self.connect()
        row = self.conn.execute(
            "SELECT * FROM watch_reference WHERE LOWER(brand) = LOWER(?) AND LOWER(model) = LOWER(?)",
            (brand, model)
        ).fetchone()
        return dict(row) if row else None

    # ── Price History ─────────────────────────────────────────────────

    def record_price(self, brand: str, model: str, platform: str,
                     price_aud: float, listing_id: Optional[int] = None):
        """Record a price data point for trend tracking."""
        if not self.conn:
            self.connect()
        self.conn.execute("""
            INSERT INTO price_history (brand, model, platform, price_aud, listing_id, recorded_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (brand, model, platform, price_aud, listing_id, datetime.utcnow().isoformat()))
        self.conn.commit()

    def get_price_history(self, brand: str, model: str,
                          limit: int = 100) -> list[dict]:
        """Get price history for a given watch model."""
        if not self.conn:
            self.connect()
        rows = self.conn.execute("""
            SELECT * FROM price_history
            WHERE LOWER(brand) = LOWER(?) AND LOWER(model) = LOWER(?)
            ORDER BY recorded_at DESC LIMIT ?
        """, (brand, model, limit)).fetchall()
        return [dict(row) for row in rows]

    # ── Matched Items ─────────────────────────────────────────────────

    def insert_matched_item(self, brand: str, model: str,
                            listing_ids: list[int],
                            watch_reference_id: Optional[int] = None,
                            confidence: float = 0.0) -> int:
        """Create a matched item group linking multiple listings."""
        if not self.conn:
            self.connect()
        cursor = self.conn.execute("""
            INSERT INTO matched_items (watch_reference_id, brand, model, match_confidence, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (watch_reference_id, brand, model, confidence, datetime.utcnow().isoformat()))
        match_id = cursor.lastrowid
        for lid in listing_ids:
            self.conn.execute(
                "INSERT OR IGNORE INTO match_listings (match_id, listing_id) VALUES (?, ?)",
                (match_id, lid)
            )
        self.conn.commit()
        return match_id

    # ── Opportunities ─────────────────────────────────────────────────

    def insert_opportunity(self, opportunity: dict) -> int:
        """Record an arbitrage opportunity."""
        if not self.conn:
            self.connect()
        opportunity["created_at"] = datetime.utcnow().isoformat()
        cursor = self.conn.execute("""
            INSERT INTO opportunities (
                matched_item_id, buy_listing_id, sell_platform,
                buy_price_aud, estimated_sell_price_aud, net_profit_aud,
                margin_pct, avg_market_price_aud, rrp_aud, created_at
            ) VALUES (
                :matched_item_id, :buy_listing_id, :sell_platform,
                :buy_price_aud, :estimated_sell_price_aud, :net_profit_aud,
                :margin_pct, :avg_market_price_aud, :rrp_aud, :created_at
            )
        """, opportunity)
        self.conn.commit()
        return cursor.lastrowid

    def get_latest_opportunities(self, limit: int = 50) -> list[dict]:
        """Get the most recent top opportunities."""
        if not self.conn:
            self.connect()
        rows = self.conn.execute("""
            SELECT o.*, l.title, l.platform as buy_platform, l.listing_url
            FROM opportunities o
            JOIN listings l ON o.buy_listing_id = l.id
            ORDER BY o.created_at DESC, o.margin_pct DESC
            LIMIT ?
        """, (limit,)).fetchall()
        return [dict(row) for row in rows]

    # ── Context Manager ───────────────────────────────────────────────

    def __enter__(self):
        self.connect()
        self.initialize()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False


# ── Helper functions ──────────────────────────────────────────────────

def _listing_defaults(d: dict) -> dict:
    """Fill in default values for listing fields."""
    defaults = {
        "platform": "", "platform_listing_id": None, "title": "",
        "description": None, "price_aud": 0.0, "currency": "AUD",
        "brand": None, "model": None, "reference_number": None,
        "condition": None, "box_papers": None, "location": None,
        "seller_name": None, "seller_type": None, "listing_url": None,
        "image_url": None, "listing_date": None, "scraped_at": None,
        "is_active": 1, "raw_data": None,
    }
    return {**defaults, **d}


def _watch_ref_defaults(d: dict) -> dict:
    """Fill in default values for watch reference fields."""
    defaults = {
        "brand": "", "model": "", "reference_number": None,
        "rrp_aud": None, "avg_resale_aud": None,
        "category": None, "movement_type": None,
        "keywords": None, "updated_at": None,
    }
    return {**defaults, **d}
