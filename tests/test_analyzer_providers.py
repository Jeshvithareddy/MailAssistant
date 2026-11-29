"""The analyzer must work unchanged with every provider. Gemini and Claude use fake SDK clients (no network)."""
import json

import pytest

from src.analyzer import EmailAnalyzer
from src.exceptions import LLMAuthError, LLMRateLimitError, LLMServerError
from src.llm import ClaudeProvider, GeminiProvider, MockProvider
from src.models import Provider
from tests.analysis_helpers import good_reply
from tests.conftest import make_email
from tests.llm_fakes import FakeAPIError, FakeClaudeClient, FakeGeminiClient, FakeStatusError, claude_response, gemini_response

KEY = "AIzaFAKEKEYFORTESTS0123456789abcdef"
CLAUDE_KEY = "sk-ant-FAKEKEYFORTESTS0123456789abcdef"
PII_BODY = ("Hi, please call me on +91 98765 43210 or write to ravi.kumar@gmail.com. "
            "My card 4111 1111 1111 1111 was charged. PAN ABCDE1234F. Your OTP is 482913.")


def gemini(outcomes):
    client = FakeGeminiClient(outcomes)
    return GeminiProvider(api_key=KEY, model="gemini-test", client=client, sleep=lambda s: None), client


def claude(outcomes):
    client = FakeClaudeClient(outcomes)
    return ClaudeProvider(api_key=CLAUDE_KEY, model="claude-test", client=client, sleep=lambda s: None), client


@pytest.fixture
def stored(repos):
    repos.emails.add(make_email("EM001", body=PII_BODY))
    return repos


def test_gemini_end_to_end(stored):
    p, client = gemini([gemini_response(json.dumps(good_reply(category="Financial")))])
    outcome = EmailAnalyzer(stored, p).analyze_email("EM001")
    assert outcome.status == "created"
    a = stored.analyses.get_latest("EM001")
    assert (a.provider, a.model, a.category) == (Provider.GEMINI, "gemini-test", "Financial")
    config = client.calls[0]["config"]
    assert config["response_mime_type"] == "application/json" and config["temperature"] == 0.0


def test_claude_end_to_end(stored):
    p, client = claude([claude_response(json.dumps(good_reply(category="Personal")))])
    outcome = EmailAnalyzer(stored, p).analyze_email("EM001")
    assert outcome.status == "created"
    a = stored.analyses.get_latest("EM001")
    assert (a.provider, a.model, a.category) == (Provider.CLAUDE, "claude-test", "Personal")
    assert client.calls[0]["temperature"] == 0.0


def test_mock_end_to_end_is_clearly_labelled(stored):
    outcome = EmailAnalyzer(stored, MockProvider()).analyze_email("EM001")
    a = outcome.analysis
    assert a.provider == Provider.MOCK and a.summary.startswith("[MOCK]") and a.reason.startswith("[MOCK]")
    assert a.category in ("Academic", "Professional", "Personal", "Financial", "Promotional", "Social",
                          "Notifications", "Spam / Suspicious", "Other")


def test_mock_analyses_every_sample_email_validly(repos):
    for i, (subject, body) in enumerate([("Invoice", "Payment due"), ("Hi", "nothing here"), ("Sale", "50% off")], 1):
        repos.emails.add(make_email(f"EM{i:03d}", subject=subject, body=body))
    result = EmailAnalyzer(repos, MockProvider()).analyze_batch()
    assert result.created == 3 and result.failed == 0


@pytest.mark.parametrize("make", [gemini, claude])
def test_pii_is_redacted_before_it_reaches_the_external_provider(stored, make):
    reply = json.dumps(good_reply())
    p, client = make([gemini_response(reply) if make is gemini else claude_response(reply)])
    outcome = EmailAnalyzer(stored, p).analyze_email("EM001")
    sent = json.dumps(client.calls, default=str)
    for secret in ("98765 43210", "ravi.kumar", "4111 1111 1111 1111", "ABCDE1234F", "482913"):
        assert secret not in sent, secret
    assert "gmail.com" in sent                                   # domain kept as a phishing signal
    assert outcome.redactions and sum(outcome.redactions.values()) >= 4
    nonce_markers = [part for part in sent.split("<<<") if part.startswith("EMAIL_START_")]
    assert nonce_markers and f"EMAIL_END_{nonce_markers[0][len('EMAIL_START_'):].split('>>>')[0]}>>>" in sent


@pytest.mark.parametrize("make", [gemini, claude])
def test_api_keys_never_appear_in_requests_outcomes_or_database(stored, make):
    reply = json.dumps(good_reply())
    p, client = make([gemini_response(reply) if make is gemini else claude_response(reply)])
    outcome = EmailAnalyzer(stored, p).analyze_email("EM001")
    with stored.db.connect() as conn:
        dump = " ".join(str(v) for t in ("analyses", "emails", "settings") for row in conn.execute(f"SELECT * FROM {t}") for v in tuple(row))
    for blob in (json.dumps(client.calls, default=str), repr(outcome), dump):
        assert KEY not in blob and CLAUDE_KEY not in blob


def test_gemini_invalid_json_then_repair(stored):
    p, client = gemini([gemini_response("Sorry, here you go: nothing"), gemini_response(json.dumps(good_reply()))])
    outcome = EmailAnalyzer(stored, p).analyze_email("EM001")
    assert outcome.status == "created" and len(client.calls) == 2 and outcome.llm_calls == 2


def test_claude_invalid_category_is_rejected(stored):
    bad = claude_response(json.dumps(good_reply(category="Invoices")))
    p, client = claude([bad, bad])
    outcome = EmailAnalyzer(stored, p).analyze_email("EM001")
    assert outcome.status == "failed" and stored.analyses.count() == 0


def test_gemini_rate_limit_is_retried_then_succeeds(stored):
    p, client = gemini([FakeAPIError(429, "RESOURCE_EXHAUSTED"), gemini_response(json.dumps(good_reply()))])
    outcome = EmailAnalyzer(stored, p).analyze_email("EM001")
    assert outcome.status == "created" and len(client.calls) == 2


def test_claude_server_errors_exhaust_retries_and_fail_cleanly(stored):
    p, client = claude([FakeStatusError(503, "overloaded")] * 5)
    outcome = EmailAnalyzer(stored, p).analyze_email("EM001")
    assert outcome.status == "failed" and outcome.error_type == "LLMServerError"
    assert len(client.calls) == p.max_retries + 1 and stored.analyses.count() == 0


def test_invalid_gemini_key_is_fatal_for_a_batch(repos):
    for i in range(1, 5):
        repos.emails.add(make_email(f"EM{i:03d}"))
    p, client = gemini([FakeAPIError(400, "API key not valid. Please pass a valid API key.")])
    result = EmailAnalyzer(repos, p).analyze_batch()
    assert result.aborted and len(client.calls) == 1 and len(result.skipped) == 3
    assert KEY not in (result.abort_reason or "")
