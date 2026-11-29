"""The email analysis engine (Stage 5).

analyze_email(): one email  ->  AnalysisOutcome
analyze_batch(): many emails ->  BatchResult   (never crashes on one bad email)

Pipeline for one email:
  load email -> duplicate check -> clean/scan/truncate -> build prompts -> provider.generate()
  -> validate (strict pydantic model + category must be an ACTIVE category + canary not leaked)
  -> at most ONE repair attempt if invalid -> priority from urgency thresholds -> review reasons
  -> save through the repository.
Nothing invalid is ever saved. Only sender, subject, body and received_at ever reach the prompt;
the ground-truth columns of the email are never read or modified.
The analyzer has no code path that sends email or calls any tool.
"""
import logging
import time
from dataclasses import dataclass, field
from typing import Callable, Mapping, Sequence

from pydantic import ValidationError

from src.exceptions import (LLMAuthError, LLMBadRequestError, LLMConfigError, LLMError,
                            LLMResponseError, NotFoundError, PromptLeakError)
from src.llm.base import TASK_ANALYSIS, LLMProvider, LLMRequest
from src.models import Analysis, AnalysisOutput, AppSettings
from src.preprocessing import prepare_email
from src.prompts import (PROMPT_VERSION, build_repair_suffix, build_system_prompt, build_user_prompt,
                         describe_validation_errors, new_canary)
from src.repositories import Repositories
from src.scoring import review_reasons, urgency_to_priority

log = logging.getLogger(__name__)

STATUS_CREATED = "created"
STATUS_EXISTING = "existing"
STATUS_FAILED = "failed"

# Errors that will hit every email the same way: a batch stops instead of repeating them.
FATAL_ERRORS = (LLMAuthError, LLMConfigError, LLMBadRequestError)

MAX_OUTPUT_TOKENS = 700


@dataclass(frozen=True)
class AnalysisOutcome:
    email_id: str
    status: str                                   # created | existing | failed
    analysis: Analysis | None = None
    error: str | None = None
    error_type: str | None = None
    fatal: bool = False                           # True: retrying other emails is pointless
    llm_calls: int = 0                            # generate() calls made (1 + repairs)
    redactions: Mapping[str, int] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status != STATUS_FAILED


@dataclass(frozen=True)
class BatchResult:
    outcomes: list[AnalysisOutcome]
    skipped: list[str]                            # ids never attempted because the batch aborted
    aborted: bool = False
    abort_reason: str | None = None

    def _count(self, status: str) -> int:
        return sum(1 for o in self.outcomes if o.status == status)

    @property
    def created(self) -> int:
        return self._count(STATUS_CREATED)

    @property
    def existing(self) -> int:
        return self._count(STATUS_EXISTING)

    @property
    def failed(self) -> int:
        return self._count(STATUS_FAILED)


