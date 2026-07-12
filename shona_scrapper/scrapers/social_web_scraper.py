"""
Scraper for Shona-language content on blogs, forums, and social platforms
that have public web interfaces (no API key required).

Sources:
  1. Shona blog aggregators / personal blogs
  2. ZimboJam / community sites
  3. CommonCrawl WARC extracts (via cc_net / HF datasets)
"""
import time
import logging
import re
import requests
import trafilatura
from bs4 import BeautifulSoup
from typing import Iterator

from utils.cleaner import clean_text, quality_filter, is_shona
from utils.writer import DeduplicatingWriter, make_record

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; ShonaCorpusBot/1.0)"
    )
}

# ── Hand-curated list of Shona-language blogs / community sites ───────────────
SHONA_BLOGS = [
    # Add known Shona blog URLs here
    "https://www.techzim.co.zw",          # Tech news — mixed but has Shona content
    "https://www.263chat.com",            # Zimbabwe community news
    "https://www.zimeye.net",             # Diaspora news, some Shona
    "https://chipindolatest.blogspot.com",  # Shona blog (example placeholder)
    # Add more as discovered
]

# ── Seed URL list for general Shona web content ───────────────────────────────
SEED_URLS = [
    "https://sn.wikipedia.org/wiki/Special:Random",  # Random Shona Wikipedia
]


def _crawl_site(base_url: str, session: requests.Session,
                max_depth: int = 2, max_pages: int = 200) -> Iterator[str]:
    """Simple BFS crawler limited to the same domain."""
    from urllib.parse import urljoin, urlparse
    domain = urlparse(base_url).netloc
    queue = [base_url]
    seen = set()

    while queue and len(seen) < max_pages:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)

        try:
            resp = session.get(url, headers=HEADERS, timeout=15)
            soup = BeautifulSoup(resp.text, "lxml")
        except Exception as e:
            logger.debug(f"[SocialWeb] {url}: {e}")
            continue

        yield url

        if max_depth > 0:
            for a in soup.find_all("a", href=True):
                href = a["href"]
                full = urljoin(url, href)
                parsed = urlparse(full)
                if parsed.netloc == domain and full not in seen:
                    queue.append(full)

        time.sleep(1.0)


def scrape_blogs(output_path: str, max_pages_per_site: int = 100, delay: float = 1.5):
    """Crawl known Shona blog / community sites."""
    session = requests.Session()
    logger.info("[SocialWeb] Starting blog scraper …")

    with DeduplicatingWriter(output_path) as writer:
        for base_url in SHONA_BLOGS:
            logger.info(f"[SocialWeb] Crawling {base_url} …")
            for url in _crawl_site(base_url, session, max_pages=max_pages_per_site):
                try:
                    resp = session.get(url, headers=HEADERS, timeout=15)
                    text = trafilatura.extract(resp.text)
                    if not text:
                        continue
                    text = clean_text(text)
                    if not quality_filter(text):
                        continue
                    if not is_shona(text):
                        continue

                    soup = BeautifulSoup(resp.text, "lxml")
                    h1 = soup.find("h1")
                    title = h1.get_text(strip=True) if h1 else ""
                    date_meta = soup.find("meta", {"property": "article:published_time"})
                    date = date_meta["content"][:10] if date_meta else None

                    record = make_record(
                        text=text, source="shona_blog",
                        url=url, title=title, date=date, domain="blog"
                    )
                    if writer.write(record):
                        logger.info(f"[SocialWeb] ✓ {url}")
                except Exception as e:
                    logger.debug(f"[SocialWeb] {url}: {e}")
                time.sleep(delay)

    logger.info(f"[SocialWeb] Done. {writer.stats()}")


def pull_commoncrawl_shona(output_path: str, max_records: int = 100_000):
    """
    Pull Shona text from Common Crawl via HuggingFace cc_net or similar.
    This requires the 'datasets' library.
    """
    try:
        from datasets import load_dataset
    except ImportError:
        logger.error("datasets not installed.")
        return

    logger.info("[CommonCrawl-SN] Loading Shona CC-Net data via HuggingFace …")
    try:
        # Try cc_net which has Shona (language code 'sn')
        ds = load_dataset("cc100", "sn", split="train", streaming=True,
                          trust_remote_code=True)
        with DeduplicatingWriter(output_path) as writer:
            count = 0
            for row in ds:
                if count >= max_records:
                    break
                text = clean_text(row.get("text", ""))
                if not quality_filter(text, min_chars=100, min_words=20):
                    continue
                record = make_record(
                    text=text,
                    source="cc100_sn",
                    url="https://data.statmt.org/cc-100/",
                    domain="web",
                )
                writer.write(record)
                count += 1
        logger.info(f"[CommonCrawl-SN] Done. {writer.stats()}")
    except Exception as e:
        logger.error(f"[CommonCrawl-SN] Failed: {e}")

