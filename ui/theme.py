
import streamlit as st


def apply_theme():
    """Initialize Polaris Frost UI settings."""

    defaults = {
        "cold_mode": False,
        "snow_enabled": True,
        "emergency_mode": False,
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value
