"""
scrapers/existing_datasets.py
==============================
Pull Shona language data from existing open datasets:
  1. HuggingFace — mC4 (Shona), Wikipedia (Shona), CC-100 (Shona)
  2. OPUS — JW300 parallel corpus (Shona monolingual side)
  3. OPUS — Bible corpus (Shona)
  4. Masakhane — AfriXNLI, slang/conversational datasets

All output is JSONL compatible with the rest of the pipeline.
"""
import logging
import os
import time

from utils.cleaner import clean_text, quality_filter, is_shona
from utils.writer import DeduplicatingWriter, make_record

logger = logging.getLogger(__name__)


# ── 1. HuggingFace datasets ───────────────────────────────────────────────────

def pull_huggingface_datasets(output_path: str, max_records: int = 1_000_000):
    """
    Pull Shona text from HuggingFace datasets:
      - allenai/c4  (mC4) language='sn'
      - cc100       language='sn'
      - wikipedia   language='sn'
    """
    try:
        from datasets import load_dataset
    except ImportError:
        logger.error("datasets not installed. Run: pip install datasets")
        return

    sources = [
        {
            "name": "mC4 (Shona)",
            "loader": lambda: load_dataset(
                "allenai/c4", "sn",
                split="train", streaming=True,
                trust_remote_code=True
            ),
            "text_key": "text",
            "source_id": "mc4_sn",
            "domain": "web",
        },
        {
            "name": "CC-100 (Shona)",
            "loader": lambda: load_dataset(
                "cc100", "sn",
                split="train", streaming=True,
                trust_remote_code=True
            ),
            "text_key": "text",
            "source_id": "cc100_sn",
            "domain": "web",
        },
        {
            "name": "Wikipedia (Shona via HF)",
            "loader": lambda: load_dataset(
                "wikipedia", "20220301.sn",
                split="train", streaming=True,
                trust_remote_code=True
            ),
            "text_key": "text",
            "source_id": "wikipedia_hf_sn",
            "domain": "encyclopedia",
        },
    ]

    with DeduplicatingWriter(output_path) as writer:
        total = 0
        for src in sources:
            if total >= max_records:
                break
            logger.info(f"[HF] Loading {src['name']} …")
            try:
                ds = src["loader"]()
                count = 0
                for row in ds:
                    if total >= max_records:
                        break
                    raw = row.get(src["text_key"], "") or ""
                    text = clean_text(raw)
                    if not quality_filter(text, min_chars=100, min_words=20):
                        continue
                    record = make_record(
                        text=text,
                        source=src["source_id"],
                        url=f"https://huggingface.co/datasets/{src['source_id']}",
                        domain=src["domain"],
                    )
                    if writer.write(record):
                        count += 1
                        total += 1
                        if count % 10000 == 0:
                            logger.info(f"[HF] {src['name']}: {count:,} records so far …")
                logger.info(f"[HF] {src['name']}: {count:,} records written.")
            except Exception as e:
                logger.error(f"[HF] {src['name']} failed: {e}")
                logger.info(f"[HF] Skipping {src['name']} and continuing …")
                continue

    logger.info(f"[HF] Done. {writer.stats()}")


# ── 2. OPUS JW300 ─────────────────────────────────────────────────────────────

def pull_opus_jw300(output_path: str, max_records: int = 500_000):
    """
    Pull Shona monolingual text from OPUS JW300 via HuggingFace.
    JW300 is a large parallel corpus including Shona religious text.
    We take only the Shona side.
    """
    try:
        from datasets import load_dataset
    except ImportError:
        logger.error("datasets not installed.")
        return

    logger.info("[OPUS-JW300] Loading Shona side of JW300 …")

    with DeduplicatingWriter(output_path) as writer:
        count = 0
        try:
            # Try HuggingFace opus_books or opus100 with sn
            ds = load_dataset(
                "opus100", "en-sn",
                split="train", streaming=True,
                trust_remote_code=True
            )
            for row in ds:
                if count >= max_records:
                    break
                # Take the Shona side of the translation pair
                sn_text = ""
                translation = row.get("translation", {})
                if isinstance(translation, dict):
                    sn_text = translation.get("sn", "")
                if not sn_text:
                    continue
                text = clean_text(sn_text)
                if not quality_filter(text, min_chars=50, min_words=8):
                    continue
                record = make_record(
                    text=text,
                    source="opus_jw300_sn",
                    url="https://opus.nlpl.eu/JW300.php",
                    domain="religious",
                )
                if writer.write(record):
                    count += 1
                    if count % 10000 == 0:
                        logger.info(f"[OPUS-JW300] {count:,} records …")
        except Exception as e:
            logger.warning(f"[OPUS-JW300] opus100 failed: {e}")
            logger.info("[OPUS-JW300] Trying opus_books fallback …")
            try:
                # Fallback: try loading directly from Helsinki-NLP
                ds = load_dataset(
                    "Helsinki-NLP/opus-100", "en-sn",
                    split="train", streaming=True,
                    trust_remote_code=True
                )
                for row in ds:
                    if count >= max_records:
                        break
                    translation = row.get("translation", {})
                    sn_text = translation.get("sn", "") if isinstance(translation, dict) else ""
                    if not sn_text:
                        continue
                    text = clean_text(sn_text)
                    if not quality_filter(text, min_chars=50, min_words=8):
                        continue
                    record = make_record(
                        text=text,
                        source="opus_jw300_sn",
                        url="https://opus.nlpl.eu/JW300.php",
                        domain="religious",
                    )
                    if writer.write(record):
                        count += 1
            except Exception as e2:
                logger.error(f"[OPUS-JW300] All loaders failed: {e2}")

    logger.info(f"[OPUS-JW300] Done. {writer.stats()}")


