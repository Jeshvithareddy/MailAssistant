"""Streamlit entry point for the Email AI Assistant (Stage 7)."""
import streamlit as st
from src.ui.state import get_services
from src.ui.pages import dashboard, inbox, analysis, drafts, analytics, settings

st.set_page_config(page_title="Mail Intelligence", page_icon="✉️", layout="wide", initial_sidebar_state="expanded")
st.markdown("""
<style>
:root { color-scheme: light; }
.block-container { padding-top: 2rem; padding-bottom: 3rem; max-width: 1440px; }
[data-testid="stSidebar"] { border-right: 1px solid rgba(120,120,120,.18); }
[data-testid="stMetric"] { background: rgba(120,120,120,.07); padding: 1rem; border-radius: 12px; }
.stButton > button, .stDownloadButton > button { border-radius: 9px; }
</style>
""", unsafe_allow_html=True)
services = get_services()
nav = st.navigation([
    st.Page(
        lambda: dashboard.render(services),
        title="Dashboard",
        icon="🏠",
        default=True
    ),
    st.Page(
        lambda: inbox.render(services),
        title="Inbox",
        icon="📥",
        url_path="inbox"
    ),
    st.Page(
        lambda: analysis.render(services),
        title="AI Analysis",
        icon="🤖",
        url_path="analysis"
    ),
    st.Page(
        lambda: drafts.render(services),
        title="Draft Assistant",
        icon="✍️",
        url_path="drafts"
    ),
    st.Page(
        lambda: analytics.render(services),
        title="Analytics",
        icon="📊",
        url_path="analytics"
    ),
    st.Page(
        lambda: settings.render(services),
        title="Settings",
        icon="⚙️",
        url_path="settings"
    ),
])

nav.run()