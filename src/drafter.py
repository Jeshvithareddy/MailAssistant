"""The AI Draft Assistant (Stage 6).

Operations (all produce a NEW version; earlier versions are never changed):
    generate / regenerate / shorten / expand / make_more_professional / change_tone   -> call the LLM
    edit / restore_version                                                              -> human actions, no LLM
    approve / reject                                                                    -> human decisions

Safety summary
    * The email, its analysis and any draft being revised are untrusted data (wrapped, never instructions).
    * PII redaction happens inside the provider for external providers (Stage 4).
    * Output is validated (draft_checks.py); a hidden canary word detects leaked instructions.
    * Spam / suspicious / injection emails are refused unless force=True.
    * An AI result is only saved if the draft did not change while the model was working (StaleDraftError).
    * Approval needs a human call; flagged drafts (placeholders, unverified facts) need acknowledgement.
    * There is NO code path that sends, schedules or simulates sending an email.
"""
import logging
from dataclasses import dataclass, field
from typing import Mapping

from src.draft_checks import (blocking_flags, clean_model_text, find_placeholders, hard_problems,
                              placeholder_flag, unverified_flag, unverified_items, MAX_DRAFT_CHARS)
from src.draft_prompts import (DRAFT_PROMPT_VERSION, build_draft_repair_suffix, build_draft_system_prompt,
                               build_draft_user_prompt)
from src.exceptions import (DraftNotReadyError, InvalidTransitionError, LLMError, LLMResponseError,
                            PromptLeakError, StaleDraftError)
from src.llm.base import TASK_DRAFT, LLMProvider, LLMRequest
from src.models import (Analysis, AppSettings, Decision, Draft, DraftOperation, DraftStatus, DraftVersion,
                        Provider, Tone, can_transition)
from src.preprocessing import prepare_email
from src.prompts import new_canary
from src.repositories import Repositories

log = logging.getLogger(__name__)

STATUS_OK = "ok"
STATUS_FAILED = "failed"
STATUS_REFUSED = "refused"       # nothing was sent to the AI; a rule stopped the operation

SPAM_CATEGORY = "Spam / Suspicious"
MAX_OUTPUT_TOKENS = 900
TEMPERATURE = {DraftOperation.GENERATE: 0.4, DraftOperation.REGENERATE: 0.8}
REVISIONS = (DraftOperation.SHORTEN, DraftOperation.EXPAND, DraftOperation.MORE_PROFESSIONAL,
             DraftOperation.CHANGE_TONE)


@dataclass(frozen=True)
class DraftOutcome:
    status: str
    draft: Draft | None = None
    version: DraftVersion | None = None
    error: str | None = None
    error_type: str | None = None
    llm_calls: int = 0
    redactions: Mapping[str, int] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status == STATUS_OK

    @property
    def flags(self) -> list[str]:
        return self.version.flags if self.version else []


class _Stop(Exception):
    """Internal: ends an operation with a failed/refused outcome."""

    def __init__(self, status: str, error: str, error_type: str, calls: int = 0, redactions=None):
        super().__init__(error)
        self.status, self.error, self.error_type = status, error, error_type
        self.calls, self.redactions = calls, redactions or {}

    def outcome(self) -> DraftOutcome:
        return DraftOutcome(self.status, error=self.error, error_type=self.error_type,
                            llm_calls=self.calls, redactions=self.redactions)


def display_name(sender: str) -> str:
    """'Prof. Nair <nair@x.example>' -> 'Prof. Nair'; a bare address gives ''."""
    name = sender.split("<")[0].strip().strip('"') if "<" in sender else ""
    return name if "@" not in name else ""


