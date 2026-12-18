"""Strict validation of the shared Result contract."""

from __future__ import annotations

from typing import Any

from core.config import MAX_CITATIONS, MAX_EMERGENCY_STEPS, MAX_QUOTE_CHARS
from core.errors import ResultContractError
from core.types import COUNTRIES, NOT_IN_LIBRARY, VERDICTS

_RESULT_KEYS = {"verdict", "answer", "citations", "emergency_steps"}
_CITATION_KEYS = {"doc", "country", "type", "date", "page", "section", "quote"}
_STEP_KEYS = {"step", "citation"}


def _fail(path: str, message: str) -> None:
    raise ResultContractError(f"{path}: {message}")


def _check_keys(value: Any, expected: set[str], path: str) -> None:
    if not isinstance(value, dict):
        _fail(path, f"must be a dict, got {type(value).__name__}")
    missing = expected - value.keys()
    extra = value.keys() - expected
    if missing:
        _fail(path, f"missing keys {sorted(missing)}")
    if extra:
        _fail(path, f"unexpected keys {sorted(map(str, extra))}")


def _check_text(value: Any, path: str, *, allow_empty: bool = False) -> None:
    if not isinstance(value, str):
        _fail(path, f"must be a string, got {type(value).__name__}")
    if not allow_empty and not value.strip():
        _fail(path, "must not be empty")


def _validate_citation(citation: Any, path: str) -> None:
    _check_keys(citation, _CITATION_KEYS, path)
    for key in ("doc", "type", "date", "quote"):
        _check_text(citation[key], f"{path}.{key}")
    _check_text(citation["section"], f"{path}.section", allow_empty=True)
    if citation["country"] not in COUNTRIES:
        _fail(f"{path}.country", f"must be one of {list(COUNTRIES)}, got {citation['country']!r}")
    page = citation["page"]
    if isinstance(page, bool) or not isinstance(page, int):
        _fail(f"{path}.page", f"must be an int, got {type(page).__name__}")
    if page < 1:
        _fail(f"{path}.page", f"must be >= 1, got {page}")
    if len(citation["quote"]) > MAX_QUOTE_CHARS:
        _fail(f"{path}.quote", f"longer than {MAX_QUOTE_CHARS} characters")


def validate_result(result: Any) -> None:
    """Raise ``ResultContractError`` unless ``result`` satisfies the Result contract.

    Checks exact keys, types (``bool`` is not ``int``), enum values, size limits,
    and the evidence invariant: ``Not in library`` has no citations, every other
    verdict has at least one. Emergency steps are validated independently of the
    verdict because each step carries its own citation.
    """
    _check_keys(result, _RESULT_KEYS, "result")

    verdict = result["verdict"]
    if not isinstance(verdict, str) or verdict not in VERDICTS:
        _fail("result.verdict", f"must be one of {list(VERDICTS)}, got {verdict!r}")
    _check_text(result["answer"], "result.answer")

    citations = result["citations"]
    if not isinstance(citations, list):
        _fail("result.citations", f"must be a list, got {type(citations).__name__}")
    if len(citations) > MAX_CITATIONS:
        _fail("result.citations", f"at most {MAX_CITATIONS} allowed, got {len(citations)}")
    for i, citation in enumerate(citations):
        _validate_citation(citation, f"result.citations[{i}]")

    steps = result["emergency_steps"]
    if not isinstance(steps, list):
        _fail("result.emergency_steps", f"must be a list, got {type(steps).__name__}")
    if len(steps) > MAX_EMERGENCY_STEPS:
        _fail(
            "result.emergency_steps",
            f"at most {MAX_EMERGENCY_STEPS} allowed, got {len(steps)}",
        )
    for i, step in enumerate(steps):
        path = f"result.emergency_steps[{i}]"
        _check_keys(step, _STEP_KEYS, path)
        _check_text(step["step"], f"{path}.step")
        _validate_citation(step["citation"], f"{path}.citation")

    if verdict == NOT_IN_LIBRARY and citations:
        _fail("result.citations", "must be empty when verdict is 'Not in library'")
    if verdict != NOT_IN_LIBRARY and not citations:
        _fail("result.citations", f"at least one verified citation required for {verdict!r}")
