# Marketplace Arbitrage Tracker

## Overview

A Python-based price intelligence tool that monitors second-hand marketplaces across Australia, identifies arbitrage opportunities, and delivers daily reports of items that can be bought on one platform and resold at a profit on another.

The core idea: platforms like Facebook Marketplace, Gumtree, and eBay have fragmented pricing — the same watch (or other item) can be listed at vastly different prices depending on the platform, the seller's urgency, and local demand. This tool surfaces those gaps automatically.

---

## Objectives

| # | Objective | Description |
|---|-----------|-------------|
| 1 | **Data Collection** | Scrape or pull listing data from multiple Australian second-hand marketplaces on a scheduled basis. |
| 2 | **Item Matching** | Match the same or equivalent items across platforms using brand, model, condition, and other attributes. |
| 3 | **Price Comparison** | Compare prices of matched items across platforms side-by-side. |
| 4 | **Profit Margin Calculation** | Calculate net profit after platform fees, shipping estimates, and other costs. |
| 5 | **Trend Analysis** | Track historical price trends to identify whether an item is priced above or below its rolling average. |
| 6 | **Retail Benchmark** | Compare second-hand prices against regular retail (RRP) and average resale market prices. |
| 7 | **Daily Reporting** | Generate a daily table of the top arbitrage opportunities, ranked by profit margin. |
| 8 | **Notifications** | Alert the user to high-value opportunities via email or messaging. |

---

## Trial Category: Watches

The initial trial will focus exclusively on **watches** as the target product category. Watches are ideal for an arbitrage trial because:

- **High value density** — small, lightweight, easy to ship with low logistics cost.
- **Strong brand/model identification** — makes cross-platform matching more reliable (e.g., "Seiko SKX007", "Casio G-Shock GA-2100").
- **Active resale market** — watches are frequently traded across all target platforms.
- **Predictable pricing** — retail prices and market averages are well-documented (Chrono24, WatchCharts, etc.).
- **Condition grading** — watches have established condition standards (mint, excellent, good, fair) that aid comparison.

### Watch-Specific Data Points to Capture

| Field | Example |
|-------|---------|
| Brand | Seiko, Casio, Tissot, Omega |
| Model / Reference | SKX007, PRX T137.410, Speedmaster 3861 |
| Condition | New / Like New / Good / Fair / Parts |
| Box & Papers | Yes / No / Partial |
| Listed Price (AUD) | $450 |
| Platform | eBay AU, Gumtree, Facebook Marketplace |
| Listing Date | 2026-03-01 |
| Location | Sydney, Melbourne, Brisbane, etc. |
| Seller Type | Private / Dealer |

---

## Target Platforms

| Platform | Data Access Method | Notes |
|----------|--------------------|-------|
| **eBay Australia** | eBay Browse/Finding API (official) | Best API support; completed listings provide sold-price data for trend analysis. |
| **Facebook Marketplace** | Web scraping (no public API) | Requires browser automation (Playwright/Selenium); login may be needed; high listing volume. |
| **Gumtree Australia** | Web scraping | No official API; structured HTML makes scraping feasible. |
| **Carousell Australia** | Web scraping / undocumented API | Smaller market but growing; JSON endpoints may be available. |
| **Chrono24** (reference only) | Web scraping / API | Global watch marketplace — useful as a pricing benchmark rather than a buy/sell platform. |

---

## Initial Scope (MVP)

The MVP focuses on **read-only tracking and alerting** — no automated buying or selling.

### MVP Deliverables

1. **Scrapers** for at least 2 platforms (eBay AU + one of Gumtree/Facebook Marketplace).
2. **Item matching engine** that groups equivalent watch listings across platforms.
3. **Price comparison table** — a daily output (CSV / HTML / CLI table) showing:
   - Item (brand + model)
   - Lowest price found & platform
   - Highest price found & platform
   - Estimated profit margin (after fees)
   - Average market price (historical)
   - Retail RRP (where available)
   - Price trend (rising / stable / falling)
4. **Basic notification** — email or console alert for opportunities above a configurable profit threshold.

### Example Daily Report Output

```
┌──────────────────────┬───────────┬──────────┬───────────┬──────────┬──────────┬────────┬───────┐
│ Item                 │ Buy Price │ Buy From │ Sell Price│ Sell On  │ Avg Mkt  │ RRP    │ Margin│
├──────────────────────┼───────────┼──────────┼───────────┼──────────┼──────────┼────────┼───────┤
│ Seiko SKX007         │ $280      │ Gumtree  │ $420      │ eBay AU  │ $380     │ $499   │ 32%   │
│ Casio GA-2100-1A1    │ $95       │ FB Mkt   │ $155      │ eBay AU  │ $140     │ $199   │ 45%   │
│ Tissot PRX Powermatic│ $650      │ eBay AU  │ $820      │ Chrono24 │ $780     │ $1,025 │ 18%   │
└──────────────────────┴───────────┴──────────┴───────────┴──────────┴──────────┴────────┴───────┘
```

