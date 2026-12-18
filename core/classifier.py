"""Evidence gating and the final verdict (task T17; design.md sections 5.9 and 6 step 8).

The model proposes a verdict. This module lets it stand only when at least one quote was
verified by code. ``Not in library`` always gets the fixed text, never model-written
regulatory claims.
"""
from __future__ import annotations

from core.config import NOT_IN_LIBRARY_ANSWER
from core.types import NOT_IN_LIBRARY, Citation, LLMOutput, Verdict


def not_in_library() -> tuple[Verdict, str]:
    """Return the fixed ``Not in library`` verdict and answer text."""
    return NOT_IN_LIBRARY, NOT_IN_LIBRARY_ANSWER


def finalize(llm_out: LLMOutput, citations: list[Citation]) -> tuple[Verdict, str]:
    """Return the final ``(verdict, answer)``.

    A verdict other than ``Not in library`` needs at least one verified citation. Without
    one, or when the model itself says ``Not in library``, the result is the fixed
    ``Not in library`` text (fail closed).
    """
    verdict = llm_out["verdict"]
    answer = llm_out["answer"].strip()
    if verdict == NOT_IN_LIBRARY or not citations or not answer:
        return not_in_library()
    return verdict, answer
