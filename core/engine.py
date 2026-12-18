"""The real ``answer()`` engine (task T17; design.md sections 5.2, 5.3, 5.6 and 6).

Flow: validate input, decide emergency handling, retrieve, gate on score, generate,
verify quotes in code, finalize the verdict, run emergency steps (guarded and
independently verified), validate.

Dependencies are injectable through ``run_answer`` so tests need no Ollama or Chroma.
``answer`` is the fixed public entry point and uses the real dependencies.

Diagnostics are built in a local dict per call and published to thread-local storage when
the call ends, so concurrent sessions (one thread each in Streamlit) never overwrite each
other and ``last_diagnostics()`` returns the calling thread's latest call.
"""
from __future__ import annotations

import copy
import importlib
import logging
import threading
import time
from typing import Any, Callable, Optional

from core import classifier, llm, retrieval, verifier
from core.config import MAX_CITATIONS, MAX_EMERGENCY_STEPS, MAX_QUESTION_CHARS, TOP_K
from core.errors import (
    InvalidModelOutputError,
    InvalidQuestionError,
    InvalidTeamError,
    PolarLibrarianError,
    ResultContractError,
)
from core.types import (
    NOT_IN_LIBRARY,
    TEAMS,
    Citation,
    EmergencyStep,
    LLMOutput,
    LLMQuote,
    Result,
    RetrievedChunk,
    SearchFn,
    Team,
    VerifyFn,
)
from core.validation import validate_result

_LOG = logging.getLogger(__name__)

GenerateFn = Callable[[str, list[RetrievedChunk]], LLMOutput]
Diagnostics = dict[str, Any]

_EMERGENCY_MODULE = "features.emergency"
_STATE = threading.local()  # per-thread: holds the latest published diagnostics

# Reasons recorded in ``diagnostics["not_in_library_reason"]`` (stable strings).
REASON_NO_RESULTS = "no_retrieval_results"
REASON_LOW_SCORE = "low_retrieval_score"
REASON_INVALID_OUTPUT = InvalidModelOutputError.code
REASON_MODEL_SAID = "model_not_in_library"
REASON_NO_EVIDENCE = "no_verified_evidence"
REASON_BLANK_ANSWER = "blank_model_answer"


def last_diagnostics() -> Diagnostics:
    """Return a copy of the diagnostics of this thread's most recent ``answer`` call.

    Returns ``{}`` when this thread has not called ``answer``. After an invalid-input call
    it holds only ``error_code``, never data from an earlier request. Keys (when known):
    ``latency_ms``, ``retrieved`` (chunk ids and scores), ``best_score``, ``llm_called``,
    ``llm_attempts``, ``quotes_proposed``, ``citations_kept``, ``not_in_library_reason``,
    ``emergency_active``, ``emergency_steps``, ``emergency_steps_dropped``, ``error_code``,
    ``emergency_error_code``. No question or passage text is stored.
    """
    return copy.deepcopy(getattr(_STATE, "diagnostics", {}))


def _publish(diag: Diagnostics) -> None:
    _STATE.diagnostics = diag


# ---------------------------------------------------------------- input checks
def _check_inputs(question: object, team: object) -> None:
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


# ---------------------------------------------------------------- emergency hook
def _load_emergency_module() -> Optional[Any]:
    """Import ``features.emergency`` lazily. Return None when absent or broken."""
    try:
        return importlib.import_module(_EMERGENCY_MODULE)
    except Exception as exc:  # isolation: a broken optional feature must not break answers
        _LOG.warning("Emergency module unavailable (%s)", type(exc).__name__)
        return None


def _emergency_api(module: Optional[Any]) -> tuple[Optional[Callable], Optional[Callable]]:
    """Return ``(is_emergency, build_emergency_steps)``; each None when not callable."""
    detect = getattr(module, "is_emergency", None)
    build = getattr(module, "build_emergency_steps", None)
    return (detect if callable(detect) else None, build if callable(build) else None)


def _detect_emergency(
    question: str, toggle: bool, detect: Optional[Callable], diag: Diagnostics
) -> bool:
    """Apply ``emergency_active = toggle or is_emergency(question)`` (design.md 5.2)."""
    if toggle:
        return True
    if detect is None:
        return False
    try:
        return bool(detect(question))
    except Exception as exc:  # isolation (AC9.6)
        diag["emergency_error_code"] = f"detect_{type(exc).__name__}"
        return False


def _step_is_valid(step: Any) -> bool:
    """Return True when ``step`` passes the Result schema for an emergency step."""
    probe = {
        "verdict": NOT_IN_LIBRARY,
        "answer": "probe",
        "citations": [],
        "emergency_steps": [step],
    }
    try:
        validate_result(probe)
    except ResultContractError:
        return False
    return True


