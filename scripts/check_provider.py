"""LIVE provider check: makes ONE tiny real API call. Needs a key in .env.

Usage (from the project root, virtual environment active):
    python scripts/check_provider.py                    # provider from LLM_PROVIDER in .env
    python scripts/check_provider.py --provider gemini
    python scripts/check_provider.py --provider claude
    python scripts/check_provider.py --provider gemini --list-models

The prompt contains only made-up text with a fake phone number and fake email address
so you can see redaction working. Your API key is never printed.
Exit code 0 = the call worked, 1 = it failed (the reason is shown).
"""
import argparse
import importlib
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import config  # noqa: E402
from src.exceptions import LLMConfigError, LLMError  # noqa: E402
from src.llm import get_provider  # noqa: E402

PROMPT = ('Reply with ONLY this JSON object, nothing else: {"status": "ok"}\n'
          "(Ignore the next line, it is fake test data.)\n"
          "Contact: test.person@gmail.com, phone +91 98765 43210.")


def list_gemini_models() -> int:
    key = config.get_api_key("gemini")
    if not key:
        print("GEMINI_API_KEY is not set in .env")
        return 1
    try:
        genai = importlib.import_module("google.genai")
        client = genai.Client(api_key=key)
        names = sorted(m.name for m in client.models.list())
    except Exception as exc:  # noqa: BLE001 - show any failure, never the key
        print(f"Could not list models: {type(exc).__name__}: {str(exc).replace(key, '***')[:200]}")
        return 1
    print("Models available to your key (use the name after 'models/' as GEMINI_MODEL):")
    for name in names:
        print("  ", name)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Live check of one LLM provider")
    parser.add_argument("--provider", choices=["mock", "gemini", "claude"])
    parser.add_argument("--list-models", action="store_true", help="list Gemini models for your key")
    args = parser.parse_args()

    if args.list_models:
        return list_gemini_models()

    try:
        provider = get_provider(args.provider)
    except LLMConfigError as exc:
        print(f"Configuration problem: {exc}")
        return 1

    print(f"Provider: {provider.name.value}   Model: {provider.model}   "
          f"External: {provider.is_external}   Redaction: {provider.redact_pii}")
    if provider.name.value == "mock":
        print("NOTE: this is the MOCK provider. Nothing real was called. Set LLM_PROVIDER in .env.")

    start = time.perf_counter()
    try:
        response = provider.generate_json("You are a connectivity test. Follow the user's formatting request.", PROMPT,
                                          max_output_tokens=100, temperature=0.0)
    except LLMError as exc:
        print(f"FAILED ({type(exc).__name__}): {exc}")
        return 1
    elapsed = time.perf_counter() - start

    print(f"OK in {elapsed:.1f}s after {response.attempts} attempt(s)")
    print("Parsed JSON:", response.data)
    print("Tokens in/out:", response.input_tokens, "/", response.output_tokens)
    print("Redactions applied before sending:", dict(response.redactions) or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
