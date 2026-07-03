"""Selenium-based comparable listing lookup for vehicle valuation.

This is a *single-vehicle lookup* helper for an underwriter checking one
application at a time - it is not a bulk crawler, and must not be adapted
into one. Before using this against the live site:

  1. Read sgcarmart.com's Terms of Use and robots.txt and confirm this kind
     of automated lookup is permitted; get legal/compliance sign-off for
     production use. Prefer a licensed data feed or official API/partnership
     over scraping wherever one is available.
  2. Verify ``SEARCH_PATH``/``PARAM_*`` and ``RESULT_PRICE_CSS_SELECTOR``
     below against the live site's current search form and result markup
     (inspect via browser devtools) - they are placeholders and have NOT
     been verified against a live fetch, because this development
     environment's network policy blocks outbound access to sgcarmart.com.
  3. Keep request volume low (one search per application, with the built-in
     delay below) and set a descriptive User-Agent identifying your
     organisation and a contact point.

The HTML-parsing logic (``parse_prices_from_text``) is a pure function with
no browser/network dependency, so it can be unit tested independently of
Selenium and the live site.
"""

from __future__ import annotations

import re
import time
from urllib.parse import urlencode

SEARCH_BASE_URL = "https://www.sgcarmart.com/used_cars/listing.php"

# TODO: verify these query parameter names against the live search form
# before relying on this in production.
PARAM_MAKE = "MAK"
PARAM_MODEL = "MOD"
PARAM_YEAR_FROM = "YRF"
PARAM_YEAR_TO = "YRT"

# TODO: verify this CSS selector against the live results page markup.
RESULT_PRICE_CSS_SELECTOR = ".listing_price, .price_tag"

PRICE_PATTERN = re.compile(r"\$\s?([\d]{1,3}(?:,\d{3})+|\d{4,6})")


def build_search_url(
    make: str,
    model: str,
    year_from: int,
    year_to: int | None = None,
    base_url: str = SEARCH_BASE_URL,
) -> str:
    """Build a used-car search URL for the given make/model/year range."""
    params = {
        PARAM_MAKE: make,
        PARAM_MODEL: model,
        PARAM_YEAR_FROM: year_from,
        PARAM_YEAR_TO: year_to or year_from,
    }
    return f"{base_url}?{urlencode(params)}"


def parse_prices_from_text(
    html_or_text: str, min_price: float = 3_000, max_price: float = 500_000
) -> list[float]:
    """Extract plausible SGD listing prices (e.g. "$88,000") from raw text.

    This is a permissive fallback used when no verified CSS selector is
    available for the results page; it filters matches to a plausible car
    price range to cut down on false positives from unrelated numbers.
    """
    prices: list[float] = []
    for match in PRICE_PATTERN.finditer(html_or_text):
        value = float(match.group(1).replace(",", ""))
        if min_price <= value <= max_price:
            prices.append(value)
    return prices


def extract_listing_prices(driver, css_selector: str | None = None) -> list[float]:
    """Extract listing prices from a loaded Selenium page.

    Prefers a verified CSS selector (element-by-element) over the generic
    text regex fallback, since it is far less prone to false positives.
    """
    from selenium.webdriver.common.by import By

    selector = css_selector or RESULT_PRICE_CSS_SELECTOR
    elements = driver.find_elements(By.CSS_SELECTOR, selector)
    if elements:
        prices: list[float] = []
        for el in elements:
            prices.extend(parse_prices_from_text(el.text))
        if prices:
            return prices
    # Fall back to scanning the whole page if the selector found nothing.
    return parse_prices_from_text(driver.page_source)


def fetch_comparables_via_selenium(
    make: str,
    model: str,
    year_from: int,
    year_to: int | None = None,
    max_results: int = 10,
    css_selector: str | None = None,
    headless: bool = True,
    page_load_timeout: int = 20,
    polite_delay_seconds: float = 1.0,
) -> list[float]:
    """Launch a headless Chrome session, run a single search, and return
    comparable listing prices. Requires the ``selenium`` package and a
    Chrome/Chromium browser reachable by Selenium Manager (Selenium >= 4.6
    resolves a matching driver automatically).

    Raises ``RuntimeError`` with a descriptive message on failure (missing
    browser, network policy blocking the site, or no prices found), so
    callers can fall back to manual comparable entry.
    """
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options

    url = build_search_url(make, model, year_from, year_to)

    options = Options()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument(
        "user-agent=CreditScoringAgent/1.0 (+internal underwriting valuation lookup)"
    )

    driver = None
    try:
        driver = webdriver.Chrome(options=options)
        driver.set_page_load_timeout(page_load_timeout)
        driver.get(url)
        time.sleep(polite_delay_seconds)  # let dynamic content settle; keep this single-shot
        prices = extract_listing_prices(driver, css_selector)
    except Exception as exc:  # noqa: BLE001 - surface any selenium/browser error uniformly
        raise RuntimeError(
            f"Live comparable lookup failed ({exc!r}). Falling back to manual comparables "
            "or the depreciation heuristic is recommended. Common causes: no Chrome/Chromium "
            "available, outbound network access to sgcarmart.com blocked by this environment's "
            "network policy, or the site's markup/selectors have changed since "
            "RESULT_PRICE_CSS_SELECTOR was set."
        ) from exc
    finally:
        if driver is not None:
            driver.quit()

    if not prices:
        raise RuntimeError(
            "No comparable prices found on the results page - the search returned no "
            "matches, or the CSS selector/regex fallback needs updating for the site's "
            "current markup."
        )
    return prices[:max_results]