def _is_sourced(step: EmergencyStep, pool: list[RetrievedChunk]) -> bool:
    """Return True when ``step`` is proven by a chunk that retrieval really returned.

    Independent of the feature module (AC9.2). Some chunk in ``pool`` must satisfy both:
    ``verify_quote(citation.quote, chunk)`` reproduces the citation exactly (so its
    metadata and original-text slice are the chunk's own), and the step text is itself an
    exact (normalized) contiguous part of the chunk text. A schema-valid citation that no
    retrieved chunk backs is rejected.
    """
    citation = step["citation"]
    for chunk in pool:
        try:
            rebuilt = verifier.verify_quote(citation["quote"], chunk)
            if rebuilt is None or rebuilt != citation:
                continue
            if verifier.verify_quote(step["step"], chunk) is not None:
                return True
        except PolarLibrarianError:  # malformed chunk in the pool: cannot prove anything
            continue
    return False


def _run_emergency(
    build: Optional[Callable],
    team: Team,
    question: str,
    search_fn: SearchFn,
    verify_fn: VerifyFn,
    main_pool: list[RetrievedChunk],
    diag: Diagnostics,
) -> list[EmergencyStep]:
    """Call ``build_emergency_steps`` in the isolation guard. Never raises.

    ``search_fn`` is wrapped so every chunk the feature receives is recorded (as a deep
    copy, immune to later mutation). Only steps backed by a recorded chunk or by a chunk
    of the main retrieval are returned.
    """
    if build is None:
        diag.setdefault("emergency_error_code", "emergency_unavailable")
        return []
    pool: list[RetrievedChunk] = list(main_pool)

    def recording_search(query: str, team_: Team, k: int) -> list[RetrievedChunk]:
        chunks = search_fn(query, team_, k)
        pool.extend(copy.deepcopy([c for c in chunks if isinstance(c, dict)]))
        return chunks

    try:
        raw = list(build(team, recording_search, verify_fn, question=question))
        schema_ok = [s for s in raw if _step_is_valid(s)]
        steps = [s for s in schema_ok if _is_sourced(s, pool)]
    except Exception as exc:  # isolation (AC9.6): the verdict must not change
        diag["emergency_error_code"] = f"build_{type(exc).__name__}"
        _LOG.warning("Emergency step generation failed (%s)", type(exc).__name__)
        return []
    diag["emergency_steps_dropped"] = len(raw) - len(steps)
    return steps[:MAX_EMERGENCY_STEPS]


# ---------------------------------------------------------------- main path
def _gate(chunks: list[RetrievedChunk], diag: Diagnostics) -> bool:
    """Return True when retrieval is good enough to call the model."""
    if not chunks:
        return False
    best = max(c["score"] for c in chunks)
    diag["best_score"] = best
    return retrieval.passes_threshold(best)


def _verify_all(
    quotes: list[LLMQuote], chunks: list[RetrievedChunk], verify_fn: Optional[VerifyFn]
) -> list[Citation]:
    """Verify the model's quotes. The default path merges overlapping quotes.

    An injected ``verify_fn`` is applied quote by quote against the cited chunk.
    """
    if verify_fn is None:
        return verifier.verify_quotes(quotes, chunks)
    by_id = {c["chunk_id"]: c for c in chunks}
    citations: list[Citation] = []
    for item in quotes:
        chunk = by_id.get(item["chunk_id"])
        citation = verify_fn(item["quote"], chunk) if chunk is not None else None
        if citation is not None and citation not in citations:
            citations.append(citation)
    return citations[:MAX_CITATIONS]


def _reason_for_empty(out: LLMOutput, citations: list[Citation]) -> str:
    """Return why a model answer ended as ``Not in library``."""
    if out["verdict"] == NOT_IN_LIBRARY:
        return REASON_MODEL_SAID
    if not citations:
        return REASON_NO_EVIDENCE
    return REASON_BLANK_ANSWER


def _verified_answer(
    question: str,
    chunks: list[RetrievedChunk],
    generate_fn: GenerateFn,
    verify_fn: Optional[VerifyFn],
    diag: Diagnostics,
) -> tuple[str, str, list[Citation]]:
    """Call the model and verify its quotes. Return ``(verdict, answer, citations)``."""
    diag["llm_called"] = True
    try:
        out = generate_fn(question, chunks)
    except InvalidModelOutputError:
        diag["error_code"] = diag["not_in_library_reason"] = REASON_INVALID_OUTPUT
        verdict, text = classifier.not_in_library()
        return verdict, text, []
    citations = _verify_all(out["quotes"], chunks, verify_fn)
    diag["quotes_proposed"] = len(out["quotes"])
    diag["citations_kept"] = len(citations)
    verdict, text = classifier.finalize(out, citations)
    if verdict == NOT_IN_LIBRARY:
        reason = _reason_for_empty(out, citations)
        diag["not_in_library_reason"] = reason
        if reason != REASON_MODEL_SAID:  # the model answering "not in library" is no error
            diag["error_code"] = reason
        citations = []
    return verdict, text, citations


