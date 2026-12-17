

import streamlit as st
from pathlib import Path

from ui.theme import apply_theme
from ui.components import (
    render_header,
    render_query_controls,
    render_verdict_card,
    render_empty_state
)


st.set_page_config(
    page_title="The Polar Librarian",
    page_icon="❄️",
    layout="wide"
)

# Apply theme
apply_theme()

# Load custom CSS
css_path = Path(__file__).with_name("styles.css")
css = css_path.read_text(encoding="utf-8")

st.markdown(
    f"<style>{css}</style>",
    unsafe_allow_html=True
)

# Application header
render_header()

st.markdown(
    """
    <div style="
        background: #151A15;
        border: 1px solid #A3FF12;
        border-left: 4px solid #FF2E93;
        padding: 12px 18px;
        border-radius: 8px;
        color: #A3FF12;
        font-weight: bold;
        letter-spacing: 1px;
    ">
        ◈ DEMO MODE &nbsp; | &nbsp; SAMPLE DATA ONLY
    </div>
    """,
    unsafe_allow_html=True
)
st.divider()

# Question controls
question, team = render_query_controls()

if st.button("Preview Sample Verdict"):
    if question.strip() and team.strip():

        # Clearly labelled demonstration data.
        # This is NOT a real legal decision.
        sample_result = {
            "verdict": "Allowed",
            "answer": (
                "DEMO ONLY: This sample answer shows "
                "how a field decision will appear. "
                "Actual answers will come from the core system."
            ),
            "citations": [ {
        "doc": "DEMO - Polar Field Guidelines",
        "country": "Antarctica",
        "type": "Guideline",
        "date": "2026",
        "page": "Demo page",
        "section": "Sample section",
        "quote": "This is demonstration text only."
    }],
            "emergency_steps": ["Move away from the danger zone.",
    "Inform the field team leader immediately.",
    "Contact emergency services if required."]
        }

        render_verdict_card(sample_result)

    else:
        st.warning("Please enter both a question and team name.")

else:
    render_empty_state()
