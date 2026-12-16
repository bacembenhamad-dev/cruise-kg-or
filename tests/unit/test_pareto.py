from dataclasses import replace

import pytest

from cruise.models.m2_lp import evaluate_schedule, solve_schedule
from cruise.models.pareto import PARETO_COLUMNS, pareto_front, pareto_table, retime_routes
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
