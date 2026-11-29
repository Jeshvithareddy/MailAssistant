"""Google Gemini provider (google-genai SDK).

The SDK is imported lazily and the client can be injected, so the provider can be
unit-tested without the SDK, a key, or a network connection.
"""
import importlib

from src import config
from src.exceptions import LLMConfigError, LLMContentBlockedError, LLMResponseError
from src.llm.base import LLMProvider, LLMRequest, RawCompletion
from src.models import Provider


def _enum_name(value) -> str:
    return str(getattr(value, "name", value) or "").upper()


class GeminiProvider(LLMProvider):
    name = Provider.GEMINI
    is_external = True

    def __init__(self, api_key: str | None = None, model: str | None = None, *, client=None, **kwargs):
        super().__init__(model or config.get_model_name("gemini"), **kwargs)
        self._api_key = api_key if api_key is not None else config.get_api_key("gemini")
        self._client = client
        if self._client is None and not self._api_key:
            raise LLMConfigError("GEMINI_API_KEY is not set. Add it to your .env file "
                                 "(get a key at https://aistudio.google.com/apikey).")

    def _secret(self) -> str | None:
        return self._api_key

    def _get_client(self):
        if self._client is None:
            try:
                genai = importlib.import_module("google.genai")
            except ImportError:
                raise LLMConfigError("The 'google-genai' package is not installed. "
                                     "Run: pip install google-genai") from None
            # The SDK takes its timeout in MILLISECONDS.
            self._client = genai.Client(api_key=self._api_key,
                                        http_options={"timeout": int(self.timeout_seconds * 1000)})
        return self._client

    def _complete(self, request: LLMRequest) -> RawCompletion:
        client = self._get_client()
        gen_config = {
            "system_instruction": request.system,
            "temperature": request.temperature,
            "max_output_tokens": request.max_output_tokens,
        }
        if request.json_output:
            gen_config["response_mime_type"] = "application/json"

        response = client.models.generate_content(model=self.model, contents=request.user, config=gen_config)

        feedback = getattr(response, "prompt_feedback", None)
        if feedback is not None and getattr(feedback, "block_reason", None):
            raise LLMContentBlockedError("Gemini blocked the request "
                                         f"({_enum_name(feedback.block_reason)}).")

        candidates = getattr(response, "candidates", None) or []
        finish = _enum_name(getattr(candidates[0], "finish_reason", None)) if candidates else ""
        if finish == "MAX_TOKENS":
            raise LLMResponseError("The reply was cut off (max_output_tokens too small).")
        if finish in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"):
            raise LLMContentBlockedError(f"Gemini stopped the reply ({finish}).")

        try:
            text = response.text
        except Exception:                       # the SDK raises if there is no text part
            text = None
        usage = getattr(response, "usage_metadata", None)
        return RawCompletion(text=text,
                             input_tokens=getattr(usage, "prompt_token_count", None),
                             output_tokens=getattr(usage, "candidates_token_count", None))
