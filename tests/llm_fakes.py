"""Fake SDK clients and responses for provider tests (no network, no keys)."""
from types import SimpleNamespace


class QueueClient:
    """Plays back a list of responses/exceptions, one per call, and records the calls."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def _next(self, **kwargs):
        self.calls.append(kwargs)
        item = self.outcomes.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeGeminiClient(QueueClient):
    def __init__(self, outcomes):
        super().__init__(outcomes)
        self.models = self

    def generate_content(self, *, model, contents, config):
        return self._next(model=model, contents=contents, config=config)


class FakeClaudeClient(QueueClient):
    def __init__(self, outcomes):
        super().__init__(outcomes)
        self.messages = self

    def create(self, **kwargs):
        return self._next(**kwargs)


def gemini_response(text="hello", finish="STOP", block_reason=None, prompt_tokens=11, output_tokens=7):
    return SimpleNamespace(
        text=text,
        prompt_feedback=SimpleNamespace(block_reason=block_reason) if block_reason else None,
        candidates=[SimpleNamespace(finish_reason=SimpleNamespace(name=finish))],
        usage_metadata=SimpleNamespace(prompt_token_count=prompt_tokens, candidates_token_count=output_tokens),
    )


class GeminiResponseWithoutText:
    """Mimics the SDK raising when a reply has no text part."""
    prompt_feedback = None
    candidates = [SimpleNamespace(finish_reason=SimpleNamespace(name="STOP"))]
    usage_metadata = None

    @property
    def text(self):
        raise ValueError("no text part")


def claude_response(text="hello", stop="end_turn", input_tokens=12, output_tokens=8):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text)],
        stop_reason=stop,
        usage=SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens),
    )


# Fake SDK exception classes: they carry the same attributes the real ones do.

class FakeAPIError(Exception):
    def __init__(self, code, message="error"):
        super().__init__(message)
        self.code = code            # google-genai style


class FakeStatusError(Exception):
    def __init__(self, status_code, message="error"):
        super().__init__(message)
        self.status_code = status_code   # anthropic style


class APITimeoutError(Exception):
    pass


class APIConnectionError(Exception):
    pass
