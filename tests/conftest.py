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
def router(sea_graph, zones):
    """Leg router over the real sea graph with the KG routing rules of tests/constants.py."""
    from cruise.models.routing import LegRouter, routing_context
    from tests.constants import KG_RULES

    return LegRouter(sea_graph, routing_context(KG_RULES, zones))


@pytest.fixture(scope="session")
def cm(params):
    """Cost model of the default (hybrid) scrubber mode."""
    from cruise.models.arc_cost import cost_model

    return cost_model(params)


@pytest.fixture(scope="session")
def calm_gw(sea_graph, scen):
    """Calm-scenario weather on the sea graph (nearest lattice point within 40 nm)."""
    from cruise.weather.sampling import graph_weather

    return graph_weather(sea_graph, scen["calm"], 40.0)


@pytest.fixture(scope="session")
def legs(sea_graph, zones):
    """The six published legs as (lon, lat) LineStrings, routed around IT_MPA as in the seed."""
    from cruise.data.sea_graph import route_geometry
    from tests.constants import LEGS

    return [route_geometry(sea_graph, a, b, avoid=zones["IT_MPA"])[1] for a, b in LEGS]


@pytest.fixture(scope="session")
def published_legs():
    """The itinerary's legs as LegSpecs (published hours and implied speeds)."""
    from cruise.data.distances import load_distance_matrix
    from cruise.data.fleet import load_itinerary
    from cruise.models.legs import itinerary_legs

    return itinerary_legs(load_itinerary(), load_distance_matrix())


@pytest.fixture(scope="session")
def calm_inputs(router, calm_gw, cm, published_legs):
    """Keyword dict of `schedule_problem` for the real cruise in calm weather."""
    from cruise.data.distances import load_distance_matrix
    from cruise.data.fleet import load_itinerary
    from cruise.models.economics import call_economics, leg_economics
    from cruise.models.legs import published_times
    from cruise.models.routing import route_itinerary
    from tests.constants import BERTH_2026, ETS_2026

    routes = route_itinerary(
        router, calm_gw, cm, published_legs, ETS_2026, h_max_m=5.0, w_max_kn=45.0
    )
    legs = [
        leg_economics(cm, r, leg.seq, ETS_2026[leg.seq], 12.0)
        for r, leg in zip(routes, published_legs, strict=True)
    ]
    stays = call_economics(cm, BERTH_2026, load_itinerary(), 12.0)
    dep, arr = published_times(published_legs, load_distance_matrix())
    return {
        "legs": legs,
        "stays": stays,
        "pub_dep_h": dep,
        "pub_arr_h": arr,
        "eua_eur": cm.eua_eur,
        "window_tol_h": 1.0,
        "v_min_kn": 10.0,
        "v_max_kn": 21.8,
        "tangents": 12,
    }


@pytest.fixture(scope="session")
def calm_problem(calm_inputs):
    """The M2-PL problem of the real cruise in calm weather."""
    from cruise.models.m2_lp import schedule_problem

    return schedule_problem(**calm_inputs)


@pytest.fixture(scope="session")
def calm_plan(router, calm_gw, cm, published_legs, params):
    """The M1 <-> M2 fixed point of the real cruise in calm weather."""
    from cruise.config import load_config
    from cruise.data.distances import load_distance_matrix
    from cruise.data.fleet import load_itinerary, load_ship
    from cruise.models.economics import call_economics
    from cruise.models.schedule import m2_settings, plan_cruise
    from tests.constants import BERTH_2026, ETS_2026

    settings = m2_settings(params, load_config(), load_ship())
    stays = call_economics(cm, BERTH_2026, load_itinerary(), settings.p_hotel_mw)
    return plan_cruise(
        router,
        calm_gw,
        cm,
        published_legs,
        load_distance_matrix(),
        ETS_2026,
        stays,
        settings,
        h_max_m=5.0,
        w_max_kn=45.0,
    )


@pytest.fixture(scope="session")
def settings(params):
    """The M2 settings from the seed parameters, config and ship."""
    from cruise.config import load_config
    from cruise.data.fleet import load_ship
    from cruise.models.schedule import m2_settings

    return m2_settings(params, load_config(), load_ship())


@pytest.fixture(scope="session")
def calm_rec(calm_plan, params, settings):
    """The run record of the calm-weather plan."""
    from cruise.models.m2_lp import value_of_hour
    from cruise.models.runs import params_hash, run_id, run_params, run_record

    p = run_params(
        settings,
        scenario_id="calm",
        egcs="hybrid",
        h_max_m=5.0,
        w_max_kn=45.0,
        eua_eur=calm_plan.problem.eua_eur,
        ashore_min_h=None,
    )
    return run_record(
        kind="optimised",
        run_id=run_id("MSC-MERAVIGLIA-2026-07-20", "optimised", "m2_calm"),
        scenario_id="calm",
        params=p,
        params_hash=params_hash(p, params, "abc"),
        problem=calm_plan.problem,
        schedule=calm_plan.schedule,
        cost=calm_plan.optimised,
        routes=calm_plan.routes,
        duals=value_of_hour(calm_plan.problem, calm_plan.schedule),
        converged=calm_plan.converged,
    )


@pytest.fixture(scope="session")
def mistral_42_plan(router, sea_graph, scen, cm, published_legs, params):
    """The fixed point on the Mistral rejeu at H_max 4.2 m, where leg 1's route changes."""
    from cruise.config import load_config
    from cruise.data.distances import load_distance_matrix
    from cruise.data.fleet import load_itinerary, load_ship
    from cruise.models.economics import call_economics
    from cruise.models.schedule import m2_settings, plan_cruise
    from cruise.weather.sampling import graph_weather
    from tests.constants import BERTH_2026, ETS_2026

    settings = m2_settings(params, load_config(), load_ship())
    stays = call_economics(cm, BERTH_2026, load_itinerary(), settings.p_hotel_mw)
    return plan_cruise(
        router,
        graph_weather(sea_graph, scen["mistral_2025_03"], 40.0),
        cm,
        published_legs,
        load_distance_matrix(),
        ETS_2026,
        stays,
        settings,
        h_max_m=4.2,
        w_max_kn=45.0,
    )


@pytest.fixture(scope="session")
def calm_ctx():
    """The M2 context of the calm scenario, built over the fake knowledge graph."""
    from cruise.models.m2 import m2_context
    from tests.kg_fakes import fake_kg

    with pytest.MonkeyPatch.context() as mp:
        fake_kg(mp)
        ctx = m2_context(["calm"], "t", "t")
    return ctx
