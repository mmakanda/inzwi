"""
Post-processing pipeline:
  1. Merge all JSONL files into one master corpus.
  2. Global deduplication (min-hash or SHA-256 exact).
  3. Re-run quality / language filters.
  4. Split into train / validation / test sets.
  5. Optionally export as a HuggingFace Dataset.

Usage:
    python postprocess.py --input_dir data/ --output_dir data/final/
"""
import argparse
import hashlib
import json
import logging
import os
import random
from pathlib import Path

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def iter_jsonl(path: str):
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def merge_and_dedup(input_dir: str, output_path: str) -> int:
    """Merge all .jsonl files, dedup by SHA-256 of text, write master file."""
    seen = set()
    written = 0
    skipped = 0
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as out:
        for root, _, files in os.walk(input_dir):
            for fname in sorted(files):
                if not fname.endswith(".jsonl"):
                    continue
                fpath = os.path.join(root, fname)
                logger.info(f"Merging {fpath} …")
                for record in iter_jsonl(fpath):
                    text = record.get("text", "").strip()
                    h = hashlib.sha256(text.encode()).hexdigest()
                    if h in seen:
                        skipped += 1
                        continue
                    seen.add(h)
                    out.write(json.dumps(record, ensure_ascii=False) + "\n")
                    written += 1

    logger.info(f"Merged: {written} records kept, {skipped} duplicates removed")
    return written


def split_dataset(input_path: str, output_dir: str,
                  train_ratio: float = 0.96,
                  val_ratio: float = 0.02,
                  test_ratio: float = 0.02,
                  seed: int = 42):
    """Shuffle and split into train / val / test JSONL files."""
    records = list(iter_jsonl(input_path))
    random.seed(seed)
    random.shuffle(records)

    n = len(records)
    n_val = max(1, int(n * val_ratio))
    n_test = max(1, int(n * test_ratio))
    n_train = n - n_val - n_test

    splits = {
        "train": records[:n_train],
        "validation": records[n_train:n_train + n_val],
        "test": records[n_train + n_val:],
    }

    Path(output_dir).mkdir(parents=True, exist_ok=True)
    for split_name, split_records in splits.items():
        out_path = os.path.join(output_dir, f"{split_name}.jsonl")
        with open(out_path, "w", encoding="utf-8") as f:
            for rec in split_records:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        logger.info(f"  {split_name}: {len(split_records)} records → {out_path}")

    return {k: len(v) for k, v in splits.items()}


def export_to_huggingface(input_dir: str, repo_id: str, token: str | None = None):
    """
    Push the final dataset to HuggingFace Hub.
    Requires: pip install datasets huggingface_hub
    """
    from datasets import DatasetDict, Dataset
    import json

    logger.info(f"[HF-Export] Loading dataset from {input_dir} …")
    split_map = {}
    for split in ("train", "validation", "test"):
        path = os.path.join(input_dir, f"{split}.jsonl")
        if not os.path.exists(path):
            continue
        records = list(iter_jsonl(path))
        # Flatten meta fields
        rows = []
        for r in records:
            flat = {"text": r["text"]}
            flat.update(r.get("meta", {}))
            rows.append(flat)
        split_map[split] = Dataset.from_list(rows)

    ds_dict = DatasetDict(split_map)
    logger.info(f"[HF-Export] Pushing to {repo_id} …")
    ds_dict.push_to_hub(repo_id, token=token)
    logger.info("[HF-Export] Done!")


def print_stats(input_path: str):
    """Print corpus statistics."""
    total_records = 0
    total_chars = 0
    total_words = 0
    by_source: dict = {}

    for rec in iter_jsonl(input_path):
        total_records += 1
        text = rec.get("text", "")
        total_chars += len(text)
        total_words += len(text.split())
        source = rec.get("meta", {}).get("source", "unknown")
        by_source[source] = by_source.get(source, 0) + 1

    print("\n" + "="*50)
    print("  SHONA CORPUS STATISTICS")
    print("="*50)
    print(f"  Total records : {total_records:,}")
    print(f"  Total chars   : {total_chars:,}")
    print(f"  Total words   : {total_words:,}")
    print(f"  Avg doc length: {total_chars // max(total_records, 1):,} chars")
    print("\n  Records by source:")
    for src, cnt in sorted(by_source.items(), key=lambda x: -x[1]):
        print(f"    {src:<30} {cnt:>8,}")
    print("="*50 + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Shona corpus post-processing")
    parser.add_argument("--input_dir", default="data/", help="Directory with raw JSONL files")
    parser.add_argument("--output_dir", default="data/final/", help="Output directory for splits")
    parser.add_argument("--hf_repo", default="", help="HuggingFace repo ID to push to")
    parser.add_argument("--hf_token", default="", help="HuggingFace API token")
    args = parser.parse_args()

    # Step 1: Merge + dedup
    master_path = os.path.join(args.output_dir, "shona_corpus_master.jsonl")
    n = merge_and_dedup(args.input_dir, master_path)

    if n == 0:
        logger.warning("No records found! Have you run the scrapers yet?")
    else:
        # Step 2: Stats
        print_stats(master_path)

        # Step 3: Split
        split_dataset(master_path, args.output_dir)

        # Step 4: Optional HF push
        if args.hf_repo:
            export_to_huggingface(
                args.output_dir,
                args.hf_repo,
                token=args.hf_token or None,
            )
