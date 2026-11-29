import pytest

from src.exceptions import (
    LLMAuthError, LLMBadRequestError, LLMConnectionError, LLMError, LLMRateLimitError,
    LLMResponseError, LLMServerError, LLMTimeoutError,
)
from src.llm.errors_map import classify_exception
from src.llm.json_utils import parse_json_object
from tests.llm_fakes import APIConnectionError, APITimeoutError, FakeAPIError, FakeStatusError


# ---------- JSON extraction ----------

def test_plain_json_object():
    assert parse_json_object('{"a": 1}') == {"a": 1}


@pytest.mark.parametrize("text", [
    '```json\n{"a": 1}\n```',
    '```\n{"a": 1}\n```',
    '  ```JSON\n{"a": 1}```  ',
    'Here is the result:\n{"a": 1}\nHope that helps!',
    '﻿{"a": 1}',
])
def test_json_wrapped_in_fences_or_prose(text):
    assert parse_json_object(text) == {"a": 1}


def test_nested_objects_and_braces_in_strings():
    assert parse_json_object('x {"a": {"b": "}"}} y') == {"a": {"b": "}"}}


@pytest.mark.parametrize("bad", ["", "   ", "no json here", "{broken", "[1, 2, 3]", '"just a string"', "42", "null"])
def test_invalid_json_rejected(bad):
    with pytest.raises(LLMResponseError):
        parse_json_object(bad)


def test_error_message_does_not_echo_model_text():
    secret_text = "PRIVATE-EMAIL-CONTENT-123 not json"
    with pytest.raises(LLMResponseError) as info:
        parse_json_object(secret_text)
    assert "PRIVATE-EMAIL-CONTENT" not in str(info.value)


# ---------- exception classification ----------

@pytest.mark.parametrize("exc,expected,retryable", [
    (FakeAPIError(429), LLMRateLimitError, True),
    (FakeStatusError(429), LLMRateLimitError, True),
    (FakeAPIError(500), LLMServerError, True),
    (FakeStatusError(503), LLMServerError, True),
    (FakeAPIError(401), LLMAuthError, False),
    (FakeStatusError(403), LLMAuthError, False),
    (FakeAPIError(404), LLMBadRequestError, False),
    (FakeStatusError(400, "bad parameter"), LLMBadRequestError, False),
    (FakeStatusError(422), LLMBadRequestError, False),
    (FakeAPIError(408), LLMTimeoutError, True),
    (APITimeoutError("x"), LLMTimeoutError, True),
    (TimeoutError("x"), LLMTimeoutError, True),
    (APIConnectionError("x"), LLMConnectionError, True),
    (ConnectionResetError("x"), LLMConnectionError, True),
])
def test_classification(exc, expected, retryable):
    error = classify_exception(exc)
    assert type(error) is expected and error.retryable is retryable


def test_gemini_invalid_key_reported_as_http_400_is_auth_error():
    error = classify_exception(FakeAPIError(400, "API key not valid. Please pass a valid API key."))
    assert isinstance(error, LLMAuthError) and not error.retryable


def test_resource_exhausted_message_is_rate_limit():
    assert isinstance(classify_exception(Exception("429 RESOURCE_EXHAUSTED quota")), LLMRateLimitError)


def test_unknown_exception_becomes_generic_non_retryable_error():
    error = classify_exception(RuntimeError("weird"))
    assert type(error) is LLMError and not error.retryable


def test_existing_llm_error_passes_through():
    original = LLMServerError("x")
    assert classify_exception(original) is original


def test_api_key_is_scrubbed_from_messages():
    key = "AIzaSECRETKEY1234567890abcdef"
    error = classify_exception(RuntimeError(f"request failed for key={key}"), api_key=key)
    assert key not in str(error) and "***" in str(error)


def test_boolean_status_is_ignored():
    class Weird(Exception):
        code = True
    assert type(classify_exception(Weird("x"))) is LLMError


def test_long_messages_are_truncated():
    assert len(str(classify_exception(RuntimeError("x" * 5000)))) < 500
