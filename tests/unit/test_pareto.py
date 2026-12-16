from dataclasses import replace

import numpy as np
import pytest

from cruise.models.dijkstra import NoRoute
from cruise.models.m2_lp import evaluate_schedule, solve_schedule
from cruise.models.pareto import (
    COMFORT_COLUMNS,
    PARETO_COLUMNS,
    comfort_front,
    comfort_table,
    pareto_front,
    pareto_table,
    retime_routes,
)
from tests.synthetic import THREE, between_one_sided, toy_problem

TOY = dict(nms=[190.0, 480.0, 200.0], ets=[1.0, 0.5, 1.0], pub=THREE)


def _check_front(front, base_cost):
    costs = [p.cost.total_eur for p in front]
    slopes = [p.slope.dual_eur_per_h for p in front]
    assert costs[0] == pytest.approx(
        base_cost, rel=1e-7
    )  # refined optimum, possibly another vertex
    assert all(b >= a - 1e-6 * abs(a) for a, b in zip(costs, costs[1:]))  # §9.2: front monotone
    assert all(s >= -1e-6 for s in slopes)
    assert all(b >= a - 0.02 * abs(a) - 1.0 for a, b in zip(slopes, slopes[1:]))  # convex value
    assert all(p.cost.ashore_h >= p.epsilon_h - 1e-6 for p in front)


@pytest.mark.unit
def test_toy_front_runs_from_the_cheapest_to_the_maximum_hours_ashore(cm):
    prob = toy_problem(cm, **TOY, refine=True)
    base = solve_schedule(prob)
    front = pareto_front(prob, base, points=5)
    assert len(front) == 5 and front[-1].cost.ashore_h >= 24.0 - 1e-5
    _check_front(front, evaluate_schedule(prob, dep_h=base.dep_h, arr_h=base.arr_h).total_eur)
    assert all(between_one_sided(p.slope) for p in front[1:-1])


@pytest.mark.unit
def test_zero_tolerance_gives_a_one_point_front(cm):  # Review Focus 1
    prob = toy_problem(cm, **TOY, tol=0.0, refine=True)
    assert len(pareto_front(prob, solve_schedule(prob), points=5)) == 1


@pytest.mark.unit
def test_front_rejects_bad_arguments(cm):
    prob = toy_problem(cm, **TOY)
    base = solve_schedule(prob)
    with pytest.raises(ValueError, match="points"):
        pareto_front(prob, base, points=1)
    with pytest.raises(ValueError, match="ashore_min_h"):
        pareto_front(replace(prob, ashore_min_h=20.0), base)


@pytest.mark.unit
def test_calm_cruise_front_and_table(calm_plan, router, calm_gw, cm):
    front = pareto_front(calm_plan.problem, calm_plan.schedule, points=6)
    _check_front(front, calm_plan.optimised.total_eur)
    routes = [
        retime_routes(
            router, calm_gw, cm, p.problem, calm_plan.routes, p.schedule, h_max_m=5.0, w_max_kn=45.0
        )
        for p in front
    ]
    t = pareto_table(front, routes)
    assert list(t.columns) == PARETO_COLUMNS and len(t) == 6
    assert t["Écart au moins cher (€)"].iloc[0] == 0.0 and t["Dans les limites"].all()


@pytest.mark.unit
def test_comfort_front_reports_the_values_without_a_plan(calm_plan):
    def plan_at(h):
        if h < 4.0:
            raise NoRoute("x")
        return calm_plan

    pts = comfort_front(plan_at, [3.5, 5.0, 4.0])
    assert [p.h_max_m for p in pts] == [5.0, 4.0, 3.5]
    assert pts[2].plan is None and pts[2].failure == "aucune route M1 : x"
    t = comfort_table(pts)
    assert list(t.columns) == COMFORT_COLUMNS and list(t["Statut"]) == [
        "ok",
        "ok",
        "aucune route M1 : x",
    ]
    assert t["Écart au moins contraint (€)"].iloc[1] == 0.0 and np.isnan(
        t["Coût total (€)"].iloc[2]
    )


@pytest.mark.unit
@pytest.mark.parametrize("bad", [[5.0, 0.0], [5.0, float("nan")], [5.0, 5.0]])
def test_comfort_front_rejects_bad_values(calm_plan, bad):
    with pytest.raises(ValueError):
        comfort_front(lambda h: calm_plan, bad)
