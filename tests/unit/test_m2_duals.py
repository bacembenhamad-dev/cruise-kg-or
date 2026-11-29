import dataclasses
import math

import numpy as np
import pytest

from cruise.models.m2_lp import active_duals, solve_schedule, value_of_hour
from tests.synthetic import THREE, TWO, between_one_sided, toy_problem

NMS3 = (189.0, 487.0, 188.0)
ETS3 = (1.0, 0.5, 0.5)
FAMILIES = ("arr_lo_", "arr_hi_", "dep_lo_", "dep_hi_", "vmax_", "vmin_")
CASES = {  # nms, ets, timetable, window tol (h), tangents
    "three_tol1": (NMS3, ETS3, THREE, 1.0, 12),  # arr_hi_1, dep_hi_1 bind (degenerate)
    "three_tol0": (NMS3, ETS3, THREE, 0.0, 12),  # every window binds
    "three_early": ((150.0, 560.0, 188.0), ETS3, THREE, 1.0, 12),  # arr_lo_1, dep_lo_1 bind
    "two_tol5": ((200.0, 200.0), (0.0, 1.0), TWO, 5.0, 40),  # nothing binds
    "two_vmax": ((250.0, 300.0), (0.0, 1.0), TWO, 5.0, 12),  # vmax_1 binds
    "two_vmin": ((120.0, 120.0), (0.0, 0.0), TWO, 5.0, 12),  # vmin_1, vmin_2 bind
}


def _solved(cm, case):
    nms, ets, pub, tol, tangents = CASES[case]
    prob = toy_problem(cm, nms, ets, pub, tol=tol, tangents=tangents)
    return prob, solve_schedule(prob)


@pytest.mark.unit
@pytest.mark.parametrize("case", ["three_tol1", "two_tol5"])
def test_duals_lie_between_one_sided_differences(cm, case):
    if case == "three_tol1":
        prob = toy_problem(cm, (189.0, 487.0, 188.0), (1.0, 0.5, 0.5), THREE)
    else:
        prob = toy_problem(cm, (200.0, 200.0), (0.0, 1.0), TWO, tol=5.0, tangents=40)
    values = value_of_hour(prob, solve_schedule(prob))
    assert [v.row for v in values] == [f"stay_{i}" for i in range(1, len(prob.legs))] + ["t_end"]
    assert all(between_one_sided(v) for v in values)


@pytest.mark.unit
@pytest.mark.parametrize("case", ["three_tol1", "two_tol5"])
def test_stay_values_are_non_negative(cm, case):
    prob, s = _solved(cm, case)
    stays = [v for v in value_of_hour(prob, s) if v.row.startswith("stay_")]
    assert stays and all(v.dual_eur_per_h >= -1e-9 for v in stays)


@pytest.mark.unit
def test_slack_stay_has_zero_value(cm):
    # tol 1: the windows already force D_1 - A_1 >= dep_lo - arr_hi = 22.33 - 14.33 = 8 h
    prob = toy_problem(cm, (200.0, 200.0), (1.0, 1.0), TWO)
    prob = dataclasses.replace(prob, min_stay_h=np.array([2.0]))
    (stay, _) = value_of_hour(prob, solve_schedule(prob))
    assert stay.row == "stay_1"
    assert stay.dual_eur_per_h == pytest.approx(0.0, abs=1e-6)
    assert stay.plus_eur_per_h == pytest.approx(0.0, abs=1e-6)
    assert stay.minus_eur_per_h == pytest.approx(0.0, abs=1e-6)


@pytest.mark.unit
def test_one_more_cruise_hour_saves_money_near_15_kn(cm):
    """TWO (tol 5) sails 400 nm in about 26.7 h, near 15 kn.

    One more cruise hour lets the legs sail slower; the propulsion saving per hour,
    (n−1)·k·ρ̄·vⁿ in power terms, exceeds the extra hotel hour P_h above
    v = (P_h/((n−1)·k))^(1/n) ≈ 12.2 kn [C], so the t_end value is a saving (> 0).
    """
    prob, s = _solved(cm, "two_tol5")
    (t_end,) = [v for v in value_of_hour(prob, s) if v.row == "t_end"]
    assert t_end.dual_eur_per_h > 0


