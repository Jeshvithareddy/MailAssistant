import importlib.util
from pathlib import Path


def load():
    path = Path(__file__).resolve().parent.parent / "scripts" / "draft_demo.py"
    spec = importlib.util.spec_from_file_location("draft_demo", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_demo_runs_offline_with_the_mock_and_shows_the_revocation_rule(tmp_path, capsys):
    assert load().main(["EM002", "--db", str(tmp_path / "d.db"), "--tone", "Formal"]) == 0
    out = capsys.readouterr().out
    assert "[MOCK DRAFT - not written by an AI]" in out and "Nothing was sent" in out
    assert "approval is withdrawn" in out and "Approvals revoked for this draft: 1" in out


def test_demo_reports_unknown_email(tmp_path, capsys):
    assert load().main(["NOPE", "--db", str(tmp_path / "d.db")]) == 2
    assert "ERROR" in capsys.readouterr().out
