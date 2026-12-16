import dataclasses
from dataclasses import replace

import numpy as np
import pytest

from cruise.data.distances import load_distance_matrix
from cruise.data.sea_graph import route_geometry
from cruise.models.arc_cost import cost_model, fuel_t
from cruise.models.dijkstra import NoRoute
from cruise.models.routing import LegRouter, RoutingContext, retime_route, route_leg
from cruise.weather.sampling import graph_weather
from cruise.weather.snapshot import SnapshotError
from tests.constants import LEGS
from tests.synthetic import line_graph, snapshot, with_storm

KW = dict(t_dep_h=0.0, v_kn=14.54, ets_factor=1.0, h_max_m=5.0, w_max_kn=45.0)


@pytest.fixture(scope="module")
def calm(router, calm_gw, cm):
    return route_leg(router, calm_gw, cm, "MRS", "BCN", **KW)


@pytest.fixture(scope="module")
def i_mid(calm):
    return int(np.searchsorted(calm.node_hours * calm.v_kn, calm.nm / 2))


@pytest.fixture(scope="module")
def mid(calm, i_mid):
    return calm.path[i_mid]


@pytest.fixture(scope="module")
def h_mid(calm, i_mid):
    return calm.node_hours[i_mid]


@pytest.mark.unit
def test_calm_routes_are_the_shortest_sea_routes(router, calm_gw, cm, sea_graph, zones):  # E0
    dm = load_distance_matrix()
    for a, b in LEGS:
        r = route_leg(router, calm_gw, cm, a, b, **KW)
        shortest = route_geometry(sea_graph, a, b, avoid=zones["IT_MPA"])[0]
        assert r.nm == pytest.approx(shortest, rel=1e-9)
        assert 0.92 <= r.nm / dm.nm[dm.ids.index(a), dm.ids.index(b)] <= 1.08
        got = (r.passes, r.converged, r.within_limits, r.max_hs_m, r.exposure_h, r.nm_unknown)
        assert got == (1, True, True, 0.0, 0.0, 0.0)


@pytest.mark.unit
def test_calm_route_totals_follow_the_formula(calm, cm):
    fuel = cm.sfoc_t_per_mwh * cm.k_prop * calm.nm * 14.54 ** (cm.n_exp - 1)
    assert calm.fuel_t == pytest.approx(fuel) and calm.co2_t == pytest.approx(cm.cf_fuel * fuel)
    assert calm.cost_eur == pytest.approx((cm.fuel_eur_per_t + cm.cf_fuel * cm.eua_eur) * fuel)
    assert calm.node_hours[0] == 0 and calm.eta_h == pytest.approx(calm.nm / 14.54)


@pytest.mark.unit
def test_storm_cell_forces_a_detour(router, cm, scen, sea_graph, calm, mid):  # E3, synthetic
    storm = with_storm(scen["calm"], sea_graph.lat[mid], sea_graph.lon[mid], radius_nm=30.0)
    d = route_leg(router, graph_weather(sea_graph, storm, 40.0), cm, "MRS", "BCN", **KW)
    assert d.nm > calm.nm and d.max_hs_m <= 5.0 and d.converged


@pytest.mark.unit
def test_weather_is_read_at_passage_time(router, cm, scen, sea_graph, calm, mid, h_mid):
    lat, lon = sea_graph.lat[mid], sea_graph.lon[mid]
    during = with_storm(scen["calm"], lat, lon, 30.0, hours=range(int(h_mid) - 3, int(h_mid) + 4))
    gone = with_storm(scen["calm"], lat, lon, 30.0, hours=range(0, 2))  # ship ~94 nm away then
    hit = route_leg(router, graph_weather(sea_graph, during, 40.0), cm, "MRS", "BCN", **KW)
    missed = route_leg(router, graph_weather(sea_graph, gone, 40.0), cm, "MRS", "BCN", **KW)
    assert hit.nm > calm.nm
    assert missed.nm == pytest.approx(calm.nm)


