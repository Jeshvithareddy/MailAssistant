"""Environment compatibility check.

Run from the project root:  python scripts/check_environment.py
Exit code 0 = everything imports; 1 = something is missing or broken.
Never prints API key values.
"""
import importlib
import importlib.metadata as md
import os
import sqlite3
import sys

# (import name, pip distribution name)
PACKAGES = [
    ("streamlit", "streamlit"),
    ("pandas", "pandas"),
    ("matplotlib", "matplotlib"),
    ("sklearn", "scikit-learn"),
    ("pydantic", "pydantic"),
    ("dotenv", "python-dotenv"),
    ("google.genai", "google-genai"),
    ("anthropic", "anthropic"),
    ("pytest", "pytest"),
]


def check_packages() -> bool:
    all_ok = True
    for import_name, dist_name in PACKAGES:
        try:
            importlib.import_module(import_name)
            version = md.version(dist_name)
            print(f"  [OK]      {dist_name:<14} {version}")
        except Exception as exc:  # ImportError or a broken install
            all_ok = False
            print(f"  [FAILED]  {dist_name:<14} {type(exc).__name__}: {exc}")
    return all_ok


def check_keys() -> None:
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass
    for name in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
        status = "set" if os.getenv(name) else "not set"
        print(f"  {name:<18} {status}")
    print(f"  LLM_PROVIDER       {os.getenv('LLM_PROVIDER', 'mock (default)')}")


def main() -> int:
    print(f"Python: {sys.version.split()[0]}  ({sys.executable})")
    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    print(f"Virtual environment active: {'yes' if in_venv else 'NO - activate .venv first'}")
    print(f"SQLite library: {sqlite3.sqlite_version}")

    print("\nPackages:")
    packages_ok = check_packages()

    print("\nConfiguration (values hidden):")
    check_keys()

    print()
    if packages_ok:
        print("RESULT: all packages import correctly on this Python version.")
        return 0
    print("RESULT: some packages failed. See the troubleshooting notes for Stage 1.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
