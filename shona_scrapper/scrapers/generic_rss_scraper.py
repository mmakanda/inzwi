"""
Generic RSS / Atom feed scraper for any Zimbabwean Shona-language news site.
Add new feed URLs to FEEDS list to extend coverage.
"""
import time
import logging
import requests
import feedparser
import trafilatura
from bs4 import BeautifulSoup

from utils.cleaner import clean_text, quality_filter, is_shona
from utils.writer import DeduplicatingWriter, make_record

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; ShonaCorpusBot/1.0)"
    )
}

# ── Add RSS/Atom feeds here ───────────────────────────────────────────────────
FEEDS = [
    # Kwayedza RSS
    {"url": "https://www.kwayedza.co.zw/feed/", "source": "kwayedza", "domain": "news"},
    # H-Metro Shona
    {"url": "https://www.hmetro.co.zw/feed/", "source": "hmetro", "domain": "news"},
    # Manica Post
    {"url": "https://www.manicapost.co.zw/feed/", "source": "manicapost", "domain": "news"},
    # Sunday Mail
    {"url": "https://www.sundaymail.co.zw/feed/", "source": "sundaymail", "domain": "news"},
    # Nehanda Radio (sometimes Shona articles)
    {"url": "https://nehandaradio.com/feed/", "source": "nehanda_radio", "domain": "news"},
    # Pindula
    {"url": "https://news.pindula.co.zw/feed/", "source": "pindula", "domain": "news"},
    # ZimEye
    {"url": "https://www.zimeye.net/feed/", "source": "zimeye", "domain": "news"},
    # 263Chat
    {"url": "https://263chat.com/feed/", "source": "263chat", "domain": "news"},
    # Bulawayo24 (mixes Shona)
    {"url": "https://bulawayo24.com/rss.xml", "source": "bulawayo24", "domain": "news"},
    # ZimLive
    {"url": "https://www.zimlive.com/feed/", "source": "zimlive", "domain": "news"},
]


def _fetch_article_text(url: str, session: requests.Session) -> str | None:
    try:
        resp = session.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        text = trafilatura.extract(resp.text, include_comments=False)
        return text
    except Exception as e:
        logger.warning(f"[RSS] Fetch failed {url}: {e}")
        return None


def run(output_path: str, delay: float = 1.0):
    logger.info("[RSS] Starting generic RSS scraper …")
    session = requests.Session()

    with DeduplicatingWriter(output_path) as writer:
        for feed_cfg in FEEDS:
            feed_url = feed_cfg["url"]
            source = feed_cfg["source"]
            domain = feed_cfg["domain"]

            logger.info(f"[RSS] Parsing feed: {feed_url}")
            try:
                parsed = feedparser.parse(feed_url)
            except Exception as e:
                logger.warning(f"[RSS] feedparser error {feed_url}: {e}")
                continue

            for entry in parsed.entries:
                url = entry.get("link", "")
                if not url:
                    continue

                # Try summary first (fast path)
                summary = entry.get("summary", "")
                text = clean_text(summary)

                # If summary is too short, fetch full article
                if len(text) < 300:
                    full = _fetch_article_text(url, session)
                    if full:
                        text = clean_text(full)

                if not quality_filter(text):
                    continue
                if not is_shona(text):
                    continue

                title = entry.get("title", "")
                date = entry.get("published", "")[:10] if entry.get("published") else None

                record = make_record(
                    text=text,
                    source=source,
                    url=url,
                    title=title,
                    date=date,
                    domain=domain,
                )
                written = writer.write(record)
                logger.info(f"[RSS] {'✓' if written else 'dup'} {source}: {title[:60]}")
                time.sleep(delay)

    logger.info(f"[RSS] Done. {writer.stats()}")

