"""M1 <-> M2 fixed point over the real cruise."""

import dataclasses

import pytest

from cruise.config import load_config
from cruise.data.distances import load_distance_matrix
from cruise.data.fleet import load_itinerary, load_ship
from cruise.models.economics import call_economics
from cruise.models.schedule import m2_settings, plan_cruise
from cruise.weather.sampling import graph_weather
from tests.constants import BERTH_2026, ETS_2026


def _plan(router, gw, cm, published_legs, settings):
    stays = call_economics(cm, BERTH_2026, load_itinerary(), settings.p_hotel_mw)
    return plan_cruise(
        router,
        gw,
        cm,
        published_legs,
        load_distance_matrix(),
        ETS_2026,
        stays,
        settings,
        h_max_m=5.0,
        w_max_kn=45.0,
    )


@pytest.mark.unit
def test_calm_plan_converges_in_two_passes_at_most(calm_plan):
    assert calm_plan.converged and calm_plan.passes <= 2 and calm_plan.max_shift_h < 0.25


@pytest.mark.unit
def test_last_pass_routes_sail_the_m2_schedule(calm_plan):
    s = calm_plan.schedule
    for k, r in enumerate(calm_plan.routes):
        assert abs(r.t_dep_h - s.dep_h[k]) < 0.25
        assert abs(r.v_kn - r.nm / s.sail_h[k]) < 0.5


@pytest.mark.unit
def test_published_baseline_sails_the_published_hours(calm_plan):
    assert [r.t_dep_h for r in calm_plan.published_routes] == pytest.approx(
        calm_plan.pub_dep_h.tolist()
    )
    assert calm_plan.published.ashore_h == pytest.approx(49.0)


@pytest.mark.unit
def test_one_pass_reports_convergence_honestly(router, calm_gw, cm, published_legs, params):
    settings = dataclasses.replace(m2_settings(params, load_config(), load_ship()), max_passes=1)
    plan = _plan(router, calm_gw, cm, published_legs, settings)
    assert plan.passes == 1
    assert plan.converged == (plan.max_shift_h < 0.25)


@pytest.mark.unit
def test_replay_plan_flags_are_consistent(router, sea_graph, scen, cm, published_legs, params):
    gw = graph_weather(sea_graph, scen["jul_2025"], 40.0)
    settings = m2_settings(params, load_config(), load_ship())
    plan = _plan(router, gw, cm, published_legs, settings)
    assert plan.passes <= 3
    if plan.converged:
        assert plan.max_shift_h < 0.25
    assert all(r.within_limits for r in plan.routes)
