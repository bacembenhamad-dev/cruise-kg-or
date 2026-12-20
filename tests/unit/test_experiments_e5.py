import copy
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from shapely.geometry import LineString

from cruise.experiments import e5
from cruise.experiments.common import true_cost, uniform_ets
from cruise.experiments.e5 import (
    all_compatible,
    chosen_substitute,
    crossings,
    port_rows,
    summary_table,
)
from cruise.models.dijkstra import NoRoute
from cruise.models.recover import RecoveryRun, SolvedSituation
from cruise.models.recovery import FEASIBLE, Option, Situation
from tests.constants import COMPAT_2026
from tests.experiment_fakes import FakeEnv
from tests.kg_fakes import fake_kg
from tests.recovery_fakes import fake_result

pytestmark = pytest.mark.unit

COMPAT_FRAME = COMPAT_2026  # the Q1 frame fake_kg's compatible_ports returns
PORT_COLUMNS = [
    "Port fermé",
    "Candidats (Q1)",
    "Candidats (sans filtre)",
    "Candidats incompatibles",
    "Option choisie (sans filtre)",
    "Choix incompatible",
]
SUMMARY_COLUMNS = [
    "Ablation",
    "Contexte retiré",
    "Violations",
    "Erreur de coût (€)",
    "Alertes manquées",
    "Alertes manquées nettes",
    "Détail",
]


def test_all_compatible_clears_every_flag():
    df = all_compatible(COMPAT_FRAME)
    assert df["ok_conservative"].all() and df["ok_optimistic"].all() and not df["conflict"].any()
    assert (df["reason"] == "ablation").all()
    assert list(df["port_id"]) == list(COMPAT_FRAME["port_id"])
    assert not COMPAT_FRAME["ok_conservative"].all()  # the input is left untouched


def test_port_rows_flag_incompatible_substitutes(calm_ctx):
    true = COMPAT_FRAME
    bad = true.loc[~true["ok_conservative"], "port_id"].iloc[0]
    df = port_rows(calm_ctx, true, {"BCN": bad, "LGO": "PMI", "NAP": None}, n=3)
    assert list(df.columns) == PORT_COLUMNS
    assert list(df["Port fermé"]) == ["BCN", "LGO", "NAP"]
    assert list(df["Choix incompatible"]) == [True, False, False]
    assert df.loc[0, "Option choisie (sans filtre)"] == bad
    assert df.loc[2, "Option choisie (sans filtre)"] == "—"
    # the filtered candidates are all compatible; the unfiltered ones are counted when not
    ok = set(true.loc[true["ok_conservative"], "port_id"])
    for cell in df["Candidats (Q1)"]:
        assert set(cell.split(", ")) <= ok
    bcn = df.loc[0]
    unfiltered = bcn["Candidats (sans filtre)"].split(", ")
    assert bcn["Candidats incompatibles"] == sum(p not in ok for p in unfiltered)


def test_uniform_ets_then_true_cost_restores_the_factors(calm_ctx, calm_plan):
    uni = uniform_ets(calm_ctx)
    assert set(uni.ets.values()) == {1.0} and {s.ets_factor for s in uni.stays} == {1.0}
    assert uni.ets.keys() == calm_ctx.ets.keys() and len(uni.stays) == len(calm_ctx.stays)
    assert set(uniform_ets(calm_ctx, 0.5).ets.values()) == {0.5}
    cost = true_cost(calm_plan, calm_ctx)
    assert cost.total_eur == pytest.approx(calm_plan.optimised.total_eur, rel=1e-9)


def test_true_cost_reads_the_factors_of_the_given_context(calm_ctx, calm_plan):
    zero = uniform_ets(calm_ctx, 0.0)
    assert true_cost(calm_plan, zero).ets_eur == pytest.approx(0.0)
    assert true_cost(calm_plan, calm_ctx).ets_eur > 0.0


def test_crossings_of_a_line_through_a_zone(zones):
    z = next(iter(zones.values()))
    c = z.geometry.centroid
    line = LineString([(c.x - 1, c.y), (c.x + 1, c.y)])
    assert (1, z.id) in crossings([SimpleNamespace(line=line)], [z])


def test_crossings_number_legs_by_position_and_skip_misses(zones):
    z = next(iter(zones.values()))
    c = z.geometry.centroid
    hit = LineString([(c.x - 1, c.y), (c.x + 1, c.y)])
    far = LineString([(100.0, 80.0), (101.0, 80.0)])
    routes = [SimpleNamespace(line=far), SimpleNamespace(line=hit)]
    assert crossings(routes, iter([z])) == [(2, z.id)]


def _pair(situation, ports, calls):
    chosen = fake_result(
        Option("o", situation, "M", "substitute_call", "x", tuple(calls), (), 0, 1),
        FEASIBLE,
        1.0,
    )
    return chosen, SolvedSituation(situation, ports, [], [chosen], chosen)


