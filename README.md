# Email AI Assistant

A modular email-analysis and reply-drafting project built with Python, SQLite, Pydantic, Streamlit and pluggable LLM providers. The included corpus is synthetic; it does not connect to a real mailbox and it never sends email.

## Current capabilities

- Import and validate a 112-email synthetic dataset with ground-truth labels.
- Classify email category, urgency/priority, sentiment, intent, reply requirement, actions and important dates.
- Detect prompt-injection indicators and redact common PII before external provider calls when redaction is enabled.
- Generate and revise reply drafts in multiple tones; keep append-only version history and human approval/rejection records.
- Run the Streamlit workspace: Dashboard, Inbox, AI Analysis, Draft Assistant, Analytics and Settings.
- Store read/unread state separately from imported email and ground truth.
- Export analytics and draft history to CSV with spreadsheet formula-injection neutralization.

## Setup (Windows PowerShell)

```powershell
cd C:\ProjectS\email-ai-assistant
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q -W error
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Streamlit 1.36 or newer is required for `st.navigation`. The project was prepared against the user's reported Streamlit 1.67 environment, but the real browser UI still needs to be launched and checked on that machine.

## Provider safety

- `mock` is the default and is a rule-based demonstration provider, not an AI model.
- Gemini and Claude require their API keys in `.env` (`GEMINI_API_KEY` and `ANTHROPIC_API_KEY`). Never commit `.env`.
- The Settings page shows only whether a key is configured; it does not display key contents.
- External analysis and draft generation require an explicit per-action confirmation. PII redaction is on by default and its state is shown before confirmation.
- No email send, schedule, archive or delete workflow is implemented.
- Mock evaluation values are not AI performance and must not be reported as such.

## Demo database

```powershell
.\.venv\Scripts\python.exe scripts\ui_demo.py
$env:EMAIL_ASSISTANT_DB = "data/ui_demo.db"
.\.venv\Scripts\python.exe -m streamlit run app.py
```

The application performs schema migrations automatically. Stage 7 adds schema version 4 for read/unread state.

## Validation

```powershell
.\.venv\Scripts\python.exe -W error -m compileall -q src scripts tests app.py
.\.venv\Scripts\python.exe -m pytest -q -W error
.\.venv\Scripts\python.exe scripts\check_dataset.py
.\.venv\Scripts\python.exe scripts\check_security.py
```

The automated suite includes unit and integration tests for the existing analysis/draft pipeline and Stage 7 service, database migration, read-state and CSV-safety behavior. Streamlit rendering must be verified by running the app locally.

## Final stages (8-10)

The remaining implementation is organized as follows:

- **Stage 8 - Provider diagnostics:** `scripts/provider_diagnostics.py` safely reports configured provider/model readiness without network access. For an intentional live synthetic connectivity probe, use `scripts/check_provider.py`.
- **Stage 9 - Evaluation comparison:** `scripts/run_evaluation.py` performs the existing measured evaluation; `scripts/compare_evaluations.py` compares saved `metrics.json` reports without blending runs. Mock results remain explicitly marked as non-AI pipeline checks.
- **Stage 10 - Operations and submission:** `scripts/backup_database.py`, `scripts/restore_database.py` and `scripts/health_check.py` provide local maintenance checks. Restore requires `--yes` and creates a safety backup of an existing target. Final report and demo templates are in `docs/final_submission/`.

See `docs/STAGE8.md`, `docs/STAGE9.md`, `docs/STAGE10.md` and `docs/ROADMAP.md` for the detailed workflow.

### Additional PowerShell commands

```powershell
.\.venv\Scripts\python.exe scripts\provider_diagnostics.py
.\.venv\Scripts\python.exe scripts\compare_evaluations.py reports\run-one\metrics.json reports\run-two\metrics.json --out reports\comparison.md
.\.venv\Scripts\python.exe scripts\health_check.py
.\.venv\Scripts\python.exe scripts\backup_database.py
.\.venv\Scripts\python.exe scripts\restore_database.py backups\email_assistant.db --yes
```

Stop the Streamlit app before restoring a database. Keep backups and reports containing any sensitive information outside Git. Do not commit `.env`.
