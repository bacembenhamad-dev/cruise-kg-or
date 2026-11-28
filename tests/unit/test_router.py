import numpy as np
import pytest
import shapely

from cruise.data.sea_graph import edge_lines, lane_mask
from cruise.data.seed_files import SeedError
from cruise.models.routing import LegRouter, routing_context
from tests.constants import KG_RULES


@pytest.mark.unit
def test_routing_context_from_rules(zones):
    ctx = routing_context(KG_RULES, zones)
    assert [z.id for z in ctx.no_go] == ["IT_MPA"]
    assert [z.id for z in ctx.open_loop_ban] == ["FR_3NM"]


@pytest.mark.unit
@pytest.mark.parametrize("col, bad", [("zone_id", "NOPE"), ("rule", "maybe")])
def test_routing_context_rejects_unknown_zone_or_rule(zones, col, bad):
    df = KG_RULES.copy()
    df.loc[0, col] = bad
    with pytest.raises(SeedError, match=bad):
        routing_context(df, zones)


@pytest.mark.unit
def test_lane_mask_of_two_zones_is_both_masks(sea_graph, zones):
    it, fr = zones["IT_MPA"], zones["FR_3NM"]
    both = lane_mask(sea_graph, (it, fr))
    assert (both == (lane_mask(sea_graph, (it,)) & lane_mask(sea_graph, (fr,)))).all()


@pytest.mark.unit
def test_router_arcs_and_masks(sea_graph, zones):
    g = sea_graph
    r = LegRouter(g, routing_context(KG_RULES, zones))
    assert len(r.tails) == 2 * len(g.edges)
    assert r.arc_id[(int(r.tails[7]), int(r.heads[7]))] == 7
    m = r.arc_mask("MRS", "BCN")
    acc = m & (g.edge_kind[r.arc_edge] == "access")
    ports = {g.ids[i] for i in np.r_[r.tails[acc], r.heads[acc]] if g.kind[i] == "port"}
    assert ports == {"MRS", "BCN"}
    lanes = edge_lines(g)[r.arc_edge[m & ~acc]]
    assert not shapely.intersects(zones["IT_MPA"].geometry, lanes).any()
    fr_lines = edge_lines(g)[r.arc_edge[r.compliant]]
    assert r.compliant.any() and shapely.intersects(zones["FR_3NM"].geometry, fr_lines).all()
