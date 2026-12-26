import numpy as np
import pandas as pd
import pytest

from cruise.config import load_config
from cruise.experiments import e6
from cruise.experiments.e6 import (
    SensitivityRow,
    kendall,
    perturbations,
    recalibrated_k,
    sensitivity_table,
    shore_value_table,
)
from cruise.models.dijkstra import NoRoute
from cruise.models.recover import RecoveryRun, SolvedSituation
from cruise.models.recovery import FEASIBLE, Option, Situation
from cruise.viz.figures import tornado_figure
from cruise.weather.snapshot import SnapshotError
from tests.recovery_fakes import fake_result

pytestmark = pytest.mark.unit

_SIT = Situation("STORM_LEG", 1, "d")


def _option(oid, label):
    return Option(oid, _SIT, "M", "edit", label, (), (), 0, 0)


def test_recalibrated_k_keeps_the_anchor_power():
    k = recalibrated_k(0.003283, 3.0, 2.4, 22.7)
    assert k * 22.7**2.4 == pytest.approx(0.003283 * 22.7**3)


def test_perturbations_list(params):
    names = [n for n, _ in perturbations(params, load_config(), 22.7)]
    assert names == [
        "base",
        "k_prop × 0.8",
        "k_prop × 1.2",
        "sfoc_t_per_mwh × 0.8",
        "sfoc_t_per_mwh × 1.2",
        "p_hotel_mw × 0.8",
        "p_hotel_mw × 1.2",
        "n_exp = 2.4",
        "n_exp = 3.5",
    ]


def test_perturbation_overrides(params):
    by_name = dict(perturbations(params, load_config(), 22.7))
    assert by_name["base"] == {}
    assert by_name["k_prop × 0.8"] == {"k_prop": pytest.approx(0.8 * params["k_prop"].value)}
    n = by_name["n_exp = 2.4"]
    assert n["n_exp"] == 2.4
    assert n["k_prop"] == pytest.approx(
        recalibrated_k(params["k_prop"].value, params["n_exp"].value, 2.4, 22.7)
    )


def test_kendall_identical_and_reversed():
    assert kendall(["A", "B", "C"], ["A", "B", "C"]) == pytest.approx(1.0)
    assert kendall(["A", "B", "C"], ["C", "B", "A"]) == pytest.approx(-1.0)


def test_kendall_with_fewer_than_two_common_options_is_nan():
    assert np.isnan(kendall(["A", "B"], ["A", "C"]))


def test_e6_failed_perturbation_is_a_row():
    df = sensitivity_table(
        [
            SensitivityRow(
                "n_exp = 3.5", *[float("nan")] * 3, "", "", float("nan"), "fenêtres incompatibles"
            )
        ]
    )
    assert df.loc[0, "Statut"] == "fenêtres incompatibles"
    assert list(df.columns)[0] == "Perturbation" and list(df.columns)[-1] == "Statut"


def test_sensitivity_table_joins_the_ranking():
    row = SensitivityRow("base", 10.0, 9.0, -10.0, "A", ("A", "B"), 1.0, "ok")
    assert sensitivity_table([row]).loc[0, "Classement M3"] == "A > B"


def _table():
    names = ["base", "k_prop × 0.8", "k_prop × 1.2", "n_exp = 2.4", "n_exp = 3.5"]
    costs = [100.0, 90.0, 115.0, 95.0, np.nan]
    return pd.DataFrame({"Perturbation": names, "Coût M2 (€)": costs})


def test_tornado_bars_are_relative_to_the_base_row():
    fig = tornado_figure(_table())
    assert fig.layout.xaxis.title.text == "Écart au coût M2 de base (€)"
    bar = fig.data[0]
    assert list(bar.y) == ["n_exp", "k_prop"]  # widest on top
    lo = np.array(bar.base, dtype=float)
    width = np.array(bar.x, dtype=float)
    assert lo[1] == pytest.approx(-10.0) and width[1] == pytest.approx(25.0)
    assert lo[0] == pytest.approx(-5.0) and width[0] == pytest.approx(5.0)


