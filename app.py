"""The Polar Librarian: Streamlit entry point (task T22).

Run: ``streamlit run app.py``. Wires ``core.answer`` to the UI and features.

Teammate modules are resolved by the names fixed in design.md section 5.9. When one is
missing, a small built-in fallback in this file is used, so the app stays usable. Each
fallback is marked ``FALLBACK`` below and can be deleted once the module exists.
The Result is only displayed, never changed.
"""
from __future__ import annotations

import importlib
import logging
import os
import threading
import time
from typing import Any, Callable, Optional

import streamlit as st

import core
from core import PolarLibrarianError, Result, Team, llm
from core.config import MAX_QUESTION_CHARS

_LOG = logging.getLogger("polar_librarian.app")

NOTICE = "Verify against the cited source before acting. This is a retrieval aid, not legal advice."
EVIDENCE_NOTE = (
    "Citations are exact quotes found in the cited passage. That shows the quote exists, "
    "not that the verdict is the correct reading."
)
EMERGENCY_NOTICE = (
    "This tool does not replace calling emergency services or following your team's own "
    "emergency plan."
)
NO_EMERGENCY_TEXT = "No verified emergency passage was found in the local library."
GENERIC_ERROR = "Something went wrong while preparing the answer. Please try again."
VERDICT_BADGES = {
    "Allowed": "ALLOWED",
    "Needs permit": "NEEDS PERMIT",
    "Not allowed": "NOT ALLOWED",
    "Info": "INFO",
    "Not in library": "NOT IN LIBRARY",
}
SKIP_WARMUP_ENV = "POLAR_SKIP_WARMUP"
WARMUP_RETRY_S = 30.0  # after a failed warm-up, wait this long before trying again on a rerun
WARMUP_SPINNER_TEXT = "Loading the local model (the first start can take a minute)..."


# ---------------------------------------------------------------- teammate lookup
def _lookup(module: str, name: str) -> Optional[Callable[..., Any]]:
    """Return ``module.name`` when it exists and is callable, else None (never raises)."""
    try:
        found = getattr(importlib.import_module(module), name, None)
    except Exception as exc:  # a broken teammate module must not take the app down
        _LOG.warning("Cannot load %s (%s)", module, type(exc).__name__)
        return None
    return found if callable(found) else None


def _emergency_active(question: str, toggle: bool) -> bool:
    """Same OR rule as the engine, used only to decide what to display."""
    if toggle:
        return True
    detect = _lookup("features.emergency", "is_emergency")
    try:
        return bool(detect(question)) if detect else False
    except Exception as exc:  # features fail soft
        _LOG.warning("is_emergency failed (%s)", type(exc).__name__)
        return False


def _make_qr(result: Result, question: str, team: Team) -> Optional[bytes]:
    """Return a QR PNG for the card, or None. QR failure never affects the verdict."""
    try:
        contract = _lookup("features.qr", "make_qr_png")
        if contract:
            return contract(result)
        legacy = _lookup("features.qr_share", "make_qr_bytes")  # FALLBACK: current M4 name
        return legacy(result, question=question, team=team) if legacy else None
    except Exception as exc:
        _LOG.warning("QR generation failed (%s)", type(exc).__name__)
        return None


# ---------------------------------------------------------------- cached resources
@st.cache_resource(show_spinner=False)
def _warm_state() -> dict[str, Any]:
    """Process-wide warm-up state shared by all sessions (only the holder is cached).

    A failed warm-up is recorded here, never cached as a result, so it can be retried.
    """
    return {"ok": False, "message": None, "failed_at": None, "lock": threading.Lock()}


def _ensure_warm(force: bool = False) -> Optional[str]:
    """Load the LLM once per server process and return a user message if that failed.

    Success is remembered, so reruns never reload the model. A failure is remembered for
    ``WARMUP_RETRY_S`` seconds (so a rerun does not block on a dead service every time) and
    is retried afterwards on the next rerun, or immediately when ``force`` is true. One
    session loads at a time. A visible spinner is shown while the model loads.
    """
    if os.environ.get(SKIP_WARMUP_ENV):
        return None
    state = _warm_state()
    if state["ok"]:
        return None
    with state["lock"]:
        if state["ok"]:
            return None
        failed_at = state["failed_at"]
        if not force and failed_at is not None and time.monotonic() - failed_at < WARMUP_RETRY_S:
            return state["message"]
        with st.spinner(WARMUP_SPINNER_TEXT):
            try:
                llm.warm_up()
            except PolarLibrarianError as exc:
                state.update(message=exc.user_message, failed_at=time.monotonic())
                return state["message"]
            except Exception as exc:  # a warm-up crash must not take the page down
                _LOG.warning("Warm-up failed unexpectedly (%s)", type(exc).__name__)
                state.update(message=GENERIC_ERROR, failed_at=time.monotonic())
                return state["message"]
        state.update(ok=True, message=None, failed_at=None)
    return None


# ---------------------------------------------------------------- rendering
def _render_error(exc: BaseException) -> None:
    """Show a friendly error. Never shows stack traces or raw model output."""
    code = exc.code if isinstance(exc, PolarLibrarianError) else "unexpected"
    message = exc.user_message if isinstance(exc, PolarLibrarianError) else GENERIC_ERROR
    render = _lookup("ui.layout", "render_error")
    if render:
        try:
            render(code, message)
            return
        except Exception as ui_exc:
            _LOG.warning("render_error failed (%s)", type(ui_exc).__name__)
    st.error(message)  # FALLBACK


