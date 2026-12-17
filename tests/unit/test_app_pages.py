import dataclasses

import pandas as pd
import pytest

from cruise.app.model import ZONE_ALERT_COLUMNS
from cruise.app.texts import (
    DIFFERENT_LEGS,
    ENERGY_PARAMS,
    EQUATIONS,
    KG_DOWN,
    M3_PROMPT,
    NO_RUNS,
    SHIP_FACTS,
    SNAPSHOT,
    UNKNOWN_SCENARIO,
)
from cruise.kg.runs import RUN_LIST_COLUMNS
from cruise.models.dijkstra import NoRoute
from cruise.models.m2 import m2_context
from cruise.models.m2_lp import ScheduleInfeasible
from cruise.models.recover import RecoveryRun, SolvedSituation
from cruise.models.recovery import FEASIBLE, INFEASIBLE, Option, Situation
from cruise.weather.snapshot import SnapshotError
from tests.app_helpers import fresh_caches as fresh_caches
from tests.app_helpers import run_page
from tests.constants import COMPAT_2026
from tests.kg_fakes import fake_kg
from tests.recovery_fakes import fake_result

pytestmark = pytest.mark.unit


def test_ship_page_with_the_graph(monkeypatch):
    monkeypatch.setattr("cruise.app.data.kg_problem", lambda: None)
    monkeypatch.setattr("cruise.app.data.compatible_ports", lambda: COMPAT_2026)
    at = run_page("ship")
    assert not at.exception and at.title[0].value == "Fiche navire"
    assert len(at.metric) == len(SHIP_FACTS) + len(ENERGY_PARAMS)
    assert any("LGO" in w.value for w in at.warning)  # La Goulette draft conflict


def test_ship_page_without_the_graph(monkeypatch):
    monkeypatch.setattr("cruise.app.data.kg_problem", lambda: KG_DOWN.format("ServiceUnavailable"))
    at = run_page("ship")
    assert not at.exception and "make up" in at.error[0].value
    assert len(at.metric) == len(SHIP_FACTS) + len(ENERGY_PARAMS)


def test_method_page(monkeypatch):
    monkeypatch.setattr("cruise.app.data.kg_problem", lambda: None)
    monkeypatch.setattr(
        "cruise.app.data.provenance",
        lambda *a: [
            {
                "id": "BV",
                "title": "Bureau Veritas",
                "publisher": "BV",
                "url": "https://example.org",
                "retrieved": "2026-11-27",
            }
        ],
    )
    at = run_page("method")
    assert not at.exception and len(at.latex) == len(EQUATIONS)


def test_method_page_without_the_graph(monkeypatch):
    monkeypatch.setattr("cruise.app.data.kg_problem", lambda: KG_DOWN.format("ServiceUnavailable"))
    at = run_page("method")
    assert not at.exception and len(at.latex) == len(EQUATIONS)
    assert any("make up" in e.value for e in at.error)


R = "MSC-MERAVIGLIA-2026-07-20"


@pytest.fixture(scope="module")
def calm_ctx():
    with pytest.MonkeyPatch.context() as mp:
        fake_kg(mp)
        ctx = m2_context(["calm"], "t", "t")
    return ctx


def _live(monkeypatch, calm_ctx, calm_plan, legs, land, runs=None, plan=None):
    def get_plan(*a):
        if isinstance(plan, Exception):
            raise plan
        return calm_plan

    for name, val in {
        "kg_problem": lambda: None,
        "context": lambda *a: calm_ctx,
        "plan": get_plan,
        "published_lines": lambda *a: legs,
        "land": lambda: land,
        "runs": lambda: pd.DataFrame(columns=RUN_LIST_COLUMNS) if runs is None else runs,
    }.items():
        monkeypatch.setattr(f"cruise.app.data.{name}", val)


def test_map_page(monkeypatch, calm_ctx, calm_plan, legs, land):
    _live(monkeypatch, calm_ctx, calm_plan, legs, land)
    at = run_page("map")
    assert not at.exception
    assert len(at.get("plotly_chart")) == 1 and at.slider(key="hour")


def test_map_page_when_m1_finds_no_route(monkeypatch, calm_ctx, calm_plan, legs, land):
    _live(monkeypatch, calm_ctx, calm_plan, legs, land, plan=NoRoute("leg 1 (MRS → BCN)"))
    at = run_page("map")
    assert not at.exception
    assert at.error[0].value.startswith("Aucune route trouvée par M1")
    assert len(at.get("plotly_chart")) == 1


