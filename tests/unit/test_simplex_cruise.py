"""The hand simplex on the M2-PL cruise LP: same optimum as HiGHS, strong duality, under 2 s."""

import time

import pytest
from scipy.optimize import linprog

from cruise.models.m2_lp import lp_matrices
from cruise.models.simplex import OPTIMAL, simplex


@pytest.mark.unit
def test_lp_matrices_reproduce_the_schedule(calm_plan):
    lp = lp_matrices(calm_plan.problem, calm_plan.schedule.taus)
    hi = linprog(
        lp.c,
        A_ub=lp.a_ub,
        b_ub=lp.b_ub,
        A_eq=lp.a_eq,
        b_eq=lp.b_eq,
        bounds=(0, None),
        method="highs",
    )
    assert hi.fun == pytest.approx(calm_plan.schedule.objective_eur, rel=1e-9)
    assert lp.eq_names[0] == "dep_0" and lp.ub_names[-1].startswith("stay_")


@pytest.mark.unit
def test_hand_simplex_matches_highs_on_the_cruise(calm_plan):
    lp = lp_matrices(calm_plan.problem, calm_plan.schedule.taus)
    t0 = time.perf_counter()
    res = simplex(lp.c, lp.a_ub, lp.b_ub, lp.a_eq, lp.b_eq)
    assert time.perf_counter() - t0 < 2.0  # spec §9.2, < 2 s for the demo
    z = calm_plan.schedule.objective_eur
    assert res.status == OPTIMAL and abs(res.fun - z) <= 1e-6 * abs(z)
    assert res.pivots_phase1 > 0  # windows and stays: the slack basis is infeasible (spec §4)
    by = lp.b_ub @ res.marginals_ub + lp.b_eq @ res.marginals_eq
    assert abs(by - res.fun) <= 1e-6 * abs(z)  # strong duality
    assert res.marginals_ub.max() <= 1e-9  # min form, <= rows: dual feasibility
    assert (lp.c - lp.a_ub.T @ res.marginals_ub - lp.a_eq.T @ res.marginals_eq).min() >= -1e-6
