import pytest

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
