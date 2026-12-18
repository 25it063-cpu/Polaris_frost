"""Public API of the core engine.

Other modules (``ui``, ``features``, ``tests``) import only the names listed in
``__all__``. ``answer`` is the real engine (T17). ``verify_quote`` is the quote verifier (T2).
``last_diagnostics`` returns diagnostics of the latest ``answer`` call (T17).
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
from core.engine import answer, last_diagnostics
from core.validation import validate_result
from core.verifier import verify_quote

__all__ = [
    "answer",
    "last_diagnostics",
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
