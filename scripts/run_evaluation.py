"""Run the analysis engine on the synthetic dataset and measure it against the ground truth.

Usage (from the project root, venv active):
    python scripts/run_evaluation.py --provider mock                  # offline, no key; NOT an AI result
    python scripts/run_evaluation.py --provider gemini --limit 10     # small live trial (needs GEMINI_API_KEY)
    python scripts/run_evaluation.py --provider gemini --official     # full official run (Stage 9)

Safety:
* Uses its OWN database (default data/evaluation.db), never your app database.
* A real provider receives the emails (PII-redacted). You are asked to confirm unless --yes.
* --official refuses the mock provider and refuses --limit.
* Mock results are stamped "MOCK RESULTS ... NOT an AI evaluation" in every output file.
Outputs go to reports/<provider>_<model>/ : predictions.csv, metrics.json, report.md, confusion_*.csv
"""
import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.analyzer import EmailAnalyzer  # noqa: E402
from src.config import load_env  # noqa: E402
from src.evaluation import MOCK_BANNER, compute_metrics, evaluate_stored, write_reports  # noqa: E402
from src.exceptions import AppError  # noqa: E402
from src.importer import import_csv  # noqa: E402
from src.llm import get_provider  # noqa: E402
from src.models import Provider  # noqa: E402
from src.prompts import PROMPT_VERSION  # noqa: E402
from src.repositories import Repositories  # noqa: E402


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--provider", default=None, help="mock | gemini | claude (default: LLM_PROVIDER from .env)")
    p.add_argument("--limit", type=int, default=None, help="only the first N emails (quick trial)")
    p.add_argument("--db", default=str(ROOT / "data" / "evaluation.db"))
    p.add_argument("--csv", default=str(ROOT / "data" / "emails.csv"))
    p.add_argument("--out", default=str(ROOT / "reports"))
    p.add_argument("--force", action="store_true", help="re-run emails already analysed (extra history rows)")
    p.add_argument("--min-interval", type=float, default=0.0, help="seconds between API calls (free-tier limits)")
    p.add_argument("--official", action="store_true", help="mark as the official evaluation (real provider, full dataset)")
    p.add_argument("--yes", action="store_true", help="do not ask before sending data to an external provider")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    load_env()
    try:
        provider = get_provider(args.provider)
    except AppError as exc:
        print(f"ERROR: {exc}")
        return 2
    is_mock = provider.name == Provider.MOCK

    if args.official and (is_mock or args.limit is not None):
        print("ERROR: --official needs a real provider (gemini/claude) and the full dataset (no --limit).")
        return 2
    if args.limit is not None and args.limit < 1:
        print("ERROR: --limit must be at least 1")
        return 2

    repos = Repositories.open(args.db)
    added = import_csv(repos.emails, args.csv)
    total = repos.emails.count()
    print(f"Database: {args.db}  ({total} emails, {added} newly imported)")
    print(f"Provider: {provider.name.value} / {provider.model}   prompt: {PROMPT_VERSION}")
    if is_mock:
        print(f"\n*** {MOCK_BANNER} ***\n")
    elif not args.yes:
        n = args.limit or total
        answer = input(f"This sends {n} synthetic emails (PII-redacted) to {provider.name.value}. Continue? [y/N] ")
        if answer.strip().lower() not in ("y", "yes"):
            print("Cancelled.")
            return 1

    ids = [e.email_id for e in repos.emails.list_emails()]
    if args.limit:
        ids = ids[: args.limit]

    def progress(done, count, outcome):
        mark = {"created": "ok", "existing": "skip", "failed": "FAIL"}[outcome.status]
        extra = f" {outcome.error_type}" if outcome.error_type else ""
        print(f"  [{done:3d}/{count}] {outcome.email_id} {mark}{extra}")

    analyzer = EmailAnalyzer(repos, provider)
    result = analyzer.analyze_batch(ids, force=args.force, on_progress=progress,
                                    min_interval_seconds=args.min_interval)
    print(f"\nCreated {result.created}, already existed {result.existing}, failed {result.failed}")
    if result.aborted:
        print(f"BATCH STOPPED EARLY: {result.abort_reason}  ({len(result.skipped)} emails not attempted)")

    df = evaluate_stored(repos, provider.name, provider.model, PROMPT_VERSION, limit=args.limit)
    metrics = compute_metrics(df)
    complete = metrics["coverage"]["not_analysed"] == 0
    meta = {"provider": provider.name.value, "model": provider.model, "prompt_version": PROMPT_VERSION,
            "is_mock": is_mock, "official": bool(args.official and complete and not result.aborted),
            "limit": args.limit, "generated_at": datetime.now().isoformat(timespec="seconds")}
    if args.official and not meta["official"]:
        print("NOTE: not all emails were analysed, so this run is NOT marked official.")

    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", f"{meta['provider']}_{meta['model']}")
    paths = write_reports(Path(args.out) / slug, df, metrics, meta)
    print("\nWrote:")
    for path in paths:
        print(f"  {path}")
    if "category" in metrics:
        c = metrics["category"]
        label = "MOCK " if is_mock else ""
        print(f"\n{label}category accuracy {c['accuracy_strict']:.1%}, macro-F1 {c['macro']['f1']:.1%}; "
              f"priority accuracy {metrics['priority']['accuracy']:.1%}; "
              f"review rate {metrics['human_review']['review_rate']:.1%}")
    return 0 if not result.aborted else 1


if __name__ == "__main__":
    sys.exit(main())
