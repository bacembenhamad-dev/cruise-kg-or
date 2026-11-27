import pytest

from cruise.data.sea_graph import load_sea_graph
from cruise.kg.queries import sea_graph_export
from cruise.models.dijkstra import shortest_path


def _adj(nodes, edges):
    pos = {n: i for i, n in enumerate(nodes["id"])}
    adj = [[] for _ in range(len(nodes))]
    for a, b, nm in zip(edges["a"], edges["b"], edges["nm"], strict=True):
        adj[pos[a]].append((pos[b], nm))
        adj[pos[b]].append((pos[a], nm))
    return adj


def _ix(nodes, *ids):
    pos = {n: i for i, n in enumerate(nodes["id"])}
    return tuple(pos[i] for i in ids)


def _nearest(nodes, lat, lon):
    d = (nodes["lat"] - lat) ** 2 + (nodes["lon"] - lon) ** 2
    return nodes.loc[d.idxmin()]


@pytest.mark.integration
def test_export_round_trips_the_python_graph(seeded):
    nodes, edges = sea_graph_export(seeded)
    g = load_sea_graph()
    assert set(nodes["id"]) == set(g.ids) and len(edges) == len(g.edges)
    assert set(nodes["kind"]) == {"grid", "port"} and set(edges["kind"]) == {"lane", "access"}


@pytest.mark.integration
def test_dijkstra_on_export_equals_python(seeded):
    nodes, edges = sea_graph_export(seeded)
    d_kg, _ = shortest_path(_adj(nodes, edges), *_ix(nodes, "MRS", "BCN"))
    g = load_sea_graph()
    d_py, _ = shortest_path(g.adjacency(), g.index["MRS"], g.index["BCN"])
    assert d_kg == pytest.approx(d_py)


@pytest.mark.integration
def test_waypoint_zones(seeded):
    nodes, _ = sea_graph_export(seeded)
    near = _nearest(nodes, 42.5, 4.0)
    assert {"NWMED_PSSA", "LION"} <= set(near["zones"])
    assert "MED" not in set(near["zones"])


@pytest.mark.integration
def test_ports_have_no_zones_and_zone_lists_are_sorted(seeded):
    nodes, _ = sea_graph_export(seeded)
    assert all(z == [] for z in nodes.loc[nodes["kind"] == "port", "zones"])
    assert all(list(z) == sorted(z) for z in nodes["zones"])


@pytest.mark.integration
def test_pssa_regulation_applies_to_zone(seeded):
    rows, _, _ = seeded.execute_query(
        "MATCH (:Regulation {id:'NWMED_PSSA'})-[:APPLIES_TO]->(z:RegulatoryZone) RETURN z.id AS id"
    )
    assert [r["id"] for r in rows] == ["NWMED_PSSA"]


@pytest.mark.integration
def test_zone_nodes_carry_wkt_area_and_sources(seeded):
    rows, _, _ = seeded.execute_query(
        "MATCH (z:RegulatoryZone) OPTIONAL MATCH (z)-[:SOURCED_FROM]->(s:Source) "
        "RETURN z.id AS id, z.area_nm2 AS area, z.wkt AS wkt, count(s) AS n"
    )
    zones = {r["id"]: r for r in rows}
    assert {"MED", "NWMED_PSSA", "FR_3NM"} <= set(zones)
    assert all(r["area"] > 0 and r["n"] >= 1 and r["wkt"] for r in zones.values())
    w, _, _ = seeded.execute_query("MATCH (z:WeatherZone) RETURN count(z) AS c")
    assert w[0]["c"] == 8


@pytest.mark.integration
def test_waypoints_are_points_and_lanes_stored_once(seeded):
    rows, _, _ = seeded.execute_query(
        "MATCH (a:Waypoint)-[l:SEA_LANE]->(b:Waypoint) "
        "RETURN count(l) AS c, count(DISTINCT [a.id, b.id]) AS d"
    )
    assert rows[0]["c"] == rows[0]["d"] > 0
    w, _, _ = seeded.execute_query(
        "MATCH (w:Waypoint) WHERE w.location IS NULL OR NOT w.seeded RETURN count(w) AS c"
    )
    assert w[0]["c"] == 0