@pytest.mark.unit
def test_storm_everywhere_raises_no_route(router, cm, scen, sea_graph):
    wall = with_storm(scen["calm"], 40.0, 8.0, radius_nm=1e5)
    with pytest.raises(
        NoRoute,
        match=r"^aucune route MRS → BCN dans le scénario calm avec "
        r"Hs ≤ 5\.0 m et vent ≤ 45\.0 kn \(passe M1 1\)$",
    ):
        route_leg(router, graph_weather(sea_graph, wall, 40.0), cm, "MRS", "BCN", **KW)


@pytest.mark.unit
def test_missing_weather_is_kept_and_reported(router, cm, scen, sea_graph, calm):
    s = scen["calm"]
    blank = replace(s, fields={k: np.full_like(v, np.nan) for k, v in s.fields.items()})
    r = route_leg(router, graph_weather(sea_graph, blank, 40.0), cm, "MRS", "BCN", **KW)
    assert r.nm == pytest.approx(calm.nm) and r.nm_unknown == pytest.approx(r.nm)
    assert np.isnan(r.max_hs_m) and np.isnan(r.max_wind_kn) and r.exposure_h == 0
    assert not r.within_limits  # missing weather never reads as safe


@pytest.mark.unit
def test_route_past_the_weather_window_raises(router, calm_gw, cm):  # calm ends at hour 191
    with pytest.raises(SnapshotError):
        route_leg(router, calm_gw, cm, "MRS", "BCN", **{**KW, "t_dep_h": 185.0})


@pytest.mark.unit
def test_arcs_pruned_at_clipped_hours_raise_snapshot_error(router, cm, scen, sea_graph):
    """Pass 1 reads the arcs near BCN at great-circle hours past 191, clipped to the storm."""
    i = sea_graph.index["BCN"]
    late = with_storm(scen["calm"], sea_graph.lat[i], sea_graph.lon[i], 40.0, hours=range(191, 192))
    gw = graph_weather(sea_graph, late, 40.0)
    with pytest.raises(SnapshotError, match=r"MRS -> BCN.*pass 1.*hour 19\d\.\d\d .*calm"):
        route_leg(router, gw, cm, "MRS", "BCN", **{**KW, "t_dep_h": 183.0})


@pytest.mark.unit
@pytest.mark.parametrize(
    "change",
    [
        {"v_kn": 0.0},
        {"v_kn": np.nan},
        {"t_dep_h": np.nan},
        {"max_passes": 0},
        {"b": "MRS"},
        {"h_max_m": np.nan},
        {"h_max_m": 0.0},
        {"w_max_kn": np.inf},
        {"w_max_kn": -1.0},
    ],
)
def test_bad_inputs_raise(router, calm_gw, cm, change):
    args = {"a": "MRS", "b": "BCN", **KW, **change}
    with pytest.raises(ValueError) as exc:
        route_leg(router, calm_gw, cm, args.pop("a"), args.pop("b"), **args)
    assert type(exc.value) is ValueError  # an input error, not NoRoute (a ValueError subclass)


@pytest.mark.unit
def test_open_loop_scrubber_pays_mgo_inside_the_french_3_nm(router, calm_gw, cm, params, calm):
    ol = route_leg(router, calm_gw, cost_model(params, "open_loop"), "MRS", "BCN", **KW)
    assert ol.cost_eur > calm.cost_eur


def _zigzag():
    """n0..n3 zig-zag (path ~40 nm per arc, great circle much shorter); wind = hour index."""
    g = line_graph([42.0, 42.6, 42.0, 42.6], [3.0, 3.4, 3.8, 4.2])
    wind = np.repeat(np.arange(24.0)[:, None], 4, axis=1)
    snap = snapshot(g.lat, g.lon, hs=np.zeros((24, 4)), wind=wind)
    return LegRouter(g, RoutingContext()), graph_weather(g, snap, 40.0)


@pytest.mark.unit
def test_fixed_point_takes_a_second_pass_and_a_cut_short_one_is_flagged(cm):
    router, gw = _zigzag()
    kw = {**KW, "v_kn": 10.0}  # n2: estimated 3.6 h (great circle), realised 8.0 h
    two = route_leg(router, gw, cm, "n0", "n3", **kw)
    one = route_leg(router, gw, cm, "n0", "n3", **kw, max_passes=1)
    assert (two.passes, two.converged, one.passes, one.converged) == (2, True, 1, False)
    assert one.max_wind_kn == two.max_wind_kn == 8.0  # read at the realised hour, not at 4
    assert one.node_hours == pytest.approx(two.node_hours)


