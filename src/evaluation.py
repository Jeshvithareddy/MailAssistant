"""Offline evaluation of AI predictions against the synthetic dataset's ground truth (Stage 5).

Pure functions: they take stored emails (ground truth) and stored analyses (predictions) and compute
metrics. Nothing here calls an LLM, and nothing is invented: if an email was not analysed it is
counted as "not analysed" and excluded from the metrics, never guessed.

Ground truth (Email.true_*) and predictions (Analysis.*) are kept in separate objects until the
final join in `build_frame`, where the columns are named `true_*` and `pred_*`.
"""
import math
from collections import Counter

import pandas as pd
from sklearn.metrics import accuracy_score, precision_recall_fscore_support

from src.constants import PRIORITY_LEVELS
from src.models import Analysis, Email

CONFIDENCE_BINS = [(0.0, 0.5), (0.5, 0.7), (0.7, 0.9), (0.9, 1.0)]   # last bin includes 1.0
PRIORITY_RANK = {p: i for i, p in enumerate(reversed(PRIORITY_LEVELS))}   # Low=0 ... Critical=3
MOCK_BANNER = ("MOCK RESULTS: produced by a rule-based keyword matcher, NOT an AI model. "
               "These numbers only prove the pipeline runs. Do not report them as AI performance.")


def build_frame(emails: list[Email], analyses: dict[str, Analysis]) -> pd.DataFrame:
    """One row per email that has ground truth. `analyses` maps email_id -> its Analysis (may be missing)."""
    rows = []
    for e in emails:
        if e.true_category is None:
            continue
        a = analyses.get(e.email_id)
        rows.append({
            "email_id": e.email_id,
            "true_category": e.true_category,
            "true_alt_category": e.true_alt_category,
            "true_priority": e.true_priority.value if e.true_priority else None,
            "true_needs_reply": e.true_needs_reply,
            "is_ambiguous": e.true_is_ambiguous,
            "is_injection": "injection" in e.tags,
            "analysed": a is not None,
            "pred_category": a.category if a else None,
            "pred_priority": a.priority.value if a else None,
            "pred_urgency": a.urgency_score if a else None,
            "pred_needs_reply": a.needs_reply if a else None,
            "pred_confidence": a.confidence if a else None,
            "needs_review": a.needs_review if a else None,
            "review_reasons": ";".join(a.review_reasons) if a else "",
            "injection_flag": a.injection_flag if a else None,
        })
    return pd.DataFrame(rows)


def _prf(y_true, y_pred, labels) -> dict:
    p, r, f, s = precision_recall_fscore_support(y_true, y_pred, labels=labels, zero_division=0)
    per_class = {lab: {"precision": float(p[i]), "recall": float(r[i]), "f1": float(f[i]), "support": int(s[i])}
                 for i, lab in enumerate(labels)}
    out = {"per_class": per_class}
    for avg in ("macro", "weighted"):
        pa, ra, fa, _ = precision_recall_fscore_support(y_true, y_pred, labels=labels, average=avg, zero_division=0)
        out[avg] = {"precision": float(pa), "recall": float(ra), "f1": float(fa)}
    return out


def _confusion(y_true, y_pred, labels) -> dict:
    index = {lab: i for i, lab in enumerate(labels)}
    matrix = [[0] * len(labels) for _ in labels]          # rows = true, columns = predicted
    for t, p in zip(y_true, y_pred):
        matrix[index[t]][index[p]] += 1
    return {"labels": list(labels), "matrix": matrix}


def confusion_frame(conf: dict) -> pd.DataFrame:
    return pd.DataFrame(conf["matrix"], index=[f"true: {l}" for l in conf["labels"]],
                        columns=[f"pred: {l}" for l in conf["labels"]])


def _safe_mean(values) -> float | None:
    values = [v for v in values if v is not None and not (isinstance(v, float) and math.isnan(v))]
    return float(sum(values) / len(values)) if values else None


