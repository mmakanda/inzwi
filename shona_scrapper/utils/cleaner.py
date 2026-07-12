"""
Text cleaning utilities for Shona LLM training data.
"""
import re
import unicodedata
import ftfy
from langdetect import detect, LangDetectException


# ── Shona-specific vocabulary hints for language verification ──────────────────
SHONA_HINTS = [
    "ndi", "iri", "ini", "uko", "uyu", "iye", "isu", "imi", "ivo",
    "kuti", "uye", "asi", "saka", "zvino", "kana", "pane", "mune",
    "zve", "cha", "chi", "mu", "ku", "pa", "ma", "mi", "va",
    "vanhu", "mwari", "zimbabwe", "harare", "murume", "mukadzi",
    "mwana", "baba", "amai", "sekuru", "tete", "mbuya", "nyika",
    "shona", "kwayedza", "hwedza", "ndoda", "ndiri", "achiti",
    "anoti", "vakati", "masvingo", "mutare", "gweru", "bulawayo",
]


def is_shona(text: str, min_hints: int = 2) -> bool:
    """
    Heuristic check: a doc is 'Shona enough' if it passes langdetect
    OR contains several Shona vocabulary hints.
    langdetect sometimes mis-tags Shona as 'so', 'sw', 'af', 'cy', etc.
    """
    if not text or len(text.strip()) < 50:
        return False

    text_lower = text.lower()
    hint_count = sum(
        1 for w in SHONA_HINTS
        if re.search(r'\b' + re.escape(w) + r'\b', text_lower)
    )
    if hint_count >= min_hints:
        return True

    try:
        lang = detect(text)
        return lang in ("sn",)
    except LangDetectException:
        return False


def clean_text(text: str) -> str:
    """Apply a full cleaning pipeline to raw scraped text."""
    if not text:
        return ""

    # 1. Fix mojibake / encoding issues
    text = ftfy.fix_text(text)

    # 2. Normalise unicode (NFC)
    text = unicodedata.normalize("NFC", text)

    # 3. Remove zero-width / invisible characters
    text = re.sub(r'[\u200b\u200c\u200d\ufeff\u00ad]', '', text)

    # 4. Collapse multiple spaces / tabs → single space
    text = re.sub(r'[ \t]+', ' ', text)

    # 5. Collapse 3+ consecutive newlines → 2
    text = re.sub(r'\n{3,}', '\n\n', text)

    # 6. Strip trailing whitespace on each line
    text = '\n'.join(line.rstrip() for line in text.splitlines())

    # 7. Strip leading/trailing whitespace
    text = text.strip()

    return text


def quality_filter(text: str,
                   min_chars: int = 200,
                   max_chars: int = 500_000,
                   min_words: int = 30) -> bool:
    """Return True if the text passes basic quality checks."""
    if not text:
        return False
    if len(text) < min_chars or len(text) > max_chars:
        return False
    words = text.split()
    if len(words) < min_words:
        return False
    # Reject if >60 % of tokens look like URLs / HTML artefacts
    url_like = sum(1 for w in words if w.startswith(('http', '<', '&', '#')))
    if url_like / len(words) > 0.6:
        return False
    return True

