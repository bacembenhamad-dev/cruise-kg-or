import pytest
from shapely.geometry import LineString, box

from cruise.data.geo import line_nm
from cruise.data.zones import Zone
from cruise.kg.seed_geo import zone_crossings


def _wz(zid, geom):
    return Zone(zid, "WeatherZone", "WEATHER", zid, geom, ("ASSUMPTION",))


@pytest.mark.unit
def test_stretch_on_a_shared_weather_edge_is_counted_once():
    zones = {"N": _wz("N", box(0, 1, 2, 2)), "S": _wz("S", box(0, 0, 2, 1))}
    line = LineString([(0.2, 1.5), (0.5, 1.0), (1.5, 1.0), (1.8, 0.5)])
    got = {c["z"]: c["nm"] for c in zone_crossings(line, zones)}
    assert sum(got.values()) == pytest.approx(line_nm(line), abs=0.2)
    assert got["N"] > got["S"] > 0  # the edge stretch goes to N, listed first


@pytest.mark.unit
def test_regulatory_overlaps_are_kept():
    reg = Zone("R", "RegulatoryZone", "ECA", "r", box(0, 0, 2, 2), ("ASSUMPTION",))
    zones = {"R": reg, "N": _wz("N", box(0, 1, 2, 2)), "S": _wz("S", box(0, 0, 2, 1))}
    line = LineString([(0.5, 0.5), (0.5, 1.5)])
    got = {c["z"]: c["nm"] for c in zone_crossings(line, zones)}
    assert got["R"] == pytest.approx(60.0, abs=0.1)
    assert got["N"] + got["S"] == pytest.approx(60.0, abs=0.1)
