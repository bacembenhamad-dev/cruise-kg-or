"""M2 problem of the real cruise: published times, windows, stays, T_end and settings."""

import dataclasses

import numpy as np
import pytest

from cruise.config import load_config
from cruise.data.distances import load_distance_matrix
from cruise.data.fleet import load_ship
from cruise.models.legs import published_times
from cruise.models.m2_lp import (
    evaluate_schedule,
    schedule_problem,
    solve_schedule,
    value_of_hour,
)
from cruise.models.schedule import M2Settings, m2_settings
from tests.synthetic import between_one_sided


@pytest.mark.unit
def test_published_times_follow_the_itinerary(published_legs):
    dep, arr = published_times(published_legs, load_distance_matrix())
    assert dep.tolist() == pytest.approx([0.0, 23.0, 72.0, 95.0, 117.5, 144.0])
    assert arr[:5].tolist() == pytest.approx([13.0, 62.0, 86.0, 107.5, 134.0])
    assert arr[5] == pytest.approx(144.0 + 236.0 / published_legs[5].v_kn)
    assert arr[5] == pytest.approx(160.80, abs=0.01)


@pytest.mark.unit
def test_m2_settings_from_seed(params):
    s = m2_settings(params, load_config(), load_ship())
    assert (s.window_tol_h, s.v_min_kn, s.v_max_kn, s.p_hotel_mw) == (1.0, 10.0, 21.8, 12.0)
    assert (s.tangents, s.max_passes, s.tol_h, s.shore_power_ports) == (12, 3, 0.25, ())
    assert s.refine_tangents is True


@pytest.mark.unit
def test_m2_settings_rejects_bad_values(params):
    bad = {**params, "window_tol_h": dataclasses.replace(params["window_tol_h"], value=-1.0)}
    with pytest.raises(ValueError):
        m2_settings(bad, load_config(), load_ship())
    cfg = load_config()
    for key, value in (("tangents", 1), ("refine_tangents", "yes")):
        bad_cfg = {**cfg, "schedule": {**cfg["schedule"], key: value}}
        with pytest.raises(ValueError):
            m2_settings(params, bad_cfg, load_ship())


@pytest.mark.unit
def test_unrefined_cruise_keeps_the_j12_lp(calm_problem):
    """refine=False is the spec LP: the t_end dual printed at J = 12 by commit 079cee2."""
    assert calm_problem.refine is False
    sched = solve_schedule(calm_problem)
    assert sched.solves == 1
    (t_end,) = [v for v in value_of_hour(calm_problem, sched) if v.row == "t_end"]
    assert t_end.dual_eur_per_h == pytest.approx(2483.29, abs=0.005)


@pytest.mark.unit
def test_refined_cruise_lp_meets_the_exact_cost(calm_inputs):
    prob = schedule_problem(**calm_inputs, refine=True)
    sched = solve_schedule(prob)
    exact = evaluate_schedule(prob, dep_h=sched.dep_h, arr_h=sched.arr_h).total_eur
    assert 0.0 <= (exact - sched.objective_eur) / exact < 1e-5
    assert all(between_one_sided(hv) for hv in value_of_hour(prob, sched))


@pytest.mark.unit
def test_cruise_windows_and_stays(calm_problem, calm_inputs):
    p = calm_problem
    dep, arr = calm_inputs["pub_dep_h"], calm_inputs["pub_arr_h"]
    assert p.min_stay_h.tolist() == pytest.approx([10, 10, 9, 10, 10])
    assert p.t_end_h == pytest.approx(160.80, abs=0.01)
    assert p.arr_lo_h.tolist() == pytest.approx((arr[:5] - 1).tolist())
    assert p.arr_hi_h.tolist() == pytest.approx((arr[:5] + 1).tolist())
    assert p.dep_lo_h.tolist() == pytest.approx((dep[1:] - 1).tolist())
    assert p.dep_hi_h.tolist() == pytest.approx((dep[1:] + 1).tolist())


@pytest.mark.unit
def test_m2_lp_value_never_exceeds_the_published_cost(calm_problem, calm_inputs):
    pub = evaluate_schedule(
        calm_problem, dep_h=calm_inputs["pub_dep_h"], arr_h=calm_inputs["pub_arr_h"]
    )
    assert solve_schedule(calm_problem).objective_eur <= pub.total_eur + 1e-6


@pytest.mark.unit
def test_cruise_duals_match_finite_differences(calm_problem):
    sched = solve_schedule(calm_problem)
    rows = value_of_hour(calm_problem, sched)
    assert rows
    for hv in rows:
        assert between_one_sided(hv), hv


@pytest.mark.unit
def test_zero_tolerance_gives_the_published_cruise(calm_inputs):
    sched = solve_schedule(schedule_problem(**{**calm_inputs, "window_tol_h": 0.0}))
    np.testing.assert_allclose(sched.dep_h, calm_inputs["pub_dep_h"], atol=1e-6)
    np.testing.assert_allclose(sched.arr_h, calm_inputs["pub_arr_h"], atol=1e-6)


VALID = M2Settings(
    window_tol_h=1.0,
    v_min_kn=10.0,
    v_max_kn=21.8,
    p_hotel_mw=12.0,
    tangents=12,
    refine_tangents=True,
    max_passes=3,
    tol_h=0.25,
    shore_power_ports=(),
)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("window_tol_h", -1.0),
        ("window_tol_h", float("nan")),
        ("v_min_kn", 0.0),
        ("v_min_kn", 30.0),
        ("tangents", 1),
        ("refine_tangents", "yes"),
        ("max_passes", 0),
        ("tol_h", 0.0),
        ("p_hotel_mw", 0.0),
        ("p_hotel_mw", float("nan")),
    ],
)
def test_settings_reject_bad_values(field, value):
    with pytest.raises(ValueError, match=field.split("_kn")[0]):
        dataclasses.replace(VALID, **{field: value})
