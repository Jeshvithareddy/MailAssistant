"""Load the synthetic dataset CSV into the database."""
from pathlib import Path

from src.dataset_quality import load_dataset
from src.models import Email, Priority
from src.repositories.emails import EmailRepository


def emails_from_csv(path: Path | str) -> list[Email]:
    df = load_dataset(path)
    return [
        Email(
            email_id=r["email_id"], sender=r["sender"], subject=r["subject"], body=r["body"],
            received_at=r["received_at"], true_category=r["true_category"],
            true_priority=Priority(r["true_priority"]), true_needs_reply=bool(r["needs_reply"]),
            true_is_ambiguous=bool(r["is_ambiguous"]), true_alt_category=r["alt_category"] or None,
            tags=[t for t in r["tags"].split(";") if t],
        )
        for _, r in df.iterrows()
    ]


def import_csv(repo: EmailRepository, path: Path | str) -> int:
    """Import the dataset; emails already present are skipped. Returns the number added."""
    return repo.add_many(emails_from_csv(path))
