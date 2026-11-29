"""Mutable UI state kept separate from imported email content and ground truth."""
from src.database import Database
from src.models import utc_now_iso


class EmailStateRepository:
    def __init__(self, db: Database):
        self.db = db

    def is_read(self, email_id: str) -> bool:
        with self.db.connect() as conn:
            row = conn.execute("SELECT is_read FROM email_state WHERE email_id = ?", (email_id,)).fetchone()
        return bool(row[0]) if row else False

    def set_read(self, email_id: str, read: bool = True) -> None:
        with self.db.connect() as conn:
            conn.execute(
                "INSERT INTO email_state(email_id,is_read,read_at) VALUES(?,?,?) "
                "ON CONFLICT(email_id) DO UPDATE SET is_read=excluded.is_read, read_at=excluded.read_at",
                (email_id, int(read), utc_now_iso() if read else None),
            )

    def map(self) -> dict[str, bool]:
        with self.db.connect() as conn:
            return {r["email_id"]: bool(r["is_read"]) for r in
                    conn.execute("SELECT email_id,is_read FROM email_state").fetchall()}
