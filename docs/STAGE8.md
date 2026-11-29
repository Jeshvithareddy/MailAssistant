# Stage 8: Provider intelligence and integration

## Included

- `scripts/provider_diagnostics.py` reports configured provider/model/key presence without making a network call or exposing key material.
- `scripts/check_provider.py` remains the explicit one-call live connectivity probe and uses synthetic test text only.
- Gemini model discovery remains available through `scripts/check_provider.py --provider gemini --list-models`.
- Mock remains the default. A live provider must have its key in `.env` before use.

## Commands (PowerShell)

```powershell
.\.venv\Scripts\python.exe scripts\provider_diagnostics.py
.\.venv\Scripts\python.exe scripts\provider_diagnostics.py --provider gemini
.\.venv\Scripts\python.exe scripts\check_provider.py --provider gemini
.\.venv\Scripts\python.exe scripts\check_provider.py --provider gemini --list-models
```

The first three diagnostics commands do not send application emails. `check_provider.py` performs a real API call only when explicitly run; it sends a synthetic connectivity prompt.
