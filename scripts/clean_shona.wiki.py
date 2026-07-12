import json
from pathlib import Path

# Paths
input_dir = Path("../data/processed/wiki_shona/AA")
output_file = Path("../data/processed/shona_corpus.txt")

articles_kept = 0
total_chars = 0

with open(output_file, "w", encoding="utf-8") as out_f:
    for json_file in input_dir.glob("wiki_*"):
        with open(json_file, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                # Use text if available, else fallback to title
                content = (data.get("text") or "").strip()
                if not content:
                    content = (data.get("title") or "").strip()
                if content:
                    out_f.write(content + "\n")
                    articles_kept += 1
                    total_chars += len(content)

print(f"Articles kept: {articles_kept}")
print(f"Total characters: {total_chars}")
print(f"Corpus saved to: {output_file}")

