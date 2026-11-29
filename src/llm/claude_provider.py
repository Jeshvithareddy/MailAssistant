"""Anthropic Claude provider (anthropic SDK).

Like GeminiProvider, the SDK is imported lazily and the client is injectable.
SDK-level retries are switched off (max_retries=0): our own loop handles retries,
so there is no hidden double retrying.
"""
import importlib

from src import config
from src.exceptions import LLMConfigError, LLMContentBlockedError, LLMResponseError
from src.llm.base import LLMProvider, LLMRequest, RawCompletion
from src.models import Provider

JSON_INSTRUCTION = ("\n\nReturn ONLY a single valid JSON object. No markdown, no code fences, "
                    "no text before or after it.")


class ClaudeProvider(LLMProvider):
    name = Provider.CLAUDE
    is_external = True

    def __init__(self, api_key: str | None = None, model: str | None = None, *, client=None, **kwargs):
        super().__init__(model or config.get_model_name("claude"), **kwargs)
        self._api_key = api_key if api_key is not None else config.get_api_key("claude")
        self._client = client
        if self._client is None and not self._api_key:
            raise LLMConfigError("ANTHROPIC_API_KEY is not set. Add it to your .env file.")

    def _secret(self) -> str | None:
        return self._api_key

    def _get_client(self):
        if self._client is None:
            try:
                anthropic = importlib.import_module("anthropic")
            except ImportError:
                raise LLMConfigError("The 'anthropic' package is not installed. "
                                     "Run: pip install anthropic") from None
            self._client = anthropic.Anthropic(api_key=self._api_key, timeout=self.timeout_seconds, max_retries=0)
        return self._client

    def _complete(self, request: LLMRequest) -> RawCompletion:
        client = self._get_client()
        system = request.system + (JSON_INSTRUCTION if request.json_output else "")
        message = client.messages.create(
            model=self.model,
            max_tokens=request.max_output_tokens,
            temperature=request.temperature,
            system=system,
            messages=[{"role": "user", "content": request.user}],
        )

        stop = str(getattr(message, "stop_reason", "") or "")
        if stop == "refusal":
            raise LLMContentBlockedError("Claude declined to answer this request.")
        if stop == "max_tokens":
            raise LLMResponseError("The reply was cut off (max_output_tokens too small).")

        blocks = getattr(message, "content", None) or []
        text = "".join(getattr(b, "text", "") for b in blocks if getattr(b, "type", None) == "text")
        usage = getattr(message, "usage", None)
        return RawCompletion(text=text,
                             input_tokens=getattr(usage, "input_tokens", None),
                             output_tokens=getattr(usage, "output_tokens", None))
