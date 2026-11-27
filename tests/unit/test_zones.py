from pathlib import Path

import pytest
from shapely.geometry import Point, box, mapping

from cruise.data.geo import to_local_nm
from cruise.data.seed_files import SeedError
from cruise.data.zones import dms_to_deg, regulatory_zones, weather_zones
from tests.constants import BBOX


@pytest.mark.unit
def test_dms_to_deg():
    assert dms_to_deg(38, 39, 59.379) == pytest.approx(38.666494, abs=1e-6)


@pytest.mark.unit
def test_pssa_polygon(zones):
    pssa = zones["NWMED_PSSA"].geometry
    assert pssa.contains(Point(4.0, 42.5)) and pssa.contains(Point(9.0, 43.6))
    assert not pssa.contains(Point(5.0, 39.0)) and not pssa.contains(Point(2.7, 39.3))


@pytest.mark.unit
def test_french_3nm_band(zones):
    fr = to_local_nm(zones["FR_3NM"].geometry)
    assert fr.distance(to_local_nm(Point(5.3547, 43.3194))) < 0.5  # Marseille
    assert fr.distance(to_local_nm(Point(8.7519, 41.9278))) < 0.5  # Ajaccio
    assert not zones["FR_3NM"].geometry.contains(Point(5.0, 42.5))


@pytest.mark.unit
def test_zones_exclude_land(zones, land):
    assert zones["NWMED_PSSA"].geometry.intersection(land).area < 1e-9
    assert zones["FR_3NM"].geometry.intersection(land).area < 1e-9


@pytest.mark.unit
def test_zone_ids_types_and_sources(zones):
    expected = {
        "MED": "ECA",
        "NWMED_PSSA": "PSSA",
        "FR_3NM": "OPENLOOP_BAN",
    }
    assert expected.items() <= {z.id: z.type for z in zones.values()}.items()  # IT_MPA is optional
    assert all(z.kind == "RegulatoryZone" and z.source_ids for z in zones.values())
    assert zones["MED"].geometry.contains(Point(5.0, 40.0))


@pytest.mark.unit
def test_zone_sources_cite_the_law_and_the_land_they_subtract(zones):
    legal = {
        "MED": "IMO_MEPC361",
        "NWMED_PSSA": "IMO_MEPC380",
        "FR_3NM": "FR_D213",
        "IT_MPA": "IT_DM_20120302",
    }
    for zid, z in zones.items():  # every regulatory zone is clipped to Natural Earth sea
        assert z.source_ids[0] == legal[zid] and "NATURAL_EARTH" in z.source_ids, zid
    assert "OSM_IT_MPA" in zones["IT_MPA"].source_ids


@pytest.mark.unit
def test_weather_zones_are_disjoint(wzones):
    ids = list(wzones)
    for i, a in enumerate(ids):
        for b in ids[i + 1 :]:
            assert wzones[a].geometry.intersection(wzones[b].geometry).area < 1e-9
    assert wzones["LION"].geometry.contains(Point(4.63, 42.04))
    assert all(z.kind == "WeatherZone" and z.source_ids == ("ASSUMPTION",) for z in wzones.values())


@pytest.mark.unit
def test_it_mpa_only_when_file_exists(tmp_path, land):
    seed = tmp_path / "seed"
    (seed / "geo").mkdir(parents=True)
    for name in ("sources.csv", "geo/pssa_nwmed_mepc380.csv", "geo/france_wmed.geojson"):
        (seed / name).write_bytes((Path("seed") / name).read_bytes())
    assert "IT_MPA" not in regulatory_zones(seed, land, BBOX)

    import json

    feature = {"type": "Feature", "properties": {}, "geometry": mapping(box(9.9, 40.0, 10.0, 40.1))}
    (seed / "geo" / "it_mpa_osm.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": [feature]}), encoding="utf-8"
    )
    z = regulatory_zones(seed, land, BBOX)["IT_MPA"]
    assert z.type == "MPA_NOGO" and z.geometry.contains(Point(9.95, 40.05))


@pytest.mark.unit
def test_unknown_source_is_rejected(tmp_path, land):
    seed = tmp_path / "seed"
    (seed / "geo").mkdir(parents=True)
    (seed / "sources.csv").write_text(
        "id,title,publisher,url,retrieved,licence\n", encoding="utf-8"
    )
    (seed / "geo" / "weather_zones.csv").write_bytes(
        (Path("seed") / "geo" / "weather_zones.csv").read_bytes()
    )
    with pytest.raises(SeedError):
        weather_zones(seed, land)
