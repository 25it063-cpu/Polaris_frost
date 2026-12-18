"""Retrieval (task T7; design.md sections 5.7-5.9, requirements R4).

``search`` embeds the query, asks the Chroma collection for the nearest chunks
inside the team's country filter, and returns them as ``RetrievedChunk`` records
sorted by descending similarity score (``1 - cosine_distance``).

Chroma distances are converted here and nowhere else. ``chromadb`` and ``ollama``
are imported lazily, so importing this module needs neither package.
"""

from __future__ import annotations

import logging
import math
import numbers
import sqlite3
import sys
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

from core.config import (
    CHROMA_DIR,
    COLLECTION_NAME,
    EMBED_KEEP_ALIVE,
    EMBED_MODEL,
    GENERATION_TIMEOUT_S,
    MIN_RETRIEVAL_SCORE,
    OLLAMA_HOST,
    TEAM_COUNTRIES,
    TOP_K,
)
from core.errors import (
    IndexNotReadyError,
    InvalidQuestionError,
    InvalidTeamError,
    OllamaUnavailableError,
)
from core.types import COUNTRIES, TEAMS, ChunkMetadata, RetrievedChunk, Team

_LOG = logging.getLogger(__name__)

EmbedFn = Callable[[str], Sequence[float]]

_REBUILD_HINT = "Run: python -m ingest.build_index --rebuild"
_TEXT_META_KEYS = ("doc_id", "doc", "type", "date")
_META_KEYS = ("doc_id", "doc", "country", "type", "date", "page", "section")
_QUERY_INCLUDE = ["documents", "metadatas", "distances"]


# ---------------------------------------------------------------- score convention
def distance_to_score(d: float) -> float:
    """Convert a cosine distance to a similarity score (``1 - d``, higher is better).

    This is the only place a Chroma distance is converted. A distance above 1
    gives a negative score, which fails the threshold gate.
    """
    return 1.0 - d


def passes_threshold(best_score: float) -> bool:
    """Return True when ``best_score`` reaches ``MIN_RETRIEVAL_SCORE``.

    Equality passes. A NaN score never passes.
    """
    return best_score >= MIN_RETRIEVAL_SCORE


# ---------------------------------------------------------------- argument checks
def _check_team(team: Any) -> None:
    if not isinstance(team, str) or team not in TEAMS:
        raise InvalidTeamError(f"team must be one of {list(TEAMS)}, got {team!r}")


def _check_query(query: Any) -> None:
    if not isinstance(query, str) or not query.strip():
        raise InvalidQuestionError("retrieval query must be a non-empty string")


def _check_k(k: Any) -> None:
    if isinstance(k, bool) or not isinstance(k, int) or k < 1:
        raise ValueError(f"k must be a positive integer, got {k!r}")


def _country_filter(team: Team) -> dict[str, Any]:
    """Return the Chroma ``where`` filter for ``team`` (design.md section 6, step 4)."""
    return {"country": {"$in": list(TEAM_COUNTRIES[team])}}


# ---------------------------------------------------------------- index access
def _storage_errors() -> tuple[type[BaseException], ...]:
    """Exceptions that mean the index cannot be read.

    Chroma's own error base class is included only once ``chromadb`` has been
    imported: if it was never imported, nothing can raise its errors.
    """
    errors: tuple[type[BaseException], ...] = (ValueError, RuntimeError, OSError, sqlite3.Error)
    module = sys.modules.get("chromadb.errors")
    base = getattr(module, "ChromaError", None)
    return errors + (base,) if isinstance(base, type) else errors


def _make_client(path: Path) -> Any:
    """Return a persistent Chroma client for ``path`` with telemetry disabled."""
    import chromadb
    from chromadb.config import Settings

    return chromadb.PersistentClient(path=str(path), settings=Settings(anonymized_telemetry=False))