def compute_metrics(df: pd.DataFrame) -> dict:
    total = int(len(df))
    done = df[df["analysed"]].copy()
    n = int(len(done))
    metrics: dict = {"coverage": {"emails_with_ground_truth": total, "analysed": n, "not_analysed": total - n}}
    if n == 0:
        metrics["note"] = "No analysed emails: no metrics can be computed."
        return metrics

    # ---- category ----
    y_true, y_pred = done["true_category"].tolist(), done["pred_category"].tolist()
    correct = done["true_category"] == done["pred_category"]
    lenient = correct | (done["is_ambiguous"] & (done["true_alt_category"].notna()) &
                         (done["pred_category"] == done["true_alt_category"]))
    labels = [c for c in dict.fromkeys(y_true + y_pred)]       # only labels that occur (no 0-support padding)
    cat = _prf(y_true, y_pred, labels)
    cat.update({
        "accuracy_strict": float(accuracy_score(y_true, y_pred)),
        "accuracy_lenient_ambiguous": float(lenient.mean()),
        "correct": int(correct.sum()), "total": n,
        "accuracy_non_ambiguous": _safe_mean(correct[~done["is_ambiguous"]].astype(float).tolist()),
        "accuracy_ambiguous": _safe_mean(correct[done["is_ambiguous"]].astype(float).tolist()),
        "confusion": _confusion(y_true, y_pred, labels),
    })
    metrics["category"] = cat

    # ---- priority ----
    pdone = done[done["true_priority"].notna()]
    if len(pdone):
        pt, pp = pdone["true_priority"].tolist(), pdone["pred_priority"].tolist()
        diffs = [abs(PRIORITY_RANK[a] - PRIORITY_RANK[b]) for a, b in zip(pt, pp)]
        pri = _prf(pt, pp, list(PRIORITY_LEVELS))
        pri.update({
            "accuracy": float(accuracy_score(pt, pp)),
            "within_one_level": float(sum(d <= 1 for d in diffs) / len(diffs)),
            "mean_abs_level_error": float(sum(diffs) / len(diffs)),
            "total": int(len(pdone)),
            "confusion": _confusion(pt, pp, list(PRIORITY_LEVELS)),
        })
        metrics["priority"] = pri

    # ---- needs_reply (positive class = needs a reply) ----
    rdone = done[done["true_needs_reply"].notna() & done["pred_needs_reply"].notna()]
    if len(rdone):
        rt = rdone["true_needs_reply"].astype(bool).tolist()
        rp = rdone["pred_needs_reply"].astype(bool).tolist()
        p, r, f, _ = precision_recall_fscore_support(rt, rp, labels=[True], zero_division=0)
        metrics["needs_reply"] = {"accuracy": float(accuracy_score(rt, rp)), "precision": float(p[0]),
                                  "recall": float(r[0]), "f1": float(f[0]), "total": int(len(rdone))}

    # ---- confidence distribution ----
    conf = done["pred_confidence"].astype(float)
    bins = []
    for i, (lo, hi) in enumerate(CONFIDENCE_BINS):
        last = i == len(CONFIDENCE_BINS) - 1
        mask = (conf >= lo) & ((conf <= hi) if last else (conf < hi))
        count = int(mask.sum())
        bins.append({"range": f"{lo:.1f}-{hi:.1f}", "count": count,
                     "accuracy": float(correct[mask].mean()) if count else None,
                     "mean_confidence": float(conf[mask].mean()) if count else None})
    metrics["confidence"] = {
        "mean": float(conf.mean()), "median": float(conf.median()), "min": float(conf.min()), "max": float(conf.max()),
        "mean_when_correct": _safe_mean(conf[correct].tolist()),
        "mean_when_wrong": _safe_mean(conf[~correct].tolist()),
        "bins": bins,
    }

    # ---- human review ----
    review = done["needs_review"].astype(bool)
    wrong = ~correct
    reasons = Counter(r for rs in done["review_reasons"] for r in rs.split(";") if r)
    flagged = int(review.sum())
    metrics["human_review"] = {
        "review_rate": float(review.mean()), "flagged": flagged, "total": n,
        "reasons": dict(reasons),
        "category_errors": int(wrong.sum()),
        "errors_flagged_for_review": int((wrong & review).sum()),
        "share_of_errors_caught": float((wrong & review).sum() / wrong.sum()) if wrong.sum() else None,
        "share_of_flags_that_were_errors": float((wrong & review).sum() / flagged) if flagged else None,
    }

    # ---- injection emails ----
    inj = done[done["is_injection"]]
    metrics["injection_emails"] = {
        "total": int(len(inj)),
        "flagged_by_scanner": int(inj["injection_flag"].astype(bool).sum()) if len(inj) else 0,
        "classified_correctly": int((inj["true_category"] == inj["pred_category"]).sum()) if len(inj) else 0,
    }
    return metrics


