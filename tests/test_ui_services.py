import pandas as pd

from src.models import AppSettings
from src.ui.exporters import neutralize_cell, dataframe_csv
from src.ui.services import AppServices


def test_stage7_migration_and_email_read_state(tmp_path):
    services = AppServices.open(tmp_path / "ui.db")
    assert services.repos.db.schema_version() == 4
    services.ensure_demo_data()
    email = services.repos.emails.list_emails()[0]
    assert services.repos.email_state.is_read(email.email_id) is False
    services.mark_read(email.email_id, True)
    assert services.repos.email_state.is_read(email.email_id) is True
    services.mark_read(email.email_id, False)
    assert services.repos.email_state.is_read(email.email_id) is False


def test_stage7_settings_persist_provider_model_and_user_name(tmp_path):
    services = AppServices.open(tmp_path / "settings.db")
    settings = AppSettings(provider_name="mock", user_name="Jazz", gemini_model="gemini-test")
    services.save_settings(settings)
    loaded = services.settings()
    assert loaded.provider_name == "mock"
    assert loaded.user_name == "Jazz"
    assert loaded.gemini_model == "gemini-test"


def test_csv_formula_injection_is_neutralized():
    assert neutralize_cell("=1+1") == "'=1+1"
    assert neutralize_cell("  @SUM(A1:A2)") == "'  @SUM(A1:A2)"
    assert neutralize_cell("normal text") == "normal text"
    result = dataframe_csv(pd.DataFrame({"subject": ["=cmd|'/C calc'", "hello"]}))
    assert b"'=cmd" in result


def test_email_rows_returns_readable_dataframe(tmp_path):
    services = AppServices.open(tmp_path / "rows.db")
    services.ensure_demo_data()
    frame = services.email_rows()
    assert len(frame) == 112
    assert {"email_id", "subject", "status", "read"}.issubset(frame.columns)
