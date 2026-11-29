"""Application services used by the Streamlit pages. No Streamlit imports live here."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import pandas as pd

from src import config
from src.analyzer import EmailAnalyzer
from src.drafter import DraftAssistant
from src.evaluation import compute_metrics, evaluate_stored
from src.importer import import_csv
from src.llm.factory import get_provider, provider_status
from src.models import AppSettings, Priority
from src.repositories import Repositories
from src.prompts import PROMPT_VERSION


@dataclass
class AppServices:
    repos: Repositories

    @classmethod
    def open(cls, db_path=None) -> "AppServices":
        return cls(Repositories.open(db_path))

    def settings(self) -> AppSettings:
        return self.repos.settings.load()

    def save_settings(self, settings: AppSettings) -> AppSettings:
        return self.repos.settings.save(settings)

    def provider(self, settings: AppSettings | None = None):
        settings = settings or self.settings()
        name = settings.provider_name
        if name == "mock":
            return get_provider("mock", redact_pii=False)
        model = settings.gemini_model if name == "gemini" else settings.claude_model
        return get_provider(name, model=model, redact_pii=settings.redact_pii)

    def analyzer(self, settings: AppSettings | None = None) -> EmailAnalyzer:
        settings = settings or self.settings()
        return EmailAnalyzer(self.repos, self.provider(settings), settings=settings)

    def drafter(self, settings: AppSettings | None = None) -> DraftAssistant:
        settings = settings or self.settings()
        return DraftAssistant(self.repos, self.provider(settings), settings=settings)

    def ensure_demo_data(self) -> int:
        if self.repos.emails.count():
            return 0
        return import_csv(self.repos.emails, config.DATA_DIR / "emails.csv")

    def email_rows(self, search: str = "", category: str = "All", priority: str = "All",
                   status: str = "All", provider=None) -> pd.DataFrame:
        emails = self.repos.emails.list_emails(search=search or None)
        latest = {a.email_id: a for a in self.repos.analyses.list_latest(provider)}
        read_map = self.repos.email_state.map()
        labels = {x.email_id: x for x in self.repos.labels.list_labels()}
        rows = []
        for email in emails:
            analysis = latest.get(email.email_id)
            label = labels.get(email.email_id)
            read = read_map.get(email.email_id, False)
            derived = ("Needs review" if analysis and analysis.needs_review else
                       "Analysed" if analysis else "Not analysed")
            if self.repos.drafts.list_drafts(email_id=email.email_id):
                derived = "Has draft"
            if category != "All" and (analysis.category if analysis else (label.category if label else "")) != category:
                continue
            if priority != "All" and (analysis.priority.value if analysis else (label.priority.value if label and label.priority else "")) != priority:
                continue
            if status == "Unread" and read: continue
            if status == "Read" and not read: continue
            if status != "All" and status not in ("Unread", "Read") and derived != status: continue
            rows.append({"email_id": email.email_id, "sender": email.sender, "subject": email.subject,
                         "received_at": email.received_at, "category": analysis.category if analysis else (label.category if label else "Unclassified"),
                         "priority": analysis.priority.value if analysis else (label.priority.value if label and label.priority else "—"),
                         "status": derived, "read": read, "provider": analysis.provider.value if analysis else "—"})
        return pd.DataFrame(rows)

    def dashboard(self, provider=None) -> dict:
        emails = self.repos.emails.list_emails()
        latest = self.repos.analyses.list_latest(provider)
        drafts = self.repos.drafts.stats()
        read = self.repos.email_state.map()
        cats = Counter(a.category for a in latest)
        priorities = Counter(a.priority.value for a in latest)
        return {"total": len(emails), "unread": sum(not read.get(e.email_id, False) for e in emails),
                "analysed": len(latest), "pending_drafts": drafts["pending"], "draft_stats": drafts,
                "categories": dict(cats), "priorities": dict(priorities),
                "recent": sorted(emails, key=lambda e: e.received_at, reverse=True)[:8]}

    def analysis_for(self, email_id: str, provider=None):
        return self.repos.analyses.get_latest(email_id, provider)

    def mark_read(self, email_id: str, read=True):
        self.repos.email_state.set_read(email_id, read)

    def label(self, email_id: str, category: str, priority: str | None):
        return self.repos.labels.upsert(email_id, category, Priority(priority) if priority else None)

    def analysis_runs(self) -> list[tuple[str, str, str]]:
        """Distinct, exact analysis runs so provider metrics are never blended."""
        with self.repos.db.connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT provider, model, prompt_version FROM analyses "
                "ORDER BY provider, model, prompt_version"
            ).fetchall()
        return [(r["provider"], r["model"], r["prompt_version"]) for r in rows]

    def analytics(self, provider: str, model: str, prompt_version: str):
        frame = evaluate_stored(self.repos, provider, model, prompt_version)
        return frame, compute_metrics(frame)

    def export_frame(self, frame: pd.DataFrame) -> bytes:
        safe = frame.copy()
        for col in safe.columns:
            safe[col] = safe[col].map(_spreadsheet_safe)
        return safe.to_csv(index=False).encode("utf-8-sig")

    def export_draft_history(self) -> bytes:
        frame = pd.DataFrame(self.repos.drafts.history())
        return self.export_frame(frame)

    def provider_status(self):
        return provider_status()


def _spreadsheet_safe(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return value
    text = str(value)
    stripped = text.lstrip()
    if stripped.startswith(("=", "+", "-", "@")):
        return "'" + text
    return text
