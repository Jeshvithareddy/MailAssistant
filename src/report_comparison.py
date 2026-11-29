"""Load and compare completed evaluation report JSON files without mixing runs silently."""
from __future__ import annotations

import json
from pathlib import Path


class EvaluationReportError(ValueError):
    pass


def load_evaluation_report(path: str | Path) -> dict:
    report_path = Path(path)
    try:
        payload = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvaluationReportError(f"Cannot read evaluation report {report_path}: {exc}") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("meta"), dict) or not isinstance(payload.get("metrics"), dict):
        raise EvaluationReportError(f"{report_path} is not a supported evaluation metrics.json file")
    meta, metrics = payload["meta"], payload["metrics"]
    for key in ("provider", "model"):
        if not isinstance(meta.get(key), str) or not meta[key].strip():
            raise EvaluationReportError(f"{report_path}: missing meta.{key}")
    return payload


def compare_reports(paths: list[str | Path]) -> list[dict]:
    """Return comparable summary rows. Mock runs remain visibly marked as mock."""
    if len(paths) < 2:
        raise EvaluationReportError("Provide at least two metrics.json files to compare")
    rows = []
    seen = set()
    for path in paths:
        report = load_evaluation_report(path)
        meta, metrics = report["meta"], report["metrics"]
        identity = (meta.get("provider"), meta.get("model"), meta.get("prompt_version"), meta.get("generated_at"))
        if identity in seen:
            raise EvaluationReportError(f"Duplicate evaluation run supplied: {identity}")
        seen.add(identity)
        category = metrics.get("category", {})
        priority = metrics.get("priority", {})
        confidence = metrics.get("confidence", {})
        coverage = metrics.get("coverage", {})
        rows.append({
            "provider": meta["provider"], "model": meta["model"],
            "prompt_version": meta.get("prompt_version", ""),
            "generated_at": meta.get("generated_at", ""),
            "official": bool(meta.get("official", False)),
            "is_mock": bool(meta.get("is_mock", meta.get("provider") == "mock")),
            "analysed": coverage.get("analysed", 0),
            "not_analysed": coverage.get("not_analysed", 0),
            "category_accuracy": category.get("accuracy_strict"),
            "category_macro_f1": (category.get("macro") or {}).get("f1"),
            "priority_accuracy": priority.get("accuracy"),
            "priority_macro_f1": (priority.get("macro") or {}).get("f1"),
            "mean_confidence": confidence.get("mean"),
            "review_rate": (metrics.get("human_review") or {}).get("review_rate"),
        })
    return rows


def render_comparison_markdown(rows: list[dict]) -> str:
    columns = ["provider", "model", "official", "is_mock", "analysed", "not_analysed",
               "category_accuracy", "category_macro_f1", "priority_accuracy", "priority_macro_f1",
               "mean_confidence", "review_rate"]
    lines = ["# Evaluation run comparison", "",
             "> Mock results are pipeline checks, NOT AI performance. Do not compare them as model-quality evidence.", "",
             "| " + " | ".join(columns) + " |", "|" + "|".join(["---"] * len(columns)) + "|"]
    for row in rows:
        cells = []
        for key in columns:
            value = row.get(key)
            if isinstance(value, float):
                value = f"{value:.4f}"
            elif value is None:
                value = "n/a"
            else:
                value = str(value).replace("|", "\\|")
            cells.append(value)
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "Interpretation must consider coverage, dataset size, prompt version, provider/model, and whether a run is official.", ""]
    return "\n".join(lines)
