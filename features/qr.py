"""Offline QR code payload builder and PNG generator for Verdict Cards."""

from __future__ import annotations

import io
from typing import Any

import qrcode

APP_NAME = "The Polar Librarian"
FILL_COLOR = "#0F233A"
BACK_COLOR = "#EEF5F9"
MAX_PAYLOAD_CHARS = 579
MAX_ANSWER_CHARS = 180
MAX_QUOTE_CHARS = 140
MAX_DOC_CHARS = 70
MAX_SECTION_CHARS = 45


def _truncate(text: Any, limit: int) -> str:
    """Normalize whitespace and truncate text to at most ``limit`` characters."""
    cleaned = " ".join(str(text or "").split())
    if len(cleaned) <= limit:
        return cleaned
    if limit <= 3:
        return cleaned[:limit]
    return f"{cleaned[: limit - 3].rstrip()}..."


def _format_citation(citations: Any) -> str:
    """Format the first citation entry, or a clean fallback when none exist."""
    if not isinstance(citations, list) or not citations:
        return "Source: None"

    first = citations[0]
    if not isinstance(first, dict):
        return "Source: None"

    doc = _truncate(first.get("doc") or "Unknown doc", MAX_DOC_CHARS)
    page = first.get("page")
    section = _truncate(first.get("section"), MAX_SECTION_CHARS)
    quote = _truncate(first.get("quote"), MAX_QUOTE_CHARS)

    parts = [doc]
    if page is not None and not isinstance(page, bool) and str(page).strip():
        parts.append(f"p.{page}")
    if section:
        parts.append(f"({section})")

    header = " ".join(parts)
    if quote:
        return f'Source: {header} | "{quote}"'
    return f"Source: {header}"


def build_payload(result: dict[str, Any]) -> str:
    """Build a compact plain-text QR payload (<580 chars) from a Result dict.

    Args:
        result: Result dictionary with ``verdict``, ``answer``, ``citations``,
            and optional ``emergency_steps``.
    """
    safe_result = result if isinstance(result, dict) else {}
    verdict = _truncate(safe_result.get("verdict") or "Unknown", 32)
    answer = _truncate(safe_result.get("answer") or "N/A", MAX_ANSWER_CHARS)
    citation_line = _format_citation(safe_result.get("citations"))

    lines = [
        APP_NAME,
        f"Verdict: {verdict}",
        f"Answer: {answer}",
        citation_line,
    ]

    steps = safe_result.get("emergency_steps")
    if isinstance(steps, list) and steps:
        lines.append(f"Emergency steps: {len(steps)}")

    payload = "\n".join(lines)
    if len(payload) > MAX_PAYLOAD_CHARS:
        return _truncate(payload, MAX_PAYLOAD_CHARS)
    return payload


def make_qr_png(result: dict[str, Any]) -> bytes:
    """Encode a Result summary into raw PNG bytes for an offline QR code.

    Args:
        result: Result dictionary matching the shared Result contract.
    """
    payload = build_payload(result)
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(payload)
    qr.make(fit=True)

    image = qr.make_image(fill_color=FILL_COLOR, back_color=BACK_COLOR)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
