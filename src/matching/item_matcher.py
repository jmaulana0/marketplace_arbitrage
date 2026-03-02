"""
Item matcher - matches listings across platforms to the same watch model.

Uses a combination of:
  1. Brand + model exact matching (from the watch catalog)
  2. Fuzzy string matching on listing titles
  3. Keyword-based matching against the reference catalog

The output is groups of listings that represent the same watch, enabling
cross-platform price comparison.
"""

import logging
import re
from typing import Optional

from rapidfuzz import fuzz, process

from .watch_catalog import WATCH_CATALOG

logger = logging.getLogger(__name__)


class ItemMatcher:
    """Matches marketplace listings to known watch models."""

    # Minimum fuzzy match score to consider a match (0-100)
    MIN_MATCH_SCORE = 65

    def __init__(self):
        # Build lookup structures from the catalog
        self._catalog = WATCH_CATALOG
        self._brand_models = self._build_brand_model_index()
        self._keyword_index = self._build_keyword_index()

    def _build_brand_model_index(self) -> dict[str, list[dict]]:
        """Build an index of brand -> [catalog entries]."""
        index = {}
        for entry in self._catalog:
            brand = entry["brand"].lower()
            if brand not in index:
                index[brand] = []
            index[brand].append(entry)
        return index

    def _build_keyword_index(self) -> list[tuple[str, dict]]:
        """Build a list of (keyword_string, catalog_entry) for fuzzy searching."""
        keyword_list = []
        for entry in self._catalog:
            # Combine all searchable text for this entry
            search_text = f"{entry['brand']} {entry['model']}"
            if entry.get("reference_number"):
                search_text += f" {entry['reference_number']}"
            if entry.get("keywords"):
                search_text += f" {entry['keywords']}"
            keyword_list.append((search_text.lower(), entry))
        return keyword_list

    def match_listing(self, listing: dict) -> Optional[dict]:
        """
        Attempt to match a single listing to a catalog watch.

        Args:
            listing: A listing dict with at least 'title', and optionally
                     'brand', 'model', 'reference_number'.

        Returns:
            A dict with:
                - catalog_entry: the matched watch catalog entry
                - confidence: match score (0.0 to 1.0)
                - match_method: how the match was made
            Or None if no match found.
        """
        title = listing.get("title", "")
        brand = listing.get("brand")
        model = listing.get("model")
        ref_num = listing.get("reference_number")

        # Strategy 1: Exact reference number match
        if ref_num:
            result = self._match_by_reference(ref_num)
            if result:
                return result

        # Strategy 2: Brand + model match
        if brand and model:
            result = self._match_by_brand_model(brand, model)
            if result:
                return result

        # Strategy 3: Brand from listing + fuzzy model from title
        if brand:
            result = self._match_by_brand_and_title(brand, title)
            if result:
                return result

        # Strategy 4: Full fuzzy match on title
        result = self._match_by_fuzzy_title(title)
        if result:
            return result

        return None

    def match_listings(self, listings: list[dict]) -> dict[str, list[dict]]:
        """
        Match a batch of listings and group them by matched watch model.

        Args:
            listings: List of listing dicts.

        Returns:
            Dict of "{brand}|{model}" -> list of matched listings with
            their match info attached.
        """
        groups: dict[str, list[dict]] = {}
        unmatched = []

        for listing in listings:
            match = self.match_listing(listing)
            if match:
                entry = match["catalog_entry"]
                key = f"{entry['brand']}|{entry['model']}"
                enriched_listing = {
                    **listing,
                    "_match_info": match,
                }
                if key not in groups:
                    groups[key] = []
                groups[key].append(enriched_listing)
            else:
                unmatched.append(listing)

        logger.info(
            f"ItemMatcher: matched {sum(len(v) for v in groups.values())} listings "
            f"to {len(groups)} models, {len(unmatched)} unmatched."
        )
        return groups

    def _match_by_reference(self, ref_num: str) -> Optional[dict]:
        """Match by exact or near-exact reference number."""
        ref_clean = ref_num.strip().lower().replace(" ", "")
        for entry in self._catalog:
            cat_ref = (entry.get("reference_number") or "").lower().replace(" ", "")
            if cat_ref and (ref_clean == cat_ref or ref_clean in cat_ref or cat_ref in ref_clean):
                return {
                    "catalog_entry": entry,
                    "confidence": 0.95,
                    "match_method": "reference_number",
                }
        return None

    def _match_by_brand_model(self, brand: str, model: str) -> Optional[dict]:
        """Match by brand + model name."""
        brand_lower = brand.lower()
        model_lower = model.lower().strip()

        # Look up brand entries
        brand_entries = self._brand_models.get(brand_lower, [])
        if not brand_entries:
            # Also check if brand is a sub-brand (e.g. G-Shock -> Casio)
            brand_map = {"g-shock": "casio", "grand seiko": "grand seiko"}
            mapped = brand_map.get(brand_lower, brand_lower)
            brand_entries = self._brand_models.get(mapped, [])

        best_score = 0
        best_entry = None

        for entry in brand_entries:
            cat_model = entry["model"].lower()
            cat_ref = (entry.get("reference_number") or "").lower()

            # Exact model match
            if model_lower == cat_model or model_lower == cat_ref:
                return {
                    "catalog_entry": entry,
                    "confidence": 0.90,
                    "match_method": "brand_model_exact",
                }

            # Model contained in catalog entry or vice versa
            if model_lower in cat_model or cat_model in model_lower:
                score = 0.85
            elif model_lower in cat_ref or cat_ref in model_lower:
                score = 0.85
            else:
                # Fuzzy match model names
                score = fuzz.token_sort_ratio(model_lower, cat_model) / 100.0
                ref_score = fuzz.token_sort_ratio(model_lower, cat_ref) / 100.0 if cat_ref else 0
                score = max(score, ref_score)

            if score > best_score:
                best_score = score
                best_entry = entry

        if best_entry and best_score >= 0.65:
            return {
                "catalog_entry": best_entry,
                "confidence": best_score,
                "match_method": "brand_model_fuzzy",
            }
        return None

    def _match_by_brand_and_title(self, brand: str, title: str) -> Optional[dict]:
        """Match by known brand + fuzzy search within that brand's models."""
        brand_lower = brand.lower()
        brand_entries = self._brand_models.get(brand_lower, [])

        if not brand_entries:
            return None

        title_lower = title.lower()
        best_score = 0
        best_entry = None

        for entry in brand_entries:
            # Check if model name appears in title
            cat_model = entry["model"].lower()
            cat_ref = (entry.get("reference_number") or "").lower()
            keywords = (entry.get("keywords") or "").lower().split(",")

            # Direct model/ref in title
            if cat_model in title_lower:
                return {
                    "catalog_entry": entry,
                    "confidence": 0.85,
                    "match_method": "brand_title_model",
                }
            if cat_ref and cat_ref in title_lower:
                return {
                    "catalog_entry": entry,
                    "confidence": 0.85,
                    "match_method": "brand_title_ref",
                }

            # Keyword matching
            keyword_matches = sum(1 for kw in keywords if kw.strip() and kw.strip() in title_lower)
            if keyword_matches > 0:
                score = min(0.6 + keyword_matches * 0.1, 0.85)
                if score > best_score:
                    best_score = score
                    best_entry = entry

        if best_entry and best_score >= 0.65:
            return {
                "catalog_entry": best_entry,
                "confidence": best_score,
                "match_method": "brand_title_keyword",
            }
        return None

    def _match_by_fuzzy_title(self, title: str) -> Optional[dict]:
        """Full fuzzy match on listing title against all catalog entries."""
        if not title:
            return None

        title_lower = title.lower()

        # First pass: check for any brand + model substring
        for entry in self._catalog:
            brand = entry["brand"].lower()
            model = entry["model"].lower()
            if brand in title_lower and model in title_lower:
                return {
                    "catalog_entry": entry,
                    "confidence": 0.80,
                    "match_method": "fuzzy_brand_model_substring",
                }

        # Second pass: fuzzy scoring
        search_strings = [text for text, _ in self._keyword_index]
        results = process.extract(
            title_lower,
            search_strings,
            scorer=fuzz.token_set_ratio,
            limit=3,
        )

        if results and results[0][1] >= self.MIN_MATCH_SCORE:
            best_text, best_score, best_idx = results[0]
            _, entry = self._keyword_index[best_idx]
            return {
                "catalog_entry": entry,
                "confidence": best_score / 100.0,
                "match_method": "fuzzy_title",
            }

        return None