def _open_collection() -> Any:
    """Open the configured collection, or raise ``IndexNotReadyError``."""
    path = Path(CHROMA_DIR)
    if not path.is_dir():
        raise IndexNotReadyError(f"No index directory at {path}. {_REBUILD_HINT}")
    try:
        import chromadb  # noqa: F401  (checked here for a clear message)
    except ImportError as exc:
        raise IndexNotReadyError(
            "The 'chromadb' package is not installed. Install requirements.txt."
        ) from exc
    try:
        return _make_client(path).get_collection(COLLECTION_NAME)
    except _storage_errors() as exc:
        raise IndexNotReadyError(
            f"The index at {path} could not be opened ({type(exc).__name__}). {_REBUILD_HINT}"
        ) from exc


def _check_index(collection: Any) -> int:
    """Return the chunk count, or raise ``IndexNotReadyError`` if the index is unusable.

    The index is unusable when it has no ``embed_model`` metadata, was built with
    a different embedding model than ``EMBED_MODEL``, or holds no chunks.
    """
    try:
        metadata = collection.metadata
        count = collection.count()
    except _storage_errors() as exc:
        raise IndexNotReadyError(
            f"The index could not be read ({type(exc).__name__}). {_REBUILD_HINT}"
        ) from exc
    stored = metadata.get("embed_model") if isinstance(metadata, dict) else None
    if not isinstance(stored, str) or not stored:
        raise IndexNotReadyError(f"The index records no embedding model. {_REBUILD_HINT}")
    if stored != EMBED_MODEL:
        raise IndexNotReadyError(
            f"The index was built with embedding model {stored!r} but {EMBED_MODEL!r} is "
            f"configured. {_REBUILD_HINT}"
        )
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise IndexNotReadyError(f"The index is empty. {_REBUILD_HINT}")
    return count


# ---------------------------------------------------------------- embedding
def _transport_errors() -> tuple[type[BaseException], ...]:
    try:
        import httpx
    except ImportError:
        return (OSError,)
    return (OSError, httpx.HTTPError)


def _ollama_embed(query: str) -> list[float]:
    """Embed ``query`` with the configured model through Ollama on the loopback host.

    Raises ``OllamaUnavailableError`` when the package or service is missing, the
    host is unreachable, or the model is not installed. The success path was exercised
    against a real local Ollama server by the manual script ``core/scripts/smoke_e2e.py``
    (1024-dimension vectors from ``qwen3-embedding:0.6b``). Unit tests use a fake client.
    The model is unloaded after the call unless ``EMBED_KEEP_ALIVE`` says otherwise.
    """
    try:
        import ollama
    except ImportError as exc:
        raise OllamaUnavailableError(
            "The 'ollama' Python package is not installed. Install requirements.txt."
        ) from exc
    try:
        client = ollama.Client(host=OLLAMA_HOST, timeout=GENERATION_TIMEOUT_S)
        response = client.embed(model=EMBED_MODEL, input=query, keep_alive=EMBED_KEEP_ALIVE)
        return response["embeddings"][0]
    except ollama.ResponseError as exc:
        if getattr(exc, "status_code", None) == 404:
            raise OllamaUnavailableError(
                f"Embedding model {EMBED_MODEL!r} is not installed. Run: ollama pull {EMBED_MODEL}"
            ) from exc
        raise OllamaUnavailableError("Ollama rejected the embedding request.") from exc
    except _transport_errors() as exc:
        raise OllamaUnavailableError(
            f"Cannot reach Ollama at {OLLAMA_HOST}. Start Ollama and try again."
        ) from exc
    except (KeyError, IndexError, TypeError) as exc:
        raise OllamaUnavailableError("Ollama returned an unexpected embedding response.") from exc


def _check_vector(vector: Any) -> list[float]:
    """Return ``vector`` as a list of finite floats, or raise ``OllamaUnavailableError``."""
    ok = isinstance(vector, Sequence) and not isinstance(vector, (str, bytes)) and len(vector) > 0
    if ok:
        ok = all(
            isinstance(x, numbers.Real) and not isinstance(x, bool) and math.isfinite(x)
            for x in vector
        )
    if not ok:
        raise OllamaUnavailableError("The embedding model returned no usable embedding.")
    return [float(x) for x in vector]


# ---------------------------------------------------------------- result parsing
def _malformed(what: str) -> IndexNotReadyError:
    return IndexNotReadyError(f"The index returned malformed data ({what}). {_REBUILD_HINT}")


