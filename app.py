"""The Polar Librarian: Streamlit entry point.

Run: ``streamlit run app.py``. Wires Member 3's Polaris Frost UI (``ui.components``) to
Member 1's ``core.answer`` and Member 4's emergency and QR features.

The Result is only displayed, never changed. The one copy made for display strips
``emergency_steps`` before it reaches ``ui.components.render_verdict_card``, which would
otherwise turn each structured step into the text of a dict. Emergency steps are rendered
here as plain text with their source.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional

import streamlit as st

from ui import components, theme  # frontend: must always import

if TYPE_CHECKING:
    from core import Result, Team

_LOG = logging.getLogger("polar_librarian.app")

# ---------------------------------------------------------------- backend imports
# The backend is imported separately from the frontend. If it cannot load (for example on a
# host without Ollama or Chroma), the page still renders and shows a clear message when a
# question is asked. The fallback values below only mirror core.config / core.types so the
# form can be drawn; they are never used to produce an answer.
GENERIC_ERROR = "Something went wrong while preparing the answer. Please try again."
BACKEND_DOWN_MESSAGE = (
    "The answer engine is not available on this server. The Polar Librarian needs the local "
    "model service (Ollama) and the local document index, so it must run on the field laptop."
)
FALLBACK_TEAMS: tuple[str, ...] = ("India", "UK", "Both")
FALLBACK_MAX_QUESTION_CHARS = 1000


class _BackendUnavailable(Exception):
    """Stand-in for ``PolarLibrarianError`` when ``core`` cannot be imported."""

    code = "backend_unavailable"
    user_message = BACKEND_DOWN_MESSAGE


try:
    import core
    from core import PolarLibrarianError, llm
    from core.config import MAX_QUESTION_CHARS

    TEAMS: tuple[str, ...] = tuple(core.TEAMS)
    BACKEND_IMPORT_ERROR: Optional[str] = None
except Exception as _exc:  # backend failure must not stop the frontend
    _LOG.exception("Backend (core) failed to import")
    core = None  # type: ignore[assignment]
    llm = None  # type: ignore[assignment]
    PolarLibrarianError = _BackendUnavailable  # type: ignore[misc,assignment]
    MAX_QUESTION_CHARS = FALLBACK_MAX_QUESTION_CHARS
    TEAMS = FALLBACK_TEAMS
    BACKEND_IMPORT_ERROR = type(_exc).__name__

try:
    from features.emergency import is_emergency
except Exception:  # features fail soft
    _LOG.exception("features.emergency failed to import")
    is_emergency = None  # type: ignore[assignment]

try:
    from features.qr import make_qr_png
except Exception:  # features fail soft
    _LOG.exception("features.qr failed to import")
    make_qr_png = None  # type: ignore[assignment]

CSS_PATH = Path(__file__).resolve().parent / "ui" / "styles.css"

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
SEARCH_PANEL_HTML = (
    '<div class="search-panel"><h3>Ask the Polar Librarian</h3>'
    '<p style="color:#A9B9C9;">Search rules, permits and field guidance.</p></div>'
)
ASK_LABEL = "✦ Ask the Polar Librarian"
# Neutral start state in Member 3's empty-state card style. Her ``render_empty_state`` says
# "Not in library", which would be wrong before any question is asked.
PROMPT_HTML = (
    '<div class="empty-state"><div style="font-size:55px;">🐻‍❄️</div>'
    "<h3>Ask a question to see a verdict card with verified citations.</h3>"
    '<p style="color:#A9B9C9;">Answers come only from the local library.</p></div>'
)
# Static footer copied from Member 3's ui/preview.py.
FOOTER_HTML = (
    '<div style="text-align:center;padding:15px;color:#A9B9C9;">THE POLAR LIBRARIAN<br>'
    '<span style="color:#FF5CB8;">Know the rule. See the proof. Pass it on.</span><br>'
    "<small>Offline-first • Evidence-led • No guessing</small></div>"
)
# Which documents each team filter covers (product rule: International is always included).
TEAM_SCOPE = {
    "India": "India + International",
    "UK": "UK + International",
    "Both": "India + UK + International",
}
LIBRARY_REGION = "Antarctica (whole library)"
ALL_DOC_TYPES = "All types"
SKIP_WARMUP_ENV = "POLAR_SKIP_WARMUP"
WARMUP_RETRY_S = 30.0  # after a failed warm-up, wait this long before trying again on a rerun
WARMUP_SPINNER_TEXT = "Loading the local model (the first start can take a minute)..."


# ---------------------------------------------------------------- features (fail soft)
def _emergency_active(question: str, toggle: bool) -> bool:
    """Same OR rule as the engine, used only to decide what to display."""
    if toggle:
        return True
    if is_emergency is None:
        return False
    try:
        return bool(is_emergency(question))
    except Exception:  # features fail soft
        _LOG.exception("is_emergency failed")
        return False


def _make_qr(result: Result) -> Optional[bytes]:
    """Return a QR PNG for the card, or None. QR failure never affects the verdict."""
    if make_qr_png is None:
        return None
    try:
        return make_qr_png(result)
    except Exception:  # features fail soft
        _LOG.exception("QR generation failed")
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
    if os.environ.get(SKIP_WARMUP_ENV) or llm is None:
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
def _inject_css() -> None:
    """Inject Member 3's stylesheet from the local file system."""
    if not CSS_PATH.is_file():
        _LOG.error("Stylesheet not found: %s", CSS_PATH)
        return
    st.html(CSS_PATH)  # a local .css path: Streamlit wraps it in <style>, nothing is fetched


