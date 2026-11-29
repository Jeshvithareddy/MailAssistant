"""User settings stored in the database. API keys are never stored here."""
import json

from src.database import Database
from src.models import AppSettings


class SettingsRepository:
    def __init__(self, db: Database):
        self.db = db

    def load(self) -> AppSettings:
        """Stored values override defaults; anything not stored uses the default."""
        with self.db.connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
        stored = {r["key"]: json.loads(r["value"]) for r in rows}
        known = {k: v for k, v in stored.items() if k in AppSettings.model_fields}
        return AppSettings(**known)

    def save(self, settings: AppSettings) -> AppSettings:
        data = settings.model_dump(mode="json")
        with self.db.connect() as conn:
            for key, value in data.items():
                conn.execute(
                    "INSERT INTO settings (key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, json.dumps(value)),
                )
        return self.load()

    def reset(self) -> AppSettings:
        with self.db.connect() as conn:
            conn.execute("DELETE FROM settings")
        return self.load()