def test_optimise_page(monkeypatch, calm_ctx, calm_plan, legs, land):
    _live(monkeypatch, calm_ctx, calm_plan, legs, land)
    at = run_page("optimise")
    assert not at.exception
    assert any("HiGHS" in c.value for c in at.caption)
    assert any("make pareto SCENARIO=calm" in i.value for i in at.info)


def _metric(at, label):
    return next(m for m in at.metric if m.label == label).value


def test_optimise_eua_slider_moves_the_ets_cost(monkeypatch, calm_ctx, calm_plan, legs, land):
    _live(monkeypatch, calm_ctx, calm_plan, legs, land)
    at = run_page("optimise")
    before = _metric(at, "Coût ETS au curseur (€)")
    at.slider(key="eua").set_value(0).run()
    assert not at.exception and _metric(at, "Coût ETS au curseur (€)") != before


def test_optimise_page_shows_a_saved_front_point(
    monkeypatch, calm_ctx, calm_plan, calm_rec, legs, land
):
    runs = pd.DataFrame(
        [
            [f"{R}:pareto:m2_calm:eps{e}", "pareto", "calm", 1000.0 + float(e), float(e), 3.0]
            + [True, f"h{e}"]
            for e in ("49.00", "50.00")
        ],
        columns=RUN_LIST_COLUMNS,
    )
    _live(monkeypatch, calm_ctx, calm_plan, legs, land, runs=runs)
    monkeypatch.setattr("cruise.app.data.run", lambda rid: calm_rec)
    at = run_page("optimise")
    assert not at.exception
    assert at.selectbox(key="pareto_point")
    assert any(m.label == "Pente duale (€/h)" for m in at.metric)


def _front_runs(*stems):
    return pd.DataFrame(
        [
            [f"{R}:pareto:{s}:eps{e}", "pareto", "calm", 1000.0 + e, float(e), 3.0, True, f"{s}{e}"]
            for s in stems
            for e in (49, 50)
        ],
        columns=RUN_LIST_COLUMNS,
    )


def test_optimise_page_with_two_fronts_never_mixes_them(
    monkeypatch, calm_ctx, calm_plan, calm_rec, legs, land
):
    _live(
        monkeypatch,
        calm_ctx,
        calm_plan,
        legs,
        land,
        runs=_front_runs("m2_calm", "m2_calm_hmax4"),
    )
    monkeypatch.setattr("cruise.app.data.run", lambda rid: calm_rec)
    at = run_page("optimise")
    assert not at.exception and at.selectbox(key="pareto_front")
    at.selectbox(key="pareto_front").select("m2_calm_hmax4").run()
    assert not at.exception
    pt = at.selectbox(key="pareto_point")
    assert len(pt.options) == 2 and ":pareto:m2_calm_hmax4:" in pt.value


def test_optimise_page_when_m2_is_infeasible(monkeypatch, calm_ctx, calm_plan, legs, land):
    _live(monkeypatch, calm_ctx, calm_plan, legs, land, plan=ScheduleInfeasible("leg 2"))
    at = run_page("optimise")
    assert not at.exception
    assert at.error[0].value.startswith("M2 : aucun horaire")


def _runs_frame():
    ids = (f"{R}:optimised:m2_calm", f"{R}:optimised:m2_mistral_2025_03")
    return pd.DataFrame(
        [
            [r, "optimised", "calm", 1000.0, 3.0, 3.0, True, f"hash{i}0123456"]
            for i, r in enumerate(ids)
        ],
        columns=RUN_LIST_COLUMNS,
    ), ids


def _compare(monkeypatch, land, calm_rec, second=None, runs=None):
    frame, ids = _runs_frame()
    second = second or dataclasses.replace(calm_rec, run_id=ids[1])
    monkeypatch.setattr("cruise.app.data.kg_problem", lambda: None)
    monkeypatch.setattr("cruise.app.data.land", lambda: land)
    monkeypatch.setattr("cruise.app.data.runs", lambda: frame if runs is None else runs)
    monkeypatch.setattr("cruise.app.data.run", lambda rid: calm_rec if rid == ids[0] else second)
    return ids


