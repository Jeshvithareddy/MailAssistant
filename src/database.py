"""SQLite connection, schema and migrations.

Design notes
------------
* One short-lived connection per operation (`Database.connect()`): safe with
  Streamlit's multiple threads and no connection is left open.
* Foreign keys are switched on for every connection.
* The schema version is stored in SQLite's built-in `PRAGMA user_version`.
  To change the schema later, append a new (version, sql) entry to MIGRATIONS;
  existing databases are upgraded in order and atomically on startup.
* All values reach SQL through `?` parameters (never string formatting), so
  email text can never alter a query.
"""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from src import config
from src.constants import DEFAULT_CATEGORIES, DEFAULT_CATEGORY_DESCRIPTIONS
from src.exceptions import MigrationError
from src.models import utc_now_iso

SCHEMA_V1 = """
CREATE TABLE categories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    description TEXT NOT NULL DEFAULT '',
    is_default  INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1)),
    is_active   INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at  TEXT NOT NULL
);

CREATE TABLE emails (
    email_id          TEXT PRIMARY KEY,
    sender            TEXT NOT NULL,
    subject           TEXT NOT NULL,
    body              TEXT NOT NULL,
    received_at       TEXT NOT NULL,
    true_category     TEXT,
    true_priority     TEXT CHECK (true_priority IS NULL
                                  OR true_priority IN ('Critical','High','Medium','Low')),
    true_needs_reply  INTEGER CHECK (true_needs_reply IS NULL OR true_needs_reply IN (0, 1)),
    true_is_ambiguous INTEGER NOT NULL DEFAULT 0 CHECK (true_is_ambiguous IN (0, 1)),
    true_alt_category TEXT,
    tags              TEXT NOT NULL DEFAULT '',
    imported_at       TEXT NOT NULL
);

CREATE TABLE analyses (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    email_id          TEXT NOT NULL REFERENCES emails(email_id) ON DELETE CASCADE,
    category          TEXT NOT NULL,
    priority          TEXT NOT NULL CHECK (priority IN ('Critical','High','Medium','Low')),
    urgency_score     INTEGER NOT NULL CHECK (urgency_score BETWEEN 0 AND 100),
    sentiment         TEXT NOT NULL,
    summary           TEXT NOT NULL,
    important_dates   TEXT NOT NULL DEFAULT '[]',
    required_action   TEXT NOT NULL DEFAULT 'None',
    needs_reply       INTEGER NOT NULL CHECK (needs_reply IN (0, 1)),
    confidence        REAL NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    reason            TEXT NOT NULL,
    needs_review      INTEGER NOT NULL DEFAULT 0 CHECK (needs_review IN (0, 1)),
    injection_flag    INTEGER NOT NULL DEFAULT 0 CHECK (injection_flag IN (0, 1)),
    injection_matches TEXT NOT NULL DEFAULT '[]',
    provider          TEXT NOT NULL CHECK (provider IN ('mock','gemini','claude')),
    model             TEXT NOT NULL DEFAULT '',
    created_at        TEXT NOT NULL
);
CREATE INDEX idx_analyses_email ON analyses (email_id, provider, id);

CREATE TABLE manual_labels (
    email_id    TEXT PRIMARY KEY REFERENCES emails(email_id) ON DELETE CASCADE,
    category    TEXT NOT NULL,
    priority    TEXT CHECK (priority IS NULL OR priority IN ('Critical','High','Medium','Low')),
    labelled_at TEXT NOT NULL
);

CREATE TABLE drafts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    email_id    TEXT NOT NULL REFERENCES emails(email_id) ON DELETE CASCADE,
    analysis_id INTEGER REFERENCES analyses(id) ON DELETE SET NULL,
    status      TEXT NOT NULL DEFAULT 'ai_suggested'
                CHECK (status IN ('ai_suggested','human_edited','approved','rejected')),
    tone        TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX idx_drafts_email ON drafts (email_id);
CREATE INDEX idx_drafts_status ON drafts (status);

CREATE TABLE draft_versions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id    INTEGER NOT NULL REFERENCES drafts(id) ON DELETE CASCADE,
    version_no  INTEGER NOT NULL,
    content     TEXT NOT NULL,
    author      TEXT NOT NULL CHECK (author IN ('ai','human')),
    tone        TEXT NOT NULL,
    instruction TEXT NOT NULL DEFAULT '',
    provider    TEXT,
    model       TEXT,
    created_at  TEXT NOT NULL,
    UNIQUE (draft_id, version_no)
);

CREATE TABLE decisions (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id   INTEGER NOT NULL UNIQUE REFERENCES drafts(id) ON DELETE CASCADE,
    decision   TEXT NOT NULL CHECK (decision IN ('approved','rejected')),
    version_id INTEGER NOT NULL REFERENCES draft_versions(id),
    reason     TEXT NOT NULL DEFAULT '',
    decided_at TEXT NOT NULL
);

CREATE TABLE settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

# Version 2 (Stage 5): intent, urgency explanation, review reasons, prompt version.
# ALTER TABLE ... ADD COLUMN with a DEFAULT keeps all existing rows valid.
SCHEMA_V2 = """
ALTER TABLE analyses ADD COLUMN intent TEXT NOT NULL DEFAULT '';
ALTER TABLE analyses ADD COLUMN urgency_reason TEXT NOT NULL DEFAULT '';
ALTER TABLE analyses ADD COLUMN review_reasons TEXT NOT NULL DEFAULT '[]';
ALTER TABLE analyses ADD COLUMN prompt_version TEXT NOT NULL DEFAULT '';
CREATE INDEX idx_analyses_dedupe ON analyses (email_id, provider, model, prompt_version);
"""

# Version 3 (Stage 6): draft version metadata, and approvals that can be revoked.
# decisions had UNIQUE(draft_id); a revoked approval must stay as an audit record, so the table is rebuilt
# and uniqueness now applies only to ACTIVE (not revoked) decisions.
SCHEMA_V3 = """
ALTER TABLE draft_versions ADD COLUMN operation TEXT NOT NULL DEFAULT '';
ALTER TABLE draft_versions ADD COLUMN parent_version_no INTEGER;
ALTER TABLE draft_versions ADD COLUMN prompt_version TEXT NOT NULL DEFAULT '';
ALTER TABLE draft_versions ADD COLUMN flags TEXT NOT NULL DEFAULT '[]';