def _inject_snow() -> None:
    """Switch on the CSS snow layer unless snow is off or Cold mode is active."""
    if st.session_state.get("snow_enabled", True) and not st.session_state.get("cold_mode", False):
        st.html('<div class="snow-active"></div>')


def _render_error(exc: BaseException) -> None:
    """Show a friendly error. Never shows stack traces or raw model output."""
    if isinstance(exc, PolarLibrarianError):
        _LOG.warning("Answer failed (%s)", exc.code)
        st.error(exc.user_message)
    else:
        st.error(GENERIC_ERROR)


def _render_emergency_steps(result: Result) -> None:
    """Show emergency steps as plain text with their source. Independent of the verdict."""
    try:
        st.warning("EMERGENCY INSTRUCTIONS")
        steps = result["emergency_steps"]
        if not steps:
            st.write(NO_EMERGENCY_TEXT)
        for number, step in enumerate(steps, start=1):
            cite = step["citation"]
            st.text(f"{number}. {step['step']}")  # document text: plain text only
            st.caption(f"Source: {cite['doc']}, page {cite['page']}, {cite['date']}")
        st.caption(EMERGENCY_NOTICE)
    except (KeyError, TypeError):
        _LOG.exception("Emergency steps could not be displayed")
        st.warning(NO_EMERGENCY_TEXT)


def _render_info_card(result: Result) -> None:
    """Card for the ``Info`` verdict, which ``ui.components`` has no style for.

    ``render_verdict_card`` would label it NOT IN LIBRARY, which is wrong, so this uses
    safe Streamlit widgets and Member 3's escaping ``render_proof`` for each quote.
    """
    st.info("INFO")
    st.text(result["answer"])
    for citation in result["citations"]:
        components.render_proof(citation)


def _render_card(result: Result, qr_png: Optional[bytes], emergency_active: bool) -> None:
    if emergency_active:
        _render_emergency_steps(result)
    if result["verdict"] == "Info":
        _render_info_card(result)
    else:
        display = {**result, "emergency_steps": []}  # display copy, see module docstring
        components.render_verdict_card(display)
    if result["verdict"] == "Not in library":
        components.render_empty_state()
    if qr_png:
        try:
            st.image(qr_png, width=180, caption="Scan to carry this card")
            st.download_button("Download QR (PNG)", qr_png, "polar_librarian_card.png", "image/png")
        except Exception:  # features fail soft: an unreadable QR must not hide the verdict
            _LOG.exception("QR display failed")
    st.caption(NOTICE)
    st.caption(EVIDENCE_NOTE)


def _render_query_form() -> tuple[str, Team]:
    """Question box and team filter.

    ``ui.components.render_query_controls`` is not used: it takes a free-text team and
    offers Region, Country and Document type filters that do not filter anything.
    """
    st.html(SEARCH_PANEL_HTML)  # static markup from Member 3's design, no untrusted text
    question = st.text_area(
        "Your question",
        max_chars=MAX_QUESTION_CHARS,
        height=95,
        placeholder="Ask a rule, e.g. may we collect rock samples here?",
        key="polar_question",
    )
    # Same 2 x 2 grid as Member 3's design. Only "Field team" filters; the other three are
    # read-only so they show what is searched without pretending to be filters.
    col1, col2 = st.columns(2)
    with col1:
        team = st.selectbox("Field team", list(TEAMS), key="polar_team")
    with col2:
        st.selectbox("Region", [LIBRARY_REGION], disabled=True, key="polar_region")
    col3, col4 = st.columns(2)
    with col3:
        st.selectbox(
            "Country", [TEAM_SCOPE[team]], disabled=True, key=f"polar_country_{team}"
        )
    with col4:
        st.selectbox("Document type", [ALL_DOC_TYPES], disabled=True, key="polar_doc_type")
    st.caption("Country follows the field team. Region and document type cover the whole library.")
    return question, team  # type: ignore[return-value]


# ---------------------------------------------------------------- flow
def _ask(question: str, team: Team, toggle: bool) -> dict[str, Any]:
    """Call the engine and package the outcome for session state."""
    if core is None:
        return {"error": _BackendUnavailable()}
    try:
        with st.spinner("Searching the local library and asking the local model..."):
            result = core.answer(question, team, emergency=toggle)
    except PolarLibrarianError as exc:
        return {"error": exc}
    except Exception as exc:  # last resort: never show a stack trace
        _LOG.exception("Unexpected error while answering")
        return {"error": exc}
    return {
        "result": result,
        "emergency_active": _emergency_active(question, toggle),
        "qr": _make_qr(result),
    }


def main() -> None:
    """Render the page."""
    st.set_page_config(
        page_title="The Polar Librarian",
        page_icon="❄",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    theme.apply_theme()
    _inject_css()
    _inject_snow()
    components.render_header()  # also draws the sidebar controls (cold, snow, emergency)

    warm_message = _ensure_warm(force=st.session_state.pop("retry_warmup", False))
    if warm_message:
        st.warning(warm_message)
        if st.sidebar.button("Retry loading the local model"):
            st.session_state["retry_warmup"] = True
            st.rerun()

    question, team = _render_query_form()
    # Default button type so Member 3's ``.stButton>button`` gradient style applies.
    if st.button(ASK_LABEL, use_container_width=True):
        toggle = bool(st.session_state.get("emergency_mode", False))
        st.session_state["outcome"] = _ask(question, team, toggle)

    outcome = st.session_state.get("outcome")
    if outcome is None:
        st.html(PROMPT_HTML)
    elif "error" in outcome:
        _render_error(outcome["error"])
    else:
        _render_card(outcome["result"], outcome["qr"], outcome["emergency_active"])

    st.divider()
    st.html(FOOTER_HTML)


main()
