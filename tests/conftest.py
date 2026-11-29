"""Shared fixtures. Every test gets its own empty temporary database."""
import pytest

from src.models import Email, LLMAnalysis, Priority
from src.repositories import Repositories


@pytest.fixture
def repos(tmp_path):
    return Repositories.open(tmp_path / "test.db")


def make_email(email_id="EM001", **overrides) -> Email:
    data = dict(
        email_id=email_id, sender="Prof. Nair <nair@riverton-tech.example>",
        subject="Assignment 3 reminder", body="Assignment 3 is due on 3 December.",
        received_at="2026-11-02 09:00",
    )
    data.update(overrides)
    return Email(**data)


def make_llm_result(**overrides) -> LLMAnalysis:
    data = dict(
        category="Academic", urgency_score=70, sentiment="Neutral",
        summary="Reminder that an assignment is due.", important_dates=["3 December"],
        required_action="Submit the assignment", needs_reply=False, confidence=0.9,
        reason="Sender is a professor and the topic is coursework.",
    )
    data.update(overrides)
    return LLMAnalysis(**data)


@pytest.fixture
def email_in_db(repos):
    """An email already stored (id EM001)."""
    e = make_email()
    repos.emails.add(e)
    return e


@pytest.fixture
def draft(repos, email_in_db):
    """A fresh AI-suggested draft for EM001."""
    return repos.drafts.create("EM001", "Dear Professor, thank you.", "Formal", provider="mock", model="mock-1")


PRIORITY = Priority