@pytest.mark.unit
def test_value_of_hour_follows_its_definition(cm):
    """THREE (tol 1): each slope is its own re-solve, and stay_1 sits on a kink.

    A_1 = 14 and D_1 = 24 sit on their upper bounds, so a longer minimum stay must pull A_1
    earlier (leg 1 faster) while a shorter one lets D_1 leave earlier (leg 2 slower): two
    different hours, so the hour bought costs more than the hour given back saves.
    """
    prob, s = _solved(cm, "three_tol1")
    d = 1e-3

    def cost(**kw):
        return solve_schedule(dataclasses.replace(prob, **kw)).objective_eur

    stay_1, _, t_end = value_of_hour(prob, s, delta_h=d)
    obj = s.objective_eur
    ms = prob.min_stay_h
    up, down = (cost(min_stay_h=ms + np.array([x, 0.0])) for x in (d, -d))
    assert stay_1.plus_eur_per_h == pytest.approx((up - obj) / d, abs=1e-6)
    assert stay_1.minus_eur_per_h == pytest.approx((obj - down) / d, abs=1e-6)
    assert stay_1.plus_eur_per_h > stay_1.minus_eur_per_h + 50.0
    up, down = (cost(t_end_h=prob.t_end_h + x) for x in (d, -d))
    assert t_end.plus_eur_per_h == pytest.approx((obj - up) / d, abs=1e-6)
    assert t_end.minus_eur_per_h == pytest.approx((down - obj) / d, abs=1e-6)


def _bracketed(hv) -> bool:
    """Dual between the one-sided slopes; a NaN is allowed only on the tightened side.

    The LP cost is convex in a row's rhs b, so with the tightened slope gone the dual still
    sits at or above the relaxed one.
    """
    if math.isnan(hv.plus_eur_per_h):
        return False
    if math.isnan(hv.minus_eur_per_h):
        lo = hv.plus_eur_per_h
        return hv.dual_eur_per_h >= lo - 0.02 * abs(lo) - 1e-6
    return between_one_sided(hv)


@pytest.mark.unit
@pytest.mark.parametrize("case", CASES)
def test_active_duals_list_only_window_and_speed_rows(cm, case):
    prob, s = _solved(cm, case)
    rows = active_duals(prob, s)
    names = [r.row for r in rows]
    assert all(n.startswith(FAMILIES) for n in names)
    forbidden = ("dep_0", "tan_", "leg_", "t_end", "stay_")
    assert not any(n.startswith(forbidden) for n in names)
    assert all(_bracketed(r) for r in rows)


def _binding(prob, s, tol=1e-6):
    """Six-family rows whose hour sits on its bound, in the LP's row order."""
    nm = np.array([leg.nm for leg in prob.legs])
    families = [
        ("vmax", s.sail_h, nm / prob.v_max_kn),
        ("vmin", s.sail_h, nm / prob.v_min_kn),
        ("arr_lo", s.arr_h[:-1], prob.arr_lo_h),
        ("arr_hi", s.arr_h[:-1], prob.arr_hi_h),
        ("dep_lo", s.dep_h[1:], prob.dep_lo_h),
        ("dep_hi", s.dep_h[1:], prob.dep_hi_h),
    ]
    return [
        f"{fam}_{k}"
        for fam, hours, bounds in families
        for k, (h, b) in enumerate(zip(hours, bounds), start=1)
        if abs(h - b) <= tol * max(1.0, abs(b))
    ]


@pytest.mark.unit
@pytest.mark.parametrize("case", CASES)
def test_active_duals_are_exactly_the_binding_rows(cm, case):
    prob, s = _solved(cm, case)
    assert [r.row for r in active_duals(prob, s)] == _binding(prob, s)


