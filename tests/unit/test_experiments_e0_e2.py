import pytest

from cruise.experiments.e0 import distance_tables, fuel_table
from cruise.experiments.e2 import bracket_tables

pytestmark = pytest.mark.unit


def test_e0_fuel_matches_spec_order_of_magnitude(cm, params):
    df = fuel_table(cm, params["p_hotel_mw"].value)
    assert list(df["Modèle (t/j)"].round(2)) == [116.32, 231.90]
    assert (df["Écart (%)"].abs() < 1.0).all()


def test_e0_distance_tables_cover_the_six_legs(calm_ctx, calm_plan):
    t = distance_tables(calm_ctx, calm_plan)
    assert list(t["legs"]["Paire"]) == [
        "MRS → BCN",
        "BCN → LGO",
        "LGO → PMO",
        "PMO → NAP",
        "NAP → LIV",
        "LIV → MRS",
    ]
    assert t["legs"]["Dans ±8 %"].all()
    assert t["pairs"].loc[0, "Paires"] == len(t["all_pairs"])


def test_e2_bracket_holds_on_calm(calm_plan):
    df = bracket_tables({"calm": calm_plan}, tangents=[3, 9], steps_min=[30, 15])
    assert set(df["Scénario"]) == {"calm"} and df["Encadrement vérifié"].all()


def test_e0_and_e2_run_shapes(calm_ctx, calm_plan):
    from cruise.config import load_config
    from cruise.experiments import e0, e2
    from tests.experiment_fakes import FakeEnv

    cfg = load_config()
    cfg["dag"] = {**cfg["dag"], "bracket_tangents": [3, 9], "bracket_steps_min": [30, 15]}
    env = FakeEnv(
        cfg,
        {("calm", 5.0): calm_ctx},
        {("calm", 5.0): calm_plan, ("mistral_2025_03", 5.0): calm_plan},
    )
    r0 = e0.run(env)
    assert (r0.name, set(r0.tables), set(r0.figures)) == (
        "E0",
        {"legs", "pairs", "fuel"},
        {"ratios"},
    )
    assert r0.notes[0].startswith("Hypothèse : ") and r0.notes[1].startswith(
        "Conclusion légitime : "
    )
    r2 = e2.run(env)
    assert set(r2.figures) == {"bracket_calm", "bracket_mistral_2025_03"}
    assert set(r2.tables["bracket"]["Scénario"]) == {"calm", "mistral_2025_03"}
