"""Deterministic stub of ``answer()`` (task T3).

This is a temporary placeholder for the real engine. It validates its input like
the real engine will, then always returns a valid ``Not in library`` result. It
performs no retrieval, no model call and no file access, and it never produces
citations or regulatory text.
"""

from __future__ import annotations

from core.config import MAX_QUESTION_CHARS
from core.errors import InvalidQuestionError, InvalidTeamError
from core.types import NOT_IN_LIBRARY, TEAMS, Result, Team
from core.validation import validate_result

# Fixed sample text from design.md section 10. Deliberately not NOT_IN_LIBRARY_ANSWER,
# which belongs to the real engine.
STUB_ANSWER = "[SAMPLE] Stub engine: no real retrieval was performed."


def answer(question: str, team: Team, *, emergency: bool = False) -> Result:
    """Return the fixed ``Not in library`` result for a valid question and team.

    Raises ``InvalidQuestionError`` for a non-string, empty, whitespace-only or
    over-long question, and ``InvalidTeamError`` for a team outside ``TEAMS``.
    ``emergency`` is accepted for interface compatibility and has no effect in
    the stub. Inputs are validated, never coerced.
    """
    if not isinstance(question, str):
        raise InvalidQuestionError(f"question must be a string, got {type(question).__name__}")
    if not question.strip():
        raise InvalidQuestionError("question must not be empty or whitespace-only")
    if len(question) > MAX_QUESTION_CHARS:
        raise InvalidQuestionError(
            f"question has {len(question)} characters; at most {MAX_QUESTION_CHARS} allowed"
        )
    if not isinstance(team, str) or team not in TEAMS:
        raise InvalidTeamError(f"team must be one of {list(TEAMS)}, got {team!r}")

    result: Result = {
        "verdict": NOT_IN_LIBRARY,
        "answer": STUB_ANSWER,
        "citations": [],
        "emergency_steps": [],
    }
    validate_result(result)
    return result
