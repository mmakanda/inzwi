"""
Scraper for Shona Wikipedia (sn.wikipedia.org).

Uses the MediaWiki API to iterate ALL articles efficiently without hammering
the server. Much faster and more polite than crawling HTML pages.

API docs: https://www.mediawiki.org/wiki/API:Allpages
"""
import time
import logging
import requests

from utils.cleaner import clean_text, quality_filter
from utils.writer import DeduplicatingWriter, make_record

logger = logging.getLogger(__name__)

API_URL = "https://sn.wikipedia.org/w/api.php"
ARTICLE_BASE = "https://sn.wikipedia.org/wiki/"

HEADERS = {
    "User-Agent": (
        "ShonaCorpusBot/1.0 (LLM training dataset; "
        "contact: your@email.com)"
    )
}


def _iter_all_page_titles(session: requests.Session) -> list[str]:
    """Yield all article titles from Shona Wikipedia via allpages API."""
    params = {
        "action": "query",
        "list": "allpages",
        "aplimit": "500",
        "apnamespace": "0",       # main (article) namespace
        "apfilterredir": "nonredirects",
        "format": "json",
    }
    titles = []
    while True:
        resp = session.get(API_URL, params=params, headers=HEADERS, timeout=20)
        data = resp.json()
        pages = data.get("query", {}).get("allpages", [])
        for page in pages:
            titles.append(page["title"])

        cont = data.get("continue", {}).get("apcontinue")
        if not cont:
            break
        params["apfrom"] = cont
        time.sleep(0.5)

    logger.info(f"[Wikipedia-SN] Found {len(titles)} article titles.")
    return titles


def _fetch_article_text(title: str, session: requests.Session) -> str | None:
    """Fetch plain text of an article via the TextExtracts API."""
    params = {
        "action": "query",
        "titles": title,
        "prop": "extracts",
        "explaintext": True,       # plain text, no markup
        "exsectionformat": "plain",
        "format": "json",
    }
    try:
        resp = session.get(API_URL, params=params, headers=HEADERS, timeout=20)
        data = resp.json()
        pages = data.get("query", {}).get("pages", {})
        for page_id, page_data in pages.items():
            if page_id == "-1":
                return None
            return page_data.get("extract", "")
    except Exception as e:
        logger.warning(f"[Wikipedia-SN] Error fetching '{title}': {e}")
        return None


def run(output_path: str, delay: float = 0.5):
    """Main entry point for the Shona Wikipedia scraper."""
    logger.info("[Wikipedia-SN] Starting scraper...")
    session = requests.Session()

    titles = _iter_all_page_titles(session)

    with DeduplicatingWriter(output_path) as writer:
        for title in titles:
            raw = _fetch_article_text(title, session)
            if not raw:
                continue

            text = clean_text(raw)
            if not quality_filter(text, min_chars=100, min_words=20):
                continue

            url = ARTICLE_BASE + title.replace(" ", "_")
            record = make_record(
                text=text,
                source="wikipedia_sn",
                url=url,
                title=title,
                domain="encyclopedia",
            )
            written = writer.write(record)
            logger.info(f"[Wikipedia-SN] {'✓' if written else 'dup'} {title}")
            time.sleep(delay)

    logger.info(f"[Wikipedia-SN] Done. Stats: {writer.stats()}")

