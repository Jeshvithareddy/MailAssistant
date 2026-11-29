"""Email storage (including ground-truth labels for the synthetic dataset)."""
from src.database import Database
from src.exceptions import NotFoundError
from src.models import Email, Priority, utc_now_iso


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _row_to_email(row) -> Email:
    return Email(
        email_id=row["email_id"],
        sender=row["sender"],
        subject=row["subject"],
        body=row["body"],
        received_at=row["received_at"],
        true_category=row["true_category"],
        true_priority=Priority(row["true_priority"]) if row["true_priority"] else None,
        true_needs_reply=None if row["true_needs_reply"] is None else bool(row["true_needs_reply"]),
        true_is_ambiguous=bool(row["true_is_ambiguous"]),
        true_alt_category=row["true_alt_category"] or None,
        tags=[t for t in row["tags"].split(";") if t],
    )


def _email_params(e: Email) -> tuple:
    return (
        e.email_id, e.sender, e.subject, e.body, e.received_at,
        e.true_category, e.true_priority.value if e.true_priority else None,
        None if e.true_needs_reply is None else int(e.true_needs_reply),
        int(e.true_is_ambiguous), e.true_alt_category, ";".join(e.tags), utc_now_iso(),
    )


_INSERT = (
    "INSERT OR IGNORE INTO emails (email_id, sender, subject, body, received_at, true_category, "
    "true_priority, true_needs_reply, true_is_ambiguous, true_alt_category, tags, imported_at) "
    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)"
)


class EmailRepository:
    def __init__(self, db: Database):
        self.db = db

    def add(self, email: Email) -> bool:
        """Insert one email. Returns False if the ID already exists (nothing changes)."""
        return self.add_many([email]) == 1

    def add_many(self, emails: list[Email]) -> int:
        """Insert many emails in one transaction. Returns how many were new."""
        inserted = 0
        with self.db.connect() as conn:
            for e in emails:
                inserted += conn.execute(_INSERT, _email_params(e)).rowcount
        return inserted

    def get(self, email_id: str) -> Email:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM emails WHERE email_id = ?", (email_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"Email '{email_id}' not found")
        return _row_to_email(row)

    def exists(self, email_id: str) -> bool:
        with self.db.connect() as conn:
            return conn.execute("SELECT 1 FROM emails WHERE email_id = ?", (email_id,)).fetchone() is not None

    def count(self) -> int:
        with self.db.connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM emails").fetchone()[0]

    def list_emails(self, search: str | None = None, limit: int | None = None, offset: int = 0) -> list[Email]:
        """List emails oldest-first; `search` matches subject, sender or body (case-insensitive)."""
        sql, params = "SELECT * FROM emails", []
        if search and search.strip():
            like = f"%{_escape_like(search.strip())}%"
            sql += (" WHERE subject LIKE ? ESCAPE '\\' OR sender LIKE ? ESCAPE '\\'"
                    " OR body LIKE ? ESCAPE '\\'")
            params += [like, like, like]
        sql += " ORDER BY received_at, email_id"
        if limit is not None:
            sql += " LIMIT ? OFFSET ?"
            params += [int(limit), int(offset)]
        with self.db.connect() as conn:
            return [_row_to_email(r) for r in conn.execute(sql, params).fetchall()]

    def delete(self, email_id: str) -> None:
        """Delete an email and (by cascade) its analyses, label and drafts."""
        with self.db.connect() as conn:
            if conn.execute("DELETE FROM emails WHERE email_id = ?", (email_id,)).rowcount == 0:
                raise NotFoundError(f"Email '{email_id}' not found")
