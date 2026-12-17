"""Cached access to the seed files and the knowledge graph for the dashboard.

Pages call these through the module (`data.kg_problem()`), and these call `queries.*` and
`kg_driver.get_driver` through theirs, so tests can patch module attributes.
"""

import dataclasses

import pandas as pd
import streamlit as st
from neo4j import Driver
from neo4j.exceptions import DriverError
from shapely.geometry import LineString
from shapely.geometry.base import BaseGeometry

import cruise.kg.driver as kg_driver
from cruise.app.texts import KG_DOWN, KG_EMPTY, KG_HINT
from cruise.config import load_config
from cruise.data.fleet import Ship, load_ship
from cruise.data.seed_files import Param, load_parameters, load_sources
from cruise.data.zones import load_land
from cruise.kg import queries
from cruise.kg.runs import list_runs, load_run
from cruise.models.m2 import M2Context, m2_context, plan_with
from cruise.models.recover import RecoveryRun, recover_run
from cruise.models.runs import RunRecord
from cruise.models.schedule import CruisePlan
from cruise.viz.maps import published_legs


@st.cache_resource
def driver() -> Driver:
    """One Neo4j driver shared by every session (not cached when the connection fails)."""
    return kg_driver.get_driver()


def kg_problem() -> str | None:
    """None when the graph is reachable and seeded, else the French message to show (D9)."""
    try:
        drv = driver()
    except RuntimeError as exc:
        return f"{exc}{KG_HINT}"
    try:
        drv.verify_connectivity()
        seeded = queries.is_seeded(drv, load_config()["ship"]["imo"])
    except DriverError as exc:
        driver.clear()
        return KG_DOWN.format(type(exc).__name__)
    return None if seeded else KG_EMPTY


@st.cache_data
def params() -> dict[str, Param]:
    """Seed model parameters by name."""
    return load_parameters()


@st.cache_data
def sources() -> pd.DataFrame:
    """Seed source registry (id, title, publisher, url, retrieved, licence)."""
    return load_sources()


@st.cache_data
def ship() -> Ship:
    """Seed reference ship."""
    return load_ship()


@st.cache_data(ttl=60)
def compatible_ports() -> pd.DataFrame:
    """Q1 for the configured ship and under-keel clearance."""
    cfg = load_config()
    return queries.compatible_ports(driver(), cfg["ship"]["imo"], cfg["ukc"]["min_m"])


@st.cache_resource
def context(scenario: str, egcs: str) -> M2Context:
    """The M2 inputs (weather, router, cost model, KG rules) of a scenario and EGCS mode."""
    return m2_context([scenario, "--egcs", egcs], "cruise-app", "")


@st.cache_resource
def plan(scenario: str, egcs: str, h_max_m: float) -> CruisePlan:
    """The M1 <-> M2 fixed point at the Hs limit (raises NoRoute / ScheduleInfeasible)."""
    return plan_with(context(scenario, egcs), h_max_m)


@st.cache_resource
def published_lines(scenario: str, egcs: str) -> list[LineString]:
    """The published legs as (lon, lat) lines."""
    c = context(scenario, egcs)
    return published_legs(c.router.graph, c.calls, c.zones)


@st.cache_resource
def land() -> BaseGeometry:
    """Land mask simplified for display only (D8)."""
    return load_land().simplify(0.01, preserve_topology=True)


@st.cache_data(ttl=30)
def runs() -> pd.DataFrame:
    """The saved runs (run id, kind, scenario, totals, params hash)."""
    return list_runs(driver())


@st.cache_data(ttl=60)
def run(run_id: str) -> RunRecord:
    """One saved run read back from the graph."""
    return load_run(driver(), run_id)


@st.cache_data(ttl=60)
def provenance(label: str, value: str) -> list[dict]:
    """Q7 sources of the node `label` whose key is `value` ([] for a non-numeric Ship IMO)."""
    value = value.strip()
    if label == "Ship":
        if not value.isdigit():
            return []
        return queries.provenance(driver(), label, queries.PROVENANCE_KEYS[label], int(value))
    return queries.provenance(driver(), label, queries.PROVENANCE_KEYS[label], value)


@st.cache_data(ttl=60)
def zones_crossed(scenario: str) -> pd.DataFrame:
    """Q3 on the published route: zones each leg crosses, with the scenario's weather alert."""
    return queries.zones_crossed(driver(), load_config()["itinerary"]["id"], scenario)


@st.cache_resource
def recovery(
    scenario: str, egcs: str, h_max_m: float, closed: tuple[str, ...], situations: tuple[str, ...]
) -> RecoveryRun:
    """M3 on the plan of the choice at the Hs limit (may raise SnapshotError)."""
    c = dataclasses.replace(context(scenario, egcs), h_max_m=h_max_m)
    return recover_run(c, driver(), closed=closed, situations=situations)