@pytest.mark.unit
def test_degenerate_vertex_lists_both_windows_by_slack(cm):
    """THREE (tol 1): A_1 = 14 and D_1 = 24 sit on arr_hi_1, dep_hi_1 and stay_1 at once.

    HiGHS returns one subgradient there, so one of the two window marginals is 0 (pinned by
    uv.lock); both rows are still listed because they bind, and each dual lies between its
    one-sided slopes.
    """
    prob, s = _solved(cm, "three_tol1")
    assert s.arr_h[0] == pytest.approx(14.0) and s.dep_h[1] == pytest.approx(24.0)
    rows = {r.row: r for r in active_duals(prob, s)}
    assert {"arr_hi_1", "dep_hi_1"} <= set(rows)
    duals = [rows[n].dual_eur_per_h for n in ("arr_hi_1", "dep_hi_1")]
    assert min(abs(d) for d in duals) < 1e-9
    assert all(_bracketed(r) for r in rows.values())


@pytest.mark.unit
def test_relaxing_arr_hi_1_alone_saves_nothing(cm):
    """The kink of the Task 3 review: arr_hi_1 relaxed alone leaves D_1 on dep_hi_1."""
    prob, s = _solved(cm, "three_tol1")
    (arr_hi,) = [r for r in active_duals(prob, s) if r.row == "arr_hi_1"]
    assert arr_hi.plus_eur_per_h == pytest.approx(0.0, abs=1e-6)
    assert arr_hi.minus_eur_per_h > 1.0


@pytest.mark.unit
def test_tightening_a_point_window_is_infeasible(cm):
    """tol 0: A_1 = 13 is pinned by arr_lo_1 and arr_hi_1, so tightening either gives NaN."""
    prob, s = _solved(cm, "three_tol0")
    rows = {r.row: r for r in active_duals(prob, s)}
    for name in ("arr_lo_1", "arr_hi_1", "dep_lo_1", "dep_hi_1"):
        assert math.isnan(rows[name].minus_eur_per_h)
        assert math.isfinite(rows[name].plus_eur_per_h)


def _window_cost(prob, field, i, shift):
    """Objective of `prob` re-solved with prob.<field>[i] moved by `shift` h."""
    hours = getattr(prob, field).copy()
    hours[i] += shift
    return solve_schedule(dataclasses.replace(prob, **{field: hours})).objective_eur


@pytest.mark.unit
@pytest.mark.parametrize("case", ["three_tol1", "three_early"])
def test_rhs_shift_moves_the_named_window(cm, case):
    """Relaxing arr_hi/dep_hi raises the bound, relaxing arr_lo/dep_lo lowers it (rhs -lo)."""
    prob, s = _solved(cm, case)
    d = 1e-3
    field = {"arr_lo": "arr_lo_h", "arr_hi": "arr_hi_h", "dep_lo": "dep_lo_h", "dep_hi": "dep_hi_h"}
    windows = [r for r in active_duals(prob, s, delta_h=d) if r.row[:6] in field]
    assert windows
    for r in windows:
        fam, i = r.row[:6], int(r.row[7:]) - 1
        relax = d if fam.endswith("_hi") else -d
        up = _window_cost(prob, field[fam], i, relax)
        down = _window_cost(prob, field[fam], i, -relax)
        assert r.plus_eur_per_h == pytest.approx((s.objective_eur - up) / d, abs=1e-6)
        assert r.minus_eur_per_h == pytest.approx((down - s.objective_eur) / d, abs=1e-6)


@pytest.mark.unit
@pytest.mark.parametrize("case", ["two_vmax", "two_vmin"])
def test_relaxed_speed_limit_saves_money(cm, case):
    """two_vmax: the ETS-free leg 1 sprints at v_max to give the ETS leg time. two_vmin: both
    legs crawl at v_min, so the spare hours sit at berth, which pays ETS and the sea does not."""
    prob, s = _solved(cm, case)
    rows = active_duals(prob, s)
    assert rows and all(r.row.startswith(("vmax_", "vmin_")) for r in rows)
    for r in rows:
        assert r.plus_eur_per_h > 1.0
        assert between_one_sided(r)


