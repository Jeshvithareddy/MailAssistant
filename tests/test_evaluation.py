import json

import pandas as pd
import pytest

from src.analyzer import EmailAnalyzer
from src.evaluation import (MOCK_BANNER, build_frame, compute_metrics, confusion_frame, evaluate_stored,
                            render_markdown, write_reports)
from src.llm import MockProvider
from src.models import Analysis, Email
from src.prompts import PROMPT_VERSION
from tests.analysis_helpers import ScriptedProvider, good_reply


def email(i, true_cat, true_pri="Low", reply=False, ambiguous=False, alt=None, tags=()):
    return Email(email_id=f"EM{i:03d}", sender="a@b.example", subject="s", body="b", received_at="2026-11-02 09:00",
                 true_category=true_cat, true_priority=true_pri, true_needs_reply=reply,
                 true_is_ambiguous=ambiguous, true_alt_category=alt, tags=list(tags))


def analysis(i, cat, urgency=10, priority="Low", conf=0.9, review=False, reasons=(), reply=False, inj=False):
    return Analysis(email_id=f"EM{i:03d}", category=cat, urgency_score=urgency, priority=priority, sentiment="Neutral",
                    summary="s", intent="i", urgency_reason="u", reason="r", needs_reply=reply, confidence=conf,
                    needs_review=review, review_reasons=list(reasons), provider="mock", model="m", injection_flag=inj)


@pytest.fixture
def frame():
    emails = [
        email(1, "Academic", "High", True), email(2, "Academic", "Low"), email(3, "Financial", "Critical", True),
        email(4, "Financial", "Medium"), email(5, "Social", "Low", ambiguous=True, alt="Personal"),
        email(6, "Spam / Suspicious", "Low", tags=["spam", "injection"]), email(7, "Other", "Low"),
    ]
    analyses = {
        "EM001": analysis(1, "Academic", 70, "High", 0.9, reply=True),            # correct
        "EM002": analysis(2, "Financial", 40, "Medium", 0.55, True, ["low_confidence"]),   # wrong, flagged; priority off by one
        "EM003": analysis(3, "Financial", 90, "Critical", 0.95, reply=True),      # correct
        "EM004": analysis(4, "Academic", 50, "Medium", 0.85),                      # wrong, not flagged
        "EM005": analysis(5, "Personal", 10, "Low", 0.6, True, ["low_confidence"]),  # alt label (lenient only)
        "EM006": analysis(6, "Spam / Suspicious", 0, "Low", 0.99, True, ["injection_suspected"], inj=True),
        # EM007 not analysed
    }
    return build_frame(emails, analyses)


def test_frame_keeps_truth_and_prediction_in_separate_columns(frame):
    assert {"true_category", "pred_category", "true_priority", "pred_priority"} <= set(frame.columns)
    assert frame.loc[frame.email_id == "EM007", "analysed"].item() is False or not frame.loc[frame.email_id == "EM007", "analysed"].item()
    assert pd.isna(frame.loc[frame.email_id == "EM007", "pred_category"].item())


def test_emails_without_ground_truth_are_excluded():
    e = Email(email_id="EM001", sender="a@b.example", subject="s", body="b", received_at="2026-11-02 09:00")
    assert len(build_frame([e], {})) == 0


def test_category_metrics_match_hand_calculation(frame):
    m = compute_metrics(frame)
    assert m["coverage"] == {"emails_with_ground_truth": 7, "analysed": 6, "not_analysed": 1}
    c = m["category"]
    assert c["correct"] == 3 and c["total"] == 6 and c["accuracy_strict"] == pytest.approx(0.5)
    assert c["accuracy_lenient_ambiguous"] == pytest.approx(4 / 6)
    assert c["per_class"]["Academic"] == {"precision": 0.5, "recall": 0.5, "f1": 0.5, "support": 2}
    assert c["per_class"]["Financial"]["precision"] == pytest.approx(0.5)
    assert c["per_class"]["Financial"]["recall"] == pytest.approx(0.5)
    assert c["per_class"]["Social"]["recall"] == 0 and c["per_class"]["Social"]["precision"] == 0
    assert c["per_class"]["Spam / Suspicious"]["f1"] == 1.0
    assert "Other" not in c["per_class"]                                 # not analysed -> not scored
    assert c["accuracy_ambiguous"] == 0.0 and c["accuracy_non_ambiguous"] == pytest.approx(3 / 5)


def test_confusion_matrix_counts(frame):
    conf = compute_metrics(frame)["category"]["confusion"]
    labels, matrix = conf["labels"], conf["matrix"]
    assert sum(map(sum, matrix)) == 6
    assert matrix[labels.index("Academic")][labels.index("Financial")] == 1
    df = confusion_frame(conf)
    assert df.loc["true: Financial", "pred: Academic"] == 1


def test_priority_metrics(frame):
    p = compute_metrics(frame)["priority"]
    assert p["accuracy"] == pytest.approx(5 / 6) and p["total"] == 6
    assert p["within_one_level"] == 1.0
    assert p["mean_abs_level_error"] == pytest.approx(1 / 6)
    assert p["per_class"]["Critical"]["recall"] == 1.0 and p["per_class"]["High"]["support"] == 1
    assert p["per_class"]["Low"]["recall"] == pytest.approx(2 / 3) and p["per_class"]["Medium"]["precision"] == 0.5
    assert set(p["confusion"]["labels"]) == {"Critical", "High", "Medium", "Low"}


def test_needs_reply_metrics(frame):
    r = compute_metrics(frame)["needs_reply"]
    assert r["total"] == 6 and r["recall"] == 1.0 and r["precision"] == pytest.approx(2 / 2)


