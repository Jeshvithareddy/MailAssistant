"""Safe plain-text formatting helpers for untrusted email and model output."""
from html import escape


def badge_text(value) -> str:
    return str(getattr(value, "value", value) or "—")


def review_text(analysis) -> str:
    if not analysis:
        return "No analysis is available."
    reasons = ", ".join(analysis.review_reasons) or "No specific reason recorded."
    return f"Human review: {'required' if analysis.needs_review else 'not flagged'} · {reasons}"


def safe_html_text(value) -> str:
    return escape(str(value or ""))
