import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from src.database import Database
from src.maintenance import backup_database, restore_database


def _make_db(path: Path, marker: str):
    db = Database(path)
    db.initialize()
    with db.connect() as conn:
        conn.execute("INSERT INTO settings(key, value) VALUES (?, ?)", ("marker", marker))
    return db


def _marker(path: Path):
    with closing(sqlite3.connect(path)) as conn:
        row = conn.execute("SELECT value FROM settings WHERE key='marker'").fetchone()
    return row[0]


def test_backup_creates_valid_copy(tmp_path):
    source = tmp_path / "source.db"
    _make_db(source, "source")
    backup = backup_database(source)
    assert backup.exists()
    assert _marker(backup) == "source"


def test_backup_rejects_same_path_and_existing_destination(tmp_path):
    source = tmp_path / "source.db"
    _make_db(source, "source")
    with pytest.raises(ValueError):
        backup_database(source, source)
    destination = tmp_path / "copy.db"
    backup_database(source, destination)
    with pytest.raises(FileExistsError):
        backup_database(source, destination)


def test_restore_preserves_existing_target_backup(tmp_path):
    source = tmp_path / "backup.db"
    target = tmp_path / "live.db"
    _make_db(source, "restored")
    _make_db(target, "old")
    result = restore_database(source, target)
    assert _marker(target) == "restored"
    assert result["previous_database_backup"]
    assert _marker(Path(result["previous_database_backup"])) == "old"


def test_restore_rejects_invalid_source_without_touching_target(tmp_path):
    source = tmp_path / "bad.db"
    source.write_text("not a database", encoding="utf-8")
    target = tmp_path / "live.db"
    _make_db(target, "safe")
    with pytest.raises(ValueError):
        restore_database(source, target)
    assert _marker(target) == "safe"