---

## Profit Calculation Methodology

Profit isn't just `sell price - buy price`. The system accounts for:

| Cost Component | Description | Estimate |
|----------------|-------------|----------|
| **Platform selling fees** | eBay ~13%, FB Marketplace ~0%, Gumtree ~0% | Varies by platform |
| **Payment processing** | PayPal/Stripe fees (~2.6% + $0.30) | ~3% |
| **Shipping** | AusPost / courier estimates based on item weight and distance | ~$10–$25 for watches |
| **Packaging** | Watch box, bubble wrap, padded envelope | ~$5 |
| **Time cost** | Optional: factor in your time per transaction | Configurable |

**Net Margin Formula:**

$$\text{Net Profit} = \text{Sell Price} - \text{Buy Price} - \text{Platform Fees} - \text{Payment Fees} - \text{Shipping} - \text{Packaging}$$

$$\text{Margin \%} = \frac{\text{Net Profit}}{\text{Buy Price}} \times 100$$

---

## Key Features

### Phase 1 — MVP (Watches Only)
- [x] Scrape listings from eBay AU and one other platform
- [x] Match equivalent items across platforms (brand + model matching)
- [x] Calculate net profit margins including fees and shipping
- [x] Generate daily CSV/HTML opportunity report
- [x] Compare against average market price and RRP
- [x] Basic email or console notifications for high-margin opportunities

