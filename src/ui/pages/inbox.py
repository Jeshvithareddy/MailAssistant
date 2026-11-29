import streamlit as st
from src.models import Provider


def render(services):
    settings = services.settings(); st.title("Inbox")
    provider = Provider(settings.provider_name)
    categories = ["All"] + services.repos.categories.names()
    a,b,c,d = st.columns([2,1,1,1])
    search = a.text_input("Search", placeholder="Sender, subject or email text")
    category = b.selectbox("Category", categories)
    priority = c.selectbox("Priority", ["All", "Critical", "High", "Medium", "Low"])
    status = d.selectbox("Status", ["All", "Unread", "Read", "Not analysed", "Needs review", "Analysed", "Has draft"])
    frame = services.email_rows(search, category, priority, status, provider)
    st.caption(f"{len(frame)} email(s)")
    if frame.empty:
        st.info("No emails match these filters."); return
    st.dataframe(frame, use_container_width=True, hide_index=True)
    ids = frame["email_id"].tolist()
    selected = st.selectbox("Open email", ids, format_func=lambda x: f"{x} · {frame.loc[frame.email_id == x, 'subject'].iloc[0]}")
    email = services.repos.emails.get(selected)
    services.mark_read(selected, True)
    with st.container(border=True):
        st.subheader(email.subject); st.caption(f"{email.sender} · {email.received_at}")
        st.text(email.body)
    x,y,z = st.columns(3)
    external_ok = True
    if settings.provider_name != "mock":
        external_ok = st.checkbox(
            f"I understand this email will be sent to {settings.provider_name}. PII redaction is {'ON' if settings.redact_pii else 'OFF'}.",
            value=False, key=f"external_analysis_{selected}")
    if x.button("Run AI analysis", type="primary", use_container_width=True, disabled=not external_ok):
        with st.spinner("Analysing email..."):
            outcome = services.analyzer(settings).analyze_email(selected, force=True)
        if outcome.ok: st.success(f"Analysis {outcome.status}.")
        else: st.error(outcome.error or "Analysis failed")
        st.rerun()
    if y.button("Mark unread", use_container_width=True):
        services.mark_read(selected, False); st.rerun()
    analysis = services.analysis_for(selected, provider)
    if analysis:
        st.markdown("#### Latest analysis")
        st.write(f"**Category:** {analysis.category} · **Priority:** {analysis.priority.value} · **Confidence:** {analysis.confidence:.0%}")
        st.write(analysis.summary)
        st.caption(f"Intent: {analysis.intent or 'Not specified'} · Reply required: {'Yes' if analysis.needs_reply else 'No'}")
        if analysis.needs_review: st.warning("Human review recommended: " + ", ".join(analysis.review_reasons))
    st.markdown("#### Manual label")
    with st.form("manual_label"):
        current = services.repos.labels.get(selected)
        default_cat = current.category if current else (analysis.category if analysis else categories[1] if len(categories)>1 else "Other")
        chosen_cat = st.selectbox("Human category", services.repos.categories.names(), index=services.repos.categories.names().index(default_cat) if default_cat in services.repos.categories.names() else 0)
        chosen_priority = st.selectbox("Human priority", ["Unspecified", "Critical", "High", "Medium", "Low"])
        if st.form_submit_button("Save manual label"):
            services.label(selected, chosen_cat, None if chosen_priority == "Unspecified" else chosen_priority)
            st.success("Manual label saved.")
