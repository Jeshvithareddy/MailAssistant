import streamlit as st


def provider_banner(settings):
    if settings.provider_name == "mock":
        st.warning("MOCK MODE · Rule-based output, not an AI model. Do not report mock metrics as AI performance.")
    else:
        st.info(f"External provider: {settings.provider_name}. PII redaction: {'ON' if settings.redact_pii else 'OFF'}.")


def show_error(error):
    st.error(str(error))


def empty_state(message):
    st.info(message)