class EmailAnalyzer:
    def __init__(self, repos: Repositories, provider: LLMProvider, *, settings: AppSettings | None = None,
                 max_repairs: int = 1, sleep: Callable[[float], None] = time.sleep):
        if not 0 <= max_repairs <= 3:
            raise ValueError("max_repairs must be between 0 and 3")
        self.repos = repos
        self.provider = provider
        self._settings = settings
        self.max_repairs = max_repairs
        self._sleep = sleep

    # ------------------------------------------------------------------ public

    def current_settings(self) -> AppSettings:
        """Settings given at construction, else the saved ones (so Settings-page changes apply)."""
        return self._settings or self.repos.settings.load()

    def analyze_email(self, email_id: str, *, force: bool = False,
                      settings: AppSettings | None = None) -> AnalysisOutcome:
        """Analyse one email. Raises NotFoundError for an unknown id.

        force=False: if this provider+model+prompt version already analysed it, return that record.
        force=True : run again and keep the new record as extra history.
        """
        settings = settings or self.current_settings()
        email = self.repos.emails.get(email_id)

        if not force:
            existing = self.repos.analyses.find(email_id, self.provider.name, self.provider.model, PROMPT_VERSION)
            if existing:
                return AnalysisOutcome(email_id, STATUS_EXISTING, analysis=existing)

        categories = self.repos.categories.list_categories(active_only=True)
        if not categories:
            return self._failed(email_id, "No active categories are configured", "LLMConfigError", fatal=True)
        names = [c.name for c in categories]

        prepared = prepare_email(email.sender, email.subject, email.body, settings.max_email_chars)
        canary = new_canary()
        system = build_system_prompt(categories, canary)
        base_user = build_user_prompt(prepared, email.received_at)

        calls = 0
        redactions: Mapping[str, int] = {}
        user = base_user
        problems: list[str] = []
        output: AnalysisOutput | None = None

        for attempt in range(self.max_repairs + 1):
            request = LLMRequest(system=system, user=user, task=TASK_ANALYSIS, json_output=True,
                                 temperature=0.0, max_output_tokens=MAX_OUTPUT_TOKENS,
                                 metadata={"allowed_categories": names})
            calls += 1
            try:
                response = self.provider.generate(request)
            except LLMResponseError:                   # empty / truncated / not JSON: repairable
                problems = ["reply: was empty, cut off or not a single JSON object"]
            except LLMError as exc:                    # auth, quota, timeout, blocked ... (already retried)
                log.warning("Analysis of %s failed: %s", email_id, type(exc).__name__)
                return self._failed(email_id, str(exc), type(exc).__name__,
                                    fatal=isinstance(exc, FATAL_ERRORS), calls=calls)
            else:
                redactions = response.redactions
                if canary in response.text:
                    log.warning("Analysis of %s rejected: reply contained the prompt canary", email_id)
                    return self._failed(email_id, "The reply repeated hidden instructions and was discarded",
                                        PromptLeakError.__name__, calls=calls, redactions=redactions)
                output, problems = self._validate(response.data, names)
                if output is not None:
                    break

            if attempt < self.max_repairs:
                user = base_user + build_repair_suffix(problems)

        if output is None:
            detail = "; ".join(problems)
            return self._failed(email_id, f"Invalid AI output after {calls} attempt(s): {detail}",
                                LLMResponseError.__name__, calls=calls, redactions=redactions)

        priority = urgency_to_priority(output.urgency_score, settings.priority_thresholds)
        injection = prepared.injection.flagged
        reasons = review_reasons(output.confidence, settings.confidence_threshold, injection, prepared.truncated)
        kwargs = dict(priority=priority, provider=self.provider.name, model=self.provider.model,
                      needs_review=bool(reasons), injection_flag=injection,
                      injection_matches=prepared.injection.matches, review_reasons=reasons,
                      prompt_version=PROMPT_VERSION)
        if force:
            saved, created = self.repos.analyses.save(email_id, output, **kwargs), True
        else:
            saved, created = self.repos.analyses.save_once(email_id, output, **kwargs)
        return AnalysisOutcome(email_id, STATUS_CREATED if created else STATUS_EXISTING, analysis=saved,
                               llm_calls=calls, redactions=redactions)

    def analyze_batch(self, email_ids: Sequence[str] | None = None, *, force: bool = False,
                      on_progress: Callable[[int, int, AnalysisOutcome], None] | None = None,
                      min_interval_seconds: float = 0.0,
                      max_consecutive_failures: int = 5) -> BatchResult:
        """Analyse many emails. One failure never stops the batch, except:
        * a fatal error (bad key, bad config, bad model name) aborts at once;
        * `max_consecutive_failures` failures in a row abort (circuit breaker: provider is down/out of quota).
        Duplicate ids in the list are analysed once. `min_interval_seconds` spaces out API calls
        (useful for free-tier rate limits).
        """
        if email_ids is None:
            email_ids = [e.email_id for e in self.repos.emails.list_emails()]
        ids = list(dict.fromkeys(email_ids))
        settings = self.current_settings()

        outcomes: list[AnalysisOutcome] = []
        consecutive = 0
        last_call = None
        for index, email_id in enumerate(ids):
            if min_interval_seconds > 0 and last_call is not None:
                wait = min_interval_seconds - (time.monotonic() - last_call)
                if wait > 0:
                    self._sleep(wait)
            try:
                outcome = self.analyze_email(email_id, force=force, settings=settings)
            except NotFoundError as exc:
                outcome = self._failed(email_id, str(exc), "NotFoundError")
            except Exception as exc:                   # keep the batch alive; the type is recorded
                log.exception("Unexpected error analysing %s", email_id)
                outcome = self._failed(email_id, f"Unexpected error: {type(exc).__name__}", type(exc).__name__)
            outcomes.append(outcome)
            if outcome.llm_calls:
                last_call = time.monotonic()
            if on_progress:
                on_progress(index + 1, len(ids), outcome)

            if outcome.status == STATUS_FAILED:
                consecutive += 1
                if outcome.fatal:
                    return BatchResult(outcomes, ids[index + 1:], True,
                                       f"Stopped: {outcome.error_type} - {outcome.error}")
                if consecutive >= max_consecutive_failures:
                    return BatchResult(outcomes, ids[index + 1:], True,
                                       f"Stopped after {consecutive} failures in a row (last: {outcome.error_type})")
            else:
                consecutive = 0
        return BatchResult(outcomes, [])

    # ---------------------------------------------------------------- internals

    @staticmethod
    def _validate(data: dict | None, active_names: list[str]) -> tuple[AnalysisOutput | None, list[str]]:
        if not isinstance(data, dict):
            return None, ["reply: was not a JSON object"]
        try:
            output = AnalysisOutput.model_validate(data)
        except ValidationError as exc:
            return None, describe_validation_errors(exc)
        lookup = {" ".join(n.split()).casefold(): n for n in active_names}
        canonical = lookup.get(" ".join(output.category.split()).casefold())
        if canonical is None:
            return None, ["category: must be exactly one of the listed category names"]
        return output.model_copy(update={"category": canonical}), []

    @staticmethod
    def _failed(email_id: str, error: str, error_type: str, *, fatal: bool = False, calls: int = 0,
                redactions: Mapping[str, int] | None = None) -> AnalysisOutcome:
        return AnalysisOutcome(email_id, STATUS_FAILED, error=error, error_type=error_type, fatal=fatal,
                               llm_calls=calls, redactions=redactions or {})
