import pytest

from src import config
from src.exceptions import LLMConfigError
from src.llm import ClaudeProvider, GeminiProvider, MockProvider, get_provider, provider_status


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    monkeypatch.setattr(config, "load_env", lambda: None)
    for var in ("LLM_PROVIDER", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_MODEL", "CLAUDE_MODEL",
                "LLM_TIMEOUT_SECONDS", "LLM_MAX_RETRIES"):
        monkeypatch.delenv(var, raising=False)


# ---------- factory ----------

def test_default_provider_is_mock():
    assert isinstance(get_provider(), MockProvider)


def test_provider_chosen_by_env(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "k-gemini")
    assert isinstance(get_provider(), GeminiProvider)
    monkeypatch.setenv("LLM_PROVIDER", "claude")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k-claude")
    assert isinstance(get_provider(), ClaudeProvider)


def test_explicit_name_overrides_env(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    assert isinstance(get_provider("mock"), MockProvider)
    assert isinstance(get_provider(" MOCK "), MockProvider)


def test_unknown_provider_name():
    with pytest.raises(LLMConfigError, match="Unknown provider"):
        get_provider("chatgpt")


@pytest.mark.parametrize("name,var", [("gemini", "GEMINI_API_KEY"), ("claude", "ANTHROPIC_API_KEY")])
def test_missing_key_is_a_clear_config_error(name, var):
    with pytest.raises(LLMConfigError, match=var):
        get_provider(name)


def test_blank_key_counts_as_missing(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "   ")
    with pytest.raises(LLMConfigError):
        get_provider("gemini")


def test_settings_flow_into_provider(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("GEMINI_MODEL", "my-gemini")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "45")
    monkeypatch.setenv("LLM_MAX_RETRIES", "4")
    p = get_provider("gemini")
    assert (p.model, p.timeout_seconds, p.max_retries) == ("my-gemini", 45.0, 4)


def test_overrides_win_over_config(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    p = get_provider("claude", model="claude-x", max_retries=0, timeout_seconds=5)
    assert (p.model, p.max_retries, p.timeout_seconds) == ("claude-x", 0, 5)


def test_redaction_defaults_secure_and_switchable(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    assert get_provider("gemini").redact_pii is True
    assert get_provider("gemini", redact_pii=False).redact_pii is False
    assert get_provider("mock").redact_pii is False


def test_providers_are_interchangeable_through_the_interface(monkeypatch):
    from src.llm import LLMProvider
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    for name in ("mock", "gemini", "claude"):
        p = get_provider(name)
        assert isinstance(p, LLMProvider) and callable(p.generate) and p.model


def test_provider_status_never_exposes_keys(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSECRETSECRETSECRET1234")
    status = provider_status()
    flat = repr(status)
    assert "AIzaSECRETSECRETSECRET1234" not in flat
    assert status["gemini"]["key_configured"] and status["gemini"]["key_preview"] == "AIza...1234"
    assert not status["claude"]["key_configured"] and status["mock"]["key_configured"]


# ---------- config: timeout and retries ----------

def test_timeout_and_retry_defaults():
    assert config.get_timeout_seconds() == 30.0 and config.get_max_retries() == 2


@pytest.mark.parametrize("raw,expected", [("1", 1.0), ("12.5", 12.5), ("300", 300.0)])
def test_timeout_valid(monkeypatch, raw, expected):
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", raw)
    assert config.get_timeout_seconds() == expected


@pytest.mark.parametrize("raw", ["0", "0.5", "301", "abc", "-5"])
def test_timeout_invalid(monkeypatch, raw):
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", raw)
    with pytest.raises(ValueError):
        config.get_timeout_seconds()


@pytest.mark.parametrize("raw,expected", [("0", 0), ("3", 3), ("5", 5)])
def test_retries_valid(monkeypatch, raw, expected):
    monkeypatch.setenv("LLM_MAX_RETRIES", raw)
    assert config.get_max_retries() == expected


@pytest.mark.parametrize("raw", ["-1", "6", "two", "1.5"])
def test_retries_invalid(monkeypatch, raw):
    monkeypatch.setenv("LLM_MAX_RETRIES", raw)
    with pytest.raises(ValueError):
        config.get_max_retries()