> **Known issue — Gumtree AU 403 block:** Gumtree returns a hard 403 with an empty response body, even to Playwright (headless Chromium). This is **not** a standard Cloudflare JS challenge (which would include HTML); it appears to be a CDN/server-level block — likely rejecting datacenter IPs or non-Australian IP ranges. The scraper currently falls back to mock data. The following approaches should be tested to resolve this:
>
> **Tier 1 — Free / open-source (try first):**
> - [ ] **`playwright-stealth`** ([`playwright-stealth`](https://pypi.org/project/playwright-stealth/)) — Stealth plugin for Playwright that removes automation signals (`navigator.webdriver`, CDP detection, etc.). Quick to test since we already use Playwright. Low chance of success if the block is IP-based.
> - [ ] **`curl_cffi`** ([`curl_cffi`](https://pypi.org/project/curl_cffi/)) — Python library that impersonates real browser TLS fingerprints (JA3/JA4). Some WAFs block based on TLS handshake patterns; this bypasses that layer. Zero cost.
> - [ ] **`cloudscraper`** ([`cloudscraper`](https://pypi.org/project/cloudscraper/)) — Automatically solves Cloudflare JS challenges. Unlikely to help here (empty 403, no challenge page) but trivial to test.
> - [ ] **`FlareSolverr`** ([github.com/FlareSolverr](https://github.com/FlareSolverr/FlareSolverr)) — Self-hosted proxy server that solves Cloudflare challenges via a real browser instance. Runs in Docker. Free, but heavier to set up.
>
> **Tier 2 — Paid scraping APIs with free tiers (best chance if block is IP-based):**
> - [ ] **ScraperAPI** ([scraperapi.com](https://www.scraperapi.com/)) — 5,000 free requests/month. Residential proxy rotation + JS rendering + CAPTCHA/Cloudflare handling. Pass `render=true` for JS-heavy pages.
> - [ ] **ZenRows** ([zenrows.com](https://www.zenrows.com/)) — 1,000 free requests. Specialises in anti-bot bypass; targets Cloudflare specifically.
> - [ ] **Crawlbase** ([crawlbase.com](https://www.crawlbase.com/)) — 1,000 free requests. Cloudflare bypass + JS rendering.
>
> **Tier 3 — Enterprise proxy networks (reliable, expensive):**
> - [ ] **Bright Data Web Unlocker** ([brightdata.com](https://brightdata.com/)) — Residential AU proxies + automatic anti-bot solving. ~$500+/month. Very high success rate.
> - [ ] **Oxylabs Web Scraper API** ([oxylabs.io](https://oxylabs.io/)) — Similar to Bright Data. ~$49+/month entry.
>
> **Diagnosis note:** Since the 403 returns an empty body (not a challenge page), residential proxy services (Tier 2/3) likely have the best chance — the block is almost certainly IP-based rather than behavioural.

### Phase 2 — Enhanced Analytics
- [ ] Add remaining platforms (Facebook Marketplace, Carousell)
  - **FB Marketplace lead:** [`kyleronayne/marketplace-api`](https://github.com/kyleronayne/marketplace-api) — a Python wrapper around Facebook's internal GraphQL API (`/api/graphql/`) that fetches listings without login. Returns price, title, seller, location & photo. Requires lat/long coordinates for search (has a `/locations` geocoding endpoint). **Caveats:** repo is 4 years old with no updates; relies on hardcoded GraphQL `doc_id` values that Facebook rotates, so these are likely stale. Approach is sound but the `doc_id`s will need to be refreshed (intercept current values from browser DevTools → Network → `graphql`). Alternative: use Playwright with a logged-in FB session.
- [ ] Historical price trend tracking with rolling averages
- [ ] Price charts and visualisations (Matplotlib / Plotly)
- [ ] Confidence scoring for item matches (fuzzy matching quality)
- [ ] Seller reputation and listing age as signals
- [ ] Web dashboard (Streamlit or Flask) for interactive browsing

### Phase 3 — Expansion & Automation
- [ ] Expand to additional product categories (electronics, sneakers, etc.)
- [ ] ML-based price prediction (forecast whether a listing is a good deal)
- [ ] Automated alerts via Telegram / Discord / SMS
- [ ] Watchlist feature — track specific models and get alerts when they appear below a threshold
- [ ] Semi-automated buying workflows (pre-fill messages, save listings)

---

## Technology Stack

| Layer | Technology | Rationale |
|-------|-----------|-----------|
| **Language** | Python 3.11+ | Rich ecosystem for scraping, data analysis, and automation. |
| **Web Scraping** | Scrapy + Playwright | Scrapy for structured sites; Playwright for JS-rendered pages (FB Marketplace). |
| **API Client** | `requests` + `ebaysdk` | For platforms with official APIs (eBay). |
| **Data Storage** | SQLite (MVP) → PostgreSQL (scale) | SQLite for local dev simplicity; migrate to Postgres for multi-user or cloud deployment. |
| **Data Analysis** | Pandas, NumPy | Dataframe operations, rolling averages, aggregations. |
| **Item Matching** | `fuzzywuzzy` / `rapidfuzz` + regex | Fuzzy string matching for brand/model identification across listings. |
| **Visualisation** | Matplotlib / Plotly | Price trend charts and dashboards. |
| **Scheduling** | `schedule` / `APScheduler` / cron | Run scrapers and reports on a daily cadence. |
| **Notifications** | `smtplib` (email) / Telegram Bot API | Alert delivery for high-value opportunities. |
| **Dashboard (Phase 2)** | Streamlit or Flask | Lightweight web UI for browsing opportunities interactively. |

---

## Proposed Project Structure

```
marketplace_arbitrage/
├── README.md
├── requirements.txt
├── config/
│   ├── settings.yaml          # API keys, thresholds, platform configs
│   └── fees.yaml              # Platform fee schedules
├── src/
│   ├── scrapers/
│   │   ├── base_scraper.py    # Abstract base class for all scrapers
│   │   ├── ebay_scraper.py
│   │   ├── gumtree_scraper.py
│   │   ├── facebook_scraper.py
│   │   └── carousell_scraper.py
│   ├── matching/
│   │   ├── item_matcher.py    # Cross-platform item matching logic
│   │   └── watch_catalog.py   # Known watch brand/model reference data
│   ├── analysis/
│   │   ├── price_comparator.py
│   │   ├── profit_calculator.py
│   │   └── trend_tracker.py
│   ├── reporting/
│   │   ├── daily_report.py    # Generate the daily opportunity table
│   │   └── notifier.py        # Email / Telegram notifications
│   ├── storage/
│   │   ├── database.py        # DB connection and ORM models
│   │   └── migrations/
│   └── main.py                # Entry point / orchestrator
├── data/
│   ├── raw/                   # Raw scraped data
│   ├── processed/             # Cleaned & matched data
│   └── reports/               # Generated daily reports
├── tests/
│   ├── test_scrapers.py
│   ├── test_matching.py
│   └── test_profit_calc.py
└── docs/
    └── architecture.md
```

---

## Legal & Ethical Considerations

- **Terms of Service**: Scraping may violate platform ToS. Use official APIs where available (eBay). For others, scrape responsibly.
- **Rate Limiting**: Implement polite scraping — respect `robots.txt`, use delays between requests, and rotate user agents.
- **Data Privacy**: Do not store or expose seller personal information. Only capture listing-level data.
- **Australian Consumer Law**: Be aware of obligations if reselling goods (e.g., warranty, refund rights under ACL).
- **Platform Bans**: Use dedicated accounts for scraping; avoid actions that could flag your primary accounts.

---

## Getting Started

```bash
# Clone the repository
git clone https://github.com/your-username/marketplace_arbitrage.git
cd marketplace_arbitrage

# Create a virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure settings
cp config/settings.yaml.example config/settings.yaml
# Edit config/settings.yaml with your API keys and preferences

# Run the scraper + report pipeline
python src/main.py
```

---

## Contributing

Contributions are welcome. Please open an issue first to discuss proposed changes.

## License

MIT License — see [LICENSE](LICENSE) for details.