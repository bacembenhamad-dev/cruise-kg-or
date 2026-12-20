import numpy as np
import pytest
from shapely.geometry import Point, Polygon

from cruise.models.lp_slice import LpSlice, lp_slice, lp_slice_table
from cruise.models.m2_lp import solve_schedule
from tests.synthetic import THREE, toy_problem

pytestmark = pytest.mark.unit

NMS3 = (189.0, 487.0, 188.0)
ETS3 = (1.0, 0.5, 0.5)


@pytest.fixture(scope="module")
def solved(cm):
    prob = toy_problem(cm, NMS3, ETS3, THREE, tol=3.0, refine=True)
    return prob, solve_schedule(prob)


def _slice(solved, n=41) -> LpSlice:
    prob, sched = solved
    return lp_slice(prob, sched, prob.stays[0].port_id, n_grid=n)


def test_lp_slice_vertices_feasible(solved):
    prob, sched = solved
    sl = _slice(solved)
    i, tol = 1, 1e-9
    d_prev, a_next = sched.dep_h[i - 1], sched.arr_h[i]
    assert len(sl.vertices) >= 3
    for x, y in sl.vertices:
        nm_in, nm_out = prob.legs[i - 1].nm, prob.legs[i].nm
        assert nm_in / prob.v_max_kn[i - 1] - tol <= x <= nm_in / prob.v_min_kn + tol
        assert nm_out / prob.v_max_kn[i] - tol <= y <= nm_out / prob.v_min_kn + tol
        assert prob.arr_lo_h[i - 1] - tol <= d_prev + x <= prob.arr_hi_h[i - 1] + tol
        assert prob.dep_lo_h[i - 1] - tol <= a_next - y <= prob.dep_hi_h[i - 1] + tol
        assert x + y <= a_next - d_prev - prob.min_stay_h[i - 1] + tol
    area = Polygon(sl.vertices).area
    assert area > 0.0 and Polygon(sl.vertices).exterior.is_ccw


def test_lp_slice_m2_point_inside_and_near_grid_min(solved):
    sl = _slice(solved)
    assert Polygon(sl.vertices).buffer(1e-9).contains(Point(sl.m2_point))
    step_in, step_out = sl.t_in[1] - sl.t_in[0], sl.t_out[1] - sl.t_out[0]
    assert abs(sl.grid_min_point[0] - sl.m2_point[0]) <= 2 * step_in
    assert abs(sl.grid_min_point[1] - sl.m2_point[1]) <= 2 * step_out
    assert sl.grid_min_cost_eur >= sl.m2_cost_eur - 1e-6 * abs(sl.m2_cost_eur)
    assert np.isclose(sl.grid_min_cost_eur, sl.m2_cost_eur, rtol=1e-3)
    assert sl.cost_eur.shape == (41, 41) and np.isnan(sl.cost_eur).any()


def test_lp_slice_unknown_call(solved):
    prob, sched = solved
    with pytest.raises(ValueError):
        lp_slice(prob, sched, "XXX")


def test_lp_slice_table_rows(solved):
    sl = _slice(solved)
    df = lp_slice_table(sl)
    assert list(df.columns) == ["Point", "t entrant (h)", "t sortant (h)", "Coût total (€)"]
    names = list(df["Point"])
    assert names[:-2] == [f"Sommet {k}" for k in range(1, len(sl.vertices) + 1)]
    assert names[-2:] == ["Optimum M2", "Minimum de la grille"]
