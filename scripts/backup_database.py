"""Stage 10: create a consistent, validated SQLite backup."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import config  # noqa: E402
from src.maintenance import backup_database  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=None, help="database path (default: configured application DB)")
    parser.add_argument("--out", default=None, help="backup path (default: timestamped next to source)")
    args = parser.parse_args(argv)
    config.load_env()
    source = Path(args.source) if args.source else config.DB_PATH
    try:
        output = backup_database(source, args.out)
    except Exception as exc:
        print(f"BACKUP FAILED: {type(exc).__name__}: {exc}")
        return 1
    print(f"BACKUP OK: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
