import pytest

from cruise.app import data
from cruise.app.texts import KG_EMPTY
from tests.app_helpers import fresh_caches as fresh_caches

pytestmark = pytest.mark.unit


class Up:
    def verify_connectivity(self):
        return None


def test_unreachable_neo4j(monkeypatch):
    def down(*a, **k):
        raise RuntimeError("Neo4j injoignable sur bolt://neo4j:7687 : lancez `make up`")

    monkeypatch.setattr("cruise.kg.driver.get_driver", down)
    msg = data.kg_problem()
    assert "Neo4j injoignable sur bolt://neo4j:7687" in msg and "make up" in msg


@pytest.mark.parametrize(("seeded", "expected"), [(False, KG_EMPTY), (True, None)])
def test_empty_or_seeded_graph(monkeypatch, seeded, expected):
    monkeypatch.setattr("cruise.kg.driver.get_driver", Up)
    monkeypatch.setattr("cruise.kg.queries.is_seeded", lambda driver, imo: seeded)
    assert data.kg_problem() == expected


def test_stopped_neo4j_after_the_driver_is_cached_gives_one_french_message(monkeypatch):
    from neo4j.exceptions import ServiceUnavailable

    class Down:
        def verify_connectivity(self):
            raise ServiceUnavailable("gone")

    def never(*a, **k):
        raise AssertionError("no retrying query once connectivity failed")

    monkeypatch.setattr("cruise.kg.driver.get_driver", Down)
    monkeypatch.setattr("cruise.kg.queries.is_seeded", never)
    msg = data.kg_problem()
    assert msg.startswith("Neo4j injoignable (ServiceUnavailable)") and msg.count("make up") == 1


def test_unreachable_message_names_make_up_once(monkeypatch):
    def down(*a, **k):
        raise RuntimeError("Neo4j injoignable sur bolt://neo4j:7687 : lancez `make up` et ...")

    monkeypatch.setattr("cruise.kg.driver.get_driver", down)
    assert data.kg_problem().count("make up") == 1
