"""Hand-written tableau simplex (course Ch4-Ch6) on the Série exercises and against HiGHS."""

import numpy as np
import pytest
from scipy.optimize import linprog

from cruise.models.course_lps import Q10, Q11, Q21
from cruise.models.simplex import INFEASIBLE, OPTIMAL, UNBOUNDED, SimplexCycle, simplex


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
@pytest.mark.parametrize(
    ("a_eq", "b_eq"),
    [([[1, 0], [1, -1e-8]], [1, 1 + 5e-8]), ([[1, 0], [1, -0.001]], [1e4, 1e4 + 5e-4])],
)
def test_artificial_left_within_the_phase_one_tolerance_leaves_at_zero(a_eq, b_eq):
    # x1 = b1 forces x2 < 0: infeasible, yet Phase I ends within D6's tolerance. Either
    # status is acceptable; an "optimal" x below zero is not.
    res = simplex([1, 1], a_eq=a_eq, b_eq=b_eq)
    if res.status != INFEASIBLE:
        assert res.status == OPTIMAL and (res.x >= -1e-9).all()
        assert res.fun >= b_eq[0] - 1e-9  # x1 = b1 and x2 >= 0
        assert np.abs(np.dot(a_eq, res.x) - b_eq).max() <= 1e-7 * max(1.0, max(b_eq))


@pytest.mark.unit
def test_zero_level_artificial_is_pivoted_out_like_highs():
    # min x1 + 2 x2 - x3  s.c. x1 + x2 + x3 = 1, x1 + x2 = 1: Phase I ends with an artificial
    # basic at 0 in a row where x3 is nonzero, so it is pivoted out, not dropped.
    c, a_eq, b_eq = [1, 2, -1], [[1, 1, 1], [1, 1, 0]], [1, 1]
    res = simplex(c, a_eq=a_eq, b_eq=b_eq)
    hi = linprog(c, A_eq=a_eq, b_eq=b_eq, bounds=(0, None), method="highs")
    assert res.status == OPTIMAL and res.fun == pytest.approx(hi.fun, abs=1e-9)
    assert res.x == pytest.approx(hi.x, abs=1e-9)
    assert res.marginals_eq == pytest.approx(hi.eqlin.marginals, abs=1e-9)  # [-1, 2]


@pytest.mark.unit
def test_negated_rows_give_the_highs_duals():
    # min 2 x1 + 3 x2  s.c. x1 + x2 >= 2 (as -x1 - x2 <= -2), x1 - x2 = 1 (as -x1 + x2 = -1).
    # x = (1.5, 0.5) is non-degenerate, so the duals are unique: y_ub = -2.5, y_eq = 0.5 [C].
    c, a_ub, b_ub, a_eq, b_eq = [2, 3], [[-1, -1]], [-2], [[-1, 1]], [-1]
    res = simplex(c, a_ub, b_ub, a_eq, b_eq)
    hi = linprog(c, A_ub=a_ub, b_ub=b_ub, A_eq=a_eq, b_eq=b_eq, bounds=(0, None), method="highs")
    assert res.status == OPTIMAL and res.x == pytest.approx([1.5, 0.5])
    assert res.marginals_ub == pytest.approx(hi.ineqlin.marginals, abs=1e-9)
    assert res.marginals_eq == pytest.approx(hi.eqlin.marginals, abs=1e-9)


@pytest.mark.unit
def test_input_shapes_are_checked():
    with pytest.raises(ValueError):
        simplex([1, 1], [[1, 1, 1]], [1])
    with pytest.raises(ValueError):
        simplex([1, 1], [[1, 1]], [1, 2])
    with pytest.raises(ValueError):
        simplex([1, 1], rule="steepest")


@pytest.mark.unit
def test_dantzig_cycles_on_beale():
    with pytest.raises(SimplexCycle) as e:
        simplex(*Q21.min_form(), rule="dantzig")
    assert (e.value.first, e.value.pivots) == (0, 6)  # Série Q21: 6 pivots back to the start
    assert str(e.value) == "le simplexe cycle : la base du pivot 0 revient au pivot 6"


@pytest.mark.unit
def test_bland_solves_beale_like_highs():
    c, a, b = Q21.min_form()
    res = simplex(c, a, b)
    hi = linprog(c, A_ub=a, b_ub=b, bounds=(0, None), method="highs")
    assert res.status == OPTIMAL and res.fun == pytest.approx(hi.fun, abs=1e-9)


@pytest.mark.unit
def test_simplex_result_compares_by_identity():
    c, a, b = Q10.min_form()
    res = simplex(c, a, b)
    assert res == res and res != simplex(c, a, b)
