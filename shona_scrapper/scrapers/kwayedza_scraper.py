"""
Scraper for Kwayedza (kwayedza.co.zw) — Zimbabwe's primary Shona weekly newspaper.

Strategy:
  1. Walk sitemap / category pages to discover article URLs.
  2. Fetch each article page, extract body text with trafilatura.
  3. Clean + filter + write to JSONL.
"""
import time
import logging
import requests
import trafilatura
from bs4 import BeautifulSoup
from typing import Iterator

from utils.cleaner import clean_text, quality_filter, is_shona
from utils.writer import DeduplicatingWriter, make_record

logger = logging.getLogger(__name__)

BASE_URL = "https://www.kwayedza.co.zw"

# Category/section pages that carry Shona content
CATEGORIES = [
    "/category/nhau/",          # News
    "/category/sports/",        # Sports
    "/category/entertainment/", # Entertainment
    "/category/mhuri/",         # Family
    "/category/zvidzidzo/",     # Education
    "/category/pfungwa/",       # Opinion
    "/category/agriculture/",   # Agriculture
    "/category/business/",      # Business
    "/",                        # Home page
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; ShonaCorpusBot/1.0; "
        "+https://github.com/yourusername/shona-llm-corpus)"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def _get_soup(url: str, session: requests.Session, timeout: int = 15) -> BeautifulSoup | None:
    try:
        resp = session.get(url, headers=HEADERS, timeout=timeout)
        resp.raise_for_status()
        return BeautifulSoup(resp.text, "lxml")
    except Exception as e:
        logger.warning(f"[Kwayedza] Failed to fetch {url}: {e}")
        return None


def _discover_article_urls(session: requests.Session, max_pages: int = 50) -> Iterator[str]:
    """Walk paginated category pages to harvest article links."""
    seen = set()
    for cat in CATEGORIES:
        for page_num in range(1, max_pages + 1):
            page_url = f"{BASE_URL}{cat}page/{page_num}/" if page_num > 1 else f"{BASE_URL}{cat}"
            soup = _get_soup(page_url, session)
            if soup is None:
                break

            links = soup.find_all("a", href=True)
            found_any = False
            for a in links:
                href = a["href"]
                # Article URLs on Kwayedza follow /<year>/<month>/<day>/<slug>/
                if (
                    BASE_URL in href or href.startswith("/")
                ) and href not in seen:
                    full = href if href.startswith("http") else BASE_URL + href
                    # Filter to likely article pages
                    import re
                    if re.search(r'/\d{4}/\d{2}/\d{2}/', full):
                        seen.add(full)
                        found_any = True
                        yield full

            if not found_any:
                break
            time.sleep(1.0)   # polite crawl delay


def _extract_article(url: str, session: requests.Session) -> dict | None:
    """Download one article and extract its text."""
    try:
        resp = session.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        html = resp.text
    except Exception as e:
        logger.warning(f"[Kwayedza] Article fetch failed {url}: {e}")
        return None

    # trafilatura for clean body extraction
    text = trafilatura.extract(
        html,
        include_comments=False,
        include_tables=True,
        no_fallback=False,
    )
    if not text:
        return None

    text = clean_text(text)
    if not quality_filter(text):
        return None
    if not is_shona(text):
        logger.debug(f"[Kwayedza] Skipping non-Shona content: {url}")
        return None

    # Attempt to grab title
    soup = BeautifulSoup(html, "lxml")
    title_tag = soup.find("h1") or soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else ""

    # Attempt to grab publish date
    date_meta = soup.find("meta", {"property": "article:published_time"})
    date = date_meta["content"][:10] if date_meta else None

    return make_record(
        text=text,
        source="kwayedza",
        url=url,
        title=title,
        date=date,
        domain="news",
    )


def run(output_path: str, delay: float = 1.5, max_pages: int = 50):
    """Main entry point for the Kwayedza scraper."""
    logger.info("[Kwayedza] Starting scraper...")
    session = requests.Session()

    with DeduplicatingWriter(output_path) as writer:
        for url in _discover_article_urls(session, max_pages=max_pages):
            record = _extract_article(url, session)
            if record:
                written = writer.write(record)
                status = "✓" if written else "dup"
                logger.info(f"[Kwayedza] {status} {url}")
            time.sleep(delay)

    logger.info(f"[Kwayedza] Done. Stats: {writer.stats()}")

