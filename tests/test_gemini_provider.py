import sys
import types

import pytest

from src.exceptions import (
    LLMAuthError, LLMConfigError, LLMContentBlockedError, LLMRateLimitError, LLMResponseError,
    LLMServerError,
)
from src.llm import GeminiProvider
from src.models import Provider
from tests.llm_fakes import (
    FakeAPIError, FakeGeminiClient, GeminiResponseWithoutText, gemini_response,
)

KEY = "AIzaFAKEKEYFORTESTS0123456789abcdef"


def provider(outcomes, **kw):
    client = FakeGeminiClient(outcomes)
    kw.setdefault("sleep", lambda s: None)
    return GeminiProvider(api_key=KEY, model="gemini-test", client=client, **kw), client


def test_text_request_shape_and_response():
    p, client = provider([gemini_response("Dear Sir")])
    r = p.generate_text("You are helpful", "Write a reply", temperature=0.5, max_output_tokens=300)
    call = client.calls[0]
    assert call["model"] == "gemini-test" and call["contents"] == "Write a reply"
    assert call["config"] == {"system_instruction": "You are helpful", "temperature": 0.5, "max_output_tokens": 300}
    assert (r.text, r.provider, r.model, r.input_tokens, r.output_tokens) == ("Dear Sir", Provider.GEMINI, "gemini-test", 11, 7)


def test_json_request_asks_for_json_mime_type_and_parses():
    p, client = provider([gemini_response('{"category": "Academic"}')])
    r = p.generate_json("sys", "user")
    assert client.calls[0]["config"]["response_mime_type"] == "application/json"
    assert r.data == {"category": "Academic"}


def test_pii_is_redacted_before_reaching_the_client():
    p, client = provider([gemini_response()])
    p.generate_text("sys", "Phone +91 98765 43210, mail ravi.k@gmail.com, card 4111 1111 1111 1111")
    sent = client.calls[0]["contents"]
    assert "98765" not in sent and "ravi.k@" not in sent and "4111" not in sent
    assert "[PHONE_1]" in sent and "[EMAIL_1]@gmail.com" in sent and "[CARD_1]" in sent


def test_blocked_prompt_raises_content_blocked():
    p, _ = provider([gemini_response(text=None, block_reason=types.SimpleNamespace(name="SAFETY"))])
    with pytest.raises(LLMContentBlockedError):
        p.generate_text("s", "u")


@pytest.mark.parametrize("finish", ["SAFETY", "PROHIBITED_CONTENT", "RECITATION"])
def test_safety_finish_reasons_raise_content_blocked(finish):
    p, _ = provider([gemini_response(text="partial", finish=finish)])
    with pytest.raises(LLMContentBlockedError):
        p.generate_text("s", "u")


def test_truncated_reply_is_rejected_and_not_retried():
    p, client = provider([gemini_response(text='{"cat', finish="MAX_TOKENS"), gemini_response()])
    with pytest.raises(LLMResponseError):
        p.generate_json("s", "u")
    assert len(client.calls) == 1


def test_missing_text_part_is_an_empty_response_error():
    p, _ = provider([GeminiResponseWithoutText()])
    with pytest.raises(LLMResponseError):
        p.generate_text("s", "u")


def test_rate_limit_is_retried_then_succeeds():
    p, client = provider([FakeAPIError(429, "quota"), gemini_response("ok")], max_retries=2)
    assert p.generate_text("s", "u").attempts == 2 and len(client.calls) == 2


def test_server_errors_exhaust_retries():
    p, client = provider([FakeAPIError(503)] * 4, max_retries=2)
    with pytest.raises(LLMServerError):
        p.generate_text("s", "u")
    assert len(client.calls) == 3


def test_invalid_key_error_not_retried():
    p, client = provider([FakeAPIError(400, "API key not valid. Please pass a valid API key."), gemini_response()])
    with pytest.raises(LLMAuthError):
        p.generate_text("s", "u")
    assert len(client.calls) == 1


def test_key_never_appears_in_error_messages():
    p, _ = provider([RuntimeError(f"failure with key {KEY}")])
    with pytest.raises(Exception) as info:
        p.generate_text("s", "u")
    assert KEY not in str(info.value)


def test_rate_limit_error_message_is_user_friendly():
    p, _ = provider([FakeAPIError(429)], max_retries=0)
    with pytest.raises(LLMRateLimitError, match="quota"):
        p.generate_text("s", "u")


# ---------- construction and the real-SDK code path (with a fake SDK module) ----------

def test_missing_key_raises_config_error(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr("src.config.load_env", lambda: None)
    with pytest.raises(LLMConfigError, match="GEMINI_API_KEY"):
        GeminiProvider()


def test_key_is_read_from_environment(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    monkeypatch.setattr("src.config.load_env", lambda: None)
    assert GeminiProvider(model="m")._api_key == KEY


def test_sdk_client_created_lazily_with_millisecond_timeout(monkeypatch):
    created = {}

    class FakeClient:
        def __init__(self, **kwargs):
            created.update(kwargs)
            self.models = self

        def generate_content(self, **kwargs):
            return gemini_response("via real path")

    fake = types.ModuleType("google.genai")
    fake.Client = FakeClient
    monkeypatch.setitem(sys.modules, "google.genai", fake)
    p = GeminiProvider(api_key=KEY, model="m", timeout_seconds=12.5)
    assert created == {}                                   # nothing created yet
    assert p.generate_text("s", "u").text == "via real path"
    assert created == {"api_key": KEY, "http_options": {"timeout": 12500}}


def test_missing_sdk_gives_install_hint(monkeypatch):
    monkeypatch.setitem(sys.modules, "google.genai", None)   # makes `import` fail
    p = GeminiProvider(api_key=KEY, model="m", max_retries=0)
    with pytest.raises(LLMConfigError, match="pip install google-genai"):
        p.generate_text("s", "u")
