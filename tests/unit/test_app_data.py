import pytest

from cruise.app import data
from cruise.app.texts import KG_EMPTY
from tests.app_helpers import fresh_caches as fresh_caches

pytestmark = pytest.mark.unit


def test_unreachable_neo4j(monkeypatch):
    def down(*a, **k):
        raise RuntimeError("Neo4j injoignable sur bolt://neo4j:7687")

    monkeypatch.setattr("cruise.kg.driver.get_driver", down)
    msg = data.kg_problem()
    assert "Neo4j injoignable sur bolt://neo4j:7687" in msg and "make up" in msg


@pytest.mark.parametrize(("seeded", "expected"), [(False, KG_EMPTY), (True, None)])
def test_empty_or_seeded_graph(monkeypatch, seeded, expected):
    monkeypatch.setattr("cruise.kg.driver.get_driver", object)
    monkeypatch.setattr("cruise.kg.queries.is_seeded", lambda driver, imo: seeded)
    assert data.kg_problem() == expected