def test_chosen_substitute_is_the_call_off_the_published_itinerary(calm_ctx):
    sit = Situation("PORT_CLOSED", 1, "d")
    published = [x.port_id for x in calm_ctx.calls]
    edited = [replace(x, port_id="PMI") if i == 1 else x for i, x in enumerate(calm_ctx.calls)]
    chosen, solved = _pair(sit, "BCN", edited)
    assert chosen_substitute(RecoveryRun([], [], [solved]), published) == "PMI"
    keep, solved = _pair(sit, "BCN", calm_ctx.calls)
    assert chosen_substitute(RecoveryRun([], [], [solved]), published) is None
    nothing = SolvedSituation(sit, "BCN", [], [], None)
    assert chosen_substitute(RecoveryRun([], [], [nothing]), published) is None
    assert chosen_substitute(RecoveryRun([], [], []), published) is None


def test_summary_table_rows_and_columns(calm_ctx, calm_plan):
    ports = port_rows(calm_ctx, COMPAT_FRAME, {"BCN": "BON", "LGO": "PMI"}, n=3)
    df = summary_table(calm_ctx, calm_plan, ports, (1, 0), calm_plan, calm_plan)
    assert list(df.columns) == SUMMARY_COLUMNS
    assert list(df["Ablation"]) == ["Filtre portuaire", "φ ETS uniforme", "Zones"]
    p, phi, z = (df.iloc[i] for i in range(3))
    assert p["Violations"] == 1 and p["Alertes manquées"] == 1 and np.isnan(p["Erreur de coût (€)"])
    # an ablated plan solved with the true factors has no cost error and no regret
    assert phi["Violations"] == 0 and phi["Erreur de coût (€)"] == pytest.approx(0.0, abs=1e-6)
    assert phi["Détail"] == "regret : 0.00 €"
    assert z["Violations"] == 0 and z["Erreur de coût (€)"] == pytest.approx(0.0, abs=1e-6)
    regulatory = [
        x for x in calm_ctx.zones.values() if x.kind == "RegulatoryZone" and x.type != "ECA"
    ]
    assert z["Alertes manquées"] == len(crossings(calm_plan.routes, regulatory))


def _regulatory(c):
    return [x for x in c.zones.values() if x.kind == "RegulatoryZone" and x.type != "ECA"]


def test_summary_table_zones_detail_counts_crossings_per_zone(calm_ctx, calm_plan):
    p = calm_ctx.zones["IT_MPA"].geometry.representative_point()
    routes = list(calm_plan.routes)
    routes[2] = replace(routes[2], line=LineString([(p.x - 0.01, p.y), (p.x + 0.01, p.y)]))
    ablated = replace(calm_plan, routes=routes)
    ports = port_rows(calm_ctx, COMPAT_FRAME, {"BCN": "PMI"}, n=3)
    z = summary_table(calm_ctx, calm_plan, ports, (0, 0), calm_plan, ablated).iloc[2]
    full = crossings(calm_plan.routes, _regulatory(calm_ctx))
    cut = crossings(ablated.routes, _regulatory(calm_ctx))
    assert z["Violations"] == 1 and z["Alertes manquées"] == len(cut)
    assert (3, "IT_MPA") in cut and not any(zid == "IT_MPA" for _, zid in full)
    detail = z["Détail"]
    assert detail.startswith("legs en zone interdite : 3 (")
    assert "IT_MPA × 1" in detail.split("passages sans zones : ")[1].split(" ; ")[0]
    full_part = detail.split("passages du plan complet : ")[1].split(" ; ")[0]
    assert "IT_MPA" not in full_part
    for zid in {zid for _, zid in full}:
        assert f"{zid} × {sum(x == zid for _, x in full)}" in full_part
    assert detail.endswith(f"communs aux deux : {len(set(full) & set(cut))}")


def test_summary_table_failed_plans_are_rows(calm_ctx, calm_plan):
    ports = port_rows(calm_ctx, COMPAT_FRAME, {"BCN": "PMI"}, n=3)
    df = summary_table(calm_ctx, calm_plan, ports, (0, 0), "aucune route MRS → BCN", "fenêtres")
    phi, z = df.iloc[1], df.iloc[2]
    assert np.isnan(phi["Erreur de coût (€)"]) and "aucune route MRS → BCN" in phi["Détail"]
    assert z["Violations"] is not None and "fenêtres" in z["Détail"]
    assert df.iloc[0]["Violations"] == 0 and df.iloc[0]["Alertes manquées"] == 0


def _env(calm_ctx, calm_plan):
    from cruise.config import load_config

    cfg = copy.deepcopy(load_config())
    cfg["experiments"]["closures"] = ["BCN", "LGO"]
    return cfg, FakeEnv(cfg, {("calm", 5.0): calm_ctx}, {("calm", 5.0): calm_plan}, object())