CREATE TABLE decisions_new (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id       INTEGER NOT NULL REFERENCES drafts(id) ON DELETE CASCADE,
    decision       TEXT NOT NULL CHECK (decision IN ('approved','rejected')),
    version_id     INTEGER NOT NULL REFERENCES draft_versions(id),
    reason         TEXT NOT NULL DEFAULT '',
    decided_at     TEXT NOT NULL,
    content_sha256 TEXT NOT NULL DEFAULT '',
    revoked_at     TEXT,
    revoked_reason TEXT NOT NULL DEFAULT ''
);
INSERT INTO decisions_new (id, draft_id, decision, version_id, reason, decided_at)
    SELECT id, draft_id, decision, version_id, reason, decided_at FROM decisions;
DROP TABLE decisions;
ALTER TABLE decisions_new RENAME TO decisions;
CREATE UNIQUE INDEX idx_decisions_active ON decisions (draft_id) WHERE revoked_at IS NULL;
"""

# Ordered list of (version, SQL). To change the schema, APPEND a new entry; never edit old ones.
# Version 4 (Stage 7): UI read/unread state is kept separate from immutable imported email data.
SCHEMA_V4 = """
CREATE TABLE email_state (
    email_id TEXT PRIMARY KEY REFERENCES emails(email_id) ON DELETE CASCADE,
    is_read INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
    read_at TEXT
);
CREATE INDEX idx_email_state_read ON email_state (is_read);
"""

MIGRATIONS: list[tuple[int, str]] = [
    (1, SCHEMA_V1),
    (2, SCHEMA_V2),
    (3, SCHEMA_V3),
    (4, SCHEMA_V4),
]


class Database:
    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path is not None else config.DB_PATH

    @contextmanager
    def connect(self):
        """Yield a connection; commit on success, roll back on any error."""
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ---- schema management ----

    def schema_version(self) -> int:
        with self.connect() as conn:
            return conn.execute("PRAGMA user_version").fetchone()[0]

    def initialize(self) -> None:
        """Create the database if needed, apply pending migrations, seed defaults.

        Safe to call on every start-up (idempotent).
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._migrate()
        self._seed_default_categories()

    def _migrate(self) -> None:
        for version, sql in sorted(MIGRATIONS):
            with self.connect() as conn:
                current = conn.execute("PRAGMA user_version").fetchone()[0]
                if version <= current:
                    continue
                script = f"BEGIN;\n{sql}\nPRAGMA user_version = {int(version)};\nCOMMIT;"
                try:
                    conn.executescript(script)
                except sqlite3.Error as exc:
                    conn.rollback()
                    raise MigrationError(f"Migration to version {version} failed: {exc}") from exc

    def _seed_default_categories(self) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            for name in DEFAULT_CATEGORIES:
                conn.execute(
                    "INSERT OR IGNORE INTO categories (name, description, is_default, is_active, created_at) "
                    "VALUES (?, ?, 1, 1, ?)",
                    (name, DEFAULT_CATEGORY_DESCRIPTIONS.get(name, ""), now),
                )
