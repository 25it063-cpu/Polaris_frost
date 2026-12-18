
import streamlit as st
import streamlit.components.v1 as components
from pathlib import Path
import html

UI_DIR = Path(__file__).parent
PROJECT_DIR = UI_DIR.parent


def load_effect(filename):
    """Load a locally bundled HTML effect."""
    path = UI_DIR / filename
    if path.exists():
        return path.read_text(encoding="utf-8")
    return None


def render_header():
    """Render the Polaris Frost hero section."""

    st.markdown("""
    <div class="app-header">
        <div class="offline-badge">
            <span class="status-dot"></span>
            OFFLINE • LOCAL LIBRARY
        </div>
        <h1>THE POLAR LIBRARIAN</h1>
        <p>
            Know the rule. See the proof. Pass it on.
            <br>No signal required.
        </p>
    </div>
    """, unsafe_allow_html=True)

    left, right = st.columns([1.2, 1])

    with left:
        st.markdown("""
        <div style="padding:22px 5px;">
            <p style="color:#FF5CB8;font-weight:800;
                      letter-spacing:2px;font-size:12px;">
                YOUR FIELD-READY KNOWLEDGE COMPANION
            </p>
            <h2 style="font-size:30px;">
                Explore with<br>confidence.
            </h2>
            <p style="color:#B8C9DA;">
                Check regulations, field manuals and permit
                requirements using your local document library.
                Every answer should come with proof.
            </p>
        </div>
        """, unsafe_allow_html=True)

    with right:
        bear_html = load_effect("effects.html")
        if bear_html:
            components.html(
                bear_html,
                height=320,
                scrolling=False
            )
        else:
            st.info("Polar bear illustration is not available.")

    render_sidebar_controls()



def render_sidebar_controls():
    """Render offline-friendly visual controls."""

    with st.sidebar:
        st.markdown("""
        <h2 style="color:#FF5CB8!important;">
            ✦ POLARIS
        </h2>
        <p style="color:#9FD8FF;">
            FIELD CONTROL CENTRE
        </p>
        """, unsafe_allow_html=True)

        if st.button("✦ Back to top", use_container_width=True):
            st.session_state["scroll_to_top"] = True

        st.divider()

        st.markdown("""
<div style="text-align:center; padding:12px 0;">
    <div style="font-size:65px;
                filter:drop-shadow(0 0 12px #36ff9f);">
        🎄
    </div>
    <div style="color:#36ff9f;
                font-weight:800;
                letter-spacing:3px;">
        POLARIS CHRISTMAS
    </div>
    <div style="color:#A9C9DB; font-size:12px;">
        Arctic Holiday Edition ✨
    </div>
</div>
""", unsafe_allow_html=True)
        st.markdown("### Power & effects")

        if "cold_mode" not in st.session_state:
            st.session_state["cold_mode"] = False

        if "snow_enabled" not in st.session_state:
            st.session_state["snow_enabled"] = True

        if "emergency_mode" not in st.session_state:
            st.session_state["emergency_mode"] = False

        cold_mode = st.toggle(
            "Cold mode",
            key="cold_mode"
        )

        snow_enabled = st.toggle(
            "Snow on/off",
            key="snow_enabled",
            disabled=cold_mode
        )

        emergency = st.toggle(
            "Emergency mode",
            key="emergency_mode"
        )

        if cold_mode:
            st.markdown(
                '<div class="cold-mode-marker"></div>',
                unsafe_allow_html=True
            )
            st.caption("Low-power mode active.")

        if cold_mode and snow_enabled:
            st.caption("Snow is paused while Cold mode is active.")

        st.divider()

        st.markdown("### Library status")

        st.markdown("""
        <div class="status-badge">
            <span class="status-dot"></span>
            LOCAL MODE ACTIVE
        </div>
        """, unsafe_allow_html=True)

        st.caption("Documents are accessed locally.")



def render_query_controls():
    """Render question input and search filters."""

    st.markdown("""
    <div class="search-panel">
        <h3>Ask the Polar Librarian</h3>
        <p style="color:#A9B9C9;">
            Search rules, permits and field guidance.
        </p>
    </div>
    """, unsafe_allow_html=True)

    question = st.text_area(
        "Your question",
        placeholder="Ask a rule, e.g. may we collect rock samples here?",
        height=95,
        key="polar_question"
    )

    col1, col2 = st.columns(2)

    with col1:
        team = st.text_input(
            "Field team",
            placeholder="Enter your team name",
            key="polar_team"
        )

    with col2:
        st.selectbox(
            "Region",
            ["All regions", "Antarctica", "Arctic"],
            key="polar_region"
        )

    col3, col4 = st.columns(2)

    with col3:
        st.selectbox(
            "Country",
            ["All countries", "India", "United Kingdom",
             "United States", "Other"],
            key="polar_country"
        )

    with col4:
        st.selectbox(
            "Document type",
            ["All types", "Legislation", "Treaty",
             "Protocol", "Safety manual", "Permit"],
            key="polar_doc_type"
        )

    return question, team


