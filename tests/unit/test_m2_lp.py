import dataclasses

import numpy as np
import pytest

from cruise.models.economics import fuel_t_per_h
from cruise.models.m2_lp import (
    ScheduleInfeasible,
    evaluate_schedule,
    schedule_conflict,
    schedule_problem,
    solve_schedule,
    tangent_points,
)
from tests.synthetic import THREE, TWO, calm_leg, calm_stay, toy_problem

NMS3 = (189.0, 487.0, 188.0)
ETS3 = (1.0, 0.5, 0.5)


@pytest.mark.unit
def test_tangent_points_are_geometric():
    tp = tangent_points(10.0, 20.0, 12)
    assert len(tp) == 12 and tp[0] == pytest.approx(10.0) and tp[-1] == pytest.approx(20.0)
    assert np.allclose(np.diff(np.log(tp)), np.log(2.0) / 11)


@pytest.mark.unit
@pytest.mark.parametrize("args", [(10.0, 20.0, 1), (0.0, 20.0, 12), (20.0, 10.0, 12)])
def test_tangent_points_reject_bad_ranges(args):
    with pytest.raises(ValueError):
        tangent_points(*args)


@pytest.mark.unit
def test_tangents_underestimate_the_fuel_curve_by_under_1_percent(cm):
    leg = calm_leg(cm, 1, 200.0)
    taus = tangent_points(200.0 / 21.8, 200.0 / 10.0, 12)
    t = np.linspace(200.0 / 21.8, 200.0 / 10.0, 2001)
    f = leg.prop_fuel_t(t)
    ft = leg.prop_fuel_t(taus)
    dft = -(cm.n_exp - 1.0) * ft / taus
    lower = np.max(ft[:, None] + dft[:, None] * (t[None, :] - taus[:, None]), axis=0)
    rel = (f - lower) / f
    assert rel.min() >= -1e-12 and rel.max() < 0.01


@pytest.mark.unit
def test_m2_respects_windows_stays_and_speeds(cm):
    prob = toy_problem(cm, NMS3, ETS3, THREE)
    s = solve_schedule(prob)
    tol = 1e-6
    assert s.dep_h[0] == pytest.approx(0.0)
    assert s.arr_h[-1] == pytest.approx(86.0)
    assert np.all(s.arr_h[:-1] >= prob.arr_lo_h - tol)
    assert np.all(s.arr_h[:-1] <= prob.arr_hi_h + tol)
    assert np.all(s.dep_h[1:] >= prob.dep_lo_h - tol)
    assert np.all(s.dep_h[1:] <= prob.dep_hi_h + tol)
    assert np.all(s.dep_h[1:] - s.arr_h[:-1] >= prob.min_stay_h - tol)
    assert np.all((s.v_kn >= 10.0 - tol) & (s.v_kn <= 21.8 + tol))
    assert s.solve_s < 2.0


@pytest.mark.unit
def test_m2_names_every_row(cm):
    s = solve_schedule(toy_problem(cm, NMS3, ETS3, THREE))
    eq = ["dep_0", "leg_1", "leg_2", "leg_3", "t_end"]
    tan = [f"tan_{k}_{j}" for k in (1, 2, 3) for j in range(1, 13)]
    speed = [f"{p}_{k}" for p in ("vmax", "vmin") for k in (1, 2, 3)]
    calls = [f"{p}_{i}" for p in ("arr_lo", "arr_hi", "dep_lo", "dep_hi", "stay") for i in (1, 2)]
    assert list(s.marginals) == eq + tan + speed + calls
    assert all(np.isfinite(v) for v in s.marginals.values())


def _grid(prob, k):
    """The J geometric tangent points of leg k (1-based) of `prob`."""
    leg = prob.legs[k - 1]
    return tangent_points(leg.nm / prob.v_max_kn[k - 1], leg.nm / prob.v_min_kn, prob.tangents)


@pytest.mark.unit
def test_unrefined_problem_solves_the_spec_lp_once(cm):
    prob = toy_problem(cm, NMS3, ETS3, THREE)
    assert prob.refine is False
    s = solve_schedule(prob)
    assert s.solves == 1 and len(s.taus) == 3
    for k, taus in enumerate(s.taus, start=1):
        np.testing.assert_array_equal(taus, _grid(prob, k))


