"""Streamlit entry point: `streamlit run src/cruise/app/main.py`."""

import streamlit as st

from cruise.app import ui
from cruise.app.texts import PAGES

st.set_page_config(
    page_title="Aide à la décision — MSC Meraviglia",
    page_icon=":material/sailing:",
    layout="wide",
)
ui.sidebar()
st.navigation(
    [st.Page(p.path, title=p.title, icon=p.icon, default=(i == 0)) for i, p in enumerate(PAGES)]
).run()
