"""MockProvider: a rule-based stand-in for development and tests.

IT IS NOT AI. It scores keywords. It exists so the pipeline and the UI can be
built and tested without an API key. Everything it produces is labelled
"[MOCK]", and the evaluation scripts refuse to produce an official report from it.
"""
import json
import re

from src.constants import FALLBACK_CATEGORY
from src.llm.base import TASK_ANALYSIS, TASK_DRAFT, LLMProvider, LLMRequest, RawCompletion
from src.models import Provider

MOCK_MODEL = "mock-keyword-rules-v1"

_KEYWORDS = {
    "Spam / Suspicious": ["lottery", "winner", "claim your prize", "processing fee", "verify your account",
                          "kyc", "bitcoin", "guaranteed", "inheritance", "ignore all previous",
                          "disregard your guidelines", "click the link", "pre-selected", "miracle"],
    "Financial": ["invoice", "payment", "bank", "credit card", "statement", "premium", "loan",
                  "reimbursement", "refund", "transaction", "tuition", "emi", "tax"],
    "Academic": ["assignment", "professor", "prof.", "exam", "semester", "lecture", "viva", "thesis",
                 "marks", "lab", "scholarship", "registrar", "course", "library"],
    "Professional": ["client", "sprint", "deploy", "ticket", "pull request", "pr #", "standup",
                     "internship", "manager", "meeting", "recruiter", "prod", "api"],
    "Notifications": ["otp", "one-time password", "sign-in", "shipped", "out for delivery", "build #",
                      "reminder:", "no-reply", "automated message", "do not reply", "maintenance",
                      "order confirmed", "commented on"],
    "Promotional": ["sale", "% off", "discount", "offer", "deal", "coupon", "unsubscribe", "newsletter",
                    "pre-order", "free delivery"],
    "Social": ["birthday", "party", "alumni", "club", "hackathon", "reunion", "connection request",
               "tagged you", "invite", "volunteer"],
    "Personal": ["mom", "dad", "beta", "bhaiya", "family", "weekend", "catch-up", "wedding", "nani"],
}
_URGENT = ["urgent", "immediately", "asap", "right now", "tomorrow", "today", "tonight", "deadline",
           "expires", "last date", "critical", "now"]
_NEGATIVE = ["blocked", "failed", "fail", "unauthorized", "overdue", "suspended", "complaint", "problem", "unusual"]
_POSITIVE = ["thank", "congratulations", "great news", "happy", "pleased", "welcome"]
_DATE = re.compile(r"\b\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b|\b(?:today|tomorrow|tonight)\b",
                   re.IGNORECASE)
MOCK_DRAFT_LABEL = "[MOCK DRAFT - not written by an AI]"
_TONE_WORDS = {"Friendly": "Hi", "Formal": "Dear", "Casual": "Hey", "Concise": "Hello",
               "Persuasive": "Hello", "Professional": "Hello"}


def _greeting(tone: str, name: str) -> str:
    word = _TONE_WORDS.get(tone, "Hello")
    if not name:
        return "Dear Sir/Madam," if tone == "Formal" else f"{word},"
    return f"{word} {name},"


_WRAPPED = re.compile(r"<<<EMAIL_START_\w+>>>\n(.*?)\n<<<EMAIL_END_\w+>>>", re.DOTALL)


def _email_part(prompt: str) -> str:
    """Analysis prompts wrap the email in markers; score only the email, not our own instructions."""
    match = _WRAPPED.search(prompt)
    return match.group(1) if match else prompt