# ── 3. OPUS Bible ─────────────────────────────────────────────────────────────

def pull_bible_corpus(output_path: str):
    """
    Pull Shona Bible text from OPUS / HuggingFace.
    Bible text is high-quality, consistent, domain-diverse Shona.
    """
    try:
        from datasets import load_dataset
    except ImportError:
        logger.error("datasets not installed.")
        return

    logger.info("[OPUS-Bible] Loading Shona Bible corpus …")

    with DeduplicatingWriter(output_path) as writer:
        count = 0
        try:
            ds = load_dataset(
                "christos-c/bible-corpus",
                split="train", streaming=True,
                trust_remote_code=True
            )
            for row in ds:
                # Only take Shona verses
                lang = row.get("language", "")
                if lang not in ("sna", "sn", "shona"):
                    continue
                text = clean_text(row.get("text", "") or row.get("verse", ""))
                if not text or len(text) < 20:
                    continue
                record = make_record(
                    text=text,
                    source="opus_bible_sn",
                    url="https://opus.nlpl.eu/bible-uedin.php",
                    domain="religious",
                )
                if writer.write(record):
                    count += 1
        except Exception as e:
            logger.warning(f"[OPUS-Bible] christos-c/bible-corpus failed: {e}")
            # Fallback: try individual Bible verses from another source
            try:
                ds = load_dataset(
                    "wikipedia", "20220301.sn",
                    split="train", streaming=True,
                    trust_remote_code=True
                )
                # Just log — already covered by pull_huggingface_datasets
                logger.info("[OPUS-Bible] Falling back skipped — covered by HF datasets")
            except Exception:
                pass

    logger.info(f"[OPUS-Bible] Done. {writer.stats()}")


# ── 4. Masakhane datasets ─────────────────────────────────────────────────────

def pull_masakhane_slang(output_path: str):
    """
    Pull Shona conversational / slang data from Masakhane and related datasets.
    Includes AfriXNLI (NLI), MasakhaneNEWS, and slang corpora.
    """
    try:
        from datasets import load_dataset
    except ImportError:
        logger.error("datasets not installed.")
        return

    sources = [
        {
            "name": "AfriXNLI (Shona)",
            "loader": lambda: load_dataset(
                "masakhane/afrixnli", "sna",
                split="test", streaming=True,
                trust_remote_code=True
            ),
            "text_fields": ["premise", "hypothesis"],
            "source_id": "masakhane_afrixnli",
            "domain": "nli",
        },
        {
            "name": "MasakhaneNEWS (Shona)",
            "loader": lambda: load_dataset(
                "masakhane/masakhanews", "sna",
                split="train", streaming=True,
                trust_remote_code=True
            ),
            "text_fields": ["text", "headline"],
            "source_id": "masakhane_news_sn",
            "domain": "news",
        },
        {
            "name": "AYA Dataset (Shona)",
            "loader": lambda: load_dataset(
                "CohereForAI/aya_dataset",
                split="train", streaming=True,
                trust_remote_code=True
            ),
            "text_fields": ["inputs", "targets"],
            "source_id": "aya_dataset_sn",
            "domain": "instruction",
            "filter_lang": "sna",
        },
    ]

    with DeduplicatingWriter(output_path) as writer:
        for src in sources:
            logger.info(f"[Masakhane] Loading {src['name']} …")
            try:
                ds = src["loader"]()
                count = 0
                filter_lang = src.get("filter_lang")

                for row in ds:
                    # Language filter for multilingual datasets
                    if filter_lang:
                        row_lang = row.get("language", row.get("lang", ""))
                        if row_lang not in (filter_lang, "sn", "sna", "shona"):
                            continue

                    # Combine all text fields
                    parts = []
                    for field in src["text_fields"]:
                        val = row.get(field, "")
                        if val:
                            parts.append(str(val).strip())
                    combined = " ".join(parts)
                    text = clean_text(combined)

                    if not text or len(text) < 30:
                        continue

                    record = make_record(
                        text=text,
                        source=src["source_id"],
                        url=f"https://huggingface.co/datasets/{src['source_id']}",
                        domain=src["domain"],
                    )
                    if writer.write(record):
                        count += 1

                logger.info(f"[Masakhane] {src['name']}: {count:,} records written.")
            except Exception as e:
                logger.warning(f"[Masakhane] {src['name']} failed: {e} — skipping.")
                continue

    logger.info(f"[Masakhane] Done. {writer.stats()}")

