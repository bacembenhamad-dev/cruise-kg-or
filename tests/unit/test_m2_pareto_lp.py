from dataclasses import replace

import numpy as np
import pytest

from cruise.models.m2_lp import (
    ScheduleInfeasible,
    ashore_value,
    max_ashore_h,
    solve_schedule,
    value_of_hour,
)
from tests.synthetic import THREE, between_one_sided, toy_problem

TOY = dict(nms=[190.0, 480.0, 200.0], ets=[1.0, 0.5, 1.0], pub=THREE)


def _ashore(sched):
    return float(np.sum(sched.dep_h[1:] - sched.arr_h[:-1]))


@pytest.mark.unit
def test_no_epsilon_leaves_the_lp_unchanged(cm):
    prob = toy_problem(cm, **TOY)
    assert "ashore" not in solve_schedule(prob).marginals


@pytest.mark.unit
def test_slack_epsilon_changes_nothing(cm):
    prob = toy_problem(cm, **TOY, refine=True)
    base = solve_schedule(prob)
    s = solve_schedule(replace(prob, ashore_min_h=_ashore(base) - 1.0))
    assert s.objective_eur == pytest.approx(base.objective_eur, rel=1e-9)
    assert abs(s.marginals["ashore"]) < 1e-6


@pytest.mark.unit
def test_binding_epsilon_sets_the_hours_ashore_and_its_dual_is_the_slope(cm):
    prob = toy_problem(cm, **TOY, refine=True)
    base = solve_schedule(prob)
    p = replace(prob, ashore_min_h=_ashore(base) + 2.0)
    s = solve_schedule(p)
    assert _ashore(s) == pytest.approx(p.ashore_min_h, abs=1e-6)
    assert s.objective_eur > base.objective_eur
    hv = ashore_value(p, s)
    assert hv.row == "ashore" and hv.dual_eur_per_h > 0 and between_one_sided(hv)
    assert value_of_hour(p, s)[-1].row == "ashore"


@pytest.mark.unit
def test_max_ashore_and_an_epsilon_past_it(cm):
    prob = toy_problem(cm, **TOY)
    assert max_ashore_h(prob) == pytest.approx(24.0, abs=1e-6)
    with pytest.raises(
        ScheduleInfeasible,
        match=r"^aucun horaire n'atteint 24\.50 h à terre \(maximum 24\.00 h\)$",
    ):
        solve_schedule(replace(prob, ashore_min_h=24.5))


@pytest.mark.unit
@pytest.mark.parametrize("eps", [-1.0, float("nan")])
def test_bad_epsilon_rejected(cm, eps):
    with pytest.raises(ValueError, match="ashore_min_h"):
        replace(toy_problem(cm, **TOY), ashore_min_h=eps)


@pytest.mark.unit
def test_epsilon_needs_a_call(cm):
    one = toy_problem(
        cm, [190.0], [1.0], dict(pub_dep_h=np.array([0.0]), pub_arr_h=np.array([13.0]))
    )
    with pytest.raises(ValueError, match="ashore_min_h"):
        replace(one, ashore_min_h=0.0)
