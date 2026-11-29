"""Turn any exception raised by an SDK into one of our LLMError types.

Works by inspecting attributes (HTTP status, class name) rather than importing
SDK exception classes, so it is SDK-agnostic and fully testable without the SDKs.
"""
from src.exceptions import (
    LLMAuthError, LLMBadRequestError, LLMConnectionError, LLMError, LLMRateLimitError,
    LLMServerError, LLMTimeoutError,
)


def _scrub(text: str, secret: str | None) -> str:
    text = " ".join(str(text).split())[:300]
    if secret:
        text = text.replace(secret, "***")
    return text


def _status_of(exc: Exception) -> int | None:
    for attr in ("status_code", "code", "http_status"):
        value = getattr(exc, attr, None)
        if isinstance(value, int) and not isinstance(value, bool) and 100 <= value <= 599:
            return value
    return None


def classify_exception(exc: Exception, api_key: str | None = None) -> LLMError:
    """Return the matching LLMError (never raises)."""
    if isinstance(exc, LLMError):
        return exc

    message = _scrub(exc, api_key)
    lowered = message.lower()
    name = type(exc).__name__.lower()
    status = _status_of(exc)

    if isinstance(exc, TimeoutError) or "timeout" in name or "timed out" in lowered:
        return LLMTimeoutError("The request to the AI provider timed out", status_code=status)
    if isinstance(exc, ConnectionError) or "connect" in name:
        return LLMConnectionError("Could not connect to the AI provider (check your internet connection)",
                                  status_code=status)
    # Gemini reports an invalid key as HTTP 400, so check the message too.
    if status in (401, 403) or ("api key" in lowered and ("not valid" in lowered or "invalid" in lowered)):
        return LLMAuthError("The AI provider rejected the API key or permissions. "
                            "Check the key in your .env file.", status_code=status)
    if status == 429 or "rate limit" in name or "resource_exhausted" in lowered:
        return LLMRateLimitError("Rate limit or quota reached for the AI provider. "
                                 "Wait and retry, or check your quota.", status_code=status)
    if status == 408:
        return LLMTimeoutError("The request to the AI provider timed out", status_code=status)
    if status is not None and status >= 500:
        return LLMServerError(f"The AI provider had a server error (HTTP {status})", status_code=status)
    if status == 404:
        return LLMBadRequestError("The model or endpoint was not found. Check the model name in your .env file.",
                                  status_code=status)
    if status is not None and 400 <= status < 500:
        return LLMBadRequestError(f"The AI provider rejected the request (HTTP {status}): {message}",
                                  status_code=status)
    return LLMError(f"Unexpected error from the AI provider ({type(exc).__name__}): {message}")