def render_proof(citation):
    """Render one document proof block."""

    doc = html.escape(str(citation.get("doc", "Unknown document")))
    country = html.escape(str(citation.get("country", "")))
    doc_type = html.escape(str(citation.get("type", "")))
    date = html.escape(str(citation.get("date", "Date unavailable")))
    page = html.escape(str(citation.get("page", "Unknown page")))
    section = html.escape(str(citation.get("section", "")))
    quote = html.escape(str(citation.get("quote", "No quote supplied")))

    st.markdown(f"""
    <div class="proof-card">
        <div class="proof-heading">✦ PROOF</div>
        <blockquote class="proof-quote">
            "{quote}"
        </blockquote>
        <div class="proof-meta">
            <strong>{doc}</strong><br>
            {country} • {doc_type}<br>
            Page: {page} • Date: {date}<br>
            {section}
        </div>
    </div>
    """, unsafe_allow_html=True)


def render_verdict_card(result):
    """Display a verdict with supporting document evidence."""

    verdict = str(result.get("verdict", "Not in library")).strip()

    states = {
        "allowed": {
            "class": "allowed",
            "icon": "✓",
            "label": "ALLOWED"
        },
        "needs permit": {
            "class": "permit",
            "icon": "⚠",
            "label": "NEEDS PERMIT"
        },
        "not allowed": {
            "class": "denied",
            "icon": "✕",
            "label": "NOT ALLOWED"
        },
        "not in library": {
            "class": "unknown",
            "icon": "?",
            "label": "NOT IN LIBRARY"
        }
    }

    state = states.get(verdict.lower(), states["not in library"])

    emergency_steps = result.get("emergency_steps", [])

    if st.session_state.get("emergency_mode", False):
        if emergency_steps:
            steps_html = "".join(
                f"<li>{html.escape(str(step))}</li>"
                for step in emergency_steps
            )
            st.markdown(f"""
            <div class="emergency-banner">
                <strong>⚠ EMERGENCY INSTRUCTIONS</strong>
                <ol>{steps_html}</ol>
            </div>
            """, unsafe_allow_html=True)

    answer = html.escape(str(result.get("answer", "")))

    st.markdown(f"""
    <div class="verdict-card {state['class']}">
        <div class="verdict-badge {state['class']}">
            <span>{state['icon']}</span>
            <span>{state['label']}</span>
        </div>
        <div class="verdict-answer">{answer}</div>
    </div>
    """, unsafe_allow_html=True)

    citations = result.get("citations", [])

    if citations:
        if len(citations) >= 2:
            left, right = st.columns(2)
            with left:
                render_proof(citations[0])
            with right:
                render_proof(citations[1])

            for citation in citations[2:]:
                render_proof(citation)
        else:
            for citation in citations:
                render_proof(citation)

    else:
        st.info("No supporting document quotation is available.")

    st.markdown("""
    <div class="legal-note">
        Shows what documents say, not a legal decision.
        Always check the applicable official requirements.
    </div>
    """, unsafe_allow_html=True)

    share_text = (
        f"Verdict: {verdict}\n"
        f"Answer: {result.get('answer', '')}\n"
    )

    for citation in citations:
        share_text += (
            f"\nDocument: {citation.get('doc', '')}"
            f"\nPage: {citation.get('page', '')}"
            f"\nQuote: {citation.get('quote', '')}\n"
        )

    st.download_button(
        "↗ Pass it on — Download text",
        data=share_text,
        file_name="polar-librarian-verdict.txt",
        mime="text/plain",
        use_container_width=True
    )


def render_empty_state():
    """Show an honest no-result state."""

    st.markdown("""
    <div class="empty-state">
        <div style="font-size:55px;">🐻‍❄️</div>
        <h3>Not in library. We won't guess.</h3>
        <p style="color:#A9B9C9;">
            Try another question or check whether the
            required document is available locally.
        </p>
    </div>
    """, unsafe_allow_html=True)
