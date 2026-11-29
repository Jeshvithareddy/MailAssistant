"""Repository layer: the only place SQL lives. UI and services use these classes."""
from dataclasses import dataclass
from pathlib import Path

from src.database import Database
from src.repositories.analyses import AnalysisRepository
from src.repositories.categories import CategoryRepository
from src.repositories.drafts import DraftRepository
from src.repositories.emails import EmailRepository
from src.repositories.email_state import EmailStateRepository
from src.repositories.labels import LabelRepository
from src.repositories.settings import SettingsRepository


@dataclass
class Repositories:
    db: Database
    emails: EmailRepository
    categories: CategoryRepository
    analyses: AnalysisRepository
    labels: LabelRepository
    drafts: DraftRepository
    settings: SettingsRepository
    email_state: EmailStateRepository

    @classmethod
    def open(cls, path: Path | str | None = None) -> "Repositories":
        """Create/upgrade the database (idempotent) and return all repositories."""
        db = Database(path)
        db.initialize()
        return cls(db, EmailRepository(db), CategoryRepository(db), AnalysisRepository(db),
                   LabelRepository(db), DraftRepository(db), SettingsRepository(db), EmailStateRepository(db))
