"""Sidebar widgets, the user's shared choice and small display helpers."""

from typing import NamedTuple

import streamlit as st

from cruise.app import data
from cruise.app.badges import STATUS_COLORS, STATUS_LABELS
from cruise.app.texts import (
    EGCS_LABELS,
    INFEASIBLE,
    NO_ROUTE,
    SCENARIO_LABELS,
    SIDEBAR_NOTE,
    fr_num,
)
from cruise.config import load_config
from cruise.data.seed_files import load_parameters
from cruise.models.dijkstra import NoRoute
from cruise.models.m2_lp import ScheduleInfeasible
from cruise.models.schedule import CruisePlan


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


def delta_text(x: float, decimals: int) -> str | None:
    """French signed delta, or None when it rounds to zero at the displayed precision."""
    return None if round(x, decimals) == 0 else fr_num(x, decimals)


def kpi(
    label: str,
    value: str,
    status: str,
    delta: str | None = None,
    delta_color: str = "normal",
) -> None:
    """A metric with its status badge; `delta_color` "inverse" when lower is better."""
    st.metric(label, value, delta, delta_color=delta_color)
    st.badge(STATUS_LABELS[status], color=STATUS_COLORS[status])


def plan_or_error(choice: Choice) -> CruisePlan | None:
    """The live plan of the choice, or None after showing why M1 or M2 found nothing."""
    try:
        return data.plan(choice.scenario, choice.egcs, choice.h_max_m)
    except NoRoute as exc:
        st.error(NO_ROUTE.format(exc))
    except ScheduleInfeasible as exc:
        st.error(INFEASIBLE.format(exc))
    return None


def stop_on_kg_problem() -> None:
    """Show the knowledge-graph problem, if any, and stop the page there."""
    problem = data.kg_problem()
    if problem:
        st.error(problem)
        st.stop()
