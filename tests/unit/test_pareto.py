from dataclasses import replace

import numpy as np
import pytest

from cruise.models.dijkstra import NoRoute
from cruise.models.m2_lp import evaluate_schedule, solve_schedule
from cruise.models.pareto import (
    COMFORT_COLUMNS,
    PARETO_COLUMNS,
    comfort_front,
    comfort_table,
    pareto_front,
    pareto_table,
    retime_routes,
)
from tests.synthetic import THREE, between_one_sided, toy_problem

TOY = dict(nms=[190.0, 480.0, 200.0], ets=[1.0, 0.5, 1.0], pub=THREE)


def _check_front(front, base_cost):
    costs = [p.cost.total_eur for p in front]
    slopes = [p.slope.dual_eur_per_h for p in front]
    assert costs[0] == pytest.approx(
        base_cost, rel=1e-7
    )  # refined optimum, possibly another vertex
    assert all(b >= a - 1e-6 * abs(a) for a, b in zip(costs, costs[1:]))  # §9.2: front monotone
    assert all(s >= -1e-6 for s in slopes)
    assert all(b >= a - 0.02 * abs(a) - 1.0 for a, b in zip(slopes, slopes[1:]))  # convex value
    assert all(p.cost.ashore_h >= p.epsilon_h - 1e-6 for p in front)


@pytest.mark.unit
def test_toy_front_runs_from_the_cheapest_to_the_maximum_hours_ashore(cm):
    prob = toy_problem(cm, **TOY, refine=True)
    base = solve_schedule(prob)
    front = pareto_front(prob, base, points=5)
    assert len(front) == 5 and front[-1].cost.ashore_h >= 24.0 - 1e-5
    _check_front(front, evaluate_schedule(prob, dep_h=base.dep_h, arr_h=base.arr_h).total_eur)
    assert all(between_one_sided(p.slope) for p in front[1:-1])


@pytest.mark.unit
def test_zero_tolerance_gives_a_one_point_front(cm):  # Review Focus 1
    prob = toy_problem(cm, **TOY, tol=0.0, refine=True)
    assert len(pareto_front(prob, solve_schedule(prob), points=5)) == 1


@pytest.mark.unit
def test_front_rejects_bad_arguments(cm):
    prob = toy_problem(cm, **TOY)
    base = solve_schedule(prob)
    with pytest.raises(ValueError, match="points"):
        pareto_front(prob, base, points=1)
    with pytest.raises(ValueError, match="ashore_min_h"):
        pareto_front(replace(prob, ashore_min_h=20.0), base)


@pytest.mark.unit
def test_calm_cruise_front_and_table(calm_plan, router, calm_gw, cm):
    front = pareto_front(calm_plan.problem, calm_plan.schedule, points=6)
    _check_front(front, calm_plan.optimised.total_eur)
    routes = [
        retime_routes(
            router, calm_gw, cm, p.problem, calm_plan.routes, p.schedule, h_max_m=5.0, w_max_kn=45.0
        )
        for p in front
    ]
    t = pareto_table(front, routes)
    assert list(t.columns) == PARETO_COLUMNS and len(t) == 6
    assert t["Écart au moins cher (€)"].iloc[0] == 0.0 and t["Dans les limites"].all()


@pytest.mark.unit
def test_comfort_front_reports_the_values_without_a_plan(calm_plan):
    def plan_at(h):
        if h < 4.0:
            raise NoRoute("x")
        return calm_plan

    pts = comfort_front(plan_at, [3.5, 5.0, 4.0])
    assert [p.h_max_m for p in pts] == [5.0, 4.0, 3.5]
    assert pts[2].plan is None and pts[2].failure == "aucune route M1 : x"
    t = comfort_table(pts)
    assert list(t.columns) == COMFORT_COLUMNS and list(t["Statut"]) == [
        "ok",
        "ok",
        "aucune route M1 : x",
    ]
    assert t["Écart au moins contraint (€)"].iloc[1] == 0.0 and np.isnan(
        t["Coût total (€)"].iloc[2]
    )


