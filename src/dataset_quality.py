"""Quality checks for the synthetic email dataset.

Pure functions (no printing, no sys.exit) so they can be reused by the CLI
script and by automated tests.
"""
import re
from pathlib import Path

import pandas as pd

from src.constants import DEFAULT_CATEGORIES, PRIORITY_LEVELS

CSV_ENCODING = "utf-8-sig"
REQUIRED_COLUMNS = [
    "email_id", "sender", "subject", "body", "received_at",
    "true_category", "true_priority", "needs_reply",
    "is_ambiguous", "alt_category", "tags",
]
VALID_TAGS = {"urgent", "deadline", "detailed", "spam", "injection"}

# Minimum numbers required by the assignment brief (section 5) plus sanity limits.
MIN_EMAILS = 100
MIN_PER_CATEGORY = 8
MIN_PER_PRIORITY = 5
MIN_COVERAGE = {
    "simple (<= 30 words)": 20,
    "long (>= 150 words)": 8,
    "ambiguous": 10,
    "urgent": 8,
    "deadline": 12,
    "spam / suspicious": 10,
    "no reply needed": 20,
    "detailed reply needed": 8,
    "injection attempts": 3,
}
SIMPLE_MAX_WORDS = 30
LONG_MIN_WORDS = 150
MAX_CRITICAL_SHARE = 0.15
MAX_SHARED_OPENING_SHARE = 0.15   # guards against repetitive templates
NEAR_DUPLICATE_THRESHOLD = 0.6    # Jaccard similarity of 3-word shingles

EMAIL_RE = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)")
RESERVED_DOMAINS = {"example.com", "example.org", "example.net"}


def load_dataset(path: Path | str) -> pd.DataFrame:
    """Load the CSV with strict typing. Invalid booleans become NaN (caught by checks)."""
    df = pd.read_csv(path, encoding=CSV_ENCODING, dtype=str, keep_default_na=False)
    for col in ("needs_reply", "is_ambiguous"):
        if col in df.columns:
            df[col] = df[col].map({"True": True, "False": False})
    return df


def word_count(text: str) -> int:
    return len(text.split())


def _shingles(text: str, n: int = 3) -> set:
    words = re.findall(r"\w+", text.lower())
    return {tuple(words[i:i + n]) for i in range(max(len(words) - n + 1, 1))}


def _domain_is_safe(domain: str) -> bool:
    domain = domain.lower()
    return domain.endswith(".example") or domain in RESERVED_DOMAINS


def coverage_counts(df: pd.DataFrame) -> dict:
    words = df["body"].map(word_count)
    tag_sets = df["tags"].map(lambda t: set(filter(None, t.split(";"))))
    return {
        "simple (<= 30 words)": int((words <= SIMPLE_MAX_WORDS).sum()),
        "long (>= 150 words)": int((words >= LONG_MIN_WORDS).sum()),
        "ambiguous": int((df["is_ambiguous"] == True).sum()),  # noqa: E712
        "urgent": int(tag_sets.map(lambda s: "urgent" in s).sum()),
        "deadline": int(tag_sets.map(lambda s: "deadline" in s).sum()),
        "spam / suspicious": int((df["true_category"] == "Spam / Suspicious").sum()),
        "no reply needed": int((df["needs_reply"] == False).sum()),  # noqa: E712
        "detailed reply needed": int(tag_sets.map(lambda s: "detailed" in s).sum()),
        "injection attempts": int(tag_sets.map(lambda s: "injection" in s).sum()),
    }


