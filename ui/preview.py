
import streamlit as st
from pathlib import Path

from ui.theme import apply_theme
from ui.components import (
    render_header,
    render_query_controls,
    render_verdict_card,
    render_empty_state,
)

st.set_page_config(
    page_title="The Polar Librarian",
    page_icon="❄️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Initialize session settings
apply_theme()

# Load Polaris Frost CSS
css_path = Path(__file__).with_name("styles.css")
css = css_path.read_text(encoding="utf-8")

st.markdown(
    f"<style>{css}</style>",
    unsafe_allow_html=True,
)


# Full-page snow effect
if (
    st.session_state.get("snow_enabled", True)
    and not st.session_state.get("cold_mode", False)
):
    st.markdown(
        '<div class="snow-active"></div>',
        unsafe_allow_html=True
    )


# Application header
render_header()

# Demo notice
st.markdown("""
<div class="glass-card">
    <span style="color:#FF5CB8;font-weight:800;">
        ◈ DEMO MODE
    </span>
    <span style="color:#E8F4FF;">
        &nbsp; | &nbsp; SAMPLE DATA ONLY
    </span>
</div>
""", unsafe_allow_html=True)

# Ask screen
question, team = render_query_controls()

if st.button("✦ Preview Sample Verdict", use_container_width=True):

    if question.strip() and team.strip():

        sample_result = {
            "verdict": "Needs permit",
            "answer": (
                "DEMO ONLY: Collecting mineral resource samples "
                "in Antarctica requires a permit under the "
                "applicable Indian Antarctic legislation. "
                "Check the relevant authority before acting."
            ),
            "citations": [
                {
                    "doc": "DEMO - Indian Antarctic Act 2022",
                    "country": "India",
                    "type": "Legislation",
                    "date": "2022",
                    "page": "Demo page",
                    "section": "Section 7(b)",
                    "quote": (
                        "This is demonstration text only. "
                        "Replace with an exact verified quotation "
                        "from the local document."
                    ),
                }
            ],
            "emergency_steps": [
                "Move away from the danger zone.",
                "Inform the field team leader immediately.",
                "Contact emergency services if required.",
            ],
        }

        render_verdict_card(sample_result)

    else:
        st.warning(
            "Please enter both your question and team name."
        )

else:
    render_empty_state()

st.divider()

st.markdown("""
<div style="text-align:center;padding:15px;color:#A9B9C9;">
    THE POLAR LIBRARIAN
    <br>
    <span style="color:#FF5CB8;">
        Know the rule. See the proof. Pass it on.
    </span>
    <br>
    <small>Offline-first • Evidence-led • No guessing</small>
</div>
""", unsafe_allow_html=True)
