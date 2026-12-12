"""Entry point: streamlit run app.py"""
import streamlit as st

from local_store import initialize_database
from ui.styles import inject_css
from ui.components import brand, sidebar_filters
from services.data_service import load_all, refresh_live
from views import home, manual_entry, ai_user_formatter, reports, records, incidents
from chatbot import render_chat

st.set_page_config(page_title="AI Platform Operations", page_icon="🤖", layout="wide")
initialize_database()
inject_css()
render_chat()

PAGES = {
    "🏠 Dashboard": home,
    "📥 Excel Upload + AI": manual_entry,
    "✨ AccessPrep AI": ai_user_formatter,
    "📊 Reports": reports,
    "🎫 Incidents": incidents,
    "🔎 Records": records,
}
st.session_state.setdefault("page", "🏠 Dashboard")

with st.sidebar:
    brand()
    page = st.radio("Navigate", list(PAGES), key="page", label_visibility="collapsed")
    st.divider()
    if st.button("🔄 Refresh ServiceNow", use_container_width=True):
        with st.spinner("Fetching from ServiceNow..."):
            try:
                refresh_live()
                st.session_state.pop("snow_error", None)
            except Exception as e:
                st.session_state["snow_error"] = str(e)
        st.rerun()

df, status = load_all()
filtered = sidebar_filters(df)

if st.session_state.get("snow_error"):
    st.warning(f"ServiceNow could not be reached; showing saved data. Details: {st.session_state['snow_error']}")

PAGES[page].render(filtered, df, status)