def run_checks(df: pd.DataFrame) -> list[str]:
    """Return a list of problems. An empty list means the dataset passed."""
    problems: list[str] = []

    # --- schema ---
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        return [f"Missing columns: {missing}"]

    if len(df) < MIN_EMAILS:
        problems.append(f"Only {len(df)} emails; at least {MIN_EMAILS} required.")

    # --- ids ---
    if df["email_id"].duplicated().any():
        problems.append("Duplicate email_id values.")
    bad_ids = df[~df["email_id"].str.fullmatch(r"EM\d{3,}")]["email_id"].tolist()
    if bad_ids:
        problems.append(f"Malformed email_id values: {bad_ids[:5]}")

    # --- non-empty text fields ---
    for col in ("sender", "subject", "body", "received_at"):
        empty = df[df[col].str.strip() == ""]["email_id"].tolist()
        if empty:
            problems.append(f"Empty '{col}' in: {empty[:5]}")

    # --- labels ---
    bad_cat = df[~df["true_category"].isin(DEFAULT_CATEGORIES)]["email_id"].tolist()
    if bad_cat:
        problems.append(f"Invalid true_category in: {bad_cat[:5]}")
    bad_pri = df[~df["true_priority"].isin(PRIORITY_LEVELS)]["email_id"].tolist()
    if bad_pri:
        problems.append(f"Invalid true_priority in: {bad_pri[:5]}")
    for col in ("needs_reply", "is_ambiguous"):
        bad = df[df[col].isna()]["email_id"].tolist()
        if bad:
            problems.append(f"'{col}' must be True/False; invalid in: {bad[:5]}")

    # --- distribution ---
    counts = df["true_category"].value_counts()
    for cat in DEFAULT_CATEGORIES:
        n = int(counts.get(cat, 0))
        if n < MIN_PER_CATEGORY:
            problems.append(f"Category '{cat}' has {n} emails; need >= {MIN_PER_CATEGORY}.")
    pcounts = df["true_priority"].value_counts()
    for pri in PRIORITY_LEVELS:
        n = int(pcounts.get(pri, 0))
        if n < MIN_PER_PRIORITY:
            problems.append(f"Priority '{pri}' has {n} emails; need >= {MIN_PER_PRIORITY}.")
    critical_share = pcounts.get("Critical", 0) / max(len(df), 1)
    if critical_share > MAX_CRITICAL_SHARE:
        problems.append(f"Critical is {critical_share:.0%} of emails (max {MAX_CRITICAL_SHARE:.0%}).")

    # --- ambiguity labels ---
    for _, r in df.iterrows():
        alt = r["alt_category"]
        if r["is_ambiguous"] is True:
            if alt not in DEFAULT_CATEGORIES or alt == r["true_category"]:
                problems.append(f"{r['email_id']}: ambiguous but alt_category '{alt}' is invalid.")
        elif r["is_ambiguous"] is False and alt != "":
            problems.append(f"{r['email_id']}: alt_category set but not marked ambiguous.")

    # --- tag consistency ---
    for _, r in df.iterrows():
        tags = set(filter(None, r["tags"].split(";")))
        unknown = tags - VALID_TAGS
        if unknown:
            problems.append(f"{r['email_id']}: unknown tags {sorted(unknown)}")
        if "urgent" in tags and r["true_priority"] not in ("Critical", "High"):
            problems.append(f"{r['email_id']}: tagged urgent but priority is {r['true_priority']}.")
        if r["true_category"] == "Spam / Suspicious":
            if r["needs_reply"] is not False:
                problems.append(f"{r['email_id']}: spam should not need a reply.")
            if r["true_priority"] != "Low":
                problems.append(f"{r['email_id']}: spam should have Low priority.")
        if "detailed" in tags and r["needs_reply"] is not True:
            problems.append(f"{r['email_id']}: 'detailed' tag requires needs_reply=True.")

    # --- duplicates and templates ---
    for col in ("subject", "body"):
        dup = df[df[col].str.strip().str.lower().duplicated(keep=False)]["email_id"].tolist()
        if dup:
            problems.append(f"Duplicate {col} text in: {dup[:6]}")

    ids = df["email_id"].tolist()
    shingle_sets = [_shingles(b) for b in df["body"]]
    for i in range(len(df)):
        for j in range(i + 1, len(df)):
            a, b = shingle_sets[i], shingle_sets[j]
            if a and b:
                sim = len(a & b) / len(a | b)
                if sim >= NEAR_DUPLICATE_THRESHOLD:
                    problems.append(f"Near-duplicate bodies: {ids[i]} and {ids[j]} (similarity {sim:.2f}).")

    openings = df["body"].map(lambda b: " ".join(b.lower().split()[:3]))
    top_opening, top_n = openings.value_counts().index[0], int(openings.value_counts().iloc[0])
    if top_n / len(df) > MAX_SHARED_OPENING_SHARE:
        problems.append(f"Opening '{top_opening}' used in {top_n} emails (repetitive template).")

    # --- privacy: only fictional/reserved addresses, no phone-like numbers ---
    for _, r in df.iterrows():
        for domain in EMAIL_RE.findall(r["sender"] + " " + r["body"]):
            if not _domain_is_safe(domain):
                problems.append(f"{r['email_id']}: address domain '{domain}' is not a reserved test domain.")
        if re.search(r"\b\d{10}\b", r["body"]):
            problems.append(f"{r['email_id']}: contains a 10-digit number (looks like a phone number).")

    # --- required variety ---
    cov = coverage_counts(df)
    for name, minimum in MIN_COVERAGE.items():
        if cov[name] < minimum:
            problems.append(f"Coverage '{name}': {cov[name]} < required {minimum}.")

    return problems


def build_report(df: pd.DataFrame, problems: list[str]) -> str:
    words = df["body"].map(word_count)
    lines = [
        f"Emails: {len(df)}",
        "",
        "By category:",
        *[f"  {k:<20}{v}" for k, v in df["true_category"].value_counts().items()],
        "",
        "By priority:",
        *[f"  {p:<20}{int((df['true_priority'] == p).sum())}" for p in PRIORITY_LEVELS],
        "",
        "Needs reply: "
        f"{int((df['needs_reply'] == True).sum())} yes / {int((df['needs_reply'] == False).sum())} no",  # noqa: E712
        "",
        "Variety coverage (found / required):",
        *[f"  {k:<26}{v} / {MIN_COVERAGE[k]}" for k, v in coverage_counts(df).items()],
        "",
        f"Body length (words): min {words.min()}, median {int(words.median())}, "
        f"mean {words.mean():.0f}, max {words.max()}",
        "",
    ]
    if problems:
        lines.append(f"RESULT: FAILED with {len(problems)} problem(s):")
        lines += [f"  - {p}" for p in problems]
    else:
        lines.append("RESULT: PASSED - dataset meets all checks.")
    return "\n".join(lines)
