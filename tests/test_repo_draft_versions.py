"""Stage 6 repository behaviour: version metadata, revocable approvals, restore, staleness, migration v3."""
import sqlite3

import pytest

from src import database
from src.exceptions import InvalidTransitionError, NotFoundError, StaleDraftError
from src.models import DraftAuthor, DraftOperation, DraftStatus, Tone
from src.repositories import Repositories


def test_version_metadata_is_stored(repos, email_in_db):
    d = repos.drafts.create("EM001", "First", Tone.CASUAL, provider="mock", model="m", instruction="be brief",
                            operation="generate", prompt_version="draft-v1", flags=["placeholders:YOUR NAME"])
    v1 = repos.drafts.latest_version(d.id)
    assert (v1.operation, v1.prompt_version, v1.flags, v1.parent_version_no) == (
        "generate", "draft-v1", ["placeholders:YOUR NAME"], None)
    assert v1.created_at and v1.tone is Tone.CASUAL and v1.instruction == "be brief"
    v2 = repos.drafts.add_ai_version(d.id, "Second", operation="shorten", prompt_version="draft-v1", flags=["x"])
    v3 = repos.drafts.add_human_edit(d.id, "Third")
    assert (v2.operation, v2.parent_version_no, v2.flags) == ("shorten", 1, ["x"])
    assert (v3.operation, v3.parent_version_no, v3.author) == ("manual_edit", 2, DraftAuthor.HUMAN)


def test_previous_versions_can_be_retrieved(repos, draft):
    repos.drafts.add_ai_version(draft.id, "Version two")
    assert repos.drafts.get_version(draft.id, 1).content == "Dear Professor, thank you."
    assert repos.drafts.get_version(draft.id, 2).content == "Version two"
    with pytest.raises(NotFoundError):
        repos.drafts.get_version(draft.id, 9)
    with pytest.raises(NotFoundError):
        repos.drafts.get_version(999, 1)


def test_new_drafts_start_unapproved(repos, draft):
    assert draft.status is DraftStatus.AI_SUGGESTED
    assert repos.drafts.get_decision(draft.id) is None and repos.drafts.approved_version(draft.id) is None


@pytest.mark.parametrize("edit", ["human", "ai"])
def test_new_version_after_approval_revokes_the_approval(repos, draft, edit):
    repos.drafts.approve(draft.id, "ok")
    approved_text = repos.drafts.approved_version(draft.id).content
    if edit == "human":
        repos.drafts.add_human_edit(draft.id, "Changed after approval")
        expected_status = DraftStatus.HUMAN_EDITED
    else:
        repos.drafts.add_ai_version(draft.id, "AI changed it", operation="shorten")
        expected_status = DraftStatus.AI_SUGGESTED
    assert repos.drafts.get(draft.id).status is expected_status
    assert repos.drafts.get_decision(draft.id) is None and repos.drafts.approved_version(draft.id) is None
    history = repos.drafts.decision_history(draft.id)
    assert len(history) == 1 and history[0].revoked_at and "after approval" in history[0].revoked_reason
    assert repos.drafts.get_version(draft.id, 1).content == approved_text      # the approved text is still there
    assert repos.drafts.verify_approval(draft.id) is False


def test_reapproval_creates_a_second_decision_and_only_one_is_active(repos, draft):
    repos.drafts.approve(draft.id)
    repos.drafts.add_human_edit(draft.id, "Better wording")
    again = repos.drafts.approve(draft.id, "second time")
    assert again.revoked_at is None
    hist = repos.drafts.decision_history(draft.id)
    assert [bool(h.revoked_at) for h in hist] == [True, False]
    assert repos.drafts.approved_version(draft.id).content == "Better wording"
    assert repos.drafts.stats()["approvals_revoked"] == 1
    assert [r["final_content"] for r in repos.drafts.history()] == ["Better wording"]      # one row per draft


def test_saving_identical_text_does_not_revoke_the_approval(repos, draft):
    repos.drafts.approve(draft.id)
    repos.drafts.add_human_edit(draft.id, "  " + repos.drafts.latest_version(draft.id).content + "  ")
    assert repos.drafts.get(draft.id).status is DraftStatus.APPROVED and repos.drafts.get_decision(draft.id)


def test_approval_preserves_the_exact_text_with_a_fingerprint(repos, draft):
    text = "Line one.\n\n  Indented line with  double  spaces.\nRegards"
    repos.drafts.add_human_edit(draft.id, text)
    decision = repos.drafts.approve(draft.id)
    assert repos.drafts.approved_version(draft.id).content == text.strip()
    assert len(decision.content_sha256) == 64 and repos.drafts.verify_approval(draft.id) is True
    with repos.db.connect() as conn:                                # tampering with stored text is detected
        conn.execute("UPDATE draft_versions SET content = 'tampered' WHERE id = ?", (decision.version_id,))
    assert repos.drafts.verify_approval(draft.id) is False


def test_rejected_drafts_stay_final(repos, draft):
    repos.drafts.reject(draft.id)
    for call in (lambda: repos.drafts.add_human_edit(draft.id, "x"), lambda: repos.drafts.add_ai_version(draft.id, "x")):
        with pytest.raises(InvalidTransitionError):
            call()