def _build_meta(meta: Any) -> ChunkMetadata:
    if not isinstance(meta, dict) or any(key not in meta for key in _META_KEYS):
        raise _malformed("chunk metadata")
    if any(not isinstance(meta[key], str) or not meta[key] for key in _TEXT_META_KEYS):
        raise _malformed("chunk metadata text")
    page = meta["page"]
    if isinstance(page, bool) or not isinstance(page, int) or page < 1:
        raise _malformed("chunk page")
    if not isinstance(meta["section"], str) or meta["country"] not in COUNTRIES:
        raise _malformed("chunk section or country")
    return {key: meta[key] for key in _META_KEYS}  # type: ignore[return-value]


def _build_chunk(chunk_id: Any, text: Any, meta: Any, distance: Any) -> RetrievedChunk:
    if not isinstance(chunk_id, str) or not chunk_id or not isinstance(text, str):
        raise _malformed("chunk id or text")
    if isinstance(distance, bool) or not isinstance(distance, numbers.Real):
        raise _malformed("distance")
    if not math.isfinite(distance):
        raise _malformed("non-finite distance")
    return {
        "chunk_id": chunk_id,
        "text": text,
        "score": distance_to_score(float(distance)),
        "meta": _build_meta(meta),
    }


def _parse_results(raw: Any, team: Team) -> list[RetrievedChunk]:
    """Convert a Chroma query result to chunks sorted by descending score.

    Chunks whose country is outside the team filter are dropped even though the
    query already filtered them (fail closed).
    """
    try:
        columns = [raw[name][0] for name in ("ids", "documents", "metadatas", "distances")]
    except (KeyError, IndexError, TypeError) as exc:
        raise _malformed("result shape") from exc
    if any(not isinstance(col, (list, tuple)) for col in columns):
        raise _malformed("result columns")
    if len({len(col) for col in columns}) != 1:
        raise _malformed("result lengths differ")
    allowed = TEAM_COUNTRIES[team]
    chunks: list[RetrievedChunk] = []
    for chunk_id, text, meta, distance in zip(*columns):
        chunk = _build_chunk(chunk_id, text, meta, distance)
        if chunk["meta"]["country"] not in allowed:
            _LOG.warning("Dropped a chunk outside the team filter (id %s)", chunk_id)
            continue
        chunks.append(chunk)
    chunks.sort(key=lambda c: (-c["score"], c["chunk_id"]))
    return chunks


# ---------------------------------------------------------------- public API
def search(
    query: str,
    team: Team,
    k: int = TOP_K,
    *,
    collection: Optional[Any] = None,
    embed_fn: Optional[EmbedFn] = None,
) -> list[RetrievedChunk]:
    """Return up to ``k`` chunks for ``query`` inside ``team``'s country filter.

    Matches ``SearchFn``. Results are sorted by descending similarity score. The
    score is ``1 - cosine_distance`` and can be negative.

    Args:
        query: Non-empty text to embed.
        team: ``India``, ``UK`` or ``Both``.
        k: Number of chunks to request (positive).
        collection: Chroma-like collection. Tests inject one. Default opens the
            configured collection in ``CHROMA_DIR``.
        embed_fn: ``query -> embedding``. Tests inject one. Default uses Ollama.

    Raises:
        InvalidTeamError: ``team`` is not valid.
        InvalidQuestionError: ``query`` is empty or not a string.
        IndexNotReadyError: the index is missing, empty, unreadable, malformed, or
            was built with a different embedding model.
        OllamaUnavailableError: the embedding service or model is unavailable.
    """
    _check_team(team)
    _check_query(query)
    _check_k(k)
    if collection is None:
        collection = _open_collection()
    count = _check_index(collection)
    vector = _check_vector((embed_fn or _ollama_embed)(query))
    try:
        raw = collection.query(
            query_embeddings=[vector],
            n_results=min(k, count),
            where=_country_filter(team),
            include=_QUERY_INCLUDE,
        )
    except _storage_errors() as exc:
        raise IndexNotReadyError(
            f"The index could not be queried ({type(exc).__name__}). Check that it was built "
            f"with the configured embedding model. {_REBUILD_HINT}"
        ) from exc
    return _parse_results(raw, team)
