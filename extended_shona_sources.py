import requests
import json
import time
from pathlib import Path
from typing import List, Dict, Optional
import re
import zipfile
import io

class ExtendedShonaDownloader:
"""Extended downloader with all known Shona sources"""
def __init__(self, output_dir="shona_training_data"):
    self.output_dir = Path(output_dir)
    self.output_dir.mkdir(exist_ok=True)
    self.session = requests.Session()
    self.session.headers.update({
        'User-Agent': 'Mozilla/5.0 (Shona NLP Research Project)'
    })

    # Create subdirectories
    self.raw_dir = self.output_dir / "raw"
    self.processed_dir = self.output_dir / "processed"
    self.raw_dir.mkdir(exist_ok=True)
    self.processed_dir.mkdir(exist_ok=True)

# ==================== SOURCE 1: GITHUB REPOS ====================

def download_github_repos(self):
    """Download Shona datasets from GitHub"""
    print("\n📦 Downloading from GitHub Repositories...")

    repos = [
        {
            'owner': 'HappymoreMasoka',
            'repo': 'Working_with_shona-slang',
            'description': 'Shona slang conversational dataset'
        },
        {
            'owner': 'masakhane-io',
            'repo': 'masakhane-mt',
            'path': 'data/shona',
            'description': 'Masakhane MT benchmarks'
        }
    ]

    for repo in repos:
        try:
            # Download ZIP of repository
            url = f"https://github.com/{repo['owner']}/{repo['repo']}/archive/refs/heads/main.zip"
            response = self.session.get(url, timeout=30)

            if response.status_code == 200:
                # Extract ZIP
                with zipfile.ZipFile(io.BytesIO(response.content)) as z:
                    z.extractall(self.raw_dir / f"github_{repo['repo']}")
                print(f"  ✅ Downloaded: {repo['description']}")
            else:
                # Try master branch
                url = f"https://github.com/{repo['owner']}/{repo['repo']}/archive/refs/heads/master.zip"
                response = self.session.get(url, timeout=30)
                if response.status_code == 200:
                    with zipfile.ZipFile(io.BytesIO(response.content)) as z:
                        z.extractall(self.raw_dir / f"github_{repo['repo']}")
                    print(f"  ✅ Downloaded: {repo['description']}")

        except Exception as e:
            print(f"  ❌ Failed {repo['description']}: {e}")

        time.sleep(1)

# ==================== SOURCE 2: LACUNA FUND DATASETS ====================

def download_lacuna_datasets(self):
    """Download Lacuna Fund African language datasets (includes Shona)"""
    print("\n📦 Downloading Lacuna Fund Datasets...")

    # Lacuna datasets are hosted on various platforms
    # AfriXNLI, AfriMMLU, AfriMGSM, AfriIntent, AfriSlot

    lacuna_sources = [
        {
            'name': 'AfriXNLI',
            'url': 'https://github.com/masakhane-io/afrixnli',
            'description': 'Natural Language Inference for African languages including Shona'
        },
        {
            'name': 'AfriMMLU',
            'url': 'https://github.com/masakhane-io/afrimmlu',
            'description': 'Knowledge-based multi-choice questions'
        }
    ]

    for source in lacuna_sources:
        try:
            zip_url = f"{source['url']}/archive/refs/heads/main.zip"
            response = self.session.get(zip_url, timeout=30)

            if response.status_code == 200:
                with zipfile.ZipFile(io.BytesIO(response.content)) as z:
                    z.extractall(self.raw_dir / f"lacuna_{source['name']}")
                print(f"  ✅ Downloaded: {source['name']}")

        except Exception as e:
            print(f"  ❌ Failed {source['name']}: {e}")

        time.sleep(1)

# ==================== SOURCE 3: OPUS CORPUS ====================

def download_opus_corpus(self):
    """Download Shona from OPUS (Open Parallel Corpus)"""
    print("\n📦 Downloading from OPUS Corpus...")

    # OPUS has Shona parallel texts
    opus_datasets = [
        'JW300',  # Jehovah's Witness texts (Shona available)
        'QED',
        'Tatoeba',
        'Ubuntu'
    ]

    for dataset in opus_datasets:
        try:
            # OPUS API endpoint
            url = f"https://opus.nlpl.eu/download.php?f={dataset}/v1/moses/en-sn.txt.zip"
            response = self.session.get(url, timeout=30)

            if response.status_code == 200 and len(response.content) > 1000:
                with zipfile.ZipFile(io.BytesIO(response.content)) as z:
                    z.extractall(self.raw_dir / f"opus_{dataset}")
                print(f"  ✅ Downloaded: {dataset}")
            else:
                print(f"  ⏭️  No Shona data for: {dataset}")

        except Exception as e:
            print(f"  ❌ Failed {dataset}: {e}")

        time.sleep(0.5)

# ==================== SOURCE 4: BIBLE TEXTS ====================

def download_bible_texts(self):
    """Download Shona Bible texts (public domain)"""
    print("\n📦 Downloading Bible Texts...")

    bible_sources = [
        {
            'url': 'https://archive.org/download/rosettaproject_sna_gen-2/rosettaproject_sna_gen-2.pdf',
            'filename': 'shona_bible_genesis.pdf'
        },
        {
            'url': 'https://archive.org/download/shona-bible-new-testament/shona-bible-new-testament_text.pdf',
            'filename': 'shona_bible_new_testament.pdf'
        }
    ]

    for source in bible_sources:
        try:
            filepath = self.raw_dir / source['filename']
            if filepath.exists():
                print(f"  ⏭️  Already have: {source['filename']}")
                continue

            response = self.session.get(source['url'], stream=True, timeout=30)
            with open(filepath, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
            print(f"  ✅ Downloaded: {source['filename']}")

        except Exception as e:
            print(f"  ❌ Failed {source['filename']}: {e}")

        time.sleep(1)

# ==================== SOURCE 5: WIKIPEDIA DUMP ====================

def download_wikipedia(self):
    """Download Shona Wikipedia dump"""
    print("\n📦 Downloading Shona Wikipedia...")

    try:
        # Wikimedia dumps
        url = "https://dumps.wikimedia.org/snwiki/latest/snwiki-latest-pages-articles.xml.bz2"
        filepath = self.raw_dir / "shona_wiki.xml.bz2"

        if filepath.exists():
            print("  ⏭️  Already have Wikipedia dump")
            return

        print("  ⏳ Downloading Wikipedia (this may take a while)...")
        response = self.session.get(url, stream=True, timeout=60)

        with open(filepath, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
        print("  ✅ Downloaded: Shona Wikipedia")

    except Exception as e:
        print(f"  ❌ Failed Wikipedia: {e}")

# ==================== SOURCE 6: COMMON CRAWL SHONA ====================

def extract_common_crawl_shona(self):
    """Extract Shona text from Common Crawl (if available)"""
    print("\n📦 Checking Common Crawl...")
    print("  ℹ️  Common Crawl extraction requires AWS access")
    print("  ℹ️  See: https://commoncrawl.org/the-data/get-started/")
    print("  ℹ️  Use cc_net for language identification")

def run_all(self):
    """Run all downloaders"""
    print("="*60)
    print("🚀 EXTENDED SHONA DATA COLLECTION")
    print("="*60)

    self.download_github_repos()
    self.download_lacuna_datasets()
    self.download_opus_corpus()
    self.download_bible_texts()
    self.download_wikipedia()
    self.extract_common_crawl_shona()

    print("\n" + "="*60)
    print("✅ All downloads complete!")
    print(f"📁 Raw data saved to: {self.raw_dir}")
    print("="*60)
