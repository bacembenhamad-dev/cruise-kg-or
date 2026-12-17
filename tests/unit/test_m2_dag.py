"""M2-DAG: the time-expanded graph solved by ranks, against the exact schedule cost and the LP."""

from dataclasses import replace

import numpy as np
import pytest

from cruise.models.bellman_ford import bellman_ford
from cruise.models.m2_dag import StayTax, slot_grid, solve_dag, static_slots, time_graph
from cruise.models.m2_lp import evaluate_schedule, solve_schedule
from tests.synthetic import THREE, TWO, toy_problem

pytestmark = pytest.mark.unit


def _three(cm, tol=1.0):
    return toy_problem(cm, (200.0, 480.0, 190.0), (1.0, 0.5, 1.0), THREE, tol=tol)


def _brute_force_two(prob, step):
    """Lowest exact cost over every (A_1, D_1) of the two grids that meets speeds and stay."""
    best = np.inf
    for a1 in slot_grid(prob.arr_lo_h[0], prob.arr_hi_h[0], step):
        for d1 in slot_grid(prob.dep_lo_h[0], prob.dep_hi_h[0], step):
            sails = np.array([a1 - prob.dep0_h, prob.t_end_h - d1])
            speeds = np.array([leg.nm for leg in prob.legs]) / sails
            if np.any(sails <= 0) or np.any(speeds > prob.v_max_kn + 1e-9):
                continue
            if np.any(speeds < prob.v_min_kn - 1e-9) or d1 - a1 < prob.min_stay_h[0] - 1e-9:
                continue
            dep, arr = np.array([prob.dep0_h, d1]), np.array([a1, prob.t_end_h])
            best = min(best, evaluate_schedule(prob, dep_h=dep, arr_h=arr).total_eur)
    return best


def test_slot_grid_keeps_both_window_ends():
    assert slot_grid(0.0, 2.0, 0.25) == pytest.approx(np.arange(0.0, 2.01, 0.25))
    assert slot_grid(0.0, 2.0, 0.4) == pytest.approx([0.0, 0.4, 0.8, 1.2, 1.6, 2.0])
    assert slot_grid(0.0, 2.0, 3.0) == pytest.approx([0.0, 2.0])
    assert slot_grid(5.0, 5.0, 0.25) == pytest.approx([5.0])
    for bad in (0.0, -1.0, np.nan):
        with pytest.raises(ValueError):
            slot_grid(0.0, 2.0, bad)


def test_stay_tax_threshold_is_inclusive():
    tax = StayTax(12.0, 6.0, 4.0)
    assert tax.eur(12.0, 100) == 600.0 and tax.eur(12.0 + 1e-12, 100) == 600.0
    assert tax.eur(11.5, 100) == 600.0 and tax.eur(12.25, 100) == 400.0


def test_dag_cost_is_the_exact_cost_of_its_schedule(cm):
    prob = _three(cm)
    dag = solve_dag(prob, time_graph(prob, static_slots(prob), step_h=0.25))
    exact = evaluate_schedule(prob, dep_h=dag.dep_h, arr_h=dag.arr_h)
    assert dag.path_eur == pytest.approx(exact.total_eur, rel=1e-12) and dag.tax_eur == 0.0
    assert dag.cost.total_eur == pytest.approx(exact.total_eur, rel=1e-12)


def test_dag_is_the_best_grid_schedule(cm):
    prob = toy_problem(cm, (200.0, 200.0), (1.0, 1.0), TWO)
    dag = solve_dag(prob, time_graph(prob, static_slots(prob), step_h=0.5))
    assert dag.cost.total_eur == pytest.approx(_brute_force_two(prob, 0.5), rel=1e-12)


def test_dag_is_never_below_the_refined_lp(cm):
    prob = _three(cm)
    lp = solve_schedule(replace(prob, refine=True))
    dag = solve_dag(prob, time_graph(prob, static_slots(prob), step_h=0.25))
    assert dag.cost.total_eur >= lp.objective_eur * (1 - 1e-12)


def test_zero_tolerance_gives_the_published_schedule(cm):
    prob = _three(cm, tol=0.0)
    graph = time_graph(prob, static_slots(prob), step_h=0.25)
    dag = solve_dag(prob, graph)
    assert len(graph.labels) == 2 * 3
    assert dag.dep_h == pytest.approx(THREE["pub_dep_h"])
    assert dag.arr_h == pytest.approx(THREE["pub_arr_h"])


@pytest.mark.parametrize("step_h", [0.4, 3.0])
def test_step_not_dividing_the_window_still_finds_a_schedule(cm, step_h):
    prob = _three(cm)
    dag = solve_dag(prob, time_graph(prob, static_slots(prob), step_h=step_h))
    assert np.all(dag.arr_h[:-1] >= prob.arr_lo_h - 1e-9)
    assert np.all(dag.arr_h[:-1] <= prob.arr_hi_h + 1e-9)
    assert np.all(dag.dep_h[1:] >= prob.dep_lo_h - 1e-9)
    assert np.all(dag.dep_h[1:] <= prob.dep_hi_h + 1e-9)


def test_negative_stay_arcs_match_bellman_ford(cm):
    prob = replace(_three(cm), shore_value_eur_per_h=np.full(2, 5000.0))
    graph = time_graph(prob, static_slots(prob), step_h=0.25)
    dag = solve_dag(prob, graph)
    assert graph.negative_arcs > 0
    pi, _ = bellman_ford(len(graph.labels), graph.arcs, graph.source)
    assert pi[graph.target] == pytest.approx(dag.path_eur, rel=1e-12)
    assert dag.path_eur == pytest.approx(dag.cost.total_eur, rel=1e-12)
