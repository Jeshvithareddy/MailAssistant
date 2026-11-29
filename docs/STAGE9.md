# Stage 9: AI evaluation and optimization

## Existing evaluation pipeline

` scripts/run_evaluation.py ` analyzes the synthetic 112-email corpus using a dedicated evaluation database and calculates category/priority accuracy, precision, recall, F1, confusion matrices, confidence distribution, human-review statistics, and injection-email results. `--official` refuses mock and subset runs.

## New comparison utility

` scripts/compare_evaluations.py ` compares two or more existing `metrics.json` files. It preserves provider, model, prompt version, coverage, official status and the mock marker. It does not blend the source runs or invent metrics.

## Commands (PowerShell)

```powershell
.\.venv\Scripts\python.exe scripts\run_evaluation.py --provider mock
.\.venv\Scripts\python.exe scripts\run_evaluation.py --provider gemini --limit 10
.\.venv\Scripts\python.exe scripts\run_evaluation.py --provider gemini --official
.\.venv\Scripts\python.exe scripts\compare_evaluations.py reports\mock_mock-keyword-rules-v1\metrics.json reports\gemini_MODEL\metrics.json --out reports\comparison.md
```

A real evaluation sends synthetic, PII-redacted email content to the selected external provider and requires explicit confirmation unless `--yes` is passed. Never use `--yes` casually. Results from mock are pipeline checks, not AI performance. Results on synthetic data do not establish performance on real mail.
