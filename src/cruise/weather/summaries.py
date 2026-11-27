"""Per-zone weather summaries of a scenario over a time window (feeds CONDITIONS in the graph)."""

import numpy as np
import pandas as pd
import shapely

from cruise.data.seed_files import Param
from cruise.data.zones import Zone
from cruise.weather.snapshot import WeatherSnapshot, index_at

COLUMNS = ["zone_id", "hs_max", "wind_max", "gust_max", "hours_hs_above_comf", "alert_level"]


def _max_over_points(a: np.ndarray) -> np.ndarray:
    """NaN-ignoring max over the last axis (NaN where every value is NaN, without warning)."""
    return np.fmax.reduce(a, axis=-1)


def zone_conditions(
    snap: WeatherSnapshot,
    zones: dict[str, Zone],
    hours: tuple[float, float],
    params: dict[str, Param],
) -> pd.DataFrame:
    """Worst weather of each zone over every integer hour h in [hours[0], hours[1]].

    Uses the snapshot points inside each zone (full geometry). hs_max / wind_max / gust_max
    are maxima over those points and hours; hours_hs_above_comf counts the hours whose zone
    maximum Hs exceeds h_comf_m. alert_level is "rouge" if hs_max >= h_safe_m or
    wind_max >= w_safe_kn, "orange" if hs_max >= h_comf_m, else "vert". Missing data never
    reads as safe: when Hs or wind is NaN at every point and hour, the level is "inconnu"
    unless the known variable alone already makes it "rouge". A zone without any snapshot
    point has NaN values and "inconnu".

    Raises:
        SnapshotError: if an hour falls outside the snapshot window.
    """
    h_safe, h_comf, w_safe = (params[k].value for k in ("h_safe_m", "h_comf_m", "w_safe_kn"))
    steps = np.arange(int(np.ceil(hours[0])), int(np.floor(hours[1])) + 1)
    idx = np.array([index_at(snap, float(h)) for h in steps])
    rows = []
    for zid, z in zones.items():
        pts = np.flatnonzero(shapely.contains_xy(z.geometry, snap.lon, snap.lat))
        if len(pts) == 0:
            rows.append((zid, np.nan, np.nan, np.nan, 0, "inconnu"))
            continue

        def per_hour(field: str, pts=pts) -> np.ndarray:
            return _max_over_points(snap.fields[field][np.ix_(idx, pts)])

        hs_h = per_hour("wave_height")
        hs, wind, gust = (
            float(np.fmax.reduce(a))
            for a in (hs_h, per_hour("wind_speed_10m"), per_hour("wind_gusts_10m"))
        )
        n_comf = int(np.sum(hs_h > h_comf))
        if hs >= h_safe or wind >= w_safe:  # NaN compares False
            level = "rouge"
        elif np.isnan(hs) or np.isnan(wind):
            level = "inconnu"
        elif hs >= h_comf:
            level = "orange"
        else:
            level = "vert"
        rows.append((zid, hs, wind, gust, n_comf, level))
    return pd.DataFrame(rows, columns=COLUMNS)
