"""Generate the synthetic email dataset  ->  data/emails.csv

Usage (from the project root):
    python data/generate_dataset.py

The emails themselves are hand-written in data/corpus/. This script only:
  1. shuffles them with a fixed seed (so categories are mixed like a real inbox),
  2. assigns increasing timestamps and IDs (EM001, EM002, ...),
  3. writes a CSV.
Running it twice always produces an identical file (deterministic).
"""
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for p in (str(ROOT), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)

from corpus import ALL_EMAILS  # noqa: E402

SEED = 42
START = datetime(2026, 11, 2, 8, 0)
OUTPUT_PATH = HERE / "emails.csv"
CSV_ENCODING = "utf-8-sig"  # BOM so Excel shows characters correctly

COLUMNS = [
    "email_id", "sender", "subject", "body", "received_at",
    "true_category", "true_priority", "needs_reply",
    "is_ambiguous", "alt_category", "tags",
]


def build_dataframe() -> pd.DataFrame:
    rng = random.Random(SEED)
    records = [dict(e) for e in ALL_EMAILS]  # copy so the corpus is never mutated
    rng.shuffle(records)

    current = START
    for i, rec in enumerate(records, start=1):
        current += timedelta(minutes=rng.randint(45, 540))
        rec["email_id"] = f"EM{i:03d}"
        rec["received_at"] = current.strftime("%Y-%m-%d %H:%M")
    return pd.DataFrame(records)[COLUMNS]


def main() -> None:
    df = build_dataframe()
    df.to_csv(OUTPUT_PATH, index=False, encoding=CSV_ENCODING, lineterminator="\n")
    print(f"Wrote {len(df)} emails to {OUTPUT_PATH}")
    print(df["true_category"].value_counts().to_string())


if __name__ == "__main__":
    main()
