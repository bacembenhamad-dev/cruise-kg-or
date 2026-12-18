import copy

import numpy as np
import pandas as pd
import pytest

from cruise.experiments import e4
from cruise.experiments.common import rebuild_context
from cruise.experiments.e4 import eua_sweep, phase_in_table
from cruise.kg import queries
from cruise.models.m2_lp import ScheduleInfeasible
from cruise.viz.figures import eua_figure
from tests.experiment_fakes import FakeEnv
from tests.kg_fakes import fake_kg

pytestmark = pytest.mark.unit


def test_eua_sweep_zero_has_no_ets_cost(calm_plan):
    t = eua_sweep(calm_plan, [0.0, 90.0])
    totals = t["totals"].set_index("EUA (€/t)")
    assert totals.loc[0.0, "Coût ETS (€)"] == pytest.approx(0.0)
    assert totals.loc[90.0, "Coût total (€)"] == pytest.approx(
        calm_plan.optimised.total_eur, rel=1e-6
    )
    assert len(t["speeds"]) == 12
    assert list(t["speeds"].columns) == ["EUA (€/t)", "Leg", "φ ETS", "Vitesse (kn)"]
    assert list(t["duals"].columns) == ["EUA (€/t)", "Contrainte", "Dual (€/h)"]
    assert not any("(s)" in c for df in t.values() for c in df.columns)


def test_eua_sweep_ets_cost_grows_with_price(calm_plan):
    ets = eua_sweep(calm_plan, [0.0, 60.0, 150.0])["totals"]["Coût ETS (€)"]
    assert ets.is_monotonic_increasing


def test_rebuild_context_passes_the_year(monkeypatch, calm_ctx):
    fake_kg(monkeypatch)
    years = []
    real_ets, real_berths = queries.leg_ets_factors, queries.berth_rules  # the fake_kg versions
    monkeypatch.setattr(
        queries, "leg_ets_factors", lambda d, r, y: years.append(y) or real_ets(d, r, y)
    )
    monkeypatch.setattr(
        queries, "berth_rules", lambda d, r, y: years.append(y) or real_berths(d, r, y)
    )
    rebuild_context(calm_ctx, driver=None, year=2024)
    assert years == [2024, 2024]


def test_rebuild_context_override_changes_cost_model(monkeypatch, calm_ctx):
    fake_kg(monkeypatch)
    c2 = rebuild_context(calm_ctx, driver=None, overrides={"sfoc_t_per_mwh": 0.252})
    assert c2.cm.sfoc_t_per_mwh == pytest.approx(0.252)
    i = next(i for i, s in enumerate(calm_ctx.stays) if s.hotel_t_per_h > 0)
    ratio = 0.252 / calm_ctx.params["sfoc_t_per_mwh"].value
    assert c2.stays[i].hotel_t_per_h == pytest.approx(calm_ctx.stays[i].hotel_t_per_h * ratio)
    assert c2.router is calm_ctx.router and c2.legs is calm_ctx.legs


def test_rebuild_context_rejects_an_unknown_parameter(monkeypatch, calm_ctx):
    fake_kg(monkeypatch)
    with pytest.raises(KeyError, match="nope"):
        rebuild_context(calm_ctx, driver=None, overrides={"nope": 1.0})


def test_phase_in_failed_year_is_a_row(calm_plan):
    df = phase_in_table({2024: "fenêtres incompatibles", 2026: calm_plan})
    assert list(df["Statut"]) == ["fenêtres incompatibles", ""]
    assert list(df["Année"]) == [2024, 2026]
    assert np.isnan(df.loc[0, "Coût total (€)"]) and df.loc[0, "φ par leg"] == "—"
    assert df.loc[1, "Coût total (€)"] == pytest.approx(calm_plan.optimised.total_eur)
    phis = df.loc[1, "φ par leg"].split(" / ")
    assert len(phis) == len(calm_plan.problem.legs) and set(phis) <= {"0.0", "0.5", "1.0"}


def test_eua_figure_dashes_legs_below_one():
    speeds = pd.DataFrame(
        {
            "EUA (€/t)": [0.0, 50.0, 0.0, 50.0],
            "Leg": ["A → B", "A → B", "B → C", "B → C"],
            "φ ETS": [1.0, 1.0, 0.5, 0.5],
            "Vitesse (kn)": [14.0, 13.0, 15.0, 15.0],
        }
    )
    fig = eua_figure(speeds)
    assert [t.name for t in fig.data] == ["A → B (φ = 1)", "B → C (φ = 0.5)"]
    assert [t.line.dash for t in fig.data] == ["solid", "dash"]


def _env(calm_ctx, calm_plan, storm_plan):
    from cruise.config import load_config

    cfg = copy.deepcopy(load_config())
    storm = cfg["experiments"]["storm_scenario"]
    ctxs = {("calm", 5.0): calm_ctx}
    return cfg, FakeEnv(cfg, ctxs, {("calm", 5.0): calm_plan, (storm, 5.0): storm_plan}, object())


def test_e4_run_shapes(monkeypatch, calm_ctx, calm_plan):
    cfg, env = _env(calm_ctx, calm_plan, calm_plan)
    fake_kg(monkeypatch)
    cfg["experiments"]["eua_sweep_eur"] = [0, 90]
    seen = []

    def fake_plan(c, h):
        seen.append(h)
        if len(seen) == 1:
            raise ScheduleInfeasible("fenêtres incompatibles")
        return calm_plan

    monkeypatch.setattr(e4.m2, "plan_with", fake_plan)
    monkeypatch.setattr(e4, "rebuild_context", lambda c, d, **kw: c)
    r = e4.run(env)
    assert (r.name, r.title) == ("E4", "Réglementation — prix EUA, φ, phase-in")
    assert set(r.tables) == {
        "speeds_calm",
        "totals_calm",
        "duals_calm",
        "speeds_mistral_2025_03",
        "totals_mistral_2025_03",
        "phase_in",
    }
    assert set(r.figures) == {"eua_calm", "eua_mistral_2025_03"}
    assert len(r.tables["totals_calm"]) == 2
    assert list(r.tables["phase_in"]["Année"]) == cfg["experiments"]["phase_in_years"]
    assert list(r.tables["phase_in"]["Statut"]) == ["fenêtres incompatibles", ""]
    assert r.notes[0].startswith("Hypothèse : ")
    assert any(n.startswith("Conclusion légitime : ") for n in r.notes)
    assert any("hybrid" in n for n in r.notes) and any("routes" in n for n in r.notes)


def test_e4_run_failed_storm_plan_gives_empty_tables(monkeypatch, calm_ctx, calm_plan):
    from cruise.models.dijkstra import NoRoute

    cfg, env = _env(calm_ctx, calm_plan, NoRoute("aucune route MRS → BCN"))
    cfg["experiments"]["eua_sweep_eur"] = [0, 90]
    cfg["experiments"]["phase_in_years"] = []
    monkeypatch.setattr(e4, "rebuild_context", lambda c, d, **kw: c)
    r = e4.run(env)
    assert r.tables["speeds_mistral_2025_03"].empty and r.tables["totals_mistral_2025_03"].empty
    assert any("aucune route MRS → BCN" in n for n in r.notes)
