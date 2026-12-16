"""Hand-written tableau simplex (course Ch4-Ch6) on the Série exercises and against HiGHS."""

import numpy as np
import pytest
from scipy.optimize import linprog

from cruise.models.course_lps import Q10, Q11
from cruise.models.simplex import INFEASIBLE, OPTIMAL, UNBOUNDED, simplex


@pytest.mark.unit
def test_q10_matches_the_course():
    c, a, b = Q10.min_form()
    res = simplex(c, a, b)
    assert res.status == OPTIMAL and -res.fun == pytest.approx(90.0)
    assert res.x == pytest.approx([50 / 3, 5 / 3])
    assert res.marginals_ub == pytest.approx([-1.0, -2.0])  # y = (1, 2) [C]
    assert res.pivots_phase1 == 0 and res.pivots_phase2 == 2


@pytest.mark.unit
def test_q11_matches_the_course():
    c, a, b = Q11.min_form()
    res = simplex(c, a, b)
    assert -res.fun == pytest.approx(24.0) and res.x == pytest.approx([6.0, 4.0])
    assert res.marginals_ub == pytest.approx([-1.5, -3.5])  # y = (3/2, 7/2) [C]


@pytest.mark.unit
def test_equality_and_negative_rhs_need_phase_one():
    # min x1 + x2  s.c. x1 + x2 >= 2 (as -x1 - x2 <= -2), x1 - x2 = 0
    res = simplex([1, 1], [[-1, -1]], [-2], [[1, -1]], [0])
    assert res.status == OPTIMAL and res.fun == pytest.approx(2.0)
    assert res.x == pytest.approx([1.0, 1.0]) and res.pivots_phase1 >= 1
    hi = linprog(
        [1, 1],
        A_ub=[[-1, -1]],
        b_ub=[-2],
        A_eq=[[1, -1]],
        b_eq=[0],
        bounds=(0, None),
        method="highs",
    )
    assert res.marginals_ub == pytest.approx(hi.ineqlin.marginals, abs=1e-9)  # [-1]
    assert res.marginals_eq == pytest.approx(hi.eqlin.marginals, abs=1e-9)  # [0]


@pytest.mark.unit
def test_infeasible_is_reported():
    res = simplex([1, 1], [[1, 1]], [-1])
    assert res.status == INFEASIBLE and np.isnan(res.fun) and np.isnan(res.x).all()


@pytest.mark.unit
def test_unbounded_is_reported():
    res = simplex([-1, 0], [[-1, 1]], [1])
    assert res.status == UNBOUNDED and np.isnan(res.fun)


@pytest.mark.unit
def test_redundant_equality_row_is_dropped():
    # min x1 + 2 x2  s.c. x1 + x2 = 2, 2 x1 + 2 x2 = 4
    res = simplex([1, 2], a_eq=[[1, 1], [2, 2]], b_eq=[2, 4])
    assert res.status == OPTIMAL and res.fun == pytest.approx(2.0)
    assert res.x == pytest.approx([2.0, 0.0])
    assert np.dot([2, 4], res.marginals_eq) == pytest.approx(res.fun)  # strong duality


@pytest.mark.unit
def test_input_shapes_are_checked():
    with pytest.raises(ValueError):
        simplex([1, 1], [[1, 1, 1]], [1])
    with pytest.raises(ValueError):
        simplex([1, 1], [[1, 1]], [1, 2])
    with pytest.raises(ValueError):
        simplex([1, 1], rule="steepest")