def test_compare_page(monkeypatch, calm_rec, land):
    _compare(monkeypatch, land, calm_rec)
    at = run_page("compare")
    assert not at.exception and not at.error
    assert len(at.get("plotly_chart")) == 2


def test_compare_page_with_different_legs(monkeypatch, calm_rec, land):
    other = dataclasses.replace(calm_rec, run_id="x", legs=tuple(reversed(calm_rec.legs)))
    _compare(monkeypatch, land, calm_rec, second=other)
    at = run_page("compare")
    assert not at.exception and at.error[0].value == DIFFERENT_LEGS


def test_compare_page_without_runs(monkeypatch, calm_rec, land):
    _compare(monkeypatch, land, calm_rec, runs=pd.DataFrame(columns=RUN_LIST_COLUMNS))
    at = run_page("compare")
    assert not at.exception and at.info[0].value == NO_RUNS


def test_compare_page_refuses_the_same_run_twice(monkeypatch, calm_rec, land):
    ids = _compare(monkeypatch, land, calm_rec)
    at = run_page("compare")
    at.selectbox(key="run_b").select(ids[0]).run()
    assert not at.exception and len(at.get("plotly_chart")) == 0


def _bcn_run(c):
    bcn = next(i for i, x in enumerate(c.calls) if x.port_id == "BCN")
    sit = Situation("PORT_CLOSED", bcn, "port fermé")
    opts = [
        Option(f"o{i}", sit, "M", edit, label, tuple(c.calls), (), 1, 0)
        for i, (edit, label) in enumerate(
            (("skip_call", "Sauter BCN"), ("substitute_call", "Substituer BCN par PMI"))
        )
    ]
    res = [fake_result(opts[0], INFEASIBLE), fake_result(opts[1], FEASIBLE, 150.0)]
    solved = SolvedSituation(sit, "BCN", [], res, res[1])
    return RecoveryRun(list(c.calls), [sit], [solved])


def _alerts(monkeypatch, calm_ctx, calm_plan, legs, land, recovery, plan=None, crossed=None):
    _live(monkeypatch, calm_ctx, calm_plan, legs, land, plan=plan)
    q3 = pd.DataFrame(columns=["seq", "zone_id", "zone_label", "zone_type", "nm_inside", "binding"])

    def zones_crossed(scenario):
        if isinstance(crossed, Exception):
            raise crossed
        return q3

    def run_m3(*a, **k):
        if isinstance(recovery, Exception):
            raise recovery
        return recovery(*a, **k) if callable(recovery) else recovery

    monkeypatch.setattr("cruise.app.data.zones_crossed", zones_crossed)
    monkeypatch.setattr("cruise.app.data.compatible_ports", lambda: COMPAT_2026)
    monkeypatch.setattr("cruise.app.data.recovery", run_m3)


def _click(at, closed=("BCN",)):
    at.multiselect(key="m3_closed").set_value(list(closed)).run()
    at.button(key="m3_run").click().run()
    return at


def _never(*a, **k):
    raise AssertionError("M3 must wait for the button")


def test_alerts_page_waits_for_the_button(monkeypatch, calm_ctx, calm_plan, legs, land):
    _alerts(monkeypatch, calm_ctx, calm_plan, legs, land, _never)
    at = run_page("alerts")
    assert not at.exception
    assert any(i.value == M3_PROMPT for i in at.info)
    assert any(list(d.value.columns) == ZONE_ALERT_COLUMNS for d in at.dataframe)
    assert any("LGO" in w.value and "Sources contradictoires" in w.value for w in at.warning)


def test_alerts_page_shows_the_choice(monkeypatch, calm_ctx, calm_plan, legs, land):
    _alerts(monkeypatch, calm_ctx, calm_plan, legs, land, _bcn_run(calm_ctx))
    at = _click(run_page("alerts"))
    assert not at.exception
    ok = [s.value for s in at.success if s.value.startswith("Choix lexicographique")]
    assert len(ok) == 1 and "Substituer BCN par PMI" in ok[0]
    assert not any(i.value == M3_PROMPT for i in at.info)


def test_alerts_page_reports_a_weather_window_error(monkeypatch, calm_ctx, calm_plan, legs, land):
    _alerts(monkeypatch, calm_ctx, calm_plan, legs, land, SnapshotError("hour 200 outside"))
    at = _click(run_page("alerts"))
    assert not at.exception
    assert SNAPSHOT.format("hour 200 outside") in [e.value for e in at.error]