@pytest.mark.unit
@pytest.mark.parametrize("bad", [[5.0, 0.0], [5.0, float("nan")], [5.0, 5.0]])
def test_comfort_front_rejects_bad_values(calm_plan, bad):
    with pytest.raises(ValueError):
        comfort_front(lambda h: calm_plan, bad)


FRONT_TITLE = "Front ε : coût total vs heures à terre (routes du plan de base, re-chronométrées)"
COMFORT_TITLE = (
    "Front confort : coût total vs Hs max autorisée (point fixe M1 ↔ M2 complet à chaque valeur)"
)
SEED_MSG = "scénario calm ou navire absent du graphe : lancer make seed"


def _pareto_main(monkeypatch, tmp_path, plan_cruise, argv, save_run=None):
    """Run pareto.main with the knowledge graph faked as in the m2 main tests, `plan_cruise`
    in place of the fixed point and the CSVs written to `tmp_path`; return the records given
    to the faked save_run (or to `save_run` when given)."""
    import pandas as pd

    from cruise.models import pareto
    from tests.constants import BERTH_2026, ETS_2026, KG_RULES, LEGS

    class _Driver:
        def close(self):
            pass

    ets = pd.DataFrame(
        [(k, a, b, ETS_2026[k]) for k, (a, b) in enumerate(LEGS, start=1)],
        columns=["seq", "dep", "arr", "ets_factor"],
    )
    saved = []
    monkeypatch.setattr("cruise.kg.driver.get_driver", _Driver)
    monkeypatch.setattr("cruise.kg.queries.leg_ets_factors", lambda *a: ets)
    monkeypatch.setattr("cruise.kg.queries.routing_rules", lambda *a: KG_RULES)
    monkeypatch.setattr("cruise.kg.queries.berth_rules", lambda *a: BERTH_2026)
    monkeypatch.setattr("cruise.models.schedule.plan_cruise", plan_cruise)
    monkeypatch.setattr(
        "cruise.kg.runs.save_run",
        save_run or (lambda driver, rec, imo, zones: saved.append(rec)),
    )
    monkeypatch.setattr(pareto, "OUT_DIR", tmp_path)
    pareto.main(argv)
    return saved


@pytest.mark.unit
def test_pareto_main_prints_the_front_and_writes_the_csv(monkeypatch, capsys, tmp_path, calm_plan):
    import pandas as pd

    saved = _pareto_main(
        monkeypatch, tmp_path, lambda *a, **k: calm_plan, ["calm", "--points", "4"]
    )
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert lines[0].startswith("Scénario calm : ")
    assert any(ln.startswith("Point fixe M1 ↔ M2 :") for ln in lines)
    i = lines.index(FRONT_TITLE)
    assert all(col in lines[i + 1] for col in PARETO_COLUMNS)
    assert "Front confort" not in out and "Run enregistré" not in out
    front = pd.read_csv(tmp_path / "pareto_calm_front.csv")
    assert list(front.columns) == PARETO_COLUMNS and len(front) == 4
    assert front["Coût total (€)"].iloc[0] == pytest.approx(calm_plan.optimised.total_eur, rel=1e-7)
    assert str(tmp_path / "pareto_calm_front.csv") in lines
    assert not (tmp_path / "pareto_calm_comfort.csv").exists()
    assert saved == []


@pytest.mark.unit
def test_pareto_main_save_saves_each_point(monkeypatch, capsys, tmp_path, calm_plan):
    import re

    saved = _pareto_main(
        monkeypatch, tmp_path, lambda *a, **k: calm_plan, ["calm", "--points", "3", "--save"]
    )
    ids = [rec.run_id for rec in saved]
    assert len(saved) == 3 and len(set(ids)) == 3
    assert all(rec.kind == "pareto" and rec.scenario_id == "calm" for rec in saved)
    assert all(
        re.fullmatch(r"MSC-MERAVIGLIA-2026-07-20:pareto:m2_calm:eps\d+\.\d\d", rid) for rid in ids
    )
    eps = [rec.params["ashore_min_h"] for rec in saved]
    assert eps == sorted(eps) and eps[0] == pytest.approx(49.0)
    assert all(rec.totals["ashore_h"] >= e - 1e-6 for rec, e in zip(saved, eps, strict=True))
    assert all("ashore" in rec.duals and "t_end" in rec.duals for rec in saved)
    assert all(rec.converged == calm_plan.converged for rec in saved)
    lines = capsys.readouterr().out.splitlines()
    assert [ln for ln in lines if ln.startswith("Run enregistré")] == [
        f"Run enregistré dans le graphe : {rid}" for rid in ids
    ]