def _render_citation(citation: dict[str, Any]) -> None:
    # Everything below comes from documents or the model, so it is shown as plain text.
    # ``st.text`` never interprets Markdown, so image or link syntax cannot load anything.
    section = f", {citation['section']}" if citation["section"] else ""
    st.text(
        f"{citation['doc']} ({citation['country']}, {citation['type']}, "
        f"{citation['date']}), page {citation['page']}{section}"
    )
    st.text(citation["quote"])


def _render_card_fallback(result: Result, qr_png: Optional[bytes], emergency_active: bool) -> None:
    """FALLBACK card using plain Streamlit widgets. No raw HTML, so model text is inert."""
    badge = VERDICT_BADGES[result["verdict"]]
    show = {
        "Allowed": st.success,
        "Needs permit": st.warning,
        "Not allowed": st.error,
        "Info": st.info,
        "Not in library": st.info,
    }[result["verdict"]]
    show(f"**{badge}**")
    st.text(result["answer"])  # model text: plain text only, never Markdown
    if result["citations"]:
        st.subheader("Evidence found and quoted")
        for citation in result["citations"]:
            _render_citation(citation)
    if emergency_active:
        st.subheader("Emergency steps")
        if result["emergency_steps"]:
            for step in result["emergency_steps"]:
                st.text(step["step"])
                st.text(
                    f"Source: {step['citation']['doc']}, page {step['citation']['page']}, "
                    f"{step['citation']['date']}"
                )
        else:
            st.write(NO_EMERGENCY_TEXT)
        st.caption(EMERGENCY_NOTICE)
    if qr_png:
        try:
            st.image(qr_png, width=180, caption="Scan to carry this card")
            st.download_button("Download QR (PNG)", qr_png, "polar_librarian_card.png", "image/png")
        except Exception as exc:  # features fail soft: an unreadable QR must not hide the verdict
            _LOG.warning("QR display failed (%s)", type(exc).__name__)
    st.caption(NOTICE)
    st.caption(EVIDENCE_NOTE)


def _render_card(result: Result, qr_png: Optional[bytes], emergency_active: bool) -> None:
    contract = _lookup("ui.verdict_card", "render_verdict_card")
    if contract:
        try:
            contract(result, qr_png, emergency_active=emergency_active)
            st.caption(NOTICE)
            return
        except Exception as exc:
            _LOG.warning("render_verdict_card failed (%s)", type(exc).__name__)
    _render_card_fallback(result, qr_png, emergency_active)


def _render_controls() -> tuple[Team, bool]:
    contract = _lookup("ui.layout", "render_sidebar")
    if contract:
        try:
            return contract()
        except Exception as exc:
            _LOG.warning("render_sidebar failed (%s)", type(exc).__name__)
    team = st.sidebar.selectbox("Team", list(core.TEAMS))  # FALLBACK
    toggle = st.sidebar.toggle("Emergency mode", value=False)
    return team, toggle  # type: ignore[return-value]


def _apply_theme() -> None:
    theme = _lookup("ui.theme", "apply_theme")
    if theme:
        try:
            theme()
        except Exception as exc:
            _LOG.warning("apply_theme failed (%s)", type(exc).__name__)


# ---------------------------------------------------------------- flow
def _ask(question: str, team: Team, toggle: bool) -> dict[str, Any]:
    """Call the engine and package the outcome for session state."""
    try:
        with st.spinner("Searching the local library and asking the local model..."):
            result = core.answer(question, team, emergency=toggle)
    except PolarLibrarianError as exc:
        return {"error": exc}
    except Exception as exc:  # last resort: never show a stack trace
        _LOG.exception("Unexpected error while answering (%s)", type(exc).__name__)
        return {"error": exc}
    return {
        "result": result,
        "question": question,
        "team": team,
        "emergency_active": _emergency_active(question, toggle),
        "qr": _make_qr(result, question, team),
    }


def main() -> None:
    """Render the page."""
    st.set_page_config(page_title="The Polar Librarian", page_icon="❄", layout="wide")
    _apply_theme()
    st.title("❄ The Polar Librarian")
    st.caption("Offline field-document assistant. Answers come only from the local library.")

    warm_message = _ensure_warm(force=st.session_state.pop("retry_warmup", False))
    if warm_message:
        st.warning(warm_message)
        if st.sidebar.button("Retry loading the local model"):
            st.session_state["retry_warmup"] = True
            st.rerun()

    team, toggle = _render_controls()
    question = st.text_area(
        "Your question",
        max_chars=MAX_QUESTION_CHARS,
        placeholder="Ask about regulations, permits, safety or field documentation.",
    )
    if st.button("Ask", type="primary"):
        st.session_state["outcome"] = _ask(question, team, toggle)

    outcome = st.session_state.get("outcome")
    if outcome is None:
        st.info("Ask a question to see a verdict card with verified citations.")
    elif "error" in outcome:
        _render_error(outcome["error"])
    else:
        _render_card(outcome["result"], outcome["qr"], outcome["emergency_active"])


main()
