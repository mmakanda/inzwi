"""
╔══════════════════════════════════════════════════════════╗
║       SHONA LLM TRAINING CORPUS — MASTER SCRAPER        ║
║       Run this file to collect all Shona text data.      ║
╚══════════════════════════════════════════════════════════╝

Usage:
    # Run everything (recommended order):
    python main.py --all

    # Or run individual sources:
    python main.py --hf_datasets          # HuggingFace: mC4, Wikipedia, CC-100
    python main.py --wikipedia            # Direct Shona Wikipedia API
    python main.py --rss                  # All RSS feeds (10+ news sites)
    python main.py --kwayedza             # Kwayedza deep scrape
    python main.py --hmetro               # H-Metro deep scrape
    python main.py --pindula              # Pindula deep scrape
    python main.py --textbooks            # African Storybook, Internet Archive
    python main.py --blogs                # Blog / community sites
    python main.py --opus                 # OPUS Bible + JW300 corpora
    python main.py --postprocess          # Merge, dedup, split all outputs
"""

import argparse
import logging
import os
import sys

# ── ensure utils/ and scrapers/ are importable ───────────────────────────────
sys.path.insert(0, os.path.dirname(__file__))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("logs/scraper.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger("main")

DATA_DIR = "data"
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs("logs", exist_ok=True)


def p(name: str) -> str:
    """Return output JSONL path for a given scraper name."""
    return os.path.join(DATA_DIR, f"{name}.jsonl")


def run_hf_datasets():
    from scrapers.existing_datasets import pull_huggingface_datasets
    pull_huggingface_datasets(p("hf_datasets"), max_records=1_000_000)


def run_wikipedia():
    from scrapers.wikipedia_shona import run
    run(p("wikipedia_direct"))


def run_rss():
    from scrapers.generic_rss_scraper import run
    run(p("rss_feeds"))


def run_kwayedza():
    from scrapers.kwayedza_scraper import run
    run(p("kwayedza"), max_pages=100)


def run_hmetro():
    from scrapers.hmetro_scraper import run
    run(p("hmetro"), max_pages=50)


def run_pindula():
    from scrapers.pindula_scraper import run
    run(p("pindula"), max_pages=50)


def run_textbooks():
    from scrapers.textbooks_scraper import (
        scrape_african_storybook,
        scrape_gdl,
        scrape_internet_archive,
    )
    scrape_african_storybook(p("african_storybook"))
    scrape_gdl(p("global_digital_library"))
    scrape_internet_archive(p("internet_archive"))


def run_blogs():
    from scrapers.social_web_scraper import scrape_blogs
    scrape_blogs(p("blogs"))


def run_opus():
    from scrapers.existing_datasets import pull_opus_jw300, pull_bible_corpus
    pull_opus_jw300(p("opus_jw300"))
    pull_bible_corpus(p("opus_bible"))


def run_masakhane():
    from scrapers.existing_datasets import pull_masakhane_slang
    pull_masakhane_slang(p("masakhane_slang"))


def run_postprocess():
    import postprocess
    out_dir = os.path.join(DATA_DIR, "final")
    master = os.path.join(out_dir, "shona_corpus_master.jsonl")
    n = postprocess.merge_and_dedup(DATA_DIR, master)
    if n > 0:
        postprocess.print_stats(master)
        postprocess.split_dataset(master, out_dir)
        logger.info(f"Final corpus written to {out_dir}/")


# ── Source registry ───────────────────────────────────────────────────────────
SOURCES = {
    "hf_datasets": (run_hf_datasets,  "HuggingFace: mC4 + Wikipedia + CC-100 (Shona)"),
    "wikipedia":   (run_wikipedia,    "Shona Wikipedia via MediaWiki API"),
    "rss":         (run_rss,          "All RSS feeds (Kwayedza, HMetro, Manica, etc.)"),
    "kwayedza":    (run_kwayedza,     "Kwayedza deep site scrape"),
    "hmetro":      (run_hmetro,       "H-Metro deep site scrape"),
    "pindula":     (run_pindula,      "Pindula deep site scrape"),
    "textbooks":   (run_textbooks,    "Textbooks: AfricanStorybook + GDL + Internet Archive"),
    "blogs":       (run_blogs,        "Shona blogs & community sites"),
    "opus":        (run_opus,         "OPUS: Bible + JW300 Shona monolingual"),
    "masakhane":   (run_masakhane,    "Masakhane Shona slang/conversational dataset"),
    "postprocess": (run_postprocess,  "Merge, dedup, split all collected data"),
}


def main():
    parser = argparse.ArgumentParser(
        description="Shona LLM Corpus Scraper",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="\n".join(
            f"  --{k:<14} {desc}" for k, (_, desc) in SOURCES.items()
        ),
    )
    parser.add_argument("--all", action="store_true",
                        help="Run ALL scrapers then post-process")
    for key in SOURCES:
        parser.add_argument(f"--{key}", action="store_true",
                            help=SOURCES[key][1])

    args = parser.parse_args()

    if args.all:
        for key, (fn, desc) in SOURCES.items():
            logger.info(f"\n{'='*60}")
            logger.info(f"  STARTING: {desc}")
            logger.info(f"{'='*60}")
            try:
                fn()
            except Exception as e:
                logger.error(f"Source '{key}' failed: {e}", exc_info=True)
        return

    ran_any = False
    for key, (fn, desc) in SOURCES.items():
        if getattr(args, key, False):
            logger.info(f"Running: {desc}")
            fn()
            ran_any = True

    if not ran_any:
        parser.print_help()
        print("\n💡 Tip: Run `python main.py --all` to collect everything.")


if __name__ == "__main__":
    main()

