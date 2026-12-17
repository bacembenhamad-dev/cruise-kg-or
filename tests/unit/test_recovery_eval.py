from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from cruise.data.distances import load_distance_matrix
from cruise.data.fleet import load_itinerary
from cruise.data.recovery_rules import load_recovery_rules
from cruise.models.dijkstra import NoRoute
from cruise.models.legs import published_times
from cruise.models.m2_dag import retimed_slots, solve_dag, taxes_by_stay, time_graph
from cruise.models.m2_lp import ScheduleInfeasible
from cruise.models.recovery import (
    FEASIBLE,
    INFEASIBLE,
    NOT_EVALUATED,
    Situation,
    base_calls,
    generate_options,
)
from cruise.models.recovery_eval import EvalEnv, evaluate_option, storm_situations
from cruise.weather.sampling import graph_weather
from cruise.weather.snapshot import SnapshotError
from tests.constants import COMPAT_2026, ETS_2026, STAY_TAX_2026
from tests.kg_fakes import fake_itinerary_rules

pytestmark = pytest.mark.unit

_Q6_COLUMNS = ["situation_id", "situation", "trigger", "measure_id", "action", "model_edit", "rank"]


@pytest.fixture(scope="module")
def dm():
    return load_distance_matrix()


@pytest.fixture(scope="module")
def pub_arr(dm, published_legs):
    return published_times(published_legs, dm)[1]


@pytest.fixture(scope="module")
def calls(pub_arr):
    return base_calls(load_itinerary(), float(pub_arr[-1]))


def _rows(situation, measure_id):
    sits, meas = load_recovery_rules()
    by_id = {m.id: m for m in meas}
    s = next(s for s in sits if s.id == situation)
    rows = [
        (s.id, s.name, s.trigger, m, by_id[m].action, by_id[m].model_edit, r)
        for r, m in enumerate(s.measures, start=1)
        if m == measure_id
    ]
    return pd.DataFrame(rows, columns=_Q6_COLUMNS)


def _option(situation, measure_id, calls, dm):
    sit = Situation(situation, 1, "x")
    (opt,) = generate_options(
        sit,
        _rows(situation, measure_id),
        calls,
        dm,
        delays_h=[],
        shorten_h=[],
        substitutes=[],
    )
    return opt


def _env(router, gw, cm, dm, settings, pub_arr, h_max):
    return EvalEnv(router, gw, cm, dm, settings, h_max, 45.0, 3, 0.25, 0.0, 4488.0, pub_arr)


def _ports(option):
    return [c.port_id for c in option.calls]


def test_storm_on_the_mistral_lion_leg(
    router, sea_graph, scen, cm, calm_gw, settings, dm, pub_arr, published_legs
):
    gw = graph_weather(sea_graph, scen["mistral_2025_03"], 40.0)
    sits = storm_situations(
        _env(router, gw, cm, dm, settings, pub_arr, 3.5), published_legs, ETS_2026
    )
    assert sits and all(s.rule_id == "STORM_LEG" for s in sits) and 1 in [s.call for s in sits]
    calm = _env(router, calm_gw, cm, dm, settings, pub_arr, 5.0)
    assert storm_situations(calm, published_legs, ETS_2026) == []


def test_keep_on_calm_matches_the_calm_plan_dag(
    router, calm_gw, cm, settings, calm_plan, dm, pub_arr, calls
):
    keep = _option("STORM_LEG", "KEEP", calls, dm)
    env = _env(router, calm_gw, cm, dm, settings, pub_arr, 5.0)
    res = evaluate_option(keep, env, fake_itinerary_rules(_ports(keep)), COMPAT_2026, closed=())
    prob = replace(calm_plan.problem, shore_value_eur_per_h=np.zeros(5))
    slots = retimed_slots(
        router, calm_gw, cm, calm_plan, ETS_2026, settings, h_max_m=5.0, w_max_kn=45.0
    )
    dag = solve_dag(
        prob,
        time_graph(
            prob,
            slots,
            step_h=0.25,
            taxes=taxes_by_stay(STAY_TAX_2026, calm_plan.problem.stays),
            pax=4488,
        ),
    )
    assert res.status == FEASIBLE
    assert res.total_eur == pytest.approx(dag.cost.total_eur + dag.tax_eur, rel=1e-9)
    assert res.tax_eur == pytest.approx(dag.tax_eur)
    assert res.lateness_h <= 1.0 + 1e-9 and any("LGO" in f for f in res.flags)


