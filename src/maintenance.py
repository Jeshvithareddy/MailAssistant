"""Safe SQLite backup and restore helpers for Stage 10.

Backups use SQLite's online backup API, so WAL databases are copied consistently.
Restore validates the source before replacing the target and keeps a backup of the
current target by default. API keys and .env files are never touched.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from src.database import MIGRATIONS

LATEST_SCHEMA_VERSION = max(version for version, _ in MIGRATIONS)


def _integrity(path: Path) -> tuple[bool, str]:
    if not path.is_file():
        return False, "Database file does not exist"
    try:
        with closing(sqlite3.connect(f"file:{path.resolve().as_posix()}?mode=ro", uri=True)) as conn:
            result = conn.execute("PRAGMA integrity_check").fetchone()[0]
            version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        if result != "ok":
            return False, str(result)
        if version < 1 or version > LATEST_SCHEMA_VERSION:
            return False, f"Unsupported schema version {version}; supported range is 1..{LATEST_SCHEMA_VERSION}"
        return True, f"ok (schema v{version})"
    except sqlite3.Error as exc:
        return False, f"SQLite validation failed: {exc}"


def backup_database(source: str | Path, destination: str | Path | None = None) -> Path:
    """Create a consistent SQLite backup and validate it before returning its path."""
    source_path = Path(source).expanduser().resolve()
    if not source_path.is_file():
        raise FileNotFoundError(f"Source database not found: {source_path}")
    if destination is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        destination_path = source_path.with_name(f"{source_path.stem}.backup-{stamp}{source_path.suffix or '.db'}")
    else:
        destination_path = Path(destination).expanduser().resolve()
    if source_path == destination_path:
        raise ValueError("Backup destination must differ from source database")
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    if destination_path.exists():
        raise FileExistsError(f"Backup destination already exists: {destination_path}")

    try:
        with closing(sqlite3.connect(source_path)) as src, closing(sqlite3.connect(destination_path)) as dst:
            src.backup(dst)
        valid, detail = _integrity(destination_path)
        if not valid:
            destination_path.unlink(missing_ok=True)
            raise RuntimeError(f"Created backup failed validation: {detail}")
        return destination_path
    except Exception:
        destination_path.unlink(missing_ok=True)
        raise


def restore_database(source: str | Path, target: str | Path, *, backup_existing: bool = True) -> dict:
    """Restore a validated backup atomically; preserve the current target by default."""
    source_path = Path(source).expanduser().resolve()
    target_path = Path(target).expanduser().resolve()
    if source_path == target_path:
        raise ValueError("Restore source and target must differ")
    valid, detail = _integrity(source_path)
    if not valid:
        raise ValueError(f"Restore source is not a valid supported database: {detail}")

    target_path.parent.mkdir(parents=True, exist_ok=True)
    safety_backup = None
    if target_path.exists() and backup_existing:
        safety_backup = backup_database(target_path)

    temp_path = target_path.with_name(target_path.name + ".restore-tmp")
    temp_path.unlink(missing_ok=True)
    try:
        with closing(sqlite3.connect(source_path)) as src, closing(sqlite3.connect(temp_path)) as dst:
            src.backup(dst)
        valid, detail = _integrity(temp_path)
        if not valid:
            raise RuntimeError(f"Restored temporary database failed validation: {detail}")
        temp_path.replace(target_path)
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise
    return {"restored_from": str(source_path), "target": str(target_path),
            "previous_database_backup": str(safety_backup) if safety_backup else None,
            "validation": detail}
