from scripts.provider_diagnostics import build_diagnostics


def test_provider_diagnostics_never_performs_network_call(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    result = build_diagnostics()
    assert result["selected_provider"] == "mock"
    assert result["network_call_performed"] is False
    assert result["selected_ready"] is True
    assert "key_preview" not in str(result)


def test_live_provider_reports_missing_key_without_exposing_secret(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    result = build_diagnostics("gemini")
    assert result["selected_ready"] is False
    assert result["providers"]["gemini"]["api_key_configured"] is False
