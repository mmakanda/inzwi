"""
Scraper for Pindula News (news.pindula.co.zw) — Zimbabwe news aggregator
that often includes Shona-language content.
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

BASE_URL = "https://news.pindula.co.zw"

CATEGORIES = [
    "/category/local/",
    "/category/entertainment/",
    "/category/sport/",
    "/category/politics/",
    "/category/community/",
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; ShonaCorpusBot/1.0)"
    )
}


def _get_soup(url: str, session: requests.Session) -> BeautifulSoup | None:
    try:
        r = session.get(url, headers=HEADERS, timeout=15)
        r.raise_for_status()
        return BeautifulSoup(r.text, "lxml")
    except Exception as e:
        logger.warning(f"[Pindula] {url}: {e}")
        return None


def _discover_urls(session: requests.Session, max_pages: int = 20) -> Iterator[str]:
    seen = set()
    for cat in CATEGORIES:
        for page in range(1, max_pages + 1):
            url = f"{BASE_URL}{cat}page/{page}/" if page > 1 else f"{BASE_URL}{cat}"
            soup = _get_soup(url, session)
            if not soup:
                break
            found = False
            for a in soup.find_all("a", href=True):
                href = a["href"]
                full = href if href.startswith("http") else BASE_URL + href
                if full not in seen and re.search(r'/\d{4}/\d{2}/', full):
                    seen.add(full)
                    found = True
                    yield full
            if not found:
                break
            time.sleep(1.0)


def _extract(url: str, session: requests.Session) -> dict | None:
    try:
        resp = session.get(url, headers=HEADERS, timeout=15)
        html = resp.text
    except Exception as e:
        logger.warning(f"[Pindula] {url}: {e}")
        return None

    text = trafilatura.extract(html)
    if not text:
        return None
    text = clean_text(text)
    if not quality_filter(text) or not is_shona(text):
        return None

    soup = BeautifulSoup(html, "lxml")
    h1 = soup.find("h1")
    title = h1.get_text(strip=True) if h1 else ""
    date_meta = soup.find("meta", {"property": "article:published_time"})
    date = date_meta["content"][:10] if date_meta else None

    return make_record(text=text, source="pindula", url=url,
                       title=title, date=date, domain="news")


def run(output_path: str, delay: float = 1.5, max_pages: int = 20):
    logger.info("[Pindula] Starting scraper...")
    session = requests.Session()
    with DeduplicatingWriter(output_path) as writer:
        for url in _discover_urls(session, max_pages):
            rec = _extract(url, session)
            if rec:
                writer.write(rec)
                logger.info(f"[Pindula] ✓ {url}")
            time.sleep(delay)
    logger.info(f"[Pindula] Done. {writer.stats()}")

