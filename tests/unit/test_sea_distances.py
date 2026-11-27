import numpy as np
import pytest
from shapely.geometry import LineString

from cruise.data.distances import load_distance_matrix
from cruise.data.sea_graph import route_geometry
from cruise.models.dijkstra import NoRoute
from cruise.validation.sea_distances import sea_vs_pub151
from tests.constants import LEGS


@pytest.fixture(scope="module")
def table(sea_graph):
    return sea_vs_pub151(sea_graph, load_distance_matrix())


@pytest.mark.unit
def test_itinerary_legs_within_8_percent_of_pub151(table):  # spec §4 M1 / §9 E0
    df = table.set_index(["a", "b"])
    for a, b in LEGS:
        r = df.loc[(a, b), "ratio"] if (a, b) in df.index else df.loc[(b, a), "ratio"]
        assert 0.92 <= r <= 1.08, (a, b, r)


@pytest.mark.unit
def test_table_covers_every_published_pair_once(table):
    dm = load_distance_matrix()
    n_pub = int((dm.kind == "pub151").sum()) // 2
    assert len(table) == n_pub
    assert list(table.columns) == ["a", "b", "pub151_nm", "sea_nm", "ratio"]
    assert not table.duplicated(["a", "b"]).any()
    assert (table.ratio == table.sea_nm / table.pub151_nm).all()


@pytest.mark.unit
def test_route_geometry_is_a_lon_lat_line_between_the_ports(sea_graph):
    nm, line = route_geometry(sea_graph, "MRS", "BCN")
    ports = {
        p: (sea_graph.lon[sea_graph.index[p]], sea_graph.lat[sea_graph.index[p]])
        for p in ("MRS", "BCN")
    }
    assert tuple(line.coords[0]) == pytest.approx(ports["MRS"])
    assert tuple(line.coords[-1]) == pytest.approx(ports["BCN"])
    assert nm > 150
    back, _ = route_geometry(sea_graph, "BCN", "MRS")
    assert back == pytest.approx(nm)


@pytest.mark.unit
def test_route_geometry_raises_when_unreachable(sea_graph):
    from dataclasses import replace

    import numpy as np

    keep = ~np.isin(sea_graph.edges, [sea_graph.index["BCN"]]).any(axis=1)
    cut = replace(
        sea_graph,
        edges=sea_graph.edges[keep],
        nm=sea_graph.nm[keep],
        edge_kind=sea_graph.edge_kind[keep],
    )
    with pytest.raises(NoRoute):
        route_geometry(cut, "MRS", "BCN")


def _toy(edges, kinds, nm, edge_kind, lon, lat):
    from cruise.data.sea_graph import SeaGraph

    ids = list(kinds)
    return SeaGraph(
        ids=ids,
        lat=np.array(lat, dtype=float),
        lon=np.array(lon, dtype=float),
        kind=np.array(list(kinds.values())),
        edges=np.array(edges),
        nm=np.array(nm, dtype=float),
        edge_kind=np.array(edge_kind),
        index={s: i for i, s in enumerate(ids)},
    )


def _hub_graph():
    """A -G1- Q -G2- B through port Q (4 nm) or G1 - G3 - G2 by lanes (12 nm)."""
    kinds = {"A": "port", "Q": "port", "B": "port", "G1": "grid", "G2": "grid", "G3": "grid"}
    edges = [[0, 3], [3, 1], [1, 4], [4, 2], [3, 5], [5, 4]]
    return _toy(
        edges, kinds, [1, 1, 1, 1, 5, 5], ["access"] * 4 + ["lane"] * 2,
        lon=[0, 1, 2, 0.5, 1.5, 1], lat=[0, 0, 0, 0, 0, 1],
    )  # fmt: skip


@pytest.mark.unit
def test_route_geometry_does_not_transit_other_ports():
    nm, line = route_geometry(_hub_graph(), "A", "B")
    assert nm == pytest.approx(12.0)
    assert (1.0, 0.0) not in [tuple(c) for c in line.coords]  # Q is never a waypoint


@pytest.mark.unit
def test_route_geometry_avoid_drops_lanes_crossing_the_zone():
    from shapely.geometry import box

    from cruise.data.zones import Zone

    g = _hub_graph()
    wall = Zone("W", "RegulatoryZone", "MPA_NOGO", "w", box(0.9, 0.4, 1.1, 1.5), ("ASSUMPTION",))
    with pytest.raises(NoRoute, match=r"A.*B"):
        route_geometry(g, "A", "B", avoid=wall)
    side = Zone("S", "RegulatoryZone", "MPA_NOGO", "s", box(5, 5, 6, 6), ("ASSUMPTION",))
    assert route_geometry(g, "A", "B", avoid=side)[0] == pytest.approx(12.0)


@pytest.mark.unit
def test_no_route_names_both_ports(sea_graph):
    from dataclasses import replace

    keep = ~np.isin(sea_graph.edges, [sea_graph.index["BCN"]]).any(axis=1)
    cut = replace(
        sea_graph, edges=sea_graph.edges[keep], nm=sea_graph.nm[keep],
        edge_kind=sea_graph.edge_kind[keep],
    )  # fmt: skip
    with pytest.raises(NoRoute, match=r"MRS.*BCN"):
        route_geometry(cut, "MRS", "BCN")


@pytest.fixture(scope="module")
def it_mpa(zones):
    return zones["IT_MPA"]


@pytest.mark.unit
def test_published_legs_around_it_mpa_stay_within_8_percent(sea_graph, it_mpa):
    dm = load_distance_matrix()
    for a, b in LEGS:
        nm, line = route_geometry(sea_graph, a, b, avoid=it_mpa)
        pub = dm.nm[dm.ids.index(a), dm.ids.index(b)]
        assert 0.92 <= nm / pub <= 1.08, (a, b, nm / pub)
        lanes = LineString(line.coords[1:-1])  # without the two port access links
        assert not lanes.intersects(it_mpa.geometry), (a, b)


@pytest.mark.unit
def test_unconstrained_legs_did_cross_it_mpa(sea_graph, it_mpa):
    crossing = [
        (a, b)
        for a, b in LEGS
        if LineString(route_geometry(sea_graph, a, b)[1].coords[1:-1]).intersects(it_mpa.geometry)
    ]
    assert crossing  # the avoid test above is not vacuous
