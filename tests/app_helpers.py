"""Shared helpers for the dashboard tests: page runner and Streamlit cache reset.

AppTest runs scripts in-process, so `st.cache_data` / `st.cache_resource` entries would leak
from one test to the next. Import `fresh_caches` into a test module to clear them per test.
"""

from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "src/cruise/app"


def run_page(name: str) -> AppTest:
    """Run one page script of `app/views/` on its own and return the finished AppTest."""
    return AppTest.from_file(str(APP / "views" / f"{name}.py"), default_timeout=60).run()


@pytest.fixture(autouse=True)
def fresh_caches():
    """Clear every Streamlit data and resource cache before the test."""
    st.cache_data.clear()
    st.cache_resource.clear()
