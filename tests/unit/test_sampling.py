import numpy as np
import pytest

from cruise.weather.sampling import arc_weather, graph_weather, time_indices
from cruise.weather.snapshot import SnapshotError, index_at
from tests.synthetic import line_graph, snapshot, with_storm


@pytest.mark.unit
def test_time_indices_match_index_at(scen):
    s = scen["mistral_2025_03"]
    hours = np.arange(-12.0, 179.0, 0.25)
    idx, out = time_indices(s, hours)
    assert not out.any() and idx.tolist() == [index_at(s, h) for h in hours]


@pytest.mark.unit
def test_time_indices_clip_and_flag_outside(scen):
    idx, out = time_indices(scen["calm"], np.array([-1.0, 0.0, 191.0, 200.0]))
    assert idx.tolist() == [0, 0, 191, 191] and out.tolist() == [True, False, False, True]
    with pytest.raises(SnapshotError):
        time_indices(scen["calm"], np.array([np.nan]))


@pytest.mark.unit
def test_every_graph_node_has_weather_within_40_nm(sea_graph, scen):  # measured max 31.5 nm
    for s in scen.values():
        assert (graph_weather(sea_graph, s, 40.0).point >= 0).all()


@pytest.mark.unit
def test_arc_weather_takes_the_worse_end_and_keeps_missing_as_nan():
    g = line_graph([42.0, 42.0, 42.0], [3.0, 3.5, 30.0])  # n2 is far from every point
    snap = snapshot(
        [42.0, 42.0],
        [3.0, 3.5],
        hs=np.array([[1.0, 4.0], [np.nan, np.nan]]),
        wind=np.full((2, 2), 10.0),
    )
    gw = graph_weather(g, snap, 40.0)
    assert gw.point.tolist() == [0, 1, -1]
    hs, wind, out = arc_weather(
        gw, np.array([0, 0, 0]), np.array([1, 2, 1]), np.array([0.0, 0.0, 1.0])
    )
    assert hs[0] == 4.0 and hs[1] == 1.0 and np.isnan(hs[2])
    assert wind.tolist() == [10.0, 10.0, 10.0] and not out.any()


@pytest.mark.unit
def test_with_storm_hits_nearby_points_and_hours_only():
    snap = snapshot([42.0, 42.0], [3.0, 9.0], hs=np.ones((5, 2)), wind=np.zeros((5, 2)))
    s = with_storm(snap, 42.0, 3.0, 30.0, hs=7.0, hours=[1, 2])
    assert s.fields["wave_height"].tolist() == [
        [1.0, 1.0],
        [7.0, 1.0],
        [7.0, 1.0],
        [1.0, 1.0],
        [1.0, 1.0],
    ]
    assert snap.fields["wave_height"].max() == 1.0
    assert (with_storm(snap, 42.0, 9.0, 30.0).fields["wave_height"][:, 1] == 7.0).all()


@pytest.mark.unit
def test_max_nm_boundary_is_kept():
    g = line_graph([42.0], [3.0])
    snap = snapshot([42.0], [3.5], hs=np.ones((1, 1)), wind=np.ones((1, 1)))
    from cruise.data.geo import haversine_nm

    d = haversine_nm(42.0, 3.0, 42.0, 3.5)
    assert graph_weather(g, snap, d).point.tolist() == [0]
    assert graph_weather(g, snap, d - 0.01).point.tolist() == [-1]
