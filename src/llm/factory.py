"""Choose a provider from configuration (.env: LLM_PROVIDER)."""
from src import config
from src.exceptions import LLMConfigError
from src.llm.base import LLMProvider
from src.llm.claude_provider import ClaudeProvider
from src.llm.gemini_provider import GeminiProvider
from src.llm.mock_provider import MOCK_MODEL, MockProvider

_PROVIDERS = {"mock": MockProvider, "gemini": GeminiProvider, "claude": ClaudeProvider}


def get_provider(name: str | None = None, *, redact_pii: bool | None = None, **overrides) -> LLMProvider:
    """Build the provider named `name` (default: LLM_PROVIDER from .env).

    redact_pii=None keeps the safe default (external providers redact).
    Raises LLMConfigError with a clear message if the key or SDK is missing.
    """
    name = (name or config.get_provider_name()).strip().lower()
    if name not in _PROVIDERS:
        raise LLMConfigError(f"Unknown provider '{name}'. Choose one of: {', '.join(_PROVIDERS)}")
    kwargs = dict(timeout_seconds=config.get_timeout_seconds(), max_retries=config.get_max_retries(),
                  redact_pii=redact_pii)
    kwargs.update(overrides)
    return _PROVIDERS[name](**kwargs)


def provider_status() -> dict[str, dict]:
    """Safe summary for the Settings page. Keys are masked, never returned."""
    status = {}
    for name in _PROVIDERS:
        key = config.get_api_key(name)
        status[name] = {
            "model": MOCK_MODEL if name == "mock" else config.get_model_name(name),
            "needs_key": name != "mock",
            "key_configured": True if name == "mock" else key is not None,
            "key_preview": "" if name == "mock" else config.mask_key(key),
        }
    return status
