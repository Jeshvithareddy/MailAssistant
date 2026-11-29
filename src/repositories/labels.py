"""Manual (human) labels, used to compare human and AI classifications."""
from src.database import Database
from src.exceptions import NotFoundError
from src.models import ManualLabel, Priority, utc_now_iso


def _row(row) -> ManualLabel:
    return ManualLabel(email_id=row["email_id"], category=row["category"],
                       priority=Priority(row["priority"]) if row["priority"] else None,
                       labelled_at=row["labelled_at"])


class LabelRepository:
    def __init__(self, db: Database):
        self.db = db

    def upsert(self, email_id: str, category: str, priority: Priority | None = None) -> ManualLabel:
        """Create or replace the human label for an email (one label per email)."""
        label = ManualLabel(email_id=email_id, category=category, priority=priority)
        with self.db.connect() as conn:
            conn.execute(
                "INSERT INTO manual_labels (email_id, category, priority, labelled_at) VALUES (?,?,?,?) "
                "ON CONFLICT(email_id) DO UPDATE SET category=excluded.category, "
                "priority=excluded.priority, labelled_at=excluded.labelled_at",
                (label.email_id, label.category, label.priority.value if label.priority else None, utc_now_iso()),
            )
        return self.get(email_id)

    def get(self, email_id: str) -> ManualLabel | None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM manual_labels WHERE email_id = ?", (email_id,)).fetchone()
        return _row(row) if row else None

    def list_labels(self) -> list[ManualLabel]:
        with self.db.connect() as conn:
            return [_row(r) for r in conn.execute("SELECT * FROM manual_labels ORDER BY email_id").fetchall()]

    def delete(self, email_id: str) -> None:
        with self.db.connect() as conn:
            if conn.execute("DELETE FROM manual_labels WHERE email_id = ?", (email_id,)).rowcount == 0:
                raise NotFoundError(f"No manual label for '{email_id}'")

    def count(self) -> int:
        with self.db.connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM manual_labels").fetchone()[0]
