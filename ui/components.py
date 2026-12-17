
import streamlit as st


def render_header():
    """Display the application header."""

    st.markdown(
        """
        <div class="app-header">
            <h1>❄️ THE POLAR LIBRARIAN</h1>
            <p>Your Offline Field Knowledge Assistant</p>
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
    """Display the verdict and answer returned by the core system."""

    verdict = result.get("verdict", "Info")
    answer = result.get("answer", "No answer available.")

    verdict_colors = {
        "Allowed": "#2E8B57",
        "Needs permit": "#C87524",
        "Not allowed": "#B91C1C",
        "Info": "#2563EB",
        "Not in library": "#64748B"
    }

    color = verdict_colors.get(verdict, "#2563EB")

    st.markdown(
        f"""
        <div style="
            background-color: #FFFFFF;
            border: 2px solid {color};
            border-radius: 12px;
            padding: 22px;
            margin-top: 20px;
        ">
            <h2 style="color: {color};">
                VERDICT: {verdict.upper()}
            </h2>
            <p style="color: #142B45;">{answer}</p>
        </div>
        """,
        unsafe_allow_html=True
    )

    citations = result.get("citations", [])

    if citations:
        st.markdown("### 📚 Sources")

        for citation in citations:
            st.markdown(
                f"""
                **{citation.get('doc', 'Unknown document')}**

                Country: {citation.get('country', 'N/A')}  
                Page: {citation.get('page', 'N/A')}  
                Section: {citation.get('section', 'N/A')}
                """
            )

    emergency_steps = result.get("emergency_steps", [])

    if emergency_steps:
        st.markdown("### 🚨 Emergency Steps")

        for step in emergency_steps:
            st.warning(step)

    if qr_image is not None:
        st.markdown("### 📱 Share this result")
        st.image(qr_image, width=180)


def render_empty_state():
    """Display the initial empty state."""

    st.info(
        "❄️ Welcome, field explorer! "
        "Ask a question to receive a field-ready answer."
    )
