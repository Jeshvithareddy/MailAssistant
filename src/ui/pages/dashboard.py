import matplotlib.pyplot as plt
import streamlit as st
from src.ui.charts import bar_chart
from src.ui.components import provider_banner


def render(services):
    settings = services.settings(); provider_banner(settings)
    st.title("Email Intelligence")
    st.caption("A private workspace for classifying, understanding and drafting email replies.")
    try:
        from src.models import Provider
        provider = Provider(settings.provider_name)
        data = services.dashboard(provider)
    except Exception as exc:
        st.error(f"Dashboard could not load: {exc}"); return
    a, b, c, d = st.columns(4)
    a.metric("Total emails", data["total"]); b.metric("Unread", data["unread"])
    c.metric("Analysed", data["analysed"]); d.metric("Pending drafts", data["pending_drafts"])
    left, right = st.columns(2)
    with left:
        fig = bar_chart(data["categories"], "Category distribution"); st.pyplot(fig); plt.close(fig)
    with right:
        fig = bar_chart(data["priorities"], "Priority distribution"); st.pyplot(fig); plt.close(fig)
    st.subheader("Recent emails")
    if data["recent"]:
        st.dataframe([{"ID": e.email_id, "Sender": e.sender, "Subject": e.subject, "Received": e.received_at}
                      for e in data["recent"]], use_container_width=True, hide_index=True)
    else:
        st.info("No emails imported yet. Import the synthetic dataset from Settings.")
