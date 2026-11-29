"""Stage 8: inspect provider configuration without making network calls or exposing secrets.

Usage: python scripts/provider_diagnostics.py [--provider mock|gemini|claude]
For a live one-call connectivity test, use scripts/check_provider.py explicitly.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import config  # noqa: E402
from src.llm.factory import provider_status  # noqa: E402


def build_diagnostics(selected: str | None = None) -> dict:
    config.load_env()
    statuses = provider_status()
    configured = selected or config.get_provider_name()
    if configured not in statuses:
        raise ValueError(f"Unsupported provider '{configured}'")
    result = {}
    for name, item in statuses.items():
        result[name] = {
            "model": item["model"],
            "requires_api_key": item["needs_key"],
            "api_key_configured": item["key_configured"],
            "ready_for_live_call": (name == "mock" or item["key_configured"]),
        }
    return {"selected_provider": configured, "selected_ready": result[configured]["ready_for_live_call"],
            "network_call_performed": False, "providers": result}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=["mock", "gemini", "claude"])
    args = parser.parse_args(argv)
    try:
        report = build_diagnostics(args.provider)
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}")
        return 2
    print(json.dumps(report, indent=2))
    if report["selected_provider"] != "mock" and not report["selected_ready"]:
        print("NOTE: add the selected provider's API key to .env before making a live call.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
