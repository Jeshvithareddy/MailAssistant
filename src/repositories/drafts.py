"""Drafts, their version history, and the human approval workflow.

Lifecycle (enforced by models.ALLOWED_TRANSITIONS):

    ai_suggested --edit--> human_edited --edit--> human_edited
         |   ^                  |   ^
         |   +---regenerate-----+   |
         +--------approve / reject--+

    approved --any new version (edit / AI revision)--> human_edited / ai_suggested   (approval REVOKED)
    rejected is FINAL.

"Approved" only records the decision and the exact text a human approved (with a SHA-256 fingerprint).
A revoked approval is kept as an audit record (revoked_at is set); it never counts as an active decision.
Versions are append-only: nothing here updates or deletes an earlier version.
Nothing in this project sends email.
"""
import hashlib
import json

from src.database import Database
from src.exceptions import InvalidTransitionError, NotFoundError, StaleDraftError
from src.models import (
    Decision, Draft, DraftAuthor, DraftOperation, DraftStatus, DraftVersion, Tone, can_transition, utc_now_iso,
)


def _draft(row) -> Draft:
    return Draft(id=row["id"], email_id=row["email_id"], analysis_id=row["analysis_id"],
                 status=DraftStatus(row["status"]), tone=Tone(row["tone"]),
                 created_at=row["created_at"], updated_at=row["updated_at"])


def _version(row) -> DraftVersion:
    return DraftVersion(id=row["id"], draft_id=row["draft_id"], version_no=row["version_no"],
                        content=row["content"], author=DraftAuthor(row["author"]),
                        tone=Tone(row["tone"]), instruction=row["instruction"],
                        provider=row["provider"], model=row["model"], created_at=row["created_at"],
                        operation=row["operation"], parent_version_no=row["parent_version_no"],
                        prompt_version=row["prompt_version"], flags=json.loads(row["flags"]))


