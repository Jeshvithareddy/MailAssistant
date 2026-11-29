# Project roadmap: Stages 1-10

This roadmap records the implemented project sequence. Stages 8-10 are the final implementation plan added after the Stage 7 UI. They are not presented as a professor-issued stage specification.

| Stage | Scope | Main deliverables |
|---|---|---|
| 1 | Environment and project foundation | Python environment, configuration, package layout |
| 2 | Synthetic dataset | 112-email corpus, reproducible generation, quality checks |
| 3 | Data models and persistence | Pydantic models, SQLite schema, repositories, importer |
| 4 | Provider and security foundation | Mock/Gemini/Claude interfaces, redaction, injection scanner, retry handling |
| 5 | AI email analysis | Structured analysis, scoring, human-review flags, evaluation metrics |
| 6 | Draft assistant | Draft generation/revision, version history, approval/rejection safeguards |
| 7 | Streamlit application | Dashboard, Inbox, AI Analysis, Draft Assistant, Analytics, Settings |
| 8 | Provider intelligence | Safe provider readiness diagnostics and explicit live connectivity probe |
| 9 | AI evaluation and optimization | Full measured evaluation and provider/model report comparison |
| 10 | Operations and final submission | Validated database backup/restore, health checks, report and demo templates |

## Final acceptance criteria

1. Existing and new automated tests pass with warnings treated as errors.
2. Dataset and security checks complete successfully.
3. The user launches the Streamlit application locally and manually verifies all six pages.
4. Live provider testing is performed only with explicit consent and synthetic/PII-redacted test content.
5. Official AI evaluation uses a real provider and the full dataset; mock or subset runs are never called official.
6. Final report metrics are copied from generated reports, not estimated or invented.
7. No `.env`, API keys, real mailbox data, or local database files are committed to source control.
