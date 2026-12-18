"""Project exceptions.

Each exception has a stable ``code`` and a ``user_message`` that is safe to show
in the UI. Raise these instead of bare ``Exception``.
"""

from __future__ import annotations


class PolarLibrarianError(Exception):
    """Base class for all project errors."""

    code: str = "polar_librarian_error"
    default_user_message: str = "Something went wrong. Please try again."

    def __init__(self, detail: str = "", *, user_message: str | None = None) -> None:
        self.detail = detail
        self.user_message = user_message or self.default_user_message
        super().__init__(detail or self.user_message)


class InvalidQuestionError(PolarLibrarianError):
    code = "invalid_question"
    default_user_message = "Please enter a question (up to 1,000 characters)."


class InvalidTeamError(PolarLibrarianError):
    code = "invalid_team"
    default_user_message = "Team must be India, UK or Both."


class IndexNotReadyError(PolarLibrarianError):
    code = "index_not_ready"
    default_user_message = "The document index is not ready. Run: python -m ingest.build_index"


class OllamaUnavailableError(PolarLibrarianError):
    code = "ollama_unavailable"
    default_user_message = (
        "The local AI service is not available. Start Ollama and check that the "
        "configured models are installed."
    )


class GenerationTimeoutError(PolarLibrarianError):
    code = "generation_timeout"
    default_user_message = "The local model timed out. Try again."


class ResultContractError(PolarLibrarianError):
    code = "result_contract"
    default_user_message = "An internal error occurred while preparing the answer."


class InvalidModelOutputError(PolarLibrarianError):
    """The model output was not valid after the allowed retry. Internal: the engine
    turns it into a ``Not in library`` result, so it never reaches the UI."""

    code = "invalid_model_output"
    default_user_message = "The local model returned an unusable answer. Try again."


ALL_ERRORS: tuple[type[PolarLibrarianError], ...] = (
    InvalidQuestionError,
    InvalidTeamError,
    IndexNotReadyError,
    OllamaUnavailableError,
    GenerationTimeoutError,
    ResultContractError,
    InvalidModelOutputError,
)
