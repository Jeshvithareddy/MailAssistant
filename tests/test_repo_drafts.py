import sqlite3

import pytest
from pydantic import ValidationError

from src.exceptions import InvalidTransitionError, NotFoundError
from src.models import DraftAuthor, DraftStatus, Tone


# ---------- creation ----------

def test_create_draft_is_ai_suggested_with_first_version(repos, draft):
    assert draft.status is DraftStatus.AI_SUGGESTED and draft.tone is Tone.FORMAL
    versions = repos.drafts.versions(draft.id)
    assert len(versions) == 1
    v = versions[0]
    assert (v.version_no, v.author, v.provider, v.model) == (1, DraftAuthor.AI, "mock", "mock-1")


def test_draft_requires_existing_email(repos):
    with pytest.raises(sqlite3.IntegrityError):
        repos.drafts.create("NOPE", "text")


def test_empty_draft_content_rejected_and_nothing_saved(repos, email_in_db):
    with pytest.raises(ValidationError):
        repos.drafts.create("EM001", "   ")
    assert repos.drafts.list_drafts() == []


def test_several_drafts_per_email_allowed(repos, draft):
    second = repos.drafts.create("EM001", "Another attempt")
    assert {d.id for d in repos.drafts.list_drafts(email_id="EM001")} == {draft.id, second.id}


# ---------- editing and regeneration ----------

def test_human_edit_creates_human_version_and_status(repos, draft):
    v = repos.drafts.add_human_edit(draft.id, "Dear Professor, many thanks.")
    assert v.version_no == 2 and v.author is DraftAuthor.HUMAN
    assert repos.drafts.get(draft.id).status is DraftStatus.HUMAN_EDITED


def test_identical_edit_creates_no_new_version(repos, draft):
    same = repos.drafts.add_human_edit(draft.id, "  Dear Professor, thank you.  ")
    assert same.version_no == 1
    assert len(repos.drafts.versions(draft.id)) == 1
    assert repos.drafts.get(draft.id).status is DraftStatus.AI_SUGGESTED


def test_blank_edit_rejected(repos, draft):
    with pytest.raises(ValidationError):
        repos.drafts.add_human_edit(draft.id, "   ")
    assert len(repos.drafts.versions(draft.id)) == 1


def test_regeneration_after_edit_returns_to_ai_suggested(repos, draft):
    repos.drafts.add_human_edit(draft.id, "My manual version")
    v = repos.drafts.add_ai_version(draft.id, "Shorter reply.", Tone.CONCISE,
                                    instruction="make it shorter", provider="mock", model="mock-1")
    d = repos.drafts.get(draft.id)
    assert v.version_no == 3 and v.author is DraftAuthor.AI and v.instruction == "make it shorter"
    assert d.status is DraftStatus.AI_SUGGESTED and d.tone is Tone.CONCISE


def test_version_numbers_sequential_and_history_complete(repos, draft):
    repos.drafts.add_human_edit(draft.id, "edit one")
    repos.drafts.add_ai_version(draft.id, "ai two")
    repos.drafts.add_human_edit(draft.id, "edit three")
    versions = repos.drafts.versions(draft.id)
    assert [v.version_no for v in versions] == [1, 2, 3, 4]
    assert [v.author.value for v in versions] == ["ai", "human", "ai", "human"]
    assert repos.drafts.latest_version(draft.id).content == "edit three"


# ---------- approval and rejection ----------

def test_approve_records_exact_text_and_marks_not_sent(repos, draft):
    repos.drafts.add_human_edit(draft.id, "Final wording approved by me.")
    decision = repos.drafts.approve(draft.id, reason="looks good")
    assert decision.decision is DraftStatus.APPROVED and decision.reason == "looks good"
    assert repos.drafts.get(draft.id).status is DraftStatus.APPROVED
    approved = repos.drafts.approved_version(draft.id)
    assert approved.content == "Final wording approved by me." and approved.author is DraftAuthor.HUMAN
    assert decision.version_id == approved.id


def test_approve_unedited_ai_draft_keeps_ai_authorship(repos, draft):
    repos.drafts.approve(draft.id)
    assert repos.drafts.approved_version(draft.id).author is DraftAuthor.AI


def test_reject_records_reason_and_has_no_approved_version(repos, draft):
    decision = repos.drafts.reject(draft.id, reason="tone is wrong")
    assert decision.decision is DraftStatus.REJECTED
    assert repos.drafts.get(draft.id).status is DraftStatus.REJECTED
    assert repos.drafts.approved_version(draft.id) is None
    assert repos.drafts.get_decision(draft.id).reason == "tone is wrong"


