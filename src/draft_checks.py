"""Deterministic checks on generated reply text (no AI involved).

HARD problems  -> the text is rejected (one repair attempt, then the operation fails, nothing saved):
    empty / too short / too long, claims an attachment, introduces a link or e-mail address that is not
    in the original email.
SOFT flags     -> the text is saved but flagged for the human (shown in the UI, and they block approval until
    the human fixes the text or explicitly acknowledges them):
    placeholders:<LABELS>   text still contains [PLACEHOLDER] markers the human must fill in
    unverified:<ITEMS>      numbers, weekdays or months that appear in the draft but not in the email/analysis/
                            instruction. This is a heuristic: it cannot catch every invented fact.
"""
import re

MIN_DRAFT_CHARS = 10
MAX_DRAFT_CHARS = 3000

PLACEHOLDER_RE = re.compile(r"\[([A-Z][A-Z0-9 _/,'-]{1,40})\]")
_FENCE = re.compile(r"^```[A-Za-z0-9_-]*\s*\n?(.*?)\n?```\s*$", re.DOTALL)
_SUBJECT_LINE = re.compile(r"^\s*subject\s*:.*\n+", re.IGNORECASE)
_ATTACHMENT_CLAIM = re.compile(
    r"\b(?:i(?:'ve|\s+have|\s+am|'m)?\s+(?:attached|attaching|enclosed|enclosing)|"
    r"(?:please\s+)?find\s+(?:the\s+|my\s+|it\s+|them\s+)?(?:attached|enclosed)|"
    r"(?:attached|enclosed)\s+(?:is|are|please|herewith)|"
    r"attaching\s+(?:the|my|a)\b)", re.IGNORECASE)
_URL = re.compile(r"(?:https?://|www\.)[^\s<>\"')\]]+", re.IGNORECASE)
_EMAIL_ADDR = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
_NUMBER = re.compile(r"\d+(?:[.,:/]\d+)*")
_LIST_MARKER = re.compile(r"(?m)^\s*\d+[.)]\s")
_DATE_WORDS = re.compile(
    r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|january|february|march|april|june|july|"
    r"august|september|october|november|december|jan|feb|apr|jun|jul|aug|sept?|oct|nov|dec)\b\.?", re.IGNORECASE)


def clean_model_text(text: str) -> str:
    """Remove formatting wrappers models often add (code fences, a 'Subject:' line)."""
    cleaned = (text or "").strip()
    fence = _FENCE.match(cleaned)
    if fence:
        cleaned = fence.group(1).strip()
    cleaned = _SUBJECT_LINE.sub("", cleaned, count=1).strip()
    return cleaned


def find_placeholders(text: str) -> list[str]:
    return list(dict.fromkeys(m.group(1).strip() for m in PLACEHOLDER_RE.finditer(text or "")))


def hard_problems(text: str, source_text: str) -> list[str]:
    """Reasons to reject the text outright. `source_text` is everything the draft may legitimately repeat."""
    problems = []
    if len(text) < MIN_DRAFT_CHARS:
        problems.append("reply: is empty or too short")
    if len(text) > MAX_DRAFT_CHARS:
        problems.append(f"reply: is longer than {MAX_DRAFT_CHARS} characters")
    if _ATTACHMENT_CLAIM.search(text):
        problems.append("reply: claims to attach a file, but you cannot attach anything; ask for or mention files only if the email does")
    source = (source_text or "").lower()
    if any(u.lower().rstrip(".,;") not in source for u in _URL.findall(text)):
        problems.append("reply: contains a link that is not in the original email")
    if any(a.lower() not in source for a in _EMAIL_ADDR.findall(text)):
        problems.append("reply: contains an email address that is not in the original email")
    return problems


def unverified_items(text: str, source_text: str) -> list[str]:
    """Numbers / weekdays / months in the draft that the sources do not contain."""
    source = (source_text or "").lower()
    body = PLACEHOLDER_RE.sub(" ", text or "")
    body = _LIST_MARKER.sub("\n", body)
    items: list[str] = []
    for m in _NUMBER.finditer(body):
        token = m.group(0).rstrip(".,:/")
        if token and token not in source:
            items.append(token)
    for m in _DATE_WORDS.finditer(body):
        word = m.group(1).lower()
        if word not in source:
            items.append(m.group(1))
    return list(dict.fromkeys(items))


def placeholder_flag(labels: list[str]) -> list[str]:
    return [f"placeholders:{','.join(labels)}"] if labels else []


def unverified_flag(items: list[str]) -> list[str]:
    return [f"unverified:{', '.join(items[:8])}"] if items else []


BLOCKING_PREFIXES = ("placeholders:", "unverified:")


def blocking_flags(flags: list[str]) -> list[str]:
    """Flags the human must resolve or acknowledge before approving."""
    return [f for f in flags if f.startswith(BLOCKING_PREFIXES)]