@pytest.mark.unit
def test_pareto_main_comfort(monkeypatch, capsys, tmp_path, calm_plan):
    import pandas as pd

    from cruise.models.m1 import _printable
    from cruise.models.pareto import ComfortPoint

    _pareto_main(
        monkeypatch, tmp_path, lambda *a, **k: calm_plan, ["calm", "--comfort", "--points", "2"]
    )
    out = capsys.readouterr().out
    assert out.index(FRONT_TITLE) < out.index(COMFORT_TITLE)
    expected = comfort_table([ComfortPoint(h, calm_plan, None) for h in (5.0, 4.5, 4.0, 3.5)])
    assert f"{COMFORT_TITLE}\n{_printable(expected).to_string(index=False)}\n" in out
    comfort = pd.read_csv(tmp_path / "pareto_calm_comfort.csv")
    assert list(comfort.columns) == COMFORT_COLUMNS and len(comfort) == 4
    assert comfort["Hs max autorisée (m)"].tolist() == [5.0, 4.5, 4.0, 3.5]
    assert len(pd.read_csv(tmp_path / "pareto_calm_front.csv")) == 2


@pytest.mark.unit
def test_pareto_main_comfort_save_saves_each_plan(monkeypatch, capsys, tmp_path, calm_plan):
    """A comfort plan is saved under the id `m2 --h-max H --save` gives (none at H_safe); a
    value without a plan is not saved."""

    def plan_cruise(*args, h_max_m, **kwargs):
        if h_max_m < 4.0:
            raise NoRoute("x")
        return calm_plan

    saved = _pareto_main(
        monkeypatch, tmp_path, plan_cruise, ["calm", "--comfort", "--points", "2", "--save"]
    )
    assert [rec.kind for rec in saved] == ["pareto"] * 2 + ["optimised"] * 3
    comfort = saved[2:]
    assert [rec.run_id for rec in comfort] == [
        "MSC-MERAVIGLIA-2026-07-20:optimised:m2_calm",
        "MSC-MERAVIGLIA-2026-07-20:optimised:m2_calm_hmax4.5",
        "MSC-MERAVIGLIA-2026-07-20:optimised:m2_calm_hmax4",
    ]
    assert [rec.params["h_max_m"] for rec in comfort] == [5.0, 4.5, 4.0]
    assert all(rec.params["ashore_min_h"] is None for rec in comfort)
    out = capsys.readouterr().out
    assert "aucune route M1 : x" in out
    assert out.count("Run enregistré dans le graphe : ") == 5


@pytest.mark.unit
def test_pareto_main_save_refused_exits_1(monkeypatch, capsys, tmp_path, calm_plan):
    def refuse(driver, rec, imo, zones):
        raise ValueError(SEED_MSG)

    with pytest.raises(SystemExit) as stop:
        _pareto_main(
            monkeypatch,
            tmp_path,
            lambda *a, **k: calm_plan,
            ["calm", "--points", "2", "--save"],
            save_run=refuse,
        )
    assert stop.value.code == 1
    out = capsys.readouterr().out
    assert out.splitlines()[-1] == SEED_MSG and "Run enregistré" not in out


@pytest.mark.unit
def test_pareto_main_rejects_fewer_than_two_points(capsys):
    from cruise.models import pareto

    with pytest.raises(SystemExit) as stop:
        pareto.main(["calm", "--points", "1"])
    assert stop.value.code == 2
    assert "--points" in capsys.readouterr().err
