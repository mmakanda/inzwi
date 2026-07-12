"""
Scraper for open-access Shona textbooks and educational materials.

Sources:
  1. Open Library / Internet Archive — Shona books available for borrowing/download
  2. African Storybook (africanstorycenter.org) — free Shona children's stories
  3. Global Digital Library (digitallibrary.io) — Shona children's books
  4. StoryWeaver (storyweaver.org.in) — Shona stories
  5. ZimSEC / ZIMSEC openly available past papers with Shona text

NOTE: Only download materials that are openly licensed (CC, public domain, or
      explicitly free for download). Check each source's terms before bulk use.
"""
import time
import logging
import requests
from bs4 import BeautifulSoup
import trafilatura

from utils.cleaner import clean_text, quality_filter, is_shona
from utils.writer import DeduplicatingWriter, make_record

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; ShonaCorpusBot/1.0)"
}

# ── 1. African Storybook (africanstorycenter.org) ────────────────────────────
AFRICAN_SB_SEARCH = (
    "https://www.africanstorybook.org/booklist.php"
    "?language=Shona&level=&page=1"
)

def scrape_african_storybook(output_path: str, delay: float = 2.0):
    """Scrape Shona stories from African Storybook Project."""
    session = requests.Session()
    logger.info("[AfricanStorybook] Starting …")

    # Discover book IDs from the listing page
    try:
        resp = session.get(AFRICAN_SB_SEARCH, headers=HEADERS, timeout=20)
        soup = BeautifulSoup(resp.text, "lxml")
    except Exception as e:
        logger.error(f"[AfricanStorybook] Failed to fetch listing: {e}")
        return

    book_links = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "book.php" in href and "id=" in href:
            full = "https://www.africanstorybook.org/" + href.lstrip("/")
            book_links.append(full)

    logger.info(f"[AfricanStorybook] Found {len(book_links)} Shona books")

    with DeduplicatingWriter(output_path) as writer:
        for url in book_links:
            try:
                resp = session.get(url, headers=HEADERS, timeout=20)
                text = trafilatura.extract(resp.text)
                if not text:
                    continue
                text = clean_text(text)
                if not quality_filter(text, min_chars=80, min_words=15):
                    continue

                soup2 = BeautifulSoup(resp.text, "lxml")
                title_tag = soup2.find("h1") or soup2.find("title")
                title = title_tag.get_text(strip=True) if title_tag else ""

                record = make_record(
                    text=text,
                    source="african_storybook",
                    url=url,
                    title=title,
                    domain="children_literature",
                )
                writer.write(record)
                logger.info(f"[AfricanStorybook] ✓ {title}")
            except Exception as e:
                logger.warning(f"[AfricanStorybook] {url}: {e}")
            time.sleep(delay)

    logger.info(f"[AfricanStorybook] Done. {writer.stats()}")


# ── 2. Global Digital Library ────────────────────────────────────────────────
GDL_API = "https://digitallibrary.io/api/books?language=sna&page_size=100&page={page}"

def scrape_gdl(output_path: str, delay: float = 2.0):
    """Scrape Shona books from the Global Digital Library API."""
    session = requests.Session()
    logger.info("[GDL] Starting …")

    with DeduplicatingWriter(output_path) as writer:
        for page in range(1, 20):
            url = GDL_API.format(page=page)
            try:
                resp = session.get(url, headers=HEADERS, timeout=20)
                data = resp.json()
            except Exception as e:
                logger.warning(f"[GDL] Page {page} failed: {e}")
                break

            results = data.get("results", [])
            if not results:
                break

            for book in results:
                # Each book has a "downloads" list with PDF/EPUB links
                book_url = book.get("bookUrl", "")
                content_url = book.get("epub", "") or book.get("pdf", "")
                title = book.get("title", "")

                if not content_url:
                    continue

                logger.info(f"[GDL] Downloading: {title}")
                # For EPUB/PDF we just note the URL; full extraction needs PyMuPDF/ebooklib
                # Here we pull the web page version if available
                try:
                    resp2 = session.get(book_url, headers=HEADERS, timeout=20)
                    text = trafilatura.extract(resp2.text)
                    if not text:
                        continue
                    text = clean_text(text)
                    if not quality_filter(text, min_chars=80, min_words=15):
                        continue
                    record = make_record(
                        text=text,
                        source="global_digital_library",
                        url=book_url,
                        title=title,
                        domain="children_literature",
                    )
                    writer.write(record)
                except Exception as e:
                    logger.warning(f"[GDL] {book_url}: {e}")
                time.sleep(delay)

    logger.info(f"[GDL] Done. {writer.stats()}")


# ── 3. Internet Archive — search for Shona texts ────────────────────────────
IA_SEARCH_URL = (
    "https://archive.org/advancedsearch.php"
    "?q=language%3AShona+mediatype%3Atexts"
    "&fl%5B%5D=identifier&fl%5B%5D=title"
    "&rows=200&page={page}&output=json"
)

IA_TEXT_URL = "https://archive.org/download/{identifier}/{identifier}_djvu.txt"


def scrape_internet_archive(output_path: str, delay: float = 2.0):
    """Search Internet Archive for freely available Shona text books."""
    session = requests.Session()
    logger.info("[InternetArchive] Starting Shona text search …")

    all_items = []
    for page in range(1, 5):
        try:
            resp = session.get(IA_SEARCH_URL.format(page=page),
                               headers=HEADERS, timeout=20)
            data = resp.json()
            docs = data.get("response", {}).get("docs", [])
            all_items.extend(docs)
            if not docs:
                break
        except Exception as e:
            logger.warning(f"[InternetArchive] Search page {page}: {e}")
            break
        time.sleep(1.0)

    logger.info(f"[InternetArchive] Found {len(all_items)} items")

    with DeduplicatingWriter(output_path) as writer:
        for item in all_items:
            identifier = item.get("identifier", "")
            title = item.get("title", "")
            txt_url = IA_TEXT_URL.format(identifier=identifier)

            try:
                resp = session.get(txt_url, headers=HEADERS, timeout=30)
                if resp.status_code != 200:
                    continue
                text = clean_text(resp.text)
                if not quality_filter(text, min_chars=500):
                    continue
                if not is_shona(text):
                    continue

                book_url = f"https://archive.org/details/{identifier}"
                record = make_record(
                    text=text[:50_000],   # cap to 50k chars per doc
                    source="internet_archive",
                    url=book_url,
                    title=title,
                    domain="book",
                )
                writer.write(record)
                logger.info(f"[InternetArchive] ✓ {title}")
            except Exception as e:
                logger.warning(f"[InternetArchive] {identifier}: {e}")
            time.sleep(delay)

    logger.info(f"[InternetArchive] Done. {writer.stats()}")