@pytest.mark.unit
def test_a_cut_short_route_over_the_limits_is_flagged(cm):
    router, gw = _zigzag()
    kw = {**KW, "v_kn": 10.0, "w_max_kn": 6.0}  # n2 -> n3: wind 4 at hour 4 (est.), 8 at hour 8
    r = route_leg(router, gw, cm, "n0", "n3", **kw, max_passes=1)
    assert (r.converged, r.within_limits, r.max_wind_kn) == (False, False, 8.0)


@pytest.mark.unit
def test_snapshot_error_names_the_route_hour(cm):
    router, gw = _zigzag()
    with pytest.raises(SnapshotError, match=r"n0 -> n3 .*hour 24\.0\d"):
        route_leg(router, gw, cm, "n0", "n3", **{**KW, "v_kn": 10.0, "t_dep_h": 20.0})


@pytest.mark.unit
def test_route_arcs_add_up_to_the_route(router, calm_gw, cm):
    r = route_leg(router, calm_gw, cm, "MRS", "BCN", **KW)
    assert len(r.arc_nm) == len(r.arc_hs) == len(r.arc_compliant) == len(r.path) - 1
    assert r.arc_nm.sum() == pytest.approx(r.nm)
    assert fuel_t(cm, r.arc_nm, r.v_kn, r.arc_hs).sum() == pytest.approx(r.fuel_t)
    assert r.arc_compliant.any()  # the Marseille access crosses FR_3NM
    assert r.comfort_eur == 0.0


@pytest.mark.unit
def test_comfort_is_split_out_of_the_cost(router, cm, scen, sea_graph):
    cm2 = dataclasses.replace(cm, lambda_comf_eur_per_h=1000.0)
    rough = with_storm(scen["calm"], 40.0, 8.0, radius_nm=1e5, hs=4.0)  # all sea, under h_max
    r = route_leg(router, graph_weather(sea_graph, rough, 40.0), cm2, "MRS", "BCN", **KW)
    assert r.exposure_h > 0
    assert r.comfort_eur == pytest.approx(1000.0 * r.exposure_h)
    fuel_part = r.fuel_t * (cm2.fuel_eur_per_t + cm2.cf_fuel * cm2.eua_eur * KW["ets_factor"])
    assert r.cost_eur - r.comfort_eur == pytest.approx(fuel_part)


@pytest.mark.unit
def test_retime_at_its_own_hours_is_the_same_route(router, calm_gw, cm, calm):
    r = retime_route(router, calm_gw, cm, calm, **KW)
    assert r.path == calm.path and np.allclose(r.node_hours, calm.node_hours, rtol=1e-12)
    for f in ("nm", "eta_h", "fuel_t", "cost_eur", "max_hs_m", "exposure_h"):
        assert getattr(r, f) == pytest.approx(getattr(calm, f), rel=1e-12)


@pytest.mark.unit
def test_retime_reads_the_weather_at_the_new_hours(router, cm, scen, sea_graph, calm, mid, h_mid):
    lat, lon = sea_graph.lat[mid], sea_graph.lon[mid]
    during = with_storm(scen["calm"], lat, lon, 30.0, hours=range(int(h_mid) - 3, int(h_mid) + 4))
    gw = graph_weather(sea_graph, during, 40.0)
    hit = retime_route(router, gw, cm, calm, **KW)
    late = retime_route(router, gw, cm, calm, **{**KW, "t_dep_h": 12.0})
    assert hit.max_hs_m == 7.0 and not hit.within_limits
    assert late.max_hs_m == 0.0 and late.within_limits and late.node_hours[0] == 12.0


@pytest.mark.unit
def test_retime_rejects_a_zero_speed(router, calm_gw, cm, calm):
    with pytest.raises(ValueError, match="v_kn"):
        retime_route(router, calm_gw, cm, calm, **{**KW, "v_kn": 0.0})
