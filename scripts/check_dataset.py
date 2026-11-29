"""Dataset quality report.

Usage (from the project root):
    python scripts/check_dataset.py [path/to/emails.csv]

Exit code 0 = passed, 1 = problems found.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.dataset_quality import build_report, load_dataset, run_checks  # noqa: E402


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "emails.csv"
    if not path.exists():
        print(f"Dataset not found: {path}\nRun: python data/generate_dataset.py")
        return 1
    df = load_dataset(path)
    problems = run_checks(df)
    print(build_report(df, problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
