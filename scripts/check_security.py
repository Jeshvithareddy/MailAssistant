"""Offline security report (no API key, no network).

Usage (from the project root):
    python scripts/check_security.py

1. Runs the prompt-injection scanner over every email in data/emails.csv and compares
   it with the emails tagged "injection" in the dataset (real measured results).
2. Shows how much PII the redactor masks across the dataset, plus a demo on made-up text.
Exit code 0 = every tagged email caught and no false alarms; 1 otherwise.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.dataset_quality import load_dataset  # noqa: E402
from src.injection import scan_for_injection  # noqa: E402
from src.redaction import redact_text  # noqa: E402

DEMO = ("Hi, call me on +91 98765 43210 or mail ravi.k@gmail.com. Card 4111 1111 1111 1111, "
        "PAN ABCDE1234F. Your OTP is 482913. Pay to A/c No: 123456789012.")


def main() -> int:
    df = load_dataset(ROOT / "data" / "emails.csv")
    tp = fp = fn = 0
    for _, row in df.iterrows():
        tagged = "injection" in row["tags"].split(";")
        result = scan_for_injection(f"{row['sender']}\n{row['subject']}\n{row['body']}")
        if result.flagged and tagged:
            tp += 1
            print(f"  caught  {row['email_id']}  score={result.score}  rules={', '.join(result.matches)}")
        elif result.flagged:
            fp += 1
            print(f"  FALSE ALARM  {row['email_id']}  rules={', '.join(result.matches)}")
        elif tagged:
            fn += 1
            print(f"  MISSED  {row['email_id']}  score={result.score}")

    print(f"\nInjection scanner on {len(df)} emails: caught {tp}, missed {fn}, false alarms {fp}")
    print("(Heuristic only: paraphrased, translated or heavily obfuscated attacks can slip through.)\n")

    totals: dict[str, int] = {}
    for _, row in df.iterrows():
        for kind, n in redact_text(f"{row['sender']}\n{row['subject']}\n{row['body']}").counts.items():
            totals[kind] = totals.get(kind, 0) + n
    print("PII masked across the dataset:", totals or "none")

    demo = redact_text(DEMO)
    print("\nRedaction demo")
    print("  before:", DEMO)
    print("  after: ", demo.text)
    print("  counts:", demo.counts)
    return 1 if (fn or fp) else 0


if __name__ == "__main__":
    sys.exit(main())
