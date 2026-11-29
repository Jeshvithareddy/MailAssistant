"""Stage 10: restore a validated backup; existing target is backed up first."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import config  # noqa: E402
from src.maintenance import restore_database  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", help="validated backup database path")
    parser.add_argument("--target", default=None, help="target database (default: configured application DB)")
    parser.add_argument("--yes", action="store_true", help="confirm replacing the target database")
    args = parser.parse_args(argv)
    if not args.yes:
        print("Refusing to replace a database without --yes. The current target is preserved by a safety backup.")
        return 2
    config.load_env()
    target = Path(args.target) if args.target else config.DB_PATH
    try:
        result = restore_database(args.backup, target)
    except Exception as exc:
        print(f"RESTORE FAILED: {type(exc).__name__}: {exc}")
        return 1
    print("RESTORE OK")
    print(f"  target: {result['target']}")
    print(f"  validation: {result['validation']}")
    print(f"  previous target backup: {result['previous_database_backup'] or 'not applicable'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
