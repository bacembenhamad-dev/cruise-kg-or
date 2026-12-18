import numpy as np
import pytest

from cruise.experiments.e1 import (
    legs_table,
    pareto_calm_table,
    published_safety,
    totals_table,
)
from tests.constants import ETS_2026

pytestmark = pytest.mark.unit


def test_e1_totals_rows_and_gap(calm_plan):
    df = totals_table({"calm": calm_plan})
    assert list(df["Plan"]) == ["Publié", "M2"]
    pub, m2 = df["Coût total (€)"]
    assert df.loc[1, "Écart total (%)"] == pytest.approx(100 * (m2 - pub) / pub)
    assert np.isnan(df.loc[0, "Écart total (%)"])
    assert df.loc[0, "Coût total (€)"] == pytest.approx(calm_plan.published.total_eur)


def test_e1_failed_scenario_is_a_row(calm_plan):
    df = totals_table({"calm": calm_plan, "mistral_2025_03": "aucune route MRS → BCN"})
    row = df[df["Scénario"] == "mistral_2025_03"].iloc[0]
    assert row["Statut"] == "aucune route MRS → BCN" and np.isnan(row["Coût total (€)"])


def test_e1_legs_table_has_six_legs_and_ets(calm_plan):
    df = legs_table({"calm": calm_plan})
    assert len(df) == 6 and list(df["φ ETS"]) == [ETS_2026[k] for k in range(1, 7)]


def test_e1_published_safety_at_published_hours(calm_ctx, calm_plan):
    df = published_safety(calm_ctx, calm_plan)
    assert len(df) == 6 and df["Dans les limites"].all()
    assert list(df["Départ publié (h)"]) == pytest.approx(list(calm_plan.pub_dep_h[:6]))


def test_e1_pareto_calm_table_has_one_row_per_point(calm_ctx, calm_plan):
    table = pareto_calm_table(calm_ctx, calm_plan, points=3)
    assert len(table) == 3 and "Pente duale (€/h)" in table.columns


def test_e1_run_shapes(calm_ctx, calm_plan):
    from cruise.config import load_config
    from cruise.experiments import e1
    from cruise.models.dijkstra import NoRoute
    from tests.experiment_fakes import FakeEnv

    cfg = load_config()
    cfg["pareto"] = {**cfg["pareto"], "points": 3}
    env = FakeEnv(
        cfg,
        {("calm", 5.0): calm_ctx},
        {
            ("calm", 5.0): calm_plan,
            ("jul_2025", 5.0): calm_plan,
            ("mistral_2025_03", 5.0): NoRoute("aucune route MRS → BCN"),
        },
    )
    r = e1.run(env)
    assert (r.name, r.title) == ("E1", "Plan publié vs optimisé")
    assert set(r.tables) == {"totals", "legs", "published_safety", "pareto_calm"}
    assert set(r.figures) == {"speeds_calm", "speeds_jul_2025", "pareto_calm"}
    assert "aucune route MRS → BCN" in set(r.tables["totals"]["Statut"])
    assert r.notes[0].startswith("Hypothèse : ")
    assert any(n.startswith("Conclusion légitime : ") for n in r.notes)
    assert not any("solve" in c.lower() or "(s)" in c for t in r.tables.values() for c in t.columns)
