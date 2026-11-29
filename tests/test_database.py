import sqlite3

import pytest

from src import database
from src.constants import DEFAULT_CATEGORIES
from src.database import Database
from src.exceptions import MigrationError
from src.repositories import Repositories
from tests.conftest import make_email

TABLES = {"categories", "emails", "analyses", "manual_labels", "drafts", "draft_versions",
          "decisions", "settings"}


def table_names(db):
    with db.connect() as conn:
        rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    return {r["name"] for r in rows}


def test_initialize_creates_all_tables_and_version(tmp_path):
    db = Database(tmp_path / "a.db")
    db.initialize()
    assert TABLES <= table_names(db)
    assert db.schema_version() == max(v for v, _ in database.MIGRATIONS)


def test_initialize_creates_missing_parent_directory(tmp_path):
    db = Database(tmp_path / "nested" / "dir" / "a.db")
    db.initialize()
    assert (tmp_path / "nested" / "dir" / "a.db").exists()


def test_initialize_is_idempotent_and_keeps_data(tmp_path):
    r = Repositories.open(tmp_path / "a.db")
    r.emails.add(make_email())
    r.db.initialize()
    r.db.initialize()
    assert r.emails.count() == 1
    assert len(r.categories.list_categories(active_only=False)) == len(DEFAULT_CATEGORIES)


def test_default_categories_seeded(repos):
    cats = repos.categories.list_categories()
    assert [c.name for c in cats] == DEFAULT_CATEGORIES
    assert all(c.is_default and c.is_active and c.description for c in cats)


def test_foreign_keys_enforced(repos):
    with pytest.raises(sqlite3.IntegrityError):
        with repos.db.connect() as conn:
            conn.execute("INSERT INTO manual_labels (email_id, category, labelled_at) VALUES ('NOPE','Other','x')")


def test_check_constraints_enforced(repos, email_in_db):
    with pytest.raises(sqlite3.IntegrityError):
        with repos.db.connect() as conn:
            conn.execute("UPDATE emails SET true_priority = 'Urgent!!' WHERE email_id = 'EM001'")


def test_connection_rolls_back_on_error(repos):
    with pytest.raises(RuntimeError):
        with repos.db.connect() as conn:
            conn.execute("INSERT INTO settings (key, value) VALUES ('k', '1')")
            raise RuntimeError("boom")
    with repos.db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM settings").fetchone()[0] == 0


def test_sql_injection_text_is_stored_as_plain_data(repos):
    nasty = "x'); DROP TABLE emails; --"
    repos.emails.add(make_email("EM777", subject=nasty, body=nasty))
    assert repos.emails.get("EM777").subject == nasty
    assert [e.email_id for e in repos.emails.list_emails(search=nasty)] == ["EM777"]
    assert "emails" in table_names(repos.db)


def test_migration_upgrades_existing_database_without_losing_data(tmp_path, monkeypatch):
    path = tmp_path / "up.db"
    r = Repositories.open(path)                      # a database at version 1
    r.emails.add(make_email())
    next_version = max(v for v, _ in database.MIGRATIONS) + 1
    monkeypatch.setattr(database, "MIGRATIONS",
                        database.MIGRATIONS + [(next_version, "ALTER TABLE emails ADD COLUMN flag TEXT;")])
    db = Database(path)
    db.initialize()
    assert db.schema_version() == next_version
    with db.connect() as conn:
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(emails)")}
    assert "flag" in cols
    assert Repositories.open(path).emails.count() == 1      # data survived


def test_failed_migration_is_atomic(tmp_path, monkeypatch):
    path = tmp_path / "bad.db"
    Repositories.open(path)
    current = max(v for v, _ in database.MIGRATIONS)
    monkeypatch.setattr(database, "MIGRATIONS", database.MIGRATIONS + [
        (current + 1, "CREATE TABLE half_done (a TEXT);\nTHIS IS NOT VALID SQL;")])
    db = Database(path)
    with pytest.raises(MigrationError):
        db.initialize()
    assert db.schema_version() == current
    assert "half_done" not in table_names(db)     # the first statement was rolled back too


def test_migration_versions_are_sequential_and_unique():
    versions = [v for v, _ in database.MIGRATIONS]
    assert versions == list(range(1, len(versions) + 1))