@pytest.mark.parametrize("finish,action", [
    ("reject", "edit"), ("reject", "regenerate"), ("reject", "approve"), ("reject", "reject"),
    ("approve", "approve"), ("approve", "reject"),      # Stage 6: an approved draft CAN be edited (see test_approval_revocation)
])
def test_final_drafts_cannot_change(repos, draft, finish, action):
    getattr(repos.drafts, finish)(draft.id)
    status_before = repos.drafts.get(draft.id).status
    versions_before = len(repos.drafts.versions(draft.id))
    calls = {
        "edit": lambda: repos.drafts.add_human_edit(draft.id, "late edit"),
        "regenerate": lambda: repos.drafts.add_ai_version(draft.id, "late regen"),
        "approve": lambda: repos.drafts.approve(draft.id),
        "reject": lambda: repos.drafts.reject(draft.id),
    }
    with pytest.raises(InvalidTransitionError):
        calls[action]()
    assert repos.drafts.get(draft.id).status is status_before          # unchanged
    assert len(repos.drafts.versions(draft.id)) == versions_before     # no stray version


def test_only_one_decision_per_draft_at_database_level(repos, draft):
    repos.drafts.approve(draft.id)
    version = repos.drafts.latest_version(draft.id)
    with pytest.raises(sqlite3.IntegrityError):
        with repos.db.connect() as conn:
            conn.execute("INSERT INTO decisions (draft_id, decision, version_id, reason, decided_at) "
                         "VALUES (?, 'rejected', ?, '', 'x')", (draft.id, version.id))


def test_unknown_draft_raises_not_found(repos):
    for call in (lambda: repos.drafts.get(999), lambda: repos.drafts.versions(999),
                 lambda: repos.drafts.approve(999), lambda: repos.drafts.add_human_edit(999, "x")):
        with pytest.raises(NotFoundError):
            call()


# ---------- listing, history, statistics ----------

def test_list_by_status_and_pending(repos, email_in_db):
    a = repos.drafts.create("EM001", "a")
    b = repos.drafts.create("EM001", "b")
    c = repos.drafts.create("EM001", "c")
    repos.drafts.add_human_edit(b.id, "b edited")
    repos.drafts.approve(c.id)
    assert {d.id for d in repos.drafts.pending()} == {a.id, b.id}
    assert [d.id for d in repos.drafts.list_drafts(status=DraftStatus.APPROVED)] == [c.id]
    assert [d.id for d in repos.drafts.list_drafts(status="human_edited")] == [b.id]


def test_history_rows(repos, draft):
    repos.drafts.add_human_edit(draft.id, "Edited text")
    repos.drafts.approve(draft.id, reason="ok")
    (row,) = repos.drafts.history()
    assert row["draft_id"] == draft.id and row["status"] == "approved"
    assert row["versions"] == 2 and row["human_edits"] == 1
    assert row["decision"] == "approved" and row["final_content"] == "Edited text"
    assert row["subject"] == "Assignment 3 reminder"


def test_history_for_undecided_draft_has_no_decision(repos, draft):
    (row,) = repos.drafts.history()
    assert row["decision"] is None and row["final_content"] is None


def test_stats_empty(repos):
    s = repos.drafts.stats()
    assert s["total"] == 0 and s["approval_rate"] is None and s["pending"] == 0


def test_stats_mixed(repos, email_in_db):
    d1, d2, d3, d4 = (repos.drafts.create("EM001", f"draft {i}") for i in range(4))
    repos.drafts.approve(d1.id)                               # approved, unedited
    repos.drafts.add_human_edit(d2.id, "edited")
    repos.drafts.approve(d2.id)                               # approved after edit
    repos.drafts.reject(d3.id)                                # rejected
    s = repos.drafts.stats()                                  # d4 still pending
    assert (s["total"], s["approved"], s["rejected"], s["pending"], s["decided"]) == (4, 2, 1, 1, 3)
    assert s["approval_rate"] == pytest.approx(2 / 3)
    assert (s["approved_unedited"], s["approved_after_edit"]) == (1, 1)
    assert s["ai_suggested"] == 1 and d4.id


def test_deleting_email_removes_draft_versions_and_decisions(repos, draft):
    repos.drafts.approve(draft.id)
    repos.emails.delete("EM001")
    with repos.db.connect() as conn:
        for table in ("drafts", "draft_versions", "decisions"):
            assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0
