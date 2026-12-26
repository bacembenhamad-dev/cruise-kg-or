import pytest
from streamlit.testing.v1 import AppTest

from cruise.app.texts import EGCS_LABELS, PAGES, SCENARIO_LABELS
from cruise.app.ui import DEFAULT_CHOICE
from cruise.config import load_config
from cruise.data.seed_files import load_parameters
from cruise.weather.snapshot import load_scenarios
from tests.app_helpers import APP
from tests.app_helpers import fresh_caches as fresh_caches

pytestmark = pytest.mark.unit

MAIN = APP / "main.py"


def test_scenario_labels_cover_the_frozen_scenarios():
    assert set(SCENARIO_LABELS) == set(load_scenarios())


def test_default_choice():
    assert DEFAULT_CHOICE.scenario == "calm"
    assert DEFAULT_CHOICE.h_max_m == load_parameters()["h_safe_m"].value
    assert DEFAULT_CHOICE.egcs == load_config()["routing"]["egcs_mode"]
    assert set(EGCS_LABELS) == {"hybrid", "open_loop"}


def test_six_pages_in_spec_order():
    assert [p.title for p in PAGES] == [
        "Fiche navire",
        "Carte & itinéraire",
        "Optimisation & Pareto",
        "Scénarios comparés",
        "Alertes & conformité",
        "Méthode & sources",
    ]
    assert all((MAIN.parent / p.path).is_file() for p in PAGES)


def test_app_starts_on_the_ship_page_even_without_neo4j(monkeypatch):
    def down(*a, **k):
        raise RuntimeError("Neo4j injoignable")

    monkeypatch.setattr("cruise.kg.driver.get_driver", down)
    at = AppTest.from_file(str(MAIN), default_timeout=60).run()
    assert not at.exception
    assert at.title[0].value == "Fiche navire"
    assert at.sidebar.selectbox(key="scenario").value == "calm"
    assert at.sidebar.number_input(key="h_max_m").value == 5.0
    assert at.sidebar.selectbox(key="egcs").value == "hybrid"


def test_cloud_entry_point_starts_the_same_app(monkeypatch):
    def down(*a, **k):
        raise RuntimeError("Neo4j injoignable")

    monkeypatch.setattr("cruise.kg.driver.get_driver", down)
    at = AppTest.from_file(str(APP.parents[2] / "streamlit_app.py"), default_timeout=60).run()
    assert not at.exception
    assert at.title[0].value == "Fiche navire"


def test_delta_text_drops_zero_deltas_at_the_displayed_precision():
    from cruise.app.ui import delta_text

    assert delta_text(0.04, 1) is None and delta_text(-0.4, 0) is None
    assert delta_text(-5612.4, 0) == "-5\u202f612" and delta_text(0.06, 1) == "0,1"
