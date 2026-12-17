import pandas as pd
import pytest

from cruise.app.texts import ENERGY_PARAMS, EQUATIONS, KG_HINT, SHIP_FACTS
from cruise.kg.runs import RUN_LIST_COLUMNS
from cruise.models.dijkstra import NoRoute
from cruise.models.m2 import m2_context
from cruise.models.m2_lp import ScheduleInfeasible
from tests.app_helpers import fresh_caches as fresh_caches
from tests.app_helpers import run_page
from tests.constants import COMPAT_2026
from tests.kg_fakes import fake_kg

pytestmark = pytest.mark.unit


def test_ship_page_with_the_graph(monkeypatch):
    monkeypatch.setattr("cruise.app.data.kg_problem", lambda: None)
    monkeypatch.setattr("cruise.app.data.compatible_ports", lambda: COMPAT_2026)
    at = run_page("ship")
    assert not at.exception and at.title[0].value == "Fiche navire"
    assert len(at.metric) == len(SHIP_FACTS) + len(ENERGY_PARAMS)
    assert any("LGO" in w.value for w in at.warning)  # La Goulette draft conflict


def test_ship_page_without_the_graph(monkeypatch):
    monkeypatch.setattr("cruise.app.data.kg_problem", lambda: "Neo4j injoignable" + KG_HINT)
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
    monkeypatch.setattr("cruise.app.data.kg_problem", lambda: "Neo4j injoignable" + KG_HINT)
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
