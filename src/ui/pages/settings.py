import streamlit as st
from pydantic import ValidationError
from src.models import AppSettings, Tone


def render(services):
    st.title("Settings")
    current=services.settings()
    with st.form("preferences"):
        provider=st.selectbox("LLM provider",["mock","gemini","claude"],index=["mock","gemini","claude"].index(current.provider_name))
        gemini_model=st.text_input("Gemini model",current.gemini_model)
        claude_model=st.text_input("Claude model",current.claude_model)
        user_name=st.text_input("Your name for draft sign-offs",current.user_name)
        tone=st.selectbox("Default draft tone",[t.value for t in Tone],index=[t.value for t in Tone].index(current.default_tone.value))
        confidence=st.slider("Confidence threshold for human review",0.0,1.0,current.confidence_threshold,0.01)
        max_chars=st.number_input("Maximum email characters sent for analysis",200,50000,current.max_email_chars,100)
        redact=st.checkbox("Redact personal information before external AI calls",value=current.redact_pii)
        custom=st.text_input("Custom tone description",current.custom_tone_description)
        saved=st.form_submit_button("Save settings",type="primary")
    if saved:
        try:
            new=AppSettings(confidence_threshold=confidence,default_tone=Tone(tone),custom_tone_description=custom,
                            priority_thresholds=current.priority_thresholds,max_email_chars=int(max_chars),redact_pii=redact,
                            provider_name=provider,gemini_model=gemini_model,claude_model=claude_model,user_name=user_name)
            services.save_settings(new); st.success("Settings saved."); st.rerun()
        except (ValidationError,ValueError) as exc: st.error(str(exc))
    st.markdown("### API configuration status")
    statuses=services.provider_status()
    st.dataframe([{"Provider":name,"Model":v["model"],"API key":("Not required" if name=="mock" else "Configured" if v["key_configured"] else "Not configured")} for name,v in statuses.items()],use_container_width=True,hide_index=True)
    st.caption("API keys are read from environment variables / .env and are never stored in SQLite or displayed here.")
    if provider!="mock" and not statuses[provider]["key_configured"]:
        st.warning(f"{provider} is selected but its API key is not configured. Add it to .env before making a live call.")
    st.markdown("### Categories")
    for cat in services.repos.categories.list_categories(active_only=False):
        st.write(f"**{cat.name}** {'(default)' if cat.is_default else '(custom)'} · {'Active' if cat.is_active else 'Inactive'}")
    with st.form("add_category"):
        name=st.text_input("New category name",max_chars=60); desc=st.text_input("Description",max_chars=500)
        if st.form_submit_button("Add category"):
            try: services.repos.categories.add(name,desc); st.success("Category added."); st.rerun()
            except Exception as exc: st.error(str(exc))
    st.markdown("### Dataset")
    st.caption("The project uses a synthetic dataset. Import is safe to repeat; existing IDs are skipped.")
    if st.button("Import synthetic dataset"):
        added=services.ensure_demo_data()
        if added==0 and services.repos.emails.count(): st.info("No new records imported. Existing records were preserved.")
        else: st.success(f"Imported {added} email(s).")