def _refined(cm, case):
    nms, ets, pub, tol, _ = CASES[case]
    prob = toy_problem(cm, nms, ets, pub, tol=tol, refine=True)
    return prob, solve_schedule(prob)


@pytest.mark.unit
@pytest.mark.parametrize("case", ["two_tol5", "three_early"])
def test_refined_duals_match_a_fine_grid(cm, case):
    """R7: J = 12 plus a tangent at each optimum gives the stay and t_end duals of J = 400.

    At J = 12 the LP slope of f_k is the slope of the nearest tangent, off to first order.
    """
    prob, s = _refined(cm, case)
    nms, ets, pub, tol, _ = CASES[case]
    fine = toy_problem(cm, nms, ets, pub, tol=tol, tangents=400)
    pairs = zip(value_of_hour(prob, s), value_of_hour(fine, solve_schedule(fine)), strict=True)
    for r, f in pairs:
        assert r.row == f.row
        for got, want in (
            (r.dual_eur_per_h, f.dual_eur_per_h),
            (r.plus_eur_per_h, f.plus_eur_per_h),
            (r.minus_eur_per_h, f.minus_eur_per_h),
        ):
            assert got == pytest.approx(want, rel=0.01, abs=1e-6), (r, f)


def _hour_bracketed(hv) -> bool:
    """Dual between the one-sided slopes; a stay whose longer minimum is infeasible (plus NaN,
    as at tol 0 where every hour is pinned) needs the dual at or above the shorter-stay slope,
    the LP cost being convex in the minimum stay."""
    if hv.row.startswith("stay_") and math.isnan(hv.plus_eur_per_h):
        lo = hv.minus_eur_per_h
        return hv.dual_eur_per_h >= lo - 0.02 * abs(lo) - 1e-6
    return between_one_sided(hv)


@pytest.mark.unit
@pytest.mark.parametrize("case", CASES)
def test_refined_duals_lie_between_one_sided_differences(cm, case):
    prob, s = _refined(cm, case)
    assert all(_hour_bracketed(v) for v in value_of_hour(prob, s))
    assert all(_bracketed(r) for r in active_duals(prob, s))


@pytest.mark.unit
def test_refined_resolves_reuse_the_base_tangents(cm):
    """R7: a ±δ re-solve keeps the refined tangent set, so the LP value stays one convex
    piecewise-linear function of the rhs and the dual lies between its one-sided slopes."""
    prob, s = _refined(cm, "three_tol1")
    d = 1e-3
    *_, t_end = value_of_hour(prob, s, delta_h=d)
    up = solve_schedule(dataclasses.replace(prob, t_end_h=prob.t_end_h + d), taus=s.taus)
    assert t_end.plus_eur_per_h == pytest.approx((s.objective_eur - up.objective_eur) / d, abs=1e-6)
    row = {r.row: r for r in active_duals(prob, s, delta_h=d)}["arr_hi_1"]
    hours = prob.arr_hi_h.copy()
    hours[0] += d
    relaxed = solve_schedule(dataclasses.replace(prob, arr_hi_h=hours), taus=s.taus)
    assert row.plus_eur_per_h == pytest.approx(
        (s.objective_eur - relaxed.objective_eur) / d, abs=1e-6
    )


@pytest.mark.unit
@pytest.mark.parametrize("delta", [0.0, -1e-3, float("nan")])
def test_bad_delta_is_rejected(cm, delta):
    prob, s = _solved(cm, "three_tol1")
    with pytest.raises(ValueError):
        value_of_hour(prob, s, delta_h=delta)
    with pytest.raises(ValueError):
        active_duals(prob, s, delta_h=delta)


@pytest.mark.unit
def test_negative_slack_tolerance_is_rejected(cm):
    prob, s = _solved(cm, "three_tol1")
    with pytest.raises(ValueError):
        active_duals(prob, s, tol=-1e-6)
