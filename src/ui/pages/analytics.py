import matplotlib.pyplot as plt
import streamlit as st
from src.models import Provider
from src.prompts import PROMPT_VERSION
from src.ui.charts import bar_chart, confidence_histogram


def render(services):
    st.title("Analytics")
    settings = services.settings()
    runs = services.analysis_runs()
    if not runs:
        st.info("No stored analysis runs yet. Analyse emails from Inbox first.")
        return
    labels = [f"{p.upper()} · {m} · {v or 'legacy prompt'}" for p, m, v in runs]
    preferred = next((i for i, r in enumerate(runs) if r[0] == settings.provider_name), 0)
    selected = st.selectbox("Evaluation run (one provider/model/prompt at a time)", range(len(runs)),
                            index=preferred, format_func=lambda i: labels[i])
    provider_name, model, prompt_version = runs[selected]
    if provider_name == "mock":
        st.warning("MOCK RESULTS · Rule-based keyword matching, not AI performance. These metrics must not be presented as model quality.")
    a,b = st.columns(2); a.metric("Provider", provider_name.upper()); b.metric("Model", model)
    frame, metrics = services.analytics(provider_name, model, prompt_version)
    st.metric("Ground-truth emails", metrics.get("coverage", {}).get("emails_with_ground_truth", 0))
    st.metric("Analysed", metrics.get("coverage", {}).get("analysed", 0))
    if "category" not in metrics:
        st.info(metrics.get("note", "No evaluation data is available for this run."))
    else:
        cat = metrics["category"]
        x,y,z = st.columns(3); x.metric("Category accuracy", f"{cat['accuracy_strict']:.1%}"); y.metric("Macro F1", f"{cat['macro']['f1']:.1%}"); z.metric("Review rate", f"{metrics['human_review']['review_rate']:.1%}")
        st.markdown("### Category metrics")
        st.dataframe([{"Category":k,**v} for k,v in cat["per_class"].items()], use_container_width=True, hide_index=True)
        if "priority" in metrics:
            st.markdown("### Priority metrics")
            p=metrics["priority"]; st.write(f"Accuracy: {p['accuracy']:.1%} · Within one level: {p['within_one_level']:.1%} · Macro F1: {p['macro']['f1']:.1%}")
        from src.models import Provider
        analyses = services.repos.analyses.list_latest(Provider(provider_name))
        analyses = [a for a in analyses if a.model == model and a.prompt_version == prompt_version]
        fig = confidence_histogram([a.confidence for a in analyses]); st.pyplot(fig); plt.close(fig)
        fig = bar_chart(metrics["human_review"].get("reasons",{}), "Human review reasons"); st.pyplot(fig); plt.close(fig)
        st.write("**Review statistics:**", metrics["human_review"])
    st.download_button("Export evaluation rows CSV", services.export_frame(frame), "email-evaluation.csv", "text/csv")
