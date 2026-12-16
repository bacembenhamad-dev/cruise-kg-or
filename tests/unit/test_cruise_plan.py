"""M1 <-> M2 fixed point over the real cruise."""

import dataclasses

import pytest

from cruise.config import load_config
from cruise.data.distances import load_distance_matrix
from cruise.data.fleet import load_itinerary, load_ship
from cruise.models.dijkstra import NoRoute
from cruise.models.economics import call_economics
from cruise.models.m2_lp import ScheduleInfeasible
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


def _sails_the_m2_hours(plan, tol_h):
    """Every last-pass route leaves at M2's departure and arrives at M2's arrival within tol_h."""
    s = plan.schedule
    return all(
        abs(r.t_dep_h - s.dep_h[k]) < tol_h and abs(r.eta_h - s.arr_h[k]) < tol_h
        for k, r in enumerate(plan.routes)
    )


@pytest.mark.unit
def test_calm_plan_converges_in_two_passes_at_most(calm_plan):
    assert calm_plan.converged and calm_plan.passes <= 2 and calm_plan.max_shift_h < 0.25


@pytest.mark.unit
def test_last_pass_routes_sail_the_m2_schedule(calm_plan):
    s = calm_plan.schedule
    assert calm_plan.converged
    for k, r in enumerate(calm_plan.routes):
        assert abs(r.t_dep_h - s.dep_h[k]) < 0.25
        assert abs(r.eta_h - s.arr_h[k]) < 0.25
        assert abs(r.v_kn - r.nm / s.sail_h[k]) < 0.5


@pytest.mark.unit
def test_converged_detour_plan_sails_the_m2_hours(mistral_42_plan, params):
    """R8: Mistral rejeu at 4.2 m, where leg 1's route changes between passes. 'Converged'
    must mean M1 sailed M2's hours, ETA included, not only that M2's hours stopped moving."""
    plan = mistral_42_plan
    settings = m2_settings(params, load_config(), load_ship())
    eta_gap = max(abs(r.eta_h - plan.schedule.arr_h[k]) for k, r in enumerate(plan.routes))
    assert plan.max_shift_h >= eta_gap
    if plan.converged:
        assert _sails_the_m2_hours(plan, settings.tol_h)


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


@pytest.mark.unit
def test_no_route_names_the_fixed_point_pass(router, sea_graph, scen, cm, published_legs, params):
    """P4: on the Mistral rejeu at 3.5 m, M1 finds no route for leg 1 in pass 1."""
    gw = graph_weather(sea_graph, scen["mistral_2025_03"], 40.0)
    settings = m2_settings(params, load_config(), load_ship())
    stays = call_economics(cm, BERTH_2026, load_itinerary(), settings.p_hotel_mw)
    with pytest.raises(
        NoRoute, match=r"^passe 1 du point fixe M1 ↔ M2 : aucune route MRS → BCN"
    ) as err:
        plan_cruise(
            router,
            gw,
            cm,
            published_legs,
            load_distance_matrix(),
            ETS_2026,
            stays,
            settings,
            h_max_m=3.5,
            w_max_kn=45.0,
        )
    assert isinstance(err.value.__cause__, NoRoute)


@pytest.mark.unit
def test_infeasible_schedule_names_the_fixed_point_pass(
    router, calm_gw, cm, published_legs, params
):
    """At 12 kn leg 1 (188 nm) cannot reach BCN within its 14 h window."""
    settings = dataclasses.replace(m2_settings(params, load_config(), load_ship()), v_max_kn=12.0)
    with pytest.raises(
        ScheduleInfeasible, match=r"^passe 1 du point fixe M1 ↔ M2 : trajet 1 \(MRS → BCN\)"
    ) as err:
        _plan(router, calm_gw, cm, published_legs, settings)
    assert isinstance(err.value.__cause__, ScheduleInfeasible)
