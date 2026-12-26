from dataclasses import replace

import numpy as np
import pytest

from cruise.experiments import e1
from cruise.experiments.e1 import (
    arrival_table,
    legs_table,
    pareto_calm_table,
    published_safety,
    totals_table,
)
from tests.constants import ETS_2026

pytestmark = pytest.mark.unit

STORM_H_MAX = 3.0  # below the Hs the published MRS → BCN leg meets in the Mistral replay


@pytest.fixture(scope="module")
def storm_ctx(calm_ctx, sea_graph, scen):
    """`calm_ctx` with the Mistral replay's weather and a 3 m Hs limit."""
    from cruise.weather.sampling import graph_weather

    gw = graph_weather(sea_graph, scen["mistral_2025_03"], 40.0)
    return replace(calm_ctx, gw=gw, h_max_m=STORM_H_MAX)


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


def test_e1_totals_mark_an_unsafe_published_plan(calm_plan):
    df = totals_table({"calm": calm_plan, "jul_2025": calm_plan}, unsafe={"jul_2025"})
    status = dict(zip(zip(df["Scénario"], df["Plan"], strict=True), df["Statut"], strict=True))
    assert status == {
        ("calm", "Publié"): "ok",
        ("calm", "M2"): "ok",
        ("jul_2025", "Publié"): "publié hors limites",
        ("jul_2025", "M2"): "ok",
    }


def test_e1_legs_table_has_six_legs_and_ets(calm_plan):
    df = legs_table({"calm": calm_plan})
    assert len(df) == 6 and list(df["φ ETS"]) == [ETS_2026[k] for k in range(1, 7)]


def test_e1_published_safety_at_published_hours(calm_ctx, calm_plan):
    df = published_safety(calm_ctx, calm_plan, "calm")
    assert len(df) == 6 and df["Dans les limites"].all() and set(df["Scénario"]) == {"calm"}
    assert list(df["Départ publié (h)"]) == pytest.approx(list(calm_plan.pub_dep_h[:6]))


def test_e1_published_safety_flies_the_published_speed(calm_ctx, calm_plan, monkeypatch):
    seen = []
    real = e1.retime_route

    def spy(*a, **k):
        seen.append(k["v_kn"])
        return real(*a, **k)

    monkeypatch.setattr(e1, "retime_route", spy)
    published_safety(calm_ctx, calm_plan, "calm")
    assert seen == pytest.approx(list(calm_plan.published.v_kn))
    assert seen != pytest.approx(list(calm_plan.optimised.v_kn))


def test_e1_published_safety_flags_a_leg_over_the_limit(storm_ctx, calm_plan):
    df = published_safety(storm_ctx, calm_plan, "mistral_2025_03")
    assert len(df) == 6 and set(df["Scénario"]) == {"mistral_2025_03"}
    assert not df["Dans les limites"].all()


def test_e1_pareto_calm_table_has_one_row_per_point(calm_ctx, calm_plan):
    table = pareto_calm_table(calm_ctx, calm_plan, points=3)
    assert len(table) == 3 and "Pente duale (€/h)" in table.columns


def test_e1_arrival_table_starts_from_the_plan(calm_plan):
    df = arrival_table(calm_plan, [158])
    pub, opt = calm_plan.published, calm_plan.optimised
    assert list(df["Arrivée finale (h)"]) == [calm_plan.problem.t_end_h, 158.0]
    assert df.loc[0, "Coût publié (€)"] == pytest.approx(pub.total_eur)
    assert df.loc[0, "Coût M2 (€)"] == pytest.approx(opt.total_eur)
    gain = 100 * (opt.total_eur - pub.total_eur) / pub.total_eur
    assert df.loc[0, "Écart total (%)"] == pytest.approx(gain)
    v = "Vitesse publiée du dernier leg (kn)"
    assert df.loc[1, v] > df.loc[0, v]  # an earlier arrival is a faster last leg
    assert (df["Écart total (%)"] < 0).all() and (df["Statut"] == "ok").all()


