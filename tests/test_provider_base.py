import pytest

from src.exceptions import (
    LLMAuthError, LLMRateLimitError, LLMResponseError, LLMServerError, LLMTimeoutError,
)
from src.llm.base import LLMProvider, LLMRequest, RawCompletion
from src.models import Provider


class ScriptedProvider(LLMProvider):
    """Test double: plays back outcomes (RawCompletion or Exception) and records requests."""
    name = Provider.GEMINI
    is_external = True

    def __init__(self, outcomes, **kwargs):
        self.sleeps = []
        kwargs.setdefault("sleep", self.sleeps.append)
        super().__init__("test-model", **kwargs)
        self.outcomes = list(outcomes)
        self.requests = []

    def _complete(self, request):
        self.requests.append(request)
        item = self.outcomes.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def ok(text="hi", **kw):
    return RawCompletion(text=text, **kw)


# ---------- validation ----------

@pytest.mark.parametrize("kwargs", [
    dict(user=""), dict(user="   "), dict(user="x", max_output_tokens=0),
    dict(user="x", max_output_tokens=999_999), dict(user="x", temperature=3.0),
    dict(user="x", temperature=-0.1), dict(user="x" * 200_000),
])
def test_invalid_requests_rejected_before_any_call(kwargs):
    p = ScriptedProvider([ok()])
    with pytest.raises(ValueError):
        p.generate(LLMRequest(system="s", **kwargs))
    assert p.requests == []


# ---------- responses ----------

def test_text_response_fields():
    p = ScriptedProvider([ok("  hello  ", input_tokens=5, output_tokens=2)])
    r = p.generate_text("sys", "user text")
    assert (r.text, r.provider, r.model, r.data, r.attempts) == ("hello", Provider.GEMINI, "test-model", None, 1)
    assert (r.input_tokens, r.output_tokens) == (5, 2)


def test_json_response_is_parsed():
    r = ScriptedProvider([ok('```json\n{"category": "Academic"}\n```')]).generate_json("s", "u")
    assert r.data == {"category": "Academic"}


@pytest.mark.parametrize("text", [None, "", "   "])
def test_empty_response_rejected(text):
    with pytest.raises(LLMResponseError):
        ScriptedProvider([ok(text)]).generate_text("s", "u")


def test_invalid_json_rejected_only_when_json_requested():
    ScriptedProvider([ok("plain words")]).generate_text("s", "u")          # fine
    with pytest.raises(LLMResponseError):
        ScriptedProvider([ok("plain words")]).generate_json("s", "u")


# ---------- retry behaviour ----------

def test_retries_transient_errors_then_succeeds():
    p = ScriptedProvider([LLMRateLimitError("x"), LLMServerError("y"), ok("done")], max_retries=2)
    r = p.generate_text("s", "u")
    assert r.text == "done" and r.attempts == 3 and len(p.sleeps) == 2


def test_gives_up_after_max_retries():
    p = ScriptedProvider([LLMTimeoutError("a"), LLMTimeoutError("b"), LLMTimeoutError("c")], max_retries=1)
    with pytest.raises(LLMTimeoutError):
        p.generate_text("s", "u")
    assert len(p.requests) == 2          # first try + one retry


def test_zero_retries_means_single_attempt():
    p = ScriptedProvider([LLMServerError("x"), ok()], max_retries=0)
    with pytest.raises(LLMServerError):
        p.generate_text("s", "u")
    assert len(p.requests) == 1 and p.sleeps == []


@pytest.mark.parametrize("error", [LLMAuthError("no"), LLMResponseError("bad"), ValueError("bug")])
def test_non_retryable_errors_are_not_retried(error):
    p = ScriptedProvider([error, ok()], max_retries=3)
    with pytest.raises(Exception):
        p.generate_text("s", "u")
    assert len(p.requests) == 1 and p.sleeps == []


def test_backoff_grows_and_is_capped():
    p = ScriptedProvider([LLMServerError("x")] * 6, max_retries=5, base_backoff=1.0, max_backoff=4.0)
    with pytest.raises(LLMServerError):
        p.generate_text("s", "u")
    assert len(p.sleeps) == 5
    for i, delay in enumerate(p.sleeps):
        base = min(4.0, 1.0 * 2 ** i)
        assert base <= delay <= base * 1.25 + 1e-9


def test_raw_sdk_exceptions_are_mapped():
    class RateLimit(Exception):
        status_code = 429
    p = ScriptedProvider([RateLimit("slow down"), ok("fine")], max_retries=1)
    assert p.generate_text("s", "u").text == "fine"


def test_unmapped_sdk_error_surfaces_as_llm_error_without_chaining():
    from src.exceptions import LLMError
    p = ScriptedProvider([RuntimeError("boom")])
    with pytest.raises(LLMError) as info:
        p.generate_text("s", "u")
    assert info.value.__cause__ is None


# ---------- redaction in the shared pipeline ----------

def test_external_provider_redacts_by_default():
    p = ScriptedProvider([ok()])
    r = p.generate_text("Contact admin@corp.example", "Call +91 98765 43210 or write ravi@gmail.com. OTP is 482913.")
    sent = p.requests[0]
    assert "98765" not in sent.user and "ravi@" not in sent.user and "482913" not in sent.user
    assert "@gmail.com" in sent.user and "admin@" not in sent.system
    assert r.redactions["PHONE"] == 1 and r.redactions["EMAIL"] == 2 and r.redactions["CODE"] == 1


def test_redaction_can_be_switched_off_explicitly():
    p = ScriptedProvider([ok()], redact_pii=False)
    r = p.generate_text("s", "mail ravi@gmail.com")
    assert "ravi@gmail.com" in p.requests[0].user and r.redactions == {}


def test_metadata_is_not_modified_or_sent_as_text():
    p = ScriptedProvider([ok()])
    meta = {"allowed_categories": ["A"]}
    p.generate(LLMRequest(system="s", user="u", metadata=meta))
    assert p.requests[0].metadata == meta