def _patch_run(monkeypatch, calm_ctx, calm_plan, substitutes):
    fake_kg(monkeypatch)
    seen = {}

    def fake_recover(c, driver, *, closed, situations, compat=None, **kw):
        (port,) = closed
        seen[port] = (situations, compat)
        sit = Situation("PORT_CLOSED", 1, "d")
        sub = substitutes[port]
        if sub is None:
            return RecoveryRun([], [], [])
        edited = [replace(x, port_id=sub) if i == 1 else x for i, x in enumerate(c.calls)]
        _, solved = _pair(sit, port, edited)
        return RecoveryRun([], [], [solved])

    monkeypatch.setattr(e5, "recover_run", fake_recover)
    monkeypatch.setattr(e5.m2, "plan_with", lambda c, h: calm_plan)
    return seen


def test_e5_run_shapes(calm_ctx, calm_plan, monkeypatch):
    cfg, env = _env(calm_ctx, calm_plan)
    seen = _patch_run(monkeypatch, calm_ctx, calm_plan, {"BCN": "BON", "LGO": "PMI"})
    r = e5.run(env)
    assert (r.name, r.title) == ("E5", "Ablation du contexte (KG)")
    assert set(r.tables) == {"summary", "ports"} and set(r.figures) == {"routes_zones"}
    names = [t.name for t in r.figures["routes_zones"].data]
    assert names[-3:-1] == ["Contexte complet", "Sans zones"]
    fig = r.figures["routes_zones"]
    assert fig.layout.title.text == "E5 — Routes avec et sans les zones du KG"
    assert [t.name for t in fig.data if str(t.name).startswith("Zone interdite : ")] == [
        f"Zone interdite : {z.id}" for z in calm_ctx.ctx.no_go
    ]
    assert list(r.tables["summary"].columns) == SUMMARY_COLUMNS
    assert list(r.tables["ports"].columns) == PORT_COLUMNS
    assert list(r.tables["ports"]["Port fermé"]) == ["BCN", "LGO"]
    assert list(r.tables["ports"]["Choix incompatible"]) == [True, False]
    assert r.tables["summary"].loc[0, "Violations"] == 1
    assert r.tables["summary"].loc[0, "Alertes manquées"] == 1  # LGO's draft conflict
    for situations, compat in seen.values():
        assert situations == ["PORT_CLOSED"]
        assert compat["ok_conservative"].all() and not compat["conflict"].any()
    assert r.notes[0].startswith("Hypothèse : ")
    assert any(n.startswith("Conclusion légitime : ") for n in r.notes)
    assert any("pas" in n and "base de données" in n for n in r.notes)
    for df in r.tables.values():
        assert not any("(s)" in c or "durée" in c.lower() for c in df.columns)


def test_e5_run_failed_ablated_plans_do_not_crash(calm_ctx, calm_plan, monkeypatch):
    _, env = _env(calm_ctx, calm_plan)
    _patch_run(monkeypatch, calm_ctx, calm_plan, {"BCN": None, "LGO": "PMI"})

    def fail(c, h):
        raise NoRoute("aucune route MRS → BCN")

    monkeypatch.setattr(e5.m2, "plan_with", fail)
    r = e5.run(env)
    s = r.tables["summary"]
    assert len(s) == 3 and "aucune route MRS → BCN" in s.loc[2, "Détail"]
    names = [t.name for t in r.figures["routes_zones"].data]
    assert names[-2] == "Contexte complet" and "Sans zones" not in names
    assert list(r.tables["ports"]["Option choisie (sans filtre)"]) == ["—", "PMI"]
    assert any("aucune route MRS → BCN" in n for n in r.notes)


def test_summary_table_net_missed_alerts(calm_ctx, calm_plan, monkeypatch):
    ablated = replace(calm_plan, routes=list(calm_plan.routes)[::-1])
    cut = [(3, "IT_MPA"), (1, "FR_3NM")]
    monkeypatch.setattr(
        e5, "crossings", lambda routes, zones: cut if routes is ablated.routes else cut[1:]
    )
    ports = port_rows(calm_ctx, COMPAT_FRAME, {"BCN": "BON", "LGO": "PMI"}, n=3)
    df = summary_table(calm_ctx, calm_plan, ports, (2, 0), calm_plan, ablated)
    p, phi, z = (df.iloc[i] for i in range(3))
    assert z["Alertes manquées"] == 2 and z["Alertes manquées nettes"] == 1
    assert p["Alertes manquées nettes"] == p["Alertes manquées"] == 2
    assert phi["Alertes manquées nettes"] == 0
    assert str(df["Alertes manquées nettes"].dtype) == "Int64"
    assert list(df.columns).index("Alertes manquées nettes") == (
        list(df.columns).index("Alertes manquées") + 1
    )


def test_summary_table_net_is_na_when_zones_plan_failed(calm_ctx, calm_plan):
    ports = port_rows(calm_ctx, COMPAT_FRAME, {"BCN": "PMI"}, n=3)
    df = summary_table(calm_ctx, calm_plan, ports, (0, 0), calm_plan, "fenêtres")
    assert pd.isna(df.iloc[2]["Alertes manquées nettes"])
