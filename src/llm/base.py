"""Common interface and shared behaviour for all LLM providers.

`LLMProvider.generate()` is a template method: it validates the request, redacts
PII (for external providers), calls the subclass with retry/backoff, maps SDK
errors to our error types, checks the reply, and parses JSON if requested.
Subclasses only implement `_complete()`.
"""
import logging
import random
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, replace
from typing import Any, Callable, Mapping

from src.exceptions import LLMError, LLMResponseError
from src.llm.errors_map import classify_exception
from src.llm.json_utils import parse_json_object
from src.models import Provider
from src.redaction import Redactor

log = logging.getLogger(__name__)

TASK_ANALYSIS = "analysis"
TASK_DRAFT = "draft"
MAX_PROMPT_CHARS = 100_000
MAX_OUTPUT_TOKENS_LIMIT = 8192


@dataclass(frozen=True)
class LLMRequest:
    system: str
    user: str
    task: str = "generic"                 # "analysis" | "draft" | ... (used for logging and the mock)
    json_output: bool = False
    temperature: float = 0.2
    max_output_tokens: int = 1024
    metadata: Mapping[str, Any] = field(default_factory=dict)   # e.g. allowed_categories; never sent to the API


@dataclass(frozen=True)
class RawCompletion:
    """What a subclass returns from _complete()."""
    text: str | None
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class LLMResponse:
    text: str
    provider: Provider
    model: str
    data: dict | None = None                       # parsed JSON object when json_output=True
    input_tokens: int | None = None
    output_tokens: int | None = None
    redactions: Mapping[str, int] = field(default_factory=dict)   # what was masked before sending
    attempts: int = 1


class LLMProvider(ABC):
    name: Provider
    is_external: bool = True      # True = data leaves this computer

    def __init__(self, model: str, *, timeout_seconds: float = 30.0, max_retries: int = 2,
                 redact_pii: bool | None = None, sleep: Callable[[float], None] = time.sleep,
                 base_backoff: float = 1.0, max_backoff: float = 20.0):
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        # Secure by default: external providers always redact unless explicitly switched off.
        self.redact_pii = self.is_external if redact_pii is None else redact_pii
        self._redactor = Redactor()
        self._sleep = sleep
        self._base_backoff = base_backoff
        self._max_backoff = max_backoff

    # ---- to implement ----

    @abstractmethod
    def _complete(self, request: LLMRequest) -> RawCompletion:
        """Make ONE call to the provider. Raise any exception; the base class maps it."""

    def _secret(self) -> str | None:
        """The API key, if any, so it can be scrubbed from error messages."""
        return None

    # ---- shared behaviour ----

    def generate(self, request: LLMRequest) -> LLMResponse:
        self._validate(request)
        redactions: dict[str, int] = {}
        if self.redact_pii:
            request, redactions = self._redact(request)

        raw, attempts = self._call_with_retry(request)

        text = (raw.text or "").strip()
        if not text:
            raise LLMResponseError("The model returned an empty response")
        data = parse_json_object(text) if request.json_output else None
        return LLMResponse(text=text, provider=self.name, model=self.model, data=data,
                           input_tokens=raw.input_tokens, output_tokens=raw.output_tokens,
                           redactions=redactions, attempts=attempts)

    def generate_text(self, system: str, user: str, **kwargs) -> LLMResponse:
        return self.generate(LLMRequest(system=system, user=user, **kwargs))

    def generate_json(self, system: str, user: str, **kwargs) -> LLMResponse:
        return self.generate(LLMRequest(system=system, user=user, json_output=True, **kwargs))

    # ---- internals ----

    @staticmethod
    def _validate(request: LLMRequest) -> None:
        if not request.user or not request.user.strip():
            raise ValueError("LLMRequest.user must not be empty")
        if len(request.user) + len(request.system) > MAX_PROMPT_CHARS:
            raise ValueError(f"Prompt is too long (limit {MAX_PROMPT_CHARS} characters)")
        if not 1 <= request.max_output_tokens <= MAX_OUTPUT_TOKENS_LIMIT:
            raise ValueError(f"max_output_tokens must be between 1 and {MAX_OUTPUT_TOKENS_LIMIT}")
        if not 0.0 <= request.temperature <= 2.0:
            raise ValueError("temperature must be between 0 and 2")

    def _redact(self, request: LLMRequest) -> tuple[LLMRequest, dict[str, int]]:
        user = self._redactor.redact(request.user)
        system = self._redactor.redact(request.system)
        counts: dict[str, int] = dict(user.counts)
        for kind, n in system.counts.items():
            counts[kind] = counts.get(kind, 0) + n
        return replace(request, user=user.text, system=system.text), counts

    def _call_with_retry(self, request: LLMRequest) -> tuple[RawCompletion, int]:
        attempts = 0
        while True:
            attempts += 1
            try:
                return self._complete(request), attempts
            except Exception as exc:                      # map every failure to an LLMError
                error = classify_exception(exc, self._secret())
                if not error.retryable or attempts > self.max_retries:
                    if error is exc:
                        raise
                    raise error from None                  # `from None`: don't chain SDK internals
                delay = min(self._max_backoff, self._base_backoff * (2 ** (attempts - 1)))
                delay += random.uniform(0, delay * 0.25)
                log.warning("LLM call failed (%s); retry %d/%d in %.1fs",
                            type(error).__name__, attempts, self.max_retries, delay)
                self._sleep(delay)
