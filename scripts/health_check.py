"""Stage 10: local application health check; performs no external AI calls."""
import importlib
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import config  # noqa: E402
from src.database import MIGRATIONS  # noqa: E402
from src.llm.factory import provider_status  # noqa: E402


def main() -> int:
    config.load_env()
    failures = []
    print("EMAIL AI ASSISTANT - LOCAL HEALTH CHECK")
    for module in ("streamlit", "pandas", "matplotlib", "pydantic", "dotenv", "google.genai", "anthropic"):
        try:
            imported = importlib.import_module(module)
            version = getattr(imported, "__version__", "available")
            print(f"[OK] dependency {module}: {version}")
        except Exception as exc:
            print(f"[WARN] dependency {module}: {type(exc).__name__}")
            if module in ("streamlit", "pandas", "pydantic", "dotenv"):
                failures.append(module)
    db_path = config.DB_PATH
    if db_path.exists():
        try:
            with sqlite3.connect(db_path) as conn:
                integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
                schema = conn.execute("PRAGMA user_version").fetchone()[0]
            if integrity != "ok" or not 1 <= schema <= max(v for v, _ in MIGRATIONS):
                raise RuntimeError(f"integrity={integrity}; schema={schema}")
            print(f"[OK] database: {db_path} (schema v{schema}, integrity {integrity})")
        except Exception as exc:
            print(f"[FAIL] database: {exc}")
            failures.append("database")
    else:
        print(f"[INFO] database not created yet: {db_path}")
    selected = config.get_provider_name()
    statuses = provider_status()
    item = statuses[selected]
    ready = selected == "mock" or item["key_configured"]
    print(f"[OK] selected provider: {selected}; model={item['model']}; key configured={item['key_configured']}")
    if not ready:
        print("[WARN] selected live provider has no API key configured; mock mode remains available")
    print("[INFO] no network calls were made; no API key values were displayed")
    print("RESULT: " + ("PASS" if not failures else "FAIL: " + ", ".join(failures)))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
