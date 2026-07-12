"""
Scraper for H-Metro (hmetro.co.zw) — Zimbabwe tabloid with Shona-language sections.

Targets the Shona-language section pages and any articles written in Shona.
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

BASE_URL = "https://www.hmetro.co.zw"

SHONA_SECTIONS = [
    "/category/shona/",
    "/category/nhau/",
    "/category/mhuri-neudzi/",
    "/category/sport/",
    "/category/magariro/",
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; ShonaCorpusBot/1.0; "
        "+https://github.com/yourusername/shona-llm-corpus)"
    )
}


def _get_soup(url: str, session: requests.Session) -> BeautifulSoup | None:
    try:
        resp = session.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        return BeautifulSoup(resp.text, "lxml")
    except Exception as e:
        logger.warning(f"[HMetro] Failed {url}: {e}")
        return None


def _discover_urls(session: requests.Session, max_pages: int = 30) -> Iterator[str]:
    seen = set()
    for section in SHONA_SECTIONS:
        for page_num in range(1, max_pages + 1):
            url = (
                f"{BASE_URL}{section}page/{page_num}/"
                if page_num > 1
                else f"{BASE_URL}{section}"
            )
            soup = _get_soup(url, session)
            if soup is None:
                break

            found = False
            for a in soup.find_all("a", href=True):
                href = a["href"]
                full = href if href.startswith("http") else BASE_URL + href
                if full not in seen and re.search(r'/\d{4}/\d{2}/\d{2}/', full):
                    seen.add(full)
                    found = True
                    yield full

            if not found:
                break
            time.sleep(1.0)


def _extract(url: str, session: requests.Session) -> dict | None:
    try:
        resp = session.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        html = resp.text
    except Exception as e:
        logger.warning(f"[HMetro] Fetch failed {url}: {e}")
        return None

    text = trafilatura.extract(html, include_comments=False, include_tables=True)
    if not text:
        return None

    text = clean_text(text)
    if not quality_filter(text):
        return None
    if not is_shona(text):
        return None

    soup = BeautifulSoup(html, "lxml")
    h1 = soup.find("h1")
    title = h1.get_text(strip=True) if h1 else ""
    date_meta = soup.find("meta", {"property": "article:published_time"})
    date = date_meta["content"][:10] if date_meta else None

    return make_record(
        text=text, source="hmetro", url=url,
        title=title, date=date, domain="news"
    )


def run(output_path: str, delay: float = 1.5, max_pages: int = 30):
    logger.info("[HMetro] Starting scraper...")
    session = requests.Session()
    with DeduplicatingWriter(output_path) as writer:
        for url in _discover_urls(session, max_pages):
            record = _extract(url, session)
            if record:
                writer.write(record)
                logger.info(f"[HMetro] ✓ {url}")
            time.sleep(delay)
    logger.info(f"[HMetro] Done. {writer.stats()}")

