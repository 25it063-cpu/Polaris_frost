"""Quote verification (task T2, design.md section 7).

A quote is accepted only if its normalized form is a contiguous substring of the
normalized text of the chunk it cites. The matched span is mapped back to the
original chunk text through an index map, and the original slice becomes the
citation quote. Anything that cannot be mapped cleanly is rejected (fail closed).

Passing verification proves only that the quote exists in the cited passage. It
does not prove that a verdict drawn from it is correct.
"""

from __future__ import annotations

import unicodedata
from typing import Any, NamedTuple, Optional

from core.config import MAX_CITATIONS, MAX_QUOTE_CHARS, MIN_QUOTE_CHARS
from core.errors import ResultContractError
from core.types import Citation, LLMQuote, RetrievedChunk
from core.validation import validate_result

_SOFT_HYPHEN = "\u00ad"

# Curly quotes to straight quotes. En dash, em dash and minus sign to "-"
# (design.md section 7). Other dash-like characters are deliberately left alone.
_CHAR_MAP = {
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"',
    "\u2013": "-", "\u2014": "-", "\u2212": "-",
}  # fmt: skip

# Whitespace characters that count as a line break for hyphenation rejoin.
_LINE_BREAKS = frozenset("\n\r\x0b\x0c\x85\u2028\u2029")

_META_KEYS = ("doc", "country", "type", "date", "page", "section")


class _Unit(NamedTuple):
    char: str
    start: int  # index of the first original character that produced this unit
    end: int  # index one past the last original character
    line_break: bool


def _clusters(s: str):
    """Yield ``(start, end, nfkc_text)`` for runs of characters that NFKC treats together.

    A character joins the current run when it is a combining mark or when NFKC of
    the run plus that character differs from the pieces normalized separately
    (for example Hangul Jamo that compose into a syllable). Each run is
    normalized as a whole, so the result equals NFKC of the full string.
    """
    n = len(s)
    i = 0
    while i < n:
        j = i + 1
        current = unicodedata.normalize("NFKC", s[i:j])
        while j < n:
            char = s[j]
            if unicodedata.combining(char) > 0:
                pass
            elif current.isascii() and char.isascii():
                break
            elif unicodedata.normalize("NFKC", s[i : j + 1]) == current + unicodedata.normalize(
                "NFKC", char
            ):
                break
            j += 1
            current = unicodedata.normalize("NFKC", s[i:j])
        yield i, j, current
        i = j


class Normalized(NamedTuple):
    """Normalized text plus, for each normalized character, its original span."""

    text: str
    spans: list[tuple[int, int]]


def normalize(s: str) -> Normalized:
    """Normalize ``s`` for comparison and return the index map.

    Rules, in order: Unicode NFKC (applied to runs of characters that compose
    together, so the result equals NFKC of the whole string); curly quotes to
    ``'`` and ``"``; en dash, em dash and minus sign to ``-`` (no other dash
    characters); soft hyphens removed; ``word-<newline>word``
    rejoined to ``wordword``; every whitespace run collapsed to one space; leading
    and trailing space stripped; casefold.

    ``spans[i]`` is the ``(start, end)`` slice of ``s`` that produced
    ``text[i]``. Characters produced by one original character (for example
    ``"ß"`` casefolded to ``"ss"``) share the same span. A collapsed whitespace
    run or a rejoined hyphen break spans the original characters it replaced.
    """
    units: list[_Unit] = []
    for i, j, nfkc in _clusters(s):
        for ch in nfkc:
            if ch == _SOFT_HYPHEN:
                continue
            ch = _CHAR_MAP.get(ch, ch)
            if ch.isspace():
                units.append(_Unit(" ", i, j, ch in _LINE_BREAKS))
            else:
                for folded in ch.casefold():
                    units.append(_Unit(folded, i, j, False))

    # Rejoin "word-<whitespace containing a line break>word".
    rejoined: list[_Unit] = []
    k = 0
    while k < len(units):
        unit = units[k]
        if unit.char == "-" and rejoined and rejoined[-1].char.isalnum():
            m = k + 1
            saw_break = False
            while m < len(units) and units[m].char == " ":
                saw_break = saw_break or units[m].line_break
                m += 1
            if saw_break and m < len(units) and units[m].char.isalnum():
                k = m
                continue
        rejoined.append(unit)
        k += 1

    # Collapse whitespace runs, strip both ends.
    collapsed: list[_Unit] = []
    for unit in rejoined:
        if unit.char == " ":
            if not collapsed:
                continue
            if collapsed[-1].char == " ":
                collapsed[-1] = collapsed[-1]._replace(end=unit.end)
                continue
        collapsed.append(unit)
    while collapsed and collapsed[-1].char == " ":
        collapsed.pop()

    return Normalized(
        "".join(u.char for u in collapsed), [(u.start, u.end) for u in collapsed]
    )


def _locate(quote: str, text: str) -> Optional[tuple[int, int]]:
    """Return the original ``(start, end)`` of ``quote`` inside ``text``, or None.

    The first occurrence is used when the normalized quote appears more than once.
    """
    wanted = normalize(quote).text
    if not MIN_QUOTE_CHARS <= len(wanted) <= MAX_QUOTE_CHARS:
        return None
    haystack = normalize(text)
    first = haystack.text.find(wanted)
    if first < 0:
        return None
    last = first + len(wanted)
    spans = haystack.spans
    # Reject a match that begins or ends inside one original character's expansion.
    if first > 0 and spans[first - 1] == spans[first]:
        return None
    if last < len(spans) and spans[last - 1] == spans[last]:
        return None
    start, end = spans[first][0], spans[last - 1][1]
    if not 0 <= start < end <= len(text) or end - start > MAX_QUOTE_CHARS:
        return None
    # Mapping self-check: the original slice must normalize back to the quote.
    if normalize(text[start:end]).text != wanted:
        return None
    return start, end


