import sys
import types

import pytest

from src.exceptions import (
    LLMAuthError, LLMConfigError, LLMContentBlockedError, LLMResponseError, LLMServerError,
    LLMTimeoutError,
)
from src.llm import ClaudeProvider
from src.llm.claude_provider import JSON_INSTRUCTION
from src.models import Provider
from tests.llm_fakes import (
    APIConnectionError, APITimeoutError, FakeClaudeClient, FakeStatusError, claude_response,
)

KEY = "sk-ant-FAKEKEYFORTESTS0123456789abcdef"


def provider(outcomes, **kw):
    client = FakeClaudeClient(outcomes)
    kw.setdefault("sleep", lambda s: None)
    return ClaudeProvider(api_key=KEY, model="claude-test", client=client, **kw), client


def test_request_shape_and_response():
    p, client = provider([claude_response("Hi there")])
    r = p.generate_text("Be brief", "Say hi", temperature=0.3, max_output_tokens=200)
    call = client.calls[0]
    assert call["model"] == "claude-test" and call["max_tokens"] == 200 and call["temperature"] == 0.3
    assert call["system"] == "Be brief"
    assert call["messages"] == [{"role": "user", "content": "Say hi"}]
    assert (r.text, r.provider, r.input_tokens, r.output_tokens) == ("Hi there", Provider.CLAUDE, 12, 8)


def test_json_request_adds_json_instruction_and_parses_fenced_output():
    p, client = provider([claude_response('```json\n{"urgency_score": 80}\n```')])
    r = p.generate_json("Analyse", "email text")
    assert client.calls[0]["system"] == "Analyse" + JSON_INSTRUCTION
    assert r.data == {"urgency_score": 80}


def test_multiple_text_blocks_are_joined_and_non_text_ignored():
    msg = claude_response()
    msg.content = [types.SimpleNamespace(type="text", text="Part one. "),
                   types.SimpleNamespace(type="tool_use", name="x"),
                   types.SimpleNamespace(type="text", text="Part two.")]
    p, _ = provider([msg])
    assert p.generate_text("s", "u").text == "Part one. Part two."


def test_pii_redacted_before_sending():
    p, client = provider([claude_response()])
    p.generate_text("s", "Aadhaar 2345 6789 0123, PAN ABCDE1234F, write to sita@mail.example")
    sent = client.calls[0]["messages"][0]["content"]
    assert "2345 6789" not in sent and "ABCDE1234F" not in sent and "sita@" not in sent
    assert "[AADHAAR_1]" in sent and "[PAN_1]" in sent


def test_refusal_stop_reason_raises_content_blocked():
    p, _ = provider([claude_response(text="", stop="refusal")])
    with pytest.raises(LLMContentBlockedError):
        p.generate_text("s", "u")


def test_max_tokens_stop_reason_is_response_error_and_not_retried():
    p, client = provider([claude_response('{"a"', stop="max_tokens"), claude_response()])
    with pytest.raises(LLMResponseError):
        p.generate_json("s", "u")
    assert len(client.calls) == 1


def test_empty_content_rejected():
    msg = claude_response()
    msg.content = []
    p, _ = provider([msg])
    with pytest.raises(LLMResponseError):
        p.generate_text("s", "u")


def test_timeout_and_connection_errors_are_retried():
    p, client = provider([APITimeoutError("t"), APIConnectionError("c"), claude_response("ok")], max_retries=2)
    assert p.generate_text("s", "u").attempts == 3


def test_persistent_timeout_surfaces_as_timeout_error():
    p, _ = provider([APITimeoutError("t")] * 3, max_retries=2)
    with pytest.raises(LLMTimeoutError):
        p.generate_text("s", "u")


def test_overloaded_529_style_server_error_retried():
    p, client = provider([FakeStatusError(529, "overloaded"), claude_response("ok")], max_retries=1)
    assert p.generate_text("s", "u").text == "ok" and len(client.calls) == 2


def test_server_error_exhausts_retries():
    p, client = provider([FakeStatusError(500)] * 3, max_retries=1)
    with pytest.raises(LLMServerError):
        p.generate_text("s", "u")
    assert len(client.calls) == 2


def test_auth_error_not_retried():
    p, client = provider([FakeStatusError(401, "invalid x-api-key"), claude_response()])
    with pytest.raises(LLMAuthError):
        p.generate_text("s", "u")
    assert len(client.calls) == 1


def test_key_never_in_error_message():
    p, _ = provider([RuntimeError(f"oops {KEY}")])
    with pytest.raises(Exception) as info:
        p.generate_text("s", "u")
    assert KEY not in str(info.value)


def test_missing_key_raises_config_error(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("src.config.load_env", lambda: None)
    with pytest.raises(LLMConfigError, match="ANTHROPIC_API_KEY"):
        ClaudeProvider()


def test_sdk_client_created_lazily_without_sdk_level_retries(monkeypatch):
    created = {}

    class FakeAnthropic:
        def __init__(self, **kwargs):
            created.update(kwargs)
            self.messages = self

        def create(self, **kwargs):
            return claude_response("via real path")

    fake = types.ModuleType("anthropic")
    fake.Anthropic = FakeAnthropic
    monkeypatch.setitem(sys.modules, "anthropic", fake)
    p = ClaudeProvider(api_key=KEY, model="m", timeout_seconds=9)
    assert created == {}
    assert p.generate_text("s", "u").text == "via real path"
    assert created == {"api_key": KEY, "timeout": 9, "max_retries": 0}


def test_missing_sdk_gives_install_hint(monkeypatch):
    monkeypatch.setitem(sys.modules, "anthropic", None)
    p = ClaudeProvider(api_key=KEY, model="m", max_retries=0)
    with pytest.raises(LLMConfigError, match="pip install anthropic"):
        p.generate_text("s", "u")
