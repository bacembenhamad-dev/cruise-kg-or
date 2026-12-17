"""M2-DAG weather per departure slot: the fixed-point routes re-flown, unsafe slots pruned."""

import pytest

from cruise.models.m2_dag import retimed_slots
from cruise.weather.sampling import graph_weather
from tests.constants import ETS_2026

pytestmark = pytest.mark.unit


def test_retimed_slots_reproduce_the_calm_plan(router, calm_gw, cm, settings, calm_plan):
    slots = retimed_slots(
        router, calm_gw, cm, calm_plan, ETS_2026, settings, h_max_m=5.0, w_max_kn=45.0
    )
    for k, route in enumerate(calm_plan.routes, start=1):
        assert slots(k, route.t_dep_h).fuel_coef == pytest.approx(
            calm_plan.problem.legs[k - 1].fuel_coef, rel=1e-12
        )


def test_retimed_slots_on_the_mistral_plan(router, sea_graph, scen, cm, settings, mistral_42_plan):
    gw = graph_weather(sea_graph, scen["mistral_2025_03"], 40.0)
    slots = retimed_slots(
        router, gw, cm, mistral_42_plan, ETS_2026, settings, h_max_m=4.2, w_max_kn=45.0
    )
    for k, route in enumerate(mistral_42_plan.routes, start=1):
        econ = slots(k, route.t_dep_h)
        if not route.within_limits:
            assert econ is None
        else:
            assert econ.fuel_coef == pytest.approx(
                mistral_42_plan.problem.legs[k - 1].fuel_coef, rel=1e-12
            )
    tight = retimed_slots(
        router, gw, cm, mistral_42_plan, ETS_2026, settings, h_max_m=0.01, w_max_kn=45.0
    )
    assert tight(2, mistral_42_plan.routes[1].t_dep_h) is None
