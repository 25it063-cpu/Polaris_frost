from __future__ import annotations

import html
import re
from typing import Any, Callable, Optional

try:
    import streamlit as st
except ImportError:  # pragma: no cover - allow engine/tests without Streamlit installed
    st = None  # type: ignore[assignment]

CALLOUT_BG_COLOR = "#D95D1E"
CALLOUT_TEXT_COLOR = "#0F233A"
FALLBACK_GUIDANCE = (
    "No specific emergency steps were found in the local library. "
    "Follow station safety officer guidance and established station emergency protocols."
)

DEFAULT_EMERGENCY_QUERY = "emergency response evacuation first aid safety procedure"
MIN_STEP_CHARS = 20
MAX_STEP_CHARS = 600
MAX_LIST_PREFIX_CHARS = 6

_EMERGENCY_PATTERN = re.compile(
    r"\b("
    r"emergenc(?:y|ies)|urgent(?:ly)?|immediate(?:ly)?|mayday|sos|distress|"
    r"evacuat(?:e|ed|es|ing|ion)|rescue|medevac|medical\s+evacuation|"
    r"injur(?:y|ies|ed)|frostbite|hypothermi(?:a|c)|unconscious|bleeding|"
    r"burns?|fracture|poison(?:ing|ed)?|cardiac|shock|"
    r"fire|explosion|spill(?:s|ed|ing)?|leak(?:s|ing)?|toxic|"
    r"crevasse|blizzard|whiteout|stranded|missing\s+person|"
    r"fell\s+through\s+ice|ice\s+collapse|avalanche|"
    r"life[\s-]+threatening|fatal(?:ity)?|accident|incident|crash|sinking|abandon\s+ship"
    r")\b",
    re.IGNORECASE,
)

_ACTION_PATTERN = re.compile(
    r"\b("
    r"evacuat|notify|contact|call|alert|report|stop|shut|turn\s+off|isolate|"
    r"move|proceed|muster|assemble|treat|warm|cover|remove|check|monitor|"
    r"do\s+not|never|must|shall|immediate|emergency|safety\s+officer|"
    r"medical|radio|vhf|channel|spill|fire|first\s+aid"
    r")\b",
    re.IGNORECASE,
)

_LIST_PREFIX_PATTERN = re.compile(r"^\s*(?:\d{1,2}[.)]|[-*\u2022])\s+")
_SENTENCE_SPLIT_PATTERN = re.compile(r"(?<=[.!?])\s+")


def is_emergency(question: str) -> bool:
    """Return True if ``question`` describes an emergency or urgent safety situation."""
    if not isinstance(question, str) or not question.strip():
        return False
    return bool(_EMERGENCY_PATTERN.search(question))


def _split_long_segment(segment: str) -> list[str]:
    """Split a segment exceeding ``MAX_STEP_CHARS`` into bounded slices."""
    words = segment.split()
    if not words:
        return []
    pieces: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if len(candidate) <= MAX_STEP_CHARS - 20:
            current = candidate
        else:
            if len(current) >= MIN_STEP_CHARS:
                pieces.append(current)
            current = word
    if len(current) >= MIN_STEP_CHARS:
        pieces.append(current)
    return pieces


def _strip_list_prefix(segment: str) -> str:
    """Strip a leading bullet or number prefix when the remainder stays long enough."""
    stripped = _LIST_PREFIX_PATTERN.sub("", segment, count=1).strip()
    if len(stripped) >= MIN_STEP_CHARS and len(segment) - len(stripped) <= MAX_LIST_PREFIX_CHARS + 2:
        return stripped
    return segment.strip()


def _extract_candidates(text: str) -> list[str]:
    """Extract verbatim candidate step substrings from a chunk, ranked by action relevance."""
    raw_segments: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        for part in _SENTENCE_SPLIT_PATTERN.split(line):
            cleaned = _strip_list_prefix(part)
            if cleaned:
                raw_segments.append(cleaned)

    candidates: list[str] = []
    i = 0
    while i < len(raw_segments):
        seg = raw_segments[i]
        if len(seg) > MAX_STEP_CHARS:
            candidates.extend(_split_long_segment(seg))
            i += 1
            continue
        if len(seg) < MIN_STEP_CHARS:
            # Combine short adjacent segments only if their exact span exists in text.
            if i + 1 < len(raw_segments):
                joined = f"{seg} {raw_segments[i + 1]}"
                if MIN_STEP_CHARS <= len(joined) <= MAX_STEP_CHARS and joined in text:
                    candidates.append(joined)
                    i += 2
                    continue
            i += 1
            continue
        candidates.append(seg)
        i += 1

    whole = text.strip()
    if not candidates and MIN_STEP_CHARS <= len(whole) <= MAX_STEP_CHARS:
        candidates.append(whole)

    action_first = [c for c in candidates if _ACTION_PATTERN.search(c)]
    others = [c for c in candidates if not _ACTION_PATTERN.search(c)]
    return action_first + others


def _safe_score(chunk: dict[str, Any]) -> float:
    """Return numeric similarity score for sorting, defaulting to 0.0."""
    try:
        return float(chunk.get("score", 0.0))
    except (TypeError, ValueError):
        return 0.0


