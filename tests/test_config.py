import pytest

from src import config


@pytest.fixture(autouse=True)
def isolate_env(monkeypatch):
    """Stop .env on the developer's machine from affecting tests."""
    monkeypatch.setattr(config, "load_env", lambda: None)
    for var in ("LLM_PROVIDER", "GEMINI_API_KEY", "ANTHROPIC_API_KEY",
                "GEMINI_MODEL", "CLAUDE_MODEL"):
        monkeypatch.delenv(var, raising=False)


def test_default_provider_is_mock():
    assert config.get_provider_name() == "mock"


def test_provider_name_is_normalised(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "  Gemini ")
    assert config.get_provider_name() == "gemini"


def test_unknown_provider_raises(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "chatgpt")
    with pytest.raises(ValueError):
        config.get_provider_name()


def test_api_key_missing_and_blank_are_none(monkeypatch):
    assert config.get_api_key("gemini") is None
    monkeypatch.setenv("GEMINI_API_KEY", "   ")
    assert config.get_api_key("gemini") is None


def test_api_key_read_from_environment(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "abc123")
    assert config.get_api_key("gemini") == "abc123"


def test_mock_provider_needs_no_key():
    assert config.get_api_key("mock") is None


def test_model_default_and_override(monkeypatch):
    assert config.get_model_name("claude") == config.DEFAULT_MODELS["claude"]
    monkeypatch.setenv("GEMINI_MODEL", "my-model")
    assert config.get_model_name("gemini") == "my-model"


def test_mask_key_never_reveals_full_key():
    secret = "AIzaSyDUMMYKEY1234567890"
    masked = config.mask_key(secret)
    assert secret not in masked
    assert masked.startswith("AIza") and masked.endswith("7890")
    assert config.mask_key(None) == "(not set)"
    assert config.mask_key("short") == "*****"
