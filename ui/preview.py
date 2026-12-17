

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

st.caption("UI PREVIEW MODE — Sample data only")

st.divider()

# Question controls
question, team = render_query_controls()

if st.button("Preview Sample Verdict"):
    if question.strip() and team.strip():

        # Clearly labelled demonstration data.
        # This is NOT a real legal decision.
        sample_result = {
            "verdict": "Needs permit",
            "answer": (
                "DEMO ONLY: This sample answer shows "
                "how a field decision will appear. "
                "Actual answers will come from the core system."
            ),
            "citations": [],
            "emergency_steps": []
        }

        render_verdict_card(sample_result)

    else:
        st.warning("Please enter both a question and team name.")

else:
    render_empty_state()
