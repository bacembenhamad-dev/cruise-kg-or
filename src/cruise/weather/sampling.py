"""Weather on the sea graph: nearest lattice point per node, arc maxima at the passage hour."""

from dataclasses import dataclass

import numpy as np

from cruise.data.geo import haversine_nm_vec
from cruise.data.sea_graph import SeaGraph
from cruise.weather.snapshot import SnapshotError, WeatherSnapshot

_H = np.timedelta64(1, "h")


@dataclass(frozen=True, eq=False)
class GraphWeather:
    """A snapshot and, per graph node, its lattice point (-1 when none is near enough)."""

    snap: WeatherSnapshot
    point: np.ndarray


def graph_weather(graph: SeaGraph, snap: WeatherSnapshot, max_nm: float) -> GraphWeather:
    """Give every node its nearest lattice point, or -1 when that is farther than `max_nm`."""
    dist = haversine_nm_vec(
        graph.lat[:, None], graph.lon[:, None], snap.lat[None, :], snap.lon[None, :]
    )
    nearest = dist.argmin(axis=1)
    near = dist[np.arange(len(nearest)), nearest] <= max_nm
    return GraphWeather(snap, np.where(near, nearest, -1).astype(np.int64))


def time_indices(snap: WeatherSnapshot, hours: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Time index of each hour from T0 (as `index_at`), clipped, and the outside mask.

    Raises:
        SnapshotError: if any hour is not finite.
    """
    hours = np.asarray(hours, dtype=float)
    if not np.isfinite(hours).all():
        raise SnapshotError("hours contain a non-finite value")
    offset = (np.datetime64(snap.replay_t0, "h") - snap.times[0]) / _H + hours
    raw = np.floor(offset + 0.5).astype(np.int64)
    n = len(snap.times)
    return np.clip(raw, 0, n - 1), (raw < 0) | (raw >= n)


def _at_nodes(gw: GraphWeather, name: str, nodes: np.ndarray, idx: np.ndarray) -> np.ndarray:
    pts = gw.point[nodes]
    vals = gw.snap.fields[name][idx, np.maximum(pts, 0)].astype(float)
    return np.where(pts >= 0, vals, np.nan)


def arc_weather(
    gw: GraphWeather, tails: np.ndarray, heads: np.ndarray, hours: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Hs (m), wind (kn) and outside-window mask of each arc at its passage hour.

    Each value is the NaN-ignoring maximum over the two end nodes; NaN when neither has one.
    """
    idx, outside = time_indices(gw.snap, hours)
    out = [
        np.fmax(_at_nodes(gw, name, tails, idx), _at_nodes(gw, name, heads, idx))
        for name in ("wave_height", "wind_speed_10m")
    ]
    return out[0], out[1], outside