class DraftAssistant:
    def __init__(self, repos: Repositories, provider: LLMProvider, *, settings: AppSettings | None = None,
                 max_repairs: int = 1):
        if not 0 <= max_repairs <= 3:
            raise ValueError("max_repairs must be between 0 and 3")
        self.repos = repos
        self.provider = provider
        self._settings = settings
        self.max_repairs = max_repairs

    def current_settings(self) -> AppSettings:
        return self._settings or self.repos.settings.load()

    # ================================================================ LLM operations

    def generate(self, email_id: str, tone: Tone | str | None = None, *, instruction: str = "",
                 force: bool = False, new_draft: bool = False) -> DraftOutcome:
        """Create a new draft (status ai_suggested, never approved). Raises NotFoundError for an unknown email.

        If the email already has a pending or approved draft, nothing is created (use regenerate, or
        new_draft=True to deliberately start another one).
        """
        email = self.repos.emails.get(email_id)
        settings = self.current_settings()
        try:
            if not new_draft:
                for existing in self.repos.drafts.list_drafts(email_id=email_id):
                    if existing.status is not DraftStatus.REJECTED:
                        raise _Stop(STATUS_REFUSED, f"This email already has draft {existing.id} "
                                    f"({existing.status.value}). Regenerate it, or start another with new_draft=True.",
                                    "DraftExists")
            tone = self._tone(tone, settings)
            analysis = self.repos.analyses.get_latest(email_id)
            text, flags, calls, redactions = self._compose(
                email, analysis, DraftOperation.GENERATE, tone, instruction, None, settings, force)
            draft = self.repos.drafts.create(
                email_id, text, tone, provider=self.provider.name.value, model=self.provider.model,
                analysis_id=analysis.id if analysis else None, instruction=instruction.strip(),
                operation=DraftOperation.GENERATE.value, prompt_version=DRAFT_PROMPT_VERSION, flags=flags)
            return DraftOutcome(STATUS_OK, draft, self.repos.drafts.latest_version(draft.id),
                                llm_calls=calls, redactions=redactions)
        except _Stop as stop:
            return stop.outcome()

    def regenerate(self, draft_id: int, *, tone: Tone | str | None = None, instruction: str = "",
                   force: bool = False) -> DraftOutcome:
        """A fresh AI version written from the email (not from the current text)."""
        return self._ai_version(draft_id, DraftOperation.REGENERATE, tone, instruction, force)

    def shorten(self, draft_id: int, *, instruction: str = "") -> DraftOutcome:
        return self._ai_version(draft_id, DraftOperation.SHORTEN, None, instruction)

    def expand(self, draft_id: int, *, instruction: str = "") -> DraftOutcome:
        return self._ai_version(draft_id, DraftOperation.EXPAND, None, instruction)

    def make_more_professional(self, draft_id: int, *, instruction: str = "") -> DraftOutcome:
        return self._ai_version(draft_id, DraftOperation.MORE_PROFESSIONAL, None, instruction)

    def change_tone(self, draft_id: int, tone: Tone | str, *, instruction: str = "") -> DraftOutcome:
        return self._ai_version(draft_id, DraftOperation.CHANGE_TONE, tone, instruction)

    # ================================================================ human actions (no LLM)

    def edit(self, draft_id: int, text: str, *, expected_version_no: int | None = None) -> DraftVersion:
        """Save the human's own wording as a new version. An approved draft loses its approval."""
        cleaned = (text or "").strip()
        if len(cleaned) < 1:
            raise ValueError("The draft text cannot be empty")
        if len(cleaned) > MAX_DRAFT_CHARS:
            raise ValueError(f"The draft text is longer than {MAX_DRAFT_CHARS} characters")
        return self.repos.drafts.add_human_edit(draft_id, cleaned, flags=placeholder_flag(find_placeholders(cleaned)),
                                                expected_version_no=expected_version_no)

    def restore_version(self, draft_id: int, version_no: int) -> DraftVersion:
        """Bring an older version's text back as a NEW version."""
        old = self.repos.drafts.get_version(draft_id, version_no)
        return self.repos.drafts.restore_version(draft_id, version_no, flags=old.flags)

    def approve(self, draft_id: int, reason: str = "", *, expected_version_no: int | None = None,
                acknowledge_flags: bool = False) -> Decision:
        """Record that a human approved the exact text of a version. NOTHING is sent.

        Unresolved [PLACEHOLDERS] and unverified facts block approval unless acknowledge_flags=True
        (the acknowledgement is written into the decision reason).
        """
        version = (self.repos.drafts.get_version(draft_id, expected_version_no) if expected_version_no
                   else self.repos.drafts.latest_version(draft_id))
        flags = blocking_flags(placeholder_flag(find_placeholders(version.content))
                               + [f for f in version.flags if f.startswith("unverified:")])
        note = (reason or "").strip()
        if flags:
            if not acknowledge_flags:
                raise DraftNotReadyError("This draft needs attention before approval: " + "; ".join(flags)
                                         + ". Edit the text, or approve with acknowledge_flags=True.")
            note = (note + " " if note else "") + "[approved with flags: " + "; ".join(flags) + "]"
        return self.repos.drafts.approve(draft_id, note, expected_version_no=version.version_no)

    def reject(self, draft_id: int, reason: str = "", *, expected_version_no: int | None = None) -> Decision:
        return self.repos.drafts.reject(draft_id, reason, expected_version_no=expected_version_no)

    # ================================================================ internals

    def _ai_version(self, draft_id: int, operation: DraftOperation, tone, instruction: str,
                    force: bool = False) -> DraftOutcome:
        settings = self.current_settings()
        draft = self.repos.drafts.get(draft_id)                       # NotFoundError for unknown ids
        try:
            if not can_transition(draft.status, DraftStatus.AI_SUGGESTED):
                raise _Stop(STATUS_REFUSED, f"Draft {draft_id} is '{draft.status.value}' and cannot be changed",
                            InvalidTransitionError.__name__)
            if operation is DraftOperation.CHANGE_TONE and tone is None:
                raise _Stop(STATUS_REFUSED, "Choose a tone", "ValueError")
            latest = self.repos.drafts.latest_version(draft_id)
            new_tone = self._tone(tone, settings) if tone is not None else draft.tone
            email = self.repos.emails.get(draft.email_id)
            analysis = (self.repos.analyses.get(draft.analysis_id) if draft.analysis_id
                        else self.repos.analyses.get_latest(draft.email_id))
            base = latest.content if operation in REVISIONS else None
            text, flags, calls, redactions = self._compose(
                email, analysis, operation, new_tone, instruction, base, settings, force)
            version = self.repos.drafts.add_ai_version(
                draft_id, text, new_tone, instruction=instruction.strip(), provider=self.provider.name.value,
                model=self.provider.model, operation=operation.value, prompt_version=DRAFT_PROMPT_VERSION,
                flags=flags, expected_version_no=latest.version_no)
            return DraftOutcome(STATUS_OK, self.repos.drafts.get(draft_id), version, llm_calls=calls,
                                redactions=redactions)
        except _Stop as stop:
            return stop.outcome()
        except StaleDraftError as exc:
            return DraftOutcome(STATUS_FAILED, error=str(exc), error_type=StaleDraftError.__name__)

    @staticmethod
    def _tone(tone, settings: AppSettings) -> Tone:
        tone = Tone(tone) if tone is not None else settings.default_tone
        if tone is Tone.CUSTOM and not settings.custom_tone_description.strip():
            raise _Stop(STATUS_REFUSED, "The Custom tone needs a description in Settings", "ValueError")
        return tone

    def _compose(self, email, analysis: Analysis | None, operation: DraftOperation, tone: Tone,
                 instruction: str, base_text: str | None, settings: AppSettings, force: bool):
        """Ask the model, validate, and return (text, flags, llm_calls, redactions). Raises _Stop on failure."""
        prepared = prepare_email(email.sender, email.subject, email.body, settings.max_email_chars)
        generating = operation in (DraftOperation.GENERATE, DraftOperation.REGENERATE)

        risky = (analysis is not None and analysis.category == SPAM_CATEGORY) or prepared.injection.flagged
        if generating and risky and not force:
            why = ("it contains instructions aimed at an AI" if prepared.injection.flagged
                   else "it was classified as Spam / Suspicious")
            raise _Stop(STATUS_REFUSED, f"Not drafting a reply: {why}. Replying to such mail can be unsafe. "
                        "Use force=True only if you are sure.", "DraftRefused")

        canary = new_canary()
        system = build_draft_system_prompt(canary, settings.user_name)
        base_user = build_draft_user_prompt(
            prepared=prepared, received_at=email.received_at, analysis=analysis, operation=operation, tone=tone,
            custom_tone=settings.custom_tone_description, instruction=instruction, current_draft=base_text,
            user_name=settings.user_name)
        sources = self._sources(email, analysis, instruction)

        calls, user, problems, text, redactions = 0, base_user, [], None, {}
        for attempt in range(self.max_repairs + 1):
            request = LLMRequest(
                system=system, user=user, task=TASK_DRAFT, json_output=False,
                temperature=TEMPERATURE.get(operation, 0.3), max_output_tokens=MAX_OUTPUT_TOKENS,
                metadata={"tone": tone.value, "operation": operation.value, "subject": email.subject,
                          "recipient_name": display_name(email.sender), "base_text": base_text or ""})
            calls += 1
            try:
                response = self.provider.generate(request)
            except LLMResponseError:
                problems = ["reply: was empty or cut off"]
            except LLMError as exc:
                log.warning("Drafting for %s failed: %s", email.email_id, type(exc).__name__)
                raise _Stop(STATUS_FAILED, str(exc), type(exc).__name__, calls, redactions) from None
            else:
                redactions = response.redactions
                if canary in response.text:
                    log.warning("Draft for %s rejected: reply contained the prompt canary", email.email_id)
                    raise _Stop(STATUS_FAILED, "The reply repeated hidden instructions and was discarded",
                                PromptLeakError.__name__, calls, redactions)
                text = clean_model_text(response.text)
                problems = hard_problems(text, sources)
                if not problems:
                    break
            if attempt < self.max_repairs:
                user = base_user + build_draft_repair_suffix(problems)
        else:
            raise _Stop(STATUS_FAILED, f"Invalid draft after {calls} attempt(s): " + "; ".join(problems),
                        LLMResponseError.__name__, calls, redactions)

        flags = placeholder_flag(find_placeholders(text)) + unverified_flag(unverified_items(text, sources))
        if analysis is None:
            flags.append("no_analysis")
        else:
            if analysis.provider is Provider.MOCK and self.provider.name is not Provider.MOCK:
                flags.append("analysis_from_mock")
            if not analysis.needs_reply:
                flags.append("analysis_says_no_reply_needed")
        if prepared.injection.flagged:
            flags.append("injection_suspected")
        if prepared.truncated:
            flags.append("email_truncated")
        if force and risky:
            flags.append("forced_despite_risk")
        return text, flags, calls, redactions

    @staticmethod
    def _sources(email, analysis: Analysis | None, instruction: str) -> str:
        """Everything a draft may legitimately repeat. The CURRENT DRAFT is deliberately excluded, so facts that
        were already flagged as unverified stay flagged through later rewrites."""
        parts = [email.sender, email.subject, email.body, instruction]
        if analysis is not None:
            parts += [analysis.summary, analysis.intent, analysis.required_action, analysis.reason,
                      analysis.urgency_reason, " ".join(analysis.important_dates)]
        return "\n".join(parts)
