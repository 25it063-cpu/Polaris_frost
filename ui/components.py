
import streamlit as st




def render_header():
    """Display the neon cyberpunk application header."""

    st.markdown(
    """
    <div class="app-header">
        <h1>❄ THE POLAR LIBRARIAN</h1>
        <p>OFFLINE KNOWLEDGE. INSTANT DECISIONS.</p>
        <div style="display: inline-block;
                        border: 1px solid #A3FF12;
                        color: #A3FF12;
                        padding: 6px 15px;
                        border-radius: 20px;
                        font-size: 11px;
                        letter-spacing: 2px;
                        margin-top: 12px;">
            SYSTEM ONLINE
        </div>
    </div>
    """,
    unsafe_allow_html=True
)

def render_query_controls():
    """Display the question input and team selection."""

    st.markdown("### Ask the Polar Librarian")

    question = st.text_area(
        "Enter your question",
        placeholder="Example: Can our team collect ice samples in this region?",
        height=100
    )

    team = st.text_input(
        "Field Team",
        placeholder="Enter your team name"
    )

    return question, team
    

def render_verdict_card(result, qr_image=None):
    """Display a neon cyberpunk field decision card."""

    verdict = result.get("verdict", "Info")
    answer = result.get("answer", "No answer available.")

    verdict_colors = {
        "Allowed": "#A3FF12",
        "Needs permit": "#FFB020",
        "Not allowed": "#FF2E93",
        "Info": "#45C8FF",
        "Not in library": "#B9A5FF"
    }

    color = verdict_colors.get(verdict, "#A3FF12")

    st.markdown(
        f"""
        <div style="
            background: linear-gradient(145deg, #151A15, #101010);
            border: 1px solid {color};
            border-left: 6px solid #FF2E93;
            border-radius: 16px;
            padding: 28px;
            margin-top: 25px;
            box-shadow: 0 0 18px rgba(163,255,18,0.10);
        ">

            <p style="
                color: #A3FF12;
                font-size: 12px;
                font-weight: bold;
                letter-spacing: 3px;
            ">◈ FIELD DECISION RECORD</p>

            <hr style="border-color: #394239;">

            <div style="
                display: inline-block;
                border: 2px solid {color};
                color: {color};
                padding: 12px 22px;
                border-radius: 8px;
                transform: rotate(-2deg);
                font-size: 23px;
                font-weight: 900;
                letter-spacing: 2px;
                text-shadow: 0 0 10px {color};
                box-shadow: 0 0 12px {color}33;
            ">
                {verdict.upper()}
            </div>

            <h3 style="
                color: #FF2E93;
                margin-top: 28px;
                letter-spacing: 2px;
            ">DECISION SUMMARY</h3>

            <p style="
                color: #F5F5F5;
                font-size: 16px;
                line-height: 1.8;
            ">{answer}</p>

            <hr style="border-color: #394239;">

            <p style="
                color: #A3FF12;
                font-size: 11px;
                letter-spacing: 2px;
            ">POLAR LIBRARIAN // FIELD INTELLIGENCE</p>

        </div>
        """,
        unsafe_allow_html=True
    )

    citations = result.get("citations", [])

    if citations:
        st.markdown("### 📚 Reference Documents")

        for citation in citations:
            st.markdown(
                f"""
                <div style="
                    background: #151A15;
                    border: 1px solid #FF2E93;
                    border-radius: 10px;
                    padding: 16px;
                    margin-bottom: 12px;
                ">
                    <h4 style="color: #A3FF12;">
                        {citation.get('doc', 'Unknown document')}
                    </h4>
                    <p>Country: {citation.get('country', 'N/A')}</p>
                    <p>Type: {citation.get('type', 'N/A')}</p>
                    <p>Date: {citation.get('date', 'N/A')}</p>
                    <p>Page: {citation.get('page', 'N/A')}</p>
                    <p>Section: {citation.get('section', 'N/A')}</p>
                    <p>Quote: {citation.get('quote', 'N/A')}</p>
                </div>
                """,
                unsafe_allow_html=True
            )

    emergency_steps = result.get("emergency_steps", [])

    if emergency_steps:
        st.markdown("### 🚨 Emergency Instructions")

        for step in emergency_steps:
            st.warning(step)

    if qr_image is not None:
        st.markdown("### 📱 Share this field decision")
        st.image(qr_image, width=180)




def render_empty_state():
    """Display the initial empty state."""

    st.info(
        "❄️ Welcome, field explorer! "
        "Ask a question to receive a field-ready answer."
    )