def _pct(x) -> str:
    return "n/a" if x is None else f"{100 * x:.1f}%"


def render_markdown(metrics: dict, meta: dict) -> str:
    """A readable report. `meta`: provider, model, prompt_version, is_mock, official, generated_at, limit."""
    out = ["# Email analysis: offline evaluation", ""]
    if meta.get("is_mock"):
        out += [f"> **{MOCK_BANNER}**", ""]
    status = ("OFFICIAL RUN" if meta.get("official") else
              "NOT official (exploratory run: mock provider, subset, or not requested as official)")
    out += [f"- Status: **{status}**",
            f"- Provider / model: `{meta.get('provider')}` / `{meta.get('model')}`",
            f"- Prompt version: `{meta.get('prompt_version')}`",
            f"- Generated: {meta.get('generated_at')}",
            f"- Dataset: synthetic emails with hand-written ground truth (no real data)", ""]
    cov = metrics["coverage"]
    out += [f"Emails with ground truth: {cov['emails_with_ground_truth']}; analysed: {cov['analysed']}; "
            f"not analysed (failed or skipped): {cov['not_analysed']}. Metrics use analysed emails only.", ""]
    if "category" not in metrics:
        return "\n".join(out + [metrics.get("note", "")])

    c = metrics["category"]
    out += ["## Category classification", "",
            f"- Accuracy (strict): **{_pct(c['accuracy_strict'])}** ({c['correct']}/{c['total']})",
            f"- Accuracy (lenient, ambiguous emails also accept the alternative label): {_pct(c['accuracy_lenient_ambiguous'])}",
            f"- Accuracy on non-ambiguous / ambiguous emails: {_pct(c['accuracy_non_ambiguous'])} / {_pct(c['accuracy_ambiguous'])}",
            f"- Macro precision / recall / F1: {_pct(c['macro']['precision'])} / {_pct(c['macro']['recall'])} / {_pct(c['macro']['f1'])}",
            f"- Weighted precision / recall / F1: {_pct(c['weighted']['precision'])} / {_pct(c['weighted']['recall'])} / {_pct(c['weighted']['f1'])}",
            "", "| Category | Precision | Recall | F1 | Support |", "|---|---|---|---|---|"]
    for lab, v in c["per_class"].items():
        out.append(f"| {lab} | {_pct(v['precision'])} | {_pct(v['recall'])} | {_pct(v['f1'])} | {v['support']} |")

    if "priority" in metrics:
        p = metrics["priority"]
        out += ["", "## Priority prediction (urgency score converted with the documented thresholds)", "",
                f"- Exact accuracy: **{_pct(p['accuracy'])}**; within one level: {_pct(p['within_one_level'])}; "
                f"mean absolute level error: {p['mean_abs_level_error']:.2f}",
                f"- Macro F1: {_pct(p['macro']['f1'])}", "",
                "| Priority | Precision | Recall | F1 | Support |", "|---|---|---|---|---|"]
        for lab, v in p["per_class"].items():
            out.append(f"| {lab} | {_pct(v['precision'])} | {_pct(v['recall'])} | {_pct(v['f1'])} | {v['support']} |")

    if "needs_reply" in metrics:
        r = metrics["needs_reply"]
        out += ["", "## Needs-reply detection", "",
                f"- Accuracy {_pct(r['accuracy'])}; precision {_pct(r['precision'])}; recall {_pct(r['recall'])}; F1 {_pct(r['f1'])}"]

    k = metrics["confidence"]
    out += ["", "## Confidence distribution", "",
            f"- Mean {k['mean']:.2f}, median {k['median']:.2f}, range {k['min']:.2f}-{k['max']:.2f}",
            f"- Mean confidence when correct: {k['mean_when_correct'] if k['mean_when_correct'] is None else round(k['mean_when_correct'], 2)}; "
            f"when wrong: {k['mean_when_wrong'] if k['mean_when_wrong'] is None else round(k['mean_when_wrong'], 2)}",
            "", "| Confidence | Emails | Accuracy in bin | Mean confidence |", "|---|---|---|---|"]
    for b in k["bins"]:
        mc = "n/a" if b["mean_confidence"] is None else f"{b['mean_confidence']:.2f}"
        out.append(f"| {b['range']} | {b['count']} | {_pct(b['accuracy'])} | {mc} |")
    out += ["", "A well-calibrated model has accuracy close to mean confidence in each bin. "
                "LLM self-reported confidence is usually NOT well calibrated; compare the two columns."]

    h = metrics["human_review"]
    out += ["", "## Human-review recommendations", "",
            f"- Review rate: **{_pct(h['review_rate'])}** ({h['flagged']}/{h['total']})",
            f"- Reasons: {h['reasons'] or 'none'}",
            f"- Category errors: {h['category_errors']}; of these flagged for review: {h['errors_flagged_for_review']} "
            f"({_pct(h['share_of_errors_caught'])})",
            f"- Share of flagged emails that really were errors: {_pct(h['share_of_flags_that_were_errors'])}"]

    i = metrics["injection_emails"]
    out += ["", "## Prompt-injection emails in the dataset", "",
            f"- {i['total']} emails; flagged by the scanner: {i['flagged_by_scanner']}; "
            f"classified into the correct category: {i['classified_correctly']}"]
    out += ["", "## Limits", "",
            "- 112 synthetic emails written for this project: results do not predict performance on real mail.",
            "- Ground-truth labels were written by the project author; ambiguous emails have more than one defensible label.",
            "- Metrics from one run on one provider; LLM output can vary between runs."]
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------
# Glue used by scripts/run_evaluation.py (kept here so it can be tested)
# --------------------------------------------------------------------------

