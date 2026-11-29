# Stage 7: Streamlit user interface

## Run locally

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

The application opens six pages: Dashboard, Inbox, AI Analysis, Draft Assistant, Analytics and Settings. On first launch, the synthetic dataset is imported only when the configured database contains no emails. Existing records are not overwritten.

## Demo database

```powershell
.\.venv\Scripts\python.exe scripts\ui_demo.py
.\.venv\Scripts\python.exe -m streamlit run app.py
```

The demo script defaults to the isolated `data/ui_demo.db`. To launch the app against that database in the same PowerShell session:

```powershell
$env:EMAIL_ASSISTANT_DB = "data/ui_demo.db"
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## Stage 7 design

- Streamlit pages are thin; application logic is in `src/ui/services.py` and existing Stage 1–6 modules.
- Schema migration v4 adds `email_state`, separate from imported email and ground-truth fields.
- Provider and model preferences are stored in the existing key-value settings table. API keys remain in environment variables / `.env` and are never displayed or stored in SQLite.
- CSV export prefixes formula-leading cells with an apostrophe to reduce spreadsheet formula injection risk.
- Email bodies, summaries and drafts are rendered as plain text, not untrusted HTML/Markdown.
- Mock is the default provider and is labelled as mock. Mock evaluation is not AI performance.
- Draft approval is a human decision only. No send or schedule functionality exists.

## Verification

Pure service and repository tests run without Streamlit. The actual page rendering requires Streamlit 1.36+; run the app locally and exercise each page after installing requirements. The current development container did not have Streamlit installed, so browser rendering has not been verified here.
