from pathlib import Path

import numpy as np
import pytest

from cruise.data.distances import load_distance_matrix, triangle_violations
from cruise.data.geo import haversine_nm

LEGS = [
    ("MRS", "BCN"),
    ("BCN", "LGO"),
    ("LGO", "PMO"),
    ("PMO", "NAP"),
    ("NAP", "LIV"),
    ("LIV", "MRS"),
]


@pytest.fixture(scope="module")
def dm():
    return load_distance_matrix(Path("seed"))


def _ix(dm, a, b):
    return dm.ids.index(a), dm.ids.index(b)


@pytest.mark.unit
def test_haversine_marseille_barcelona_is_lower_bound():
    assert haversine_nm(43.3194, 5.3547, 41.3667, 2.1833) < 189


@pytest.mark.unit
def test_haversine_one_degree_of_latitude_is_60_nm():
    assert haversine_nm(0, 0, 1, 0) == pytest.approx(60.04, abs=0.01)


@pytest.mark.unit
def test_gc_pairs_keep_their_kind(dm):
    assert dm.kind[_ix(dm, "BCN", "CIV")] == "gc"


@pytest.mark.unit
def test_itinerary_legs_are_published(dm):
    for a, b in LEGS:
        assert dm.kind[_ix(dm, a, b)] == "pub151"


@pytest.mark.unit
def test_itinerary_leg_values(dm):
    nm = [dm.nm[_ix(dm, a, b)] for a, b in LEGS]
    assert nm == [189, 487, 188, 170, 267, 236]


@pytest.mark.unit
def test_matrix_is_symmetric_and_complete(dm):
    assert np.array_equal(dm.nm, dm.nm.T) and np.array_equal(dm.kind, dm.kind.T)
    assert np.isfinite(dm.nm).all() and (np.diag(dm.nm) == 0).all()


@pytest.mark.unit
def test_published_distance_is_never_below_great_circle(dm):
    pub = np.argwhere(dm.kind == "pub151")
    gc = [dm.gc_nm[i, j] for i, j in pub]
    assert all(dm.nm[i, j] >= g for (i, j), g in zip(pub, gc, strict=True))


@pytest.mark.unit
def test_triangle_violation_is_reported(dm):
    i, j = _ix(dm, "MRS", "BCN")
    bad_nm = dm.nm.copy()
    bad_nm[i, j] = bad_nm[j, i] = 900.0  # longer than MRS -> PMI -> BCN (300 + 140)
    bad = type(dm)(ids=dm.ids, nm=bad_nm, kind=dm.kind, gc_nm=dm.gc_nm, source=dm.source)
    hits = {(a, b) for a, b, _, _ in triangle_violations(bad)}
    assert ("BCN", "MRS") in hits or ("MRS", "BCN") in hits