def _retrieve_and_answer(
    question: str,
    team: Team,
    search: SearchFn,
    k: int,
    generate: GenerateFn,
    verify_fn: Optional[VerifyFn],
    diag: Diagnostics,
) -> tuple[str, str, list[Citation], list[RetrievedChunk]]:
    chunks = search(question, team, k)
    diag["retrieved"] = [{"chunk_id": c["chunk_id"], "score": c["score"]} for c in chunks]
    if _gate(chunks, diag):
        verdict, text, citations = _verified_answer(question, chunks, generate, verify_fn, diag)
        return verdict, text, citations, chunks
    diag["llm_called"] = False
    reason = REASON_LOW_SCORE if chunks else REASON_NO_RESULTS
    diag["error_code"] = diag["not_in_library_reason"] = reason
    verdict, text = classifier.not_in_library()
    return verdict, text, [], chunks


def run_answer(
    question: str,
    team: Team,
    *,
    emergency: bool = False,
    search_fn: Optional[SearchFn] = None,
    verify_fn: Optional[VerifyFn] = None,
    generate_fn: Optional[GenerateFn] = None,
    emergency_module: Any = None,
    k: int = TOP_K,
) -> Result:
    """``answer`` with injectable dependencies (used by tests and by ``answer``).

    Args:
        search_fn: ``(query, team, k) -> chunks``. Default ``core.retrieval.search``.
        verify_fn: ``(quote, chunk) -> Citation | None``. Default ``core.verify_quote``.
        generate_fn: ``(question, chunks) -> LLMOutput``. Default ``core.llm.generate``.
        emergency_module: object with ``is_emergency`` and ``build_emergency_steps``.
            Default is the lazily imported ``features.emergency``.

    Raises:
        InvalidQuestionError, InvalidTeamError: bad input.
        IndexNotReadyError, OllamaUnavailableError, GenerationTimeoutError: main-path
            failures. Soft failures return a ``Not in library`` result instead.
    """
    diag: Diagnostics = {}
    started = time.perf_counter()
    try:
        _check_inputs(question, team)
        return _run_checked(
            question, team, emergency, search_fn, verify_fn, generate_fn, emergency_module, k,
            diag,
        )
    except PolarLibrarianError as exc:
        diag["error_code"] = exc.code
        raise
    finally:
        diag["latency_ms"] = round((time.perf_counter() - started) * 1000)
        _publish(diag)  # always replaces the previous call's data, even on invalid input


def _run_checked(
    question: str,
    team: Team,
    emergency: bool,
    search_fn: Optional[SearchFn],
    verify_fn: Optional[VerifyFn],
    generate_fn: Optional[GenerateFn],
    emergency_module: Any,
    k: int,
    diag: Diagnostics,
) -> Result:
    search = search_fn or retrieval.search
    verify = verify_fn or verifier.verify_quote  # also handed to emergency steps
    llm_info: dict[str, Any] = {}
    generate = generate_fn or (lambda q, c: llm.generate(q, c, info=llm_info))

    module = emergency_module if emergency_module is not None else _load_emergency_module()
    detect, build = _emergency_api(module)
    active = _detect_emergency(question, emergency, detect, diag)
    diag["emergency_active"] = active

    try:
        verdict, text, citations, chunks = _retrieve_and_answer(
            question, team, search, k, generate, verify_fn, diag
        )
    finally:
        if "attempts" in llm_info:
            diag["llm_attempts"] = llm_info["attempts"]

    main_pool = copy.deepcopy(chunks)
    steps = (
        _run_emergency(build, team, question, search, verify, main_pool, diag) if active else []
    )
    diag["emergency_steps"] = len(steps)

    result: Result = {
        "verdict": verdict,  # type: ignore[typeddict-item]
        "answer": text,
        "citations": citations,
        "emergency_steps": steps,
    }
    validate_result(result)
    return result


def answer(question: str, team: Team, *, emergency: bool = False) -> Result:
    """Answer ``question`` for ``team`` from the local library.

    Returns a ``Result``. A verdict other than ``Not in library`` always carries at
    least one citation whose quote was verified against its source passage.
    ``emergency=True`` forces emergency handling. It also runs automatically when
    ``features.emergency.is_emergency(question)`` is true. Emergency steps are returned
    only when the engine itself can match them to a retrieved chunk. Emergency failures
    never change the verdict, answer or citations.

    Raises:
        InvalidQuestionError, InvalidTeamError: bad input.
        IndexNotReadyError: index missing, empty or built with another embedding model.
        OllamaUnavailableError: Ollama or a configured model is unavailable.
        GenerationTimeoutError: the model did not reply in time.
    """
    return run_answer(question, team, emergency=emergency)
