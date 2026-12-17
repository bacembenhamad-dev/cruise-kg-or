import pytest

from cruise.app.texts import ENERGY_PARAMS, EQUATIONS, KG_HINT, SHIP_FACTS
from tests.app_helpers import fresh_caches as fresh_caches
from tests.app_helpers import run_page
from tests.constants import COMPAT_2026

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