def _env(calm_ctx):
    from tests.experiment_fakes import FakeEnv

    cfg = load_config()
    storm = cfg["experiments"]["storm_scenario"]
    return FakeEnv(cfg, {("calm", 5.0): calm_ctx, (storm, 4.0): calm_ctx}, {}, driver=object())


def _storm_run(labels):
    results = [
        fake_result(_option(f"o{i}", lab), FEASIBLE, total=float(i + 1))
        for i, lab in enumerate(labels)
    ]
    return RecoveryRun([], [], [SolvedSituation(_SIT, "BCN", [], results, results[0])])


def test_shore_value_table_adds_the_credited_value_back(monkeypatch):
    seen = []

    def fake_recover(c, driver, *, closed, situations, w_eur_per_h):
        seen.append(w_eur_per_h)
        if w_eur_per_h == 9.0:
            raise SnapshotError("hors fenêtre")
        return _storm_run(["A", "B"])

    monkeypatch.setattr(e6, "recover_run", fake_recover)
    df = shore_value_table(None, None, [0, 10, 9])
    assert seen == [0.0, 10.0, 9.0]
    hours = df.loc[1, "Heures à terre"]
    assert list(df["Coût hors valeur (€)"])[:2] == pytest.approx([1.0, 1.0 + 10 * hours])
    assert df.loc[1, "Option choisie (M3)"] == "A"
    assert df.loc[2, "Statut"] == "hors fenêtre" and np.isnan(df.loc[2, "Heures à terre"])


def test_e6_run_shapes_and_failures(calm_ctx, calm_plan, monkeypatch):
    env = _env(calm_ctx)
    seen = []

    def rebuild(c, driver, *, overrides=None):
        seen.append(dict(overrides or {}))
        return c

    monkeypatch.setattr(e6, "rebuild_context", rebuild)
    plans = {"n": 0}

    def plan_with(c, h):
        plans["n"] += 1
        if plans["n"] == 9:
            raise NoRoute("MRS → BCN")
        return calm_plan

    monkeypatch.setattr(e6.m2, "plan_with", plan_with)
    storms = {"n": 0}

    def fake_recover(c, driver, *, closed, situations, **kw):
        storms["n"] += 1
        assert closed == [] and situations == ["STORM_LEG"]
        if storms["n"] == 8:
            raise SnapshotError("hors fenêtre")
        return _storm_run(["C", "B", "A"] if storms["n"] == 7 else ["A", "B", "C"])

    monkeypatch.setattr(e6, "recover_run", fake_recover)
    r = e6.run(env)
    assert (r.name, r.title) == ("E6", "Sensibilité du modèle carburant")
    assert set(r.tables) == {"sensitivity", "shore_value"} and set(r.figures) == {"tornado"}
    df = r.tables["sensitivity"]
    assert len(df) == 9 and df.loc[0, "Perturbation"] == "base"
    assert df.loc[0, "τ de Kendall"] == pytest.approx(1.0)
    assert df.loc[0, "Option choisie (M3)"] == "A" and df.loc[0, "Classement M3"] == "A > B > C"
    assert df.loc[6, "τ de Kendall"] == pytest.approx(-1.0)
    assert np.isnan(df.loc[7, "τ de Kendall"]) and df.loc[7, "Statut"] == "hors fenêtre"
    assert np.isnan(df.loc[8, "Coût M2 (€)"]) and df.loc[8, "Statut"] == "MRS → BCN"
    assert list(r.tables["shore_value"]["Option choisie (M3)"]) == ["A"] * 5
    assert seen[0] == {} and "k_prop" in seen[-1] and "n_exp" in seen[-1]
    assert any(n.startswith("Hypothèse : ") for n in r.notes)
    assert any(n.startswith("Conclusion légitime : ") for n in r.notes)
