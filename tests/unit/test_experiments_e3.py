import numpy as np
import pytest

from cruise.experiments import e3
from cruise.experiments.e3 import storm_tables, sweep_table
from cruise.models.pareto import ComfortPoint
from cruise.models.recover import RecoveryRun, SolvedSituation
from cruise.models.recovery import FEASIBLE, INFEASIBLE, Option, Situation
from tests.recovery_fakes import fake_result

pytestmark = pytest.mark.unit


_SIT = Situation("STORM_LEG", 1, "d")


def _option(label, calls=()):
    return Option("o1", _SIT, "M", "edit", label, tuple(calls), (), 0, 0)


def test_e3_choice_row_from_chosen_option():
    chosen = fake_result(_option("SHORTEN_STAY 4 h"), FEASIBLE, total=640913.66)
    run = RecoveryRun(
        calls=[], found=[], solved=[SolvedSituation(_SIT, "BCN", (), [chosen], chosen)]
    )
    t = storm_tables(run)
    assert t["choice"].loc[0, "Mesure choisie"].startswith("SHORTEN_STAY")
    assert t["choice"].loc[0, "Coût total (€)"] == pytest.approx(640913.66)
    assert t["choice"].loc[0, "Retard max (h)"] == chosen.lateness_h
    assert list(t["options"]["Situation"]) == ["STORM_LEG"]
    assert list(t["options"]["Choix"]) == ["✓"]


def test_e3_no_feasible_option_is_a_row():
    bad = fake_result(_option("KEEP"), INFEASIBLE)
    run = RecoveryRun(calls=[], found=[], solved=[SolvedSituation(_SIT, "BCN", (), [bad], None)])
    row = storm_tables(run)["choice"].iloc[0]
    assert row["Mesure choisie"] == "aucune option faisable" and np.isnan(row["Coût total (€)"])


def test_e3_no_solved_situation_gives_empty_tables():
    t = storm_tables(RecoveryRun(calls=[], found=[], solved=[]))
    assert t["options"].empty and t["choice"].empty
    assert list(t["choice"].columns)[0] == "Situation"


def test_e3_sweep_records_failures(calm_plan):
    pts = [ComfortPoint(5.0, calm_plan, ""), ComfortPoint(3.5, None, "aucune route MRS → BCN")]
    df = sweep_table(pts)
    assert list(df["Statut"]) == ["faisable", "aucune route MRS → BCN"]


def _env(calm_ctx):
    from cruise.config import load_config
    from tests.experiment_fakes import FakeEnv

    cfg = load_config()
    storm = cfg["experiments"]["storm_scenario"]
    return cfg, FakeEnv(cfg, {(storm, 5.0): calm_ctx, (storm, 4.0): calm_ctx}, {}, driver=object())


def _patch(monkeypatch, calm_plan, run):
    seen = {}

    def fake_recover(c, driver, *, closed, situations, **kw):
        seen.update(h=c.h_max_m, closed=closed, situations=situations)
        return run

    monkeypatch.setattr(e3, "recover_run", fake_recover)
    monkeypatch.setattr(
        e3,
        "comfort_front",
        lambda plan_at, hs: [ComfortPoint(float(h), calm_plan, None) for h in hs],
    )
    return seen


def test_e3_run_shapes(calm_ctx, calm_plan, monkeypatch):
    cfg, env = _env(calm_ctx)
    chosen = fake_result(_option("SHORTEN_STAY 4 h", calm_ctx.calls), FEASIBLE, total=1.0)
    run = RecoveryRun(calm_ctx.calls, [], [SolvedSituation(_SIT, "BCN", [], [chosen], chosen)])
    seen = _patch(monkeypatch, calm_plan, run)
    r = e3.run(env)
    assert (r.name, r.title) == ("E3", "Tempête — rejeu Mistral 28–31/03/2025")
    assert set(r.tables) == {"options", "choice", "h_max_sweep"}
    assert set(r.figures) == {"routes"}
    assert r.figures["routes"].layout.title.text == (
        "E3 — Tempête (Mistral rejoué) : route publiée et mesure retenue"
    )
    assert [t.name for t in r.figures["routes"].data[1:3]] == ["Publié", "Option choisie"]
    assert seen["closed"] == [] and seen["situations"] == ["STORM_LEG"]
    assert list(r.tables["h_max_sweep"]["Hs max autorisée (m)"]) == sorted(
        cfg["experiments"]["h_max_sweep_m"], reverse=True
    )
    assert r.notes[0].startswith("Hypothèse : ")
    assert any(n.startswith("Conclusion légitime : ") for n in r.notes)
    assert any("[H]" in n for n in r.notes) and any("rejeu" in n for n in r.notes)
    assert not any("(s)" in c or "solve" in c.lower() for t in r.tables.values() for c in t.columns)


def test_e3_run_without_chosen_option_shows_published_only(calm_ctx, calm_plan, monkeypatch):
    _, env = _env(calm_ctx)
    bad = fake_result(_option("KEEP"), INFEASIBLE)
    run = RecoveryRun(calm_ctx.calls, [], [SolvedSituation(_SIT, "BCN", [], [bad], None)])
    _patch(monkeypatch, calm_plan, run)
    r = e3.run(env)
    assert r.tables["choice"].loc[0, "Mesure choisie"] == "aucune option faisable"
    assert [t.name for t in r.figures["routes"].data[1:-1]] == ["Publié"]
    assert any("Aucune option faisable" in n for n in r.notes)


def test_e3_run_without_storm_situation(calm_ctx, calm_plan, monkeypatch):
    _, env = _env(calm_ctx)
    _patch(monkeypatch, calm_plan, RecoveryRun(calm_ctx.calls, [], []))
    r = e3.run(env)
    assert r.tables["choice"].empty and len(r.tables["h_max_sweep"]) > 0
    assert any("Aucune situation" in n for n in r.notes)


def test_e3_sweep_snapshot_error_is_a_row(calm_ctx, calm_plan, monkeypatch):
    from cruise.weather.snapshot import SnapshotError

    _, env = _env(calm_ctx)
    monkeypatch.setattr(e3, "recover_run", lambda *a, **k: RecoveryRun(calm_ctx.calls, [], []))

    def plan_at(c, h):
        if h < 4.0:
            raise SnapshotError("heure 200 hors fenêtre")
        return calm_plan

    monkeypatch.setattr(e3.m2, "plan_with", plan_at)
    sweep = e3.run(env).tables["h_max_sweep"]
    low = sweep["Hs max autorisée (m)"] < 4.0
    assert low.sum() == 2
    assert (sweep.loc[low, "Statut"] == "météo hors fenêtre : heure 200 hors fenêtre").all()
    assert (sweep.loc[~low, "Statut"] == "faisable").all()


def test_e3_snapshot_error_is_a_note(calm_ctx, calm_plan, monkeypatch):
    from cruise.weather.snapshot import SnapshotError

    _, env = _env(calm_ctx)
    _patch(monkeypatch, calm_plan, RecoveryRun(calm_ctx.calls, [], []))

    def boom(*a, **k):
        raise SnapshotError("fenêtre trop courte")

    monkeypatch.setattr(e3, "recover_run", boom)
    r = e3.run(env)
    assert set(r.tables) == {"options", "choice", "h_max_sweep"}
    assert r.tables["options"].empty and r.tables["choice"].empty
    assert set(r.figures) == {"routes"}
    assert any("fenêtre trop courte" in n and "Météo hors" in n for n in r.notes)
