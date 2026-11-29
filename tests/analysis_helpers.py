"""Shared helpers for Stage 5 tests: a scripted provider and a valid reply builder."""
import json

from src.llm.base import LLMProvider, LLMRequest, RawCompletion
from src.models import Provider


def good_reply(**overrides) -> dict:
    data = {
        "category": "Academic", "urgency_score": 70, "sentiment": "Neutral",
        "summary": "Reminder that assignment 3 is due soon.", "intent": "reminds the student of a deadline",
        "important_dates": ["3 Dec"], "required_action": "Submit assignment 3", "needs_reply": False,
        "confidence": 0.9, "reason": "Sent by a professor about coursework.",
        "urgency_reason": "Deadline within two days.",
    }
    data.update(overrides)
    return data


class ScriptedProvider(LLMProvider):
    """Returns queued replies (dict -> JSON, str -> raw text, Exception -> raised). Records every request.
    When the queue is empty it keeps returning the last item, so batches need only one reply."""
    name = Provider.MOCK
    is_external = False

    def __init__(self, replies, model="scripted-1", **kwargs):
        kwargs.setdefault("redact_pii", False)
        kwargs.setdefault("sleep", lambda s: None)
        super().__init__(model, **kwargs)
        self.replies = list(replies)
        self.requests: list[LLMRequest] = []

    def _complete(self, request):
        self.requests.append(request)
        item = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(item, Exception):
            raise item
        text = item if isinstance(item, str) else json.dumps(item)
        return RawCompletion(text=text, input_tokens=1, output_tokens=1)
