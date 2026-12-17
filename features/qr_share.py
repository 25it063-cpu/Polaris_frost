from __future__ import annotations

from datetime import datetime, timezone
import io
from pathlib import Path
from typing import Any

import qrcode

APP_NAME = "The Polar Librarian"
FILL_COLOR = "#0F233A"
BACK_COLOR = "#EEF5F9"
MAX_PAYLOAD_CHARS = 579
MAX_QUESTION_CHARS = 80
MAX_ANSWER_CHARS = 160
MAX_QUOTE_CHARS = 110
MAX_DOC_CHARS = 60
MAX_SECTION_CHARS = 40


def _truncate(text: Any, limit: int) -> str:
    """Normalize whitespace and truncate text to at most `limit` characters."""
    cleaned = " ".join(str(text or "").split())
    if len(cleaned) <= limit:
        return cleaned
    if limit <= 3:
        return cleaned[:limit]
    return f"{cleaned[: limit - 3].rstrip()}..."


def _format_citation(citations: Any) -> str:
    """Format the first citation entry or return a clean fallback string."""
    if not isinstance(citations, list) or not citations:
        return "Ref: None"

    first = citations[0]
    if not isinstance(first, dict):
        return "Ref: None"

    doc = _truncate(first.get("doc") or "Unknown doc", MAX_DOC_CHARS)
    page = first.get("page")
    section = _truncate(first.get("section"), MAX_SECTION_CHARS)
    quote = _truncate(first.get("quote"), MAX_QUOTE_CHARS)

    parts = [doc]
    if page is not None and str(page).strip():
        parts.append(f"p.{page}")
    if section:
        parts.append(f"({section})")

    header = " ".join(parts)
    if quote:
        return f'Ref: {header} | "{quote}"'
    return f"Ref: {header}"


def _build_payload(result: dict[str, Any], question: str = "", team: str = "both") -> str:
    """Build a compact (<580 chars) plain-text QR payload from a result dictionary."""
    safe_result = result if isinstance(result, dict) else {}
    verdict = _truncate(safe_result.get("verdict") or "Unknown", 30)
    team_label = _truncate(team or "both", 20)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    short_question = _truncate(question or "N/A", MAX_QUESTION_CHARS)
    short_answer = _truncate(safe_result.get("answer") or "N/A", MAX_ANSWER_CHARS)
    citation_line = _format_citation(safe_result.get("citations"))

    lines = [
        APP_NAME,
        f"Verdict: {verdict} | Team: {team_label} | {timestamp}",
        f"Q: {short_question}",
        f"A: {short_answer}",
        citation_line,
    ]
    payload = "\n".join(lines)
    if len(payload) > MAX_PAYLOAD_CHARS:
        return _truncate(payload, MAX_PAYLOAD_CHARS)
    return payload


def make_qr_bytes(result: dict, question: str = "", team: str = "both") -> bytes:
    """Encode a verdict result summary into a PNG QR code byte string.

    Args:
        result: Result dictionary containing verdict, answer, and optional citations.
        question: Original user question string.
        team: Team filter label (e.g., "India", "UK", or "both").
    """
    payload = _build_payload(result, question=question, team=team)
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


if __name__ == "__main__":
    sample_result = {
        "verdict": "Needs permit",
        "answer": (
            "[SAMPLE] Field sampling near protected penguin colonies requires prior station "
            "environmental clearance and logbook entry before departure."
        ),
        "citations": [
            {
                "doc": "[SAMPLE] Polar Environmental Protocol",
                "country": "International",
                "type": "Guideline",
                "date": "2024-01-01",
                "page": 14,
                "section": "3.2 Wildlife Buffers",
                "quote": (
                    "[SAMPLE] Personnel must hold a valid entry permit before approaching "
                    "designated wildlife protection zones during breeding season."
                ),
            }
        ],
        "emergency_steps": [],
    }
    sample_question = "[SAMPLE] Do we need a permit to collect snow samples near the colony?"

    payload_text = _build_payload(sample_result, question=sample_question, team="India")
    assert len(payload_text) < 580, f"Payload too long: {len(payload_text)}"

    qr_bytes = make_qr_bytes(sample_result, question=sample_question, team="India")
    empty_cit_bytes = make_qr_bytes(
        {"verdict": "Not in library", "answer": "No evidence found.", "citations": []},
        question=sample_question,
        team="both",
    )
    assert len(qr_bytes) > 0 and len(empty_cit_bytes) > 0

    output_path = Path(__file__).resolve().parent / "test_qr.png"
    output_path.write_bytes(qr_bytes)
    print(f"Saved {output_path} ({len(qr_bytes)} bytes, payload {len(payload_text)} chars)")
