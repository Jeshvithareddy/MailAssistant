import pytest
from pydantic import ValidationError

from src import config
from src.constants import DEFAULT_CATEGORIES, DEFAULT_CATEGORY_DESCRIPTIONS
from src.models import (
    ALLOWED_TRANSITIONS, AppSettings, Category, Decision, DraftStatus, Email, LLMAnalysis,
    PriorityThresholds, Provider, can_transition, is_final,
)

VALID = dict(category="Academic", urgency_score=70, sentiment="Neutral", summary="s",
             needs_reply=True, confidence=0.9, reason="r")


def analysis(**kw):
    return LLMAnalysis(**{**VALID, **kw})


# ---------- LLMAnalysis ----------

def test_valid_analysis_defaults():
    a = analysis()
    assert a.important_dates == [] and a.required_action == "None"


@pytest.mark.parametrize("raw,expected", [(0.85, 0.85), (85, 0.85), ("92%", 0.92), (1, 1.0), (1.0, 1.0), (0, 0.0)])
def test_confidence_accepts_fraction_or_percentage(raw, expected):
    assert analysis(confidence=raw).confidence == pytest.approx(expected)


@pytest.mark.parametrize("raw", [150, -0.1, "high", None, True])
def test_confidence_rejects_bad_values(raw):
    with pytest.raises(ValidationError):
        analysis(confidence=raw)


@pytest.mark.parametrize("raw,expected", [(85, 85), ("85", 85), (84.6, 85), ("70%", 70), (0, 0), (100, 100)])
def test_urgency_score_coercion(raw, expected):
    assert analysis(urgency_score=raw).urgency_score == expected


@pytest.mark.parametrize("raw", [101, -1, "very", None, True, [5]])
def test_urgency_score_rejects_bad_values(raw):
    with pytest.raises(ValidationError):
        analysis(urgency_score=raw)


def test_sentiment_is_case_insensitive_and_validated():
    assert analysis(sentiment=" negative ").sentiment == "Negative"
    with pytest.raises(ValidationError):
        analysis(sentiment="angry")


def test_important_dates_normalisation():
    assert analysis(important_dates=None).important_dates == []
    assert analysis(important_dates="3 Dec").important_dates == ["3 Dec"]
    assert analysis(important_dates=["3 Dec", " ", "5 Dec"]).important_dates == ["3 Dec", "5 Dec"]


def test_required_action_none_or_blank_becomes_none_text():
    assert analysis(required_action=None).required_action == "None"
    assert analysis(required_action="  ").required_action == "None"


def test_missing_required_fields_rejected():
    data = dict(VALID)
    del data["reason"]
    with pytest.raises(ValidationError):
        LLMAnalysis(**data)


def test_blank_text_fields_rejected():
    for field in ("category", "summary", "reason"):
        with pytest.raises(ValidationError):
            analysis(**{field: "   "})


def test_extra_fields_from_llm_are_ignored():
    a = analysis(unexpected="x", priority="Critical")
    assert not hasattr(a, "unexpected") and not hasattr(a, "priority")


# ---------- other models ----------

def test_priority_thresholds_must_be_ordered():
    PriorityThresholds(critical_min=90, high_min=60, medium_min=20)
    for bad in (dict(critical_min=50, high_min=60, medium_min=30),
                dict(critical_min=85, high_min=30, medium_min=30)):
        with pytest.raises(ValidationError):
            PriorityThresholds(**bad)


def test_app_settings_defaults_and_validation():
    s = AppSettings()
    assert 0 <= s.confidence_threshold <= 1 and s.default_tone == "Professional"
    with pytest.raises(ValidationError):
        AppSettings(confidence_threshold=1.5)
    with pytest.raises(ValidationError):
        AppSettings(default_tone="Custom")  # needs a description
    assert AppSettings(default_tone="Custom", custom_tone_description="warm but brief").default_tone == "Custom"


def test_settings_model_has_no_api_key_fields():
    assert not [f for f in AppSettings.model_fields if "key" in f.lower() or "secret" in f.lower()]


def test_no_sent_status_exists():
    """The system must never send email, so no 'sent' state may exist."""
    assert "sent" not in {s.value for s in DraftStatus}


def test_draft_state_machine():
    assert can_transition(DraftStatus.AI_SUGGESTED, DraftStatus.HUMAN_EDITED)
    assert can_transition(DraftStatus.HUMAN_EDITED, DraftStatus.APPROVED)
    assert can_transition(DraftStatus.HUMAN_EDITED, DraftStatus.AI_SUGGESTED)  # regeneration
    # Rejected is final.
    assert is_final(DraftStatus.REJECTED) and ALLOWED_TRANSITIONS[DraftStatus.REJECTED] == set()
    for target in DraftStatus:
        assert not can_transition(DraftStatus.REJECTED, target)
    # Stage 6: an approved draft can only go back to an unapproved state (a new version revokes the approval).
    assert ALLOWED_TRANSITIONS[DraftStatus.APPROVED] == {DraftStatus.HUMAN_EDITED, DraftStatus.AI_SUGGESTED}
    assert not can_transition(DraftStatus.APPROVED, DraftStatus.APPROVED)
    assert not can_transition(DraftStatus.APPROVED, DraftStatus.REJECTED)


def test_decision_must_be_final_state():
    Decision(draft_id=1, decision="approved", version_id=1)
    with pytest.raises(ValidationError):
        Decision(draft_id=1, decision="human_edited", version_id=1)


def test_category_name_cleaning_and_validation():
    assert Category(name="  My   Custom\tCat ").name == "My Custom Cat"
    with pytest.raises(ValidationError):
        Category(name="   ")
    with pytest.raises(ValidationError):
        Category(name="bad\x00name")
    with pytest.raises(ValidationError):
        Category(name="x" * 61)


def test_email_id_pattern():
    base = dict(sender="a", subject="s", body="b", received_at="2026-01-01 00:00")
    Email(email_id="EM001", **base)
    for bad in ("", "has space", "a/b", "x" * 41):
        with pytest.raises(ValidationError):
            Email(email_id=bad, **base)


def test_provider_enum_matches_config():
    assert tuple(p.value for p in Provider) == config.SUPPORTED_PROVIDERS


def test_default_category_constants_consistent():
    assert set(DEFAULT_CATEGORY_DESCRIPTIONS) == set(DEFAULT_CATEGORIES)
    assert all(DEFAULT_CATEGORY_DESCRIPTIONS.values())