def _decision(row) -> Decision:
    return Decision(id=row["id"], draft_id=row["draft_id"], decision=DraftStatus(row["decision"]),
                    version_id=row["version_id"], reason=row["reason"], decided_at=row["decided_at"],
                    content_sha256=row["content_sha256"], revoked_at=row["revoked_at"],
                    revoked_reason=row["revoked_reason"])


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class DraftRepository:
    def __init__(self, db: Database):
        self.db = db

    # ---------- internal helpers (all take an open connection: one transaction) ----------

    @staticmethod
    def _load(conn, draft_id: int) -> Draft:
        row = conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"Draft {draft_id} not found")
        return _draft(row)

    @staticmethod
    def _latest_version(conn, draft_id: int) -> DraftVersion:
        row = conn.execute("SELECT * FROM draft_versions WHERE draft_id = ? ORDER BY version_no DESC LIMIT 1",
                           (draft_id,)).fetchone()
        return _version(row)

    @staticmethod
    def _check(draft: Draft, target: DraftStatus) -> None:
        if not can_transition(draft.status, target):
            raise InvalidTransitionError(
                f"Draft {draft.id} is '{draft.status.value}' and cannot change to '{target.value}'")

    @staticmethod
    def _add_version(conn, draft_id: int, content: str, author: DraftAuthor, tone: Tone,
                     instruction: str, provider: str | None, model: str | None, *,
                     operation: str = "", parent_version_no: int | None = None,
                     prompt_version: str = "", flags: list[str] | None = None) -> DraftVersion:
        v = DraftVersion(content=content, author=author, tone=tone, instruction=instruction,
                         provider=provider, model=model, operation=operation,
                         parent_version_no=parent_version_no, prompt_version=prompt_version,
                         flags=flags or [])  # validates content/length
        next_no = conn.execute("SELECT COALESCE(MAX(version_no), 0) + 1 FROM draft_versions WHERE draft_id = ?",
                               (draft_id,)).fetchone()[0]
        cur = conn.execute(
            "INSERT INTO draft_versions (draft_id, version_no, content, author, tone, instruction, "
            "provider, model, created_at, operation, parent_version_no, prompt_version, flags) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (draft_id, next_no, v.content, author.value, tone.value, v.instruction, provider, model,
             utc_now_iso(), v.operation, v.parent_version_no, v.prompt_version, json.dumps(v.flags)))
        return _version(conn.execute("SELECT * FROM draft_versions WHERE id = ?", (cur.lastrowid,)).fetchone())

    @staticmethod
    def _check_fresh(latest: DraftVersion, expected_version_no: int | None) -> None:
        """Optimistic concurrency: refuse to write if someone added a version since the caller read the draft."""
        if expected_version_no is not None and latest.version_no != expected_version_no:
            raise StaleDraftError(
                f"The draft changed (now at version {latest.version_no}, expected {expected_version_no}). "
                "Nothing was saved; reload the draft and try again.")

    @staticmethod
    def _revoke_approval(conn, draft: Draft, why: str) -> None:
        """An approved draft just got a new version: withdraw the approval but keep it as a record."""
        if draft.status is DraftStatus.APPROVED:
            conn.execute("UPDATE decisions SET revoked_at = ?, revoked_reason = ? "
                         "WHERE draft_id = ? AND revoked_at IS NULL", (utc_now_iso(), why, draft.id))

    @staticmethod
    def _set_status(conn, draft_id: int, status: DraftStatus, tone: Tone | None = None) -> None:
        if tone is None:
            conn.execute("UPDATE drafts SET status = ?, updated_at = ? WHERE id = ?",
                         (status.value, utc_now_iso(), draft_id))
        else:
            conn.execute("UPDATE drafts SET status = ?, tone = ?, updated_at = ? WHERE id = ?",
                         (status.value, tone.value, utc_now_iso(), draft_id))

    # ---------- creating and changing drafts ----------

    def create(self, email_id: str, content: str, tone: Tone = Tone.PROFESSIONAL, *,
               provider: str | None = None, model: str | None = None, analysis_id: int | None = None,
               instruction: str = "", operation: str = DraftOperation.GENERATE.value,
               prompt_version: str = "", flags: list[str] | None = None) -> Draft:
        """Store a new AI-generated draft (status: ai_suggested, version 1, author: ai)."""
        tone = Tone(tone)
        now = utc_now_iso()
        with self.db.connect() as conn:
            cur = conn.execute(
                "INSERT INTO drafts (email_id, analysis_id, status, tone, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?)",
                (email_id, analysis_id, DraftStatus.AI_SUGGESTED.value, tone.value, now, now))
            draft_id = cur.lastrowid
            self._add_version(conn, draft_id, content, DraftAuthor.AI, tone, instruction, provider, model,
                              operation=str(operation), prompt_version=prompt_version, flags=flags)
            return self._load(conn, draft_id)

    def add_ai_version(self, draft_id: int, content: str, tone: Tone | None = None, *,
                       instruction: str = "", provider: str | None = None, model: str | None = None,
                       operation: str = DraftOperation.REGENERATE.value, prompt_version: str = "",
                       flags: list[str] | None = None, expected_version_no: int | None = None) -> DraftVersion:
        """Record a regenerated / shortened / re-toned AI version. Status returns to ai_suggested.

        If the draft was approved, that approval is revoked (the approved text itself stays in the history).
        expected_version_no: raise StaleDraftError if the latest version is not this one.
        """
        with self.db.connect() as conn:
            draft = self._load(conn, draft_id)
            self._check(draft, DraftStatus.AI_SUGGESTED)
            latest = self._latest_version(conn, draft_id)
            self._check_fresh(latest, expected_version_no)
            tone = Tone(tone) if tone is not None else draft.tone
            version = self._add_version(conn, draft_id, content, DraftAuthor.AI, tone, instruction, provider, model,
                                        operation=str(operation), parent_version_no=latest.version_no,
                                        prompt_version=prompt_version, flags=flags)
            self._revoke_approval(conn, draft, f"{operation} after approval")
            self._set_status(conn, draft_id, DraftStatus.AI_SUGGESTED, tone)
            return version

    def add_human_edit(self, draft_id: int, content: str, *, flags: list[str] | None = None,
                       expected_version_no: int | None = None, operation: str = DraftOperation.MANUAL_EDIT.value,
                       instruction: str = "manual edit") -> DraftVersion:
        """Record a manual edit. Status becomes human_edited. Identical text creates no new version.

        If the draft was approved, that approval is revoked (the approved text itself stays in the history).
        """
        with self.db.connect() as conn:
            draft = self._load(conn, draft_id)
            self._check(draft, DraftStatus.HUMAN_EDITED)
            latest = self._latest_version(conn, draft_id)
            self._check_fresh(latest, expected_version_no)
            if content.strip() == latest.content:
                return latest
            version = self._add_version(conn, draft_id, content, DraftAuthor.HUMAN, draft.tone, instruction,
                                        None, None, operation=str(operation), parent_version_no=latest.version_no,
                                        flags=flags)
            self._revoke_approval(conn, draft, f"{operation} after approval")
            self._set_status(conn, draft_id, DraftStatus.HUMAN_EDITED)
            return version

    def restore_version(self, draft_id: int, version_no: int, *, flags: list[str] | None = None) -> DraftVersion:
        """Make an older version's text current by adding a NEW version (history is never rewritten)."""
        old = self.get_version(draft_id, version_no)
        return self.add_human_edit(draft_id, old.content, flags=flags, operation=DraftOperation.RESTORE.value,
                                   instruction=f"restored version {version_no}")

    def approve(self, draft_id: int, reason: str = "", *, expected_version_no: int | None = None) -> Decision:
        """Human approval: records the exact latest text as approved. The email is NOT sent.

        Pass expected_version_no (the version the human was looking at) to be sure that exact text is approved.
        """
        return self._decide(draft_id, DraftStatus.APPROVED, reason, expected_version_no)

    def reject(self, draft_id: int, reason: str = "", *, expected_version_no: int | None = None) -> Decision:
        return self._decide(draft_id, DraftStatus.REJECTED, reason, expected_version_no)

    def _decide(self, draft_id: int, outcome: DraftStatus, reason: str,
                expected_version_no: int | None = None) -> Decision:
        with self.db.connect() as conn:
            draft = self._load(conn, draft_id)
            self._check(draft, outcome)
            latest = self._latest_version(conn, draft_id)
            self._check_fresh(latest, expected_version_no)
            cur = conn.execute(
                "INSERT INTO decisions (draft_id, decision, version_id, reason, decided_at, content_sha256) "
                "VALUES (?,?,?,?,?,?)",
                (draft_id, outcome.value, latest.id, (reason or "").strip(), utc_now_iso(),
                 fingerprint(latest.content)))
            self._set_status(conn, draft_id, outcome)
            return _decision(conn.execute("SELECT * FROM decisions WHERE id = ?", (cur.lastrowid,)).fetchone())

    # ---------- reading ----------

    def get(self, draft_id: int) -> Draft:
        with self.db.connect() as conn:
            return self._load(conn, draft_id)

    def versions(self, draft_id: int) -> list[DraftVersion]:
        """Full history, oldest first."""
        with self.db.connect() as conn:
            self._load(conn, draft_id)  # raises NotFoundError for unknown drafts
            rows = conn.execute("SELECT * FROM draft_versions WHERE draft_id = ? ORDER BY version_no",
                                (draft_id,)).fetchall()
        return [_version(r) for r in rows]

    def get_version(self, draft_id: int, version_no: int) -> DraftVersion:
        with self.db.connect() as conn:
            self._load(conn, draft_id)
            row = conn.execute("SELECT * FROM draft_versions WHERE draft_id = ? AND version_no = ?",
                               (draft_id, version_no)).fetchone()
        if row is None:
            raise NotFoundError(f"Draft {draft_id} has no version {version_no}")
        return _version(row)

    def latest_version(self, draft_id: int) -> DraftVersion:
        with self.db.connect() as conn:
            self._load(conn, draft_id)
            return self._latest_version(conn, draft_id)

    def get_decision(self, draft_id: int) -> Decision | None:
        """The ACTIVE decision (a revoked approval is not active). See decision_history for all of them."""
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM decisions WHERE draft_id = ? AND revoked_at IS NULL",
                               (draft_id,)).fetchone()
        return _decision(row) if row else None

    def decision_history(self, draft_id: int) -> list[Decision]:
        """Every decision ever made on this draft, including revoked approvals (oldest first)."""
        with self.db.connect() as conn:
            self._load(conn, draft_id)
            rows = conn.execute("SELECT * FROM decisions WHERE draft_id = ? ORDER BY id", (draft_id,)).fetchall()
        return [_decision(r) for r in rows]

    def verify_approval(self, draft_id: int) -> bool:
        """True if the active approval's stored text still matches its fingerprint (tamper check).
        Approvals made before Stage 6 have no fingerprint and are accepted if their version row exists."""
        decision = self.get_decision(draft_id)
        version = self.approved_version(draft_id)
        if decision is None or version is None:
            return False
        return not decision.content_sha256 or decision.content_sha256 == fingerprint(version.content)

    def approved_version(self, draft_id: int) -> DraftVersion | None:
        """The exact text a human approved (None if not approved)."""
        decision = self.get_decision(draft_id)
        if decision is None or decision.decision != DraftStatus.APPROVED:
            return None
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM draft_versions WHERE id = ?", (decision.version_id,)).fetchone()
        return _version(row)

    def list_drafts(self, status: DraftStatus | None = None, email_id: str | None = None) -> list[Draft]:
        sql, conds, params = "SELECT * FROM drafts", [], []
        if status is not None:
            conds.append("status = ?")
            params.append(DraftStatus(status).value)
        if email_id is not None:
            conds.append("email_id = ?")
            params.append(email_id)
        if conds:
            sql += " WHERE " + " AND ".join(conds)
        sql += " ORDER BY id DESC"
        with self.db.connect() as conn:
            return [_draft(r) for r in conn.execute(sql, params).fetchall()]

    def pending(self) -> list[Draft]:
        """Drafts awaiting a human decision (ai_suggested or human_edited)."""
        with self.db.connect() as conn:
            rows = conn.execute("SELECT * FROM drafts WHERE status IN ('ai_suggested','human_edited') "
                                "ORDER BY id DESC").fetchall()
        return [_draft(r) for r in rows]

    def history(self) -> list[dict]:
        """One row per draft for the History page and CSV export (newest first)."""
        sql = """
            SELECT d.id AS draft_id, d.email_id, e.subject, e.sender, d.status, d.tone,
                   d.created_at, d.updated_at,
                   (SELECT COUNT(*) FROM draft_versions v WHERE v.draft_id = d.id) AS versions,
                   (SELECT COUNT(*) FROM draft_versions v
                     WHERE v.draft_id = d.id AND v.author = 'human') AS human_edits,
                   dec.decision, dec.reason AS decision_reason, dec.decided_at,
                   fv.content AS final_content
              FROM drafts d
              JOIN emails e ON e.email_id = d.email_id
              LEFT JOIN decisions dec ON dec.draft_id = d.id AND dec.revoked_at IS NULL
              LEFT JOIN draft_versions fv ON fv.id = dec.version_id
             ORDER BY d.id DESC"""
        with self.db.connect() as conn:
            return [dict(r) for r in conn.execute(sql).fetchall()]

    def stats(self) -> dict:
        """Counts for the Dashboard and Analytics pages."""
        with self.db.connect() as conn:
            by_status = {s.value: 0 for s in DraftStatus}
            for r in conn.execute("SELECT status, COUNT(*) AS n FROM drafts GROUP BY status"):
                by_status[r["status"]] = r["n"]
            approved_edited = conn.execute(
                "SELECT COUNT(*) FROM drafts d WHERE d.status = 'approved' AND EXISTS "
                "(SELECT 1 FROM draft_versions v WHERE v.draft_id = d.id AND v.author = 'human')").fetchone()[0]
            revoked = conn.execute("SELECT COUNT(*) FROM decisions WHERE revoked_at IS NOT NULL").fetchone()[0]
        approved, rejected = by_status["approved"], by_status["rejected"]
        decided = approved + rejected
        return {
            "total": sum(by_status.values()),
            **by_status,
            "pending": by_status["ai_suggested"] + by_status["human_edited"],
            "decided": decided,
            "approval_rate": (approved / decided) if decided else None,
            "approved_unedited": approved - approved_edited,
            "approved_after_edit": approved_edited,
            "approvals_revoked": revoked,
        }
