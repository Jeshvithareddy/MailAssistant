"""Streamlit resource access; imported only by the Streamlit entry point/pages."""
import streamlit as st
from src import config
from src.ui.services import AppServices


@st.cache_resource
def get_services():
    config.load_env()
    services = AppServices.open()
    services.ensure_demo_data()
    return services
