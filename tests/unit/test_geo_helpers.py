from math import cos, radians

import numpy as np
import pytest
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box

from cruise.data.build_geo import clip_to_bbox, geometry_from_shapes
from cruise.data.geo import (
    buffer_nm,
    from_local_nm,
    haversine_nm,
    haversine_nm_vec,
    line_nm,
    to_local_nm,
)


@pytest.mark.unit
def test_buffer_nm_is_isotropic():  # 3 nm east and 3 nm north of a point
    b = buffer_nm(Point(5.0, 43.0), 3.0)
    assert b.contains(Point(5.0 + 2.9 / (60 * cos(radians(43))), 43.0))
    assert not b.contains(Point(5.0 + 3.1 / (60 * cos(radians(43))), 43.0))
    assert b.contains(Point(5.0, 43.0 + 2.9 / 60)) and not b.contains(Point(5.0, 43.0 + 3.1 / 60))


@pytest.mark.unit
def test_line_nm_matches_haversine():
    assert line_nm(LineString([(5.3547, 43.3194), (2.1833, 41.3667)])) == pytest.approx(
        haversine_nm(43.3194, 5.3547, 41.3667, 2.1833)
    )


@pytest.mark.unit
def test_line_nm_sums_every_part():
    a = LineString([(5.0, 43.0), (6.0, 43.0)])
    b = LineString([(9.0, 40.0), (9.0, 41.0)])
    assert line_nm(MultiLineString([a, b])) == pytest.approx(line_nm(a) + line_nm(b))


@pytest.mark.unit
def test_local_nm_round_trip_and_scale():
    pt = Point(8.7519, 41.9278)
    back = from_local_nm(to_local_nm(pt))
    assert back.x == pytest.approx(pt.x, abs=1e-9) and back.y == pytest.approx(pt.y, abs=1e-9)
    d = to_local_nm(Point(5.0, 43.0)).distance(to_local_nm(Point(6.0, 43.0)))
    assert d == pytest.approx(haversine_nm(43.0, 5.0, 43.0, 6.0), rel=0.005)


@pytest.mark.unit
def test_clip_to_bbox():
    clipped = clip_to_bbox(box(-5, 30, 20, 50), (-0.5, 35.0, 16.5, 44.6))
    assert clipped.bounds == (-0.5, 35.0, 16.5, 44.6)
    assert clip_to_bbox(Point(30, 30), (-0.5, 35.0, 16.5, 44.6)).is_empty


@pytest.mark.unit
def test_geometry_from_shapes_unions_and_repairs():
    class Shape:  # pyshp shapes expose __geo_interface__
        def __init__(self, poly):
            self.__geo_interface__ = poly.__geo_interface__

    bowtie = Polygon([(0, 0), (2, 2), (2, 0), (0, 2)])  # invalid self-intersection
    merged = geometry_from_shapes([Shape(box(0, 0, 1, 1)), Shape(box(1, 0, 2, 1)), Shape(bowtie)])
    assert merged.is_valid
    assert merged.contains(Point(1.5, 0.5))


@pytest.mark.unit
def test_haversine_vec_matches_scalar():
    rng = np.random.default_rng(4)
    a, b = rng.uniform([35, -1], [45, 17], (20, 2)), rng.uniform([35, -1], [45, 17], (20, 2))
    got = haversine_nm_vec(a[:, 0], a[:, 1], b[:, 0], b[:, 1])
    assert got == pytest.approx([haversine_nm(*p, *q) for p, q in zip(a, b, strict=True)])
    assert haversine_nm_vec(40.0, 5.0, np.array([40.0, 41.0]), 5.0).shape == (2,)
