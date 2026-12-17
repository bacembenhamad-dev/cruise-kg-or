import re

import pandas as pd
import pytest

from cruise.models.dag_check import SCHEDULE_COLUMNS, main
from cruise.models.m2_dag import BRACKET_COLUMNS
from tests.kg_fakes import fake_kg


def _patched(monkeypatch, tmp_path, calm_plan, seen=None):
    fake_kg(monkeypatch)

    def plan(*a, **k):
        if seen is not None:
            seen.extend([*a, *k.values()])
        return calm_plan

    monkeypatch.setattr("cruise.models.schedule.plan_cruise", plan)
    monkeypatch.setattr("cruise.models.dag_check.OUT_DIR", tmp_path)


@pytest.mark.unit
def test_main_prints_the_dag_and_writes_the_csvs(monkeypatch, capsys, tmp_path, calm_plan):
    _patched(monkeypatch, tmp_path, calm_plan)
    main(["calm"])
    out = capsys.readouterr().out
    for line in (
        "M2-DAG : horaires par plus court chemin (rangs) sur le graphe temporel",
        "Rangs = Bellman-Ford",
        "Encadrement E2 (météo figée au point fixe)",
        "Taxe de croisière (€)",
        "Arcs élagués (H_max / W_max) par leg : 0, 0, 0, 0, 0, 0",
    ):
        assert line in out
    assert out.index("Scénario calm") < out.index("Écart PL / coût exact") < out.index("M2-DAG")
    sched = pd.read_csv(tmp_path / "dag_calm_schedule.csv")
    assert list(sched.columns) == SCHEDULE_COLUMNS and len(sched) == 6
    br = pd.read_csv(tmp_path / "dag_calm_bracket.csv")
    assert list(br.columns) == BRACKET_COLUMNS and len(br) == 11


@pytest.mark.unit
def test_main_with_a_high_w_has_negative_arcs(monkeypatch, capsys, tmp_path, calm_plan):
    _patched(monkeypatch, tmp_path, calm_plan)
    main(["calm", "--w", "5000"])
    out = capsys.readouterr().out
    assert "Rangs = Bellman-Ford" in out and "Arcs négatifs : 0" not in out
    assert (tmp_path / "dag_calm_w5000_schedule.csv").exists()


@pytest.mark.unit
def test_main_exits_when_no_slot_is_safe(monkeypatch, capsys, tmp_path, calm_plan):
    _patched(monkeypatch, tmp_path, calm_plan)
    monkeypatch.setattr(
        "cruise.models.dag_check.retimed_slots", lambda *a, **k: lambda k_, t, h: None
    )
    with pytest.raises(SystemExit) as err:
        main(["calm"])
    assert err.value.code == 1 and "M2-DAG : aucun couple de créneaux" in capsys.readouterr().out


@pytest.mark.unit
def test_window_tol_reaches_the_planner(monkeypatch, tmp_path, calm_plan):
    seen = []
    _patched(monkeypatch, tmp_path, calm_plan, seen=seen)
    main(["calm", "--window-tol", "0"])
    assert any(getattr(x, "window_tol_h", None) == 0.0 for x in seen)
    assert (tmp_path / "dag_calm_tol0_schedule.csv").exists()


@pytest.mark.unit
def test_step_min_must_be_positive(monkeypatch, tmp_path, calm_plan):
    _patched(monkeypatch, tmp_path, calm_plan)
    with pytest.raises(SystemExit) as err:
        main(["calm", "--step-min", "0"])
    assert err.value.code == 2


def _value(out, label):
    """The numbers printed after `label :` on its line."""
    line = next(ln for ln in out.splitlines() if ln.startswith(label))
    return [float(x) for x in re.findall(r"-?\d+\.\d+", line.split(":", 1)[1])]


@pytest.mark.unit
def test_main_exits_when_the_chosen_schedule_is_unsafe(monkeypatch, capsys, tmp_path, calm_plan):
    _patched(monkeypatch, tmp_path, calm_plan)
    monkeypatch.setattr("cruise.models.dag_check.unsafe_legs", lambda *a, **k: [1])
    with pytest.raises(SystemExit) as err:
        main(["calm"])
    out = capsys.readouterr().out
    first = calm_plan.problem.legs[0]
    assert err.value.code == 1
    assert "M2-DAG : l'horaire retenu dépasse H_max / W_max aux vitesses réelles" in out
    assert f"leg(s) 1 ({first.a} → {first.b})" in out


@pytest.mark.unit
def test_main_prints_the_tax_inclusive_objective(monkeypatch, capsys, tmp_path, calm_plan):
    _patched(monkeypatch, tmp_path, calm_plan)
    main(["calm", "--window-tol", "2"])
    out = capsys.readouterr().out
    pl_exact, dag_exact = _value(out, "Coût exact PL (€)")[0], _value(out, "Coût exact DAG (€)")[0]
    dag_tax, pl_tax = _value(out, "Taxe de croisière (€)")
    pl_obj, dag_obj = (
        _value(out, "Objectif avec taxe PL (€)")[0],
        _value(out, "Objectif avec taxe DAG (€)")[0],
    )
    gap = _value(out, "Écart avec taxe DAG − PL (€)")[0]
    assert pl_obj == pytest.approx(pl_exact + pl_tax, abs=0.0101)
    assert dag_obj == pytest.approx(dag_exact + dag_tax, abs=0.0101)
    assert gap == pytest.approx(dag_obj - pl_obj, abs=0.0101)
    assert "Coût monétaire" not in out and "valeur à terre" not in out


@pytest.mark.unit
def test_main_splits_the_cost_when_w_is_active(monkeypatch, capsys, tmp_path, calm_plan):
    _patched(monkeypatch, tmp_path, calm_plan)
    main(["calm", "--w", "5000"])
    out = capsys.readouterr().out
    pl_exact, dag_exact = _value(out, "Coût exact PL (€)")[0], _value(out, "Coût exact DAG (€)")[0]
    pl_shore, dag_shore = _value(out, "dont valeur à terre −w·h PL / DAG (€)")
    pl_money, dag_money = _value(out, "Coût monétaire (carburant + ETS + quai) PL / DAG (€)")
    assert pl_shore < 0.0 and dag_shore < 0.0
    assert pl_money == pytest.approx(pl_exact - pl_shore, abs=0.0101)
    assert dag_money == pytest.approx(dag_exact - dag_shore, abs=0.0101)
