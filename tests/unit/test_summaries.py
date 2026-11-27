import numpy as np
import pytest
import shapely

from cruise.data.seed_files import Param
from cruise.data.zones import Zone
from cruise.weather.snapshot import SnapshotError, WeatherSnapshot
from cruise.weather.summaries import zone_conditions


@pytest.mark.unit
def test_alert_levels(scen, wzones, params):
    df = zone_conditions(scen["mistral_2025_03"], wzones, (0, 168), params).set_index("zone_id")
    assert df.loc["LION", "alert_level"] == "rouge"
    calm = zone_conditions(scen["calm"], wzones, (0, 168), params)
    assert set(calm["alert_level"]) == {"vert"}


@pytest.mark.unit
def test_july_lion_is_not_red(scen, wzones, params):
    df = zone_conditions(scen["jul_2025"], wzones, (0, 168), params).set_index("zone_id")
    assert df.loc["LION", "alert_level"] != "rouge"


@pytest.mark.unit
def test_every_weather_zone_has_a_lattice_point(scen, wzones):
    s = scen["calm"]
    for zid, z in wzones.items():
        assert shapely.contains_xy(z.geometry, s.lon, s.lat).any(), zid


@pytest.mark.unit
def test_summary_values_match_a_direct_computation(scen, wzones, params):
    s = scen["mistral_2025_03"]
    df = zone_conditions(s, wzones, (0, 168), params).set_index("zone_id")
    pts = shapely.contains_xy(wzones["LION"].geometry, s.lon, s.lat)
    t0 = int((s.replay_t0 - s.times[0]) / np.timedelta64(1, "h"))
    hs = s.fields["wave_height"][t0 : t0 + 169][:, pts]
    assert df.loc["LION", "hs_max"] == pytest.approx(np.nanmax(hs))
    assert df.loc["LION", "hours_hs_above_comf"] == int((np.nanmax(hs, axis=1) > 2.5).sum())


def _snap(hs, wind, t0="2025-03-01T00"):
    t = np.datetime64(t0, "h")
    n = len(hs)
    f = {
        "wave_height": np.array(hs, np.float32).reshape(n, 1),
        "wind_speed_10m": np.array(wind, np.float32).reshape(n, 1),
        "wind_gusts_10m": np.array(wind, np.float32).reshape(n, 1) * 1.3,
    }
    return WeatherSnapshot(
        "x", "replay", t + np.arange(n) * np.timedelta64(1, "h"),
        np.array([40.0]), np.array([5.0]), f, t, {},
    )  # fmt: skip


def _zone(x0, x1):
    return {
        "Z": Zone("Z", "WeatherZone", "WEATHER", "z", shapely.box(x0, 39, x1, 41), ("ASSUMPTION",))
    }


@pytest.fixture
def thresholds():
    return {
        k: Param(k, v, "", "ASSUMPTION", "", "assumed", "")
        for k, v in (("h_safe_m", 5.0), ("h_comf_m", 2.5), ("w_safe_kn", 45.0))
    }


@pytest.mark.unit
@pytest.mark.parametrize(
    ("hs", "wind", "level"),
    [
        ([1, 2.4], [10, 44], "vert"),
        ([1, 2.5], [10, 10], "orange"),
        ([1, 5.0], [10, 10], "rouge"),
        ([1, 1], [10, 45], "rouge"),
    ],
)
def test_thresholds_are_inclusive(hs, wind, level, thresholds):
    df = zone_conditions(_snap(hs, wind), _zone(4, 6), (0, 1), thresholds)
    assert df.loc[0, "alert_level"] == level


@pytest.mark.unit
def test_hours_above_comfort_counts_strictly_above(thresholds):
    df = zone_conditions(_snap([2.5, 2.6, 3.0, 1.0], [0] * 4), _zone(4, 6), (0, 3), thresholds)
    assert df.loc[0, "hours_hs_above_comf"] == 2


@pytest.mark.unit
def test_zone_without_point_is_unknown(thresholds):
    df = zone_conditions(_snap([9, 9], [99, 99]), _zone(10, 12), (0, 1), thresholds)
    assert df.loc[0, "alert_level"] == "inconnu" and np.isnan(df.loc[0, "hs_max"])


@pytest.mark.unit
@pytest.mark.parametrize(("hs", "wind"), [([np.nan, np.nan], [0, 0]), ([1, 1], [np.nan, np.nan])])
def test_missing_hs_or_wind_is_unknown_not_safe(hs, wind, thresholds):
    df = zone_conditions(_snap(hs, wind), _zone(4, 6), (0, 1), thresholds)
    assert df.loc[0, "alert_level"] == "inconnu"


@pytest.mark.unit
def test_known_red_stays_red_when_the_other_variable_is_missing(thresholds):
    df = zone_conditions(_snap([np.nan, np.nan], [50, 50]), _zone(4, 6), (0, 1), thresholds)
    assert df.loc[0, "alert_level"] == "rouge"


@pytest.mark.unit
def test_window_outside_snapshot_raises(thresholds):
    with pytest.raises(SnapshotError):
        zone_conditions(_snap([1, 1], [1, 1]), _zone(4, 6), (0, 5), thresholds)