def test_e1_arrival_table_impossible_hour_is_a_row(calm_plan):
    df = arrival_table(calm_plan, [145])
    assert df.loc[1, "Statut"] != "ok" and np.isnan(df.loc[1, "Coût M2 (€)"])


def _cfg():
    from cruise.config import load_config

    cfg = load_config()
    cfg["pareto"] = {**cfg["pareto"], "points": 3}
    return cfg


def test_e1_run_shapes(calm_ctx, calm_plan):
    from cruise.models.dijkstra import NoRoute
    from tests.experiment_fakes import FakeEnv

    env = FakeEnv(
        _cfg(),
        {("calm", 5.0): calm_ctx, ("jul_2025", 5.0): calm_ctx},
        {
            ("calm", 5.0): calm_plan,
            ("jul_2025", 5.0): calm_plan,
            ("mistral_2025_03", 5.0): NoRoute("aucune route MRS → BCN"),
        },
    )
    r = e1.run(env)
    assert (r.name, r.title) == ("E1", "Plan publié vs optimisé")
    assert set(r.tables) == {
        "totals",
        "legs",
        "published_safety",
        "pareto_calm",
        "arrival_calm",
    }
    assert set(r.figures) == {"speeds_calm", "speeds_jul_2025", "pareto_calm"}
    assert "aucune route MRS → BCN" in set(r.tables["totals"]["Statut"])
    assert list(dict.fromkeys(r.tables["published_safety"]["Scénario"])) == ["calm", "jul_2025"]
    assert r.notes[0].startswith("Hypothèse : ")
    assert any(n.startswith("Conclusion légitime : ") for n in r.notes)
    assert not any("solve" in c.lower() or "(s)" in c for t in r.tables.values() for c in t.columns)


def test_e1_run_checks_the_published_plan_in_every_scenario(calm_ctx, storm_ctx, calm_plan):
    from tests.experiment_fakes import FakeEnv

    scenarios = ("calm", "jul_2025", "mistral_2025_03")
    ctxs = {"calm": calm_ctx, "jul_2025": calm_ctx, "mistral_2025_03": storm_ctx}
    env = FakeEnv(
        _cfg(),
        {(s, 5.0): ctxs[s] for s in scenarios},
        {(s, 5.0): calm_plan for s in scenarios},
    )
    r = e1.run(env)
    safety = r.tables["published_safety"]
    assert list(dict.fromkeys(safety["Scénario"])) == list(scenarios) and len(safety) == 18
    bad = safety[~safety["Dans les limites"]]
    assert len(bad) > 0 and set(bad["Scénario"]) == {"mistral_2025_03"}
    t = r.tables["totals"]
    status = dict(zip(zip(t["Scénario"], t["Plan"], strict=True), t["Statut"], strict=True))
    assert status[("mistral_2025_03", "Publié")] == "publié hors limites"
    assert status[("mistral_2025_03", "M2")] == "ok" and status[("jul_2025", "Publié")] == "ok"
    note = next(n for n in r.notes if "hors limites" in n)
    assert "mistral_2025_03" in note and all(leg in note for leg in bad["Leg"])


def test_e1_run_safety_failure_is_a_note(calm_ctx, calm_plan, monkeypatch):
    from cruise.weather.snapshot import SnapshotError
    from tests.experiment_fakes import FakeEnv

    real = e1.published_safety

    def check(c, plan, scenario):
        if scenario == "jul_2025":
            raise SnapshotError("heure 200 hors fenêtre")
        return real(c, plan, scenario)

    monkeypatch.setattr(e1, "published_safety", check)
    env = FakeEnv(
        _cfg(),
        {("calm", 5.0): calm_ctx, ("jul_2025", 5.0): calm_ctx},
        {
            ("calm", 5.0): calm_plan,
            ("jul_2025", 5.0): calm_plan,
            ("mistral_2025_03", 5.0): SnapshotError("x"),
        },
    )
    r = e1.run(env)
    assert set(r.tables["published_safety"]["Scénario"]) == {"calm"}
    assert any("jul_2025" in n and "heure 200 hors fenêtre" in n for n in r.notes)
