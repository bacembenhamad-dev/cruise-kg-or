"""Cached access to the seed files and the knowledge graph for the dashboard.

Pages call these through the module (`data.kg_problem()`), and these call `queries.*` and
`kg_driver.get_driver` through theirs, so tests can patch module attributes.
"""

import pandas as pd
import streamlit as st
from neo4j import Driver
from neo4j.exceptions import ServiceUnavailable

import cruise.kg.driver as kg_driver
from cruise.app.texts import KG_EMPTY, KG_HINT
from cruise.config import load_config
from cruise.data.fleet import Ship, load_ship
from cruise.data.seed_files import Param, load_parameters, load_sources
from cruise.kg import queries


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
        seeded = queries.is_seeded(drv, load_config()["ship"]["imo"])
    except ServiceUnavailable as exc:
        driver.clear()
        return f"Neo4j injoignable ({type(exc).__name__}){KG_HINT}"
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


@st.cache_data(ttl=60)
def provenance(label: str, value: str) -> list[dict]:
    """Q7 sources of the node `label` whose key is `value` ([] for a non-numeric Ship IMO)."""
    value = value.strip()
    if label == "Ship":
        if not value.isdigit():
            return []
        return queries.provenance(driver(), label, queries.PROVENANCE_KEYS[label], int(value))
    return queries.provenance(driver(), label, queries.PROVENANCE_KEYS[label], value)
