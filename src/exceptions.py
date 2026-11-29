"""Project-specific exceptions."""


class AppError(Exception):
    """Base class for expected, handled errors."""


class NotFoundError(AppError):
    """A requested record does not exist."""


class DuplicateError(AppError):
    """A record that must be unique already exists."""


class InvalidTransitionError(AppError):
    """A draft was moved to a state that is not allowed from its current state."""


class ProtectedCategoryError(AppError):
    """An attempt to rename or deactivate the protected fallback category."""


class MigrationError(AppError):
    """A database migration failed (the database is left at its previous version)."""


# ---------------------------------------------------------------------------
# LLM provider errors. `retryable` tells the retry loop whether trying again can help.
# Messages never contain API keys or email content.
# ---------------------------------------------------------------------------


class LLMError(AppError):
    retryable = False

    def __init__(self, message: str, *, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class LLMConfigError(LLMError):
    """Missing API key, SDK not installed, or invalid configuration."""


class LLMAuthError(LLMError):
    """The provider rejected the API key or permissions."""


class LLMBadRequestError(LLMError):
    """The request itself was rejected (bad model name, invalid parameters)."""


class LLMContentBlockedError(LLMError):
    """The provider refused or blocked the content (safety filter or refusal)."""


class LLMResponseError(LLMError):
    """The reply was empty, cut off, or not the JSON we asked for."""


class LLMRateLimitError(LLMError):
    retryable = True


class LLMTimeoutError(LLMError):
    retryable = True


class LLMConnectionError(LLMError):
    retryable = True


class LLMServerError(LLMError):
    retryable = True


class PromptLeakError(LLMResponseError):
    """The reply repeated the secret marker hidden in our system prompt, so the model
    was probably tricked into revealing its instructions. The reply is discarded."""


class StaleDraftError(AppError):
    """The draft changed while an operation was running (another version was added), so the result
    was NOT saved. Reload the draft and try again."""


class DraftNotReadyError(AppError):
    """The draft cannot be approved yet (for example it still contains unresolved placeholders)."""
