import pytest
from pydantic import ValidationError

from src import config
from src.constants import DEFAULT_CATEGORIES, FALLBACK_CATEGORY
from src.dataset_quality import load_dataset
from src.exceptions import DuplicateError, NotFoundError, ProtectedCategoryError
from src.importer import import_csv
from src.models import Priority
from tests.conftest import make_email, make_llm_result

CSV = config.DATA_DIR / "emails.csv"


# ---------------- emails ----------------

def test_add_and_get_roundtrip_with_ground_truth(repos):
    e = make_email(true_category="Academic", true_priority="High", true_needs_reply=True,
                   true_is_ambiguous=True, true_alt_category="Financial", tags=["urgent", "deadline"])
    assert repos.emails.add(e) is True
    got = repos.emails.get("EM001")
    assert got == e and got.true_priority is Priority.HIGH


def test_unlabelled_email_roundtrip(repos):
    repos.emails.add(make_email())
    got = repos.emails.get("EM001")
    assert got.true_category is None and got.true_needs_reply is None and got.tags == []


def test_duplicate_id_is_ignored_and_original_kept(repos):
    repos.emails.add(make_email(subject="original"))
    assert repos.emails.add(make_email(subject="changed")) is False
    assert repos.emails.get("EM001").subject == "original"
    assert repos.emails.count() == 1


def test_add_many_counts_only_new(repos):
    batch = [make_email(f"EM{i:03d}") for i in range(1, 6)]
    assert repos.emails.add_many(batch) == 5
    assert repos.emails.add_many(batch + [make_email("EM006")]) == 1


def test_get_missing_raises(repos):
    with pytest.raises(NotFoundError):
        repos.emails.get("NOPE")
    assert repos.emails.exists("NOPE") is False


def test_list_order_and_paging(repos):
    repos.emails.add(make_email("EM002", received_at="2026-11-03 09:00"))
    repos.emails.add(make_email("EM001", received_at="2026-11-02 09:00"))
    repos.emails.add(make_email("EM003", received_at="2026-11-04 09:00"))
    assert [e.email_id for e in repos.emails.list_emails()] == ["EM001", "EM002", "EM003"]
    assert [e.email_id for e in repos.emails.list_emails(limit=2)] == ["EM001", "EM002"]
    assert [e.email_id for e in repos.emails.list_emails(limit=2, offset=2)] == ["EM003"]


def test_search_is_case_insensitive_across_fields(repos):
    repos.emails.add(make_email("EM001", subject="Fee Reminder"))
    repos.emails.add(make_email("EM002", sender="Bank <b@x.example>", subject="Hi", body="hello"))
    repos.emails.add(make_email("EM003", subject="Hi", body="Please pay the FEE today"))
    assert [e.email_id for e in repos.emails.list_emails(search="fee")] == ["EM001", "EM003"]
    assert [e.email_id for e in repos.emails.list_emails(search="BANK")] == ["EM002"]
    assert len(repos.emails.list_emails(search="   ")) == 3


def test_search_treats_wildcards_literally(repos):
    repos.emails.add(make_email("EM001", body="50% off today"))
    repos.emails.add(make_email("EM002", body="nothing special"))
    assert [e.email_id for e in repos.emails.list_emails(search="50%")] == ["EM001"]
    assert repos.emails.list_emails(search="_") == []


def test_delete_cascades_to_related_records(repos, email_in_db, draft):
    repos.analyses.save("EM001", make_llm_result(), Priority.HIGH, "mock")
    repos.labels.upsert("EM001", "Academic")
    repos.emails.delete("EM001")
    assert repos.analyses.count() == 0 and repos.labels.count() == 0
    assert repos.drafts.list_drafts() == []
    with pytest.raises(NotFoundError):
        repos.emails.delete("EM001")


def test_import_csv_loads_whole_dataset_with_ground_truth(repos):
    n = import_csv(repos.emails, CSV)
    df = load_dataset(CSV)
    assert n == len(df) == repos.emails.count()
    row = df.iloc[0]
    e = repos.emails.get(row["email_id"])
    assert e.true_category == row["true_category"] and e.true_priority == row["true_priority"]
    assert e.true_needs_reply is bool(row["needs_reply"])
    assert e.body == row["body"]


def test_import_csv_is_idempotent(repos):
    first = import_csv(repos.emails, CSV)
    assert import_csv(repos.emails, CSV) == 0
    assert repos.emails.count() == first


def test_imported_ambiguous_emails_keep_alt_category(repos):
    import_csv(repos.emails, CSV)
    amb = [e for e in repos.emails.list_emails() if e.true_is_ambiguous]
    assert amb and all(e.true_alt_category and e.true_alt_category != e.true_category for e in amb)


# ---------------- categories ----------------

def test_add_custom_category(repos):
    c = repos.categories.add("  Research   Group ", "Lab and supervisor emails")
    assert c.name == "Research Group" and not c.is_default and c.is_active and c.id
    assert "Research Group" in repos.categories.names()


def test_category_names_unique_ignoring_case(repos):
    with pytest.raises(DuplicateError):
        repos.categories.add("academic")
    repos.categories.add("Hobbies")
    with pytest.raises(DuplicateError):
        repos.categories.add("HOBBIES")


def test_invalid_category_name_rejected(repos):
    with pytest.raises(ValidationError):
        repos.categories.add("   ")


def test_rename_custom_category_updates_history(repos, email_in_db):
    cat = repos.categories.add("Hobbies")
    repos.analyses.save("EM001", make_llm_result(category="Hobbies"), Priority.LOW, "mock")
    repos.labels.upsert("EM001", "Hobbies")
    renamed = repos.categories.update(cat.id, name="Interests")
    assert renamed.name == "Interests"
    assert repos.analyses.get_latest("EM001").category == "Interests"
    assert repos.labels.get("EM001").category == "Interests"


def test_rename_to_existing_name_fails_and_changes_nothing(repos):
    cat = repos.categories.add("Hobbies")
    with pytest.raises(DuplicateError):
        repos.categories.update(cat.id, name="academic")
    assert repos.categories.get(cat.id).name == "Hobbies"


def test_default_category_description_can_be_edited(repos):
    academic = repos.categories.get_by_name("Academic")
    updated = repos.categories.update(academic.id, description="Coursework only")
    assert updated.description == "Coursework only" and updated.is_default


def test_fallback_category_is_protected(repos):
    other = repos.categories.get_by_name(FALLBACK_CATEGORY)
    with pytest.raises(ProtectedCategoryError):
        repos.categories.update(other.id, name="Misc")
    with pytest.raises(ProtectedCategoryError):
        repos.categories.set_active(other.id, False)
    repos.categories.update(other.id, description="Edited description is allowed")


def test_deactivate_and_reactivate_category(repos):
    cat = repos.categories.get_by_name("Social")
    repos.categories.set_active(cat.id, False)
    assert "Social" not in repos.categories.names()
    assert "Social" in repos.categories.names(active_only=False)
    repos.categories.set_active(cat.id, True)
    assert "Social" in repos.categories.names()


def test_category_listing_puts_defaults_first(repos):
    repos.categories.add("Zebra")
    names = repos.categories.names()
    assert names[:len(DEFAULT_CATEGORIES)] == DEFAULT_CATEGORIES and names[-1] == "Zebra"


def test_unknown_category_id_raises(repos):
    with pytest.raises(NotFoundError):
        repos.categories.get(9999)
    assert repos.categories.get_by_name("nope") is None
