"""Initialize a local demo database with the synthetic dataset for the Streamlit UI."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.ui.services import AppServices  # noqa: E402
from src import config  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default="data/ui_demo.db", help="SQLite path (default: isolated demo database)")
    args = parser.parse_args()
    services = AppServices.open(Path(args.database))
    count = services.ensure_demo_data()
    print(f"Database: {Path(args.database).resolve()}")
    print(f"New synthetic emails imported: {count}")
    print(f"Total emails: {services.repos.emails.count()}")
    print("Provider default: mock (rule-based, not AI). No external API calls were made.")


if __name__ == "__main__":
    main()
