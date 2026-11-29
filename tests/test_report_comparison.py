import json

import pytest

from src.report_comparison import EvaluationReportError, compare_reports, render_comparison_markdown


def _write(path, provider, model, *, mock=False, accuracy=0.5):
    payload = {"meta": {"provider": provider, "model": model, "prompt_version": "v1",
                        "generated_at": f"2026-01-01T00:00:{len(model):02d}", "official": not mock,
                        "is_mock": mock},
               "metrics": {"coverage": {"analysed": 10, "not_analysed": 0},
                           "category": {"accuracy_strict": accuracy, "macro": {"f1": accuracy}},
                           "priority": {"accuracy": accuracy, "macro": {"f1": accuracy}},
                           "confidence": {"mean": 0.7}, "human_review": {"review_rate": 0.2}}}
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_compare_runs_keeps_mock_label_and_metrics(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    _write(a, "mock", "mock-v1", mock=True, accuracy=0.3)
    _write(b, "gemini", "gemini-v1", accuracy=0.8)
    rows = compare_reports([a, b])
    assert rows[0]["is_mock"] is True
    assert rows[1]["category_accuracy"] == 0.8
    assert "NOT AI performance" in render_comparison_markdown(rows)


def test_comparison_requires_two_valid_distinct_reports(tmp_path):
    a = tmp_path / "a.json"
    _write(a, "mock", "mock-v1", mock=True)
    with pytest.raises(EvaluationReportError):
        compare_reports([a])
    with pytest.raises(EvaluationReportError):
        compare_reports([a, a])


def test_invalid_report_is_rejected(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    with pytest.raises(EvaluationReportError):
        compare_reports([bad, bad])