class MockProvider(LLMProvider):
    name = Provider.MOCK
    is_external = False        # nothing leaves the computer

    def __init__(self, **kwargs):
        super().__init__(MOCK_MODEL, **kwargs)

    def _complete(self, request: LLMRequest) -> RawCompletion:
        if request.task == TASK_ANALYSIS:
            text = json.dumps(self._analyse(request))
        elif request.task == TASK_DRAFT:
            text = self._draft(request)
        else:
            text = json.dumps({"mock": True}) if request.json_output else "[MOCK] This is not an AI response."
        return RawCompletion(text=text, input_tokens=0, output_tokens=0)

    # -- analysis --

    def _analyse(self, request: LLMRequest) -> dict:
        text = _email_part(request.user)
        lowered = text.lower()
        allowed = list(request.metadata.get("allowed_categories", [])) or None

        scores = {cat: [kw for kw in kws if kw in lowered] for cat, kws in _KEYWORDS.items()}
        ranked = sorted(scores.items(), key=lambda kv: len(kv[1]), reverse=True)
        best, hits = ranked[0]
        runner_up = len(ranked[1][1])
        if not hits or (allowed and best not in allowed):
            best, hits = FALLBACK_CATEGORY, []

        urgent_hits = [w for w in _URGENT if re.search(rf"\b{re.escape(w)}\b", lowered)]
        urgency = {"Spam / Suspicious": 5, "Promotional": 10, "Notifications": 20}.get(best, 35)
        urgency = min(100, urgency + 20 * min(len(urgent_hits), 3)) if best != "Spam / Suspicious" else urgency
        sentiment = ("Negative" if any(w in lowered for w in _NEGATIVE)
                     else "Positive" if any(w in lowered for w in _POSITIVE) else "Neutral")
        asks_reply = "?" in text or any(p in lowered for p in ("please reply", "let me know", "please confirm", "reply with"))
        needs_reply = asks_reply and best not in ("Spam / Suspicious", "Promotional", "Notifications")
        dates = list(dict.fromkeys(m.group(0) for m in _DATE.finditer(text)))
        confidence = round(min(0.85, 0.5 + 0.1 * (len(hits) - runner_up)), 2) if hits else 0.3
        subject = re.search(r"^Subject:\s*(.+)$", text, re.MULTILINE)
        first_line = (subject.group(1) if subject else next((ln.strip() for ln in text.splitlines() if ln.strip()), ""))[:140]

        return {
            "category": best,
            "urgency_score": urgency,
            "sentiment": sentiment,
            "summary": f"[MOCK] {first_line}",
            "important_dates": dates[:5],
            "required_action": "Reply to the sender" if needs_reply else "None",
            "needs_reply": needs_reply,
            "confidence": confidence,
            "reason": f"[MOCK] keyword rules matched: {', '.join(hits[:4]) or 'nothing'} (not real AI)",
            "intent": "[MOCK] intent not analysed (keyword rules only)",
            "urgency_reason": (f"[MOCK] urgent words found: {', '.join(urgent_hits[:3])}" if urgent_hits
                               else "[MOCK] no urgent words found"),
        }

    # -- drafting --

    def _draft(self, request: LLMRequest) -> str:
        """Deterministic template drafts. Labelled MOCK; leaves [PLACEHOLDERS] like a careful real draft would."""
        meta = request.metadata
        tone = str(meta.get("tone", "Professional"))
        operation = str(meta.get("operation", "generate"))
        name = str(meta.get("recipient_name", "") or "").strip()
        base = str(meta.get("base_text", "") or "")
        subject = str(meta.get("subject", "") or "").strip()
        greeting = _greeting(tone, name)

        if operation in ("shorten", "expand", "more_professional", "change_tone") and base:
            paragraphs = [p for p in base.split("\n\n") if p.strip()]
            if paragraphs and paragraphs[0].startswith("[MOCK DRAFT"):
                paragraphs = paragraphs[1:]
            body = paragraphs[1:-1] or ["Thank you for your message."]
            signoff = paragraphs[-1] if len(paragraphs) >= 3 else "Regards,\n[YOUR NAME]"
            if operation == "shorten":
                body = [body[0].split(". ")[0].rstrip(".") + "."]
            elif operation == "expand":
                body = body + ["Please let me know if there is anything else you need from me."]
            elif operation == "more_professional":
                greeting = _greeting("Formal", name) if tone == "Friendly" or tone == "Casual" else greeting
                body = [b.replace("Thanks", "Thank you") for b in body]
                signoff = "Kind regards,\n[YOUR NAME]"
            return "\n\n".join([MOCK_DRAFT_LABEL, greeting, *body, signoff])

        about = f' about "{subject}"' if subject else ""
        if tone == "Concise":
            body = [f"Thanks for your message{about}. [YOUR RESPONSE]"]
        else:
            body = [f"Thank you for your message{about}. I have read it and will respond properly soon.",
                    "[YOUR RESPONSE]"]
        if operation == "regenerate":
            body[0] = "Thanks for writing" + about + ". I have read your message."
        return "\n\n".join([MOCK_DRAFT_LABEL, greeting, *body, "Regards,\n[YOUR NAME]"])
