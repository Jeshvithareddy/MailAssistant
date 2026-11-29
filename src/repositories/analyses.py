"""Stored AI analyses. Every run is kept, so providers can be compared.

Duplicate protection: `save_once` atomically skips the insert when an analysis for the same
(email, provider, model, prompt_version) already exists. `save` always inserts (used for forced re-runs).
"""
import json

from src.database import Database
from src.exceptions import NotFoundError
from src.models import Analysis, LLMAnalysis, Priority, Provider, Sentiment, utc_now_iso

_COLUMNS = ("email_id, category, priority, urgency_score, sentiment, summary, important_dates, "
            "required_action, needs_reply, confidence, reason, needs_review, injection_flag, "
            "injection_matches, provider, model, created_at, intent, urgency_reason, "
            "review_reasons, prompt_version")
_INSERT = f"INSERT INTO analyses ({_COLUMNS}) VALUES ({', '.join('?' * 21)})"


def _row_to_analysis(row) -> Analysis:
    return Analysis(
        id=row["id"], email_id=row["email_id"], category=row["category"],
        priority=Priority(row["priority"]), urgency_score=row["urgency_score"],
        sentiment=Sentiment(row["sentiment"]), summary=row["summary"],
        important_dates=json.loads(row["important_dates"]), required_action=row["required_action"],
        needs_reply=bool(row["needs_reply"]), confidence=row["confidence"], reason=row["reason"],
        needs_review=bool(row["needs_review"]), injection_flag=bool(row["injection_flag"]),
        injection_matches=json.loads(row["injection_matches"]),
        provider=Provider(row["provider"]), model=row["model"], created_at=row["created_at"],
        intent=row["intent"], urgency_reason=row["urgency_reason"],
        review_reasons=json.loads(row["review_reasons"]), prompt_version=row["prompt_version"],
    )


def _values(email_id, result, priority, provider, model, needs_review, injection_flag,
            injection_matches, review_reasons, prompt_version) -> tuple:
    return (email_id, result.category, Priority(priority).value, result.urgency_score,
            result.sentiment.value, result.summary, json.dumps(result.important_dates),
            result.required_action, int(result.needs_reply), result.confidence, result.reason,
            int(needs_review), int(injection_flag), json.dumps(injection_matches or []),
            Provider(provider).value, model, utc_now_iso(), result.intent, result.urgency_reason,
            json.dumps(review_reasons or []), prompt_version)


class AnalysisRepository:
    def __init__(self, db: Database):
        self.db = db

    def save(self, email_id: str, result: LLMAnalysis, priority: Priority, provider: Provider,
             model: str = "", needs_review: bool = False, injection_flag: bool = False,
             injection_matches: list[str] | None = None, review_reasons: list[str] | None = None,
             prompt_version: str = "") -> Analysis:
        """Always insert a new analysis record (history is kept)."""
        with self.db.connect() as conn:
            cur = conn.execute(_INSERT, _values(email_id, result, priority, provider, model, needs_review,
                                                injection_flag, injection_matches, review_reasons, prompt_version))
            new_id = cur.lastrowid
        return self.get(new_id)

    def save_once(self, email_id: str, result: LLMAnalysis, priority: Priority, provider: Provider,
                  model: str = "", needs_review: bool = False, injection_flag: bool = False,
                  injection_matches: list[str] | None = None, review_reasons: list[str] | None = None,
                  prompt_version: str = "") -> tuple[Analysis, bool]:
        """Insert unless an analysis for (email, provider, model, prompt_version) already exists.

        Returns (analysis, created). The check and the insert happen inside one write
        transaction (BEGIN IMMEDIATE), so two simultaneous callers cannot both insert.
        """
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM analyses WHERE email_id = ? AND provider = ? AND model = ? AND prompt_version = ? "
                "ORDER BY id DESC LIMIT 1",
                (email_id, Provider(provider).value, model, prompt_version)).fetchone()
            if row is not None:
                return _row_to_analysis(row), False
            cur = conn.execute(_INSERT, _values(email_id, result, priority, provider, model, needs_review,
                                                injection_flag, injection_matches, review_reasons, prompt_version))
            row = conn.execute("SELECT * FROM analyses WHERE id = ?", (cur.lastrowid,)).fetchone()
            return _row_to_analysis(row), True

    def find(self, email_id: str, provider: Provider, model: str, prompt_version: str) -> Analysis | None:
        """The latest analysis for exactly this (email, provider, model, prompt_version), if any."""
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM analyses WHERE email_id = ? AND provider = ? AND model = ? AND prompt_version = ? "
                "ORDER BY id DESC LIMIT 1",
                (email_id, Provider(provider).value, model, prompt_version)).fetchone()
        return _row_to_analysis(row) if row else None

    def get(self, analysis_id: int) -> Analysis:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM analyses WHERE id = ?", (analysis_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"Analysis {analysis_id} not found")
        return _row_to_analysis(row)

    def get_latest(self, email_id: str, provider: Provider | None = None) -> Analysis | None:
        sql, params = "SELECT * FROM analyses WHERE email_id = ?", [email_id]
        if provider is not None:
            sql += " AND provider = ?"
            params.append(Provider(provider).value)
        sql += " ORDER BY id DESC LIMIT 1"
        with self.db.connect() as conn:
            row = conn.execute(sql, params).fetchone()
        return _row_to_analysis(row) if row else None

    def list_for_email(self, email_id: str) -> list[Analysis]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT * FROM analyses WHERE email_id = ? ORDER BY id", (email_id,)).fetchall()
        return [_row_to_analysis(r) for r in rows]

    def list_latest(self, provider: Provider | None = None) -> list[Analysis]:
        """The most recent analysis of every email (optionally for one provider)."""
        inner, params = "SELECT MAX(id) FROM analyses", []
        if provider is not None:
            inner += " WHERE provider = ?"
            params.append(Provider(provider).value)
        inner += " GROUP BY email_id"
        with self.db.connect() as conn:
            rows = conn.execute(f"SELECT * FROM analyses WHERE id IN ({inner}) ORDER BY email_id", params).fetchall()
        return [_row_to_analysis(r) for r in rows]

    def count(self, provider: Provider | None = None) -> int:
        sql, params = "SELECT COUNT(*) FROM analyses", []
        if provider is not None:
            sql += " WHERE provider = ?"
            params.append(Provider(provider).value)
        with self.db.connect() as conn:
            return conn.execute(sql, params).fetchone()[0]