def test_restore_adds_a_new_version_and_never_rewrites_history(repos, draft):
    repos.drafts.add_human_edit(draft.id, "Edited text")
    restored = repos.drafts.restore_version(draft.id, 1)
    assert restored.version_no == 3 and restored.content == "Dear Professor, thank you."
    assert (restored.operation, restored.instruction, restored.parent_version_no) == ("restore", "restored version 1", 2)
    assert [v.content for v in repos.drafts.versions(draft.id)] == [
        "Dear Professor, thank you.", "Edited text", "Dear Professor, thank you."]
    assert repos.drafts.get(draft.id).status is DraftStatus.HUMAN_EDITED


def test_stale_writes_are_refused_and_save_nothing(repos, draft):
    repos.drafts.add_human_edit(draft.id, "Someone else edited")             # now at version 2
    for call in (lambda: repos.drafts.add_ai_version(draft.id, "AI text", expected_version_no=1),
                 lambda: repos.drafts.add_human_edit(draft.id, "Mine", expected_version_no=1),
                 lambda: repos.drafts.approve(draft.id, expected_version_no=1),
                 lambda: repos.drafts.reject(draft.id, expected_version_no=1)):
        with pytest.raises(StaleDraftError):
            call()
    assert len(repos.drafts.versions(draft.id)) == 2 and repos.drafts.get(draft.id).status is DraftStatus.HUMAN_EDITED
    assert repos.drafts.approve(draft.id, expected_version_no=2).version_id == repos.drafts.latest_version(draft.id).id


def test_versions_are_append_only_and_sequential(repos, draft):
    repos.drafts.approve(draft.id)
    repos.drafts.add_human_edit(draft.id, "E1")
    repos.drafts.add_ai_version(draft.id, "A1")
    repos.drafts.approve(draft.id)
    repos.drafts.add_human_edit(draft.id, "E2")
    versions = repos.drafts.versions(draft.id)
    assert [v.version_no for v in versions] == [1, 2, 3, 4]
    assert [v.content for v in versions] == ["Dear Professor, thank you.", "E1", "A1", "E2"]
    stamps = [v.created_at for v in versions]
    assert stamps == sorted(stamps)


# ---------------------------------------------------------------- migration v3

def make_v2_database(path):
    conn = sqlite3.connect(path)
    conn.executescript(database.SCHEMA_V1 + database.SCHEMA_V2)
    conn.execute("PRAGMA user_version = 2")
    conn.execute("INSERT INTO emails (email_id, sender, subject, body, received_at, tags, imported_at) "
                 "VALUES ('EM001','a@b.example','S','B','2026-11-02 09:00','','2026-11-02T09:00:00')")
    conn.execute("INSERT INTO drafts (id, email_id, status, tone, created_at, updated_at) "
                 "VALUES (1,'EM001','approved','Formal','t','t')")
    conn.execute("INSERT INTO draft_versions (id, draft_id, version_no, content, author, tone, created_at) "
                 "VALUES (1,1,1,'Old approved text','ai','Formal','t')")
    conn.execute("INSERT INTO decisions (draft_id, decision, version_id, reason, decided_at) "
                 "VALUES (1,'approved',1,'fine','t')")
    conn.commit()
    conn.close()


def test_v2_database_upgrades_and_keeps_drafts_and_decisions(tmp_path):
    path = tmp_path / "v2.db"
    make_v2_database(path)
    repos = Repositories.open(path)
    assert database.Database(path).schema_version() >= 3
    assert repos.drafts.get(1).status is DraftStatus.APPROVED
    old = repos.drafts.latest_version(1)
    assert old.content == "Old approved text" and old.operation == "" and old.flags == [] and old.prompt_version == ""
    decision = repos.drafts.get_decision(1)
    assert decision.reason == "fine" and decision.revoked_at is None and decision.content_sha256 == ""
    assert repos.drafts.verify_approval(1) is True                    # legacy approval: no fingerprint, accepted


def test_migrated_approval_can_be_revoked_by_an_edit(tmp_path):
    path = tmp_path / "v2.db"
    make_v2_database(path)
    repos = Repositories.open(path)
    repos.drafts.add_human_edit(1, "New wording")
    assert repos.drafts.get_decision(1) is None and len(repos.drafts.decision_history(1)) == 1
    assert repos.drafts.approve(1).revoked_at is None


def test_only_one_active_decision_per_draft_but_revoked_ones_do_not_count(repos, draft):
    repos.drafts.approve(draft.id)
    version = repos.drafts.latest_version(draft.id)
    insert = ("INSERT INTO decisions (draft_id, decision, version_id, reason, decided_at) "
              "VALUES (?, 'approved', ?, '', 'x')")
    with pytest.raises(sqlite3.IntegrityError):
        with repos.db.connect() as conn:
            conn.execute(insert, (draft.id, version.id))
    with repos.db.connect() as conn:
        conn.execute("UPDATE decisions SET revoked_at = 'now' WHERE draft_id = ?", (draft.id,))
        conn.execute(insert, (draft.id, version.id))                  # allowed: the earlier one is revoked
