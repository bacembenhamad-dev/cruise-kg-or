import pytest

from cruise.kg.queries import routing_rules
from cruise.models.routing import routing_context


@pytest.mark.integration
def test_routing_rules_from_the_graph(seeded, zones):
    rules = routing_rules(seeded, 9760512)
    assert rules.to_dict("records") == [
        {"zone_id": "IT_MPA", "regulation_id": "IT_MPA_2NM", "rule": "no_go"},
        {"zone_id": "FR_3NM", "regulation_id": "FR_OPENLOOP_3NM", "rule": "open_loop_ban"},
    ]
    ctx = routing_context(rules, zones)
    assert [z.id for z in ctx.no_go] == ["IT_MPA"]
    assert [z.id for z in ctx.open_loop_ban] == ["FR_3NM"]
