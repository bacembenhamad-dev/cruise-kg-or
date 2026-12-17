"""Sidebar widgets and the user's shared choice."""

from typing import NamedTuple

import streamlit as st

from cruise.app.texts import EGCS_LABELS, SCENARIO_LABELS, SIDEBAR_NOTE
from cruise.config import load_config
from cruise.data.seed_files import load_parameters


class Choice(NamedTuple):
    """Scenario, wave-height ceiling (m) and EGCS mode picked in the sidebar."""

    scenario: str
    h_max_m: float
    egcs: str


DEFAULT_CHOICE = Choice(
    "calm", load_parameters()["h_safe_m"].value, load_config()["routing"]["egcs_mode"]
)


def sidebar() -> Choice:
    """Draw the shared sidebar widgets and return the current choice."""
    with st.sidebar:
        scenario = st.selectbox(
            "Scénario météo",
            list(SCENARIO_LABELS),
            index=list(SCENARIO_LABELS).index(DEFAULT_CHOICE.scenario),
            format_func=SCENARIO_LABELS.get,
            key="scenario",
        )
        h_max_m = st.number_input(
            "Hs maximale admise (m)",
            min_value=1.0,
            max_value=8.0,
            value=DEFAULT_CHOICE.h_max_m,
            step=0.1,
            key="h_max_m",
        )
        egcs = st.selectbox(
            "Mode du laveur de fumées (EGCS)",
            list(EGCS_LABELS),
            index=list(EGCS_LABELS).index(DEFAULT_CHOICE.egcs),
            format_func=EGCS_LABELS.get,
            key="egcs",
        )
        st.caption(SIDEBAR_NOTE)
    return Choice(scenario, h_max_m, egcs)


def choice() -> Choice:
    """Read the shared choice from session state, falling back to the defaults."""
    s = st.session_state
    return Choice(
        s.get("scenario", DEFAULT_CHOICE.scenario),
        s.get("h_max_m", DEFAULT_CHOICE.h_max_m),
        s.get("egcs", DEFAULT_CHOICE.egcs),
    )
