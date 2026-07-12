"""
JSONL writer with deduplication support.
Output format compatible with HuggingFace datasets and standard LLM fine-tuning.
"""
import json
import hashlib
import os
from datetime import datetime
from pathlib import Path
from typing import Optional


def make_record(text: str,
                source: str,
                url: str,
                title: str = "",
                date: Optional[str] = None,
                language: str = "sn",
                domain: str = "") -> dict:
    """Build a standard JSONL record."""
    return {
        "text": text,
        "meta": {
            "source": source,
            "url": url,
            "title": title,
            "date": date or datetime.utcnow().strftime("%Y-%m-%d"),
            "language": language,
            "domain": domain,
            "char_count": len(text),
            "word_count": len(text.split()),
        }
    }


class DeduplicatingWriter:
    """
    Writes records to a JSONL file, skipping exact duplicate texts
    using a SHA-256 content hash.
    """
    def __init__(self, output_path: str):
        self.output_path = output_path
        self.seen_hashes: set = set()
        self.written = 0
        self.skipped = 0
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        self._fh = open(output_path, "a", encoding="utf-8")

    def write(self, record: dict) -> bool:
        text = record.get("text", "")
        h = hashlib.sha256(text.strip().encode()).hexdigest()
        if h in self.seen_hashes:
            self.skipped += 1
            return False
        self.seen_hashes.add(h)
        self._fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.written += 1
        return True

    def close(self):
        self._fh.flush()
        self._fh.close()

    def stats(self) -> dict:
        return {"written": self.written, "skipped_duplicates": self.skipped}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

