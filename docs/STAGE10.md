# Stage 10: Security, operations and final submission

## Database operations

- Backups use SQLite's online backup API and are validated with `PRAGMA integrity_check`.
- Restore validates the source before replacing the target.
- If a target database exists, restore creates a timestamped safety backup first.
- Restore requires the explicit `--yes` flag.
- `.env`, API keys and source code are not part of database backup/restore operations.

## Commands (PowerShell)

```powershell
.\.venv\Scripts\python.exe scripts\health_check.py
.\.venv\Scripts\python.exe scripts\backup_database.py
.\.venv\Scripts\python.exe scripts\backup_database.py --source data\email_assistant.db --out backups\email_assistant.db
.\.venv\Scripts\python.exe scripts\restore_database.py backups\email_assistant.db --yes
```

Before restoring, stop the Streamlit app. Keep backups outside source control and verify the reported backup path.

## Final validation checklist

- [ ] `python -W error -m compileall -q src scripts tests app.py`
- [ ] `python -m pytest -q -W error`
- [ ] `python scripts/check_dataset.py`
- [ ] `python scripts/check_security.py`
- [ ] `python scripts/health_check.py`
- [ ] Launch Streamlit and manually inspect all six pages.
- [ ] Verify mock mode is visibly labelled.
- [ ] Verify live-provider actions require explicit confirmation.
- [ ] Verify no API keys or real mailbox data are committed.
- [ ] Capture screenshots and insert only measured evaluation results in the final report.

## Scope limits

The project uses a synthetic corpus and does not connect to Gmail or another mailbox. It does not send, schedule, archive or delete email. Browser rendering, live provider calls, and the final performance numbers must be verified on the user's machine and must not be claimed based only on offline tests.
