"""M2-DAG weather per departure slot: the fixed-point routes re-flown, unsafe slots pruned."""

from types import SimpleNamespace

import numpy as np
import pytest

from cruise.models.m2_dag import retimed_slots, unsafe_legs
from cruise.weather.sampling import graph_weather
from cruise.weather.snapshot import SnapshotError
from tests.constants import ETS_2026
from tests.synthetic import with_storm

pytestmark = pytest.mark.unit


def test_retimed_slots_reproduce_the_calm_plan(router, calm_gw, cm, settings, calm_plan):
    slots = retimed_slots(
        router, calm_gw, cm, calm_plan, ETS_2026, settings, h_max_m=5.0, w_max_kn=45.0
    )
    for k, route in enumerate(calm_plan.routes, start=1):
        assert slots(k, route.t_dep_h, route.nm / route.v_kn).fuel_coef == pytest.approx(
            calm_plan.problem.legs[k - 1].fuel_coef, rel=1e-12
        )


def test_retimed_slots_on_the_mistral_plan(router, sea_graph, scen, cm, settings, mistral_42_plan):
    gw = graph_weather(sea_graph, scen["mistral_2025_03"], 40.0)
    slots = retimed_slots(
        router, gw, cm, mistral_42_plan, ETS_2026, settings, h_max_m=4.2, w_max_kn=45.0
    )
    for k, route in enumerate(mistral_42_plan.routes, start=1):
        econ = slots(k, route.t_dep_h, route.nm / route.v_kn)
        if not route.within_limits:
            assert econ is None
        else:
            assert econ.fuel_coef == pytest.approx(
                mistral_42_plan.problem.legs[k - 1].fuel_coef, rel=1e-12
            )
    tight = retimed_slots(
        router, gw, cm, mistral_42_plan, ETS_2026, settings, h_max_m=0.01, w_max_kn=45.0
    )
    r2 = mistral_42_plan.routes[1]
    assert tight(2, r2.t_dep_h, r2.nm / r2.v_kn) is None


def test_weather_is_re_read_per_departure_slot(
    router, sea_graph, scen, cm, settings, mistral_42_plan
):
    gw = graph_weather(sea_graph, scen["mistral_2025_03"], 40.0)
    slots = retimed_slots(
        router, gw, cm, mistral_42_plan, ETS_2026, settings, h_max_m=100.0, w_max_kn=1000.0
    )
    moved = []
    for k, route in enumerate(mistral_42_plan.routes, start=1):
        base = slots(k, route.t_dep_h, route.nm / route.v_kn).fuel_coef
        for shift in (-2.0, -1.0, 1.0, 2.0):
            try:
                other = slots(k, route.t_dep_h + shift, route.nm / route.v_kn)
            except SnapshotError:
                continue
            if other is not None and other.fuel_coef != pytest.approx(base, rel=1e-9):
                moved.append((k, shift))
    assert moved


def _real_speed_schedule(plan, factor):
    dep = np.array([r.t_dep_h for r in plan.routes])
    arr = dep + np.array([r.nm / (r.v_kn * factor) for r in plan.routes])
    return SimpleNamespace(dep_h=dep, arr_h=arr)


def test_unsafe_legs_flags_a_schedule_that_breaks_the_limits_at_its_real_speeds(
    router, sea_graph, scen, cm, mistral_42_plan
):
    gw = graph_weather(sea_graph, scen["mistral_2025_03"], 40.0)
    dag = _real_speed_schedule(mistral_42_plan, 1.1)
    kw = {"ets": ETS_2026}
    assert (
        unsafe_legs(mistral_42_plan, router, gw, cm, dag, h_max_m=100.0, w_max_kn=1000.0, **kw)
        == []
    )
    bad = unsafe_legs(mistral_42_plan, router, gw, cm, dag, h_max_m=0.01, w_max_kn=1000.0, **kw)
    assert bad and bad == sorted(bad) and all(1 <= k <= len(mistral_42_plan.routes) for k in bad)
    bad_wind = unsafe_legs(mistral_42_plan, router, gw, cm, dag, h_max_m=100.0, w_max_kn=0.01, **kw)
    assert bad_wind


def test_retimed_slots_judge_each_arc_at_its_own_speed(
    router, sea_graph, scen, cm, settings, calm_plan
):
    r = calm_plan.routes[0]
    mid = len(r.path) // 2
    node, t_mid = r.path[mid], r.node_hours[mid]
    sail = r.nm / r.v_kn
    # 7 m waves around the leg's middle node, only from just after the fixed-point passage.
    hours = np.arange(np.ceil(t_mid) + 1, np.ceil(t_mid) + 40)
    storm = with_storm(scen["calm"], sea_graph.lat[node], sea_graph.lon[node], 15.0, 7.0, hours)
    gw = graph_weather(sea_graph, storm, 40.0)
    slots = retimed_slots(router, gw, cm, calm_plan, ETS_2026, settings, h_max_m=5.0, w_max_kn=45.0)
    assert slots(1, r.t_dep_h, 0.7 * sail) is not None  # passes the node before the storm
    assert slots(1, r.t_dep_h, 1.3 * sail) is None  # passes it inside the storm