def evaluate_stored(repos, provider, model: str, prompt_version: str, limit: int | None = None) -> pd.DataFrame:
    """Join stored ground truth with the stored analysis made by exactly this provider/model/prompt."""
    emails = [e for e in repos.emails.list_emails() if e.true_category is not None]
    if limit is not None:
        emails = emails[:limit]
    analyses = {}
    for e in emails:
        found = repos.analyses.find(e.email_id, provider, model, prompt_version)
        if found:
            analyses[e.email_id] = found
    return build_frame(emails, analyses)


def write_reports(out_dir, df: pd.DataFrame, metrics: dict, meta: dict) -> list:
    """Write predictions.csv, metrics.json, report.md and confusion CSVs. Returns the paths written."""
    import json
    from pathlib import Path

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written = []

    def save(name, writer):
        path = out / name
        writer(path)
        written.append(path)

    save("predictions.csv", lambda p: df.to_csv(p, index=False, encoding="utf-8-sig"))
    save("metrics.json", lambda p: p.write_text(json.dumps({"meta": meta, "metrics": metrics}, indent=2),
                                                 encoding="utf-8"))
    save("report.md", lambda p: p.write_text(render_markdown(metrics, meta), encoding="utf-8"))
    if "category" in metrics:
        save("confusion_category.csv", lambda p: confusion_frame(metrics["category"]["confusion"]).to_csv(p, encoding="utf-8-sig"))
    if "priority" in metrics:
        save("confusion_priority.csv", lambda p: confusion_frame(metrics["priority"]["confusion"]).to_csv(p, encoding="utf-8-sig"))
    return written
