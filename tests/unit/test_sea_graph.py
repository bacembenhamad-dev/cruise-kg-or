import networkx as nx
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import LineString, Point, box

from cruise.data.geo import haversine_nm
from cruise.data.sea_graph import build_sea_graph
from cruise.data.seed_files import SeedError

ISLAND = box(1.35, 1.35, 1.65, 1.65)
STRIP = box(0.0, 0.29, 2.0, 0.31)  # thin land between grid rows 0.2 and 0.4


def _ports(rows):
    return pd.DataFrame(rows, columns=["id", "lat", "lon"])


@pytest.mark.unit
def test_nodes_on_land_are_dropped():
    g = build_sea_graph(ISLAND, _ports([]), (0, 0, 3, 3), 0.1, 15, 1.5)
    assert not any(ISLAND.contains(Point(x, y)) for x, y in zip(g.lon, g.lat, strict=True))


@pytest.mark.unit
def test_lane_crossing_thin_land_is_dropped():
    g = build_sea_graph(STRIP, _ports([]), (0, 0, 2, 1), 0.2, 15, 1.5)
    segs = [LineString([(g.lon[a], g.lat[a]), (g.lon[b], g.lat[b])]) for a, b in g.edges]
    assert segs and not any(s.intersects(STRIP) for s in segs)


@pytest.mark.unit
def test_port_on_land_links_within_clearance():
    land = box(0.0, 0.0, 1.0, 3.0)  # port sits 0.5 nm inside the coast
    g = build_sea_graph(land, _ports([("P", 1.5, 1.0 - 0.5 / 60)]), (0, 0, 3, 3), 0.1, 15, 1.5)
    assert (g.edge_kind[np.any(g.edges == g.index["P"], axis=1)] == "access").sum() >= 1


@pytest.mark.unit
def test_unreachable_port_names_itself():
    with pytest.raises(SeedError, match="INLAND"):
        build_sea_graph(box(0, 0, 3, 3), _ports([("INLAND", 1.5, 1.5)]), (0, 0, 4, 4), 0.1, 15, 1.5)


@pytest.mark.unit
def test_real_graph(sea_graph):
    real = sea_graph
    assert 1500 <= (real.kind == "grid").sum() <= 4000
    assert {"MRS", "BCN", "LGO", "PMO", "NAP", "LIV"} <= set(real.ids)
    a, b = real.edges[0]
    assert real.nm[0] == pytest.approx(
        haversine_nm(real.lat[a], real.lon[a], real.lat[b], real.lon[b])
    )
    g = nx.Graph()
    g.add_edges_from(map(tuple, real.edges))
    assert nx.has_path(g, real.index["MRS"], real.index["LGO"])


def _reached_from(g, start: int) -> np.ndarray:
    adj = g.adjacency()
    seen = np.zeros(len(g.ids), dtype=bool)
    seen[start] = True
    todo = [start]
    while todo:
        for v, _ in adj[todo.pop()]:
            if not seen[v]:
                seen[v] = True
                todo.append(v)
    return seen


@pytest.mark.unit
def test_real_graph_every_node_reaches_marseille(sea_graph):
    assert _reached_from(sea_graph, sea_graph.index["MRS"]).all()


@pytest.mark.unit
def test_sea_pocket_without_port_is_dropped():
    lake = box(1.25, 1.25, 1.75, 1.75)  # sea inside an island: no lane leaves it
    land = box(1.0, 1.0, 2.0, 2.0).difference(lake)
    whole = build_sea_graph(land, _ports([]), (0, 0, 3, 3), 0.1, 15, 1.5)  # no port: kept whole
    assert whole.n_dropped == 0
    assert sum(lake.contains(Point(x, y)) for x, y in zip(whole.lon, whole.lat)) == 25
    g = build_sea_graph(land, _ports([("P", 0.5, 0.5)]), (0, 0, 3, 3), 0.1, 15, 1.5)
    grid = g.kind == "grid"
    assert not any(lake.contains(Point(x, y)) for x, y in zip(g.lon[grid], g.lat[grid]))
    assert g.n_dropped == len(whole.ids) - grid.sum() >= 25  # lake + nodes on the coast line
    assert g.edges.max() < len(g.ids) and g.index == {s: i for i, s in enumerate(g.ids)}
    assert _reached_from(g, g.index["P"]).all()


@pytest.mark.unit
def test_spe_needs_its_clearance_override(land):
    from cruise.config import load_config
    from cruise.data.fleet import load_ports

    s = load_config()["sea_graph"]
    args = (land, load_ports(), tuple(s["bbox"]), s["res_deg"], s["port_link_nm"])
    with pytest.raises(SeedError, match="SPE"):
        build_sea_graph(*args, s["port_clearance_nm"], {})
    g = build_sea_graph(*args, s["port_clearance_nm"], s["port_clearance_overrides_nm"])
    assert "SPE" in g.index


@pytest.mark.unit
def test_land_mask_reaches_past_the_bbox_edge(land, sea_graph):
    import shapely

    # Algeria on the bottom edge, Spain on the west edge: the mask must contain, not border, them.
    for lon, lat in [(5.0, 35.0), (3.0, 35.0), (-0.5, 40.0)]:
        assert land.contains(Point(lon, lat))
    grid = sea_graph.kind == "grid"
    assert not shapely.contains_xy(land, sea_graph.lon[grid], sea_graph.lat[grid]).any()
