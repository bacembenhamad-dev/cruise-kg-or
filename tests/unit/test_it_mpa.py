import json
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import box

from cruise.data.build_geo import assemble_relation, non_state_reason
from cruise.data.sea_graph import SeaGraph, load_sea_graph, reachable_without
from cruise.data.zones import Zone, load_land, regulatory_zones
from tests.constants import BBOX


def _geojson(path: str) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))["features"]


def _line_graph() -> SeaGraph:
    """P1 - G - P2 along y = 0 (lanes), plus a detour P1 - D - P2 along y = 1."""
    ids = ["P1", "G", "P2", "D"]
    lon = np.array([0.0, 1.0, 2.0, 1.0])
    lat = np.array([0.0, 0.0, 0.0, 1.0])
    edges = np.array([[0, 1], [1, 2], [0, 3], [3, 2]])
    return SeaGraph(
        ids=ids,
        lat=lat,
        lon=lon,
        kind=np.array(["port", "grid", "port", "grid"]),
        edges=edges,
        nm=np.array([60.0, 60.0, 85.0, 85.0]),
        edge_kind=np.array(["lane", "lane", "access", "access"]),
        index={s: i for i, s in enumerate(ids)},
    )


def _zone(geom) -> Zone:
    return Zone("Z", "RegulatoryZone", "MPA_NOGO", "test", geom, ("ASSUMPTION",))


@pytest.mark.unit
def test_reachable_without_wall_cuts_port_off():
    g = _line_graph()
    # the wall crosses both lanes at x in (0.4, 0.6) and (1.4, 1.6); access links are exempt
    wall = box(0.4, -0.5, 1.6, 0.5)
    assert reachable_without(g, _zone(wall), ports=("P1", "P2")) == []
    # all four edges lane-kind: the wall now isolates P1 from P2
    g2 = SeaGraph(**{**g.__dict__, "edge_kind": np.array(["lane"] * 4)})
    cut = reachable_without(g2, _zone(box(0.4, -0.5, 1.6, 1.5)), ports=("P1", "P2"))
    assert cut == ["P1", "P2"]


@pytest.mark.unit
def test_reachable_without_zone_to_the_side():
    g = _line_graph()
    g = SeaGraph(**{**g.__dict__, "edge_kind": np.array(["lane"] * 4)})
    assert reachable_without(g, _zone(box(5, 5, 6, 6)), ports=("P1", "P2")) == []


@pytest.mark.unit
def test_reachable_without_ports_are_not_transit_hubs():
    """P1 - D - P3 - E - P2 by access links only: P2 is reached from P1 only through P3."""
    ids = ["P1", "D", "P3", "E", "P2"]
    g = SeaGraph(
        ids=ids,
        lat=np.zeros(5),
        lon=np.arange(5, dtype=float),
        kind=np.array(["port", "grid", "port", "grid", "port"]),
        edges=np.array([[0, 1], [1, 2], [2, 3], [3, 4]]),
        nm=np.full(4, 60.0),
        edge_kind=np.array(["access"] * 4),
        index={s: i for i, s in enumerate(ids)},
    )
    far = _zone(box(50, 50, 51, 51))
    assert reachable_without(g, far, ports=("P1", "P3")) == []
    assert reachable_without(g, far, ports=("P1", "P2")) == ["P1", "P2"]


@pytest.mark.unit
def test_relation_assembled_from_member_ways():
    way = lambda pts: {  # noqa: E731
        "type": "way",
        "role": "outer",
        "geometry": [{"lat": y, "lon": x} for x, y in pts],
    }
    rel = {
        "type": "relation",
        "id": 7,
        "tags": {"name": "X"},
        "members": [
            way([(0, 0), (1, 0), (1, 1)]),
            way([(1, 1), (0, 1), (0, 0)]),
            {"type": "relation", "ref": 9, "role": "subarea"},
        ],
    }
    poly = assemble_relation(rel)
    assert poly is not None and poly.area == pytest.approx(1.0)
    assert assemble_relation({**rel, "members": rel["members"][:1]}) is None


@pytest.mark.unit
def test_reference_sites_present():
    names = " | ".join(f["properties"]["name"] for f in _geojson("seed/geo/it_mpa_osm.geojson"))
    assert "Arcipelago Toscano" in names and "Capo Gallo" in names


@pytest.mark.unit
def test_non_state_reserves_are_not_in_the_file():
    feats = _geojson("seed/geo/it_mpa_osm.geojson")
    names = " | ".join(f["properties"]["name"] for f in feats)
    for gone in ("Gianola", "Villa Tiberio", "Monte Orlando", "Ieranto"):
        assert gone not in names, gone
    tags = [f["properties"]["tags"] for f in feats]
    assert not any("Oasi" in t.get("protection_title", "") for t in tags)
    assert not any("FAI" in t.get("operator", "") + t.get("owner", "") for t in tags)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("tags", "excluded"),
    [
        ({"name": "Oasi blu di Gianola", "protection_title": "Oasi marina"}, True),
        ({"name": "X", "operator": "FAI - Fondo per l'Ambiente Italiano"}, True),
        ({"name": "Area naturale Baia di Ieranto"}, True),
        ({"name": "Area Marina Protetta Punta Campanella"}, False),
        ({"name": "Riserva naturale marina Isole Egadi", "operator": "Fairway Ltd"}, False),
    ],
)
def test_non_state_filter(tags, excluded):
    assert (non_state_reason(tags) is not None) == excluded


@pytest.mark.unit
def test_itinerary_ports_stay_reachable():
    z = regulatory_zones(Path("seed"), load_land(), BBOX)["IT_MPA"]
    assert reachable_without(load_sea_graph(), z) == []