def test_alerts_page_hides_results_after_the_inputs_change(
    monkeypatch, calm_ctx, calm_plan, legs, land
):
    _alerts(monkeypatch, calm_ctx, calm_plan, legs, land, _bcn_run(calm_ctx))
    at = _click(run_page("alerts"))
    at.session_state["h_max_m"] = 4.0
    at.run()
    assert not at.exception
    assert not any(s.value.startswith("Choix lexicographique") for s in at.success)
    assert any(i.value == M3_PROMPT for i in at.info)


def test_alerts_page_when_m1_finds_no_route(monkeypatch, calm_ctx, calm_plan, legs, land):
    _alerts(monkeypatch, calm_ctx, calm_plan, legs, land, _never, plan=NoRoute("leg 1 (MRS → BCN)"))
    at = run_page("alerts")
    assert not at.exception
    assert any(e.value.startswith("Aucune route trouvée par M1") for e in at.error)
    assert any(list(d.value.columns) == ZONE_ALERT_COLUMNS for d in at.dataframe)


def test_alerts_page_with_an_unknown_scenario(monkeypatch, calm_ctx, calm_plan, legs, land):
    _alerts(monkeypatch, calm_ctx, calm_plan, legs, land, _never, crossed=ValueError("x"))
    at = run_page("alerts")
    assert not at.exception and UNKNOWN_SCENARIO in [w.value for w in at.warning]


def test_alerts_page_with_nothing_solved(monkeypatch, calm_ctx, calm_plan, legs, land):
    empty = RecoveryRun(list(calm_ctx.calls), [], [])
    _alerts(monkeypatch, calm_ctx, calm_plan, legs, land, empty)
    at = _click(run_page("alerts"), closed=())
    assert not at.exception
    assert any(i.value.startswith("Aucune situation à traiter") for i in at.info)


# --- final-review fixes -------------------------------------------------------------------


def _label(at, label):
    return next(m for m in at.metric if m.label == label)


def test_optimise_cost_at_the_slider_is_money_not_the_objective(
    monkeypatch, calm_ctx, calm_plan, legs, land
):
    from cruise.app.data import params
    from cruise.app.model import resolve_lp
    from cruise.app.texts import fr_num

    _live(monkeypatch, calm_ctx, calm_plan, legs, land)
    at = run_page("optimise")
    at.slider(key="w").set_value(5000.0).run()
    assert not at.exception
    _, cost = resolve_lp(
        calm_plan, eua_eur=float(params()["eua_eur"].value), shore_value_eur_per_h=5000.0
    )
    money = float(cost.leg_eur.sum() + cost.stay_eur.sum())
    assert cost.total_eur != pytest.approx(money)
    assert _label(at, "Coût total au curseur (€)").value == fr_num(money)
    assert _label(at, "Valeur des heures à terre au curseur (€)").value == fr_num(
        cost.shore_value_eur
    )


def test_optimise_hides_the_shore_value_at_w_zero(monkeypatch, calm_ctx, calm_plan, legs, land):
    _live(monkeypatch, calm_ctx, calm_plan, legs, land)
    at = run_page("optimise")
    assert not any(m.label.startswith("Valeur des heures") for m in at.metric)


def _front_page(monkeypatch, calm_ctx, calm_plan, calm_rec, legs, land):
    _live(monkeypatch, calm_ctx, calm_plan, legs, land, runs=_front_runs("m2_calm"))
    monkeypatch.setattr("cruise.app.data.run", lambda rid: calm_rec)
    return run_page("optimise")


def test_front_states_its_saved_parameters_and_warns_on_a_different_sidebar(
    monkeypatch, calm_ctx, calm_plan, calm_rec, legs, land
):
    from cruise.app.texts import FRONT_MISMATCH_PREFIX

    at = _front_page(monkeypatch, calm_ctx, calm_plan, calm_rec, legs, land)
    assert any("H_max = 5,0 m" in c.value and "Hybride" in c.value for c in at.caption)
    assert not any(w.value.startswith(FRONT_MISMATCH_PREFIX) for w in at.warning)
    at.session_state["h_max_m"] = 4.0
    at.run()
    assert not at.exception
    assert any(w.value.startswith(FRONT_MISMATCH_PREFIX) for w in at.warning)
    at.session_state["h_max_m"] = 5.0
    at.session_state["egcs"] = "open_loop"
    at.run()
    assert any(w.value.startswith(FRONT_MISMATCH_PREFIX) for w in at.warning)


