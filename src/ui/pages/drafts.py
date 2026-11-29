import streamlit as st
from src.models import DraftStatus, Tone
from src.ui.components import provider_banner


def render(services):
    settings = services.settings(); provider_banner(settings); st.title("Draft Assistant")
    emails = services.repos.emails.list_emails()
    if not emails: st.info("Import emails before generating drafts."); return
    email_id = st.selectbox("Email to reply to", [e.email_id for e in emails],
                            format_func=lambda x: f"{x} · {services.repos.emails.get(x).subject}")
    tone = st.selectbox("Tone", [t.value for t in Tone if t is not Tone.CUSTOM],
                        index=[t.value for t in Tone if t is not Tone.CUSTOM].index(settings.default_tone.value) if settings.default_tone.value in [t.value for t in Tone if t is not Tone.CUSTOM] else 0)
    instruction = st.text_input("Optional instruction", max_chars=300)
    external_ok = True
    if settings.provider_name != "mock":
        external_ok = st.checkbox(
            f"I understand the email and draft context will be sent to {settings.provider_name}. PII redaction is {'ON' if settings.redact_pii else 'OFF'}.",
            value=False, key=f"external_draft_{email_id}")
    if st.button("Generate reply", type="primary", disabled=not external_ok):
        with st.spinner("Generating draft..."):
            result = services.drafter(settings).generate(email_id, tone, instruction=instruction)
        if result.ok: st.success(f"Draft {result.draft.id} created, version {result.version.version_no}.")
        else: st.error(result.error or "Draft generation failed")
        st.rerun()
    drafts = services.repos.drafts.list_drafts()
    if not drafts: st.info("No drafts yet."); return
    draft_id = st.selectbox("Draft history", [d.id for d in drafts],
                            format_func=lambda x: f"Draft {x} · {services.repos.drafts.get(x).email_id} · {services.repos.drafts.get(x).status.value}")
    draft = services.repos.drafts.get(draft_id); version = services.repos.drafts.latest_version(draft_id)
    st.caption(f"Status: {draft.status.value} · Tone: {draft.tone.value} · Version: {version.version_no}")
    edited = st.text_area("Draft text", value=version.content, height=230, key=f"draft_text_{draft_id}_{version.version_no}")
    if st.button("Save manual edit"):
        services.drafter(settings).edit(draft_id, edited, expected_version_no=version.version_no)
        st.success("New human version saved. Any previous approval is withdrawn."); st.rerun()
    st.markdown("#### AI revisions")
    p,q,r,s = st.columns(4)
    assistant = services.drafter(settings)
    actions = [(p,"Shorten",assistant.shorten),(q,"Expand",assistant.expand),(r,"Professionalise",assistant.make_more_professional)]
    for col,label,fn in actions:
        if col.button(label, disabled=draft.status == DraftStatus.REJECTED):
            out=fn(draft_id)
            st.success("Revision saved.") if out.ok else st.error(out.error or "Revision failed")
            st.rerun()
    new_tone = s.selectbox("Change tone", [t.value for t in Tone if t is not Tone.CUSTOM], key="revision_tone")
    if s.button("Apply tone", disabled=draft.status == DraftStatus.REJECTED):
        out=assistant.change_tone(draft_id,new_tone)
        st.success("Tone updated.") if out.ok else st.error(out.error or "Tone change failed")
        st.rerun()
    if version.flags:
        st.warning("Draft flags: " + "; ".join(version.flags))
    st.markdown("#### Human decision")
    reason = st.text_input("Decision note", key=f"decision_note_{draft_id}")
    acknowledge = st.checkbox("I reviewed and acknowledge unresolved placeholders / unverified details", key=f"ack_{draft_id}")
    x,y = st.columns(2)
    if x.button("Approve draft", disabled=draft.status in (DraftStatus.APPROVED,DraftStatus.REJECTED)):
        try:
            assistant.approve(draft_id, reason, expected_version_no=version.version_no, acknowledge_flags=acknowledge)
            st.success("Approval recorded. Nothing was sent."); st.rerun()
        except Exception as exc: st.error(str(exc))
    if y.button("Reject draft", disabled=draft.status in (DraftStatus.APPROVED,DraftStatus.REJECTED)):
        assistant.reject(draft_id, reason, expected_version_no=version.version_no)
        st.success("Draft rejected."); st.rerun()
    st.markdown("#### Version history")
    versions = services.repos.drafts.versions(draft_id)
    st.dataframe([{"Version":v.version_no,"Author":v.author.value,"Operation":v.operation,"Tone":v.tone.value,"Created":v.created_at,"Flags":", ".join(v.flags)} for v in versions], use_container_width=True, hide_index=True)
    restore_no = st.selectbox("Restore an earlier version as a new version", [v.version_no for v in versions])
    if st.button("Restore selected version", disabled=draft.status == DraftStatus.REJECTED):
        assistant.restore_version(draft_id, restore_no); st.success("Restored as a new version."); st.rerun()
    st.download_button("Export draft history CSV", services.export_draft_history(), "draft-history.csv", "text/csv")