def test_skip_on_calm_loses_a_call_and_sails_less(
    router, calm_gw, cm, settings, dm, pub_arr, calls
):
    env = _env(router, calm_gw, cm, dm, settings, pub_arr, 5.0)
    keep = _option("PORT_CLOSED", "KEEP", calls, dm)
    skip = _option("PORT_CLOSED", "SKIP_CALL", calls, dm)
    r_keep = evaluate_option(keep, env, fake_itinerary_rules(_ports(keep)), COMPAT_2026, ())
    r_skip = evaluate_option(skip, env, fake_itinerary_rules(_ports(skip)), COMPAT_2026, ())
    assert r_skip.status == FEASIBLE and r_skip.option.calls_lost == 1 and r_skip.nm < r_keep.nm


def test_a_too_fast_swap_is_infeasible(router, calm_gw, cm, settings, dm, pub_arr, calls):
    env = _env(router, calm_gw, cm, dm, settings, pub_arr, 5.0)
    swap = _option("STORM_LEG", "SWAP_CALLS", calls, dm)
    res = evaluate_option(swap, env, fake_itinerary_rules(_ports(swap)), COMPAT_2026, ())
    assert res.status == INFEASIBLE
    assert "trajet 1 (MRS → LGO)" in res.reason and "fenêtres" in res.reason
    assert not res.reason.startswith(("horaire impossible", "horaire hors limites"))


def test_a_zero_sail_time_is_infeasible(router, calm_gw, cm, settings, dm, pub_arr, calls):
    env = _env(router, calm_gw, cm, dm, settings, pub_arr, 5.0)
    keep = _option("STORM_LEG", "KEEP", calls, dm)
    bad = replace(keep, calls=(replace(keep.calls[0], dep_h=keep.calls[1].arr_h), *keep.calls[1:]))
    res = evaluate_option(bad, env, fake_itinerary_rules(_ports(bad)), COMPAT_2026, ())
    assert res.status == INFEASIBLE
    assert res.reason == (
        "horaire impossible : durée de navigation nulle ou négative sur le leg "
        f"{bad.calls[0].port_id} → {bad.calls[1].port_id}"
    )


def _boom(*_, **__):
    raise AssertionError("plan_cruise must not run")


def _raise(exc):
    def f(*_, **__):
        raise exc

    return f


def test_hard_compliance_is_not_evaluated(
    monkeypatch, router, calm_gw, cm, settings, dm, pub_arr, calls
):
    monkeypatch.setattr("cruise.models.recovery_eval.plan_cruise", _boom)
    env = _env(router, calm_gw, cm, dm, settings, pub_arr, 5.0)
    keep = _option("STORM_LEG", "KEEP", calls, dm)
    res = evaluate_option(
        keep, env, fake_itinerary_rules(_ports(keep)), COMPAT_2026, closed={"BCN"}
    )
    assert (res.status, res.reason) == (INFEASIBLE, "port fermé : BCN")


def test_no_route_and_snapshot_errors_become_statuses(
    monkeypatch, router, calm_gw, cm, settings, dm, pub_arr, calls
):
    env = _env(router, calm_gw, cm, dm, settings, pub_arr, 5.0)
    keep = _option("STORM_LEG", "KEEP", calls, dm)
    rules = fake_itinerary_rules(_ports(keep))
    monkeypatch.setattr("cruise.models.recovery_eval.plan_cruise", _raise(NoRoute("pas de route")))
    res = evaluate_option(keep, env, rules, COMPAT_2026, ())
    assert (res.status, res.reason) == (INFEASIBLE, "pas de route")
    monkeypatch.setattr(
        "cruise.models.recovery_eval.plan_cruise", _raise(ScheduleInfeasible("M2 vide"))
    )
    assert evaluate_option(keep, env, rules, COMPAT_2026, ()).status == INFEASIBLE
    monkeypatch.setattr("cruise.models.recovery_eval.plan_cruise", _raise(SnapshotError("h 200")))
    r = evaluate_option(keep, env, rules, COMPAT_2026, ())
    assert r.status == NOT_EVALUATED and "fenêtre du scénario" in r.reason


@pytest.mark.parametrize("step", ["time_graph", "retime_chosen"])
@pytest.mark.parametrize(
    ("exc", "status", "text"),
    [
        (SnapshotError("h 200"), NOT_EVALUATED, "fenêtre du scénario"),
        (ScheduleInfeasible("M2-DAG vide"), INFEASIBLE, "M2-DAG vide"),
    ],
)
def test_dag_step_errors_become_statuses(
    monkeypatch, step, exc, status, text, router, calm_gw, cm, settings, dm, pub_arr, calls
):
    env = _env(router, calm_gw, cm, dm, settings, pub_arr, 5.0)
    keep = _option("STORM_LEG", "KEEP", calls, dm)
    monkeypatch.setattr(f"cruise.models.recovery_eval.{step}", _raise(exc))
    res = evaluate_option(keep, env, fake_itinerary_rules(_ports(keep)), COMPAT_2026, ())
    assert res.status == status and text in res.reason
