
import streamlit as st


def apply_theme():
    """Apply the visual theme for The Polar Librarian."""

    st.markdown(
        """
        <style>
        .stApp {
            background-color: #EAF4F8;
            color: #142B45;
        }

        h1, h2, h3, p, label {
            color: #142B45;
        }

        .stButton > button {
            background-color: #142B45;
            color: white;
            border-radius: 8px;
            border: none;
            padding: 0.6rem 1.2rem;
        }

        .stButton > button:hover {
            background-color: #234B70;
            color: white;
        }

        .stTextInput input {
            background-color: white;
            color: #142B45;
            border-radius: 8px;
        }

        </style>
        """,
        unsafe_allow_html=True
    )
