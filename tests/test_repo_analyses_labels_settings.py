import sqlite3

import pytest
from pydantic import ValidationError

from src.exceptions import NotFoundError
from src.models import AppSettings, Priority, PriorityThresholds, Provider, Tone
from tests.conftest import make_email, make_llm_result


# ---------------- analyses ----------------

def test_save_and_get_roundtrip(repos, email_in_db):
    result = make_llm_result(important_dates=["3 December", "5 December"], confidence=0.83)
    saved = repos.analyses.save("EM001", result, Priority.HIGH, Provider.GEMINI, model="gemini-test",
                                needs_review=True, injection_flag=True, injection_matches=["ignore previous"])
    got = repos.analyses.get(saved.id)
    assert got.email_id == "EM001" and got.priority is Priority.HIGH
    assert got.category == "Academic" and got.urgency_score == 70
    assert got.important_dates == ["3 December", "5 December"]
    assert got.confidence == pytest.approx(0.83) and got.needs_review and got.injection_flag
    assert got.injection_matches == ["ignore previous"]
    assert got.provider is Provider.GEMINI and got.model == "gemini-test" and got.created_at


def test_analysis_requires_existing_email(repos):
    with pytest.raises(sqlite3.IntegrityError):
        repos.analyses.save("NOPE", make_llm_result(), Priority.LOW, "mock")


def test_get_latest_and_provider_filter(repos, email_in_db):
    repos.analyses.save("EM001", make_llm_result(category="Academic"), Priority.HIGH, "gemini")
    repos.analyses.save("EM001", make_llm_result(category="Financial"), Priority.LOW, "claude")
    repos.analyses.save("EM001", make_llm_result(category="Other"), Priority.LOW, "gemini")
    assert repos.analyses.get_latest("EM001").category == "Other"
    assert repos.analyses.get_latest("EM001", Provider.CLAUDE).category == "Financial"
    assert repos.analyses.get_latest("EM001", "gemini").category == "Other"
    assert repos.analyses.get_latest("EM001", "mock") is None
    assert [a.category for a in repos.analyses.list_for_email("EM001")] == ["Academic", "Financial", "Other"]


def test_list_latest_returns_one_per_email(repos):
    for i in (1, 2, 3):
        repos.emails.add(make_email(f"EM{i:03d}"))
    repos.analyses.save("EM001", make_llm_result(category="Academic"), Priority.LOW, "gemini")
    repos.analyses.save("EM001", make_llm_result(category="Personal"), Priority.LOW, "gemini")
    repos.analyses.save("EM002", make_llm_result(category="Social"), Priority.LOW, "claude")
    latest = {a.email_id: a.category for a in repos.analyses.list_latest()}
    assert latest == {"EM001": "Personal", "EM002": "Social"}
    assert {a.email_id for a in repos.analyses.list_latest("gemini")} == {"EM001"}
    assert repos.analyses.count() == 3 and repos.analyses.count("gemini") == 2


def test_get_unknown_analysis_raises(repos):
    with pytest.raises(NotFoundError):
        repos.analyses.get(12345)


# ---------------- manual labels ----------------

def test_label_create_and_replace(repos, email_in_db):
    repos.labels.upsert("EM001", "Academic", Priority.HIGH)
    repos.labels.upsert("EM001", "Financial")
    label = repos.labels.get("EM001")
    assert label.category == "Financial" and label.priority is None and label.labelled_at
    assert repos.labels.count() == 1


def test_label_missing_returns_none_and_delete_missing_raises(repos, email_in_db):
    assert repos.labels.get("EM001") is None
    with pytest.raises(NotFoundError):
        repos.labels.delete("EM001")


def test_label_list_and_delete(repos):
    for i in (2, 1):
        repos.emails.add(make_email(f"EM{i:03d}"))
        repos.labels.upsert(f"EM{i:03d}", "Other")
    assert [l.email_id for l in repos.labels.list_labels()] == ["EM001", "EM002"]
    repos.labels.delete("EM001")
    assert repos.labels.count() == 1


def test_label_validation_and_foreign_key(repos, email_in_db):
    with pytest.raises(ValidationError):
        repos.labels.upsert("EM001", "  ")
    with pytest.raises(sqlite3.IntegrityError):
        repos.labels.upsert("NOPE", "Other")


# ---------------- settings ----------------

def test_settings_default_when_nothing_stored(repos):
    assert repos.settings.load() == AppSettings()


def test_settings_roundtrip(repos):
    new = AppSettings(confidence_threshold=0.55, default_tone=Tone.FRIENDLY, max_email_chars=1500,
                      redact_pii=False,
                      priority_thresholds=PriorityThresholds(critical_min=90, high_min=65, medium_min=25))
    repos.settings.save(new)
    assert repos.settings.load() == new


def test_settings_partial_update_keeps_other_values(repos):
    repos.settings.save(AppSettings(confidence_threshold=0.5))
    loaded = repos.settings.load()
    repos.settings.save(loaded.model_copy(update={"default_tone": Tone.CONCISE}))
    final = repos.settings.load()
    assert final.confidence_threshold == 0.5 and final.default_tone is Tone.CONCISE


def test_settings_reset(repos):
    repos.settings.save(AppSettings(confidence_threshold=0.2))
    assert repos.settings.reset() == AppSettings()


def test_unknown_stored_settings_are_ignored(repos):
    with repos.db.connect() as conn:
        conn.execute("INSERT INTO settings (key, value) VALUES ('obsolete_option', '123')")
    assert repos.settings.load() == AppSettings()


def test_api_keys_never_written_to_database(repos, tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "SUPER-SECRET-KEY-12345")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "ANOTHER-SECRET-67890")
    repos.settings.save(AppSettings(confidence_threshold=0.6))
    raw = (tmp_path / "test.db").read_bytes()
    assert b"SUPER-SECRET-KEY-12345" not in raw and b"ANOTHER-SECRET-67890" not in raw
