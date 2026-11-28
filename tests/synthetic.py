"""Synthetic weather and graph builders shared by the routing tests."""

import dataclasses

import numpy as np

from cruise.data.geo import haversine_nm_vec
from cruise.data.sea_graph import SeaGraph
from cruise.weather.snapshot import UNITS, WeatherSnapshot

_H = np.timedelta64(1, "h")


def snapshot(lat, lon, hs, wind, t0: str = "2026-07-20T17") -> WeatherSnapshot:
    """Synthetic snapshot: `hs` and `wind` have shape (t, p), other fields are zeros."""
    hs, wind = np.asarray(hs, dtype=np.float32), np.asarray(wind, dtype=np.float32)
    t0_ = np.datetime64(t0, "h")
    fields = {v: np.zeros_like(hs) for v in UNITS}
    fields["wave_height"], fields["wind_speed_10m"] = hs, wind
    return WeatherSnapshot(
        scenario_id="synthetic",
        kind="synthetic",
        times=t0_ + np.arange(hs.shape[0]) * _H,
        lat=np.asarray(lat, dtype=float),
        lon=np.asarray(lon, dtype=float),
        fields=fields,
        replay_t0=t0_,
        manifest={},
    )


def with_storm(
    snap: WeatherSnapshot, lat, lon, radius_nm: float, hs: float = 7.0, hours=None
) -> WeatherSnapshot:
    """Copy of `snap` with wave_height = hs within radius_nm of (lat, lon), at `hours` from T0."""
    near = haversine_nm_vec(lat, lon, snap.lat, snap.lon) <= radius_nm
    n = len(snap.times)
    if hours is None:
        rows = np.arange(n)
    else:
        offset = (np.datetime64(snap.replay_t0, "h") - snap.times[0]) / _H
        rows = np.floor(offset + np.asarray(hours, dtype=float) + 0.5).astype(int)
        rows = rows[(rows >= 0) & (rows < n)]
    wave = snap.fields["wave_height"].copy()
    wave[np.ix_(rows, np.flatnonzero(near))] = hs
    return dataclasses.replace(snap, fields={**snap.fields, "wave_height": wave})


def line_graph(lats, lons) -> SeaGraph:
    """Chain of grid nodes n0, n1, ... joined by lane edges of haversine length."""
    lat, lon = np.asarray(lats, dtype=float), np.asarray(lons, dtype=float)
    n = len(lat)
    ids = [f"n{i}" for i in range(n)]
    edges = np.column_stack([np.arange(n - 1), np.arange(1, n)]).astype(np.int64)
    return SeaGraph(
        ids=ids,
        lat=lat,
        lon=lon,
        kind=np.array(["grid"] * n),
        edges=edges,
        nm=haversine_nm_vec(lat[:-1], lon[:-1], lat[1:], lon[1:]),
        edge_kind=np.array(["lane"] * (n - 1)),
        index={i: k for k, i in enumerate(ids)},
    )
