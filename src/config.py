"""Central configuration.

All settings come from environment variables (optionally loaded from a local
.env file). API keys are never hardcoded and never printed in full.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_DB_PATH = DATA_DIR / "email_assistant.db"
DB_PATH = DEFAULT_DB_PATH

SUPPORTED_PROVIDERS = ("mock", "gemini", "claude")

# Maps a provider name to the environment variable holding its API key.
KEY_ENV_VARS = {
    "gemini": "GEMINI_API_KEY",
    "claude": "ANTHROPIC_API_KEY",
}

DEFAULT_MODELS = {
    "gemini": "gemini-2.5-flash",
    "claude": "claude-haiku-5-5",
}

MODEL_ENV_VARS = {
    "gemini": "GEMINI_MODEL",
    "claude": "CLAUDE_MODEL",
}


def load_env() -> None:
    """Load variables from PROJECT_ROOT/.env if the file exists.

    Existing real environment variables take priority over .env values.
    """
    global DB_PATH
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    configured = os.getenv("EMAIL_ASSISTANT_DB", "").strip()
    if configured:
        candidate = Path(configured).expanduser()
        DB_PATH = candidate if candidate.is_absolute() else PROJECT_ROOT / candidate
    else:
        DB_PATH = DEFAULT_DB_PATH


def get_provider_name() -> str:
    """Return the configured provider name ('mock' if unset). Raises on typos."""
    load_env()
    name = os.getenv("LLM_PROVIDER", "mock").strip().lower()
    if name not in SUPPORTED_PROVIDERS:
        raise ValueError(
            f"Unknown LLM_PROVIDER '{name}'. Choose one of: {', '.join(SUPPORTED_PROVIDERS)}"
        )
    return name


def get_api_key(provider: str) -> str | None:
    """Return the API key for a provider, or None if missing/blank."""
    load_env()
    env_var = KEY_ENV_VARS.get(provider)
    if env_var is None:  # e.g. 'mock' needs no key
        return None
    value = os.getenv(env_var, "").strip()
    return value or None


def get_model_name(provider: str) -> str | None:
    """Return the model name for a provider (env override, else default)."""
    load_env()
    if provider not in DEFAULT_MODELS:
        return None
    return os.getenv(MODEL_ENV_VARS[provider], "").strip() or DEFAULT_MODELS[provider]


def mask_key(key: str | None) -> str:
    """Safe-to-display form of a key, e.g. 'AIza...x9Zk'. Never reveals the full key."""
    if not key:
        return "(not set)"
    if len(key) <= 8:
        return "*" * len(key)
    return f"{key[:4]}...{key[-4:]}"


# ---------------------------------------------------------------------------
# LLM call settings (Stage 4)
# ---------------------------------------------------------------------------

DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_MAX_RETRIES = 2


def get_timeout_seconds() -> float:
    """Per-request timeout in seconds (env LLM_TIMEOUT_SECONDS, 1-300)."""
    load_env()
    raw = os.getenv("LLM_TIMEOUT_SECONDS", "").strip()
    if not raw:
        return DEFAULT_TIMEOUT_SECONDS
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"LLM_TIMEOUT_SECONDS must be a number, got '{raw}'") from None
    if not 1 <= value <= 300:
        raise ValueError("LLM_TIMEOUT_SECONDS must be between 1 and 300")
    return value


def get_max_retries() -> int:
    """How many times to retry a failed call (env LLM_MAX_RETRIES, 0-5)."""
    load_env()
    raw = os.getenv("LLM_MAX_RETRIES", "").strip()
    if not raw:
        return DEFAULT_MAX_RETRIES
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"LLM_MAX_RETRIES must be a whole number, got '{raw}'") from None
    if not 0 <= value <= 5:
        raise ValueError("LLM_MAX_RETRIES must be between 0 and 5")
    return value
