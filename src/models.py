"""Validated data models (Pydantic v2).

Two groups:
  * what the LLM must return        -> LLMAnalysis   (strict validation)
  * what the application stores     -> Email, Analysis, Draft, ...
"""
from datetime import datetime, timezone
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# --------------------------------------------------------------------------
# Helpers and enums
# --------------------------------------------------------------------------


def utc_now_iso() -> str:
    """Current UTC time as an ISO-8601 string (seconds precision)."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Priority(StrEnum):
    CRITICAL = "Critical"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class Sentiment(StrEnum):
    POSITIVE = "Positive"
    NEUTRAL = "Neutral"
    NEGATIVE = "Negative"
    MIXED = "Mixed"


class Tone(StrEnum):
    PROFESSIONAL = "Professional"
    FORMAL = "Formal"
    FRIENDLY = "Friendly"
    CASUAL = "Casual"
    CONCISE = "Concise"
    PERSUASIVE = "Persuasive"
    CUSTOM = "Custom"


class Provider(StrEnum):
    MOCK = "mock"
    GEMINI = "gemini"
    CLAUDE = "claude"


class DraftStatus(StrEnum):
    AI_SUGGESTED = "ai_suggested"
    HUMAN_EDITED = "human_edited"
    APPROVED = "approved"
    REJECTED = "rejected"


class DraftAuthor(StrEnum):
    AI = "ai"
    HUMAN = "human"


class DraftOperation(StrEnum):
    """What produced a draft version (stored with every version)."""
    GENERATE = "generate"
    REGENERATE = "regenerate"
    SHORTEN = "shorten"
    EXPAND = "expand"
    MORE_PROFESSIONAL = "more_professional"
    CHANGE_TONE = "change_tone"
    MANUAL_EDIT = "manual_edit"
    RESTORE = "restore"


# Allowed draft state changes. Rejected is final. Approved is NOT final: any new version (an AI
# revision or a human edit) withdraws the approval and returns the draft to an unapproved state.
# There is deliberately NO "sent" state: the system never sends email.
ALLOWED_TRANSITIONS = {
    DraftStatus.AI_SUGGESTED: {
        DraftStatus.AI_SUGGESTED,   # regenerated / shortened / re-toned by the AI
        DraftStatus.HUMAN_EDITED,
        DraftStatus.APPROVED,
        DraftStatus.REJECTED,
    },
    DraftStatus.HUMAN_EDITED: {
        DraftStatus.HUMAN_EDITED,
        DraftStatus.AI_SUGGESTED,
        DraftStatus.APPROVED,
        DraftStatus.REJECTED,
    },
    DraftStatus.APPROVED: {DraftStatus.HUMAN_EDITED, DraftStatus.AI_SUGGESTED},   # approval is revoked
    DraftStatus.REJECTED: set(),
}


def can_transition(current: DraftStatus, target: DraftStatus) -> bool:
    return target in ALLOWED_TRANSITIONS[current]


def is_final(status: DraftStatus) -> bool:
    return not ALLOWED_TRANSITIONS[status]


def _to_number(value):
    """Accept 85, 85.0, '85' or '85%' from an LLM; reject booleans and junk."""
    if isinstance(value, bool):
        raise ValueError("must be a number, not true/false")
    if isinstance(value, str):
        cleaned = value.strip().rstrip("%").strip()
        try:
            return float(cleaned)
        except ValueError:
            raise ValueError("must be a number") from None
    return value


# --------------------------------------------------------------------------
# LLM output
# --------------------------------------------------------------------------


class LLMAnalysis(BaseModel):
    """The JSON the LLM must return for each email.

    Priority is NOT part of this: our own rule converts urgency_score into a
    priority level, so the thresholds stay editable and explainable.
    """

    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    category: str = Field(min_length=1, max_length=60)
    urgency_score: int = Field(ge=0, le=100)
    sentiment: Sentiment
    summary: str = Field(min_length=1, max_length=1500)
    important_dates: list[str] = Field(default_factory=list, max_length=20)
    required_action: str = "None"
    needs_reply: bool
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str = Field(min_length=1, max_length=1500)
    intent: str = Field(default="", max_length=300)            # what the sender wants (Stage 5)
    urgency_reason: str = Field(default="", max_length=500)    # why this urgency score (Stage 5)

    @field_validator("urgency_score", mode="before")
    @classmethod
    def _score(cls, v):
        n = _to_number(v)
        return int(round(n)) if isinstance(n, (int, float)) else n

    @field_validator("confidence", mode="before")
    @classmethod
    def _confidence(cls, v):
        n = _to_number(v)
        # Many LLMs answer 85 instead of 0.85: treat (1, 100] as a percentage.
        if isinstance(n, (int, float)) and 1 < n <= 100:
            return n / 100
        return n

    @field_validator("sentiment", mode="before")
    @classmethod
    def _sentiment(cls, v):
        return v.strip().title() if isinstance(v, str) else v

    @field_validator("important_dates", mode="before")
    @classmethod
    def _dates(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            v = [v]
        if isinstance(v, (list, tuple)):
            if not all(isinstance(x, str) for x in v):
                raise ValueError("important_dates must be a list of text values")
            return [x.strip() for x in v if x.strip()]
        return v

    @field_validator("required_action", mode="before")
    @classmethod
    def _action(cls, v):
        if v is None or (isinstance(v, str) and not v.strip()):
            return "None"
        return v


# --------------------------------------------------------------------------
# Stored records
# --------------------------------------------------------------------------


class Email(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    email_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")
    sender: str = Field(min_length=1, max_length=300)
    subject: str = Field(max_length=500)
    body: str = Field(max_length=100_000)
    received_at: str = Field(min_length=1)
    # Ground truth (only present for the synthetic dataset)
    true_category: str | None = None
    true_priority: Priority | None = None
    true_needs_reply: bool | None = None
    true_is_ambiguous: bool = False
    true_alt_category: str | None = None
    tags: list[str] = Field(default_factory=list)


class Category(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    id: int | None = None
    name: str = Field(min_length=1, max_length=60)
    description: str = Field(default="", max_length=500)
    is_default: bool = False
    is_active: bool = True
    created_at: str | None = None

    @field_validator("name")
    @classmethod
    def _clean_name(cls, v: str) -> str:
        if any(ord(ch) < 32 and not ch.isspace() for ch in v):
            raise ValueError("category name cannot contain control characters")
        return " ".join(v.split())  # collapse repeated spaces


class AnalysisOutput(LLMAnalysis):
    """Strict model used to validate a real LLM reply: intent and urgency_reason are REQUIRED."""

    intent: str = Field(min_length=1, max_length=300)
    urgency_reason: str = Field(min_length=1, max_length=500)


class Analysis(LLMAnalysis):
    """A stored analysis: the LLM's fields plus what our code adds."""

    id: int | None = None
    email_id: str
    priority: Priority
    needs_review: bool = False          # a human should check this analysis
    review_reasons: list[str] = Field(default_factory=list)   # why: low_confidence, injection_suspected, ...
    prompt_version: str = ""            # which prompt produced it (reproducibility + duplicate protection)
    injection_flag: bool = False        # prompt-injection heuristics fired
    injection_matches: list[str] = Field(default_factory=list)
    provider: Provider
    model: str = ""
    created_at: str | None = None