def _check_chunk(chunk: Any) -> None:
    """Raise ``ResultContractError`` if ``chunk`` is not a well-formed RetrievedChunk."""
    if not isinstance(chunk, dict):
        raise ResultContractError(f"chunk must be a dict, got {type(chunk).__name__}")
    if not isinstance(chunk.get("text"), str):
        raise ResultContractError("chunk['text'] must be a string")
    meta = chunk.get("meta")
    if not isinstance(meta, dict):
        raise ResultContractError("chunk['meta'] must be a dict")
    missing = [key for key in _META_KEYS if key not in meta]
    if missing:
        raise ResultContractError(f"chunk['meta'] missing keys {missing}")


def _make_citation(chunk: Any, span: tuple[int, int]) -> Optional[Citation]:
    """Build a Citation from the exact original slice ``chunk["text"][span]``.

    The slice is re-checked against the length limits (normalized length within
    ``MIN_QUOTE_CHARS``..``MAX_QUOTE_CHARS``, original length within
    ``MAX_QUOTE_CHARS``). It is never truncated: an out-of-limit slice returns None.
    """
    text = chunk["text"]
    start, end = span
    if not 0 <= start < end <= len(text):
        return None
    quote = text[start:end]
    if len(quote) > MAX_QUOTE_CHARS:
        return None
    if not MIN_QUOTE_CHARS <= len(normalize(quote).text) <= MAX_QUOTE_CHARS:
        return None
    meta = chunk["meta"]
    citation: Citation = {
        "doc": meta["doc"],
        "country": meta["country"],
        "type": meta["type"],
        "date": meta["date"],
        "page": meta["page"],
        "section": meta["section"],
        "quote": quote,
    }
    # Reuse the one Result validator to check the metadata and quote limits.
    validate_result(
        {
            "verdict": "Info",
            "answer": "x",
            "citations": [citation],
            "emergency_steps": [],
        }
    )
    return citation


def _verify(quote: Any, chunk: Any) -> Optional[tuple[Citation, tuple[int, int]]]:
    _check_chunk(chunk)
    if not isinstance(quote, str):
        return None
    span = _locate(quote, chunk["text"])
    if span is None:
        return None
    citation = _make_citation(chunk, span)
    return (citation, span) if citation is not None else None


def verify_quote(quote: str, chunk: RetrievedChunk) -> Optional[Citation]:
    """Return a ``Citation`` for ``quote`` if it is verified against ``chunk``, else None.

    Matches ``VerifyFn``. A quote that is not a string, is too short or too long
    after normalization, is absent from the chunk, or cannot be mapped back to the
    original text is rejected with ``None``. The citation's ``quote`` is the exact
    slice of ``chunk["text"]``. A malformed ``chunk`` is an internal error and
    raises ``ResultContractError``.
    """
    verified = _verify(quote, chunk)
    return verified[0] if verified else None


def _add_span(
    groups: list[list], chunk_id: str, start: int, end: int, first: int
) -> list[list]:
    """Return ``groups`` with the span added and every overlapping group merged.

    Each group is ``[chunk_id, start, end, first_input_index]``. The candidate span
    is merged with any same-chunk group that shares at least one character with
    it, and the scan repeats until a full pass absorbs nothing more, so the result
    does not depend on the order in which groups were inserted. Touching spans
    (one ends where the next starts) do not overlap.
    """
    remaining = list(groups)
    changed = True
    while changed:
        changed = False
        kept = []
        for group in remaining:
            if group[0] == chunk_id and start < group[2] and group[1] < end:
                start, end = min(start, group[1]), max(end, group[2])
                first = min(first, group[3])
                changed = True
            else:
                kept.append(group)
        remaining = kept
    remaining.append([chunk_id, start, end, first])
    return remaining


def verify_quotes(quotes: list[LLMQuote], chunks: list[RetrievedChunk]) -> list[Citation]:
    """Verify model quotes against the retrieved chunks (internal helper).

    A quote whose ``chunk_id`` is not among ``chunks`` is rejected. Verified
    quotes from the same chunk whose original spans overlap (share at least one
    character; touching spans do not overlap) are merged into one span, the union
    of the originals, and the citation quote is that exact slice of the chunk
    text. A merged span that violates the length limits is rejected, never
    truncated. Quotes from different chunks are never merged. Citations are
    ordered by the first input quote that contributed to each, and at most
    ``MAX_CITATIONS`` are returned.
    """
    by_id = {c["chunk_id"]: c for c in chunks}
    # Each group: [chunk_id, start, end, first_input_index]
    groups: list[list] = []
    for index, item in enumerate(quotes):
        if not isinstance(item, dict):
            continue
        chunk_id = item.get("chunk_id")
        chunk = by_id.get(chunk_id) if isinstance(chunk_id, str) else None
        if chunk is None:
            continue
        verified = _verify(item.get("quote"), chunk)
        if verified is None:
            continue
        groups = _add_span(groups, chunk_id, verified[1][0], verified[1][1], index)

    citations: list[Citation] = []
    for chunk_id, start, end, _first in sorted(groups, key=lambda g: g[3]):
        citation = _make_citation(by_id[chunk_id], (start, end))
        if citation is not None:
            citations.append(citation)
        if len(citations) >= MAX_CITATIONS:
            break
    return citations
