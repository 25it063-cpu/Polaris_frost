from __future__ import annotations

import html
from typing import Any

import streamlit as st

CALLOUT_BG_COLOR = "#D95D1E"
CALLOUT_TEXT_COLOR = "#0F233A"
FALLBACK_GUIDANCE = (
    "No specific emergency steps were found in the local library. "
    "Follow station safety officer guidance and established station emergency protocols."
)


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