def build_emergency_steps(
    team: str,
    search_fn: Callable[[str, str, int], list[dict[str, Any]]],
    verify_fn: Callable[[str, dict[str, Any]], Optional[dict[str, Any]]],
    *,
    question: str | None = None,
    max_steps: int = 5,
) -> list[dict[str, Any]]:
    """Retrieve and verify verbatim emergency steps using injected callbacks.

    Args:
        team: Team filter label (e.g., ``"India"``, ``"UK"``, or ``"Both"``).
        search_fn: Callback ``(query, team, k) -> list[RetrievedChunk]``.
        verify_fn: Callback ``(quote, chunk) -> Citation | None``.
        question: Optional user question used to focus the emergency retrieval query.
        max_steps: Maximum number of verified emergency steps to return.
    """
    if max_steps <= 0:
        return []

    query_focus = question.strip() if isinstance(question, str) and question.strip() else ""
    query = (
        f"emergency procedure immediate action {query_focus}"
        if query_focus
        else DEFAULT_EMERGENCY_QUERY
    )
    k = min(max(max_steps * 2, 6), 10)
    raw_chunks = search_fn(query, team, k) or []
    chunks = sorted(
        (c for c in raw_chunks if isinstance(c, dict) and isinstance(c.get("text"), str)),
        key=_safe_score,
        reverse=True,
    )

    per_chunk_steps: list[list[dict[str, Any]]] = []
    seen_keys: set[str] = set()
    for chunk in chunks:
        chunk_steps: list[dict[str, Any]] = []
        for candidate in _extract_candidates(chunk["text"]):
            citation = verify_fn(candidate, chunk)
            if not isinstance(citation, dict):
                continue
            step_text = str(citation.get("quote") or candidate).strip()
            if not step_text:
                continue
            norm_key = " ".join(step_text.casefold().split())
            if norm_key in seen_keys:
                continue
            seen_keys.add(norm_key)
            chunk_steps.append({"step": step_text, "citation": citation})
        if chunk_steps:
            per_chunk_steps.append(chunk_steps)

    # Round-robin across chunks so multiple source passages contribute when available.
    collected: list[dict[str, Any]] = []
    idx = 0
    while len(collected) < max_steps:
        added_in_round = False
        for chunk_steps in per_chunk_steps:
            if idx < len(chunk_steps):
                collected.append(chunk_steps[idx])
                added_in_round = True
                if len(collected) >= max_steps:
                    break
        if not added_in_round:
            break
        idx += 1

    return collected


def _extract_steps(raw_steps: Any) -> list[str]:
    """Extract clean, non-empty emergency step strings from dicts or strings."""
    if not isinstance(raw_steps, list):
        return []

    steps: list[str] = []
    for item in raw_steps:
        if isinstance(item, dict):
            text = str(item.get("step") or "").strip()
        elif isinstance(item, str):
            text = item.strip()
        else:
            text = ""
        if text:
            steps.append(text)
    return steps


def _extract_first_citation(result: dict[str, Any]) -> dict[str, Any] | None:
    """Return the first citation dict from `citations` or `emergency_steps`, if present."""
    citations = result.get("citations")
    if isinstance(citations, list) and citations and isinstance(citations[0], dict):
        return citations[0]

    raw_steps = result.get("emergency_steps")
    if isinstance(raw_steps, list):
        for item in raw_steps:
            if isinstance(item, dict) and isinstance(item.get("citation"), dict):
                return item["citation"]
    return None


def _format_caption(citation: dict[str, Any] | None) -> str:
    """Format doc, page, and section metadata for `st.caption`."""
    if not citation:
        return "Source: No document citation available — follow station safety officer guidance."

    doc = str(citation.get("doc") or "Unknown document").strip()
    page = citation.get("page")
    section = str(citation.get("section") or "").strip()

    parts = [doc]
    if page is not None and str(page).strip():
        parts.append(f"p. {page}")
    if section:
        parts.append(f"Section: {section}")
    return f"Source: {' | '.join(parts)}"


def render_emergency_mode(result: dict) -> None:
    """Render a high-contrast emergency guidance callout and first-citation caption.

    Args:
        result: Result dictionary containing optional `emergency_steps` and `citations`.
    """
    if st is None:
        raise ImportError("streamlit is required to call render_emergency_mode")

    safe_result = result if isinstance(result, dict) else {}
    steps = _extract_steps(safe_result.get("emergency_steps"))

    if steps:
        items_html = "".join(
            f'<li style="margin-bottom: 0.35rem; color: {CALLOUT_TEXT_COLOR}; font-weight: 600;">'
            f"{html.escape(step)}</li>"
            for step in steps
        )
        body_html = (
            f'<ol style="margin: 0.6rem 0 0 1.25rem; padding: 0; color: {CALLOUT_TEXT_COLOR};">'
            f"{items_html}</ol>"
        )
    else:
        body_html = (
            f'<p style="margin: 0.6rem 0 0 0; color: {CALLOUT_TEXT_COLOR}; font-weight: 600;">'
            f"{html.escape(FALLBACK_GUIDANCE)}</p>"
        )

    callout_html = (
        f'<div style="background-color: {CALLOUT_BG_COLOR}; color: {CALLOUT_TEXT_COLOR}; '
        f"border: 2px solid {CALLOUT_TEXT_COLOR}; border-left: 8px solid {CALLOUT_TEXT_COLOR}; "
        'border-radius: 8px; padding: 16px 20px; margin: 12px 0;">'
        f'<div style="font-size: 1.05rem; font-weight: 800; letter-spacing: 0.03em; '
        f'color: {CALLOUT_TEXT_COLOR};">EMERGENCY MODE — ACTION GUIDANCE</div>'
        f"{body_html}"
        "</div>"
    )
    st.markdown(callout_html, unsafe_allow_html=True)
    st.caption(_format_caption(_extract_first_citation(safe_result)))