@pytest.mark.unit
def test_refined_tangent_rows_continue_the_grid_numbering(cm):
    """R7: the J grid stays the base; each added point is a tan_k_j row with j > J."""
    prob = toy_problem(cm, NMS3, ETS3, THREE, refine=True)
    s = solve_schedule(prob)
    assert 1 < s.solves <= 31
    for k, taus in enumerate(s.taus, start=1):
        np.testing.assert_array_equal(taus[:12], _grid(prob, k))
        names = [n for n in s.marginals if n.startswith(f"tan_{k}_")]
        assert names == [f"tan_{k}_{j}" for j in range(1, len(taus) + 1)]
        assert np.min(np.abs(taus - s.sail_h[k - 1])) < 1e-6  # the optimum sits on a tangent


@pytest.mark.unit
@pytest.mark.parametrize(
    "case",
    [
        ((189.0, 487.0, 188.0), THREE, 1.0),
        ((150.0, 560.0, 188.0), THREE, 1.0),
        ((200.0, 200.0), TWO, 5.0),
        ((250.0, 300.0), TWO, 5.0),
    ],
)
def test_refined_lp_meets_the_exact_cost(cm, case):
    nms, pub, tol = case
    prob = toy_problem(cm, nms, ETS3[: len(nms)], pub, tol=tol, refine=True)
    s = solve_schedule(prob)
    c = evaluate_schedule(prob, dep_h=s.dep_h, arr_h=s.arr_h)
    assert -1e-9 <= (c.total_eur - s.objective_eur) / c.total_eur < 1e-4


@pytest.mark.unit
def test_given_tangents_are_used_as_they_are(cm):
    prob = toy_problem(cm, NMS3, ETS3, THREE, refine=True)
    s = solve_schedule(prob)
    again = solve_schedule(prob, taus=s.taus)
    assert again.solves == 1
    assert all(np.array_equal(a, b) for a, b in zip(again.taus, s.taus, strict=True))
    assert again.objective_eur == pytest.approx(s.objective_eur, abs=1e-6)
    with pytest.raises(ValueError):
        solve_schedule(prob, taus=s.taus[:2])


@pytest.mark.unit
def test_point_windows_reproduce_the_published_schedule(cm):
    s = solve_schedule(toy_problem(cm, NMS3, ETS3, THREE, tol=0.0))
    np.testing.assert_allclose(s.arr_h, THREE["pub_arr_h"], atol=1e-6)
    np.testing.assert_allclose(s.dep_h, THREE["pub_dep_h"], atol=1e-6)


@pytest.mark.unit
def test_unreachable_window_raises_naming_the_leg(cm):
    prob = toy_problem(cm, (400.0, 487.0, 188.0), ETS3, THREE)  # 400/21.8 = 18.3 h > 14 h
    with pytest.raises(ScheduleInfeasible, match=r"trajet 1 \(P0 → P1\)"):
        solve_schedule(prob)


@pytest.mark.unit
def test_window_too_long_for_v_min_raises_naming_the_leg(cm):
    prob = toy_problem(cm, (189.0, 300.0, 188.0), ETS3, THREE)  # 300/10 = 30 h < 37 h
    with pytest.raises(ScheduleInfeasible, match=r"trajet 2 \(P1 → P2\)"):
        solve_schedule(prob)


@pytest.mark.unit
def test_jointly_infeasible_windows_raise_from_highs(cm):
    prob = toy_problem(cm, NMS3, ETS3, THREE)
    long_stay = dataclasses.replace(prob, min_stay_h=np.array([30.0, 10.0]))  # D_1 - A_1 <= 12
    with pytest.raises(ScheduleInfeasible, match="horaires incompatibles"):
        solve_schedule(long_stay)


@pytest.mark.unit
def test_lp_underestimates_the_exact_cost_by_under_1_percent(cm):
    prob = toy_problem(cm, NMS3, ETS3, THREE)
    s = solve_schedule(prob)
    c = evaluate_schedule(prob, dep_h=s.dep_h, arr_h=s.arr_h)
    assert 0 <= (c.total_eur - s.objective_eur) / c.total_eur < 0.01
    assert np.all(s.fuel_lp_t <= c.prop_fuel_t + 1e-9)


