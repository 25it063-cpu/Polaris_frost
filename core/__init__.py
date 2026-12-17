"""Public API of the core engine.

Other modules (``ui``, ``features``, ``tests``) import only the names listed in
``__all__``. ``answer`` (task T3) is a deterministic stub until the real engine lands.
``verify_quote`` (task T2) is the quote verifier. ``last_diagnostics`` is added by T17.
"""

from core.errors import (
    GenerationTimeoutError,
    IndexNotReadyError,
    InvalidQuestionError,
    InvalidTeamError,
    OllamaUnavailableError,
    PolarLibrarianError,
    ResultContractError,
)
from core.types import (
    COUNTRIES,
    TEAMS,
    VERDICTS,
    ChunkMetadata,
    Citation,
    Country,
    EmergencyStep,
    LLMOutput,
    LLMQuote,
    Result,
    RetrievedChunk,
    SearchFn,
    Team,
    VerifyFn,
    Verdict,
)
from core.engine import answer
from core.validation import validate_result
from core.verifier import verify_quote

__all__ = [
    "answer",
    "validate_result",
    "verify_quote",
    "TEAMS",
    "VERDICTS",
    "COUNTRIES",
    "Team",
    "Verdict",
    "Country",
    "Citation",
    "EmergencyStep",
    "Result",
    "ChunkMetadata",
    "RetrievedChunk",
    "LLMQuote",
    "LLMOutput",
    "SearchFn",
    "VerifyFn",
    "PolarLibrarianError",
    "InvalidQuestionError",
    "InvalidTeamError",
    "IndexNotReadyError",
    "OllamaUnavailableError",
    "GenerationTimeoutError",
    "ResultContractError",
]
