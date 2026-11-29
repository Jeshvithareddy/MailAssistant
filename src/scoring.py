"""Priority and human-review rules for Stage 5 (pure functions, easy to test and explain).

PRIORITY RULE (urgency score -> level), defaults from AppSettings.priority_thresholds:
    score >= 85  -> Critical   (action within hours)
    score >= 60  -> High       (action within about 2 days)
    score >= 30  -> Medium     (action needed, no tight deadline)
    otherwise    -> Low        (informational / spam)
These cut-offs mirror the rubric used to label the synthetic dataset and can be edited in Settings.

HUMAN-REVIEW RULE: an analysis is flagged `needs_review` if ANY of these holds:
    low_confidence       confidence is below the confidence threshold (default 0.70)
    injection_suspected  the prompt-injection scanner fired on the email
    email_truncated      the email was cut for data minimisation, so the AI did not see all of it
"""
from src.models import PriorityThresholds, Priority

REASON_LOW_CONFIDENCE = "low_confidence"
REASON_INJECTION = "injection_suspected"
REASON_TRUNCATED = "email_truncated"


def urgency_to_priority(score: int, thresholds: PriorityThresholds | None = None) -> Priority:
    t = thresholds or PriorityThresholds()
    if score >= t.critical_min:
        return Priority.CRITICAL
    if score >= t.high_min:
        return Priority.HIGH
    if score >= t.medium_min:
        return Priority.MEDIUM
    return Priority.LOW


def review_reasons(confidence: float, confidence_threshold: float, injection_flag: bool,
                   truncated: bool) -> list[str]:
    reasons = []
    if confidence < confidence_threshold:
        reasons.append(REASON_LOW_CONFIDENCE)
    if injection_flag:
        reasons.append(REASON_INJECTION)
    if truncated:
        reasons.append(REASON_TRUNCATED)
    return reasons