def test_dual_slope_badge_is_the_weakest_status_of_the_total_cost(
    monkeypatch, calm_ctx, calm_plan, calm_rec, legs, land
):
    from cruise.app.badges import STATUS_LABELS, kpi_status
    from cruise.app.data import params

    at = _front_page(monkeypatch, calm_ctx, calm_plan, calm_rec, legs, land)
    expected = STATUS_LABELS[kpi_status("total_eur", params())]
    assert expected == "hypothèse"
    badges = [m.value for m in at.markdown if "-badge[" in m.value]
    assert badges[-1].endswith(f"[{expected}]")


def _color(metric):
    from streamlit.proto.Metric_pb2 import Metric

    return Metric.MetricColor.Name(metric.color)


def test_cost_deltas_are_green_when_money_goes_down(monkeypatch, calm_ctx, calm_plan, legs, land):
    _live(monkeypatch, calm_ctx, calm_plan, legs, land)
    at = run_page("optimise")
    saving = _label(at, "Coût total (€)")
    assert saving.delta.startswith("-") and _color(saving) == "GREEN"
    at.slider(key="eua").set_value(150.0).run()
    ets = _label(at, "Coût ETS au curseur (€)")
    assert not ets.delta.startswith("-") and _color(ets) == "RED"


def test_zero_deltas_are_dropped(monkeypatch, calm_ctx, calm_plan, legs, land):
    _live(monkeypatch, calm_ctx, calm_plan, legs, land)
    at = run_page("optimise")
    assert _label(at, "Coût total au curseur (€)").delta in ("", None)


@pytest.mark.parametrize("page", ["map", "optimise", "compare", "alerts"])
def test_every_live_page_shows_the_french_message_when_neo4j_is_down(monkeypatch, page):
    msg = "Neo4j injoignable (ServiceUnavailable) — lancez `make up` puis `make seed`."
    monkeypatch.setattr("cruise.app.data.kg_problem", lambda: msg)
    at = run_page(page)
    assert not at.exception and [e.value for e in at.error] == [msg]


def test_alerts_caption_says_the_zone_alerts_are_zone_wide(
    monkeypatch, calm_ctx, calm_plan, legs, land
):
    from cruise.app.texts import ZONE_WIDE_NOTE

    _alerts(monkeypatch, calm_ctx, calm_plan, legs, land, _never)
    at = run_page("alerts")
    assert any(c.value == ZONE_WIDE_NOTE for c in at.caption)
    assert "Q3" in ZONE_WIDE_NOTE


def test_compare_totals_carry_a_status_column(monkeypatch, calm_rec, land):
    from cruise.app.badges import STATUS_LABELS

    _compare(monkeypatch, land, calm_rec)
    at = run_page("compare")
    totals = next(d.value for d in at.dataframe if "Indicateur" in d.value.columns)
    assert "Statut" in totals.columns
    assert set(totals["Statut"]) <= set(STATUS_LABELS.values())
    row = totals[totals["Indicateur"].str.startswith("Coût total")]
    assert list(row["Statut"]) == ["hypothèse"]


def _replay_note_shown(page, monkeypatch, ctx, calm_plan, legs, land, scenario):
    from cruise.app.texts import REPLAY_NOTE

    _live(monkeypatch, ctx, calm_plan, legs, land)
    if page == "alerts":
        _alerts(monkeypatch, ctx, calm_plan, legs, land, _never)
    at = run_page(page)
    at.session_state["scenario"] = scenario
    at.run()
    assert not at.exception
    return any(c.value == REPLAY_NOTE for c in at.caption)


@pytest.mark.parametrize("page", ["map", "alerts"])
def test_replay_note_follows_the_snapshot_kind(monkeypatch, calm_ctx, calm_plan, legs, land, page):
    replay = dataclasses.replace(calm_ctx, snap=dataclasses.replace(calm_ctx.snap, kind="replay"))
    assert _replay_note_shown(page, monkeypatch, replay, calm_plan, legs, land, "calm")
    assert not _replay_note_shown(page, monkeypatch, calm_ctx, calm_plan, legs, land, "jul_2025")
