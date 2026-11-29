import streamlit as st
from src.models import Provider
from src.ui.formatting import review_text


def render(services):
    st.title("AI Analysis")
    settings = services.settings()
    provider = Provider(settings.provider_name)
    analysed = services.repos.analyses.list_latest(provider)
    if not analysed:
        st.info("No analysis exists for the selected provider. Analyse an email from Inbox."); return
    ids = [a.email_id for a in analysed]
    email_id = st.selectbox("Select analysed email", ids)
    email = services.repos.emails.get(email_id); a = services.analysis_for(email_id, provider)
    st.subheader(email.subject); st.caption(f"{email.sender} · {email.received_at}")
    c1,c2,c3 = st.columns(3); c1.metric("Category", a.category); c2.metric("Priority", a.priority.value); c3.metric("Confidence", f"{a.confidence:.0%}")
    st.markdown("### Summary"); st.text(a.summary)
    st.markdown("### Intent"); st.text(a.intent or "Not provided")
    st.markdown("### Required action"); st.text(a.required_action)
    st.write("**Reply required:**", "Yes" if a.needs_reply else "No")
    st.write("**Sentiment:**", a.sentiment.value)
    st.write("**Urgency:**", f"{a.urgency_score}/100")
    st.text("Urgency reason: " + (a.urgency_reason or "Not provided"))
    st.markdown("### Important dates")
    for date in a.important_dates: st.write("• " + date)
    if not a.important_dates: st.caption("No important dates extracted.")
    if a.needs_review: st.warning(review_text(a))
    else: st.success(review_text(a))
    if a.injection_flag: st.error("Prompt-injection indicators detected: " + ", ".join(a.injection_matches))
    st.caption(f"Provider: {a.provider.value} · Model: {a.model} · Prompt: {a.prompt_version} · Run: {a.created_at}")
