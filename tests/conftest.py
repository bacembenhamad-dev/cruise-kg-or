"""Shared pytest fixtures. Tests run from the repo root (/app in the dev container)."""

from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def seed_dir() -> Path:
    """The committed reference data folder."""
    return Path("seed")


@pytest.fixture(scope="session")
def land():
    """Western-Mediterranean land mask (seed/geo/land_wmed.geojson)."""
    from cruise.data.zones import load_land

    return load_land()


@pytest.fixture(scope="session")
def zones(land):
    """Regulatory zones keyed by id."""
    from cruise.data.zones import regulatory_zones
    from tests.constants import BBOX

    return regulatory_zones(Path("seed"), land, BBOX)


@pytest.fixture(scope="session")
def wzones(land):
    """Weather zones keyed by id."""
    from cruise.data.zones import weather_zones

    return weather_zones(Path("seed"), land)


@pytest.fixture(scope="session")
def sea_graph():
    """The real sea grid graph (cached build of seed land + ports)."""
    from cruise.data.sea_graph import load_sea_graph

    return load_sea_graph()


@pytest.fixture(scope="session")
def scen():
    """The three frozen weather scenarios."""
    from cruise.weather.snapshot import load_scenarios

    return load_scenarios()


@pytest.fixture(scope="session")
def lion_points(scen, wzones):
    """Indices of the lattice points inside the LION weather zone."""
    import shapely

    s = scen["mistral_2025_03"]
    return np.flatnonzero(shapely.contains_xy(wzones["LION"].geometry, s.lon, s.lat))


@pytest.fixture(scope="session")
def params():
    """Model parameters from seed/parameters.csv."""
    from cruise.data.seed_files import load_parameters

    return load_parameters()


@pytest.fixture(scope="session")
def legs(sea_graph, zones):
    """The six published legs as (lon, lat) LineStrings, routed around IT_MPA as in the seed."""
    from cruise.data.sea_graph import route_geometry
    from tests.constants import LEGS

    return [route_geometry(sea_graph, a, b, avoid=zones["IT_MPA"])[1] for a, b in LEGS]