class ManualLabel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    email_id: str
    category: str = Field(min_length=1, max_length=60)
    priority: Priority | None = None
    labelled_at: str | None = None


class DraftVersion(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    id: int | None = None
    draft_id: int | None = None
    version_no: int = Field(default=1, ge=1)
    content: str = Field(min_length=1, max_length=20_000)
    author: DraftAuthor
    tone: Tone = Tone.PROFESSIONAL
    instruction: str = Field(default="", max_length=500)  # e.g. "make shorter"
    provider: str | None = None
    model: str | None = None
    created_at: str | None = None
    # Stage 6 metadata
    operation: str = ""                       # a DraftOperation value (empty for pre-Stage-6 rows)
    parent_version_no: int | None = None      # which version this one was derived from
    prompt_version: str = ""
    flags: list[str] = Field(default_factory=list)   # e.g. "placeholders:YOUR NAME", "unverified:5 PM"


class Draft(BaseModel):
    id: int | None = None
    email_id: str
    analysis_id: int | None = None
    status: DraftStatus = DraftStatus.AI_SUGGESTED
    tone: Tone = Tone.PROFESSIONAL
    created_at: str | None = None
    updated_at: str | None = None


class Decision(BaseModel):
    id: int | None = None
    draft_id: int
    decision: DraftStatus
    version_id: int
    reason: str = ""
    decided_at: str | None = None
    content_sha256: str = ""                 # fingerprint of the exact approved/rejected text
    revoked_at: str | None = None            # set when a later edit withdrew an approval
    revoked_reason: str = ""

    @field_validator("decision")
    @classmethod
    def _only_final(cls, v: DraftStatus) -> DraftStatus:
        if v not in (DraftStatus.APPROVED, DraftStatus.REJECTED):
            raise ValueError("a decision must be 'approved' or 'rejected'")
        return v


# --------------------------------------------------------------------------
# User settings (NEVER contains API keys: those stay in environment variables)
# --------------------------------------------------------------------------


class PriorityThresholds(BaseModel):
    """Minimum urgency score for each level; below medium_min is Low."""

    critical_min: int = Field(default=85, ge=1, le=100)
    high_min: int = Field(default=60, ge=1, le=100)
    medium_min: int = Field(default=30, ge=1, le=100)

    @model_validator(mode="after")
    def _ordered(self):
        if not (self.medium_min < self.high_min < self.critical_min):
            raise ValueError("thresholds must satisfy medium_min < high_min < critical_min")
        return self


class AppSettings(BaseModel):
    confidence_threshold: float = Field(default=0.70, ge=0.0, le=1.0)
    default_tone: Tone = Tone.PROFESSIONAL
    custom_tone_description: str = Field(default="", max_length=300)
    priority_thresholds: PriorityThresholds = Field(default_factory=PriorityThresholds)
    max_email_chars: int = Field(default=4000, ge=200, le=50_000)   # data minimisation
    redact_pii: bool = True
    # Stage 7 UI preferences. Secrets remain exclusively in environment variables.
    provider_name: str = Field(default="mock", pattern=r"^(mock|gemini|claude)$")
    gemini_model: str = Field(default="gemini-2.5-flash", min_length=1, max_length=120)
    claude_model: str = Field(default="claude-haiku-5-5", min_length=1, max_length=120)
    user_name: str = Field(default="", max_length=100)

    @model_validator(mode="after")
    def _custom_tone_needs_text(self):
        if self.default_tone == Tone.CUSTOM and not self.custom_tone_description.strip():
            raise ValueError("a custom default tone needs a description")
        return self
