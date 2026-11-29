from dataclasses import replace

import pandas as pd
import pytest

from cruise.data.distances import load_distance_matrix
from cruise.data.fleet import PortCall, load_itinerary
from cruise.data.seed_files import SeedError
from cruise.models.legs import ets_by_leg, itinerary_legs
from cruise.models.routing import route_itinerary, route_leg
from cruise.weather.sampling import graph_weather
from tests.constants import ETS_2026, LEGS


@pytest.mark.unit
def test_itinerary_legs_use_published_times_and_distances():
    legs = itinerary_legs(load_itinerary(), load_distance_matrix())
    assert [(leg.a, leg.b) for leg in legs] == LEGS
    assert [leg.seq for leg in legs] == [1, 2, 3, 4, 5, 6]
    assert [leg.t_dep_h for leg in legs] == [0.0, 23.0, 72.0, 95.0, 117.5, 144.0]
    assert [leg.v_kn for leg in legs] == pytest.approx(
        [189 / 13, 487 / 39, 188 / 14, 170 / 12.5, 267 / 16.5, 14.0472], abs=1e-3
    )
    assert [leg.speed_assumed for leg in legs] == [False] * 5 + [True]
    assert legs[-1].arr_h is None


@pytest.mark.unit
def test_leg_without_published_distance_raises():
    dm = load_distance_matrix()
    kind = dm.kind.copy()
    i, j = dm.ids.index("LIV"), dm.ids.index("MRS")
    kind[i, j] = kind[j, i] = "gc"
    with pytest.raises(SeedError, match="LIV"):
        itinerary_legs(load_itinerary(), replace(dm, kind=kind))


@pytest.mark.unit
def test_leg_without_departure_raises():
    calls = load_itinerary()
    calls[2] = PortCall(calls[2].seq, calls[2].port_id, calls[2].arr_h, None)
    with pytest.raises(SeedError, match="LGO"):
        itinerary_legs(calls, load_distance_matrix())


@pytest.mark.unit
def test_no_published_arrival_raises():
    calls = [PortCall(c.seq, c.port_id, None, c.dep_h) for c in load_itinerary()]
    with pytest.raises(SeedError, match="arrival"):
        itinerary_legs(calls, load_distance_matrix())


@pytest.mark.unit
def test_missing_ets_factor_names_the_leg(router, calm_gw, cm):
    legs = itinerary_legs(load_itinerary(), load_distance_matrix())
    ets = {k: v for k, v in ETS_2026.items() if k != 6}
    with pytest.raises(ValueError, match="leg 6"):
        route_itinerary(router, calm_gw, cm, legs, ets, h_max_m=5.0, w_max_kn=45.0)


@pytest.mark.unit
def test_route_itinerary_passes_per_leg_inputs(router, calm_gw, cm):
    legs = itinerary_legs(load_itinerary(), load_distance_matrix())
    routes = route_itinerary(router, calm_gw, cm, legs, ETS_2026, h_max_m=5.0, w_max_kn=45.0)
    assert [r.t_dep_h for r in routes] == [leg.t_dep_h for leg in legs]
    assert [r.v_kn for r in routes] == [leg.v_kn for leg in legs]
    leg = legs[1]
    full = route_leg(
        router,
        calm_gw,
        cm,
        leg.a,
        leg.b,
        t_dep_h=leg.t_dep_h,
        v_kn=leg.v_kn,
        ets_factor=1.0,
        h_max_m=5.0,
        w_max_kn=45.0,
    )
    half = routes[1]
    assert full.path == half.path
    assert full.cost_eur > half.cost_eur
    gap = cm.cf_fuel * cm.eua_eur * 0.5 * half.fuel_t
    assert full.cost_eur - half.cost_eur == pytest.approx(gap)


@pytest.mark.unit
@pytest.mark.parametrize("sid", ["jul_2025", "mistral_2025_03"])
def test_replay_routes_have_weather_and_converged_ones_respect_the_limits(
    sid, router, cm, scen, sea_graph
):
    legs = itinerary_legs(load_itinerary(), load_distance_matrix())
    gw = graph_weather(sea_graph, scen[sid], 40.0)
    routes = route_itinerary(router, gw, cm, legs, ETS_2026, h_max_m=5.0, w_max_kn=45.0)
    assert len(routes) == 6
    for r in routes:
        assert r.nm_unknown == 0
        assert r.converged
        assert r.max_hs_m <= 5.0 and r.max_wind_kn <= 45.0


def _q2(rows):
    return pd.DataFrame(rows, columns=["seq", "dep", "arr", "ets_factor"])


def _rows():
    return [(k, a, b, ETS_2026[k]) for k, (a, b) in enumerate(LEGS, start=1)]


@pytest.mark.unit
def test_ets_by_leg_maps_q2_rows_to_legs(published_legs):
    assert ets_by_leg(_q2(_rows()), published_legs) == ETS_2026


@pytest.mark.unit
def test_ets_by_leg_rejects_a_row_on_other_ports(published_legs):
    rows = _rows()
    rows[1] = (2, "LGO", "BCN", 0.5)
    with pytest.raises(SeedError, match="leg 2"):
        ets_by_leg(_q2(rows), published_legs)


@pytest.mark.unit
def test_ets_by_leg_rejects_a_missing_leg(published_legs):
    with pytest.raises(SeedError, match="leg 6"):
        ets_by_leg(_q2(_rows()[:5]), published_legs)


@pytest.mark.unit
def test_ets_by_leg_rejects_an_extra_leg(published_legs):
    with pytest.raises(SeedError, match="leg 7"):
        ets_by_leg(_q2([*_rows(), (7, "BCN", "MRS", 1.0)]), published_legs)
