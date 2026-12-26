"""Streamlit entry point: `streamlit run src/cruise/app/main.py`."""

from pathlib import Path

import streamlit as st

from cruise.app import ui
from cruise.app.texts import PAGES

APP_DIR = Path(__file__).resolve().parent

st.set_page_config(
    page_title="Aide à la décision — MSC Meraviglia",
    page_icon=":material/sailing:",
    layout="wide",
)
ui.sidebar()
# Absolute paths: Streamlit resolves relative ones from the script it was started with.
st.navigation(
    [
        st.Page(APP_DIR / p.path, title=p.title, icon=p.icon, default=(i == 0))
        for i, p in enumerate(PAGES)
    ]
).run()
