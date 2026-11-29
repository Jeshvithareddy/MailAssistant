"""The draft assistant with Mock, Gemini and Claude providers (fake SDK clients, no network)."""
import json

import pytest

from src.drafter import DraftAssistant
from src.llm import ClaudeProvider, GeminiProvider, MockProvider
from src.models import DraftStatus, Priority, Provider, Tone
from tests.conftest import make_email, make_llm_result
from tests.llm_fakes import FakeAPIError, FakeClaudeClient, FakeGeminiClient, claude_response, gemini_response

KEY = "AIzaFAKEKEYFORTESTS0123456789abcdef"
CLAUDE_KEY = "sk-ant-FAKEKEYFORTESTS0123456789abcdef"
PII_BODY = ("Hi, call me on +91 98765 43210 or write to ravi.kumar@gmail.com. Card 4111 1111 1111 1111 "
            "was charged. PAN ABCDE1234F. Your OTP is 482913. Please confirm the refund.")
REPLY = "Dear Ravi,\n\nThank you for your message. I will look into the refund.\n\nBest regards"


@pytest.fixture
def stored(repos):
    repos.emails.add(make_email("EM001", sender="Ravi <ravi.kumar@gmail.com>", subject="Refund", body=PII_BODY))
    repos.analyses.save("EM001", make_llm_result(category="Financial", needs_reply=True), Priority.MEDIUM, Provider.MOCK)
    return repos


def gemini(outcomes):
    client = FakeGeminiClient(outcomes)
    return GeminiProvider(api_key=KEY, model="gemini-test", client=client, sleep=lambda s: None), client


def claude(outcomes):
    client = FakeClaudeClient(outcomes)
    return ClaudeProvider(api_key=CLAUDE_KEY, model="claude-test", client=client, sleep=lambda s: None), client


def test_mock_provider_drafts_are_labelled_and_complete_the_whole_workflow(stored):
    a = DraftAssistant(stored, MockProvider())
    out = a.generate("EM001", "Friendly")
    assert out.ok and out.version.content.startswith("[MOCK DRAFT - not written by an AI]")
    assert "Hi Ravi," in out.version.content and out.version.provider == "mock"
    d = out.draft
    for result in (a.shorten(d.id), a.expand(d.id), a.make_more_professional(d.id), a.change_tone(d.id, "Casual"),
                   a.regenerate(d.id)):
        assert result.ok and result.version.content.startswith("[MOCK DRAFT")
    assert len(stored.drafts.versions(d.id)) == 6
    assert stored.drafts.get(d.id).status is DraftStatus.AI_SUGGESTED


@pytest.mark.parametrize("tone,greeting", [("Formal", "Dear Ravi,"), ("Friendly", "Hi Ravi,"), ("Casual", "Hey Ravi,"),
                                           ("Professional", "Hello Ravi,"), ("Concise", "Hello Ravi,"), ("Persuasive", "Hello Ravi,")])
def test_mock_tones_differ_in_greeting(stored, tone, greeting):
    out = DraftAssistant(stored, MockProvider()).generate("EM001", tone)
    assert greeting in out.version.content


def test_mock_drafts_carry_placeholders_so_approval_needs_a_human_decision(stored):
    from src.exceptions import DraftNotReadyError
    a = DraftAssistant(stored, MockProvider())
    d = a.generate("EM001").draft
    with pytest.raises(DraftNotReadyError):
        a.approve(d.id)


def test_gemini_end_to_end(stored):
    p, client = gemini([gemini_response(REPLY)])
    out = DraftAssistant(stored, p).generate("EM001", "Formal")
    assert out.ok and out.version.provider == "gemini" and out.version.model == "gemini-test"
    config = client.calls[0]["config"]
    assert "response_mime_type" not in config and config["temperature"] == 0.4


def test_claude_end_to_end(stored):
    p, client = claude([claude_response(REPLY)])
    out = DraftAssistant(stored, p).generate("EM001", "Casual")
    assert out.ok and out.version.provider == "claude" and out.version.content == REPLY
    assert client.calls[0]["temperature"] == 0.4


@pytest.mark.parametrize("make", [gemini, claude])
def test_pii_is_redacted_before_drafting_calls_leave_the_computer(stored, make):
    p, client = make([gemini_response(REPLY) if make is gemini else claude_response(REPLY)])
    out = DraftAssistant(stored, p).generate("EM001")
    sent = json.dumps(client.calls, default=str)
    for secret in ("98765 43210", "ravi.kumar", "4111 1111 1111 1111", "ABCDE1234F", "482913"):
        assert secret not in sent, secret
    assert out.ok and sum(out.redactions.values()) >= 4


@pytest.mark.parametrize("make", [gemini, claude])
def test_revision_calls_are_redacted_too_and_keys_never_stored(stored, make):
    first = gemini_response(REPLY) if make is gemini else claude_response(REPLY)
    second = gemini_response("Dear Ravi, thanks.") if make is gemini else claude_response("Dear Ravi, thanks.")
    p, client = make([first, second])
    a = DraftAssistant(stored, p)
    d = a.generate("EM001").draft
    a.edit(d.id, "Call me on +91 98765 43210 about the refund")                 # human text with a phone number
    out = a.shorten(d.id)
    assert out.ok
    assert "98765 43210" not in json.dumps(client.calls[1], default=str)
    with stored.db.connect() as conn:
        dump = " ".join(str(v) for t in ("drafts", "draft_versions", "decisions", "settings")
                        for row in conn.execute(f"SELECT * FROM {t}") for v in tuple(row))
    assert KEY not in dump and CLAUDE_KEY not in dump


def test_gemini_rate_limit_is_retried(stored):
    p, client = gemini([FakeAPIError(429, "RESOURCE_EXHAUSTED"), gemini_response(REPLY)])
    assert DraftAssistant(stored, p).generate("EM001").ok and len(client.calls) == 2


def test_invalid_gemini_key_fails_cleanly_without_leaking_the_key(stored):
    p, _ = gemini([FakeAPIError(400, f"API key not valid {KEY}")])
    out = DraftAssistant(stored, p).generate("EM001")
    assert out.status == "failed" and out.error_type == "LLMAuthError" and KEY not in (out.error or "")
    assert stored.drafts.list_drafts() == []


def test_empty_claude_reply_is_repaired_or_rejected(stored):
    p, client = claude([claude_response("   "), claude_response(REPLY)])
    out = DraftAssistant(stored, p).generate("EM001")
    assert out.ok and len(client.calls) == 2
