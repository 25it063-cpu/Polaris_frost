"""Shared data types for The Polar Librarian (the T1 contract).

Every module uses these shapes. Changes need Member 1's approval and a matching
update to ``.kiro/specs/polar-librarian/design.md`` section 5.
"""

from __future__ import annotations

from typing import Callable, Literal, Optional, TypedDict, get_args

Team = Literal["India", "UK", "Both"]
Verdict = Literal["Allowed", "Needs permit", "Not allowed", "Info", "Not in library"]
Country = Literal["India", "UK", "International"]

TEAMS: tuple[str, ...] = get_args(Team)
VERDICTS: tuple[str, ...] = get_args(Verdict)
COUNTRIES: tuple[str, ...] = get_args(Country)

NOT_IN_LIBRARY: Verdict = "Not in library"


class Citation(TypedDict):
    """A verified quotation with its source metadata."""

    doc: str
    country: Country
    type: str
    date: str
    page: int
    section: str
    quote: str


class EmergencyStep(TypedDict):
    """One emergency instruction: verbatim source text plus its citation."""

    step: str
    citation: Citation


class Result(TypedDict):
    """The value returned by ``answer(question, team, *, emergency=False)``."""

    verdict: Verdict
    answer: str
    citations: list[Citation]
    emergency_steps: list[EmergencyStep]


class ChunkMetadata(TypedDict):
    """Metadata stored with every chunk in the vector index."""

    doc_id: str
    doc: str
    country: Country
    type: str
    date: str
    page: int
    section: str


class RetrievedChunk(TypedDict):
    """A chunk returned by retrieval.

    ``score`` is a similarity score, ``1 - cosine_distance``. Higher is better.
    """

    chunk_id: str
    text: str
    score: float
    meta: ChunkMetadata


class LLMQuote(TypedDict):
    """A quotation proposed by the model, to be verified by code."""

    chunk_id: str
    quote: str


class LLMOutput(TypedDict):
    """The JSON object the local model must return."""

    verdict: Verdict
    answer: str
    quotes: list[LLMQuote]


# Callbacks injected into features so they need no private core imports.
# SearchFn(query, team, k) -> chunks sorted by descending similarity score.
SearchFn = Callable[[str, Team, int], list[RetrievedChunk]]
# VerifyFn(quote, chunk) -> Citation when the quote is verified, else None.
VerifyFn = Callable[[str, RetrievedChunk], Optional[Citation]]
