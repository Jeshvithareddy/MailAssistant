"""Try the draft assistant from the command line (Stage 7 adds the Streamlit page).

Usage (from the project root, venv active):
    python scripts/draft_demo.py EM002                       # mock provider, Professional tone
    python scripts/draft_demo.py EM002 --tone Friendly
    python scripts/draft_demo.py EM002 --provider gemini     # real provider (needs a key; asks first)

It analyses the email if needed, generates a draft, then shows shorten / expand / more professional /
change tone, prints the version history, and finally REVOKES an approval by editing, to show the rule.
It uses its own database (data/demo_drafts.db). NOTHING is ever sent.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.analyzer import EmailAnalyzer  # noqa: E402
from src.config import load_env  # noqa: E402
from src.drafter import DraftAssistant  # noqa: E402
from src.exceptions import AppError  # noqa: E402
from src.importer import import_csv  # noqa: E402
from src.llm import get_provider  # noqa: E402
from src.models import Provider  # noqa: E402
from src.repositories import Repositories  # noqa: E402


def show(title: str, text: str) -> None:
    print(f"\n=== {title} ===\n{text}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("email_id")
    p.add_argument("--provider", default="mock")
    p.add_argument("--tone", default="Professional")
    p.add_argument("--db", default=str(ROOT / "data" / "demo_drafts.db"))
    p.add_argument("--yes", action="store_true")
    args = p.parse_args(argv)
    load_env()
    try:
        provider = get_provider(args.provider)
        repos = Repositories.open(args.db)
        import_csv(repos.emails, ROOT / "data" / "emails.csv")
        email = repos.emails.get(args.email_id)
    except AppError as exc:
        print(f"ERROR: {exc}")
        return 2
    if provider.name is not Provider.MOCK and not args.yes:
        if input(f"This sends the email (PII-redacted) to {provider.name.value}. Continue? [y/N] ").lower() not in ("y", "yes"):
            return 1

    show("EMAIL", f"From: {email.sender}\nSubject: {email.subject}\n\n{email.body}")
    analysis = EmailAnalyzer(repos, provider).analyze_email(args.email_id)
    if analysis.analysis:
        a = analysis.analysis
        show("ANALYSIS" + (" (MOCK)" if a.provider is Provider.MOCK else ""),
             f"{a.category} | {a.priority.value} | confidence {a.confidence:.2f} | needs reply: {a.needs_reply}")
    else:
        print(f"\nAnalysis failed: {analysis.error}")

    assistant = DraftAssistant(repos, provider)
    out = assistant.generate(args.email_id, args.tone, new_draft=True)
    if not out.ok:
        print(f"\nNo draft: [{out.status}] {out.error}")
        return 1
    d = out.draft
    show(f"DRAFT v1 ({args.tone}) flags={out.flags}", out.version.content)
    for label, result in (("SHORTENED", assistant.shorten(d.id)), ("EXPANDED", assistant.expand(d.id)),
                          ("MORE PROFESSIONAL", assistant.make_more_professional(d.id)),
                          ("CASUAL", assistant.change_tone(d.id, "Casual"))):
        show(label, result.version.content if result.ok else f"[{result.status}] {result.error}")

    latest = repos.drafts.latest_version(d.id)
    decision = assistant.approve(d.id, "demo approval", acknowledge_flags=True, expected_version_no=latest.version_no)
    print(f"\nApproved version {latest.version_no} (fingerprint {decision.content_sha256[:12]}...). Nothing was sent.")
    assistant.edit(d.id, latest.content + "\n\nP.S. edited after approval")
    print(f"After a manual edit the draft is '{repos.drafts.get(d.id).status.value}' and its approval "
          f"is {'withdrawn' if repos.drafts.get_decision(d.id) is None else 'still active'}.")

    print("\nVERSION HISTORY")
    for v in repos.drafts.versions(d.id):
        print(f"  v{v.version_no}  {v.created_at}  {v.author.value:5}  {v.operation:18} tone={v.tone.value}")
    print(f"Approvals revoked for this draft: {sum(1 for x in repos.drafts.decision_history(d.id) if x.revoked_at)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