def test_confidence_distribution_and_calibration_columns(frame):
    k = compute_metrics(frame)["confidence"]
    assert sum(b["count"] for b in k["bins"]) == 6
    bins = {b["range"]: b for b in k["bins"]}
    assert bins["0.5-0.7"]["count"] == 2 and bins["0.9-1.0"]["count"] == 3
    assert bins["0.0-0.5"]["count"] == 0 and bins["0.0-0.5"]["accuracy"] is None
    assert k["mean_when_wrong"] < k["mean_when_correct"]


def test_confidence_of_exactly_one_lands_in_the_top_bin():
    df = build_frame([email(1, "Academic")], {"EM001": analysis(1, "Academic", conf=1.0)})
    assert compute_metrics(df)["confidence"]["bins"][-1]["count"] == 1


def test_review_rate_and_error_catching(frame):
    h = compute_metrics(frame)["human_review"]
    assert h["review_rate"] == pytest.approx(3 / 6) and h["flagged"] == 3
    assert h["reasons"] == {"low_confidence": 2, "injection_suspected": 1}
    assert h["category_errors"] == 3 and h["errors_flagged_for_review"] == 2
    assert h["share_of_errors_caught"] == pytest.approx(2 / 3)
    assert h["share_of_flags_that_were_errors"] == pytest.approx(2 / 3)


def test_injection_email_summary(frame):
    assert compute_metrics(frame)["injection_emails"] == {"total": 1, "flagged_by_scanner": 1, "classified_correctly": 1}


def test_no_analyses_means_no_invented_metrics():
    df = build_frame([email(1, "Academic")], {})
    m = compute_metrics(df)
    assert m["coverage"]["analysed"] == 0 and "category" not in m and "note" in m
    assert "No analysed emails" in render_markdown(m, {"provider": "x"})


def test_perfect_predictions_give_perfect_scores():
    emails = [email(1, "Academic", "High"), email(2, "Financial", "Low")]
    analyses = {"EM001": analysis(1, "Academic", 70, "High"), "EM002": analysis(2, "Financial", 5, "Low")}
    m = compute_metrics(build_frame(emails, analyses))
    assert m["category"]["accuracy_strict"] == 1.0 and m["category"]["macro"]["f1"] == 1.0
    assert m["priority"]["accuracy"] == 1.0


def test_metrics_are_deterministic_and_json_serialisable(frame):
    a, b = compute_metrics(frame), compute_metrics(frame)
    assert a == b
    json.dumps(a)


def test_mock_report_is_stamped_and_never_official(frame):
    text = render_markdown(compute_metrics(frame), {"provider": "mock", "model": "m", "prompt_version": "v",
                                                    "is_mock": True, "official": False, "generated_at": "now"})
    assert MOCK_BANNER in text and "NOT official" in text


def test_real_report_has_no_mock_banner(frame):
    text = render_markdown(compute_metrics(frame), {"provider": "gemini", "model": "g", "prompt_version": "v",
                                                    "is_mock": False, "official": True, "generated_at": "now"})
    assert "MOCK RESULTS" not in text and "OFFICIAL RUN" in text and "Limits" in text


def test_end_to_end_evaluation_from_the_database(repos):
    for i, cat in enumerate(["Academic", "Financial", "Social"], 1):
        repos.emails.add(Email(email_id=f"EM{i:03d}", sender="a@b.example", subject="s", body="b",
                               received_at="2026-11-02 09:00", true_category=cat, true_priority="Low",
                               true_needs_reply=False))
    provider = ScriptedProvider([good_reply(category="Academic", urgency_score=5)])
    EmailAnalyzer(repos, provider).analyze_batch()
    df = evaluate_stored(repos, provider.name, provider.model, PROMPT_VERSION)
    m = compute_metrics(df)
    assert m["category"]["correct"] == 1 and m["category"]["total"] == 3
    # an analysis by a different model must not leak into this evaluation
    other = ScriptedProvider([good_reply(category="Financial")], model="other")
    EmailAnalyzer(repos, other).analyze_batch()
    assert compute_metrics(evaluate_stored(repos, provider.name, provider.model, PROMPT_VERSION))["category"]["correct"] == 1
    assert len(evaluate_stored(repos, provider.name, provider.model, PROMPT_VERSION, limit=2)) == 2


def test_write_reports_creates_all_files(tmp_path, frame):
    m = compute_metrics(frame)
    paths = write_reports(tmp_path / "out", frame, m, {"provider": "mock", "is_mock": True})
    names = {p.name for p in paths}
    assert names == {"predictions.csv", "metrics.json", "report.md", "confusion_category.csv", "confusion_priority.csv"}
    assert json.loads((tmp_path / "out" / "metrics.json").read_text(encoding="utf-8"))["meta"]["is_mock"] is True


def test_mock_evaluation_script_runs_offline_and_refuses_official_mock(tmp_path, capsys, monkeypatch):
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("run_evaluation", Path(__file__).resolve().parent.parent / "scripts" / "run_evaluation.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    args = ["--provider", "mock", "--db", str(tmp_path / "e.db"), "--out", str(tmp_path / "rep")]
    assert mod.main(args + ["--limit", "10"]) == 0
    out = capsys.readouterr().out
    assert "MOCK RESULTS" in out
    report = next((tmp_path / "rep").rglob("report.md")).read_text(encoding="utf-8")
    assert MOCK_BANNER in report
    assert mod.main(args + ["--official"]) == 2
    assert "--official needs a real provider" in capsys.readouterr().out