@pytest.mark.unit
def test_cheaper_carbon_leg_sails_faster(cm):
    """Spec §4 KKT, E4: the leg with the lower carbon cost sails faster.

    With the hotel term the KKT condition on t_k reads c_k·[(n−1)·k·ρ̄·vⁿ − P_h] = λ′ under
    hybrid, so a lower c_k needs a larger bracket, hence a higher speed, only where the bracket
    grows with v and is positive: above v = (P_h/((n−1)·k))^(1/n) ≈ 12.2 kn [C]. This instance
    sails 400 nm in about 26.7 h, near 15 kn, so the claim holds here.
    """
    s = solve_schedule(toy_problem(cm, (200.0, 200.0), (0.0, 1.0), TWO, tol=5.0, tangents=40))
    assert s.v_kn[0] > s.v_kn[1]


@pytest.mark.unit
def test_evaluate_schedule_totals_add_up(cm):
    prob = toy_problem(cm, NMS3, ETS3, THREE)
    c = evaluate_schedule(prob, dep_h=THREE["pub_dep_h"], arr_h=THREE["pub_arr_h"])
    assert c.total_eur == pytest.approx(c.leg_eur.sum() + c.stay_eur.sum() - c.shore_value_eur)
    assert c.fuel_eur + c.ets_eur - c.shore_value_eur == pytest.approx(c.total_eur)
    sea = c.prop_fuel_t + c.hotel_sea_fuel_t
    assert c.fuel_t == pytest.approx(sea.sum() + c.berth_fuel_t.sum())
    assert c.co2_t == pytest.approx(c.fuel_t * cm.cf_fuel)
    assert c.ashore_h == pytest.approx(20.0)
    ets_fuel = sea[0] + 0.5 * sea[1:].sum() + c.berth_fuel_t.sum()
    assert c.ets_eur == pytest.approx(cm.eua_eur * cm.cf_fuel * ets_fuel)
    sail = THREE["pub_arr_h"] - THREE["pub_dep_h"]
    np.testing.assert_allclose(c.v_kn, np.array(NMS3) / sail)
    expected = [fuel_t_per_h(cm, 12.0, v) * h for v, h in zip(c.v_kn, sail)]
    np.testing.assert_allclose(sea, expected)
    np.testing.assert_allclose(c.berth_fuel_t, cm.sfoc_t_per_mwh * 12.0 * np.array([10.0, 10.0]))


def _three_kwargs(cm):
    legs = [calm_leg(cm, k, nm, e) for k, (nm, e) in enumerate(zip(NMS3, ETS3), start=1)]
    return dict(
        legs=legs,
        stays=[calm_stay(cm, 1), calm_stay(cm, 2)],
        **THREE,
        eua_eur=cm.eua_eur,
        window_tol_h=1.0,
        v_min_kn=10.0,
        v_max_kn=21.8,
        tangents=12,
    )


@pytest.mark.unit
@pytest.mark.parametrize(
    "bad",
    [
        {"window_tol_h": -1.0},
        {"window_tol_h": float("nan")},
        {"v_min_kn": 0.0},
        {"v_min_kn": 22.0},
        {"tangents": 1},
        {"pub_arr_h": THREE["pub_arr_h"][:2]},
    ],
)
def test_schedule_problem_rejects_bad_settings(cm, bad):
    with pytest.raises(ValueError):
        schedule_problem(**{**_three_kwargs(cm), **bad})


@pytest.mark.unit
def test_replaced_problem_is_revalidated(cm):
    prob = schedule_problem(**_three_kwargs(cm))
    assert isinstance(prob.legs, tuple) and isinstance(prob.stays, tuple)
    shorter = dataclasses.replace(prob, min_stay_h=[2.0, 2.0], t_end_h=86.5)
    assert shorter.min_stay_h.dtype == float and shorter.t_end_h == 86.5
    with pytest.raises(ValueError):
        dataclasses.replace(prob, min_stay_h=np.array([2.0]))
    with pytest.raises(ValueError):
        dataclasses.replace(prob, tangents=1)


@pytest.mark.unit
def test_joint_window_conflict_is_named(cm):
    prob = toy_problem(cm, [190.0, 480.0, 200.0], [1.0, 0.5, 1.0], THREE)
    assert schedule_conflict(prob) is None
    bad = dataclasses.replace(prob, min_stay_h=np.array([13.0, 10.0]))  # call 1: at most 12 h
    c = schedule_conflict(bad)
    assert c.events[0] == "T0" and set(c.events) == {"T0", "départ P1", "arrivée P1"}
    assert c.deficit_h == pytest.approx(1.0, abs=1e-9)
    with pytest.raises(
        ScheduleInfeasible, match=r"^horaires incompatibles le long de T0 → .* : il manque 1\.00 h"
    ):
        solve_schedule(bad)
